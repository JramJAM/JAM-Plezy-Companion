# JAM Plezy

JAM Plezy is a Windows desktop companion for Plezy. It manages MPV presets, remembers subtitle and preset choices per show, and can send screenshots with TailShots. The private development repository belongs to the JramJAM personal account. [GitHub repository](https://github.com/JramJAM/JAM-Plezy) · [Application guide](App/README.md)

Open **🎨 Themes** beside the sun/moon button to choose System Default or any of the 22 bundled themes. The [appearance guide](App/README.md#themes) covers Windows synchronization, accessibility and collection updates.

## Set up another Windows computer

1. Install Git for Windows and GitHub CLI. Open a new PowerShell window. Sign in with an account that has access to the private repository, then clone it once.

   ```powershell
   gh auth login --hostname github.com --git-protocol https
   gh auth setup-git --hostname github.com
   gh repo clone JramJAM/JAM-Plezy
   Set-Location JAM-Plezy
   ```

2. Install Python 3.10 or newer with Tcl/Tk. The launcher supports a Python installation managed by `uv` and a standard Windows installation with `pyw.exe` or `pythonw.exe` available. With `uv`, these commands install an interpreter and verify Tk.

   ```powershell
   uv python install 3.13
   uv run --locked --python 3.13 python -m tkinter
   ```

3. Close the Tk demo window and start the app from the checkout.

   ```powershell
   & '.\JAM Plezy.cmd'
   ```

4. Open the cloned folder as the project in Codex. Set a private or GitHub-provided no-reply Git email for this checkout if the computer's existing author identity would disclose personal details.

The app runs directly from source with the Python standard library, including Tkinter, SQLite and the Windows APIs. The Python manifest and `uv.lock` record the supported Python range and empty third-party dependency set. Windows PowerShell is required for TailShots. Install Plezy on the same computer for playback integration. **Launch Plezy** expects the default per-user installation under `%LOCALAPPDATA%\Programs\Plezy`. To transfer screenshots, install Tailscale, sign in on that computer, enable Taildrop for the destination and save its hostname in **TailShots**.

## Developing on either computer

Use the same development branch on both computers. Codex reads the root project instructions at task start, checks the worktree and fetches the latest branch. It fast-forwards when safe, tests and commits completed changes, checks the repository's private visibility, pushes the intended branch, and verifies its remote commit. An overlapping edit or divergent history may require a decision. Network and sign-in failures leave local commits available for a retry on the next task. [Project instructions](AGENTS.md)

Before switching computers, check that the last task reported a verified push. Uncommitted work and offline commits are available only in the checkout that holds them. The shared branch starts from a reviewed snapshot. The original checkout retains the earlier local history separately for privacy.

Run the test suite from the repository root with a Tk-enabled interpreter.

```powershell
uv run --locked python -B -m unittest discover -s App/tests -v
```

With standard Python, use `python -B -m unittest discover -s App/tests -v`. The tests use disposable settings and exercise real Tk windows. The fixture launch command in the project instructions opens the editor independently of the computer’s Plezy library.

## What stays on each computer

| Local data | Location or setup |
| --- | --- |
| Plezy preferences, MPV presets and media metadata | Plezy's profile under `%APPDATA%\com.edde746\Plezy`, including `shared_preferences.json` and `plezy_downloads.db` |
| JAM Plezy’s pending edits, favorites, show associations, appearance selection, TailShots destination and folder | The local journal and backup under `%LOCALAPPDATA%\Plezy MPV Preset Editor` |
| Screenshots and media | The folder configured in Plezy or TailShots on each computer |
| GitHub and Tailscale sign-ins | Each computer’s local credential store and Tailscale installation |

Configure live MPV switching and the TailShots destination separately on each computer. Keep real device names out of source, examples, tests, commit messages and screenshots. A disposable fixture with an empty JSON object is sufficient for editor development.
