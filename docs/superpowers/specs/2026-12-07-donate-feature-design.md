# 기부(후원) 기능 설계 (Short Design)

- 날짜: 2026-12-07
- 상태: 사용자와 대화로 방향 확정 (README + 설정/정보 배치, GitHub Sponsors 단일 플랫폼)

## Intent & Why

- 사용자가 이 프로젝트에 애정이 생겨 지속을 돕는 후원 통로를 만들고자 함.
- "organize를 찾는 사람이 내 것도 발견하는" 발견성 전략의 연장선: Sponsor 버튼은 GitHub 표면적을 늘린다.

## 법적·실무 검토 결과 (대화에서 확정)

- MIT 라이선스는 후원 수령에 제약 없음. 조건은 "후원 대상은 organize-gui 저자(개인)이며 upstream tfeldmann/organize와 무관"임을 문구에 명시하는 것뿐.
- GitHub Sponsors는 한국 페이아웃 지원 지역. 가입 절차 내 GitHub 대행 Stripe Connect로 **개인 명의 계좌**(시중은행 권장, 인터넷전용은행은 SWIFT 부재 리스크) 등록, 개인용 W-8BEN 제출. 사업자 불필요.
- 사용자의 Sponsors 신청은 현재 GitHub 검토(승인 대기) 중 — 승인 전까지 후원 링크는 404가 정상. 링크는 미리 심어도 무방.

## Goals

- FUNDING.yml로 GitHub "Sponsor this project" 버튼 자동화.
- README(한/영/일)에 짧은 후원 섹션 + 저자 귀속 고지.
- 앱 설정/정보 창에 후원 행 추가(기존 저장소·원본 행과 동일 패턴).
- 0.8.1 릴리즈(dmg + GitHub release + PyPI + brew 탭 갱신).

## Non-goals

- 메인 툴바 기부 버튼 — 부담스러운 UI 방지.
- Ko-fi/BMC 등 다중 플랫폼 — 산만함 방지. 확장은 FUNDING.yml 한 줄.
- 후원 금액·티어 설계 — GitHub Sponsors 기본 기능 사용.
- 이 앱이 받은 후원금을 upstream에 전달하는 구조 — 아예 고지로 배제.

## Approaches considered

1. **GitHub Sponsors 단일 (채택)** — 한국 페이아웃 지원 확인, GitHub 정체성과 일치, 스폰서 버튼이 GitHub 검색 표면적에 추가.
2. 다중 플랫폼(Ko-fi·BMC 병기) — 기각: 링크 산만, 관리 비용. FUNDING.yml 확장으로 나중에 추가 가능.
3. 앱 내 자체 결제 — 기각: 법적·구현 복잡도가 기부 규모에 비과비례.

## Design decisions

- `DONATE_URL = "https://github.com/sponsors/dainslife"` 상수를 i18n.py에 두고 테스트로 고정.
- 설정/정보 창: upstream 행 아래 후원 행(레이블 + 열기 버튼), `btn_open_donate` tr 키 3개국어.
- README 섹션 문구에 저자 귀속 + upstream 무관 고지 포함.
- 버전 0.8.1, CHANGELOG에 후원 기능 엔트리.

## What's left to the builder

- gui.py 후원 행의 위젯 배치는 기존 repo_row/up_row 패턴 그대로.
- 릴리즈 루틴은 이전 0.8.0 절차 재사용(dmg → gh release → uv build/twine → tap url+sha256).
- Sponsors 승인은 사용자 몫(대기 중).
