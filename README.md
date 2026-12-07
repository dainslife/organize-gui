# otui

macOS의 오픈소스 파일 자동화 도구 [`organize`](https://github.com/tfeldmann/organize) (`organize-tool` v3)를 CLI 플래그나 복잡한 YAML 암기 없이 편하게 쓰기 위한 **경량 macOS GUI 앱**입니다.

## 주요 기능

- **플래그 없는 네이티브 macOS 앱 (`otui.app`)**: 더블클릭이나 `/Applications` 등록으로 일반 맥 앱처럼 바로 실행합니다.
- **자연어 규칙 생성 (Cal366 스타일 + LLM)**:
  - **로컬 파서 (무료·즉시)**: API 키 없이 `"다운로드에서 7일 지난 dmg 제거"`, `"바탕화면의 5MB 이상 png 스크린샷을 ~/Desktop/Screenshots로 이동"` 같은 한국어/영어 문장을 바로 규칙으로 변환합니다.
  - **LLM 생성 (문법 하네스 내장)**: Gemini, OpenAI, Anthropic, 로컬 Ollama 등 원하는 모델의 API 키를 등록하면 복잡한 규칙(예: PDF 내용 정규식 추출·분류)도 생성합니다. 생성된 YAML은 `organize` v3 문법 하네스가 자동 검증·보정합니다.
- **시각적 규칙 편집기**: 규칙 `ON/OFF` 토글, 순서 변경, macOS 폴더 선택 창(`+ 폴더 선택...`), 자주 쓰는 필터·액션 프리셋 원클릭 삽입, 전체 YAML 원문 편집을 지원합니다.
- **앱 내 한글 사용 매뉴얼**: **사용 매뉴얼** 탭에서 `organize` v3 문법 요약과 원클릭 예제 규칙(7일 지난 DMG 제거, 스크린샷 정리 등)을 바로 확인할 수 있습니다.
- **안전한 실행 흐름**: 저장(`⌘S`) 시 `config.yaml.bak`을 자동 백업하며, 상단 버튼으로 `문법 검사(check)` → `시뮬레이션(sim)` → `실제 실행(run)`을 순서대로 확인할 수 있습니다.

## 시작하기

### 사전 준비
실제 파일 정리 실행을 위해 [`organize-tool`](https://github.com/tfeldmann/organize)이 설치되어 있어야 합니다.

```bash
uv tool install organize-tool
# 또는
pip install organize-tool
```

### 앱 실행하기
- **macOS 앱으로 실행 (추천)**: `otui.app`을 더블클릭하거나 `/Applications`(응용 프로그램) 폴더로 옮겨 Dock·Spotlight에서 실행하세요.
- **터미널에서 실행**:
  ```bash
  python3 -m otui          # GUI 실행 (기본)
  python3 -m otui --tui    # 터미널 TUI 실행 (선택)
  ```
- **전역 명령(`otui`) 설치**:
  ```bash
  uv tool install -e .
  # 또는
  pip install -e .
  ```

## 자연어 & LLM 설정 방법

1. 앱 상단의 **자연어 규칙 생성** 입력창에 원하는 작업을 적고 `Enter`를 누릅니다.
   - 예: `다운로드에서 7일 지난 dmg 휴지통으로 제거`
   - 예: `바탕화면의 스크린샷 png를 ~/Desktop/Screenshots로 이동`
2. 복잡한 규칙에 LLM을 쓰고 싶다면 오른쪽 **LLM 설정...** 버튼을 눌러 제공자(`gemini`, `openai`, `anthropic`, `openai_compat`)와 API 키를 저장합니다.
   - 키는 `~/.config/otui/settings.json`(권한 `600`)에 로컬로만 저장됩니다.
   - 키를 비워 두면 환경변수(`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`)를 자동으로 사용합니다.
   - 로컬 Ollama를 쓰려면 제공자를 `openai_compat`, Base URL을 `http://localhost:11434/v1`로 설정하세요.

## 개발 및 `.app` 재빌드

코드를 수정한 뒤에는 테스트를 실행하고 `otui.app`을 다시 빌드하세요.

```bash
# 단위 테스트
python3 -m unittest discover -s tests -v

# otui.app 번들 다시 빌드
python3 scripts/build_app.py
```

상세한 버전별 변경 이력과 유지보수 가이드는 [`CHANGELOG.md`](./CHANGELOG.md)를 참고하세요.
