# organize-gui

[한국어](./README.md) | [English (by Gemini Neon)](./README.en.md) | [日本語 (by Gemini Neon)](./README.ja.md)

🌐 공식 사이트: **https://dainslife.github.io/organize-gui/**

macOS의 오픈소스 파일 자동화 CLI 도구인 [**tfeldmann/organize**](https://github.com/tfeldmann/organize) (`organize-tool` v3)에 연동해 사용하는 **경량 네이티브 macOS GUI / ~TUI~ 확장 앱**입니다.

> **AI 제작 고지**: 이 프로젝트의 코드, 문서, 패키징 스크립트, 아이콘 생성기 전체는 **순전히 AI(Gemini 및 OpenCode 에이전트)로 작성**되었습니다.  
> **다국어 번역 고지**: `README.en.md`, `README.ja.md` 및 앱 내 영어·일본어 인터페이스는 **Gemini Neon**을 통해 작성되었습니다.

## 원본 프로젝트 연동 안내

`organize-gui`는 독립적인 파일 정리 엔진이 아니라, [**tfeldmann/organize**](https://github.com/tfeldmann/organize) (`organize-tool` v3)의 `config.yaml`을 시각적으로 편집·검증·실행하고 macOS `launchd`에 스케줄을 등록해 주는 **동반(companion) GUI/TUI 도구**입니다.

- 본 프로젝트는 `tfeldmann/organize`의 공식 프로젝트가 아니며, 원작자(Thomas Feldmann)와 공식적인 제휴·후원 관계가 없습니다.
- 실제 파일 이동·이름 변경·삭제·PDF 텍스트 추출 등의 자동화 실행은 로컬에 설치된 `organize` CLI가 수행합니다.

## 주요 기능

- **네이티브 macOS `.app` GUI (`Organize GUI.app`)**: 외부 GUI 프레임워크나 Electron 없이 Python 내장 `tkinter`/`ttk`와 `PyYAML`만으로 동작합니다. `/Applications`나 Dock에 올려 일반 맥 앱처럼 실행할 수 있으며, 창 제목과 **설정 / 정보** 창에서 현재 버전을 확인할 수 있습니다.
- **시각적 규칙 편집기 & 전체 YAML 탭**: 규칙 활성화(`ON/OFF`), 순서 이동, 복제·삭제, macOS 폴더 선택 창(`+ 폴더 선택...`), 자주 쓰는 필터·액션 프리셋 원클릭 삽입, 전체 `config.yaml` 원문 편집을 지원합니다.
- **자연어 규칙 생성 (Cal366 스타일 로컬 파서 + LLM 문법 하네스)**:
  - **로컬 파서 (오프라인·무료·즉시)**: API 키 없이 한국어/영어 문장으로 `locations`, `filters`, `actions`를 즉시 생성합니다.
  - **LLM 생성 (선택 기능)**: Google Gemini, OpenAI, Anthropic Claude, OpenRouter, OpenCode Go, 로컬 Ollama 및 OpenAI 호환 커스텀 엔드포인트를 지원합니다. 생성된 YAML은 `organize` v3 문법 하네스(`organize_gui/harness.py`)가 자동 검증·보정합니다.
- **macOS 네이티브 자동 실행 스케줄러 (`launchd`)**: 상단 **자동 실행** 버튼으로 `~/Library/LaunchAgents/dev.organizegui.organize.plist`를 생성·등록해 주기 실행(`StartInterval`), 매일/매주 예약(`StartCalendarInterval`), 폴더 변경 감지(`WatchPaths`)를 **앱이 꺼져 있을 때도 대기 메모리 0MB**로 실행할 수 있습니다.
- **앱 내 다국어(한국어/영어/일본어) 및 내장 매뉴얼**: 상단 **설정 / 정보**에서 표시 언어와 내장 사용 매뉴얼 언어를 즉시 전환할 수 있으며, 저장소 링크(`https://github.com/dainslife/organize-gui`)도 바로 열 수 있습니다.
- **안전 장치**: 저장(`⌘S`) 시 원자적 쓰기(`os.replace`)와 `config.yaml.bak` 자동 백업을 수행하며, `문법 검사(check)` → `시뮬레이션(sim)` → `실제 실행(run)` 흐름을 제공합니다.

## 오프라인 동작 및 개인정보 처리방침

- **기본 기능 100% 오프라인 / 개인정보 수집·전송 없음**: 규칙 편집기, 로컬 자연어 파서, `organize` 실행, `launchd` 스케줄러, 다국어 UI, 설정 저장 등 `organize-gui`의 모든 기본 기능은 **완전한 오프라인 로컬 환경**에서 동작합니다. `organize-gui`에는 텔레메트리, 애널리틱스, 크래시 리포팅, 외부 서버 통신 코드가 없으며 어떠한 개인정보나 파일 목록도 개발자 또는 제3자에게 수집·전송하지 않습니다.
- **LLM 기능 사용 시 개인정보 및 책임 범위**: 사용자가 **선택적으로** 본인의 API 키와 엔드포인트를 등록해 `LLM 생성` 기능을 실행하는 경우, 사용자가 입력한 자연어 프롬프트(및 오류 복구 시 생성된 규칙 YAML)는 사용자의 컴퓨터에서 사용자가 지정한 LLM 서버 제공자로 직접 전송됩니다. 이 과정에서 발생할 수 있는 개인정보 보호, 데이터 보관·학습, 보안, 과금 및 약관 준수 문제는 **전적으로 사용자와 해당 LLM 서버 제공자 간의 문제**이며, `organize-gui` 및 본 저장소는 이에 관여하지 않으며 어떠한 책임도 지지 않습니다.
- **로컬 저장 파일**: 사용자가 입력한 API 키는 `~/.config/organize-gui/settings.json`(파일 권한 `0600`)에, UI 언어 설정은 `~/.config/organize-gui/ui.json`에 로컬로만 저장됩니다.

## 시작하기

### 1. 원본 `organize-tool` 설치
```bash
uv tool install organize-tool
# 또는
pip install organize-tool
```

### 2. organize-gui 설치
```bash
# Homebrew (개인 탭)
brew install dainslife/tap/organize-gui

# 또는 pip / uv
pip install organize-gui        # 또는: uv tool install organize-gui
```
설치 후 터미널에서 `organize-gui`를 실행하면 GUI가 열립니다. (GUI를 닫고 규칙만 검사·시뮬레이션하려면 `organize-gui --tui`)

### 3. 소스에서 실행 또는 `.app` 빌드
```bash
# macOS .app 번들 빌드 후 실행
python3 scripts/build_app.py
open "Organize GUI.app"

# 터미널에서 바로 실행
python3 -m organize_gui          # GUI 실행 (기본)
python3 -m organize_gui --tui    # 터미널 TUI 실행 (선택)
```

> **macOS Gatekeeper 안내**: 다른 맥에서 내려받은 미서명 `Organize GUI.app`을 열 때 *"확인되지 않은 개발자"* 경고가 표시되면 Finder에서 `Organize GUI.app`을 **우클릭 → 열기**하거나 터미널에서 `xattr -cr "Organize GUI.app"`을 실행한 뒤 열어 주세요.

## 오픈소스 및 서드파티 고지

- 본 프로젝트는 오픈소스로 공개되며, 아래 오픈소스 소프트웨어에 연동하거나 의존합니다.
  - [**tfeldmann/organize**](https://github.com/tfeldmann/organize) (`organize-tool`) — MIT License
  - [**PyYAML**](https://github.com/yaml/pyyaml) — MIT License
  - **Python Standard Library** — Python Software Foundation License
- **본 프로젝트 라이선스**: `organize-gui`는 [MIT License](./LICENSE)로 배포됩니다. 자유롭게 사용·수정·재배포할 수 있으며 전문은 [`LICENSE`](./LICENSE)를 참고하세요.
- **기여 (Contributing)**: 버그 리포트와 Pull Request를 환영합니다. PR 전에 `python3 -m unittest discover -s tests` 통과를 확인해 주세요. AI 에이전트(Copilot·Claude·Gemini 등)를 활용한 기여도 환영하며, 리뷰는 사람이 수행합니다.
- **보안 취약점 보고**: 공개 이슈로 올리지 말고 [`SECURITY.md`](./SECURITY.md)의 절차에 따라 비공개로 보고해 주세요.
- 상세한 버전별 변경 이력과 에이전트 유지보수 가이드는 [`CHANGELOG.md`](./CHANGELOG.md)를 참고하세요.

## 후원 (Donate)

organize-gui가 도움이 됐다면 [GitHub Sponsors](https://github.com/sponsors/dainslife)에서 저자를 후원할 수 있습니다.

- 후원금은 **organize-gui 저자(개인)**에게 귀속되며, upstream [tfeldmann/organize](https://github.com/tfeldmann/organize)와는 무관합니다.

## 면책조항 (Disclaimer)

본 소프트웨어는 어떠한 명시적·묵시적 보증 없이 **"있는 그대로(AS IS)"** 제공됩니다. 파일 자동화 규칙(`move`, `rename`, `trash`, `delete`, `shell`, `python` 등)은 사용자의 로컬 파일을 영구적으로 변경하거나 삭제할 수 있습니다.

- 모든 규칙을 실제 실행하거나 `launchd` 자동 실행에 등록하기 전에 반드시 **시뮬레이션(`organize sim`)**으로 대상 파일을 확인하고 중요한 데이터는 별도로 백업하십시오.
- 본 소프트웨어(및 AI가 생성한 코드·규칙)의 사용으로 인해 발생하는 데이터 손실, 파일 손상, 시스템 장애, API 요금 발생 등 직·간접적 손해에 대해 제작자 및 기여자는 어떠한 법적 책임도 지지 않습니다.
