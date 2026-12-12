# Repository Guidelines

## Project structure

JAM Plezy Companion is a Windows desktop app built with Python 3.10+ and Tkinter. Keep the launcher in the repository root and implementation files in `App/`. See `App/README.md` for user-facing behavior.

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

Routine fetches, fast-forwards, focused commits and pushes to the private personal repository `JramJAM/JAM-Plezy-Companion` are authorized on every computer. Use the current development branch and its matching upstream. Keep credentials in the local credential manager.

If Git lacks a commit identity on a new computer, configure a repository-local identity using the authenticated GitHub login and its ID-based GitHub no-reply address. On Windows, a shell opened before GitHub CLI was installed can use `$env:ProgramFiles\GitHub CLI\gh.exe`.

- At task start, inspect `git status --short --branch`, the current branch, its upstream and both fetch and push URLs for `origin`. Confirm they identify the expected repository. Fetch with `git fetch origin`. Compare the branch with its freshly fetched upstream using `git rev-list --left-right --count HEAD...@{upstream}` (quote the revision argument in PowerShell).
- If only behind, fast-forward with `git merge --ff-only '@{upstream}'` when doing so preserves staged, unstaged and untracked work. If only ahead, review the pending commits for validation and privacy and retry their ordinary push. If diverged, or if branch identity or local edits prevent a safe update, preserve all work and report the specific obstacle before integration. For a new intended branch, check the matching remote branch after fetching before setting an upstream. On a detached HEAD, identify the intended branch before changing any refs.
- Use a clean commit as the baseline. If there are pre-existing changes, review them and checkpoint eligible project work separately, preserving staged intent and keeping incomplete, sensitive or unrelated edits out of task commits. Make focused, descriptive milestone commits that provide useful rollback points.
- Validate through the relevant tests and normal entry points. Before committing, review staged paths and the complete staged diff, including already-tracked files. Before pushing, inspect **all outgoing commits** for credentials, personal information, local device details, media and runtime data. Ignore local-only files. A deletion in a later commit still leaves earlier contents in history. Hold any affected upload for an explicit resolution.
- Immediately before each push, verify the expected owner and private visibility with `gh repo view JramJAM/JAM-Plezy-Companion --json nameWithOwner,visibility` and confirm the push URL. Push only the intended branch with an ordinary push. Set its upstream on the first push. Never mirror local refs or publish local-only history.
- After pushing, fetch again. Confirm the tracking branch and matching commit IDs, zero ahead/behind counts and the final worktree status. If a push is rejected, fetch and reassess ancestry. Fast-forward when safe. Preserve both sides of a divergence. Force pushes, destructive resets, rewriting published or local history, and branch deletion require separate explicit permission. Prefer a revert commit for rollback.
- If the network, authentication or privacy check fails, keep all local work and commits, report which step failed, and retry at the next development task. Report when the latest remote version could not be verified. Keep the repository private.

The shared development branch is `main`. The original computer also retains a local-only `master` for historical rollback. Never push that branch, any descendant containing that history, or a tag pointing into it. Use `main` or branches based on its reviewed snapshot for shared development.

### Preset and TailShots privacy

Keep real preset names, settings, associations and TailShots destinations out of files, examples, screenshots, paths, commit messages, branches and tags. Use synthetic data for tests. Never print private values in audit output.

On each development computer, review `tools/git_privacy.py` and install its local hooks with `python -I -B tools/git_privacy.py --install` from the repository root. Use Git with configurable hooks (tested with Git for Windows 2.56). Repeat after updating the script or moving the checkout or interpreter. Check `git hook list` for each of `pre-commit`, `commit-msg` and `pre-push`. The installer keeps a separate copy under Git's local directory and preserves the original history safeguard.

Run `python -I -B tools/test_git_privacy.py -v` to check the hooks with a disposable local repository. They compare changes with settings on this computer only. Review all outgoing history even when the hooks pass. If a check fails, resolve it before uploading.

## Windows appearance

**System Default** is the initial choice. Follow Windows Personalization for app mode, accent and its variations, native resources and typography. Follow Windows 11 Fluent Design and use native controls wherever practical. Keep the sun/moon button for session-only light and dark switching under System Default. Selecting System Default again must clear that override immediately. Preserve live changes to Windows text scaling, transparency and accessibility in every theme. Windows high contrast temporarily overrides all custom colors without changing the saved choice. Additional independent appearance settings require an explicit request.

**All new UI must use the centralized appearance system in `App/appearance.py`.** Use semantic `Colors` tokens, `Appearance.make` and `Appearance.configure` for classic Tk controls, shared ttk styles, `configure_status` for status pairs and `App/theme_dialogs.py` for prompts. Update any custom drawings, menus, list items, title bars and popups when appearance changes. Check focused, selected, disabled, pressed and hover states on the running UI.

`App/modern-color-schemes.json` is the sole source of custom themes. Keep all definitions in this one bundled file, in collection order. Resolve roles in `App/theme_library.py` and generate cards in `App/theme_picker.py`. Never copy palettes into code, split the catalog, invent shades or add System Default to the JSON. Use only the supplied swatches for custom colors. Save the selected ID through `Store` and preserve it when discarding preset edits. Ordinary Windows mode and accent changes must leave custom themes in place. Test the complete catalog, invalid-file fallback, switching, restart and restoration of System Default with disposable settings.
