# Repository Guidelines

## Project structure

JAM Plezy Companion is a Windows desktop app built with Python 3.10+ and Tkinter. Keep the launcher in the repository root and implementation files in `App/`. The main user guide is in `.github/README.md` and the full feature guide is in `App/README.md`. Keep repository tools under `.github/tools/`. The Python project, lockfile and local virtual environment belong in `App/`. From the root, use `uv sync --project App --locked` to set up the development environment.

- `editor.py` owns the main window, module navigation, floating switcher, and playback polling.
- `live.py` applies settings to MPV. `windows.py` handles process discovery, named pipes, and global shortcuts.
- `presets.py` owns persistent settings and queued preference writes. `shows.py` identifies series from Plezy’s local cache. `show_library.py` edits their saved associations.
- `screenshots.py` controls TailShots. `Watch-PlezyScreenshots.ps1` watches and sends files. It loads `TailShotsDeletion.cs` at runtime for delayed deletion.

## Running and testing

Run `& '.\JAM Plezy Companion.cmd'` from PowerShell at the repository root. The launcher finds a Tk-enabled Python installation through `uv`, `pyw`, or `pythonw`. There is no separate build step.

For an isolated editor smoke test, close any running JAM Plezy Companion instance and use disposable preferences:

```powershell
$fixture = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid()))
$prefs = Join-Path $fixture.FullName 'prefs.json'
'{}' | Set-Content -Encoding ascii $prefs
& '.\JAM Plezy Companion.cmd' --fixture $prefs (Join-Path $fixture.FullName 'changes.json')
```

The fixture starts with an empty preset library and simulates Plezy being closed. For playback changes, exercise idle, playing, and paused states. Check both switcher layouts and verify that changing one module’s global override preserves the other module’s saved show settings. Test TailShots with **Dry run** and a temporary screenshot folder.

### Temporary test files

Always delete all temporary files and folders you create for testing, including the fixture directory above and any temporary screenshots, logs, or test output. Clean up after testing even if a test fails or is interrupted. Wait for any test processes using those files to exit, then verify cleanup. Preserve pre-existing files and user data. If cleanup fails, report the remaining paths and the reason.

## Coding conventions

Use four-space indentation, `snake_case` for Python functions and variables, and `PascalCase` for classes. Keep Tk widget updates on the UI thread. Route preference changes through `Store` to preserve atomic writes and conflict handling. Run the Windows appearance tests with `python -B -m unittest discover -s App/tests -v`. Use the system resources in `App/appearance.py` for new controls. There is no configured formatter, linter, or coverage threshold.

## Commits and pull requests

Use short, imperative subjects such as `Restore the default preset after playback`. In pull requests, describe the user-visible change and the checks performed. Identify fixture versus live playback results, link a relevant issue when available, and include a screenshot for layout changes.

## Automatic Git synchronization

For the owner's development checkouts of `JramJAM/JAM-Plezy-Companion`, the user explicitly authorizes automatic fetches, safe fast-forwards and ordinary pushes of reviewed, validated project commits to **public `main`**. This permission covers only this project and branch. Respect any request to keep a change local. Contributors use their own workflow.

Run the steps below from the project root. Use GitHub CLI authenticated as the owner and keep credentials in the local credential manager. If Git lacks an identity, set a repository-local name and ID-based GitHub no-reply address using the authenticated account. Make sure git, gh and Python are on PATH. Review and install the privacy hooks below before the first commit on each computer. After a fast-forward that updates the guard, review and refresh the installed hooks before committing or publishing.

1. **At task start**, check `git status --short --branch` and run `python -I -B .github/tools/sync_main.py`. This checks the repository identity, public visibility, both origin URLs, the upstream branch and the public history. It fetches main and fast-forwards a clean checkout when behind. If ahead, validate pending commits and follow steps 4 and 5 before adding new work.
2. **Before edits**, use a clean existing commit as the checkpoint. For existing changes, preserve staging and checkpoint eligible work separately after review. Keep unrelated, incomplete or local-only work out of automatic pushes. Never stage everything blindly.
3. **Before committing**, run the relevant tests, check tracked and ignored paths, and review the complete staged diff and commit message. Make focused commits. Verify the privacy hooks below on every computer.
4. **Before publishing**, run the sync command again. Inspect `git log --format=fuller -p -m origin/main..HEAD` and the changed paths in every outgoing commit, including intermediate changes later removed. Review locally without printing sensitive values. Check for credentials, personal information, preset data, device details, media and runtime files. Automatic sync requires GitHub no-reply addresses for both the author and the committer of every outgoing commit. If any commit is unsafe or unreviewed, hold the entire push.
5. **At task end**, automatically run `python -I -B .github/tools/sync_main.py --publish <reviewed-full-commit-ID>` with the exact 40-character SHA you reviewed. The helper checks the installed privacy hooks, verifies the public destination again, updates only main to the reviewed commit, then fetches and checks the result. Confirm `git status --short --branch` and zero ahead/behind counts with `git rev-list --left-right --count 'HEAD...@{upstream}'`.

Never publish the local-only `master` branch, its descendants or any tags pointing into that history. Automatic sync excludes all tags. Never mirror refs or bypass hooks. If a check fails, the network is unavailable, a push is rejected, or branches diverge, preserve all work and report the blocker. Retry fetch and review before any subsequent push. Do not force-push, reset, rewrite history, change visibility or delete branches as part of sync.

### Preset and TailShots privacy

Keep real preset names, settings, associations and TailShots destinations out of files, examples, screenshots, paths, commit messages, branches and tags. Use synthetic data for tests. Never print private values in audit output.

On each development computer, review `.github/tools/git_privacy.py` and install its local hooks with `python -I -B .github/tools/git_privacy.py --install` from the repository root. Use Git with configurable hooks (tested with Git for Windows 2.56). Repeat after updating the script or moving the checkout or interpreter. Check `git hook list` for each of `pre-commit`, `commit-msg` and `pre-push`. The installer keeps a separate copy under Git's local directory and preserves the original history safeguard.

Run `python -I -B .github/tools/test_git_privacy.py -v` to test synchronization and the hooks using disposable local repositories. They compare changes with settings on this computer only. Review all outgoing history even when the hooks pass. If a check fails, resolve it before uploading.

## Windows appearance

**System Default** is the initial choice. Follow Windows Personalization for app mode, accent and its variations, native resources and typography. Follow Windows 11 Fluent Design and use native controls wherever practical. Keep the sun/moon button for session-only light and dark switching under System Default. Selecting System Default again must clear that override immediately. Preserve live changes to Windows text scaling, transparency and accessibility in every theme. Windows high contrast temporarily overrides all custom colors without changing the saved choice. Additional independent appearance settings require an explicit request.

**All new UI must use the centralized appearance system in `App/appearance.py`.** Use semantic `Colors` tokens, `Appearance.make` and `Appearance.configure` for classic Tk controls, shared ttk styles, `configure_status` for status pairs and `App/theme_dialogs.py` for prompts. Update any custom drawings, menus, list items, title bars and popups when appearance changes. Check focused, selected, disabled, pressed and hover states on the running UI.

`App/modern-color-schemes.json` is the sole source of custom themes. Keep all definitions in this one bundled file, in collection order. Resolve roles in `App/theme_library.py` and generate cards in `App/theme_picker.py`. Never copy palettes into code, split the catalog, invent shades or add System Default to the JSON. Use only the supplied swatches for custom colors. Save the selected ID through `Store` and preserve it when discarding preset edits. Ordinary Windows mode and accent changes must leave custom themes in place. Test the complete catalog, invalid-file fallback, switching, restart and restoration of System Default with disposable settings.
