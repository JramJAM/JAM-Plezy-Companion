# JAM Plezy Companion

## Overview

JAM Plezy Companion lets you switch picture settings while watching a video in [Plezy](https://plezy.app/) on Windows. Compare two presets on the same scene. Once Companion recognizes the series, it remembers your choice for the next episode.

You can also adjust subtitles for each series, keep favorites in a floating window and send new screenshots to another device with **TailShots**.

Install Plezy separately from JAM Plezy Companion. The source code for the Plezy player is available on GitHub at [edde746/plezy](https://github.com/edde746/plezy).

[Installation](#installation) · [Getting Started](#getting-started) · [How to Use](#how-to-use) · [Troubleshooting](#troubleshooting) · [Full feature guide](../App/README.md)

## System Requirements

- A Windows PC with [Plezy](https://github.com/edde746/plezy#download).
- Python 3.10 or newer with Tcl/Tk (Tkinter).
- For **TailShots**, Windows PowerShell on your PC. To send files, run [Tailscale with Taildrop](https://tailscale.com/docs/features/taildrop) on both of your devices.

## Installation

1. Open Plezy once to create your settings, then close it.
2. If you need Python, choose a Windows installer from [Python.org](https://www.python.org/downloads/windows/). Keep Tcl/Tk enabled and choose the option to add Python to PATH if offered. If you already use [uv](https://docs.astral.sh/uv/guides/install-python/), you can run `uv python install 3.13` in PowerShell instead.
3. Open the [latest release](https://github.com/JramJAM/JAM-Plezy-Companion/releases/latest). Under **Assets**, download the file ending in **-Windows.zip**.
4. Right-click the ZIP file and choose **Extract All**. Keep **JAM Plezy Companion.cmd** and the **App** folder together.

## Getting Started

### Connect to Plezy

1. In the extracted folder, double-click **JAM Plezy Companion.cmd**. Select **Conf Edit**.
2. Click **Enable live switching** at the bottom. Skip this step if you see **Disable live switching**.
3. Click **Launch Plezy** and play a video. If prompted to restart Plezy, finish watching first. Restarting closes the current video.

### Try your first preset

A **preset** is a saved group of settings for MPV, Plezy’s video player. If you already have presets, double-click one to apply it.

If you see only **Current configuration**, try this comparison.

1. Select **Current configuration** and click **Duplicate**. Name the copy and click **Save preset** to keep your starting settings.
2. Click **Duplicate** again and give the second copy a different name.
3. Toggle **Deband** to compare how [debanding](https://mpv.io/manual/stable/#options-deband) smooths bands of color in skies and shadows. Leave the number fields blank for MPV’s defaults, then click **Use preset**.
4. Double-click each preset to compare the same scene. A dot marks the selected preset. Look for **Preset active in playback** in the bottom bar.

> **Close Plezy first when you finish watching.** Companion saves edits locally and writes them to Plezy’s settings after Plezy closes. If you closed Companion first, reopen it while Plezy is closed.

## How to Use

### Remember settings for a series

1. Play an episode and wait for the series name in the bottom bar.
2. In **Conf Edit**, leave **Global Override** off and double-click a preset. Companion remembers your last choice for that series.
3. In **[Subtitles](../App/README.md#subtitles)**, leave **Global Override** off, choose a position and size, then click **Apply to this show**.

In **Conf Edit**, choose a **Default Preset** for videos without a saved choice. In **[Per-Show Settings](../App/README.md#per-show-settings)**, you can change or clear the preset and subtitles separately.

The two **Global Override** controls work independently. You can use one subtitle size across all videos while keeping each series’ picture settings. Turn the override off to resume your saved choices.

### Switch presets during playback

| Task | What to do |
| --- | --- |
| Edit a preset | Click it once in **[Conf Edit](../App/README.md#conf-edit)**. **Save preset** updates it, including during playback if it’s active. **Use preset** saves and switches to it. |
| Keep favorites handy | Select a preset, click **Add favorite** and open **[Floating switcher](../App/README.md#floating-preset-switcher)**. You can pin up to six. |
| Compare two presets | In the full switcher, choose two presets under **[A/B Toggle](../App/README.md#ab-toggle)**. Click **Switch to A** or **Switch to B**. |
| Switch with the keyboard | Enable **Global shortcuts** in the switcher. Use **Ctrl+Shift+F1** through **Ctrl+Shift+F6** while a video is playing or paused. |

### Send screenshots with TailShots

1. Open **[TailShots](../App/README.md#tailshots)** and enter the receiving device’s Tailscale name. Leave the folder blank to watch Plezy’s screenshot folder or choose one with **Browse…**.
2. Select **Dry run**, click **Start watching** and take a new screenshot in Plezy. Look for **Would send** in the log. Existing files are skipped.
3. Click **Stop watching**, clear **Dry run** and click **Start watching** again. Take a new screenshot to send it.

Leave **Delete after sending** off to keep local copies. If enabled, it removes each local screenshot five seconds after a successful transfer.

### Change the appearance

Open **[Themes](../App/README.md#themes)** in the upper right. **System Default** follows Windows and lets you switch modes for the current session with the sun or moon button. You can also choose from 22 built-in themes.

### Where your settings are saved

Your presets and TailShots destination stay in your Windows profile. Set them up separately on each computer. Keep these files private and hide personal details in screenshots you share.

| Saved information | Folder |
| --- | --- |
| Plezy presets and current playback settings | `%APPDATA%\com.edde746\Plezy` |
| Pending edits, preset backup, favorites, series settings, theme and TailShots destination | `%LOCALAPPDATA%\Plezy MPV Preset Editor` |

## Troubleshooting

| Problem | What to try |
| --- | --- |
| The launcher can’t find Python | Check that Windows can find `uv`, `pyw.exe` or `pythonw.exe`. With standard Python, run `python -m tkinter` in PowerShell. A [demo window](https://docs.python.org/3/library/tkinter.html) confirms Tkinter works. |
| Plezy’s preferences are missing | Open Plezy under the same Windows account, close it and reopen Companion. |
| **Launch Plezy** can’t find the player | Open Plezy yourself if it’s installed outside `%LOCALAPPDATA%\Programs\Plezy`. |
| **Live switching setup pending** | Click **Launch Plezy** and confirm the restart when you’re ready to close playback. |
| **Preset partially applied** | Check the listed settings. Try reopening the video to apply options that can’t change during playback. |
| A series isn’t remembered | Check that its name appears in the bottom bar and the relevant **Global Override** is off. |

See the [detailed troubleshooting guide](../App/README.md#troubleshooting) for conflicting edits, screenshot filenames and transfer retries.
