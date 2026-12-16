# Contributing to JAM Plezy Companion

Start a branch from current `main`. Use Python 3.10 or newer with Tk. There are no pip dependencies. You can develop with synthetic profiles without installing the [separate Plezy player](https://github.com/edde746/plezy) or using an owner account.

## First run

1. Follow [the platform setup](docs/development.md) for Windows or Linux. On Windows, `uv sync --locked` creates a project environment at the repository root. The launchers also work with a compatible system interpreter.
2. Use the [isolated launcher example](docs/development.md#exercise-an-isolated-copy). Supply new, absolute fixture paths. A normal launch can read your actual player profile.
3. Edit a sample preset, reopen the fixture and check the saved state. Keep profiles and test captures outside Git.

## Project map

- Edit Python and the Linux icon in `src/`. The desktop adapter selects the platform. Keep platform imports separate and route settings through Store.
- The single theme catalog stays at `assets/modern-color-schemes.json` because the privacy guard permits only that JSON path. Packaging copies it into `App/` for both platforms.
- Keep `pyproject.toml` and `uv.lock` together at the root. Run the suites under `tests/` and the separate privacy checks listed in the [development guide](docs/development.md).
- `tools/package.py` reads a Git revision. Use a committed branch tip or the reviewed staged tree. It excludes local environments, tests, developer tools and the other platform's modules.

## Submit changes

Run `python -B -m unittest discover -s tests -v` with a Tk-enabled interpreter and a desktop display. Run `python -I -B .github/tools/test_git_privacy.py -v` with Git 2.56 or compatible. On Linux use `python3`. Check both package layouts when changing imports, resources or launchers.

Review `git diff --check` and your staged files. Exclude private settings, show names, screenshot destinations, tokens and real profiles. Open a pull request against `main` with the behavior change, reproduction steps and test results by platform. Distinguish fixture checks from live playback and attach sanitized screenshots for layout changes. Maintainers handle release publishing.
