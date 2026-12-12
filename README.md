# JAM Plezy Companion

## Overview

JAM Plezy Companion lets you switch playback presets while watching a video in Plezy. It can remember your picture and subtitle settings for each series, keep favorite presets in a floating window, and send new screenshots to another device with TailShots.

## System Requirements

- A Windows computer with Plezy installed.
- Python 3.10 or newer with Tcl/Tk (Tkinter). The launcher looks for Python through `uv`, `pyw.exe` or `pythonw.exe`.
- For TailShots transfers, Windows PowerShell and Tailscale with Taildrop available on the receiving device.

## Installation

1. Open Plezy at least once under your Windows account so it can create its settings file. Close Plezy before setting up live switching.
2. Install Python with Tcl/Tk if you do not already have it. If you use `uv`, run `uv python install 3.13` in PowerShell.
3. Open the [JAM Plezy Companion repository](https://github.com/JramJAM/JAM-Plezy-Companion). Choose **Code** → **Download ZIP**, then right-click the downloaded file and choose **Extract All**. Keep the launcher and the `App` folder together.

If you already use Git for Windows and GitHub CLI, you can get the same files from PowerShell instead. Sign in with an account that has access to the repository.

```powershell
gh auth login --hostname github.com --git-protocol https
gh auth setup-git --hostname github.com
gh repo clone JramJAM/JAM-Plezy-Companion
Set-Location JAM-Plezy-Companion
```

## Getting Started

1. Double-click **JAM Plezy Companion.cmd** in the project folder. From PowerShell in the same folder, run `& '.\JAM Plezy Companion.cmd'`.
2. Select **Conf Edit**. If the bottom bar shows **Enable live switching**, click it.
3. Click **Launch Plezy**. If Plezy is already running, finish any current playback before confirming the restart.
4. Play a video in Plezy. In **Conf Edit**, double-click a saved preset to apply it. If your list is empty, choose **New preset**, give it a name, edit its settings and click **Use preset**.

## How to Use

- **[Conf Edit](App/README.md#conf-edit)** lets you create and edit MPV presets. Pick a **Default Preset** for videos without a saved choice.
- **[Floating switcher](App/README.md#floating-preset-switcher)** keeps up to six favorites on top and lets you compare two presets.
- **[Subtitles](App/README.md#subtitles)** adjusts dialogue size and position for one series or all videos.
- **[Per-Show Settings](App/README.md#per-show-settings)** lets you search for a series and change its saved preset or subtitles.
- **[TailShots](App/README.md#tailshots)** sends new screenshots to a Tailscale device you choose. Use **Dry run** to check the folder without transferring files.
- **[Themes](App/README.md#themes)** follows Windows by default. You can also choose one of 22 bundled themes.

### What stays on each computer

Your presets and TailShots destination stay in your Windows profile. Set up live switching and TailShots separately on each computer. Keep settings files and screenshots that show personal details private.

| Local data | Location or setup |
| --- | --- |
| Plezy preferences, MPV presets and media metadata | Plezy's profile under `%APPDATA%\com.edde746\Plezy`, including `shared_preferences.json` and `plezy_downloads.db` |
| JAM Plezy Companion’s pending edits, favorites, show choices, theme and TailShots settings | `%LOCALAPPDATA%\Plezy MPV Preset Editor`, including `changes.json` and the preset backup |
| Screenshots and media | The folder configured in Plezy or TailShots on each computer |

## Troubleshooting

- **The launcher cannot find Python.** Check that Python 3.10 or newer includes Tcl/Tk and that the launcher can find it. With `uv`, run `uv run --locked --python 3.13 python -m tkinter` from the project folder. A small demo window should appear.
- **A message mentions a missing preferences file.** Open Plezy with the same Windows account, close it, then reopen JAM Plezy Companion.
- **Launch Plezy cannot find the player.** The button expects `%LOCALAPPDATA%\Programs\Plezy\plezy.exe`. If you installed Plezy elsewhere, open it yourself.
- **Playback or screenshot settings need attention.** See the [detailed troubleshooting guide](App/README.md#troubleshooting).
