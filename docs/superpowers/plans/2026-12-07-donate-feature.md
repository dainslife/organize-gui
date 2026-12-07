# Donate Feature Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add GitHub Sponsors-based donations: FUNDING.yml (repo Sponsor button), a Donate section in all three READMEs, a sponsor row in the app's Settings/About window, and ship it as release 0.8.1 (dmg + GitHub release + PyPI + brew tap).

**Architecture:** i18n constants/keys drive both the GUI row and tests. The GUI change is one new row in the existing Settings/About dialog following the `repo_row`/`up_row` pattern. Release reuses the 0.8.0 routine.

**Tech Stack:** Python stdlib tkinter (GUI row), YAML (FUNDING.yml), Markdown (READMEs), setuptools/uv/twine, hdiutil, gh CLI, Homebrew tap.

**Spec:** `docs/superpowers/specs/2026-12-07-donate-feature-design.md`

## Global Constraints

- `DONATE_URL = "https://github.com/sponsors/dainslife"` (exact value).
- Copy rule: donation copy must state it goes to the **organize-gui author (an individual)** and is **unrelated to upstream tfeldmann/organize** (ko/en/ja, each language's natural phrasing).
- Main toolbar untouched; only the Settings/About dialog changes.
- No new dependencies; stdlib + PyYAML only.
- Every task ends green: `python3 -m unittest discover -s tests` passes.
- Version bumps to `0.8.1` in `organize_gui/__init__.py`.

## Review Focus

1. Sponsor page is 404 until GitHub approves the Sponsors application — the link is correct but may not resolve yet; a reviewer must not "fix" the URL. No test pins this (external state); noted in Task 4 release notes wording.
2. README copy must not imply upstream receives donations — pinned by grep check in Task 3 (copy includes the "unrelated to upstream" statement in all three languages).
3. The `tr()` keys must exist for all three languages or the About dialog renders a raw key — pinned by `test_all_languages_share_same_translation_keys` (existing) plus new key-existence assertions in Task 2.
4. The sponsor row must open the URL in the user's browser without blocking the Tk main loop — same `webbrowser.open` pattern as `repo_row`/`up_row` (Task 2, code pattern reference).
5. Release artifacts must all move together (dmg, PyPI, tap) or users get inconsistent versions — pinned by verification steps in Task 4.

---

### Task 1: FUNDING.yml

**Files:**
- Create: `.github/FUNDING.yml`

**Interfaces:**
- Produces: GitHub's automatic "Sponsor this project" button in the repo header. No code consumes it.

- [ ] **Step 1: Create the file**

Exact content:
```yaml
github: dainslife
```

- [ ] **Step 2: Verify it parses and is the only content**

Run: `python3 -c "import yaml; print(yaml.safe_load(open('.github/FUNDING.yml')))"`
Expected: `{'github': 'dainslife'}`

- [ ] **Step 3: Commit**

```bash
git add .github/FUNDING.yml
git commit -m "feat: add FUNDING.yml (GitHub Sponsors)"
```

### Task 2: i18n constants/keys + About-dialog sponsor row

**Files:**
- Modify: `organize_gui/i18n.py:15-16` (URL constants block), `TRANSLATIONS` dict (all 3 langs), `organize_gui/gui.py:1212-1224` (About dialog rows)
- Test: `tests/test_i18n.py`

**Interfaces:**
- Consumes: existing `tr(lang, key)` API and `REPO_URL`/`UPSTREAM_URL` constants pattern (`i18n.py:15-16`), `webbrowser.open` row pattern (`gui.py:1212-1224`).
- Produces: `DONATE_URL` constant (`"https://github.com/sponsors/dainslife"`), `tr` key `"btn_open_donate"` present in ko/en/ja. Task 3's READMEs and Task 4's release consume the URL value only.

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_i18n.py` (import `DONATE_URL` alongside `REPO_URL`):

```python
def test_donate_url_and_key(self) -> None:
    self.assertEqual(DONATE_URL, "https://github.com/sponsors/dainslife")
    for lang in ("ko", "en", "ja"):
        self.assertIn("btn_open_donate", TRANSLATIONS[lang])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python3 -m unittest tests.test_i18n -v`
Expected: FAIL with `ImportError: cannot import name 'DONATE_URL'`

- [ ] **Step 3: Implement**

- `i18n.py`: add `DONATE_URL = "https://github.com/sponsors/dainslife"` next to `REPO_URL`/`UPSTREAM_URL`; add `"btn_open_donate"` to each language dict following each language's existing `btn_open_*` value style (ko: 후원 페이지 열기..., en: Open sponsor page..., ja: スポンサーページを開く...).
- `gui.py` About dialog: after the `up_row` block, add a third row in the identical pattern — a `ttk.Label` showing `DONATE_URL` (`style="Path.TLabel"`) and a `ttk.Button` labeled `tr(self.lang, "btn_open_donate")` with `command=lambda: webbrowser.open(DONATE_URL)`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m unittest discover -s tests -v`
Expected: PASS (32 existing + 1 new)

- [ ] **Step 5: Commit**

```bash
git add organize_gui/i18n.py organize_gui/gui.py tests/test_i18n.py
git commit -m "feat: sponsor row in Settings/About + i18n donate key"
```

### Task 3: README donate sections (ko / en / ja)

**Files:**
- Modify: `README.md` (before `## 면책조항`), `README.en.md` (before `## Disclaimer`), `README.ja.md` (before its corresponding disclaimer section)

**Interfaces:**
- Consumes: `DONATE_URL` value from Task 2 (hardcoded in prose).

- [ ] **Step 1: Add the section in each language**

Content skeleton (per language, natural phrasing):
- ko heading: `## 후원 (Donate)`; body: "organize-gui가 도움이 됐다면 [GitHub Sponsors](https://github.com/sponsors/dainslife)에서 저자를 후원할 수 있습니다." + bullet: "후원금은 **organize-gui 저자(개인)**에게 귀속되며, upstream [tfeldmann/organize](https://github.com/tfeldmann/organize)와는 무관합니다."
- en heading: `## Donate`; en/ja equivalents of the same two statements.

- [ ] **Step 2: Verify all three carry the disclaimer and URL**

Run: `grep -l "sponsors/dainslife" README.md README.en.md README.ja.md` (expect 3) and `grep -c "tfeldmann/organize와는 무관\|unrelated to the upstream\|無関係" README*.md` (expect ≥1 in each file)

- [ ] **Step 3: Commit**

```bash
git add README.md README.en.md README.ja.md
git commit -m "docs: donate sections with author-attribution disclaimer in READMEs"
```

### Task 4: Release 0.8.1

**Files:**
- Modify: `organize_gui/__init__.py:3` (`__version__ = "0.8.1"`), `CHANGELOG.md` (new `## [0.8.1]` entry at top, before `## [0.8.0]`), `$(brew --repository dainslife/tap)/Formula/organize-gui.rb` (url + sha256)
- Create: `dist/*` (uv build), `organize-gui-0.8.1.dmg`

**Interfaces:**
- Consumes: `~/.pypirc` (token, already configured), `gh` CLI auth, tap repo at `$(brew --repository dainslife/tap)`.
- Produces: GitHub release `v0.8.1` (Latest), PyPI `organize-gui==0.8.1`, updated tap formula.

- [ ] **Step 1: Bump version + CHANGELOG entry**

`__version__ = "0.8.1"`. CHANGELOG entry summarizing: FUNDING.yml, README donate sections, Settings/About sponsor row. Run full suite.

- [ ] **Step 2: Commit + push**

```bash
git add -A && git commit -m "feat: donation support (FUNDING.yml, README sections, About sponsor row) — v0.8.1" && git push origin main
```

- [ ] **Step 3: Build dmg + verify**

```bash
python3 scripts/build_app.py
plutil -lint "Organize GUI.app/Contents/Info.plist"
python3 -m organize_gui --version   # expect: organize-gui 0.8.1
hdiutil create -volname "Organize GUI" -srcfolder "Organize GUI.app" -ov -format UDZO organize-gui-0.8.1.dmg
hdiutil verify organize-gui-0.8.1.dmg   # expect: VALID
```

- [ ] **Step 4: Tag + GitHub release**

Write release notes to a temp file (highlights: donate support; note that the sponsor link activates once GitHub approves the Sponsors application). Then:

```bash
git tag v0.8.1 && git push origin v0.8.1
gh release create v0.8.1 organize-gui-0.8.1.dmg --title "organize-gui 0.8.1 — donation support" --notes-file <notes> --latest
```

- [ ] **Step 5: PyPI**

```bash
uv build && uvx twine check dist/* && uvx twine upload dist/organize_gui-0.8.1*
curl -s https://pypi.org/pypi/organize-gui/json | python3 -c "import json,sys; print(json.load(sys.stdin)['info']['version'])"   # expect: 0.8.1
```
(If the previous version's files sit in `dist/`, clear `dist/` first.)

- [ ] **Step 6: brew tap update**

Fetch the v0.8.1 tag tarball, compute `shasum -a 256`, update `url`/`sha256` in `Formula/organize-gui.rb`, commit + push in the tap repo, then verify:

```bash
brew upgrade dainslife/tap/organize-gui && organize-gui --version   # expect: organize-gui 0.8.1
```

---

## Follow-ups (human)

1. Sponsors application approval (pending at GitHub) — once approved, `https://github.com/sponsors/dainslife` goes live and all links work.
2. Optional: re-scope the PyPI token to project-scope after this upload.
