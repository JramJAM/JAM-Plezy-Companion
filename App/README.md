# JAM Plezy

Conf Edit is a Windows editor for Plezy’s MPV presets. Launch **JAM Plezy.cmd** to open **Select Module**. Select **Conf Edit** in the left sidebar to access your current configuration and saved Plezy presets. You can return to **Select Module** while Conf Edit continues monitoring playback. It uses Python 3.10 or newer with Tkinter and works with Python installed through `uv`.

Open **Themes** beside the sun/moon button to see the Appearance cards. Select a card to apply its colors immediately to the editor and floating switcher. JAM Plezy remembers the selection between launches. **System Default** follows the Windows app mode and accent. Under System Default, the sun/moon button can switch modes for the current session. Selecting System Default again resumes following Windows.

A named theme keeps its own palette when Windows changes mode. The sun (☀) or moon (☾) shows its appearance. A single-variant theme disables the mode button. Families that supply both variants also offer an **Automatic** card that follows Windows. Windows text scaling and contrast themes apply across all choices. Turning off a contrast theme restores the selected palette. The switcher uses full opacity when Windows disables transparency or enables high contrast.

The app ships with Personal Theme Library 1.0.0 in `App/ThemeLibrary/`. To adopt a compatible library update, validate it with the shared library’s `node tools/library.mjs check`, then copy its `catalog.json`, `schema/` and `themes/` into that directory. The picker reads the packaged catalog in display order. Missing or unsupported palettes fall back to System Default.

- Start a video in Plezy. In Conf Edit, double-click a preset, or select it and press **Use preset**. You can also press **Enter** with the preset list focused.
- Use **New preset**, **Duplicate**, or **Delete** to manage the library. Rename a preset and edit its `mpv.conf` text in the right pane. **Save preset** applies changes to the active preset while a video plays. **Use preset** saves the edit and selects that preset. Deleting the selected preset keeps its values under **Current configuration**.
- If the status says live switching is off, choose **Enable live switching**. If Plezy is open when you set this up, use **Launch Plezy** for the one-time restart. After setup, the same connection is available each time playback starts.

The three checkboxes below **Launch Plezy** at the bottom of the shared sidebar control whether JAM Plezy starts Plezy when it opens, and whether Conf Edit opens the floating switcher or minimizes the main window when it detects Plezy. The settings are saved between launches. Either **Launch Plezy** button uses the same settings, including after a confirmed restart.

## Remember a preset for each show

With live switching enabled, play an episode and choose a preset in Conf Edit. The editor, favorite buttons, and A/B Toggle all remember the last preset you chose for that series. When you play another episode or season of the same show, Conf Edit selects its remembered preset automatically. Pick a different preset during playback to change the association.

The playback status displays the series name when Conf Edit matches the current stream or file to an episode in Plezy’s local metadata. Choose **Default Preset** in Conf Edit to select a fallback while browsing or playing a show, movie, or stream without a saved preset. A playing or paused show with a saved preset uses its own choice. **No default** leaves the current preset selected. Conf Edit’s **Global Override** takes precedence over both automatic choices. Keep Conf Edit running for automatic switching.

The playback status, **Reload**, and the live switching button stay at the bottom of the window beside **Per-Show Settings**. Opening Per-Show Settings hides the playback bar until you return to another module.

## Per-Show Settings

Open **Per-Show Settings** in the bottom-right corner of the main window to search remembered series. Select a show to save or clear its preset or subtitle position and size independently, including while another series is playing. Global overrides stay in effect until switched off. Clearing a show’s preset returns it to the configured default, and clearing its subtitle settings returns control to the player and active preset.

Both floating switcher layouts display the selected preset and subtitle sources separately. **This show**, **Default**, **Global**, and **Current selection** identify the preset choice. The subtitle line shows position and size for a show or global override, or identifies player/preset settings when no subtitle override applies.

## Floating preset switcher

Select a saved preset and click **Add favorite**. You can pin up to six presets. Open **Floating switcher** for a small window that stays on top even when the editor is minimized. Click a favorite to apply its saved settings. The selected preset is highlighted and the window shows its playback status.

Choose **Compact mode** to keep the active preset, playback status, favorite buttons, and A/B toggle in a smaller always-on-top window. Choose **Full switcher** to edit the A/B pair or adjust switcher settings. Conf Edit remembers which view you used.

The **Opacity** slider at the bottom right of the full switcher changes both views from 20% opacity to fully opaque at 100%. Conf Edit remembers the setting between launches.

Enable **Global shortcuts** in the switcher to use **Ctrl+Shift+F1** through **Ctrl+Shift+F6** while Plezy has focus. Each favorite keeps its assigned key until you remove it. Conf Edit shows unavailable combinations and leaves their buttons usable. Favorites and the shortcut preference are saved in Conf Edit. JAM Plezy registers shortcuts while its live connection detects a playing or paused video and releases them when playback ends or the connection closes.

### A/B Toggle

Pick two different saved presets in **A/B Toggle**. Click **Switch to A** or **Switch to B** to alternate between them on the current video. The switcher shows which side is selected. If a different preset is selected when you start comparing, the first switch selects A.

Click **Global key…**, press a key or key combination, then click **Save key**. Use **Turn off** in the same dialog to release it. The shortcut works during playing or paused video, including when Plezy has focus and the switcher is hidden. A plain key such as **J** acts as the shortcut system-wide during that time. Conf Edit remembers the pair and key between launches and shows when Windows reserves a shortcut or another app has already registered it.

**Preset active in playback** means the live switch completed. MPV can reject a setting or require it before opening a video. For those settings, Conf Edit lists the options it could not apply live. Plezy manages HDR enablement and its HDR tone-mapping setting through its own controls.

Conf Edit saves changes to its local journal immediately. When Plezy is open, Conf Edit applies the selected settings through MPV’s local connection and writes the preference changes to Plezy after it closes. Keep Conf Edit open for that sync, or open Conf Edit again while Plezy is closed. If Plezy changed the same settings in the meantime, Conf Edit keeps your queued changes and reports the conflict.


## Subtitles

Open **Subtitles** while a recognized episode is playing with live switching enabled. Choose **Bottom**, **Middle**, or **Top**, adjust dialogue size (50–250%), then click **Apply to this show**. JAM Plezy recalls the settings across episodes and restarts. **Use player settings** removes the show's override and returns control to Plezy and the active Conf Edit preset. These controls target the primary text subtitle track. Bitmap subtitles and explicitly positioned ASS signs can render differently.

Enable **Global Override** to use one subtitle position and size for every video. Use **Apply globally** to update them. Turning the checkbox off resumes per-show settings. JAM Plezy remembers the checkbox and global settings separately from each show.

Conf Edit’s **Global Override** keeps the currently active preset across shows. Selecting another preset while it is enabled changes playback without changing any show’s remembered preset. Turning it off resumes preset recall for the current series. Both switcher views expose separate **Preset Global Override** and **Subtitle Global Override** checkboxes.

## TailShots

Choose **TailShots** from the sidebar or **Select Module**. Enter the destination Tailscale hostname on each computer and choose the folder to watch. A blank folder follows Plezy’s screenshot directory when the watcher starts. **Start watching** saves both choices and starts Plezy if needed. The watcher continues while you use other modules. Stop watching before changing the device or folder.

Existing files are skipped. New Plezy screenshots named like Episode [0-12-34.567].png are sent once stable. JPG/JPEG, PNG, WebP, JXL, and AVIF are supported. Failed transfers are retried. **Dry run** lists matching files without sending or launching Plezy. Closing JAM Plezy stops the watcher after any active transfer finishes.

Enable **Start TailShots watching when Plezy opens** at the bottom of the sidebar to start the watcher with your saved destination and folder whenever JAM Plezy detects Plezy. **Delete after sending** in TailShots removes the local screenshot five seconds after Taildrop reports success. Both choices are remembered and default to off. Changing deletion affects future successful sends. Dry runs and failed sends keep the original file.

TailShots keeps Plezy’s original filenames. Existing filenames and names already handled during this watcher session are skipped, even if a file is removed and recreated. Skipped screenshots are kept for manual handling. Distinct timestamped captures continue to send one at a time.
