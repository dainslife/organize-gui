# GitHub Pages 사이트 + 주간 트렌드 브리핑 설계 (Short Design)

- 날짜: 2026-12-08
- 승인: 사용자("깃헙 페이지지 둘 다? 좋아 한 번 구현해봐")

## A. GitHub Pages 문서 사이트

- **의도**: note 기사(n4f324b8b2b89) 방식으로 "organize gui mac" 검색 노출면 추가. README·PyPI·brew에 이어 네 번째 표면.
- **저장소 위생**: `gh-pages` 고립 브랜치에만 사이트 소스 — main은 건드리지 않음.
- **구성**: Jekyll + `minima` 테마(GH Pages 기본 지원), `jekyll-seo-tag` + `jekyll-sitemap`(화이트리스트 플러그인). 페이지: `index.md`(한국어 랜딩), `en.md`, `ja.md`. 각 페이지 front matter에 고유 title/description.
- **콘텐츠**: 소개, 설치(brew/pip/uv + organize-tool 선행 안내), 최신 릴리즈 다운로드(`releases/latest` 고정 링크 — 버전 하드코딩 방지), 비공식 고지, 후원 링크.
- **Search Console**: 사용자 몫(구글 계정). `minima`의 `_includes/head-custom.html`로 검증 메타 태그 넣을 자리를 미리 마련 — 사용자가 태그를 주면 한 줄 넣고 재배포.
- **백링크**: README 3개 언어에 사이트 링크 1줄 추가(docs 전용 커밋, 버전 무변경), GitHub 레포 홈페이지 필드에 사이트 URL 설정.

## B. 주간 AI 트렌드 브리핑 (예약 작업)

- **스케줄**: 매주 월요일 09:00 Asia/Seoul (cron `0 9 * * 1`).
- **범위**: 최근 7일 — (1) 모델 릴리즈(오픈 웨이트/코딩 특화 포함), (2) 가격 변동, (3) 코딩 에이전트 생태계 뉴스(OpenCode, Claude Code 등), (4) organize-gui 제공자 카탈로그에 추가할 만한 프리셋 판별.
- **출력**: 한국어 요약 + 출처 링크, 이 대화 세션으로 보고.
- 중단 원할 때: "브리핑 꺼줘"라고 말하면 됨.

## 2026-12-08 업데이트 2 (사용자 결정)

- 뉴스를 **독립 리포 `dainslife/ai-news`**로 2차 분리, 로컬 디렉터리 `/Users/dainsleif/dev/ai-news`에서 운영.
- URL: `https://dainslife.github.io/ai-news/` (허브의 `/news/`는 이전 안내 페이지로 대체).
- 일일 자동화 포스팅 대상도 ai-news 리포로 교체. 작업 ID `aut_254ebfcd2001iWeEQv01OxirvS`.
- 운영 교훈: Jekyll 포스트 파일명은 반드시 `YYYY-MM-DD-slug.md`, `post.url`에는 `site.baseurl`이 포함되지 않으므로 `relative_url` 필터 사용.

## 2026-12-08 업데이트 (사용자 결정)

- 사이트를 제품 레포의 gh-pages 브랜치에서 **별도 사용자 사이트 레포 `dainslife.github.io`**로 이전. `/organize-gui/` URL은 그대로 유지(README 백링크·Search Console 속성 무변경).
- organize-gui 레포의 gh-pages 브랜치 삭제 → 제품 레포는 완전히 제품만 담당.
- 신규 `/news/` 섹션: GeekNews 스타일 일일 뉴스 다이제스트(링크 요약). 검색 노출 목적이 아니라 사용자 정보용(니치 SEO와 무관한 콘텐츠는 제품 사이트에 안 섞임).
- 일일 자동화(매일 09:00 KST): 웹 크롤링 → `_posts/` 포스트 커밋·푸시 → 채팅 브리핑. 작업 ID `aut_253c063f50012v5sZrRcgCf7mr`.
