# Changelog & Agent Maintenance Guide

이 문서는 `organize-gui`의 버전별 변경 이력과 **후속 에이전트/개발자가 유지보수할 때 반드시 알아야 할 아키텍처·제약 사항**을 기록합니다.

## Agent Maintenance Notes

- **핵심 설계 원칙**
  - 외부 GUI 프레임워크나 LLM SDK 의존성 없이 **Python 표준 라이브러리(`tkinter`, `curses`, `urllib`, `plistlib`, `zlib`) + `PyYAML`**만으로 동작해야 합니다.
  - 기본 실행 모드(`organize-gui` / `python3 -m organize_gui` / `Organize GUI.app`)는 항상 **네이티브 GUI**입니다. (터미널 TUI는 0.8.4에서 제거됨)
  - LLM이 생성한 YAML은 반드시 별도 저장소의 외부 의존성 `organize-harness`([`dainslife/organize-harness`](https://github.com/dainslife/organize-harness), `v1.0.1` 태그 고정)의 `sanitize_and_validate_rule()`을 통과해야 하며, `organize` v1/v2 구버전 키(`folders`, `filename`, `filesize`, `{trash: true}` 등)는 v3 문법으로 자동 보정하거나 차단합니다.
- **모듈 구조**
  - `organize_gui/engine.py`: `organize` 엔진 해석기 — 사용자 지정 경로(`~/.config/organize-gui/engine.json`) → Homebrew/앱 번들 venv(`libexec/bin/organize`) → 시스템 PATH 순으로 탐색하고, `<binary> --version`으로 실행 가능 여부·버전을 검증. 잘못된 사용자 경로는 번들 엔진으로 폴백
  - `organize_gui/rule_selection.py`: 규칙 목록 다중 선택(클릭·⌘/Ctrl·Shift·키보드)과 일괄 복제/삭제/이동 인덱스 변환 순수 로직. Tk 없이 단위 테스트 가능
  - `organize_gui/config.py`: `config.yaml` 경로 탐색, YAML 로드/저장(`.bak` 자동 백업), `check`/`sim`/`run` 서브프로세스 래퍼(선택 규칙은 `--stdin` 스냅샷), v3 필터/액션 프리셋 정의. 실행 파일 탐색은 `engine.py`에 위임
  - **별도 저장소** [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness) (`organize_harness` 모듈, 배포명 `organize-harness`, 현재 `v1.0.1` 태그): 앱 저장소와 **완전히 분리된 외부 하네스 저장소**. 앱 저장소에는 하네스 소스/심볼릭 링크가 없고 설치된 외부 패키지만 사용. `organize` v3 문법 화이트리스트, 파일 유형 분류표(20개 카테고리·약 490개 확장자), 시스템 프롬프트(분류표 + `GENERATION SAFETY POLICY`), `extension` 필터 정규화/카테고리 확장, 자동 생성 안전 정책(`generation_safety_errors`), `refusal:` 계약(`extract_refusal`), 팻핑거 위험 평가(`assess_rule_risk`/`RiskAssessment`), 사용자 정의 하네스 시작 템플릿(`CUSTOM_HARNESS_TEMPLATE`)을 제공. 앱 import 없음. 파일 유형 취향은 `CATEGORY_EXTENSIONS`만 고치면 프롬프트·자동 확장·검증에 함께 반영됨
  - `organize_gui/harness_runtime.py`: 외부 하네스 로더. 내장 하네스는 `organize_gui/harness_manifest.json`의 SHA-256과 일치할 때만 사용(불일치 시 `HarnessIntegrityError`), 사용자 정의 하네스는 `~/.config/organize-gui/harness.json`(`mode: builtin|custom`, `custom_path`, `0600`)으로 명시 선택 시에만 로드. API 버전 1 계약 검증, `assess_rule_risk()`는 항상 검증된 내장 하네스만 사용(무결성 실패 시 fail-closed), `create_custom_harness_file()`은 검증된 내장 템플릿을 `~/.config/organize-gui/harnesses/custom_harness*.py`(`0600`, 기존 파일 덮어쓰지 않음)로 생성, `organize check` 교차 검증은 앱 측에 유지. 하네스 소스는 앱 저장소에 없으며 PyPI `organize-harness==1.0.1`(별도 저장소 배포)으로 설치된 외부 패키지만 로드
  - `organize_gui/fatfinger.py`: 팻핑거 승인 상태 순수 로직. 규칙 내용 정규화 YAML의 SHA-256 서명(`rule_signature` — 폼 기본값 `subfolders/targets/filter_mode/enabled`를 맞춰 무변경 폼 동기화로 승인이 풀리지 않게 함), `~/.config/organize-gui/approved_rules.json`(`0600`) 로드/저장, `is_approved`/`approve_rule`. 규칙을 조금이라도 편집하면 해시가 달라져 `[허가 됨]`이 해제됨
  - `organize_gui/markdown_view.py`: 의존성 없는 Tk Text용 Markdown 렌더러(수동 매뉴얼 탭). `#/##/###` 제목, `**굵게**`/`__굵게__`, 인라인 `` `코드` ``, 펜스 코드, 인용, 중첩 불릿/번호 목록, 구분선 지원. 단일 `*`/`_`는 강조로 해석하지 않아 `"*"`·`".*"` 와일드카드가 깨지지 않음. 주 매뉴얼마다 제목 앞 구분선 자동 삽입, `_render_manual()`이 언어 전환 시 재렌더링
  - `organize_gui/nl_parser.py`: Cal366 스타일 오프라인 한/영 자연어 파서(`parse_local_nl`), 사용자 API 키 기반 LLM 생성기(`generate_with_llm`, 실패 시 하네스 오류 피드백 기반 1회 자동 재시도). **두 생성 경로 모두 활성 하네스(`get_active_harness`)의 `sanitize_and_validate_rule`/`generation_safety_errors`를 통과**해야 하며, LLM 응답은 하네스 `MAX_REPLY_CHARS` 상한과 `refusal:` 계약을 먼저 처리. Gemini/Anthropic 요청의 system 프롬프트는 `messages`의 system 메시지에서 가져와 사용자 정의 하네스 프롬프트도 전달됨. `~/.config/organize-gui/settings.json`(권한 `600`) 설정 관리
  - `organize_gui/gui.py`: Tkinter/ttk 네이티브 macOS GUI(상단 툴바, 자연어 규칙 생성 바, LLM/하네스 설정 모달, 다중 선택·우클릭 컨텍스트 메뉴 규칙 목록, 선택 범위 시뮬레이션/실행, 규칙 편집기/전체 YAML/한글 사용 매뉴얼 탭, 비동기 실행 콘솔, **팻핑거 3회 경고 가드**). 팻핑거 가드: **미승인** 위험 규칙의 생성(원문 YAML·프리셋·레시피·복제·자동 생성·저장)은 매번 무조건 3연속 `askyesno(default=NO)`; 실행(전체·선택·우클릭) 3연속 확인 후 `approve_rule`로 `[허가 됨]` 태그·파일 저장, 승인된 규칙은 이후 가드 생략(일반 실행 확인 1회는 유지); 시뮬레이션 코드 실행 위험·루틴 등록은 미승인 규칙만 3연속 경고. 하네스 설정 UI: `제작자 제공`/`사용자 정의` 라디오, 제작자 제공 선택 시 사용자 정의 영역(경로 Entry·찾기/생성 버튼·안내) `disabled` + `overstrike` 폰트 + `#999999`; 상태 새로고침/경로 입력은 사용자 정의 파일을 **실행하지 않음**; 저장과 자연어 생성(`_generate_rule_from_nl`) 시 사용자 정의 하네스면 실행 전 3회 경고(취소 시 로드·실행 없음). `_custom_harness_dir = migrated_config_path("harnesses")`, `_approvals_path = migrated_config_path("approved_rules.json")`; 매뉴얼 탭은 `render_markdown`으로 렌더링
  - `organize_gui/ui/`: `gui.py`에서 분리한 믹스인 — `guard.py`(팻핑거 3회 경고·승인·launchd 안내, ADR-0001), `llm_dialog.py`(LLM/하네스 설정), `settings_dialog.py`(설정/정보·엔진 경로), `schedule_dialog.py`(launchd), `recipes.py`(언어별 예제 규칙). 테스트는 의존성을 실제로 쓰는 모듈을 패치해야 함(예: `organize_gui.ui.schedule_dialog.install_launchd_schedule`)
  - `organize_gui/fsutil.py`: 원자적 파일 쓰기(`atomic_write_text/bytes`, 비밀 파일은 생성 시점부터 `0600`), 홈 경로 축약(`contract_home`), 로그 끝부분 읽기(`read_tail`) 공용 헬퍼
  - `organize_gui/cli.py`, `organize_gui/__main__.py`: CLI 진입점
  - `scripts/build_app.py`: 순수 Python PNG/ICNS 아이콘 생성 + 자체 번들(`Contents/Resources/app/organize_gui` 및 `organize_harness`)을 포함한 `Organize GUI.app` 빌드 스크립트. 번들에는 **런타임 `.py` 모듈과 `harness_manifest.json`만** 복사(테스트·문서·캐시·데모·패키징 메타데이터 제외, `_copy_runtime_package`), 필수 런타임 파일 누락 시 실패. 번들된 `organize_harness`가 매니페스트 SHA-256과 다르면 빌드 실패
  - `scripts/update_harness_integrity.py`: 설치된 외부 `organize_harness`(저장소 밖인지 검증)의 해시·버전으로 `organize_gui/harness_manifest.json` 재생성. 하네스 저장소에서 새 태그를 내고 앱의 `pyproject.toml`/CI 핀을 올린 뒤 실행
  - `pyproject.toml` / `MANIFEST.in`: 휠·sdist에는 기능에 필요한 `organize_gui` 런타임 모듈과 `harness_manifest.json`(package-data로 명시)만 포함. `MANIFEST.in`은 sdist에서 `tests/`·`docs/`·`scripts/`·`.github/`·캐시를 제외. `.gitignore`는 `Organize GUI.app/`·`*.dmg`·`dist/`·`시연/`·`.scratch/`·`.superpowers/`·캐시/로컬 환경/비밀·로그·백업을 제외(데모 영상은 추적 해제)
- **수정 후 필수 검증 절차**
  1. `python3 -m pip install organize-harness==1.0.1` 후 `python3 scripts/run_tests.py` (GUI 테스트를 하나씩 별도 프로세스로 실행 — macOS Tk가 한 프로세스에서 루트를 여러 번 만들고 없애면 충돌하기 때문. 빠른 로컬 확인은 `python3 -m unittest discover -s tests -v`도 가능) (하네스는 앱 저장소 밖의 설치된 외부 의존성이어야 함; CI `.github/workflows/test.yml`도 같은 Git 태그를 설치)
  2. 하네스 새 버전을 낼 때: 별도 저장소 `dainslife/organize-harness`에서 버전 커밋·태그 → 앱 `pyproject.toml`·CI의 Git 태그 핀 갱신 → 새 의존성 설치 → `python3 scripts/update_harness_integrity.py`로 `organize_gui/harness_manifest.json` 갱신 (매니페스트를 갱신하지 않으면 앱이 무결성 오류로 하네스를 거부함)
  3. `python3 scripts/build_app.py` (`Organize GUI.app` 번들 최신화 — `Contents/Resources/app/organize_gui`와 설치된 외부 `organize_harness`가 복사되므로 코드 수정 후 반드시 재빌드; 스크립트는 하네스가 앱 저장소 내부 경로면 실패하며, 번들 하네스 해시도 검증됨)
  4. `plutil -lint "Organize GUI.app/Contents/Info.plist"`
  5. `ruff check organize_gui scripts tests --select F,E9` (CI와 동일)
  6. 하네스 자체 테스트: 별도 저장소에서 `python3 -m unittest discover -s tests -v` (GitHub Actions 포함)

## [Unreleased]

### Fixed
- **하네스 1.0.1 (보안)**: `echo: "{path.unlink()}"`처럼 템플릿에서 메서드를 호출해 시뮬레이션만으로도 파일을 영구 삭제할 수 있던 생성 정책 우회를 차단. 직접 편집한 규칙은 새 위험 코드 `unsafe_template`으로 실행·시뮬레이션 전에 3회 경고. 보호 폴더의 대소문자 우회(`~/library`)와 `filter_mode: any`에 섞인 전체 매칭 필터 우회도 차단하고, `not <필터>` 문법 검증과 프롬프트의 rename 예시를 수정
- **macOS CI 간헐 실패**: macOS 테스트 잡이 GUI 테스트 도중 `Segmentation fault`/`Bus error`로 절반가량 실패하던 문제 수정. 원인은 한 프로세스에서 `tk.Tk()` 루트를 수십 번 만들고 없애면 macOS Tk(aqua)가 인터프리터를 죽이는 것(앱은 루트를 하나만 만들므로 실제 앱에는 영향 없음). `scripts/run_tests.py`가 Tk GUI 테스트를 하나씩 새 프로세스에서 실행하고(비 GUI 테스트는 한 프로세스), 테스트마다 만들던 디스플레이 확인용 루트를 프로세스당 1회로 줄임(`tests/tk_support.py`). 테스트 삭제·완화 없음. CI는 `claude/**` 브랜치 푸시에서도 실행

## [0.11.0] - 2026-12-18

### Added
- **의존성을 모두 담은 DMG** (`organize-gui-0.11.0-macos-arm64.dmg`): `Organize GUI.app`을 Applications로 끌어 놓으면 설치 끝. 앱 안에 독립 실행 CPython 3.12(+Tcl/Tk 8.6), PyYAML, `organize-tool` 3.4.0 엔진, SHA-256 검증된 `organize-harness`를 포함해 Homebrew·pip·Python 설치가 필요 없음. 자동 실행(launchd)도 앱 안의 엔진을 절대 경로로 사용. 이전 DMG는 빌드한 맥의 Python 프레임워크 경로에 묶여 있어 다른 맥에서는 의존성을 직접 설치해야 했음
- `scripts/build_release.py`: 위 DMG를 만드는 릴리스 빌드. **작동에 필요한 파일만** 포함 — 헤더·정적 라이브러리·pip/setuptools·IDLE/turtle/test·Tk 데모·man 페이지·미사용 실행 파일·`__pycache__` 제외, `organize-tool`이 끌어오는 PyObjC 메타 패키지(약 150개 프레임워크 바인딩) 대신 실제로 쓰는 `pyobjc-framework-Cocoa`만 설치. 번들 인터프리터로 `unchecked-hash` 바이트코드를 미리 컴파일, ad-hoc 서명, 앱 런처로 `--self-test` + 번들 엔진 `check/sim/run` 종단 검증을 통과해야 DMG 생성
- `organize-gui --self-test`: Python·PyYAML·하네스 무결성·Tk·엔진을 한 줄씩 점검(설치 확인·버그 리포트용)
- 네이티브 런처가 `Contents/Resources/python`이 있으면 그 런타임을 쓰고 `TCL_LIBRARY`/`TK_LIBRARY`·`PYTHONNOUSERSITE`·`PYTHONDONTWRITEBYTECODE`를 설정(개발 빌드는 기존처럼 빌드한 인터프리터 사용)

### Notes
- DMG는 Apple Silicon(arm64)용입니다. Intel Mac은 Homebrew 또는 pip 설치를 사용하세요.
- Python 3.13+ 독립 실행 빌드는 Tk 9.0을 포함하며 GUI 테스트에서 SIGSEGV가 발생해, 번들 런타임은 Tk 8.6인 3.12로 고정했습니다(3.12 런타임에서 테스트 238개 전부 통과).
- 앱은 Developer ID로 서명·공증되지 않았습니다. 처음 열 때 차단되면 **시스템 설정 → 개인정보 보호 및 보안 → "그래도 열기"**(macOS 15+), 이전 버전은 Finder에서 **우클릭 → 열기**, 또는 터미널에서 `xattr -cr "/Applications/Organize GUI.app"`.

### Fixed
- **폼 편집 유실**: 입력칸에서 포커스가 빠지기 전(FocusOut 전)에 창을 닫으면 저장 확인 없이 편집이 사라지던 문제 수정. 종료·문법 검사·전체 실행 전에 폼/전체 YAML 편집을 먼저 반영(`_commit_editor`)하고, 폼 YAML이 잘못되면 버릴지 묻습니다. 문법 검사가 저장 안 된 디스크 파일을 검사하던 문제도 함께 해결
- **다른 이름으로 저장 취소**: 3단계 경고 취소·저장 실패 시에도 설정 경로가 새 파일로 바뀌어 실행/저장/자동 실행이 존재하지 않는 파일을 가리키던 문제 수정(이전 경로 복원, 헤더 갱신)
- **실행 강제 종료**: `organize sim/run`이 120초 후 강제 종료되어 파일이 반쯤 처리될 수 있던 문제 수정. 시간 제한은 `check`(120초)에만 적용(`COMMAND_TIMEOUTS`)
- **OpenRouter 출처 헤더**: `HTTP-Referer`가 upstream(`tfeldmann/organize`)을 가리키던 것을 이 저장소로 변경
- **원자적 쓰기**: 고정 이름 `.tmp`를 재사용해 남아 있던 0644 임시 파일 권한이 API 키 파일에 그대로 적용될 수 있던 문제 수정(고유 이름 `O_EXCL` 임시 파일 + `fchmod` + `fsync`)
- **로컬 파서 키워드**: 영어 키워드가 단어 일부에도 걸리던 문제(`stage`→`tag`, `resort`→`sort`) 수정. 단어 단위로 비교하고 `moves`/`sorted`/`tagged` 같은 활용형은 허용
- 백엔드 메시지(엔진 없음·시간 초과·자동 실행 등록/해제·자동 실행 로그 제목)가 UI 언어와 상관없이 한국어로 나오던 문제 수정(`CommandResult.error_code`, `ScheduleActionResult.code/params`)

### Added
- **[■ 중지] 버튼 / `⌘.`**: 실행 중인 시뮬레이션·실행을 중지(프로세스 종료, 중지 전 출력은 콘솔에 유지). 실행 중 창을 닫으면 중지 여부를 먼저 묻고, 종료 시 작업 스레드가 프로세스를 정리할 때까지 기다림
- **위험 규칙 `⚠` 표시**: 3단계 경고 대상인 미승인 위험 규칙을 목록에 표시하고 한 줄 범례를 보여줌(가드 동작·횟수는 변경 없음 — ADR-0001)
- 자동 실행(launchd)이 켜져 있으면 저장 시 3단계 경고 본문에 "다음 예약 시점에 확인 없이 실행됨" 안내 추가(경고 횟수는 그대로 3회)
- 단축키: `⌘O` 열기, `⇧⌘S` 다른 이름으로 저장, `⌘N` 새 규칙
- 예제 규칙(레시피) 버튼 이름과 규칙 이름이 UI 언어를 따름(`organize_gui/ui/recipes.py`)
- `docs/adr/0001-fat-finger-guard-always-three-warnings.md`: 팻핑거 가드는 무조건 3회

### Changed
- Anthropic 기본 모델 목록을 현행 모델(`claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5`)로 갱신
- 엔진 경로를 시작 시 1회 해석해 고정(`engine.pin_active_engine`)하고 모든 명령이 재사용 — 명령마다 `organize --version` 프로세스를 띄우지 않으며, 설정 창에 보이는 엔진과 실제 실행 엔진이 항상 같음
- 내장 하네스 SHA-256 검증 결과를 파일 크기·mtime 기준으로 캐시(변경 시에만 재해시)
- `gui.py`(약 2,750줄)를 분할: LLM/하네스 설정·설정/정보(엔진)·자동 실행 대화상자와 팻핑거 가드를 `organize_gui/ui/` 믹스인으로 이동(약 1,800줄)
- CI: Python 3.13/3.14 추가, `ruff check --select F,E9` 린트 단계 추가

## [0.10.1] - 2026-12-17

### Changed
- **패치 릴리스 `0.10.0` → `0.10.1`**: 다크 모드에서 매뉴얼·UI 텍스트가 보이지 않던 색상 문제 수정. 의존성(`organize-harness==1.0.0`)과 기능 변경은 없음

### Fixed
- **다크 모드 가독성**: 매뉴얼 Markdown 렌더러가 라이트 전용 색을 하드코딩해 다크 모드에서 본문이 어두운 배경에 묻히고 제목·코드가 읽기 어렵던 문제를 수정. `organize_gui/theme.py`가 시스템 외관(`systemTextBackgroundColor`)을 감지해 라이트/다크 팔레트를 선택하고, 매뉴얼 Text의 배경·전경·선택색과 제목·본문·인용·인라인 코드·코드 블록·구분선 태그에 적용. 푸터·설정 안내·링크·사용자 정의 하네스 컨트롤의 하드코딩 색상도 팔레트로 교체하고, 라이트/다크 대비(contrast) 회귀 테스트를 추가

## [0.10.0] - 2026-12-17

### Changed
- **버전 `0.9.2` → `0.10.0`**: 규칙 생성 하네스를 별도 GitHub 저장소 [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness)의 `organize-harness v1.0.0`(API v1, PyPI `organize-harness==1.0.0`, SHA-256 매니페스트 검증)으로 완전 분리하고, 팻핑거 가드 승인(`[허가 됨]`)·사용자 정의 하네스·매뉴얼 Markdown 렌더링을 추가한 릴리스. 앱 저장소에는 하네스 소스가 없으며 배포물에는 기능에 필요한 런타임 코드·매니페스트만 포함
- **PyPI 배포**: `organize-harness==1.0.0`과 `organize-gui==0.10.0`을 PyPI에 게시; 앱은 `organize-harness==1.0.0`을 의존성으로 자동 설치하고 런타임에 매니페스트 해시를 검증
- **배포 빌드 최소화**: macOS 앱 번들과 Python 패키지에 런타임에 필요한 모듈·`harness_manifest.json`만 포함(테스트·데모 영상·개발 문서·캐시·설치 파일 제외)
- **사용 매뉴얼 Markdown 렌더링**: 매뉴얼 탭이 원문 Markdown을 그대로 보여 주던 문제를 수정. `markdown_view.py`가 제목(`#`/`##`, 강조 색·굵기·구분선), `**굵게**`, `` `코드` ``(고정폭+배경), 불릿/번호 목록(중첩 들여쓰기), 인용, 코드 블록, `---`를 Tk Text 태그로 렌더링. 매뉴얼 본문을 Markdown으로 재구성하고 핵심 버튼·3회 경고·허가 됨·사용자 정의 하네스 안내를 **강조**; 8장 팻핑거 승인/허가 규칙과 9장 하네스 선택 UI·사용자 정의 하네스 팻핑거를 한/영/일 3개 언어로 갱신. 언어 전환 시 재렌더링
- **규칙 목록 다중 선택**: 클릭(단일), `⌘`/`Ctrl`+클릭(토글), `Shift`+클릭(기준 규칙부터 범위), `Cmd/Ctrl+A`(전체 선택), `Esc`/빈 영역 클릭(선택 해제). 하단 ON/OFF·이동·복제·삭제 버튼이 선택 규칙 전체에 적용됩니다
- **규칙 우클릭 메뉴**: 이 규칙만 검사/시뮬레이션/실행, 이름 변경, 복제, 활성/비활성(다중 선택 시 모두 활성/비활성), 위/아래 이동, 삭제. 다중 선택 안의 규칙을 우클릭하면 선택을 유지하고, 밖의 규칙을 우클릭하면 그 규칙만 선택
- **선택 범위 시뮬레이션/실행**: 규칙이 선택되면 상단 두 버튼이 `선택된 N개의 시뮬레이션` / `선택된 N개의 실제 실행`으로 바뀌고 선택한 규칙만 `organize --stdin` 스냅샷으로 실행합니다(`config.yaml` 미저장, 저장 전 편집 내용 포함, 실행만 확인 대화상자). 선택이 없으면 `전체 시뮬레이션` / `전체 실제 실행`으로 기존처럼 전체 config를 저장 후 실행합니다
- **LLM 하네스 파일 유형 분류·확장자 필터 자동 보정**: 외부 `organize-harness` 저장소에 개인용 파일 유형 분류표(20개 카테고리, 약 490개 확장자)를 추가하고 LLM 시스템 프롬프트에 주입.
  - 카테고리: `documents`, `spreadsheets`, `presentations`, `ebooks`, `images`, `design`, `3d`, `audio`, `video`, `archives`, `data`, `config`, `web`, `code`, `fonts`, `disk_images_installers`, `email`, `calendars_contacts`, `subtitles`, `temporary`
  - 각국 비주류 문서 포함: 한국 한컴(hwp/hwpx/hwt/hml/gul, cell, show, alz/egg), 일본 Ichitaro(jtd/jtt), 중국 WPS(wps/wpt, et/ett, dps/dpt)·OFD/CAJ/CEB(ofd/caj/ceb), iWork(pages/numbers/key), OpenDocument(odt/ods/odp/odg), WordPerfect/AbiWord/StarOffice(wpd/abw/sxw/sxc/sxi), XPS(xps/oxps), 전자책(epub/mobi/azw/azw3/fb2/djvu/cbz/cbr)
  - 대표 분류: `json`→data+config, `html`→web+code, `csv`/`tsv`→spreadsheets+data, `toml`→config, `blend`→3d, `pptx`→presentations, `xcf`→design, `xlsx`→spreadsheets, `hwp`/`hwpx`→documents
  - `extension` 필터에 카테고리 단어(`documents`, `문서`, `스프레드시트`, `3D` 등)가 오면 실제 확장자 목록으로 자동 확장(중복 제거). 대문자/선행 점/`*.`/`tar.gz`→`gz` 정규화, 쉼표 구분 문자열과 구버전 `extensions`/`file_extensions` 키 자동 변환, 분류표에 없는 확장자는 경고만 남기고 유지, 빈 값·비문자열·공백 포함 값은 검증 오류로 처리해 LLM 1회 재시도를 유도
  - 오프라인 로컬 파서도 명시적으로 입력한 `json`, `html`, `toml`, `blend`, `xcf`, `hwpx`, `odt`, `wps`, `ofd`, `jtd` 등은 확장자로 인식(단어 충돌 우려가 있는 `ai`/`key`/`pages`/`log` 등은 제외)
- **자동 생성 안전 정책 (부정 사용·사보타주 대비)**: LLM·로컬 파서가 만든 규칙을 편집기에 적용하기 전에 외부 하네스의 `generation_safety_errors()`가 강제 검사. 시스템 프롬프트와 독립적으로 동작하므로 프롬프트 인젝션·모델 오작동으로 우회되지 않음.
  - 금지 액션: `shell`, `python`, `write`, `symlink`, `hardlink`, 영구 `delete` (자동 생성 삭제는 `trash`만). 금지 필터: `python`.
  - 경로 제한: 사용자 홈 아래 콘텐츠 폴더(`~/Downloads`, `~/Desktop`, `~/Documents`, `~/Pictures`, `~/Music`, `~/Movies`, `~/Public` 및 하위)와 `/Volumes/<드라이브>/<하위>`만 허용. `/`, `~`, `~/Library`, `~/Applications`, `~/.ssh`/`~/.config`/`~/.aws` 등 숨김 폴더, 시스템 폴더, 사용자/볼륨 루트, `..` 이탈, 첫 폴더 와일드카드/플레이스홀더 거부. 이동/복사 대상의 파일 내용 기반 플레이스홀더(`{filecontent...}`, `{regex...}`, `{exif...}`, `{macos_tags}` 등)와 슬래시/`..`가 든 플레이스홀더도 거부(안전한 `{path...}`, `{extension}`, `{created...}`, `{now()...}`, `{counter}`, `{hash}` 등만 허용)
  - `trash`/`rename` 규칙에는 실질적 좁히기 필터 최소 1개 필수. 필터 없음, `name: "*"`, `regex: ".*"`, `not` 전용, `filter_mode: none`, 0일/0바이트, 1년 초과 `newer` 기간, 상한만 있는 `size`(`< 999TB` 등), `hash`, 빈 `macos_tags`/`exif`는 전체 매칭으로 거부. move/copy는 필터 없이도 허용하되 경로 제한은 동일
  - 구조 제한: LLM 원문 응답 32,000자, 필터 32개, 액션 16개, locations 16개
  - 위반 시 LLM은 오류 목록을 피드백받아 1회 자동 수정 후에도 위반이면 `RuntimeError`로 거부(규칙 미적용). LLM이 `refusal: "<사유>"` YAML로 거부하면 재시도 없이 사유를 오류로 표시. 로컬 파서는 `ValueError("로컬 파서 안전 정책 오류: ...")`로 차단
  - 수동 편집기/YAML로 작성한 규칙에는 이 정책을 적용하지 않음(기존 경고-only `safety_warnings()` 유지). 고급 액션·영구 삭제·시스템 경로가 필요하면 수동으로 작성
- **팻핑거 가드 — 영구 손실·파멸적 결과 3회 팝업 경고**: `organize_harness.assess_rule_risk()`가 수동 규칙·원문 YAML·자동 생성 규칙까지 포함해 위험을 평가하고, GUI가 기본값 '아니오'인 `askyesno` 확인을 3회 연속 표시. 하나라도 취소하면 규칙 생성/실행/등록을 진행하지 않음.
  - 영구 손실(`permanent_loss`): `delete`, `shell`/`python` 액션, `python` 필터, 모든 `write` 액션, `move`/`copy`/`rename`/`symlink`/`hardlink`의 `on_conflict: overwrite`
  - 파멸적 결과(`other_catastrophic`): 실질적 좁히기 필터가 없는 `trash`/`delete`/`move`/`copy`/`rename`/`symlink`/`hardlink`(필터 없음, 전체 매칭, `filter_mode: none` 등), 홈 전체·시스템·민감 폴더·볼륨 루트·경로 이탈·문자열/위험 플레이스홀더 대상 위치, 위험 이동/복사/링크 대상지, `symlink`/`hardlink` 생성
  - 생성 시: **미승인** 위험 규칙에 대해 원문 YAML 적용, 필터/액션 프리셋 삽입, 레시피 추가, 규칙 복제, LLM·로컬 생성 결과 적용, 위험 규칙 저장 시 **매번 무조건** 3회 경고. 기존 `_acknowledged_danger` 서명 생략 로직은 제거하고 `fatfinger.py`의 내용 해시 승인으로 대체
  - 실행 시: 전체/선택/우클릭 실제 실행에서 미승인 위험 규칙이면 3회 경고 후 `approve_rule`로 승인하고 규칙 목록에 **`[허가 됨]`/`[Approved]`/`[許可済み]` 태그** 표시. 승인은 `~/.config/organize-gui/approved_rules.json`(`0600`)에 규칙 내용 해시로 저장되어 재시작 후에도 유지. 승인된 규칙은 이후 생성·실행·루틴 등록·시뮬레이션 위험 검사에서 3회 경고를 건너뛰며, 위험 규칙 실행 시 일반 1회 확인이 적용됨. 규칙 내용/이름을 편집하면 해시가 달라져 승인이 자동 해제되고 태그도 사라짐. `subfolders`/`targets`/`filter_mode`/`enabled` 폼 기본값은 서명 정규화로 동일 취급
  - 시뮬레이션: `python` 필터나 `run_in_simulation` 코드가 있는 미승인 규칙만 3회 경고. 일반 `delete` 시뮬레이션·`check`는 경고 없음
  - 루틴 등록 시: 자동 실행 스케줄 적용 전 미승인 활성 위험 규칙이 있으면 3회 경고; 취소 시 `launchd` 등록 안 함. 루틴 등록은 승인을 부여하지 않음
  - 무결성 실패 시 fail-closed: 내장 하네스를 검증할 수 없으면 모든 규칙을 파멸적 위험으로 간주해 3회 경고
- **하네스 외부 의존성 분리 & 사용자 정의 하네스**: `organize_gui/harness.py`를 제거하고 `packages/organize-harness`(`organize-harness==1.0.0`, API v1)로 분리. `organize_gui/harness_runtime.py`가 로더/어댑터/무결성 검증/`organize check` 래퍼 담당.
  - 내장 하네스 무결성: `organize_gui/harness_manifest.json`의 SHA-256(패키지 `*.py` 경로+내용)과 불일치 시 `HarnessIntegrityError`로 사용 거부. `scripts/update_harness_integrity.py`로 의도적 변경 시 재핀
  - 사용자 정의 하네스 UI: LLM 설정 → '규칙 생성 하네스' 라디오(`제작자 제공`/`사용자 정의`). 제작자 제공 선택 시 사용자 정의 영역의 경로 라벨/Entry, 찾기/생성 버튼, 안내는 `disabled` + 취소선 폰트 + 회색(`#999999`)으로 비활성화(custom 라디오는 전환 가능하도록 유지). `찾기…`는 `filedialog.askopenfilename(parent=dlg)`로 Finder 파일 선택, `생성`은 `create_custom_harness_file()`로 `~/.config/organize-gui/harnesses/custom_harness.py`(충돌 시 `_2`, `_3`…)를 `0600`으로 만들고 모드를 custom·경로를 자동 지정. 설정은 `~/.config/organize-gui/harness.json`(`0600`); 모듈은 API v1(`HARNESS_API_VERSION=1`, `SYSTEM_PROMPT`, `MAX_REPLY_CHARS`, `sanitize_and_validate_rule`, `generation_safety_errors`, `extract_refusal`) 또는 `HARNESS` 객체. 템플릿은 외부 패키지의 `CUSTOM_HARNESS_TEMPLATE` 및 별도 저장소 `examples/custom_harness.py`
  - 사용자 정의 하네스 팻핑거: 상태 새로고침/경로 입력만으로는 사용자 정의 파일을 실행하지 않음. 설정 저장 시 파일 존재 확인 → 3회 경고 → 통과 후에만 `load_harness`로 import·검증; 자연어 생성(`_generate_rule_from_nl`)은 활성 설정이 custom이면 매 생성 시도마다 3회 경고 후에만 작업 시작(취소 시 실행 없음). 사용자 정의 하네스는 무결성 검증 대상이 아니며, 규칙 위험 평가·팻핑거는 선택과 무관하게 검증된 제작자 제공 하네스만 사용하므로 우회 불가
  - 패키징(1차 분리): `packages/organize-harness` 로컬 패키지 → 이후 아래 "하네스 별도 저장소 완전 분리"에서 외부 Git 의존성으로 대체
  - 한계(문서화): SHA-256 핀은 앱 코드와 매니페스트를 함께 임의 수정할 수 있는 로컬 공격자까지 막는 암호학적 코드 서명이 아님(코드 서명/공증으로 강화 가능). 사용자 정의 하네스는 본질적으로 신뢰된 로컬 코드 실행임
- **하네스 별도 저장소 완전 분리**: 하네스를 앱 모노레포의 `packages/organize-harness`에서 꺼내 **별도 공개 GitHub 저장소** [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness)로 이동(`v1.0.0` 태그, MIT, 자체 테스트·CI·예제·`CUSTOM_HARNESS_TEMPLATE` 포함). 앱 저장소에서 `packages/`·루트 `organize_harness` 심볼릭 링크·`tests/test_fatfinger.py`(하네스 저장소로 이동) 제거.
  - 앱 의존성: `pyproject.toml`에 `"organize-harness==1.0.0"` 정확 버전 핀(PyPI 배포, 소스는 별도 GitHub 저장소). CI도 같은 PyPI 버전 설치. 앱 저장소 안에는 하네스 소스가 없음
  - `scripts/build_app.py`는 **설치된 외부 `organize_harness`**만 번들하며, 패키지 경로가 앱 저장소 내부면 빌드 거부. 번들 후 SHA-256 매니페스트 재검증
  - `scripts/update_harness_integrity.py`는 설치된 외부 패키지의 `__version__`·`HARNESS_API_VERSION`·해시로 매니페스트 갱신(저장소 내부 경로 거부)
  - 런타임 무결성 핀(`harness_manifest.json`)은 유지: 별도 저장소의 태그가 바뀌거나 설치본이 변조되면 앱이 fail-closed로 거부. 앱 업데이트 없이 하네스를 몰래 바꿀 수 없음
  - 한계: 코드 서명/공증은 아니므로 로컬 관리자 권한으로 앱과 매니페스트를 함께 바꾸는 공격까지 막지는 못함(필요 시 서명 릴리스/별도 프로세스 격리 추가)

### Fixed
- **규칙 목록 클릭 하이라이트 불일치**: 클릭 직후 선택 하이라이트가 따라오지 않고 다음 클릭에야 이전 하이라이트가 생기던 문제, 같은 규칙을 반복 클릭해도 하이라이트가 갱신되지 않던 문제 수정. 선택 상태를 GUI가 직접 소유하고 클릭 직후 목록을 다시 그린 뒤 선택을 적용합니다

## [0.9.2] - 2026-12-12

### Fixed
- **`organize_gui/nl_parser.py`**: 한국어 macOS에서 "스크린샷" 규칙이 파일을 하나도 잡지 못하던 버그 수정 — 시스템 언어가 한국어면 스크린샷 파일명이 `스크린샷 …`으로 저장되는데 필터는 `Screenshot`만 찾고 있었음. 이제 `name.contains`에 `Screenshot`, `스크린샷`(NFC), NFD 분해형을 함께 넣어 시스템 언어·유니코드 정규화 형태와 관계없이 매칭 (회귀 테스트 갱신)

## [0.9.1] - 2026-12-12

### Fixed
- 로컬 자연어 파서: `7일이 지난 zip 삭제`처럼 `일` 뒤에 조사가 붙으면 날짜 조건이 빠져 **모든 zip을 휴지통으로 보내던 규칙**이 만들어지던 문제. `12월 7일` 같은 날짜는 경과일로 읽지 않음
- 로컬 파서: 영어 단어 `download`/`part`와 목적지 폴더 이름(`~/Archive/zip`)을 확장자로 잘못 읽던 문제
- 시작 시 `organize show --path`가 멈추면(타임아웃) 앱이 죽던 문제, `rules`에 매핑이 아닌 항목이 있으면 GUI가 죽던 문제
- 읽을 수 없는 config를 저장할 때 원본을 `config.yaml.broken-<시각>.bak`으로 따로 보존 (두 번째 저장에서 `.bak`이 덮여 원본이 사라지던 문제). 심볼릭 링크 config는 링크를 유지한 채 대상 파일에 저장
- `launchctl`이 없거나 멈춰도 예약 창에서 예외 대신 실패 메시지 표시, 손으로 고친 plist 값이 이상해도 로드 가능, `/Users/me2`가 `~2`로 표시되던 문제, 큰 예약 로그를 통째로 읽던 문제
- 백그라운드 작업 결과를 Tk 스레드에서 전달(큐 폴링). 작업 중 예외가 나도 Check/Sim/Run·자연어 버튼이 다시 켜짐
- 예약 창 요일 이름이 영어/일본어 UI에서도 한국어로 나오던 문제
- 탭 전환·규칙 선택만 해도 "저장 안 됨" 상태가 되던 문제

### Added
- 하네스 안전 경고: `shell`/`python` 액션·필터(임의 코드 실행), `delete`(영구 삭제), 필터 없는 삭제/휴지통 규칙에 경고 표시
- LLM 응답이 차단되거나 형식이 다를 때 `KeyError` 대신 읽을 수 있는 오류 메시지

### Changed
- 원자적 쓰기 코드 5곳을 `organize_gui/fsutil.py` 하나로 통합, `launchctl` 호출·엔진 미발견 메시지 중복 제거 (동작 동일)

## [0.9.0] - 2026-12-11

### Added
- **엔진 해석기 (`organize_gui/engine.py`)**: `organize` 실행 파일을 **사용자 지정 경로 → Homebrew가 `libexec`에 설치한 번들 venv → 시스템 PATH** 순으로 해석하고 `<binary> --version`으로 검증. 잘못된 경로는 시작 시 GUI 경고 후 번들 엔진으로 자동 폴백
- **설정 / 정보 → 엔진 / 실행 파일 경로**: 현재 엔진 경로·출처·버전 표시, 파일 선택기/직접 입력, **경로 저장**, **번들 기본값으로 초기화** 지원. 변경 시 launchd 스케줄도 새 절대 경로로 자동 재등록
- **Upstream attribution**: 메인 창 하단 고정 푸터와 설정 창에 `Powered by tfeldmann/organize (MIT License)` 링크, organize-gui/엔진 버전 동시 표기. `THIRD_PARTY_LICENSES`(upstream MIT 전문 + PyYAML) 추가 및 `.app` 번들에 동봉
- **`pip install "organize-gui[engine]"`** 옵션 추가 — pip/uv 사용자도 같은 venv에 엔진을 함께 설치 가능

### Changed
- **Homebrew formula**: `Language::Python::Virtualenv` 기반으로 전환하고 `organize-tool==3.4.0`과 전 의존성을 `libexec` 전용 venv에 고정 설치. `bin/`에는 `organize-gui`만 노출해 기존 전역 `organize` CLI와 충돌하지 않음. formula 테스트는 번들 `libexec/bin/organize --version`과 GUI 엔트리포인트 import를 검증
- **launchd**: plist의 `ProgramArguments[0]`에 해석된 엔진의 절대 경로를 기록 — 최소 PATH 환경에서도 동일 엔진 실행 보장
- README(한/영/일): 원문 프로젝트 고지, Homebrew 한 줄 설치, 사용자 지정 엔진 경로, 라이선스 파일 안내 추가

## [0.8.6] - 2026-12-08

### Fixed
- **`organize-gui.command`**: 더블클릭 시 빌드된 `Organize GUI.app` 번들을 우선 실행 — 맨 `python3` 실행 때문에 Dock에 **Python** 이름·로켓 아이콘으로 뜨던 문제를 번들 실행으로 해소. 번들이 없으면 기존대로 `python3 -m organize_gui`로 폴백

## [0.8.5] - 2026-12-08

### Changed
- **버튼 배치 인체공학 정리**: 스케줄 창에서 파괴적 **자동 실행 끄기**를 주 동작 **적용 (켜기)** 바로 옆에서 로그 보기 옆 좌측 클러스터로 분리 — 반대 동작 인접 배치로 인한 손미끄러짐 위험 해소
- 규칙이 0개일 때 목록 하단 버튼(ON/OFF·순서 이동·복제·삭제)을 비활성화 표시 — 가드는 있었지만 눈에 보이지 않아 무반응 클릭처럼 느껴지던 문제

## [0.8.4] - 2026-12-08

### Removed
- **터미널 TUI 제거**: `organize_gui/tui.py`(curses 기반, 465줄)와 `organize-gui --tui` 플래그 삭제 — 리네임 이후 GUI 전용 프로젝트에 맞춰 프론트엔드 단일화. README(한/영/일)·CHANGELOG 유지보수 노트 동기화

### Changed
- **GUI 폴리싱** (Vercel Web Interface Guidelines 감사 기반):
  - 실행 출력 콘솔을 터미널 스타일로(다크 배경 `#1e1e1e` + Menlo + 플랫 보더)
  - 좌우 패딩 10→12px 통일, 생략 표기 `...` → `…` (Apple 한국어 UI 관례 일치)
  - 규칙 0개일 때 규칙 목록에 빈 상태 힌트 행 표시

### Fixed
- **자동 실행 끄기(스케줄 해제)에 확인 모달 추가** — 확인 없이 즉시 `launchctl bootout`하던 파괴적 동작 수정 (Web Interface Guidelines: 파괴적 동작은 확인 필요)

## [0.8.3] - 2026-12-08

### Removed
- **`organize_gui/gui.py`**: 미사용 상수 `KOREAN_MANUAL`(63줄) 삭제 — 매뉴얼 탭은 이미 `i18n.py`의 `MANUAL_TEXT`(한/영/일 3개 언어판)을 사용하므로 gui.py 사본은 0.8.0 리네임 때 제목만 갱신되고 남은 죽은 코드였음

### Fixed
- **`organize_gui/gui.py` / `organize_gui/i18n.py`**: i18n 절반 적용 완료 — 대화상자·콘솔 메시지 50건(시작 안내, 저장/열기/삭제/실제 실행 확인, YAML 오류, 자연어 생성 진행·완료, LLM 설정 힌트, 종료 확인 등)이 하드코딩 한국어였던 것을 `tr()` 키로 전환하고 영어·일본어 번역 추가. 이제 en/ja 사용자도 팝업·콘솔이 모국어로 표시됨
  - 스케줄 대화상자의 하드코딩 영어 오류("Interval, hour, and minute must be numbers.", 실패 팝업 제목 "Error")도 다국어화 — 한국어 UI에서 영어 팝업이 뜨던 문제 수정
  - LLM 설정 힌트의 인라인 3항 연산자 3개 국어 분기 제거(`tr()` 키로 통합)
- **`tests/test_i18n.py`**: `tr()` 호출부 키 오탈자를 잡는 소스 스캔 회귀 테스트 추가

## [0.8.2] - 2026-12-08

### Fixed
- **설정/정보 창 레이아웃 충돌 수정**: 후원 행 추가 시 재번호화에서 닫기 버튼 행이 누락되어 개인정보 안내 텍스트와 닫기 버튼이 같은 격자 칸에 겹쳐 렌더링되던 문제 (회귀 테스트 추가)

### Changed
- 릴리즈 산출물 위생: 커밋에 포함된 구버전 dmg 제거, `*.dmg` gitignore 추가

## [0.8.1] - 2026-12-08

### Added
- **후원(Donate) 기능**: `.github/FUNDING.yml` 추가(GitHub 레포 우상단 "Sponsor this project" 버튼), README(한/영/일)에 후원 섹션 추가, 앱 **설정 / 정보** 창에 저자 후원 행 추가. 후원 대상은 organize-gui 저자(개인)이며 upstream tfeldmann/organize와는 무관함을 문구에 명시. 후원 링크는 GitHub Sponsors 심사 승인 후 활성화됨.

## [0.8.0] - 2026-12-07

### Changed
- **프로젝트 리네임**: `otui` → `organize-gui` (Python 패키지 `otui` → `organize_gui`, 앱 번들 `otui.app` → `Organize GUI.app`, launchd 라벨 `dev.otui.organize` → `dev.organizegui.organize`, 저장소 `dainslife/otui` → `dainslife/organize-gui`). 이유: TUI가 아닌 GUI 프로젝트이며 `otui` 이름이 선점됨. organize 생태계 검색 co-discovery를 위해 생태계 접두사 컨벤션 채택.

### Added
- **1회성 마이그레이션**: 첫 실행 시 `~/.config/otui/{settings,ui}.json`을 `~/.config/organize-gui/`로 복사(기존 파일 보존, 새 파일이 이미 있으면 건드리지 않음). launchd 스케줄 재설정 시 구 라벨 `dev.otui.organize`를 정리(bootout 시도 후 구 plist 삭제).

> 참고: 이 엔트리 이전 버전 기록의 `otui/` 경로는 당시 실제 경로이므로 그대로 둡니다.

## [0.7.0] - 2026-12-07

### Added
- **`otui/nl_parser.py`**: `xAI Grok` 제공자 추가 (`PROVIDER_CATALOG["grok"]`)
  - OpenAI 호환 엔드포인트 `https://api.x.ai/v1` 사용, 환경변수 `XAI_API_KEY` 폴백 지원
  - 기본 모델 프리셋: `grok-4.6` / `grok-4.5` / `grok-4.3` (모델 필드는 자유 입력)
  - GUI의 제공자·모델 콤보박스는 catalog 기반 자동 파생이므로 추가 코드 변경 없이 반영됨

### Changed
- **`otui/nl_parser.py`**: 구버전 `OpenCode Go` 엔드포인트(`https://opencode.ai/zen/go/v1`)를 현재 문서 기준 `https://opencode.ai/inference/go`로 수정하고, 검증된 모델 `glm-5.3-flash`를 프리셋에 추가
- **`SECURITY.md`**: 리포지토리 공개 전환에 맞춘 보안 정책 갱신 (시크릿 스캐닝 활성화 반영)

### Fixed
- **`otui/harness.py`**: LLM이 `targets: [files]`처럼 스칼라를 리스트로 감싸 출력하면 검증기 자체가 TypeError로 크래시하던 버그 수정 (CPython 3.13+의 `cannot use 'list' as a set element`). 이상 입력이 이제 정식 검증 오류로 보고되어 1회 자동 복구 재시도가 정상 동작
- **`otui/config.py`**: `.app` 런처가 설정하는 `PYTHONHOME`/`PYTHONPATH`가 서브프로세스에 상속되어, uv로 설치된 `organize`(자체 Python)가 인터프리터 초기화 단계에서 즉사하던 버그 수정 (`ModuleNotFoundError: No module named 'encodings'`). `organize` 서브프로세스에는 `PYTHON*` 변수를 제거한 환경을 전달하도록 변경 (`subprocess_env()` 추가, 회귀 테스트 포함)

### Security
- Dependabot 의존성 갱신 4건 반영 (setuptools ≥84.2.1, PyYAML ≥6.0.4, actions/checkout v7, actions/setup-python v7)
- 취약점 알림(Dependency graph) 활성화, 보안 정책 문서 추가

## [0.6.2] - 2026-12-07

### Added
- **`scripts/build_app.py`**: `clang`으로 `Python.framework`를 임베딩한 네이티브 C Mach-O 런처(`otui.app/Contents/MacOS/otui`)를 컴파일하도록 개선 — macOS 메뉴 막대·Dock·활성 상태 보기에서 `Python` 대신 `otui`로 표시됨 (미지원 환경에서는 기존 셸 런처로 자동 폴백)

### Fixed
- **`otui/gui.py`**: 기본 창 크기 확대(`1240x820`, 최소 `1020x680`), 상단 툴바 2단 분리(`top_file` / `top_actions`), 좌측 하단 버튼 고정 폭 제거, 필터/액션 프리셋 바 2줄 그리드 배치를 통해 버튼 잘림·가려짐 해결

## [0.6.1] - 2026-12-07

### Added
- **`LICENSE` / `pyproject.toml`**: MIT 라이선스 파일 및 `[project.urls]` 메타데이터 추가
- **`.github/workflows/test.yml`**: macOS·Ubuntu 멀티 버전(Python 3.10/3.12) 자동 단위 테스트 및 macOS `.app` 빌드 검증 CI 추가
- **`README.md` / `README.en.md` / `README.ja.md`**: macOS Gatekeeper 미서명 앱 실행 안내 추가
- **`otui/i18n.py` / `otui/gui.py`**: 규칙 편집기 폼·좌측 패널·전체 YAML 탭·LLM 설정 창·`launchd` 스케줄 설정 창까지 100% 한/영/일 다국어화 확장

### Security
- Git 전체 커밋 히스토리에서 로컬 사용자 경로를 익명화(`/Users/example/...`)하여 이력 정리

## [0.6.0] - 2026-12-07

### Added
- **`otui/i18n.py` / `otui/gui.py`**: 앱 내 다국어 지원(한국어·영어·일본어) 및 **설정 / 정보** 창 추가
  - 창 제목과 설정 창에 현재 버전(`v0.6.0`) 표시
  - GitHub 저장소(`https://github.com/dainslife/otui`) 및 원본 [`tfeldmann/organize`](https://github.com/tfeldmann/organize) 바로가기 링크 버튼 추가
  - 영어·일본어 번역은 Gemini Neon으로 작성되었음을 UI·매뉴얼에 명시
- **`README.md` / `README.en.md` / `README.ja.md`**: 법적 고지·면책조항·오픈소스 연동·AI 제작 고지·오프라인/무수집 정책·LLM 개인정보 책임 분리를 포함한 3개 국어 README 작성
- **`tests/test_i18n.py`**: 3개 언어 번역 키 정합성 및 설정 저장 단위 테스트 추가

### Fixed
- **`tests/test_nl_harness.py` / `docs/code-review-findings.md`**: 추적 파일에 남아 있던 로컬 사용자 경로를 예시 경로(`/Users/example/...`)로 익명화

## [0.5.0] - 2026-12-07

### Added
- **`otui/scheduler_launchd.py`**: macOS 네이티브 `launchd` (`~/Library/LaunchAgents/dev.otui.organize.plist`) 스케줄러 구현 — 앱이 꺼져 있어도 대기 메모리 0MB로 동작
  - 4가지 모드 지원: 주기 실행(`StartInterval`), 매일 시각(`StartCalendarInterval`), 매주 요일·시각, 폴더 변경 감지(`WatchPaths` + `ThrottleInterval: 10`)
  - 원자적 plist 쓰기 + `launchctl bootstrap/bootout` 연동 + 로그 조회(`~/Library/Logs/otui-schedule.log`)
- **`otui/gui.py`**: 상단 툴바에 `자동 실행: ON/OFF` 버튼 및 스케줄 설정 창 추가
- **`tests/test_scheduler_launchd.py`**: 4개 모드 plist 생성, 왕복 로드, 규칙 폴더 추출, `launchctl` 모킹 단위 테스트 4종 추가

## [0.4.4] - 2026-12-07

### Fixed
- **`otui/nl_parser.py`**: OpenCode Go 엔드포인트(`opencode_go` 또는 `opencode.ai` 호스트) 호출 시 필수 라우팅 헤더인 `x-opencode-session`을 자동 전송하도록 수정 (`400 MissingSessionID` 해결)

## [0.4.3] - 2026-12-07

### Fixed
- **`otui/nl_parser.py`**: macOS `python.org` 빌드에서 기본 CA 번들이 비어 있어 발생하던 `SSL: CERTIFICATE_VERIFY_FAILED` 오류를 수정 — `certifi` 또는 macOS 시스템 `/etc/ssl/cert.pem`을 자동 로드하는 `_build_ssl_context()` 적용
- **`otui/nl_parser.py`**: Base URL 입력란에 `/chat/completions`나 `/messages`까지 전체 경로를 붙여넣었을 때 경로가 이중으로 붙지 않도록 `_join_endpoint()` 처리

### Added
- **`otui/nl_parser.py`**: 프로바이더 카탈로그에 **OpenCode Go (`opencode_go`)** 프리셋(`https://opencode.ai/zen/go/v1`, `deepseek-v4.1-flash` 등) 추가

## [0.4.2] - 2026-12-07

### Added
- **`otui/nl_parser.py` / `otui/gui.py`**: 멀티 프로바이더 LLM 설정 강화
  - 6개 제공자 카탈로그(`gemini`, `openai`, `anthropic`, `openrouter`, `ollama`, `openai_compat`) 및 제공자별 추천 모델 드롭다운(자유 입력 겸용) 지원
  - 모든 제공자에서 커스텀 Base URL(프록시·게이트웨이·로컬 서버) 오버라이드 지원 및 API 키 표시/숨김 토글, 현재 선택된 프로바이더/모델 표시 버튼 추가
- **`tests/test_nl_harness.py`**: `PDF/DOCX`, `2026/12/07` 오탐 방지 및 절대경로 목적지, 멀티 프로바이더 엔드포인트 해석 단위 테스트 추가

### Fixed
- **`otui/nl_parser.py`**: `abs_path_pattern` 끝 수량자를 `*`에서 `+`로 수정해 1세그먼트(`/DOCX`) 오탐을 차단하고, 모든 세그먼트가 숫자인 경로(`/12/07`)를 제외하는 `_is_valid_abs_path()` 필터를 추가

## [0.4.1] - 2026-12-07

### Fixed
- **`otui/nl_parser.py`**: "빈 폴더" 요청이 `empty` 필터 없이 `targets: dirs` 규칙을 만들어 빈 폴더가 아닌 **모든 폴더**를 대상으로 하던 치명적 버그 수정 (`organize sim`으로 실증, 회귀 테스트 추가)
- **`otui/nl_parser.py`**: 영어 문장(`move ... to ~/X`)에서 목적지가 출발지 목록에 포함되고 파일이 기본 폴더로 이동하던 출발지/목적지 반전 수정. "24/7" 같은 표현이 `/7` 경로로 오탐되던 문제도 함께 수정 (영어 절대경로 목적지 지원 추가)
- **`otui/config.py`**: `normalize_rule`이 구버전 `folders` 키를 제거하지 않아 otui 자체 하네스가 오류로 판정하는 config가 저장되던 문제 수정
- **`otui/gui.py` / `otui/tui.py`**: 손상된 config.yaml이 있으면 앱이 traceback으로 죽던 문제 수정 — 오류 안내 후 새 시작 설정으로 진행 (저장 시 기존 파일은 `.bak`으로 보존)
- **`otui/tui.py`**: 존재하지 않는 `otui --web` 안내 문구 제거. `pyproject.toml`/`otui/__init__.py`의 "Web GUI" 설명 수정

### Changed
- **`otui/config.py`**: `save_config`를 원자적 쓰기(임시 파일 + `os.replace`)로 변경. 오류를 던지지 않는 `load_config_safely` 추가
- **`otui/gui.py`**: 로컬 자연어 파싱도 백그라운드 스레드로 실행 (`organize check` 서브프로세스가 UI를 막지 않음)
- **`otui/nl_parser.py`**: Gemini API 키를 URL 쿼리 대신 `x-goog-api-key` 헤더로 전송. `settings.json`을 0o600 선-적용 + 원자적 쓰기로 저장
- **`scripts/build_app.py` / `pyproject.toml`**: 버전을 `otui.__version__` 단일 소스로 정리 (dynamic version)
- **`otui/harness.py`**: 시스템 프롬프트의 허용 키 목록에 `max_depth`, `system_files` 추가 (검증기 화이트리스트와 일치)

## [0.4.0] - 2026-12-07

### Added
- **`otui/harness.py`**: `organize` v3 문법 하네스 구현
  - 허용된 v3 규칙 키·필터·액션 화이트리스트 검증
  - v1/v2 구버전 문법(`folders`→`locations`, `filename`→`name`, `filesize`→`size`, `{trash: true}`→`"trash"`, `{duplicate: true}`→`"duplicate"`) 자동 마이그레이션 및 경고 출력
  - 제거된 플레이스홀더(`{basedir}`) 차단 및 `{now}`→`{now()}` 경고
  - 로컬 `organize` CLI 설치 시 임시 파일 기반 `organize check` 교차 검증
- **`otui/nl_parser.py`**: 이중 모드 자연어 규칙 생성 엔진 추가
  - **로컬 파서(`parse_local_nl`)**: API 키 없이 한국어/영어 문장에서 폴더·확장자·경과일(`lastmodified`/`created`)·파일 크기(`size`)·이름 패턴·중복/빈 파일·액션(`trash`/`delete`/`move`/`copy`/`macos_tags`)을 즉시 추출
  - **LLM 생성기(`generate_with_llm`)**: Gemini, OpenAI, Anthropic, OpenAI 호환 API(로컬 Ollama 등)를 표준 `urllib`로 호출하고, 하네스 검증 실패 시 오류를 되돌려 보내 1회 자동 복구 재시도
  - API 키 및 모델 설정을 `~/.config/otui/settings.json`(`chmod 600`)에 로컬 저장하고 환경변수 폴백 지원
- **`otui/gui.py`**: 상단 **자연어 규칙 생성 바**(`로컬 파서 (즉시)` / `LLM 생성 (하네스)` 모드 선택) 및 **LLM 설정...** 모달 창 통합
- **`tests/test_nl_harness.py`**: 하네스 자동 보정·환각 필터 차단·로컬 한국어 자연어 파싱 단위 테스트 4종 추가

### Fixed
- 출발 폴더와 목적지 경로가 같은 상위 폴더(`~/Desktop` → `~/Desktop/Screenshots/`)일 때 출발 폴더가 누락되던 로컬 파서 버그 수정

## [0.3.0] - 2026-12-07

### Added
- **`scripts/build_app.py`** 및 **`otui.app`**: macOS 네이티브 `.app` 번들 패키징 구현
  - 순수 Python으로 32~512px PNG 기반 `AppIcon.icns` 생성(`iconutil` 샌드박스 제약 회피)
  - `Contents/Resources/app/otui`에 패키지를 자체 번들하여 `/Applications`나 Dock으로 이동해도 독립 실행 가능
  - Finder/Dock 실행 시 `/opt/homebrew/bin`, `/usr/local/bin`, `~/.local/bin`을 `PATH`에 포함하고 오류 로그를 `~/Library/Logs/otui.log`에 기록
- **`otui/gui.py`**: GUI 내부에 **`사용 매뉴얼`** 탭(한글 레퍼런스) 및 원클릭 예제 규칙 추가 버튼(`+ 7일 지난 DMG 제거`, `+ 데스크톱 스크린샷 정리`, `+ 30일 지난 압축파일 정리`) 추가

### Fixed
- **`otui/config.py`**: `organize` v3 문법에 맞춰 `filename` 프리셋을 `name`으로 수정하고, 인자 없는 필터/액션(`trash`, `delete`, `duplicate`, `empty`)을 문자열 항목으로 삽입하도록 수정

## [0.2.0] - 2026-12-07

### Added
- **`otui/gui.py`**: Python 내장 `tkinter`/`ttk` 기반 네이티브 macOS GUI 구현
  - 파일 열기/다른 이름으로 저장 네이티브 다이얼로그, macOS 폴더 선택 창(`+ 폴더 선택...`), 규칙 목록 ON/OFF·복제·삭제·순서 이동, 규칙 편집기/전체 YAML 탭, 백그라운드 스레드 기반 비동기 `check`/`sim`/`run` 콘솔
- **`otui.command`**: Finder 더블클릭용 셸 런처 추가

### Changed
- **`otui/cli.py`**: 플래그 없이 실행 시 GUI를 기본 모드로 전환하고 기존 TUI는 `--tui` 옵션으로 분리

## [0.1.0] - 2026-12-07

### Added
- 프로젝트 초기 생성 (`pyproject.toml`, `otui/config.py`, `otui/tui.py`, `otui/cli.py`, `otui/__main__.py`, `tests/test_config.py`)
- `organize` v3 `config.yaml` 자동 탐색, `.bak` 자동 백업 저장, `check`/`sim`/`run` CLI 래퍼 및 `curses` 기반 경량 TUI 구현
