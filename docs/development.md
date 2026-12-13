# Windows development and packaging

## Reproduce the environment

From the project root use Git for Windows with configurable hooks, GitHub CLI for owner sync, and Python 3.10 or newer with Tk. The project uses only Python’s standard library. Python 3.13, Tk 8.6 and uv 0.13 are a tested combination. Windows PowerShell 5.1 compiles the supplied C# helper at runtime. Plezy and Tailscale are separate installations.

```powershell
uv sync --project App --locked
$python = '.\App\.venv\Scripts\python.exe'
& $python -B -m unittest discover -s tests -v
& $python -I -B .github/tools/test_git_privacy.py -v
```

The launcher looks for an installed Python through uv, the Windows Python launcher or pythonw. It does not download an interpreter. No installer, compilation or third-party Python dependencies are needed for Companion.

## Exercise an isolated copy

Create a unique temporary folder, save an empty JSON object as prefs.json and run the actual launcher with the two absolute paths.

```powershell
$fixture = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid()))
$prefs = Join-Path $fixture.FullName 'prefs.json'
'{}' | Set-Content -Encoding ascii -LiteralPath $prefs
& '.\JAM Plezy Companion.cmd' --fixture $prefs (Join-Path $fixture.FullName 'changes.json')
```

The launcher returns before the editor closes. Fixture mode uses its own mutex, simulates Plezy being closed, blocks launching the player and limits TailShots to a dry run in the fixture tree. Use separate paths for the preferences, journal and recovery file. Close the test windows, wait for test processes, then remove and verify removal of only the disposable folder.

Check create, duplicate, edit, apply, delete, favorites, both switcher modes, A/B and key recording. Verify that drafts survive navigation and live style changes. Use the synthetic playback tests for idle, playing, paused, conflicts and independent overrides. Test TailShots with new timestamped files inside the fixture. Never send to a real device as part of fixture checks.

Capture only the running program with synthetic content. Inspect every pixel area for private information, exclude metadata, place reviewed PNGs in docs/screenshots and embed them in the root README. Update only their exact SHA-256 entries in the privacy guard after visual review. Review the guard diff, reinstall it and rerun both suites.

## Build and check a portable ZIP

Use the reviewed revision and a fresh output folder. This command only builds locally.

```powershell
& $python -I -B tools/package.py --revision HEAD --output dist
```

For a pre-commit rehearsal, pass the reviewed tree ID from `git write-tree` instead. The builder reads only listed runtime files from Git, checks the manual images against the reviewed hashes, verifies the ZIP contents and reports the SHA-256. It refuses to overwrite an existing file. Use a different empty directory for another build on the same day.

1. Check the local date and expected name `JAM Plezy Companion-YYYYMMDD.zip`. The sole top-level folder is `JAM Plezy Companion`. It contains only the CMD launcher and App. The manual and its relative screenshot links live under App.
2. Inspect all paths and contents for private data. Keep the runtime PowerShell and C# sources. This distribution does not bundle Python, Windows components, Plezy or Tailscale. Check rights and required notices again before introducing any new bundled material.
3. Extract outside the checkout, including to a path with spaces and non-ASCII characters. Test a clean fixture, move the extracted folder and launch again. Check every referenced image and the catalog. For upgrade checks, use the preceding published ZIP to prepare synthetic settings, preserve a private test copy, open the new copy with the same disposable paths and verify the settings and queued writes. Do not use the installed player.
4. Publication requires a separate release request. Use the global release workflow, including the exact local YYYYMMDD tag and title, previous distinct release comparison and verification of both tag targets. The legacy 12122026 release must not be repurposed. For a verified same-day update keep the release URL and unrelated assets, retain and verify private rollback copies of the tag objects, refs, commit, metadata, notes and ZIP before any mutation. Recheck for concurrent changes, use conditional tag updates, replace only the superseded asset and verify the downloaded checksum and cumulative notes. Stop on ambiguity or unexpected changes and follow the global recovery procedure. The package builder performs no GitHub writes.
