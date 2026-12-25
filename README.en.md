# organize-gui

[한국어](./README.md) | [English (by Gemini Neon)](./README.en.md) | [日本語 (by Gemini Neon)](./README.ja.md)

🌐 Official site: **https://dainslife.github.io/organize-gui/**

A lightweight native macOS GUI companion app built to work with [**tfeldmann/organize**](https://github.com/tfeldmann/organize) (`organize-tool` v3), the open-source file management automation CLI.

> **Upstream Attribution**
> `organize-gui` is an **independent companion GUI wrapper**, not an official project of [**tfeldmann/organize**](https://github.com/tfeldmann/organize). The actual file-organization engine is `organize-tool`, distributed under the MIT License; this app only edits, validates, runs, and schedules its `config.yaml`. The complete license text and copyright notice are in [`THIRD_PARTY_LICENSES`](./THIRD_PARTY_LICENSES).
> **One-command, zero-config install:** `brew install dainslife/tap/organize-gui` — Homebrew bundles a tested `organize-tool` v3.x engine (currently pinned to 3.4.0) in the app's private venv, so **no separate `pip`/`uv` engine install is required**.

> **AI-Authored Disclosure**: All source code, documentation, packaging scripts, and icon generation logic in this project were created **purely by AI (Gemini and OpenCode agents)**.  
> **Translation Notice**: This English README (`README.en.md`), the Japanese README (`README.ja.md`), and the in-app English/Japanese interfaces were **created with Gemini Neon**.

## Upstream Project Integration

`organize-gui` is not a standalone file organization engine. It is an independent **companion GUI frontend** that edits, validates, simulates, runs, and schedules `config.yaml` files for [**tfeldmann/organize**](https://github.com/tfeldmann/organize) (`organize-tool` v3).

- This project is **not affiliated with, endorsed by, or maintained by** the original author of `tfeldmann/organize` (Thomas Feldmann).
- All actual file operations (moving, renaming, trashing, deleting, PDF text extraction, etc.) are executed locally by your installed `organize` CLI.

## Features

- **Lightweight Native macOS `.app` (`Organize GUI.app`)**: Built solely with the Python standard library (`tkinter`/`ttk`, `curses`, `plistlib`, `urllib`) and `PyYAML` — no Electron or heavy GUI runtime. Drag `Organize GUI.app` to `/Applications` or the Dock. Current version is displayed in the window title and **Settings / About**.
- **Bundled Engine Resolution & Validation**: Resolves the `organize` executable as **user custom path → Homebrew's bundled `libexec` venv → system PATH**. On startup it runs `<binary> --version`; invalid paths show a friendly GUI dialog and automatically fall back to the bundled engine. **Settings / About → Engine / Binary Path** shows the active path and version, lets power users point at a pipx/uv-managed engine, and offers **Reset to Bundled Default**.
- **Rule List Multi-Select, Context Menu & Scoped Runs**: Click, `⌘`/`Ctrl`-click, or `Shift`-click rules to select several. With a selection, the top **[Simulate]/[Run]** buttons read `N Selected` and check/simulate/run only those rules via an in-memory `--stdin` snapshot (without saving `config.yaml`). Click empty list space or press `Esc` to clear the selection; the buttons then read `Simulate All` / `Run All`. Right-click a rule to check/simulate/run only that rule, rename, duplicate, enable/disable, move up/down, or delete.
- **Visual Rule Editor & Full YAML View**: Toggle rules `ON/OFF`, reorder, clone, delete, pick watched folders with the native macOS folder dialog, insert `organize` v3 filter/action presets in one click, or edit raw `config.yaml` directly.
- **Natural Language Rule Generation (Cal366-Style Local Parser + LLM Harness)**:
  - **Local Parser (100% Offline & Free)**: Instantly converts Korean/English sentences into valid `organize` v3 rules without any API key.
  - **Optional LLM Generator**: Supports Google Gemini, OpenAI, Anthropic Claude, OpenRouter, OpenCode Go, local Ollama, and custom OpenAI-compatible endpoints. Every generated rule is validated and auto-migrated by the standalone external `organize-harness` dependency (SHA-256 integrity pinned).
  - **File-Type Classification Harness**: A curated 20-category, ~490-extension taxonomy is embedded in the system prompt so the LLM turns requests like "documents", "spreadsheets", "slides", "design files", or "3D" into consistent extension lists; category words in an `extension` filter are auto-expanded/normalized by the harness. It includes regional/non-mainstream formats: Korean Hancom (HWP/HWPX/HWT/HML/GUL, CELL, SHOW, ALZ/EGG), Japanese Ichitaro (JTD/JTT), Chinese WPS (WPS/WPT, ET/ETT, DPS/DPT) and OFD/CAJ/CEB, iWork (PAGES/NUMBERS/KEY), OpenDocument (ODT/ODS/ODP), WordPerfect/AbiWord/StarOffice, XPS, and ebooks (EPUB/MOBI/AZW3/FB2/DJVU/CBZ/CBR).
  - **Auto-Generation Safety Policy (abuse/sabotage resistance)**: Every rule produced by the LLM or local parser must pass a hard harness policy before it reaches the editor. Blocked: `shell`, `python`, `write`, `symlink`, `hardlink`, permanent `delete`, and the `python` filter (deletion only via `trash`). Rejected targets: `/`, `~`, system folders, `~/Library`, `~/.ssh`, `~/.config`, volume roots, path traversal, and unsafe destination placeholders. Template calls outside an allowlist, such as `{path.unlink()}`, are blocked too. `trash`/`rename` rules require a genuinely narrowing filter. Limits: 32 KB reply, 32 filters, 16 actions, 16 locations. Violations are fed back for one LLM repair retry (a `refusal:` mapping is surfaced immediately), and the local parser enforces the same policy. Manual edits/raw YAML are not subject to that generation policy, but the separate **fat-finger guard** still shows 3-step warnings.
  - **Fat-finger guard — 3 warnings for permanent loss / catastrophic results & `[Approved]`**: detects irreversible loss (`delete`, `shell`/`python` actions or filters, `write`, `on_conflict: overwrite`, content-derived destination placeholders, template method calls such as `{path.unlink()}` that run even in a simulation) and ruinous scope (unfiltered/match-all `trash`/`move`/`copy`/`rename`/links, whole home, system/sensitive folders, volume roots, path traversal). **Creating** a dangerous rule (raw YAML apply, preset/recipe insert, duplicate, LLM/local generation apply, saving a dangerous rule) **always** shows three consecutive No-default confirmations; cancelling any one aborts. **Running** one (full/selected/context-menu) shows 3 warnings and then attaches the **`[Approved]` tag** to that rule, persisted by rule-content hash in `~/.config/organize-gui/approved_rules.json`. **Approved rules** skip the 3-step fat-finger warning for later creation/run/schedule checks (the normal single run confirmation remains); any content edit revokes approval and restores the 3 warnings. Simulate warns only with a `python` filter or `run_in_simulation` code; auto-run (routine) registration warns 3 times for active dangerous rules and does not itself approve them.
  - **External harness dependency & custom harness**: the harness lives in its own repository [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness) (pinned `v1.0.1` tag); the app separately calls the creator-provided harness only when the pinned SHA-256 manifest (`organize_gui/harness_manifest.json`) matches. LLM settings → **Rule-generation harness** has **Creator-provided harness** / **Custom harness** radio buttons. Selecting the creator-provided harness disables the entire custom area (path, Find, Create, note) with **strikethrough + gray text**. A custom harness is chosen with **Find…** (Finder file picker) or **Create** (writes a template under the OrGui config area `~/.config/organize-gui/harnesses/` and sets its path); it runs as trusted local Python code and is not integrity-checked. However, **saving it and every rule generation that uses it require the 3-step fat-finger warning first**. Rule-risk assessment and the fat-finger guard always use the verified creator-provided harness whichever harness is selected.
- **macOS Native Background Scheduler (`launchd`)**: Configure interval (`StartInterval`), daily/weekly (`StartCalendarInterval`), or folder-watch (`WatchPaths`) automation via `~/Library/LaunchAgents/dev.organizegui.organize.plist` — running with **0 MB idle memory** even when `Organize GUI.app` is closed.
- **Multilingual In-App UI & Manual**: Switch between Korean, English, and Japanese live from **Settings / About**, which also provides direct links to this repository (`https://github.com/dainslife/organize-gui`) and `tfeldmann/organize`.
- **Safety-First Workflow**: Atomic file writes (`os.replace`), automatic `config.yaml.bak` backups on save (`⌘S`), and one-click `Check` → `Simulate` → `Run`. Simulate/Run have no time limit and can be stopped at any time with **[■ Stop]** (`⌘.`); output produced before stopping stays in the console. Unapproved dangerous rules that will trigger the 3-step warning are marked `⚠` in the rule list. Shortcuts: `⌘S` save, `⇧⌘S` save as, `⌘O` open, `⌘N` new rule, `⌘.` stop.

## Offline Operation & Privacy Notice

- **100% Offline Core / Zero Data Collection**: All core features (GUI editor, local natural-language parser, `organize` execution, `launchd` scheduler, multilingual UI, local settings) run **entirely offline** on your Mac. `organize-gui` contains no telemetry, analytics, crash reporting, or remote tracking, and **never collects or transmits** your personal data or file paths.
- **Optional LLM Feature & Third-Party Liability**: If you choose to configure your own API key/endpoint and invoke the LLM rule generator, your natural-language prompt (and any harness-repair retry YAML) is sent directly from your machine to the LLM provider you selected. Any privacy, data retention, model training, billing, or security concerns resulting from LLM usage are **strictly between you and your chosen LLM server provider**; `organize-gui` has no involvement and assumes no responsibility.
- **Local Storage**: API keys are stored locally in `~/.config/organize-gui/settings.json` (mode `0600`), UI language preferences in `~/.config/organize-gui/ui.json`, and a custom engine path in `~/.config/organize-gui/engine.json`. organize's `config.yaml` is only modified when you explicitly save it in the editor.

## Getting Started

### DMG install (Apple Silicon · all dependencies included)
Download `organize-gui-<version>-macos-arm64.dmg` from [Releases](https://github.com/dainslife/organize-gui/releases), open it and drag `Organize GUI.app` to `Applications` — that is the whole installation. The app carries **Python 3.12 + Tcl/Tk, PyYAML, the `organize-tool` 3.4.0 engine and the verified `organize-harness`**, so no Homebrew, pip or Python install is needed. Settings / About shows the engine source as `Bundled`, and auto-run (launchd) uses the same engine inside the app. Check the install with `"/Applications/Organize GUI.app/Contents/MacOS/Organize GUI" --self-test`. The app is not notarized: if macOS blocks the first launch, click **System Settings → Privacy & Security → "Open Anyway"** or run `xattr -cr "/Applications/Organize GUI.app"`. (Intel Macs: use Homebrew or pip below.)

### 1. One-command Homebrew install (recommended)
```bash
brew install dainslife/tap/organize-gui
organize-gui
```
The formula installs `organize-tool` v3.4.0 (pinned) and its dependencies into the app's **private virtualenv** at `$(brew --prefix)/opt/organize-gui/libexec`, and links only the `organize-gui` launcher into `bin/`. An existing `/opt/homebrew/bin/organize` CLI is left untouched.

- Existing `~/.config/organize/config.yaml` (or `~/Library/Application Support/organize/config.yaml`) files are read on startup and are only written when you explicitly save in the editor.
- If you already manage `organize` with pipx/uv/system Python, set it in **Settings / About → Engine / Binary Path**. **Reset to Bundled Default** switches back to the Homebrew-bundled engine at any time.
- `launchd` jobs record the resolved engine's **absolute path**, so background runs use the exact same engine after the app closes.

### 2. pip / uv install (bring your own engine)
```bash
# Install the engine into the same venv
pip install "organize-gui[engine]"

# Or keep using an existing organize-tool
pip install organize-gui
```
> The harness is developed and distributed from its own repository [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness) and installed from PyPI as `organize-harness==1.0.1` (the app additionally verifies the installed copy against its SHA-256 manifest). Before running tests from a source checkout, run `pip install organize-harness==1.0.1`. `python3 scripts/build_app.py` bundles the installed external package into `Organize GUI.app`; no harness source lives in this repository.
A separately installed engine is discovered at `sys.prefix/bin/organize` first, then on the system PATH.

### 3. Build & Run from Source
```bash
# Build native macOS .app bundle (also copies LICENSE/THIRD_PARTY_LICENSES)
python3 scripts/build_app.py
open "Organize GUI.app"

# Or run directly from terminal
python3 -m organize_gui          # Native GUI

# Self-contained release DMG (needs uv; ships only what is needed to run)
python3 scripts/build_release.py # -> dist/organize-gui-<version>-macos-<arch>.dmg
```

### 4. Test the Homebrew formula from source
```bash
# Build the current working tree instead of the release tag (developers)
brew install --build-from-source --HEAD dainslife/tap/organize-gui
brew test dainslife/tap/organize-gui
```

> **macOS Gatekeeper Note**: If macOS warns about an *"unidentified developer"* when opening an unsigned `Organize GUI.app` downloaded from another machine, **Right-click → Open** in Finder or run `xattr -cr "Organize GUI.app"` once in Terminal.

## Open Source & Third-Party Notices

This project integrates with or depends on the following open-source software:
- [**tfeldmann/organize**](https://github.com/tfeldmann/organize) (`organize-tool`) — MIT License, Copyright (c) Thomas Feldmann
- [**PyYAML**](https://github.com/yaml/pyyaml) — MIT License
- **Python Standard Library** — Python Software Foundation License

- **Full license texts**: The upstream MIT license text and copyright notice are reproduced in [`THIRD_PARTY_LICENSES`](./THIRD_PARTY_LICENSES), which is also shipped inside the `.app` bundle at `Contents/Resources/THIRD_PARTY_LICENSES`.
- **License**: `organize-gui` itself is released under the [MIT License](./LICENSE) — free to use, modify, and redistribute; see [`LICENSE`](./LICENSE) for the full text.
- **Contributing**: Bug reports and pull requests are welcome. Please make sure `python3 -m unittest discover -s tests` passes before opening a PR. Contributions made with AI agents (Copilot, Claude, Gemini, etc.) are also welcome — review is done by humans.
- **Security**: Please report vulnerabilities privately following [`SECURITY.md`](./SECURITY.md) instead of opening a public issue.

See [`CHANGELOG.md`](./CHANGELOG.md) for full version history and agent maintenance notes.

## Donate

If organize-gui has been useful to you, you can support the author through [GitHub Sponsors](https://github.com/sponsors/dainslife).

- Donations go to the **author of organize-gui (an individual)** and are **unrelated to the upstream** [tfeldmann/organize](https://github.com/tfeldmann/organize) project.

## Disclaimer

THIS SOFTWARE IS PROVIDED **"AS IS"**, WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED. File automation rules (`move`, `rename`, `trash`, `delete`, `shell`, `python`, etc.) can permanently modify or delete files on your computer.

- Always preview rules with **Simulate (`organize sim`)** and back up important data before running rules or enabling `launchd` background automation.
- The maintainers and contributors accept no liability for any data loss, file corruption, API charges, or direct/indirect damages arising from the use of this software or any AI-generated code or rules.
