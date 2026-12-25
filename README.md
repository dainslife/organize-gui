# organize-gui

[한국어](https://github.com/dainslife/organize-gui/blob/main/README.md) | [English (by Gemini Neon)](https://github.com/dainslife/organize-gui/blob/main/README.en.md) | [日本語 (by Gemini Neon)](https://github.com/dainslife/organize-gui/blob/main/README.ja.md)


macOS의 오픈소스 파일 자동화 CLI 도구인 [**tfeldmann/organize**](https://github.com/tfeldmann/organize) (`organize-tool` v3)에 연동해 사용하는 **경량 네이티브 macOS GUI 확장 앱**입니다.

> **오픈소스 고지 (Upstream Attribution)**
> `organize-gui`는 [**tfeldmann/organize**](https://github.com/tfeldmann/organize)의 공식 프로젝트가 아닌 **독립적인 동반(companion) GUI 래퍼**입니다. 실제 파일 정리 엔진은 MIT License로 배포되는 `organize-tool`이며, 본 앱은 그 `config.yaml`을 편집·검증·실행·스케줄링할 뿐입니다. 전체 라이선스 고지는 [`THIRD_PARTY_LICENSES`](https://github.com/dainslife/organize-gui/blob/main/THIRD_PARTY_LICENSES)에 포함되어 있습니다.
> **한 줄 설치 (Zero-config):** `brew install dainslife/tap/organize-gui` — Homebrew가 검증된 `organize-tool` v3.x(현재 3.4.0 고정) 엔진을 앱 전용 venv에 함께 설치하므로 **별도의 `pip`/`uv` 엔진 설치가 필요 없습니다.**

> **AI 제작 고지**: 이 프로젝트의 코드, 문서, 패키징 스크립트, 아이콘 생성기 전체는 **순전히 AI(Gemini 및 OpenCode 에이전트)로 작성**되었습니다.  
> **다국어 번역 고지**: `README.en.md`, `README.ja.md` 및 앱 내 영어·일본어 인터페이스는 **Gemini Neon**을 통해 작성되었습니다.

## 원본 프로젝트 연동 안내

`organize-gui`는 독립적인 파일 정리 엔진이 아니라, [**tfeldmann/organize**](https://github.com/tfeldmann/organize) (`organize-tool` v3)의 `config.yaml`을 시각적으로 편집·검증·실행하고 macOS `launchd`에 스케줄을 등록해 주는 **동반(companion) GUI 도구**입니다.

- 본 프로젝트는 `tfeldmann/organize`의 공식 프로젝트가 아니며, 원작자(Thomas Feldmann)와 공식적인 제휴·후원 관계가 없습니다.
- 실제 파일 이동·이름 변경·삭제·PDF 텍스트 추출 등의 자동화 실행은 로컬에 설치된 `organize` CLI가 수행합니다.

## 주요 기능

- **네이티브 macOS `.app` GUI (`Organize GUI.app`)**: 외부 GUI 프레임워크나 Electron 없이 Python 내장 `tkinter`/`ttk`와 `PyYAML`만으로 동작합니다. `/Applications`나 Dock에 올려 일반 맥 앱처럼 실행할 수 있으며, 창 제목과 **설정 / 정보** 창에서 현재 버전을 확인할 수 있습니다.
- **번들 엔진 자동 탐색 및 검증**: `organize` 실행 파일을 **사용자 지정 경로 → Homebrew가 `libexec`에 설치한 번들 venv → 시스템 PATH** 순으로 해석합니다. 시작 시 `<binary> --version`으로 실행 가능 여부와 버전을 확인하며, 잘못된 경로는 GUI 대화상자로 안내하고 번들 엔진으로 자동 대체합니다. **설정 / 정보 → 엔진 / 실행 파일 경로**에서 현재 경로·버전을 확인하거나 pipx/uv로 관리하는 엔진을 직접 지정하고 번들 기본값으로 되돌릴 수 있습니다.
- **규칙 목록 다중 선택 · 우클릭 · 선택 범위 실행**: 클릭·`⌘`/`Ctrl`+클릭·`Shift`+클릭으로 여러 규칙을 선택하면 상단 **[시뮬레이션]/[실제 실행]** 버튼이 `선택된 N개의 …`로 바뀌며 선택한 규칙만 검사·시뮬레이션·실행합니다(현재 편집 스냅샷을 `--stdin`으로 전달, `config.yaml` 미저장). 목록 빈 영역 클릭 또는 `Esc`로 선택을 해제하면 `전체 …`로 모든 규칙이 대상입니다. 규칙 우클릭 메뉴에서 **이 규칙만 검사/시뮬레이션/실행**, 이름 변경, 복제, 활성/비활성, 위/아래 이동, 삭제를 지원합니다.
- **시각적 규칙 편집기 & 전체 YAML 탭**: 규칙 활성화(`ON/OFF`), 순서 이동, 복제·삭제, macOS 폴더 선택 창(`+ 폴더 선택...`), 자주 쓰는 필터·액션 프리셋 원클릭 삽입, 전체 `config.yaml` 원문 편집을 지원합니다.
- **자연어 규칙 생성 (Cal366 스타일 로컬 파서 + LLM 문법 하네스)**:
  - **로컬 파서 (오프라인·무료·즉시)**: API 키 없이 한국어/영어 문장으로 `locations`, `filters`, `actions`를 즉시 생성합니다.
  - **LLM 생성 (선택 기능)**: Google Gemini, OpenAI, Anthropic Claude, OpenRouter, OpenCode Go, 로컬 Ollama 및 OpenAI 호환 커스텀 엔드포인트를 지원합니다. 생성된 YAML은 별도 외부 의존성 `organize-harness`(무결성 SHA-256 검증)가 자동 검증·보정합니다.
  - **파일 유형 분류 하네스**: LLM이 "문서/스프레드시트/발표자료/이미지/디자인/3D/전자책/압축/데이터/설정/코드" 같은 카테고리를 일관된 확장자 목록으로 만들도록 20개 카테고리·약 490개 확장자를 시스템 프롬프트에 내장하고, `extension` 필터에 카테고리 단어가 오면 실제 확장자 목록으로 자동 확장·정규화합니다. 한국 한컴(HWP/HWPX/HWT/HML/GUL·CELL·SHOW·ALZ/EGG), 일본 Ichitaro(JTD/JTT), 중국 WPS(WPS/WPT·ET/ETT·DPS/DPT)·OFD/CAJ/CEB, iWork(PAGES/NUMBERS/KEY), OpenDocument(ODT/ODS/ODP), WordPerfect/AbiWord/StarOffice, XPS, 전자책(EPUB/MOBI/AZW3/FB2/DJVU/CBZ/CBR) 등 각국 비주류 문서도 포함합니다.
  - **자동 생성 안전 정책 (부정 사용·사보타주 대비)**: LLM·로컬 파서가 만든 규칙은 편집기에 적용되기 전에 하네스가 강제 검사합니다. `shell`/`python`/`write`/`symlink`/`hardlink`/영구 `delete` 액션과 `python` 필터 차단(삭제는 `trash`만), 시스템 폴더·홈 전체·민감 폴더(`~/Library`, `~/.ssh`, `~/.config` 등)·볼륨 루트·경로 이탈·안전하지 않은 플레이스홀더 대상 금지, `trash`/`rename` 규칙에는 실질적인 좁히기 필터 필수(`filter_mode: any`면 모든 필터), `{path.unlink()}`처럼 허용 목록에 없는 템플릿 호출 차단, 응답 32KB·필터 32·액션 16·경로 16개 제한. 위반 시 LLM은 오류 피드백으로 1회 자동 수정 후에도 위반이면 거부하며(`refusal:` 응답은 즉시 사유 표시), 로컬 파서도 같은 정책으로 차단합니다. 수동 편집/YAML에는 이 자동 생성 정책을 강제하지 않지만, 별도 **팻핑거 가드**가 3회 경고를 표시합니다.
  - **팻핑거 가드 — 영구 손실·파멸적 결과 3회 경고 & `[허가 됨]`**: `delete`, `shell`/`python`(액션·필터), `write`, `on_conflict: overwrite`, 파일 내용 기반 플레이스홀더 대상, 시뮬레이션 중에도 실행되는 템플릿 메서드 호출(`{path.unlink()}` 등) 등 **되돌릴 수 없는 손실**과, 필터 없이/전체 매칭으로 `trash`·`move`·`copy`·`rename`·링크를 하거나 홈 전체·시스템·민감 폴더·볼륨 루트·경로 이탈을 대상으로 하는 **파멸적 결과**를 탐지합니다. 위험 규칙의 **생성**(원문 YAML 적용, 프리셋·레시피 추가, 복제, LLM·로컬 생성 적용, 위험 규칙 저장)은 **매번 무조건 3회** 기본값 '아니오' 확인을 표시하며 하나라도 취소하면 진행하지 않습니다. **실행**(전체/선택/우클릭) 시 3회 확인 후 그 규칙에 **`[허가 됨]` 태그**를 붙여 `~/.config/organize-gui/approved_rules.json`에 규칙 내용 해시로 저장하고, **허가 된 규칙**은 이후 생성·실행·루틴 등록에서 팻핑거 3회 경고를 건너뜁니다(일반 실행 확인은 유지, 규칙 내용을 조금이라도 고치면 허가가 풀려 다시 3회 경고). 시뮬레이션은 `python` 필터·`run_in_simulation` 코드가 있을 때만, 자동 실행(루틴) 등록은 활성 위험 규칙이 있으면 3회 경고합니다(등록만으로는 허가되지 않음).
  - **외부 하네스 의존성 & 사용자 정의 하네스**: 하네스는 **별도 GitHub 저장소** [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness)의 독립 패키지(`v1.0.1` 태그)로 완전히 분리되어 있고, 앱은 고정 SHA-256 매니페스트(`organize_gui/harness_manifest.json`)와 일치할 때만 제작자 제공 하네스를 별도로 호출합니다. LLM 설정 창의 **규칙 생성 하네스** 라디오에서 **제작자 제공 하네스** 또는 **사용자 정의 하네스**를 고릅니다. 제작자 제공 하네스를 고르면 사용자 정의 하네스 영역(경로·찾기·생성·안내)은 **취소선+회색 글씨로 비활성화**됩니다. 사용자 정의 하네스는 **찾기…**(Finder 파일 선택) 또는 **생성**(OrGui 설정 영역 `~/.config/organize-gui/harnesses/`에 템플릿 생성 및 경로 지정)으로 고르며, 신뢰하는 로컬 Python 코드로 실행되고 무결성 검증 대상은 아닙니다. 다만 **저장할 때와 이를 사용해 규칙을 생성할 때마다 3회 팻핑거 경고** 후에만 실행되며, 위험 평가와 팻핑거 가드는 어떤 하네스를 고르든 검증된 제작자 제공 하네스 기준으로 동작합니다.
- **macOS 네이티브 자동 실행 스케줄러 (`launchd`)**: 상단 **자동 실행** 버튼으로 `~/Library/LaunchAgents/dev.organizegui.organize.plist`를 생성·등록해 주기 실행(`StartInterval`), 매일/매주 예약(`StartCalendarInterval`), 폴더 변경 감지(`WatchPaths`)를 **앱이 꺼져 있을 때도 대기 메모리 0MB**로 실행할 수 있습니다.
- **앱 내 다국어(한국어/영어/일본어) 및 내장 매뉴얼**: 상단 **설정 / 정보**에서 표시 언어와 내장 사용 매뉴얼 언어를 즉시 전환할 수 있으며, 저장소 링크(`https://github.com/dainslife/organize-gui`)도 바로 열 수 있습니다.
- **안전 장치**: 저장(`⌘S`) 시 원자적 쓰기(`os.replace`)와 `config.yaml.bak` 자동 백업을 수행하며, `문법 검사(check)` → `시뮬레이션(sim)` → `실제 실행(run)` 흐름을 제공합니다. 시뮬레이션·실행은 시간 제한 없이 끝까지 진행되며 **[■ 중지]**(`⌘.`)로 언제든 멈출 수 있습니다(중지 전 처리 내역은 콘솔에 남음). 3단계 경고 대상인 미승인 위험 규칙은 규칙 목록에 `⚠`로 표시됩니다. 단축키: `⌘S` 저장, `⇧⌘S` 다른 이름으로 저장, `⌘O` 열기, `⌘N` 새 규칙, `⌘.` 중지.

## 오프라인 동작 및 개인정보 처리방침

- **기본 기능 100% 오프라인 / 개인정보 수집·전송 없음**: 규칙 편집기, 로컬 자연어 파서, `organize` 실행, `launchd` 스케줄러, 다국어 UI, 설정 저장 등 `organize-gui`의 모든 기본 기능은 **완전한 오프라인 로컬 환경**에서 동작합니다. `organize-gui`에는 텔레메트리, 애널리틱스, 크래시 리포팅, 외부 서버 통신 코드가 없으며 어떠한 개인정보나 파일 목록도 개발자 또는 제3자에게 수집·전송하지 않습니다.
- **LLM 기능 사용 시 개인정보 및 책임 범위**: 사용자가 **선택적으로** 본인의 API 키와 엔드포인트를 등록해 `LLM 생성` 기능을 실행하는 경우, 사용자가 입력한 자연어 프롬프트(및 오류 복구 시 생성된 규칙 YAML)는 사용자의 컴퓨터에서 사용자가 지정한 LLM 서버 제공자로 직접 전송됩니다. 이 과정에서 발생할 수 있는 개인정보 보호, 데이터 보관·학습, 보안, 과금 및 약관 준수 문제는 **전적으로 사용자와 해당 LLM 서버 제공자 간의 문제**이며, `organize-gui` 및 본 저장소는 이에 관여하지 않으며 어떠한 책임도 지지 않습니다.
- **로컬 저장 파일**: 사용자가 입력한 API 키는 `~/.config/organize-gui/settings.json`(파일 권한 `0600`)에, UI 언어 설정은 `~/.config/organize-gui/ui.json`에, 사용자 지정 엔진 경로는 `~/.config/organize-gui/engine.json`에 로컬로만 저장됩니다. `organize`의 `config.yaml`은 사용자가 편집기에서 저장할 때만 변경됩니다.

## 시작하기

### DMG로 설치 (Apple Silicon · 의존성 모두 포함)
[Releases](https://github.com/dainslife/organize-gui/releases)에서 `organize-gui-<버전>-macos-arm64.dmg`를 내려받아 열고 `Organize GUI.app`을 `Applications`로 끌어 놓으면 설치가 끝납니다. 앱 안에 **Python 3.12 + Tcl/Tk, PyYAML, `organize-tool` 3.4.0 엔진, 검증된 `organize-harness`**가 모두 들어 있어 Homebrew·pip·Python을 따로 설치할 필요가 없습니다. 엔진은 설정 / 정보에 `번들`로 표시되며, 자동 실행(launchd)도 앱 안의 엔진을 사용합니다. 설치 확인: `"/Applications/Organize GUI.app/Contents/MacOS/Organize GUI" --self-test`. 앱은 Apple 공증을 받지 않았으므로 처음 열 때 차단되면 **시스템 설정 → 개인정보 보호 및 보안 → "그래도 열기"**를 누르거나 `xattr -cr "/Applications/Organize GUI.app"`을 실행하세요. (Intel Mac은 아래 Homebrew 또는 pip 설치를 사용하세요.)

### 1. Homebrew 한 줄 설치 (권장)
```bash
brew install dainslife/tap/organize-gui
organize-gui
```
Homebrew formula가 `organize-tool` v3.4.0(고정)과 그 의존성을 **앱 전용 venv**(`$(brew --prefix)/opt/organize-gui/libexec`)에 설치하고, `bin/`에는 `organize-gui` 런처만 노출합니다. 기존에 `/opt/homebrew/bin/organize`를 쓰던 환경도 덮어쓰지 않습니다.

- 기존 `~/.config/organize/config.yaml`(또는 `~/Library/Application Support/organize/config.yaml`)은 **시작 시 읽기만** 하며, 사용자가 저장할 때만 원자적으로 갱신합니다.
- pipx/uv/시스템 Python으로 관리하는 `organize`가 있다면 **설정 / 정보 → 엔진 / 실행 파일 경로**에서 해당 실행 파일을 지정하세요. **번들 기본값으로 초기화** 버튼으로 언제든 Homebrew 번들 엔진으로 돌아갈 수 있습니다.
- `launchd` 자동 실행은 해석된 엔진의 **절대 경로**를 plist에 기록하므로, 앱을 닫아도 동일한 엔진으로 실행됩니다.

### 2. pip / uv로 설치 (엔진 별도 선택)
```bash
# 엔진까지 같은 venv에 함께 설치
pip install "organize-gui[engine]"

# 또는 기존 organize-tool을 그대로 사용
pip install organize-gui
```
> 하네스는 별도 저장소 [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness)에서 개발·배포되며 PyPI `organize-harness==1.0.1`으로 설치됩니다(앱은 SHA-256 매니페스트로 설치본을 추가 검증). 소스 체크아웃에서 테스트를 돌리기 전에 `pip install organize-harness==1.0.1`을 실행하세요. `python3 scripts/build_app.py`는 설치된 외부 패키지를 `Organize GUI.app`에 번들하며, 이 저장소 안에는 하네스 소스가 없습니다.
별도로 설치한 `organize`는 활성 venv의 `sys.prefix/bin/organize`에서 먼저 찾고, 없으면 시스템 PATH를 사용합니다.

### 3. 소스에서 실행 또는 `.app` 빌드
```bash
# macOS .app 번들 빌드 후 실행 (LICENSE/THIRD_PARTY_LICENSES도 함께 복사됨)
python3 scripts/build_app.py
open "Organize GUI.app"

# 터미널에서 바로 실행
python3 -m organize_gui          # GUI 실행

# 릴리스용 독립 실행 DMG 빌드 (uv 필요, 작동에 필요한 파일만 포함)
python3 scripts/build_release.py # → dist/organize-gui-<버전>-macos-<arch>.dmg
```

### 4. Homebrew formula를 로컬 소스로 테스트
```bash
# 릴리스 태그 대신 현재 작업 트리로 빌드 (개발자용)
brew install --build-from-source --HEAD dainslife/tap/organize-gui
brew test dainslife/tap/organize-gui
```

> **macOS Gatekeeper 안내**: 다른 맥에서 내려받은 미서명 `Organize GUI.app`을 열 때 *"확인되지 않은 개발자"* 경고가 표시되면 Finder에서 `Organize GUI.app`을 **우클릭 → 열기**하거나 터미널에서 `xattr -cr "Organize GUI.app"`을 실행한 뒤 열어 주세요.

## 오픈소스 및 서드파티 고지

- 본 프로젝트는 오픈소스로 공개되며, 아래 오픈소스 소프트웨어에 연동하거나 의존합니다.
  - [**tfeldmann/organize**](https://github.com/tfeldmann/organize) (`organize-tool`) — MIT License, Copyright (c) Thomas Feldmann
  - [**PyYAML**](https://github.com/yaml/pyyaml) — MIT License
  - **Python Standard Library** — Python Software Foundation License
- **전체 라이선스 전문**: upstream MIT 라이선스 전문과 저작권 고지는 [`THIRD_PARTY_LICENSES`](https://github.com/dainslife/organize-gui/blob/main/THIRD_PARTY_LICENSES)에 수록되어 있으며, `.app` 번들 내부 `Contents/Resources/THIRD_PARTY_LICENSES`에도 함께 배포됩니다.
- **본 프로젝트 라이선스**: `organize-gui`는 [MIT License](https://github.com/dainslife/organize-gui/blob/main/LICENSE)로 배포됩니다. 자유롭게 사용·수정·재배포할 수 있으며 전문은 [`LICENSE`](https://github.com/dainslife/organize-gui/blob/main/LICENSE)를 참고하세요.
- **기여 (Contributing)**: 버그 리포트와 Pull Request를 환영합니다. PR 전에 `python3 -m unittest discover -s tests` 통과를 확인해 주세요. AI 에이전트(Copilot·Claude·Gemini 등)를 활용한 기여도 환영하며, 리뷰는 사람이 수행합니다.
- **보안 취약점 보고**: 공개 이슈로 올리지 말고 [`SECURITY.md`](https://github.com/dainslife/organize-gui/blob/main/SECURITY.md)의 절차에 따라 비공개로 보고해 주세요.
- 상세한 버전별 변경 이력과 에이전트 유지보수 가이드는 [`CHANGELOG.md`](https://github.com/dainslife/organize-gui/blob/main/CHANGELOG.md)를 참고하세요.

## 후원 (Donate)

organize-gui가 도움이 됐다면 [GitHub Sponsors](https://github.com/sponsors/dainslife)에서 저자를 후원할 수 있습니다.

- 후원금은 **organize-gui 저자(개인)**에게 귀속되며, upstream [tfeldmann/organize](https://github.com/tfeldmann/organize)와는 무관합니다.

## 면책조항 (Disclaimer)

본 소프트웨어는 어떠한 명시적·묵시적 보증 없이 **"있는 그대로(AS IS)"** 제공됩니다. 파일 자동화 규칙(`move`, `rename`, `trash`, `delete`, `shell`, `python` 등)은 사용자의 로컬 파일을 영구적으로 변경하거나 삭제할 수 있습니다.

- 모든 규칙을 실제 실행하거나 `launchd` 자동 실행에 등록하기 전에 반드시 **시뮬레이션(`organize sim`)**으로 대상 파일을 확인하고 중요한 데이터는 별도로 백업하십시오.
- 본 소프트웨어(및 AI가 생성한 코드·규칙)의 사용으로 인해 발생하는 데이터 손실, 파일 손상, 시스템 장애, API 요금 발생 등 직·간접적 손해에 대해 제작자 및 기여자는 어떠한 법적 책임도 지지 않습니다.
