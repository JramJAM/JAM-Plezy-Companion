# JAM Plezy Companion

## Overview

JAM Plezy Companion lets you edit `mpv.conf` and adjust subtitle size and position **in real time while you watch**. You can **save different settings for each show**. With live switching enabled, Companion automatically applies your saved settings whenever it recognizes another episode of the same series.

For example, if you notice bands of color in a dark scene, turn on **Deband** and compare the picture while the scene plays. Save those picture settings as a **preset** for that show and give it larger subtitles. Other shows can keep their own settings.

JAM Plezy Companion is an independent Windows and Linux add-on for [Plezy, the media player by edde746](https://github.com/edde746/plezy). It also includes **TailShots** for sending new screenshots to another device you own.

**Plezy and Companion are separate downloads.** The screenshots below show Windows. Linux uses the same modules with desktop-specific controls.

1. **[Download Plezy from edde746’s latest release](https://github.com/edde746/plezy/releases/latest)**. Under **Assets**, choose `plezy-windows-installer.exe` for Windows or the package for your Linux distribution.
2. **[Download JAM Plezy Companion][companion-release]**. Under **Assets**, choose the **Windows ZIP** or follow [Linux setup](#linux-setup) for the **Linux tar.gz** archive.

[First installation](#first-installation) · [Upgrade Companion](#upgrade-an-existing-copy) · [Companion release notes][companion-release]

[companion-release]: https://github.com/JramJAM/JAM-Plezy-Companion/releases/latest

![The starting screen with Conf Edit, Subtitles and TailShots, plus the launch options](docs/screenshots/modules.png)

## System Requirements

- **Windows** with the [Plezy player for Windows](https://github.com/edde746/plezy/releases/latest), or **Linux** with Plezy for Linux. These steps were tested on Ubuntu-based Linux on a 64-bit PC. Use a Wayland desktop with XWayland. Companion also opens on X11, but [Plezy 2.26 requires Wayland for video](https://github.com/edde746/plezy/blob/2.26.0/linux/runner/my_application.cc).
- **Windows** needs [Python for Windows](https://www.python.org/downloads/windows/), version 3.10 or newer with Tcl/Tk (Tkinter). No extra Python packages are needed.
- **Linux** needs Python 3.10 or later with Tk. For desktop colors, fonts and the optional shortcut button, install the GTK 3 bindings for Python. On Ubuntu-based Linux, the packages are `python3-gi` and `gir1.2-gtk-3.0`.
- **TailShots** uses Windows PowerShell on Windows and Python on Linux. Sending files requires [Tailscale with Taildrop](https://tailscale.com/docs/features/taildrop) on both devices and a working connection. You can use the other modules without Tailscale.

## Installation

### First installation

**Windows**

1. If you need Plezy, open [edde746’s latest Plezy release](https://github.com/edde746/plezy/releases/latest). Under **Assets**, download and run `plezy-windows-installer.exe`. Open Plezy once under your Windows account, then close it so it can save its settings.
2. Install Python if needed. Use a Windows installer, keep Tcl/Tk enabled and add Python to PATH if offered. If you already use [uv](https://docs.astral.sh/uv/guides/install-python/), you can run `uv python install 3.13` in PowerShell.
3. Open the [latest Companion release][companion-release]. Under **Assets**, choose the **JAM Plezy Companion** ZIP for Windows. Skip the **Source code** downloads.
4. Right-click the ZIP and choose **Extract All**. Open the extracted **JAM Plezy Companion** folder. Keep **JAM Plezy Companion.cmd** and the **App** folder together if you move the program.
5. Follow [Getting Started](#getting-started) to try your first preset. For offline help, open `App/README.md` in a Markdown viewer to see the screenshots or in Notepad to read the text.

### Linux setup

If Tk is missing, install it for Python 3 through your package manager. On Linux systems based on Ubuntu 24.04, setup can download Tk for your account instead. This requires an internet connection.

1. Open [Plezy’s latest release](https://github.com/edde746/plezy/releases/latest). If your system uses `.deb` packages and has a 64-bit Intel or AMD processor, choose `plezy-linux-x64.deb` under **Assets**. Open it in your software installer and select **Install**. On other Linux systems, choose a package for your distribution. Open Plezy once, then close it.
2. Open the [latest Companion release][companion-release]. Under **Assets**, download the **JAM Plezy Companion** Linux archive ending in `.tar.gz`. If it isn't listed yet, open the [Companion project](https://github.com/JramJAM/JAM-Plezy-Companion) and choose **Code → Download ZIP**. Extract the entire archive and move the folder where you want to keep it.
3. In your file manager, open the folder that contains **JAM Plezy Companion.sh** and **App**. Right-click an empty space and choose **Open in Terminal**. Run these two lines once.

   ```sh
   chmod +x "JAM Plezy Companion.sh"
   "./JAM Plezy Companion.sh" --setup
   ```

4. Setup adds a menu entry without enabling startup. Search **Applications** for **JAM Plezy Companion** and open it. You can add it to Favorites.
5. If you see a profile question, choose the installation you actually use. If Companion asks for a file, select Plezy’s `shared_preferences.json` in the [settings folder](#where-settings-are-saved). You can also paste the full path into the file name box. In many Linux file managers, **Ctrl+H** shows hidden folders.

To run directly, use `"./JAM Plezy Companion.sh"` in the same folder. To remove the menu entry, run `"./JAM Plezy Companion.sh" --remove-menu`. This keeps the application and personal settings. Rerun setup after moving the application.

### Upgrade an existing copy

Companion reads your presets and preferences from your account on this computer, so you can keep them when you upgrade.

1. If you use TailShots, stop watching and clear **Start TailShots watching when Plezy opens**. **Dry run** resets when you close Companion, but **Delete after sending** stays saved. On Linux, if you set up **Ctrl+Alt+B** in the switcher, select **Remove desktop Ctrl+Alt+B…** in the old copy.
2. Close Plezy first. Wait for **Presets are saved to Plezy** in Companion, then close Companion. If a conflict appears, follow [Troubleshooting](#troubleshooting) before continuing.
3. Back up both [settings folders](#where-settings-are-saved) to a private location. If you customized `App/modern-color-schemes.json`, keep a separate copy of that file too.
4. Install the new copy in a fresh folder under the same account.
   - **Windows** — Download the **JAM Plezy Companion** Windows ZIP from the [latest Companion release][companion-release]. Right-click the ZIP and choose **Extract All**. Open the new **JAM Plezy Companion** folder and double-click **JAM Plezy Companion.cmd**.
   - **Linux** — Follow [Linux setup](#linux-setup) starting at step 2. Keep your Plezy profile in place. Setup points the menu entry to the new folder. Set up **Ctrl+Alt+B** again if you use it.
5. Check your presets, favorites and series settings. Before restarting TailShots, verify the receiving device, screenshot folder and **Delete after sending** setting. Turn automatic watching back on only if you want it.

## Getting Started

1. On Windows, double-click **JAM Plezy Companion.cmd**. On Linux, open **JAM Plezy Companion** from Applications. Choose **Conf Edit**.
2. Click **Enable live switching** at the bottom. If you see **Disable live switching**, it is already enabled.
3. Select **Launch Plezy**. Confirm a restart only when you are ready to close any current playback. On Linux, exit Plezy yourself within one minute after confirming. Companion waits for it to close, saves your changes and reopens the player. Play a video.
4. Double-click a preset to use it. A dot marks the selection. Look for **Preset active in playback** in the bottom bar.

If the list contains only **Current configuration**, click **Duplicate**, give the copy a name and select **Save preset**. Duplicate it again with a different name. Turn on **Deband** to smooth bands of color in skies and shadows. Click **Use preset**. Double-click each copy to compare them on the same scene.

**Close Plezy first when you finish watching.** Companion saves edits locally while Plezy is open. It writes queued changes to Plezy’s settings after the player closes. If you closed Companion first, reopen it while Plezy is closed.

## How to Use

### Conf Edit

Click once to edit a preset. Choose **New preset** to start from scratch or **Duplicate** to work from a copy. Enter one `option=value` per line in **mpv.conf**, the settings for Plezy’s video player. Start a line with `#` to leave a comment or turn off a setting. The Deband fields update the matching lines. Leave a field blank for the player default.

To replace the configuration, click inside **mpv.conf**, press **Ctrl+A** to select all the text and press **Ctrl+V** to paste. Use **Ctrl+Z** to undo the replacement.

If you switch presets with unsaved edits, choose **Yes** to save and switch, **No** to discard the edits and switch, or **Cancel** to keep editing the current preset.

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

Companion remembers both choices across episodes and seasons. On Linux, it can also recognize downloaded episodes, including later parts of a split episode, when Plezy’s local library links the file to a single series.

To switch to another saved preset, double-click it, choose a favorite or use the A/B toggle. Choose a **Default Preset** for other videos and for when playback ends. **No default** keeps the current selection.

To edit a different show, open **Per-Show Settings** at the bottom right. Search for a series and select its row. Save or clear its preset and subtitles separately, even when another series is playing. Return to another module to see the playback bar again.

![Searchable list of sample series with separate preset and subtitle controls](docs/screenshots/shows.png)

**Global Override** in Conf Edit keeps your selected preset across videos. The separate override in Subtitles uses one subtitle setting across videos. Turning either override off resumes that module’s automatic choices. Your saved series choices stay in place.

### Subtitles

While a recognized episode is playing, choose **Bottom**, **Middle** or **Top** and adjust **Dialogue size** from 50% to 250%. Click **Apply to this show**. **Use player settings** clears the show’s override. For all videos, turn on **Global Override** and click **Apply globally**. These controls affect primary text subtitles. Image-based subtitles and signs with fixed positions may look different.

![Subtitles with the global override on and dialogue size set to 115 percent](docs/screenshots/subtitles.png)

### Floating switcher and A/B comparison

Select a saved preset and click **Add favorite**. You can pin up to six. Open **Floating switcher** to keep the controls above other windows, even when the editor is minimized. The preset and subtitle lines show where the current choices came from.

1. Pick two different presets in **A/B Toggle**. Use **Switch to A** and **Switch to B** to compare them. If neither is active, A comes first.
2. Turn on **Global shortcuts** on Windows or **In-app shortcuts** on Linux to use **Ctrl+Shift+F1** through **Ctrl+Shift+F6** for your favorites. Each slot keeps its key until you remove that favorite.
3. For a separate A/B shortcut, click **Global key…** on Windows or **In-app key…** on Linux, press a combination and click **Save key**. To assign Tab or Esc, enable **Record Tab or Esc as a shortcut** first. Use **Turn off** to release the saved key.

Shortcuts work while Companion detects a playing or paused video. The shortcuts checkbox controls favorites only. Windows global keys work across applications. Choose a combination you rarely use so it won't interrupt typing. On Linux, click Companion or its switcher to use an in-app key. Clicking the video sends your keys to Plezy, even if the switcher stays on top.

**Switch from the video on Linux**

1. Save an **In-app key…** for A/B and choose two different presets.
2. If the full switcher shows **Set Ctrl+Alt+B for Plezy…**, select it and confirm. Your desktop reserves this combination across all apps, even when Companion is closed. If the button is missing, see **Other desktop shortcuts** below.
3. Keep Companion open, click the video and press **Ctrl+Alt+B**. Press it again to switch back. Your original key still works inside Companion.
4. To release the combination, select **Remove desktop Ctrl+Alt+B…**. Do this before moving or deleting Companion because the shortcut uses the launcher's location.

**Other desktop shortcuts** — Look for custom keyboard shortcuts in your desktop settings. On some desktops the path is **Settings → Keyboard → View and Customize Shortcuts → Custom Shortcuts**. Add a shortcut and choose a free combination. Put the full path to the launcher in double quotes, then a space and `--compare` for A/B or `--favorite 1` for the first favorite. You can use slots 1 through 6. Keep an A/B key set for comparison or **In-app shortcuts** on for favorites. Remove manually added shortcuts in Keyboard Settings.

On Linux, the switcher moves behind the editor while you use **Themes**, browse for a folder or answer an editor prompt. It returns to the front when you close those windows.

The desktop controls window placement and whether the switcher stays above full-screen video. If it disappears, try windowed playback or select the switcher with **Alt+Tab**.

![Full switcher with an A/B pair, three favorites and independent overrides](docs/screenshots/switcher.png)

Choose **Compact mode** for a smaller window. Click **Full switcher** to change the pair or adjust **Opacity** from 20% to 100%. Both views share the same settings and have separate **Preset Global Override** and **Subtitle Global Override** checkboxes.

![Compact switcher with the selected favorite marked by a check](docs/screenshots/compact.png)

### TailShots

Use a folder dedicated to Plezy screenshots. TailShots recognizes names such as `Plezy-0001 [0-12-34.567].png`. If your files have names like `mpv-shot0001.png`, add `screenshot-template=Plezy-%n [%wh-%wM-%wS.%wT]` to the presets you use in Conf Edit. Select **Use preset**, then try a new screenshot. On Linux, install the [Tailscale command-line tools](https://tailscale.com/docs/install/linux) before sending. Use **Browse…** to pick the actual folder if Plezy uses a relative path or folder shortcut.

1. Enter the receiving device’s **Tailscale device** name. Choose a folder with **Browse…** or leave it blank to follow Plezy’s screenshot folder when the watcher starts. On Linux you can also type a path such as `~/Pictures/Plezy`. **Save settings** remembers the device and folder.
2. Select **Dry run** and click **Start watching**. Take a new screenshot in Plezy. Look for **Would send** and the filename in the local log. A dry run leaves files on your PC and does not launch Plezy.
3. Click **Stop watching**. To send new screenshots, clear **Dry run** and click **Start watching** again. This can open Plezy. Stop watching before changing the destination or folder.

![TailShots with a sample device, Dry run selected and deletion off](docs/screenshots/tailshots.png)

**Delete after sending** is off by default. Turning it on asks for confirmation. It permanently removes each unchanged local screenshot five seconds after a successful transfer, including when watching starts automatically. Leave it off to keep your copies. Changing this setting affects future transfers. A scheduled deletion can finish after you stop watching or close Companion.

The watcher skips files present when it starts or regains folder access. It also skips reused filenames during the same watching session. It sends files one at a time with their original names. Closing Companion stops watching after any current transfer finishes.

### Startup and appearance

Companion remembers the main window’s size and position. Move and resize the window, then close it without minimizing or maximizing it first. On Linux, closing a maximized or full-screen window keeps the last saved size and position. If you disconnect a monitor, Companion adjusts the window to fit an available screen the next time it opens.

The four checkboxes below **Launch Plezy** can start Plezy when Companion opens, open the switcher, minimize Companion or start TailShots when Plezy opens. Save the receiving device before enabling automatic watching. If you change the device or folder, save it again before automatic watching can start. **Dry run** lasts only for the current session. Leave automatic watching off while testing.

**System Default** follows Windows app colors and accent or the Linux desktop’s GTK colors, fonts and text size. Without GTK support, Companion uses the colors and fonts supplied by Tk. Left-click the sun or moon to switch between light and dark for this session. **Right-click the sun or moon to restore System Default** immediately, even when the icon is dimmed. You can then left-click it again to switch modes.

Open **Themes** and click a card, or use the arrow keys and Enter. A check marks your saved choice. **Done** or Esc closes the window. The 22 built-in themes have fixed light or dark modes. Right-clicking the icon replaces your saved theme with **System Default**, just like selecting it in **Themes**.

![Theme picker showing System Default and several built-in palettes](docs/screenshots/themes.png)

To update the theme collection yourself, keep a private copy of your file, replace `App/modern-color-schemes.json` with a compatible version 2 collection and restart Companion. Keep any custom collection separately when upgrading.

Desktop high contrast temporarily takes priority. The switcher stays fully opaque when high contrast is on or the desktop reports that transparency is unavailable. Larger text can make scrollbars appear. Use Tab and Shift+Tab to move between controls. Inside the **mpv.conf** editor, use Ctrl+Tab or Ctrl+Shift+Tab to move out of the text box. The desktop manages the title bar. Linux uses a Tk folder browser.

### Where settings are saved

On Windows press **Windows+R**, paste a folder path below and press Enter. Your settings stay with your Windows profile when you move the application. Set them up separately on each computer. Keep the files and screenshots of personal settings private.

| Folder | Contents |
| --- | --- |
| `%APPDATA%\com.edde746\Plezy` | Plezy’s `shared_preferences.json` includes current playback settings and presets. |
| `%LOCALAPPDATA%\Plezy MPV Preset Editor` | `changes.json` holds queued edits, favorites, A/B choices, series settings, startup options, appearance, window position and TailShots settings. `previous-mpv-settings.json` keeps only the previous MPV fields. |

On Linux, open your file manager and enter a folder path below in the address bar. In many file managers, **Ctrl+L** selects the address bar. Each player profile has a separate Companion folder. Keep the folders private. Configured Linux data and configuration folders take precedence over these defaults.

| Linux folder | Contents |
| --- | --- |
| `~/.local/share/com.edde746.plezy/` or the older `~/.local/share/plezy/` | Plezy’s settings, presets and local series information. Companion reads series information without changing the library. |
| `~/.var/app/com.edde746.plezy/data/` | Flatpak’s separate Plezy folder. Access to live playback and screenshot locations depends on sandbox permissions. |
| `~/.config/Plezy MPV Preset Editor/` | Each profile’s subfolder contains `changes.json` and, after saving player changes, `previous-mpv-settings.json`. |
| `~/.local/share/jam-plezy-companion/` | Optional private Tk files. These are separate from your settings. |

## Troubleshooting

| Problem | What to try |
| --- | --- |
| Linux setup cannot download Tk | Install `python3-tk` from your distribution, then repeat setup. The automatic download is designed for Linux systems that use Ubuntu 24.04 packages. System Tk takes priority when available. |
| Linux menu entry does not open | Keep the launcher and App folder together. Repeat setup from the current folder. Confirm that XWayland is available in a Wayland session. |
| The Windows launcher cannot find Python or a file | Extract the entire ZIP. Check that Windows can find your Python installation or uv. With standard Python, run `python -m tkinter` in PowerShell. A [demo window](https://docs.python.org/3/library/tkinter.html) confirms Tk is available. |
| **JAM Plezy Companion is already open** | Press **Alt+Tab** or select Companion on the taskbar. If you are upgrading, close the running copy before starting the new one. |
| Plezy’s preferences are missing | Open Plezy once under the same account, close it and reopen Companion. |
| **Launch Plezy** cannot find the player | Open Plezy yourself if you installed it outside its usual folders. On Linux, you can also start Companion from Terminal with `JAM_PLEZY_EXECUTABLE="/full/path/to/Plezy.AppImage" "./JAM Plezy Companion.sh"`. Replace the example path with the actual launcher. Use the native Linux package if a sandbox blocks access. |
| **Live switching setup pending** | Click **Launch Plezy** and confirm the restart when ready. If you manage your own `input-ipc-server` setting, resolve that conflict before enabling live switching. |
| **Preset partially applied** | Check the options listed. Reopen the video for settings that cannot change during playback. Use Plezy’s controls for HDR and HDR tone mapping. On Linux, Plezy also manages video output and display color settings. |
| A series is missing | Wait for the name in the playback bar. Check that live switching is on and the relevant override is off. Some videos have no matching local episode information. |
| Changes conflict | Copy unsaved text and keep a private copy of both settings folders. Close Plezy and retry. **Reload** can discard the queue if you prefer Plezy’s saved version. Reopen Companion after another program changes its settings file. |
| Settings cannot be read | Close both programs. Keep the damaged file for recovery. Restore a known-good copy of the affected file. If only `changes.json` is damaged, renaming it lets Companion start with fresh local choices. Keep the original for recovering queued edits. Never replace the full Plezy preferences with the MPV-only backup. |
| TailShots skips a file | Start watching first. Look for a new name like `Episode [0-12-34.567].png`. JPG, JPEG, PNG, WebP, JXL and AVIF are supported. Files must finish saving. |
| TailShots stops during deletion on Linux | Check the screenshot folder for a hidden `.tailshots-` recovery folder before removing anything. |
| A transfer fails | Check the device name, Tailscale and Taildrop. Reported failures retry after 15 seconds. After a 60-second timeout the file stays on your PC. Check the receiver before sending it again manually. |
| A theme is missing | Extract a fresh copy of the complete application. If the theme catalog is missing or invalid, System Default is used. Restoring the catalog and restarting restores the saved theme unless you chose another. |
