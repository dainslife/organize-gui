# Code Review Findings — otui 0.4.0

> **Audience:** the coding agent / developer maintaining `otui` next (originally built by Gemini via a task feature).
> **Purpose:** every issue found in a full code review of the original version, with root causes, reproduction evidence, and the fix that was applied. Written in English so it can be fed directly to an LLM coding agent.
>
> - `main` = the **untouched original** version (commit `9b67320`). All review findings below refer to **line numbers on `main`**.
> - `fix/code-review-findings` = the **fixed** version (commit `ddb00bf`). See `git diff main..fix/code-review-findings` for the exact changes.
> - Review method: full read of every module (2,400 LOC) + execution probes against the real `organize` CLI (`organize sim` on throwaway configs in `/tmp`) + regression tests. No issue was reported without reproduction or code-level proof.

## Summary

| ID | Severity | Area | Status on fix branch |
|----|----------|------|----------------------|
| F1 | **Critical** | Empty-folder rule matches every folder | ✅ Fixed |
| F2 | **Critical** | English destinations inverted (dest becomes source) | ✅ Fixed |
| F3 | High | Legacy `folders` key survives normalization | ✅ Fixed |
| F4 | Medium | Slash phrases become bogus locations (`/7`) | ✅ Fixed |
| F5 | Medium | Docs reference a nonexistent `--web` flag / "Web GUI" | ✅ Fixed |
| F6 | High | Malformed config.yaml crashes app silently at startup | ✅ Fixed |
| F7 | Medium | Local NL parsing blocks the Tk UI thread | ✅ Fixed |
| F8 | Medium | Non-atomic config writes | ✅ Fixed |
| F9 | Low | Single-generation `.bak` backup | ⏸ Deferred |
| F10 | Low | Version string duplicated in 3 places | ✅ Fixed |
| F11 | Low | Gemini API key sent in URL query string | ✅ Fixed |
| F12 | Low | `settings.json` world-readable for a moment | ✅ Fixed |
| F13 | Low | `tk.after()` called from worker threads | ⏸ Deferred |
| F14 | Low | Extension token scan can false-positive on words | ⏸ Deferred |
| F15 | Medium | Test suite too thin for a regex NL engine | ✅ Partially fixed (6→9 tests) |
| F16 | Low | GUI/TUI duplicated rule-edit logic (smells) | ⏸ Deferred |
| F17 | Low | System prompt omits keys the validator allows | ✅ Fixed |

---

## Detailed findings

### F1 (Critical) — "빈 폴더" prompt generates a rule that targets **every** folder, not empty ones

- **Location (main):** `otui/nl_parser.py:210` (empty-filter keywords) and `:242` (`targets: dirs` branch).
- **Root cause:** `"빈 폴더"` triggered `targets: dirs` but the `empty` filter keyword list was only `("빈 파일", "비어있는", "empty")`. Result: `filters: []` + `targets: dirs` — an unfiltered rule that matches **all** directories.
- **Evidence (on main):**
  - `parse_local_nl("바탕화면의 빈 폴더들 제거")` → `filters: []`, `targets: "dirs"`, `actions: ["trash"]` — zero warnings.
  - `organize sim` with that rule shape matched **3/3 folders including one containing a file**; adding `filters: [empty]` matched only the 2 empty ones (2/2).
  - Consequence if run: `trash` would move **every folder on the Desktop into the Trash**, including folders with content.
- **Fix:** added `"빈 폴더", "빈폴더"` (and kept `empty` for English) to the empty-filter keywords so both the `targets: dirs` branch and the filter fire together.
- **Verification:** `tests/test_nl_harness.py::TestLocalNLParser::test_parse_empty_folder_adds_empty_filter` (red on main, green on fix branch).

### F2 (Critical) — English destination phrases invert source and destination

- **Location (main):** `otui/nl_parser.py:114-121` (destination regex was Korean-only: `<path> 로/으로 + 이동/복사/...`), `:220-228` (move branch default destination).
- **Root cause:** an English sentence like `move all png files from downloads to ~/Desktop/Sorted` never matched the destination regex, so `dest_path` stayed `None`; the destination path then leaked into `explicit_paths` → **added as a source location**, and the move action fell back to the default `~/Downloads/<EXT>/`.
- **Evidence (on main):** `parse_local_nl("move all png files from downloads to ~/Desktop/Sorted")` →
  `locations: ["~/Downloads", "~/Desktop", "~/Desktop/Sorted"]`, action `move.dest: "~/Downloads/PNG/"` — i.e. png files collected *from* the destination and dumped into Downloads/PNG.
- **Fix:** the destination regex now accepts `\b(?:to|into)\s+<path>` (tilde and absolute paths) in addition to the Korean pattern; the matched destination is stripped from the text before source-alias detection and excluded from `locations`.
- **Verification:** `test_parse_english_move_to_dest` (regression test); Korean sentences still parse identically.

### F3 (High) — `normalize_rule` keeps the deprecated `folders` key

- **Location (main):** `otui/config.py:184-188`.
- **Root cause:** the migration copied `folders` → `locations` but never removed `folders`. The GUI/TUI save path uses `normalize_rule`, so saved configs contained **both** keys.
- **Evidence:** `normalize_rule({"folders": "~/Downloads"})` → keys included both `folders` and `locations` (verified). Meanwhile `otui/harness.py:155` reports `folders` as an unsupported rule key — otui produced configs its own validator rejects (and `organize check` may too).
- **Fix:** `out.pop("folders", None)` after migration; `harness.py` already popped correctly, so the two paths are now consistent.
- **Verification:** `tests/test_config.py::test_normalize_rule_handles_legacy_folders_key` extended with `assertNotIn("folders", rule)`.

### F4 (Medium) — Slash-containing phrases become bogus filesystem locations

- **Location (main):** `otui/nl_parser.py:110` — `\/[A-Za-z0-9._\-\/]+` matched any `/`-run with no segment requirements.
- **Evidence:** `parse_local_nl("24/7 자동으로 정리해줘")` → `locations: ["/7"]`.
- **Fix:** absolute paths now require ≥ 2 segments with a 2+ character first segment (`/a/b`-style), so `24/7`, `5/2` etc. can't become locations; real absolute paths (`/Users/...`) still parse, including as English destinations.
- **Verification:** `test_slash_phrase_not_treated_as_path` + manual probe `move raw camera files to /Users/dainsleif/Pictures/Raw` → dest `/Users/dainsleif/Pictures/Raw/`, locations `["~/Downloads"]`.

### F5 (Medium) — Docs/labels reference features that don't exist

- **Location (main):** `otui/tui.py:345` told users to run `otui --web` (no such flag in `otui/cli.py`); `pyproject.toml:8` description and `otui/__init__.py:1` docstring said "local Web GUI" (v0.1 leftovers).
- **Fix:** TUI hint now points to the GUI app; description/docstring updated to "Native macOS GUI and optional TUI editor for tfeldmann/organize".

### F6 (High) — A malformed config.yaml made the app die before showing any window

- **Location (main):** `otui/gui.py:158` called `load_config()` unguarded; `load_config` raises on bad YAML (`otui/config.py:146,150`). Same unguarded call in `otui/tui.py:45`.
- **Root cause + impact:** the traceback goes to stderr, which the `.app` launcher redirects to `~/Library/Logs/otui.log` (`scripts/build_app.py:201`). Double-clicking the app then appears to "do nothing".
- **Fix:** added `load_config_safely()` (never raises; returns `(data, existed, error)`). GUI shows an error dialog explaining that a fresh starter config is used and the corrupt file will be preserved as `.bak` on next save; TUI shows the error in the status bar. The corrupt file itself is never overwritten silently — `save_config` backs it up first.
- **Verification:** AST/behavioral check; error paths are now exercised through the shared helper.

### F7 (Medium) — Local natural-language parsing blocked the Tk UI thread

- **Location (main):** `otui/gui.py:886-892` ran `parse_local_nl()` synchronously; `parse_local_nl` internally calls `validate_with_organize_cli` (`otui/nl_parser.py:252`), which spawns an `organize check` subprocess with a 120 s timeout (`otui/config.py:220`).
- **Impact:** every NL submit could freeze the UI for the whole subprocess duration; the LLM path already ran in a background thread — inconsistent.
- **Fix:** the local-parser path now uses the same worker-thread + `after(0)` completion pattern as the LLM path; error dialog title generalized (`_on_nl_done`).

### F8 (Medium) — `save_config` was not crash-safe

- **Location (main):** `otui/config.py:173-174` wrote YAML directly with `write_text`. A crash/power loss mid-write corrupts `config.yaml`, and the single `.bak` (F9) holds only the previous generation.
- **Fix:** write to a sibling `<name>.yaml.tmp` then `os.replace` (atomic on POSIX); temp file is removed in a `finally`.

### F10 (Low) — Version string lived in 3 places

- **Location (main):** `pyproject.toml:7`, `otui/__init__.py:2`, `scripts/build_app.py:20` all said `0.4.0` independently — drift risk.
- **Fix:** `otui/__version__` is the single source; `pyproject.toml` uses `dynamic = ["version"]` + `[tool.setuptools.dynamic]`, and `scripts/build_app.py` imports it.

### F11 (Low) — Gemini API key sent as a URL query parameter

- **Location (main):** `otui/nl_parser.py:292-295` built `...:generateContent?key=<KEY>` — keys in URLs can leak via proxies and server access logs.
- **Fix:** key now travels in the `x-goog-api-key` request header.

### F12 (Low) — `settings.json` briefly world-readable

- **Location (main):** `otui/nl_parser.py:89-93` wrote the file (containing the API key) with default permissions, then `chmod 600`.
- **Fix:** the temp file is created with `os.open(..., 0o600)` from the start and atomically replaces the target — the key is never world-readable at any instant.

### F17 (Low) — System prompt / validator key-list mismatch

- **Location (main):** `otui/harness.py:78` prompt listed allowed rule keys without `max_depth` / `system_files`, while the validator whitelist (`:14-26`) accepts them.
- **Fix:** prompt list now matches the validator exactly.

---

## Deferred (known, accepted for now)

- **F9 — single-generation backup:** `config.yaml.bak` is overwritten on every save (`otui/config.py:169-171`). A timestamped backup would preserve more history. Low priority because writes are now atomic (F8).
- **F13 — `tk.after()` from worker threads** (`otui/gui.py:847,904`): tkinter is not officially thread-safe; the canonical pattern is a `queue.Queue` polled by the main loop. Works reliably under CPython's GIL today; revisit if the app is ever ported or extended.
- **F14 — extension token scan** (`otui/nl_parser.py:146`): scans every 2–10 char alphanumeric token against `KNOWN_EXTENSIONS`, so English words like `part`, `doc`, `raw` can be mistaken for extensions in unusual sentences. Low real-world frequency; a word-boundary/position heuristic would tighten it.
- **F16 — GUI/TUI duplicated rule-edit logic** (`otui/gui.py:700-752` vs `otui/tui.py:398-442`): add/duplicate/delete/toggle implemented twice with similar shape. Extracting a shared "rule collection model" would prevent future divergence; left as-is to keep the fix branch minimal.
- **Repository:** `LICENSE` still needs a choice (author decision, not added by the reviewer); no CI yet — a 5-line GitHub Actions workflow running `python3 -m unittest discover -s tests` would lock in the regression suite. `otui.app/` was never committed (`.gitignore` was added before the first commit); rebuild it with `python3 scripts/build_app.py` after any code change.

---

## Regression suite

`tests/` grew from 6 to 9 tests; all pass (`python3 -m unittest discover -s tests`). New tests pin the three parser behaviors that were dangerous enough to break user data:

1. `test_parse_empty_folder_adds_empty_filter` — F1
2. `test_parse_english_move_to_dest` — F2
3. `test_slash_phrase_not_treated_as_path` — F4
4. `test_normalize_rule_handles_legacy_folders_key` extended — F3

Post-fix probe results (all verified by execution):

| Prompt | locations | filters | actions |
|---|---|---|---|
| 바탕화면의 빈 폴더들 제거 | `~/Desktop` | `["empty"]` | `["trash"]` |
| move all png files from downloads to ~/Desktop/Sorted | `~/Downloads` | `[{"extension": "png"}]` | `move → ~/Desktop/Sorted/` |
| 24/7 자동으로 정리해줘 | `~/Downloads` | `[]` | `move → ~/Downloads/Sorted/` |
| downloads의 pdf를 ~/Documents/PDF로 이동 | `~/Downloads` | `[{"extension": "pdf"}]` | `move → ~/Documents/PDF/` |
| move raw camera files to /Users/…/Pictures/Raw | `~/Downloads` | `[{"extension": "raw"}]` | `move → /Users/…/Pictures/Raw/` |

## How to inspect

```bash
git diff main..fix/code-review-findings   # exact fix diff
git checkout main                          # original version (repro findings F1–F4 with the probes above)
python3 -m unittest discover -s tests -v  # 9 tests, all green on the fix branch
python3 scripts/build_app.py && plutil -lint otui.app/Contents/Info.plist
```
