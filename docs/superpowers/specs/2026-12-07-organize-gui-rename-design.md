# organize-gui 리네임 설계 (Short Design)

- 날짜: 2026-12-07
- 상태: 사용자 승인됨 (대화에서 1번 컨벤션 `organize-gui` 선택)

## Intent & Why

- `otui`는 더 이상 TUI가 아니며(메인이 GUI), 이름도 선점당했다.
- 목표: "organize"를 검색하는 사람이 이 프로젝트도 발견하도록 co-discovery를 얻는 것.
- 업계 컨벤션 중 "생태계 접두사" 방식(`terraform-provider-*`, `kubectl-*`, `eslint-plugin-*` 스타일)을 따른다.
  PyPI 생태계에 이미 `organize-tool`, `organize-rs` 관행이 있으므로 여기에 편승한다.

## Goals

- 모든 코드·문서·번들·스케줄러·CI에서 `otui`를 새 이름으로 교체.
- 기존 사용자의 설정(API 키, UI 언어)과 등록된 launchd 스케줄을 잃지 않도록 **1회성 마이그레이션** 제공.
- 커밋 단위로 테스트가 통과하는 상태 유지.

## Non-goals

- 상표 회피를 위한 독자이름(NewPipe 스타일) — 채택 안 함.
- README 자체 구조/기능 개편 — 리네임에 필요한 부분만 수정.
- 로컬 작업 디렉터리(`~/dev/otui`) 이름 변경 — GitHub 리네임과 무관하므로 사용자 재량.

## New naming map (old → new)

| 항목 | old | new |
|---|---|---|
| PyPI/dist 이름 | `otui` | `organize-gui` |
| Python 패키지 | `otui/` | `organize_gui/` |
| CLI 엔트리포인트 | `otui` | `organize-gui` |
| 앱 번들 | `otui.app` | `Organize GUI.app` |
| Bundle ID | `dev.otui.app` | `dev.organizegui.app` |
| launchd 라벨/plist | `dev.otui.organize` | `dev.organizegui.organize` |
| 설정 디렉터리 | `~/.config/otui/` | `~/.config/organize-gui/` |
| 앱 로그 | `~/Library/Logs/otui.log` | `~/Library/Logs/organize-gui.log` |
| 스케줄 로그 | `otui-schedule(.err).log` | `organize-gui-schedule(.err).log` |
| Finder 런처 | `otui.command` | `organize-gui.command` |
| 저장소 URL | `github.com/dainslife/otui` | `github.com/dainslife/organize-gui` |
| 임시파일 접두사 | `otui-harness-`, `otui-rule-` | `organize-gui-harness-`, `organize-gui-rule-` |
| opencode 세션 ID | `otui-<hex>` | `organize-gui-<hex>` |
| User-Agent | `otui/0.4` | `organize-gui/{__version__}` |
| 버전 | 0.7.0 | 0.8.0 (리네임 릴리스) |

## Approaches considered

1. **생태계 접두사 `organize-gui` (채택)** — PyPI/GitHub 검색에서 upstream과 함께 노출. 법적 리스크 없음(FOSS, 상표 집행 없음). 단점: 브랜드감 약함.
2. `Organize GUI for tfeldmann/organize` 스타일 앱 표시명 병용 — 번들 앱 표시명에 "Organize GUI"를 쓰고 README에서 "companion for tfeldmann/organize"로 부름. 1번과 양립.
3. 독자 이름 + 키워드 SEO — 채택 안 함(검색 co-discovery 목표와 상충).

## Design decisions

- 앱 표시명은 언어 설정과 무관하게 영문 "Organize GUI"로 고정(macOS 관례).
- 설정 디렉터리 마이그레이션: 첫 접근 시 `~/.config/otui/{settings,ui}.json`이 존재하고 새 경로에 파일이 없으면 복사(덮어쓰지 않음), 권한 0600 유지. 원본은 보존.
- launchd 마이그레이션: 새 라벨 설치 경로 시작 시, 구 라벨(`dev.otui.organize`)을 `launchctl bootout` 시도(실패 무시) 후 구 plist 삭제. 구 설치 실패가 신규 등록을 막지 않음.
- CHANGELOG: 신규 0.8.0 엔트리만 새 이름 사용, 과거 엔트리의 `otui/` 경로는 당시 기록으로 유지.

## What's left to the builder

- 각 파일의 정확한 치환 목록은 플랜 참조. 공백 포함 경로(`Organize GUI.app`)의 셸 인용 처리는 각 검증 단계에서 확인.
- 사용자 수동 작업: GitHub 레포 리네임(settings → rename → `dainslife/organize-gui`), 로컬에서 `.app` 재빌드, 기존 launchd 사용자는 앱에서 자동 실행 한 번 재설정(또는 첫 설치 시 자동 마이그레이션).
