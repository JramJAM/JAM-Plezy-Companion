# JAM Plezy Companion

## Overview

JAM Plezy Companion lets you change picture settings and subtitles while you watch a video in [Plezy](https://github.com/edde746/plezy). Save a picture setup as a **preset**, compare two presets on the same scene, or give one movie larger subtitles. Companion can remember settings across episodes when it recognizes the series.

**[Download Companion for Windows or Linux](https://github.com/JramJAM/JAM-Plezy-Companion/releases/latest)** - **[Get the separate Plezy player from edde746](https://github.com/edde746/plezy/releases/latest)**

Choose **Conf Control** for picture presets or **Subtitles** for dialogue position and size. You can click anywhere in either row. The tabs along the top let you switch pages without closing the editor.

![Select Module with the Conf Control and Subtitles rows together in one box](docs/screenshots/modules.png)

The screenshots show the Windows app in dark mode with sample settings and simulated playback. Linux uses the same pages with different shortcut options.

## System Requirements

- **Both systems** need Plezy and Python 3.10 or newer with Tk, the window toolkit included with many Python installations. Companion uses the player built into Plezy. You don't need to install a separate MPV player.
- **Windows** needs an installed Python that the launcher can find through the Python launcher, PATH or uv.
- **Linux** needs a graphical desktop with X11 or XWayland. Use Wayland with XWayland for playback because [Plezy 2.26 needs Wayland for video](https://github.com/edde746/plezy/blob/2.26.0/linux/runner/my_application.cc). GTK 3 support lets Companion follow desktop colors and fonts.

## Installation

### Windows

1. Open [Plezy's latest release](https://github.com/edde746/plezy/releases/latest). Under **Assets**, download and run `plezy-windows-installer.exe`. Open Plezy once, then close it so it can save its settings.
2. If needed, install [Python for Windows](https://www.python.org/downloads/windows/). Keep Tcl/Tk enabled and add Python to PATH if offered.
3. Open [Companion's latest release](https://github.com/JramJAM/JAM-Plezy-Companion/releases/latest). Under **Assets**, choose the **JAM Plezy Companion Windows ZIP**. Skip the source code archives.
4. Right-click the ZIP, choose **Extract All**, and open the extracted **JAM Plezy Companion** folder. Double-click **JAM Plezy Companion.cmd**. Keep the launcher beside the **App** folder.

### Linux

1. Install the package for your distribution from [Plezy's latest release](https://github.com/edde746/plezy/releases/latest). Open Plezy once and then close it.
2. Install Python 3 and Tk using your distribution's package manager. On Ubuntu the Tk package is `python3-tk`. For optional desktop integration, install `python3-gi` and `gir1.2-gtk-3.0`. On compatible Ubuntu-based systems, setup can download a private copy of Tk if it is missing.
3. Under **Assets** on [Companion's latest release](https://github.com/JramJAM/JAM-Plezy-Companion/releases/latest), choose the **JAM Plezy Companion Linux tar.gz**. Extract the entire archive to a folder you want to keep.
4. Open a terminal in the folder containing **JAM Plezy Companion.sh** and **App**. To add Companion to your applications menu, run these commands.

   ```sh
   chmod +x "JAM Plezy Companion.sh"
   "./JAM Plezy Companion.sh" --setup
   ```

5. Open **JAM Plezy Companion** from Applications or run `"./JAM Plezy Companion.sh"` in that folder. If asked, choose the Plezy installation you use. To locate its `shared_preferences.json`, see [Where settings are saved](#where-settings-are-saved).

Run setup again after moving the folder. To remove just the menu entry, run `"./JAM Plezy Companion.sh" --remove-menu`.

### Upgrading an existing copy

1. Stop any automatic screenshot transfers in the older copy. On Linux, remove any desktop shortcut pointing to the old launcher before moving it.
2. Close Plezy first. Wait for **Presets are saved to Plezy** in Companion, then close Companion. Resolve any conflicts before upgrading.
3. Back up both [settings folders](#where-settings-are-saved) privately. If you replaced the theme collection, also keep a copy of `App/modern-color-schemes.json`.
4. Extract the new download into a **fresh folder** under the same account. Open the Windows launcher or repeat Linux setup. Recreate any desktop shortcut using the new location.
5. Check your presets, favorites and series choices before removing the old copy. The offline manual and its pictures are in `App/README.md` and `App/docs/screenshots`. Use a Markdown viewer to see the pictures.

## Getting Started

### Make subtitles easier to read

1. Open Companion. Click **Enable live switching** at the bottom. If the button says **Disable live switching**, leave it enabled.
2. Click **Launch Plezy**. If Plezy is already running, confirm a restart when you are ready to interrupt playback. On Linux, close Plezy yourself when prompted. Companion waits up to a minute and reopens it.
3. Play a video and select a subtitle track in Plezy. Leave Companion open. Look for **Preset active in playback** at the bottom.
4. Open **Subtitles**. Leave **Global Override** unchecked. Choose **Middle**, drag **Dialogue size** to 135%, and click the blue Apply button. The **Scope** panel tells you which videos the change affects.

To undo a local choice, click **Use player settings**. You can keep the video paused while adjusting it.

**When you finish watching, close Plezy first.** Companion queues preset edits while the player runs and writes them to Plezy when it closes. If you closed Companion first, reopen it while Plezy is closed so pending edits can be saved.

## How to Use

### Subtitles

![Subtitles with Middle selected at 135 percent and Global Override off for one video](docs/screenshots/subtitles.png)

Choose **Bottom**, **Middle** or **Top**. Move the slider from 50% to 250%, then check the button label before applying.

| Button | Where the change applies |
| --- | --- |
| **Apply to this video** | Companion remembers the choice for this identifiable video. Other videos keep their own settings. |
| **Apply to this show** | Companion recognizes the series and uses the choice for its episodes. |
| **Apply for now** | Companion cannot reliably identify the video. The choice lasts for this playback only. |
| **Apply globally** | With **Global Override** on, the same choice applies across videos. Turn it off to resume individual settings. |

Drag the vertical line beside **Scope** to resize the panel. Companion remembers the width. With the divider focused, use the left and right arrow keys to move it. **End** restores the compact width and **Home** gives Scope the most room.

These controls adjust the primary subtitle track. Some subtitles have fixed positions. Picture-based subtitles such as PGS can extend beyond the edges when enlarged. Reduce the size or try **Middle** if part of a caption disappears.

### Conf Control

A preset is a named set of instructions for Plezy's video player. For example, if a sky shows visible bands of color, try comparing the original picture with a copy that has **Deband** enabled.

1. Select **Current configuration** or another starting point. Click **Duplicate**, enter a unique name, and click **Save preset**.
2. Select the copy, enable **Deband**, and choose **Use preset**. Leave the number fields blank to use MPV defaults. The fields and the matching lines in the editor update together.
3. Double-click a saved preset to switch to it. A dot and the **Selected for Plezy** line identify the active preset. A single click opens a preset for editing, so the highlighted row can differ from the active preset.

![Conf Control showing a preset library, the mpv.conf editor and Deband settings](docs/screenshots/presets.png)

| Action | What it does |
| --- | --- |
| **+ New preset** | Start with a blank configuration. Enter one `option=value` per line. A line starting with `#` is a comment. |
| **Save preset** or **Ctrl+S** | Save your edits. Editing the active preset also updates the active settings. |
| **Use preset** or **Ctrl+Enter** | Save and select the preset. Pressing Enter in the list uses a saved preset. |
| **Add favorite** | Put a saved preset in one of six switcher slots. A star marks each favorite. |
| **Delete** | Confirm removal of the preset. The active picture settings can remain under **Current configuration**. |

Inside **mpv.conf**, use **Ctrl+A** to select all, **Ctrl+V** to paste and **Ctrl+Z** to undo. Use **Ctrl+Tab** or **Ctrl+Shift+Tab** to leave the text editor. When switching away from unsaved edits, you can save, discard or cancel.

### Per-Show Settings

With live switching enabled, play an episode and wait for the series name. Companion uses Plezy's local episode information to recognize a series. Leave **Global Override** off in **Conf Control** and use a preset to associate it with the show. Choose **Apply to this show** in **Subtitles** to remember dialogue settings separately.

Open **Per-Show Settings** in the top row, search for a series and select it. The right side lets you save or clear the preset and subtitles independently, even when you're watching something else.

![Per-Show Settings with three sample series and separate preset and subtitle controls](docs/screenshots/shows.png)

**Default Preset** in Conf Control supplies a fallback when a video has no associated show preset or playback ends. **No default** keeps the current selection. Conf Control's **Global Override** keeps your selected preset across videos. The subtitle override is independent.

### Compare presets while watching

Click **Floating switcher** to keep a small control window available while the editor is minimized. Select two different saved presets under **A/B Toggle**, then click **Switch to A** or **Switch to B** to compare them on the same scene.

![Full switcher with a preset pair, three favorites and independent overrides](docs/screenshots/switcher.png)

- **Favorites** let you switch directly. Enable **Global shortcuts** on Windows or **In-app shortcuts** on Linux for **Ctrl+Shift+F1** through **Ctrl+Shift+F6**.
- **A/B** has its own shortcut. Click **Global key...** or **In-app key...**, press a combination and select **Save key**. Select **Turn off** to release it. Recording Tab or Esc requires the extra checkbox.
- **Compact mode** keeps the favorites, comparison button and both overrides visible. Choose **Full switcher** to change the pair or adjust **Opacity**.

![Compact switcher with the active favorite checked](docs/screenshots/compact.png)

Shortcuts require a playing or paused video that Companion can detect. Windows global keys work across applications. Choose a combination you rarely use. Linux in-app keys require focus in Companion or the switcher.

#### Linux desktop shortcuts

To switch while Plezy has focus, save an A/B key and pair first. If **Set Ctrl+Alt+B for Plezy...** appears, click it and confirm. The desktop reserves this key even while Companion is closed. Keep Companion running during playback. Use **Remove desktop Ctrl+Alt+B...** before moving the launcher.

Alternatively, add a custom shortcut in your desktop's keyboard settings. Enter the full launcher path in double quotes followed by a space and `--compare` or `--favorite 1`. Replace 1 with a slot from 1 to 6. Keep a comparison key saved for A/B or enable in-app shortcuts for favorites.

### Startup and themes

Open **Startup options** to launch Plezy when Companion opens, open the floating switcher when Plezy starts, or minimize Companion when Plezy starts. Resize and move the editor before closing it to remember the window placement.

Click the **palette icon** beside the sun or moon at the upper right. Choose **System Default** or one of 22 included themes. Use the arrow keys and Enter to select a card. A check marks the saved choice. Choose **Done** or press Esc to close the picker.

![Dark theme picker with System Default checked and a selection of light and dark previews](docs/screenshots/themes.png)

With a custom theme selected, click the sun or moon once to restore **System Default**. In System Default, click it to switch light or dark mode for this session. Selecting System Default again clears the temporary choice. High contrast takes priority, and the switcher stays opaque when transparency is unavailable.

### Where settings are saved

Keep these folders private. Plezy's `shared_preferences.json` holds player settings and presets. Companion's `changes.json` holds pending edits and local choices. Each computer keeps its own settings.

| System | Plezy | Companion |
| --- | --- | --- |
| Windows | `%APPDATA%\com.edde746\Plezy` | `%LOCALAPPDATA%\Plezy MPV Preset Editor` |
| Linux | `~/.local/share/com.edde746.plezy/` or `~/.local/share/plezy/` | A folder for each profile inside `~/.config/Plezy MPV Preset Editor/` |

On Windows, press **Windows+R**, paste a folder path and press Enter. On Linux, press **Ctrl+H** in the file manager to show hidden folders. Flatpak keeps separate data under `~/.var/app/com.edde746.plezy/data/`. Custom Linux data and configuration locations take precedence.

## Troubleshooting

| Problem | What to try |
| --- | --- |
| Companion won't start | Extract the entire archive. Keep **App** beside the launcher. On Windows, run `python -m tkinter` to check for a Tk window. On Linux, install `python3-tk` and repeat setup. |
| Plezy settings are missing | Open and close Plezy under the same account. Check the selected profile. If **Launch Plezy** cannot find your installation, open the player yourself. |
| **Live switching setup pending** | Choose **Launch Plezy** and complete the restart. If you already manage `input-ipc-server`, resolve that conflict before turning on live switching. |
| Subtitle controls are unavailable | Enable live switching, restart Plezy if prompted, then open a video. A recognized series is optional. Select a visible subtitle track in Plezy to see changes. |
| **Preset partially applied** | Check the listed options. Reopen the video for changes that require a fresh start. Use Plezy's own controls for HDR. On Linux the player also manages video output and display colors. |
| A show or a saved video choice is missing | Check the override switches. Plezy's local information may be incomplete. A different file, server or playback method can give the same movie a different identity. |
| A panel is outside the window | Maximize the window or use its scrollbars. On the Subtitles divider press **End** to reset Scope. Larger desktop text can require extra space. |
| A shortcut fails or the switcher disappears | Check the combination and video status. On Linux, check keyboard focus. Some desktops keep full-screen video above other windows. Try windowed playback. |
| Changes conflict | Copy unsaved text and back up both settings folders. Close Plezy and retry. Use **Reload** only if you're ready to discard pending edits in favor of the saved settings. |
| Settings cannot be read | Close both programs and keep the damaged files for recovery. Restore a known-good backup. If only `changes.json` is damaged, renaming it starts a fresh local profile. Keep the original for queued edits. The file `previous-mpv-settings.json` contains only MPV fields and cannot replace Plezy's full preferences. |
