"""Apply presets to Plezy's embedded MPV player over local IPC."""

import hashlib
import sys

from presets import option_lines
from shows import ShowDetector, media_locator
if sys.platform == "win32":
    from windows import MpvError, Pipe
else:
    from linux_player import MpvError, Pipe, check_socket_directory, socket_name


IPC_OPTION = "input-ipc-server"
MANAGED_OPTIONS = {IPC_OPTION, "input-ipc-client"}
PLEZY_PROPERTIES = {"hdr-enabled", "hdr-tone-mapping"}
if sys.platform.startswith("linux"):
    # Plezy owns the embedded video plane and keeps a separate HDR cache.
    PLEZY_PROPERTIES.update({"vo", "gpu-context", "gpu-api", "target-trc", "target-prim",
                             "target-peak", "tone-mapping"})
# These options have Plezy-controlled defaults. Without a captured value,
# resetting them to libmpv defaults could override Plezy's own settings.
PLEZY_DEFAULTS = {
    "aid", "audio-delay", "audio-device", "audio-exclusive", "audio-spdif",
    "deinterlace", "gpu-api", "hdr-compute-peak", "http-header-fields", "hwdec",
    "input-media-keys", "msg-level", "mute", "pause", "secondary-sid", "sid",
    "speed", "start", "sub-ass", "sub-back-color", "sub-bold", "sub-border-color",
    "sub-border-size", "sub-border-style", "sub-color", "sub-delay", "sub-font",
    "sub-font-size", "sub-italic", "sub-use-margins", "target-colorspace-hint",
    "target-contrast", "tone-mapping", "vf", "vo", "volume", "volume-max", "wid",
}
CORE_STATE = "user-data/conf-edit"


def live_options(text):
    options = {}
    for key, value in option_lines(text).items():
        if key not in MANAGED_OPTIONS:
            options["screenshot-directory" if key == "screenshot-dir" else key] = value
    return options


class LivePlayer:
    def __init__(self, preferences):
        if sys.platform == "win32":
            suffix = hashlib.sha256(str(preferences).lower().encode("utf-8")).hexdigest()[:24]
            self.name = "\\\\.\\pipe\\PlezyPresetEditor-" + suffix
        else:
            self.name = socket_name(preferences)
        self.line = IPC_OPTION + "=" + self.name
        self.pipe = None
        self.applied = {}
        self.baseline = {}
        self.last_request = None
        self.last_result = None
        self.cancelled = False
        self.detector = ShowDetector(preferences)

    def poll(self, pids, startup, desired, subtitles=None, global_settings=None):
        status = self.update(pids, startup, desired, subtitles or {}, global_settings)
        active = status[0] in ("live", "partial") and self.has_video(self.pipe)
        return status, self.detector.locator, self.detector.show, active

    @staticmethod
    def has_video(pipe):
        try:
            return (not pipe.command("get_property", "idle-active")
                    and not pipe.command("get_property", "eof-reached")
                    and bool(pipe.command("get_property", "video-params/w")))
        except (OSError, ValueError):
            return False

    def confirm_video(self, pids):
        try:
            pipe = Pipe(self.name, pids)
            try:
                return self.has_video(pipe)
            finally:
                pipe.close()
        except (OSError, ValueError):
            return False

    def current_locator(self, pids):
        # Recheck at the instant of a manual selection, even between polling ticks.
        try:
            pipe = Pipe(self.name, pids)
            try:
                if not pipe.command("get_property", "idle-active"):
                    return media_locator(pipe.command("get_property", "path"))
            finally:
                pipe.close()
        except (OSError, ValueError):
            pass
        return None

    def enabled(self, text):
        return option_lines(text).get(IPC_OPTION) == self.name

    def strip(self, text):
        # The editor inserts exactly one final line with one leading separator.
        if text == self.line:
            return ""
        if text.endswith("\n" + self.line):
            return text[:-len(self.line) - 1]
        return "".join(line for line in text.splitlines(keepends=True) if not self.enabled(line))

    def decorate(self, text, enabled):
        text = self.strip(text)
        if not enabled:
            return text
        if IPC_OPTION in option_lines(text):
            raise ValueError("This configuration already defines input-ipc-server. Remove that line to use Live playback.")
        if sys.platform.startswith("linux"):
            check_socket_directory(self.name)
        return (text + "\n" if text else "") + self.line

    def disconnect(self):
        if self.pipe is not None:
            self.pipe.close()
        self.pipe = None
        self.detector.detect(None)
        self.last_request = None

    def update(self, pids, startup, desired, subtitles=None, global_settings=None):
        if self.cancelled or not pids or not self.enabled(startup) or not self.enabled(desired):
            self.disconnect()
            return "off", ()
        if self.pipe is not None:
            try:
                self.pipe.available()
                if self.pipe.pid.value not in pids:
                    self.disconnect()
            except OSError:
                self.disconnect()
        try:
            if self.pipe is None:
                self.pipe = Pipe(self.name, pids)
            # Plezy applies its startup config before opening media.
            if self.pipe.command("get_property", "idle-active"):
                self.detector.detect(None)
                return "waiting", ()
            if self.last_request is None:
                self.read_core_state(startup)
            target = live_options(desired)
            if subtitles is not None:
                try:
                    locator = media_locator(self.pipe.command("get_property", "path"))
                except MpvError:
                    locator = None
                show = self.detector.detect(locator)
                settings = global_settings or (subtitles.get(show[0]) if show else None)
                if settings:
                    # libass moves native dialogue with sub-pos. Forcing sub-align-y
                    # also replaces the author's font, colors and outline.
                    position = {"bottom": "100", "center": "55", "top": "4"}[settings["position"]]
                    target.update({"sub-pos": position, "sub-ass-override": "scale",
                                   "sub-scale": str(settings["size"] / 100)})
            if target != self.last_request:
                self.last_result = self.apply(target)
                self.last_request = target
            return self.last_result
        except MpvError:
            self.detector.detect(None)
            return "waiting", ()
        except (OSError, ValueError):
            self.disconnect()
            return "waiting", ()

    def read_core_state(self, startup):
        # MPV owns this state for the lifetime of its core, including when
        # Conf Control closes and later reconnects to the same video.
        try:
            state = self.pipe.command("get_property", CORE_STATE)
        except MpvError:
            state = None
        if (isinstance(state, dict) and isinstance(state.get("applied"), dict)
                and isinstance(state.get("baseline"), dict)
                and not MANAGED_OPTIONS.intersection(state["applied"])
                and all(isinstance(value, str) for value in state["applied"].values())):
            self.applied, self.baseline = state["applied"], state["baseline"]
        else:
            self.applied, self.baseline = live_options(startup), {}
        if sys.platform.startswith("linux"):
            # Plezy skips these even at startup. Report them as unapplied
            # instead of assuming a matching configuration is active.
            for key in PLEZY_PROPERTIES:
                self.applied.pop(key, None)

    def restore_value(self, key):
        if key in self.baseline:
            return self.baseline[key]
        if key == "screenshot-directory":
            return "~/Pictures"
        if key in PLEZY_DEFAULTS:
            raise MpvError("Plezy sets the default for this option.")
        info = self.pipe.command("get_property", "option-info/" + key)
        if not isinstance(info, dict) or "default-value" not in info:
            raise MpvError("MPV did not report a default for this option.")
        return info["default-value"]

    def apply(self, target):
        failures = []
        changed = False
        paused_at = None
        if self.applied.get("sub-ass-override") != target.get("sub-ass-override"):
            try:
                if self.pipe.command("get_property", "pause") and self.pipe.command("get_property", "sub-text"):
                    paused_at = self.pipe.command("get_property", "time-pos")
            except MpvError:
                pass
        for key in dict.fromkeys([*target, *self.applied]):
            if self.cancelled:
                break
            if self.applied.get(key) == target.get(key):
                continue
            if key in PLEZY_PROPERTIES:
                failures.append(key)
                continue
            try:
                if key in target:
                    if key not in self.applied and key not in self.baseline:
                        try:
                            self.baseline[key] = self.pipe.command("get_property", "options/" + key)
                        except MpvError:
                            pass
                    self.pipe.command("set", key, target[key])
                    self.applied[key] = target[key]
                else:
                    self.pipe.command("set_property", key, self.restore_value(key))
                    del self.applied[key]
                changed = True
            except MpvError:
                failures.append(key)
        if changed:
            # Changing ASS renderer mode can drop the current subtitle packet
            # until another packet arrives. Re-read the paused cue if necessary.
            if paused_at is not None:
                try:
                    if (self.pipe.command("get_property", "pause")
                            and self.pipe.command("get_property", "time-pos") == paused_at
                            and not self.pipe.command("get_property", "sub-text")):
                        self.pipe.command("seek", paused_at, "absolute+exact")
                except MpvError:
                    pass
            try:
                self.pipe.command("set_property", CORE_STATE, {"applied": self.applied, "baseline": self.baseline})
            except MpvError:
                pass  # Older MPV builds can still switch while this connection stays open.
        return ("partial" if failures else "live"), tuple(failures)
