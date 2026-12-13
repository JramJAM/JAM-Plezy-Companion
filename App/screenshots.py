"""Controls for the Plezy Taildrop watcher."""
from collections import deque
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk

import theme_dialogs


_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_DEVICE = re.compile(rf"{_LABEL}(?:\.{_LABEL})*")


def watch_settings(host, folder):
    host = host.strip().lower().removesuffix(":")
    if os.name == "nt":
        folder = folder.strip().strip('"')
    elif folder.startswith("~/"):
        try:
            folder = str(Path(folder).expanduser())
        except RuntimeError as error:
            raise ValueError("Use Browse to choose your screenshot folder.") from error
    if len(host) > 253 or not _DEVICE.fullmatch(host):
        raise ValueError("Enter a valid Tailscale hostname.")
    # Do not probe remote drives from Tk. The worker checks access and directory type.
    invalid = r'[\x00-\x1f"<>|*?]' if os.name == "nt" else r"[\x00-\x1f]"
    if folder and (not Path(folder).is_absolute() or re.search(invalid, folder)):
        raise ValueError("Choose a folder with an absolute path.")
    return host, folder


class Screenshots:
    def __init__(self, page, editor):
        self.page = page
        self.appearance = editor.appearance
        self.store = editor.store
        self.fixture = editor.fixture
        self.open_plezy = editor.open_plezy
        self.launch_when_ready = False
        self.process = None
        self.job = None
        self.output = deque(maxlen=256)
        saved = self.store.local.get("screenshots", {})
        self.host = tk.StringVar(page, value=saved.get("host", ""))
        self.folder = tk.StringVar(page, value=saved.get("folder", ""))
        self.dry = tk.BooleanVar(page, value=self.fixture)
        area = editor.appearance.make(tk.Frame, page, bg=editor.colors.bg)
        area.pack(fill="both", expand=True, padx=25, pady=19)
        editor.label(area, "TailShots", size=24, bold=True).pack(anchor="w")
        editor.label(area, "Tailscale device").pack(anchor="w", pady=(14, 3))
        self.host_entry = ttk.Entry(area, textvariable=self.host, width=35)
        self.host_entry.pack(fill="x")
        editor.label(area, "Screenshot folder · leave blank to follow Plezy").pack(anchor="w", pady=(12, 3))
        row = editor.appearance.make(tk.Frame, area, bg=editor.colors.bg)
        row.pack(fill="x")
        self.folder_entry = ttk.Entry(row, textvariable=self.folder)
        self.folder_entry.pack(side="left", expand=True, fill="x")
        self.browse = ttk.Button(row, text="Browse…", command=self.choose_folder)
        self.browse.pack(side="left", padx=(8, 0))
        self.preview = ttk.Checkbutton(area, text="Dry run (list screenshots without sending)", variable=self.dry,
                                       style="App.TCheckbutton")
        self.preview.pack(anchor="w", pady=10)
        if self.fixture:
            self.preview.state(["disabled"])
        self.delete_after = tk.BooleanVar(page, value=saved.get("delete_after_sending", False))
        ttk.Checkbutton(area, text="Delete after sending", variable=self.delete_after,
                        style="App.TCheckbutton", command=self.save_deletion).pack(anchor="w")
        warning = editor.label(area, "Permanently delete the local screenshot 5 seconds after a successful transfer.")
        warning.pack(anchor="w", pady=(0, 10))
        actions = editor.appearance.make(tk.Frame, area, bg=editor.colors.bg)
        actions.pack(fill="x")
        self.save = ttk.Button(actions, text="Save settings", command=self.save_settings)
        self.save.pack(side="left")
        self.start = ttk.Button(actions, text="Start watching", style="Accent.TButton", command=self.start_watching)
        self.start.pack(side="left", padx=8)
        self.stop = ttk.Button(actions, text="Stop watching", command=self.stop_watching, state="disabled")
        self.stop.pack(side="left")
        self.status = editor.label(area, "")
        self.set_status("Stopped")
        self.status.pack(anchor="w", pady=10)

        def wrap_labels(event):
            for label in (warning, self.status):
                label.configure(justify="left", wraplength=max(100, event.width - 4))

        area.bind("<Configure>", wrap_labels)
        log_area = editor.appearance.make(tk.Frame, area, bg=editor.colors.bg)
        log_area.pack(fill="both", expand=True)
        self.log = editor.appearance.make(tk.Text, log_area, height=6, width=30, wrap="word",
                                          bg=editor.colors.input, fg=editor.colors.input_text,
                                          state="disabled", takefocus=True, highlightthickness=1)
        scroll = ttk.Scrollbar(log_area, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.log.pack(side="left", fill="both", expand=True)
        self.log.bind("<Tab>", lambda event: self.move_focus(self.log.tk_focusNext()))
        self.log.bind("<Shift-Tab>", lambda event: self.move_focus(self.log.tk_focusPrev()))

    @staticmethod
    def move_focus(widget):
        if widget:
            widget.focus_set()
        return "break"

    def choose_folder(self):
        folder = filedialog.askdirectory(parent=self.page, title="Folder to watch")
        if folder:
            self.folder.set(os.path.normpath(folder))

    def set_status(self, message, role="information"):
        self.appearance.configure_status(self.status, message, role)

    def save_settings(self):
        try:
            host, folder = watch_settings(self.host.get(), self.folder.get())
            self.store.configure_screenshots(host, folder)
        except ValueError as error:
            self.set_status(str(error), "warn")
            return False
        except OSError:
            self.set_status("Could not save settings. Check your profile folder permissions and try again.", "error")
            return False
        self.host.set(host)
        self.folder.set(folder)
        self.set_status("Settings saved.", "success")
        return True

    def save_deletion(self):
        if self.delete_after.get() and not theme_dialogs.askyesno(
                "Enable permanent deletion?",
                "Delete each new local screenshot permanently five seconds after a successful transfer? "
                "This stays on for future sessions, including automatic watching. Dry runs keep the files.",
                parent=self.page):
            self.delete_after.set(False)
            return
        try:
            self.store.configure_screenshot_deletion(self.delete_after.get())
        except (OSError, ValueError):
            self.delete_after.set(self.store.local.get("screenshots", {}).get("delete_after_sending", False))
            self.set_status("Could not save this change. Check the setting before sending.", "error")

    def start_watching(self, automatic=False):
        if self.process or (not automatic and not self.save_settings()):
            return
        settings = self.store.local.get("screenshots", {})
        try:
            self.store.check_journal()
            host, folder = watch_settings(settings.get("host", ""), settings.get("folder", ""))
            if (host, folder) != watch_settings(self.host.get(), self.folder.get()):
                raise ValueError("Automatic watching paused. Review the destination and click Save settings.")
            if self.delete_after.get() != settings.get("delete_after_sending", False):
                raise ValueError("Deletion settings changed. Reopen Companion and review them before watching.")
            if self.fixture and (not folder or not Path(folder).is_relative_to(self.store.preferences.parent)
                                 or not Path(folder).resolve().is_relative_to(self.store.preferences.parent.resolve())):
                raise ValueError("For a test, choose a screenshot folder inside the fixture folder.")
        except ValueError as error:
            self.set_status(str(error), "warn")
            return
        except (OSError, RuntimeError):
            self.set_status("Check your folder and reopen Companion to verify the saved settings.", "error")
            return
        self.process = self.start_worker(host, folder, automatic)
        if self.process is None:
            return
        self.set_running(True)
        self.set_status("Starting watcher…")
        threading.Thread(target=self.read_output, args=(self.process, self.output), daemon=True).start()
        self.job = self.page.after(100, self.refresh)

    def start_worker(self, host, folder, automatic):
        options = {}
        if os.name == "nt":
            shell = Path(os.environ.get("SystemRoot", "")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
            script = Path(__file__).with_name("Watch-PlezyScreenshots.ps1")
            args = [str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                    str(script), "-Device", host, "-SettingsFile", str(self.store.journal)]
            if folder:
                args.extend(["-ScreenshotFolder", folder])
            options["creationflags"] = subprocess.CREATE_NO_WINDOW
            failure = "Cannot open Windows PowerShell. Check that it is installed and allowed."
        else:
            script = Path(__file__).with_name("linux_tailshots.py")
            args = [sys.executable, "-B", "-E", "-s", "-X", "utf8", str(script)]
            # Keep private settings out of the watcher command line.
            values = [str(self.store.journal), str(self.store.preferences), host, folder]
            options["env"] = {**os.environ, "JAM_TAILSHOTS": json.dumps(values)}
            self.launch_when_ready = not (self.fixture or self.dry.get() or automatic)
            failure = "Cannot open the watcher. Check your Python installation and application files."
        if not Path(args[0]).is_absolute() or not script.is_file():
            self.set_status("Missing watcher files. Extract the whole application and try again.", "error")
            return
        if self.fixture or self.dry.get():
            args.append("-DryRun")
        elif os.name != "nt":
            args.append("-Send")
        try:
            return subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", **options)
        except OSError:
            self.set_status(failure, "error")

    def set_running(self, running):
        for widget in (self.host_entry, self.folder_entry, self.browse, self.save, self.start):
            widget.configure(state="disabled" if running else "normal")
        self.preview.configure(state="disabled" if running or self.fixture else "normal")
        self.stop.configure(state="normal" if running else "disabled")

    @staticmethod
    def read_output(process, output):
        try:
            with process.stdout as stream:
                for line in stream:
                    # Only render the watcher's own messages. Raw shell errors can contain private paths.
                    if line.startswith("TailShots: "):
                        output.append(line.removeprefix("TailShots: "))
        finally:
            output.append(process.wait())

    def refresh(self):
        self.job = None
        for _ in range(min(32, len(self.output))):
            item = self.output.popleft()
            if isinstance(item, int):
                self.process.stdin.close()
                self.process = None
                self.set_running(False)
                if item == 0:
                    self.set_status("Stopped")
                else:
                    help_text = "the folder and PowerShell access" if os.name == "nt" else "folder access"
                    self.set_status(f"Watcher failed. Check the log and {help_text}.", "error")
                return
            self.log.configure(state="normal")
            self.log.insert("end", item)
            if int(self.log.index("end-1c").split(".")[0]) > 201:
                self.log.delete("1.0", "2.0")
            self.log.see("end")
            self.log.configure(state="disabled")
            if item.startswith("Watching") and not self.process.stdin.closed:
                self.set_status(item.strip(), "success")
            elif item.startswith("Waiting") and not self.process.stdin.closed:
                self.set_status(item.strip(), "warn")
            if self.launch_when_ready and item.startswith(("Watching", "Waiting")) and not self.process.stdin.closed:
                self.launch_when_ready = False
                self.open_plezy(automatic=True)
        self.job = self.page.after(200, self.refresh)

    def stop_watching(self):
        if self.process and not self.process.stdin.closed:
            self.process.stdin.close()
            self.stop.configure(state="disabled")
            self.set_status("Stopping watcher…")
            threading.Thread(target=self.wait_for_exit, args=(self.process,), daemon=False).start()

    @staticmethod
    def wait_for_exit(process):
        # Allow one active 60-second transfer and any five-second deletion to complete.
        try:
            process.wait(timeout=75)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

    def close(self):
        if self.job is not None:
            self.page.after_cancel(self.job)
        self.stop_watching()
