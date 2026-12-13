# JAM Plezy Companion

## Overview

JAM Plezy Companion lets you edit `mpv.conf` and adjust subtitle size and position **in real time while you watch**. You can **save different settings for each show**. With live switching enabled, Companion automatically applies your saved settings whenever it recognizes another episode of the same series.

For example, if you notice bands of color in a dark scene, turn on **Deband** and compare the picture while the scene plays. Save those picture settings as a **preset** for that show and give it larger subtitles. Other shows can keep their own settings.

JAM Plezy Companion is an independent Windows add-on for [Plezy, the media player by edde746](https://github.com/edde746/plezy). It also includes **TailShots** for sending new screenshots to another device you own.

**Plezy and Companion are separate downloads.** If you already have Plezy, skip to the second download.

1. **[Download Plezy for Windows from edde746’s GitHub releases](https://github.com/edde746/plezy/releases/latest)** — choose `plezy-windows-installer.exe` under **Assets**.
2. **[Download JAM Plezy Companion for Windows][companion-release]** — choose the **JAM Plezy Companion** ZIP under **Assets**.

[First installation](#first-installation) · [Upgrade Companion](#upgrade-an-existing-copy) · [Companion release notes][companion-release]

[companion-release]: https://github.com/JramJAM/JAM-Plezy-Companion/releases/latest

![The starting screen with Conf Edit, Subtitles and TailShots, plus the launch options](docs/screenshots/modules.png)

## System Requirements

- A Windows PC with the [Plezy player for Windows](https://github.com/edde746/plezy/releases/latest).
- [Python for Windows](https://www.python.org/downloads/windows/), version 3.10 or newer with Tcl/Tk (Tkinter). No extra Python packages are needed.
- For **TailShots**, Windows PowerShell. Sending files also requires [Tailscale with Taildrop](https://tailscale.com/docs/features/taildrop) on both devices and a working connection. You can use the other modules without Tailscale.

## Installation

### First installation

1. If you need Plezy, open [edde746’s latest Plezy release](https://github.com/edde746/plezy/releases/latest). Under **Assets**, download and run `plezy-windows-installer.exe`. Open Plezy once under your Windows account, then close it so it can save its settings.
2. Install Python if needed. Use a Windows installer, keep Tcl/Tk enabled and add Python to PATH if offered. If you already use [uv](https://docs.astral.sh/uv/guides/install-python/), you can run `uv python install 3.13` in PowerShell.
3. Open the [latest Companion release][companion-release]. Under **Assets**, choose the **JAM Plezy Companion** ZIP. Skip the **Source code** downloads.
4. Right-click the ZIP and choose **Extract All**. Open the extracted **JAM Plezy Companion** folder. Keep **JAM Plezy Companion.cmd** and the **App** folder together if you move the program.
5. Follow [Getting Started](#getting-started) to try your first preset. For offline help, open `App/README.md` in a Markdown viewer to see the screenshots or in Notepad to read the text.

### Upgrade an existing copy

Companion reads your presets and preferences from your Windows account, so you can keep them when you upgrade.

1. If you use TailShots, stop watching and clear **Start TailShots watching when Plezy opens**. **Dry run** resets when you close Companion, but **Delete after sending** stays saved.
2. Close Plezy first. Wait for **Presets are saved to Plezy** in Companion, then close Companion. If a conflict appears, follow [Troubleshooting](#troubleshooting) before continuing.
3. Back up both [settings folders](#where-settings-are-saved) to a private location. If you customized `App/modern-color-schemes.json`, keep a separate copy of that file too.
4. Download the **JAM Plezy Companion** ZIP from the [latest Companion release][companion-release]. Right-click the ZIP, choose **Extract All** and pick a fresh folder. Under the same Windows account, open the new **JAM Plezy Companion** folder and double-click **JAM Plezy Companion.cmd**.
5. Check your presets, favorites and series settings. Before restarting TailShots, verify the receiving device, screenshot folder and **Delete after sending** setting. Turn automatic watching back on only if you want it.

## Getting Started

1. Double-click **JAM Plezy Companion.cmd**. Choose **Conf Edit**.
2. Click **Enable live switching** at the bottom. If you see **Disable live switching**, it is already enabled.
3. Select **Launch Plezy**. Confirm a restart only when you are ready to close any current playback. Play a video.
4. Double-click a preset to use it. A dot marks the selection. Look for **Preset active in playback** in the bottom bar.

If the list contains only **Current configuration**, click **Duplicate**, give the copy a name and select **Save preset**. Duplicate it again with a different name. Turn on **Deband** to smooth bands of color in skies and shadows. Click **Use preset**. Double-click each copy to compare them on the same scene.

**Close Plezy first when you finish watching.** Companion saves edits locally while Plezy is open. It writes queued changes to Plezy’s settings after the player closes. If you closed Companion first, reopen it while Plezy is closed.

## How to Use

### Conf Edit

Click once to edit a preset. Choose **New preset** to start from scratch or **Duplicate** to work from a copy. Enter one `option=value` per line in **mpv.conf**, the settings for Plezy’s video player. Start a line with `#` to leave a comment or turn off a setting. The Deband fields update the matching lines. Leave a field blank for the player default.

![Conf Edit showing sample presets, the Deband controls and the configuration editor](docs/screenshots/presets.png)

| Action | Result |
| --- | --- |
| **Save preset** or **Ctrl+S** | Saves the name and settings. Changes to an active preset also apply during live playback. |
| **Use preset** or **Ctrl+Enter** | Saves and selects the preset. Pressing **Enter** in the list also applies the selected saved preset. |
| **Delete** | Asks for confirmation. Deleting the active preset keeps its values under **Current configuration**. |
| **Reload** | Rereads the saved settings. Confirm discarding any queued changes only if you are ready to lose those edits. |

### Per-Show Settings

1. With [live switching enabled](#getting-started), play an episode and wait for the series name in the playback bar. Companion uses Plezy’s local episode information to identify the show.
2. In **Conf Edit**, leave **Global Override** off. To try changes just for this show, select a preset, click **Duplicate** and give the copy a new name. Edit `mpv.conf` and click **Use preset** to see the effect on the current scene. Some options require reopening the video.
3. In **Subtitles**, leave its **Global Override** off too. Adjust **Dialogue size** and position, then click **Apply to this show** to see the change and save it for the series.

Companion remembers both choices across episodes and seasons. To switch to another saved preset, double-click it, choose a favorite or use the A/B toggle. Choose a **Default Preset** for other videos and for when playback ends. **No default** keeps the current selection.

To edit a different show, open **Per-Show Settings** at the bottom right. Search for a series and select its row. Save or clear its preset and subtitles separately, even when another series is playing. Return to another module to see the playback bar again.

![Searchable list of sample series with separate preset and subtitle controls](docs/screenshots/shows.png)

**Global Override** in Conf Edit keeps your selected preset across videos. The separate override in Subtitles uses one subtitle setting across videos. Turning either override off resumes that module’s automatic choices. Your saved series choices stay in place.

### Subtitles

While a recognized episode is playing, choose **Bottom**, **Middle** or **Top** and adjust **Dialogue size** from 50% to 250%. Click **Apply to this show**. **Use player settings** clears the show’s override. For all videos, turn on **Global Override** and click **Apply globally**. These controls affect primary text subtitles. Image-based subtitles and signs with fixed positions may look different.

![Subtitles with the global override on and dialogue size set to 115 percent](docs/screenshots/subtitles.png)

### Floating switcher and A/B comparison

Select a saved preset and click **Add favorite**. You can pin up to six. Open **Floating switcher** to keep the controls above other windows, even when the editor is minimized. The preset and subtitle lines show where the current choices came from.

1. Pick two different presets in **A/B Toggle**. Use **Switch to A** and **Switch to B** to compare them. If neither is active, A comes first.
2. Turn on **Global shortcuts** to use **Ctrl+Shift+F1** through **Ctrl+Shift+F6** for your favorites. Each slot keeps its key until you remove that favorite.
3. For a separate A/B shortcut, click **Global key…**, press a combination and click **Save key**. To assign Tab or Esc, enable **Record Tab or Esc as a shortcut** first. Use **Turn off** to release the saved key.

Global keys work across applications while Companion detects a playing or paused video. Choose a combination you rarely use. A single letter could interrupt typing in other windows. If a key is unavailable, choose another or use the buttons.

![Full switcher with an A/B pair, three favorites and independent overrides](docs/screenshots/switcher.png)

Choose **Compact mode** for a smaller window. Click **Full switcher** to change the pair or adjust **Opacity** from 20% to 100%. Both views share the same settings and have separate **Preset Global Override** and **Subtitle Global Override** checkboxes.

![Compact switcher with the selected favorite marked by a check](docs/screenshots/compact.png)

### TailShots

1. Enter the receiving device’s **Tailscale device** name. Choose a folder with **Browse…** or leave it blank to follow Plezy’s screenshot folder when the watcher starts. **Save settings** remembers the device and folder.
2. Select **Dry run** and click **Start watching**. Take a new screenshot in Plezy. Look for **Would send** and the filename in the local log. A dry run leaves files on your PC and does not launch Plezy.
3. Click **Stop watching**. To send new screenshots, clear **Dry run** and click **Start watching** again. This can open Plezy. Stop watching before changing the destination or folder.

![TailShots with a sample device, Dry run selected and deletion off](docs/screenshots/tailshots.png)

**Delete after sending** is off by default. Turning it on asks for confirmation. It permanently removes each unchanged local screenshot five seconds after a successful transfer, including when watching starts automatically. Leave it off to keep your copies. Changing this setting affects future transfers. A scheduled deletion can finish after you stop watching or close Companion.

The watcher skips files present when it starts or regains folder access. It also skips reused filenames during the same watching session. It sends files one at a time with their original names. Closing Companion stops watching after any current transfer finishes.

### Startup and appearance

Companion remembers the main window’s size and position. Move and resize the window, then close it without minimizing or maximizing it first. If you disconnect a monitor, Companion adjusts the window to fit an available screen the next time it opens.

The four checkboxes below **Launch Plezy** can start Plezy when Companion opens, open the switcher, minimize Companion or start TailShots when Plezy opens. Save the receiving device before enabling automatic watching. If you change the device or folder, save it again before automatic watching can start. **Dry run** lasts only for the current session. Leave automatic watching off while testing.

**System Default** follows Windows app colors and accent. Left-click the sun or moon to switch between light and dark for this session. **Right-click the sun or moon to restore System Default** immediately, even when the icon is dimmed. You can then left-click it again to switch modes.

Open **Themes** and click a card, or use the arrow keys and Enter. A check marks your saved choice. **Done** or Esc closes the window. The 22 built-in themes have fixed light or dark modes. Right-clicking the icon replaces your saved theme with **System Default**, just like selecting it in **Themes**.

![Theme picker showing System Default and several built-in palettes](docs/screenshots/themes.png)

To update the theme collection yourself, keep a private copy of your file, replace `App/modern-color-schemes.json` with a compatible version 2 collection and restart Companion. Keep any custom collection separately when upgrading.

Windows high contrast temporarily takes priority. The switcher stays fully opaque when high contrast is on or Windows transparency is off. Larger text can make scrollbars appear. Use Tab and Shift+Tab to move between controls. Inside the **mpv.conf** editor, use Ctrl+Tab or Ctrl+Shift+Tab to move out of the text box. Windows manages the folder browser and some window details.

### Where settings are saved

Press **Windows+R**, paste a folder path below and press Enter. Your settings stay with your Windows profile when you move the application. Set them up separately on each computer. Keep the files and screenshots of personal settings private.

| Folder | Contents |
| --- | --- |
| `%APPDATA%\com.edde746\Plezy` | Plezy’s `shared_preferences.json` includes current playback settings and presets. |
| `%LOCALAPPDATA%\Plezy MPV Preset Editor` | `changes.json` holds queued edits, favorites, A/B choices, series settings, startup options, appearance, window position and TailShots settings. `previous-mpv-settings.json` keeps only the previous MPV fields. |

## Troubleshooting

| Problem | What to try |
| --- | --- |
| The launcher cannot find Python or a file | Extract the entire ZIP. Check that Windows can find your Python installation or uv. With standard Python, run `python -m tkinter` in PowerShell. A [demo window](https://docs.python.org/3/library/tkinter.html) confirms Tk is available. |
| **JAM Plezy Companion is already open** | Press **Alt+Tab** or select Companion on the taskbar. If you are upgrading, close the running copy before starting the new one. |
| Plezy’s preferences are missing | Open Plezy once under the same account, close it and reopen Companion. |
| **Launch Plezy** cannot find the player | Open Plezy yourself if you installed it outside its usual folders. |
| **Live switching setup pending** | Click **Launch Plezy** and confirm the restart when ready. If you manage your own `input-ipc-server` setting, resolve that conflict before enabling live switching. |
| **Preset partially applied** | Check the options listed. Reopen the video for settings that cannot change during playback. Use Plezy’s controls for HDR and HDR tone mapping. |
| A series is missing | Wait for the name in the playback bar. Check that live switching is on and the relevant override is off. Some videos have no matching local episode information. |
| Changes conflict | Copy unsaved text and keep a private copy of both settings folders. Close Plezy and retry. **Reload** can discard the queue if you prefer Plezy’s saved version. Reopen Companion after another program changes its settings file. |
| Settings cannot be read | Close both programs. Keep the damaged file for recovery. Restore a known-good copy of the affected file. If only `changes.json` is damaged, renaming it lets Companion start with fresh local choices. Keep the original for recovering queued edits. Never replace the full Plezy preferences with the MPV-only backup. |
| TailShots skips a file | Start watching first. Look for a new name like `Episode [0-12-34.567].png`. JPG, JPEG, PNG, WebP, JXL and AVIF are supported. Files must finish saving. |
| A transfer fails | Check the device name, Tailscale and Taildrop. Reported failures retry after 15 seconds. After a 60-second timeout the file stays on your PC. Check the receiver before sending it again manually. |
| A theme is missing | Extract a fresh copy of the complete application. If the theme catalog is missing or invalid, System Default is used. Restoring the catalog and restarting restores the saved theme unless you chose another. |
