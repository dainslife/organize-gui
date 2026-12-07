# organize-gui Rename Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rename the project from `otui` to `organize-gui` (package `organize_gui`) across code, packaging, app bundle, scheduler, CI, and docs, with one-shot migrations preserving existing users' settings and launchd schedules.

**Architecture:** Mechanical rename pass first (no behavior change), then user-data continuity (config-dir migration, launchd legacy-label cleanup), then app bundle/CI, then docs. Each task ends with the full unit-test suite passing.

**Tech Stack:** Python ≥3.10 stdlib + PyYAML, setuptools packaging, macOS launchd/plistlib, tkinter GUI (untouched logic), GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-07-organize-gui-rename-design.md`

## Global Constraints

- No new dependencies; stdlib + PyYAML only.
- Every task ends green: `python3 -m unittest discover -s tests` passes.
- App display name is fixed English `"Organize GUI"` regardless of UI language.
- Migration never overwrites an existing file at the new path; legacy originals are preserved (copy, not move).
- Historical CHANGELOG entries keep their `otui/` paths; only the new 0.8.0 entry and the top maintenance preamble use the new names.
- Exact strings below are the single source of truth for the rename map (copied verbatim from the spec).

## Review Focus

1. Spaces in `Organize GUI.app` must survive shell quoting in README commands, CI (`plutil -lint "Organize GUI.app/..."`, `xattr -cr "Organize GUI.app"`), and the local build — pinned by Task 4 verification steps.
2. Config migration must not overwrite an existing new-path file — pinned by Task 2 test `test_does_not_overwrite_existing`.
3. Legacy launchd bootout failure must not prevent new-label registration — pinned by Task 3 test `test_install_survives_legacy_bootout_failure`.
4. The OpenCode Go `x-opencode-session` header must keep the app-name prefix format — pinned by updated test in `tests/test_nl_harness.py:174` (Task 1).
5. `python3 -m organize_gui --version` must work from a fresh source checkout — pinned by Task 4 verification.

---

### Task 1: Mechanical rename (package, imports, in-code strings — no behavior change)

**Files:**
- Rename (git mv): `otui/` → `organize_gui/`
- Modify: all files under `organize_gui/`, `tests/`, `scripts/build_app.py`, `pyproject.toml`, `otui.command` (→ `organize-gui.command` in this task: git mv + edit content)

**Interfaces:**
- Produces: importable package `organize_gui` with `organize_gui.__version__`; CLI entry `organize-gui = organize_gui.cli:main`; module-level constants renamed per map. Nothing downstream consumes removed names (none existed).

- [ ] **Step 1: Move the package and launcher, replace imports and packaging**

```bash
git mv otui organize_gui
git mv otui.command organize-gui.command
```

Then, in every `.py` file under `organize_gui/`, `tests/`, `scripts/build_app.py`:
- `from otui` / `from otui.X` / `import otui` → `organize_gui` equivalents (incl. `patch("otui.…")` targets in tests).
- `python3 -m otui` / `-m otui` / `python -m otui` → `-m organize_gui` (docstrings, `organize-gui.command` content, `scripts/build_app.py` C source + shell launcher).

`pyproject.toml` (exact values):
- `name = "organize-gui"`
- `description = "Companion native macOS GUI for tfeldmann/organize (organize-tool v3)"`
- `[project.scripts]`: `organize-gui = "organize_gui.cli:main"`
- `[tool.setuptools.packages.find]`: `include = ["organize_gui*"]`
- `[tool.setuptools.dynamic]`: `version = {attr = "organize_gui.__version__"}`

- [ ] **Step 2: Replace in-code user-visible strings (paths, logs, launchd, bundle stay for Tasks 2–4)**

Per file, exact replacements:
- `organize_gui/__init__.py`: docstring → `"""organize-gui - Companion native macOS GUI for tfeldmann/organize."""`; `__version__ = "0.8.0"`.
- `organize_gui/cli.py`: docstring mentions `organize-gui`; `prog="otui"` → `prog="organize-gui"`.
- `organize_gui/nl_parser.py`: `SETTINGS_PATH` stays old this task (Task 2); `User-Agent: "otui/0.4"` → `f"organize-gui/{__version__}"` with `from organize_gui import __version__` added to imports; `headers["X-Title"] = "otui"` → `"organize-gui"`; `_OPENCODE_SESSION_ID = f"otui-{uuid.uuid4().hex[:12]}"` → `f"organize-gui-{uuid.uuid4().hex[:12]}"`; temp prefix `otui-harness-` is in `harness.py` (below).
- `organize_gui/harness.py`: `prefix="otui-harness-"` → `prefix="organize-gui-harness-"`.
- `organize_gui/tui.py`: `prefix="otui-rule-"` → `prefix="organize-gui-rule-"`; header `f" otui — {self.config_path}{dirty_mark} "` → `f" organize-gui — {self.config_path}{dirty_mark} "`; manual sentence at `tui.py:348` → ``GUI(Organize GUI.app 또는 `python3 -m organize_gui`)로 열어 시각적으로 편집할 수 있습니다.``.
- `organize_gui/i18n.py`: module docstring → `organize-gui`; `REPO_URL = "https://github.com/dainslife/organize-gui"`; manual headers `[otui 한글 사용 매뉴얼`, `[otui User Manual`, `[otui ユーザーマニュアル` → `Organize GUI` each; liability string `otui assumes no responsibility.` → `organize-gui assumes no responsibility.`.
- `organize_gui/gui.py`: `self.title("otui — organize GUI")` → `self.title("Organize GUI")`; `f"otui v{__version__} — ..."` → `f"Organize GUI v{__version__} — ..."`; `ttk.Label(..., text=f"otui v{__version__}")` → `f"Organize GUI v{__version__}"`; `KOREAN_MANUAL` header `[otui 한글 사용 매뉴얼` → `[Organize GUI 한글 사용 매뉴얼`. The `~/.config/otui/settings.json` hint string at gui.py:1061 stays (Task 2).
- `organize_gui/config.py`, `organize_gui/scheduler_launchd.py`: imports only this task (labels/paths in Tasks 2–3).
- `tests/*`: update `REPO_URL` assertion to `"https://github.com/dainslife/organize-gui"`; session-id assertion `startswith("otui-")` → `startswith("organize-gui-")`; docstrings.
- `scripts/build_app.py`: `from otui import __version__` → `from organize_gui import __version__` (APP_NAME/bundle paths stay, Task 4).
- `organize-gui.command` content: `exec python3 -m organize_gui`.
- `organize_gui/__main__.py`: docstring → ``"""Allow running via `python3 -m organize_gui`."""``.

- [ ] **Step 3: Verify no stray identifiers remain**

Run: `grep -rn "otui" organize_gui tests scripts pyproject.toml organize-gui.command | grep -v "otui-" | grep -v "\.config/otui" | grep -v "dev\.otui" | grep -v "otui\.log" | grep -v "otui-schedule" | grep -v "otui\.app"`
Expected: no output (only Task 2–4 scoped strings remain).

- [ ] **Step 4: Run full test suite**

Run: `python3 -m unittest discover -s tests -v`
Expected: PASS (same count as before the rename; the two assertion edits above must still pass).

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "refactor: rename package otui -> organize_gui, project -> organize-gui"
```

### Task 2: Config-dir migration (`~/.config/otui` → `~/.config/organize-gui`)

**Files:**
- Modify: `organize_gui/config.py` (new helper), `organize_gui/nl_parser.py:22`, `organize_gui/i18n.py:12`, `organize_gui/gui.py:1061`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces: `migrated_config_path(filename: str, *, config_home: Path | None = None, legacy_dir: Path | None = None) -> Path` in `organize_gui/config.py`. Returns `<config_home or ~/.config>/organize-gui/<filename>`; one-shot copies `<legacy_dir or ~/.config>/otui/<filename>` into place only when the new file is absent and the legacy file exists; copied file gets mode `0o600`; never raises on missing legacy.
- Consumes (later tasks): none.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_config.py` (stdlib only, tmpdir-based):

```python
class MigratedConfigPathTest(unittest.TestCase):
    def test_returns_new_path_without_legacy(self):
        # config_home=tmp/new, legacy_dir=tmp/old (absent)
        p = migrated_config_path("settings.json", config_home=tmp/"new", legacy_dir=tmp/"old")
        assert p == tmp/"new"/"settings.json" and not p.exists()

    def test_copies_legacy_when_new_absent(self):
        # write legacy file, call, assert new file content equal and mode 0o600
    def test_does_not_overwrite_existing(self):
        # new file exists with content "NEW", legacy content "OLD" → stays "NEW"
    def test_missing_legacy_is_noop(self):
        # no legacy file → returns path, no error, no dirs created beyond new dir
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m unittest tests.test_config -v`
Expected: FAIL with `ImportError: cannot import name 'migrated_config_path'`.

- [ ] **Step 3: Implement `migrated_config_path` in `organize_gui/config.py`**

Signature above; uses `shutil.copy2`, `Path.chmod(0o600)`, `mkdir(parents=True, exist_ok=True)` on the new dir only when copying.

- [ ] **Step 4: Point consumers at it**

- `organize_gui/nl_parser.py:22`: `SETTINGS_PATH = migrated_config_path("settings.json")` (add `migrated_config_path` to the existing `from organize_gui.config import …` — verify nl_parser's actual import style; if it imports elsewhere, add the import).
- `organize_gui/i18n.py:12`: `UI_SETTINGS_PATH = migrated_config_path("ui.json")`.
- `organize_gui/gui.py:1061`: `f"~/.config/otui/settings.json (chmod 600)\n"` → `f"~/.config/organize-gui/settings.json (chmod 600)\n"`.

- [ ] **Step 5: Run tests to verify they pass**

Run: `python3 -m unittest discover -s tests -v`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "feat: migrate ~/.config/otui settings to ~/.config/organize-gui on first use"
```

### Task 3: launchd label rename + legacy agent cleanup

**Files:**
- Modify: `organize_gui/scheduler_launchd.py:14-17,262` (labels/paths/log-title strings), `install_launchd_schedule()` (legacy cleanup call)
- Test: `tests/test_scheduler_launchd.py`

**Interfaces:**
- Produces: `AGENT_LABEL = "dev.organizegui.organize"`, `LEGACY_AGENT_LABEL = "dev.otui.organize"`, `LEGACY_PLIST_PATH = ~/Library/LaunchAgents/dev.otui.organize.plist`, `_remove_legacy_agent() -> None` (best-effort `launchctl bootout gui/<uid>/<LEGACY_AGENT_LABEL>`, then unlink `LEGACY_PLIST_PATH` if present; swallows all exceptions).
- Consumes: Task 1's import rename (patch targets are already `organize_gui.scheduler_launchd`).

- [ ] **Step 1: Write the failing tests**

In `tests/test_scheduler_launchd.py`, mirroring the existing `test_install_and_uninstall_mocked_launchctl` pattern (tmpdir, `MagicMock(returncode=0, stdout="", stderr="")`, patch `organize_gui.scheduler_launchd.find_organize_binary` and `organize_gui.scheduler_launchd.subprocess.run`):

```python
class LegacyAgentCleanupTest(unittest.TestCase):
    def test_install_removes_legacy_plist(self):
        # create LEGACY_PLIST_PATH file (patch LEGACY_PLIST_PATH to tmp path),
        # run install_launchd_schedule(...) with mocked launchctl,
        # assert legacy file deleted and result.ok is True
    def test_install_survives_legacy_bootout_failure(self):
        # mocked subprocess.run raises side_effect=RuntimeError → no exception raised,
        # legacy file still deleted, result.ok True
```

Also update existing filename expectations: `"dev.otui.organize.plist"` → `"dev.organizegui.organize.plist"` (2 occurrences).

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m unittest tests.test_scheduler_launchd -v`
Expected: FAIL (`ImportError: cannot import name 'LEGACY_AGENT_LABEL'`).

- [ ] **Step 3: Implement**

- `AGENT_LABEL = "dev.organizegui.organize"`; log names → `organize-gui-schedule.log` / `organize-gui-schedule.err.log`; line-262 log-view title strings → `표준 출력 (organize-gui-schedule.log)` / `오류 출력 (organize-gui-schedule.err.log)`.
- Add `LEGACY_AGENT_LABEL`, `LEGACY_PLIST_PATH`, `_remove_legacy_agent()` as specified.
- Call `_remove_legacy_agent()` as the first statement of `install_launchd_schedule()`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m unittest discover -s tests -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "feat: rename launchd agent to dev.organizegui.organize with legacy-label cleanup"
```

### Task 4: App bundle, launchers, gitignore, CI

**Files:**
- Modify: `scripts/build_app.py:24-25,149-154,163,182-191,255,274,282,290,347,351-353`, `.gitignore:2`, `.github/workflows/test.yml:34-35`
- Delete: stale `otui.app/` directory if present in the worktree

**Interfaces:**
- Consumes: `organize_gui.__version__` (Task 1).
- Produces: bundle `Organize GUI.app` with `CFBundleIdentifier = "dev.organizegui.app"`, executable running `python -m organize_gui`, log `~/Library/Logs/organize-gui.log`.

- [ ] **Step 1: Update build_app.py**

Exact values:
- `APP_NAME = "Organize GUI"` (bundle path `ROOT / "Organize GUI.app"` follows automatically at line 25).
- `CFBundleIdentifier: "dev.organizegui.app"`.
- Bundle source: `shutil.copytree(ROOT / "organize_gui", bundled_app_dir / "organize_gui", …)`.
- C source: log file `"%s/organize-gui.log"`; module arg `Py_DecodeLocale("organize_gui", NULL)`; comment `Contents/MacOS/<exe> -> Contents -> app_dir` wording update; docstrings `otui` → `organize-gui`.
- Shell launcher: `LOG_FILE="$HOME/Library/Logs/organize-gui.log"`; both `exec "$PYTHON_BIN" -m organize_gui …` lines.
- Docstring/icon-comment mentions `otui` → `organize-gui`.

- [ ] **Step 2: Update .gitignore and CI**

- `.gitignore`: `otui.app/` → `Organize GUI.app/`
- `.github/workflows/test.yml`: `plutil -lint "Organize GUI.app/Contents/Info.plist"`; `python -m organize_gui --version`

- [ ] **Step 3: Build and verify the bundle**

```bash
rm -rf otui.app
python3 scripts/build_app.py
plutil -lint "Organize GUI.app/Contents/Info.plist"
python3 -m organize_gui --version
```
Expected: build prints `Built macOS app bundle: …/Organize GUI.app`; plutil reports OK; version prints `organize-gui 0.8.0` (match `cli.py`'s actual `--version` format).

- [ ] **Step 4: Run full test suite**

Run: `python3 -m unittest discover -s tests -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "build: produce 'Organize GUI.app' bundle (dev.organizegui.app) for organize_gui"
```

### Task 5: Docs, license, changelog

**Files:**
- Modify: `README.md`, `README.en.md`, `README.ja.md`, `SECURITY.md`, `LICENSE:3`, `CHANGELOG.md`

**Interfaces:**
- Consumes: final name map from the spec. Produces: no code.

- [ ] **Step 1: README.md (ko), README.en.md, README.ja.md**

Apply the name map in prose and commands:
- Title `# otui` → `# organize-gui`; add one line after: **"companion GUI for [tfeldmann/organize] — 명시적으로 'for tfeldmann/organize' 문구"** (each language's natural phrasing).
- `https://github.com/dainslife/otui` → `https://github.com/dainslife/organize-gui` (all occurrences).
- `python3 -m otui` / `python -m otui` → `-m organize_gui`; `open otui.app` / Gatekeeper `xattr -cr otui.app` / "미서명 `otui.app`" → `"Organize GUI.app"` (quote the path where used in shell).
- `~/Library/LaunchAgents/dev.otui.organize.plist` → `dev.organizegui.organize.plist`; `~/.config/otui/…` → `~/.config/organize-gui/…`; `otui/harness.py` → `organize_gui/harness.py`.
- Prose self-references "`otui`는 …" → "organize-gui는 …" (en/ja equivalent).

- [ ] **Step 2: SECURITY.md + LICENSE**

- `SECURITY.md`: "`otui` package code" → "`organize_gui` package code"; `~/.config/otui/settings.json` → `~/.config/organize-gui/settings.json`.
- `LICENSE:3`: `Copyright (c) 2026 gmu-d (otui contributors)` → `(organize-gui contributors)`.

- [ ] **Step 3: CHANGELOG.md**

- Top maintenance preamble (`~/.config/otui`, `otui/*.py` module list, `dev.otui.organize.plist`, `otui.log`, repo URL, run commands): update all paths/names to the new map.
- Insert a new entry directly under the preamble, before the first version entry:

```markdown
## [0.8.0] - 2026-12-07

### Changed
- **프로젝트 리네임**: `otui` → `organize-gui` (Python 패키지 `otui` → `organize_gui`, 앱 번들 `otui.app` → `Organize GUI.app`, launchd 라벨 `dev.otui.organize` → `dev.organizegui.organize`, 저장소 `dainslife/otui` → `dainslife/organize-gui`). 이유: TUI가 아닌 GUI 프로젝트이며 `otui` 이름이 선점됨. organize 생태계 검색 co-discovery를 위해 생태계 접두사 컨벤션 채택.

### Added
- **1회성 마이그레이션**: 첫 실행 시 `~/.config/otui/{settings,ui}.json`을 `~/.config/organize-gui/`로 복사(기존 파일 보존, 새 파일이 이미 있으면 건드리지 않음). launchd 스케줄 재설정 시 구 라벨 `dev.otui.organize`를 정리(bootout 시도 후 구 plist 삭제).

> 참고: 이 엔트리 이전 버전 기록의 `otui/` 경로는 당시 실제 경로이므로 그대로 둡니다.
```

- [ ] **Step 4: Verify docs have no stray `otui` outside historical entries**

Run: `grep -n "otui" README.md README.en.md README.ja.md SECURITY.md LICENSE | grep -v "tfeldmann"`
Expected: no output. Then: `grep -c "otui" CHANGELOG.md` — matches only inside pre-0.8.0 historical bullets.

- [ ] **Step 5: Final full verification**

```bash
python3 -m unittest discover -s tests -v
python3 scripts/build_app.py && plutil -lint "Organize GUI.app/Contents/Info.plist" && python3 -m organize_gui --version
```
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "docs: rebrand README/SECURITY/LICENSE/CHANGELOG for organize-gui 0.8.0"
```

---

## Follow-ups (human, after plan execution)

1. GitHub: rename `dainslife/otui` → `dainslife/organize-gui` (Settings → General → Rename). Old URL redirects automatically.
2. Local: delete stale `otui.app` from `/Applications` if installed; move the new `Organize GUI.app` there.
3. If a schedule was previously enabled, open the app once and re-toggle 자동 실행 (legacy label is auto-cleaned on install).
4. Optional: `python3 -m build && twine upload dist/*` to claim `organize-gui` on PyPI (name was verified free on 2026-12-07).
5. Optional: update GitHub repo topics: `organize`, `file-organization`, `macos-gui`, `tkinter`, `launchd`.
