# JAM Plezy Companion

## Overview

JAM Plezy Companion helps you switch MPV playback presets in Plezy, remember subtitle choices for each series and share new screenshots with TailShots. This guide explains how to use each module.

## System Requirements

Use Windows with Plezy and Python 3.10 or newer with Tkinter. TailShots uses Windows PowerShell and needs Tailscale for transfers.

## Installation

Follow the [Windows installation steps](../.github/README.md#installation). Keep the `App` folder next to **JAM Plezy Companion.cmd**.

## Getting Started

1. Double-click **JAM Plezy Companion.cmd** to open **Select Module**.
2. Select **Conf Edit** in the left sidebar to see your current configuration and saved Plezy presets.
3. For changes during playback, click **Enable live switching** if available. Click **Launch Plezy**. If asked to restart Plezy, finish watching or pause at a convenient point first. Restarting closes playback.

You can return to **Select Module** while Conf Edit continues monitoring playback. The four checkboxes below **Launch Plezy** let you start Plezy with JAM Plezy Companion, open the floating switcher, minimize the main window or start TailShots when Plezy opens. Your choices are saved between launches.

## How to Use

### Themes

Open **🎨 Themes** in the upper right, beside the sun/moon button. Choose **System Default** or one of the 22 Modern Color Schemes cards. Each card shows a miniature screen and its palette. A checkmark identifies the saved choice. Click a card or use the arrow keys and Enter to apply it immediately. **Done** or Esc closes the picker. JAM Plezy Companion saves the choice on this computer, separately from your Plezy presets.

**System Default** is selected on first use. It follows the Windows app mode and accent. The sun (☀) indicates light mode and the moon (☾) indicates dark mode. Click the button to switch modes for this session. Select **System Default** again to resume following Windows immediately. Restarting also clears the temporary mode override.

Each custom theme has a fixed light or dark appearance. The sun/moon button shows that appearance and stays disabled while the theme is selected. Ordinary Windows mode and accent changes leave the theme in place. Windows high contrast takes priority, including in previews, and your chosen theme returns when high contrast ends. Text scaling still applies. The switcher uses full opacity and prompts skip dimming when Windows disables transparency or enables high contrast.

The complete collection loads locally from `App/modern-color-schemes.json` at startup. No separate theme app is needed. Replace that file with a compatible version 2 collection and restart to update the cards. If the file or your selected entry is missing or invalid, JAM Plezy Companion uses **System Default**. Fixing the file and restarting restores a previously saved choice unless you have picked another.

Windows controls the folder browser, prompts shown before the editor starts and some window-frame details. Custom title-bar colors depend on Windows 11 support. Tk uses the available Windows color resources and falls back to system colors when the Windows accent API is unavailable.

### Conf Edit

- Start a video in Plezy. In Conf Edit, double-click a preset, or select it and press **Use preset**. You can also press **Enter** with the preset list focused.
- Use **New preset**, **Duplicate**, or **Delete** to manage the library. Rename a preset and edit its `mpv.conf` text in the right pane. **Save preset** applies changes to the active preset while a video plays. **Use preset** saves the edit and selects that preset. Deleting the active preset keeps its values under **Current configuration**.
- In the `mpv.conf` box, enter one `option=value` setting per line. Start a line with `#` to leave a comment or temporarily turn off a setting.

Conf Edit saves changes locally right away. When Plezy is open, Conf Edit applies the selected settings during playback and writes the changes to Plezy’s preferences after it closes. Keep JAM Plezy Companion open until then, or start it again while Plezy is closed.

### Remember a preset for each show

With live switching enabled, play an episode and choose a preset in Conf Edit. The editor, favorite buttons, and A/B Toggle all remember the last preset you chose for that series. When you play another episode or season of the same show, Conf Edit selects its remembered preset automatically. Pick a different preset during playback to change the association.

The playback status displays the series name when Conf Edit matches the current stream or file to an episode in Plezy’s local metadata. Choose **Default Preset** in Conf Edit to select a fallback while browsing or playing a show, movie, or stream without a saved preset. A playing or paused show with a saved preset uses its own choice. **No default** leaves the current preset selected. Conf Edit’s **Global Override** takes precedence over both automatic choices. Keep Conf Edit running for automatic switching.

The playback status, **Reload**, and the live switching button stay at the bottom of the window beside **Per-Show Settings**. Opening Per-Show Settings hides the playback bar until you return to another module.

### Per-Show Settings

Open **Per-Show Settings** in the bottom-right corner of the main window to search remembered series. Select a show to save or clear its preset or subtitle position and size independently, including while another series is playing. Global overrides stay in effect until switched off. Clearing a show’s preset returns it to the configured default, and clearing its subtitle settings returns control to the player and active preset.

Both floating switcher layouts display the selected preset and subtitle sources separately. **This show**, **Default**, **Global**, and **Current selection** identify the preset choice. The subtitle line shows position and size for a show or global override, or identifies player/preset settings when no subtitle override applies.

### Floating preset switcher

Select a saved preset and click **Add favorite**. You can pin up to six presets. Open **Floating switcher** for a small window that stays on top even when the editor is minimized. Click a favorite to apply its saved settings. The selected preset is highlighted and the window shows its playback status.

Choose **Compact mode** to keep the active preset, playback status, favorite buttons, and A/B toggle in a smaller always-on-top window. Choose **Full switcher** to edit the A/B pair or adjust switcher settings. Conf Edit remembers which view you used.

The **Opacity** slider at the bottom right of the full switcher changes both views from 20% opacity to fully opaque at 100%. Conf Edit remembers the setting between launches.

Enable **Global shortcuts** in the switcher to use **Ctrl+Shift+F1** through **Ctrl+Shift+F6** while Plezy has focus. Each favorite keeps its assigned key until you remove it. Conf Edit shows unavailable combinations and leaves their buttons usable. Favorites and the shortcut preference are saved in Conf Edit. JAM Plezy Companion registers shortcuts while its live connection detects a playing or paused video and releases them when playback ends or the connection closes.

#### A/B Toggle

Pick two different saved presets in **A/B Toggle**. Click **Switch to A** or **Switch to B** to alternate between them on the current video. The switcher shows which side is selected. If a different preset is selected when you start comparing, the first switch selects A.

Click **Global key…**, press a key or key combination, then click **Save key**. Use **Turn off** in the same dialog to release it. The shortcut works during playing or paused video, including when Plezy has focus and the switcher is hidden. A plain key such as **J** acts as the shortcut system-wide during that time. Conf Edit remembers the pair and key between launches and shows when Windows reserves a shortcut or another app has already registered it.

### Subtitles

Open **Subtitles** while a recognized episode is playing with live switching enabled. Choose **Bottom**, **Middle**, or **Top**, adjust dialogue size (50–250%), then click **Apply to this show**. JAM Plezy Companion recalls the settings across episodes and restarts. **Use player settings** removes the show's override and returns control to Plezy and the active Conf Edit preset. These controls target the primary text subtitle track. Bitmap subtitles and explicitly positioned ASS signs can render differently.

Enable **Global Override** to use one subtitle position and size for every video. Use **Apply globally** to update them. Turning the checkbox off resumes per-show settings. JAM Plezy Companion remembers the checkbox and global settings separately from each show.

Conf Edit’s **Global Override** keeps the currently active preset across shows. Selecting another preset while it is enabled changes playback without changing any show’s remembered preset. Turning it off resumes preset recall for the current series. Both switcher views expose separate **Preset Global Override** and **Subtitle Global Override** checkboxes.

### TailShots

1. Open **TailShots** and enter the receiving device’s Tailscale name in **Tailscale device**.
2. Choose a folder with **Browse…** or leave the folder blank to follow Plezy’s screenshot directory when the watcher starts.
3. To check which screenshots will be picked up, select **Dry run** and click **Start watching**. This lists new matches without sending files or launching Plezy.
4. To send screenshots, click **Stop watching** if needed, clear **Dry run** and click **Start watching**. TailShots saves the device and folder and tries to start Plezy if needed.

The watcher keeps running while you use other modules. Stop it before changing the device or folder. Closing JAM Plezy Companion stops the watcher after any active transfer finishes.

Enable **Start TailShots watching when Plezy opens** at the bottom of the sidebar to start the watcher with your saved destination and folder whenever JAM Plezy Companion detects Plezy. **Delete after sending** in TailShots removes the local screenshot five seconds after Taildrop reports success. Both choices are remembered and default to off. Changing deletion affects future successful sends. Dry runs and failed sends keep the original file.

TailShots keeps Plezy’s original filenames. Existing filenames and names already handled during this watcher session are skipped, even if a file is removed and recreated. Skipped screenshots are kept for manual handling. Distinct timestamped captures continue to send one at a time.

## Troubleshooting

- **Live switching setup pending.** Choose **Launch Plezy** and confirm the restart when you are ready to close playback.
- **Preset partially applied.** Conf Edit lists options that MPV rejected or could not change during playback. Try reopening the video. Use Plezy’s own controls for HDR and HDR tone mapping. **Preset active in playback** means the live switch completed.
- **Plezy and Conf Edit changed the same settings.** Conf Edit keeps the queued changes and reports a conflict. Only confirm **Reload** if you want to discard the queued changes and use Plezy’s saved settings.
- **TailShots skips screenshots.** Start watching before you take a new screenshot. Check the folder and look for a name like `Episode [0-12-34.567].png`. TailShots accepts JPG/JPEG, PNG, WebP, JXL and AVIF once the file has finished saving.
- **A transfer fails.** Check that Tailscale is running, the receiving device name is correct and Taildrop is available. TailShots retries failed transfers.
