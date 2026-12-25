"""Internationalization (ko / en / ja) for organize-gui.

English and Japanese translations were created with Gemini Neon.
"""

from __future__ import annotations

import json
from pathlib import Path

from organize_gui.config import migrated_config_path
from organize_gui.fsutil import atomic_write_text

UI_SETTINGS_PATH = migrated_config_path("ui.json")
REPO_URL = "https://github.com/dainslife/organize-gui"
UPSTREAM_URL = "https://github.com/tfeldmann/organize"
DONATE_URL = "https://github.com/sponsors/dainslife"

SUPPORTED_LANGUAGES: list[tuple[str, str]] = [
    ("ko", "한국어 (Korean)"),
    ("en", "English (by Gemini Neon)"),
    ("ja", "日本語 (by Gemini Neon)"),
]

TRANSLATIONS: dict[str, dict[str, str]] = {
    "ko": {
        "config_file": "설정 파일:",
        "btn_open": "열기…",
        "btn_save_as": "다른 이름으로 저장",
        "btn_save": "저장 (⌘S)",
        "btn_check": "문법 검사",
        "btn_sim": "시뮬레이션",
        "btn_run": "실제 실행",

        "btn_sim_all": "전체 시뮬레이션",
        "btn_run_all": "전체 실제 실행",
        "btn_sim_selected": "선택된 {n}개의 시뮬레이션",
        "btn_run_selected": "선택된 {n}개의 실제 실행",
        "menu_check_rule": "이 규칙만 검사",
        "menu_sim_rule": "이 규칙만 시뮬레이션",
        "menu_run_rule": "이 규칙만 실행…",
        "menu_rename": "이름 변경…",
        "menu_duplicate": "복제",
        "menu_duplicate_many": "선택한 {n}개 복제",
        "menu_activate": "활성화",
        "menu_deactivate": "비활성화",
        "menu_activate_all": "모두 활성화",
        "menu_deactivate_all": "모두 비활성화",
        "menu_move_up": "위로 이동",
        "menu_move_down": "아래로 이동",
        "menu_delete": "삭제…",
        "menu_delete_many": "선택한 {n}개 삭제…",
        "rename_title": "규칙 이름 변경",
        "rename_prompt": "새 규칙 이름:",
        "rename_empty": "규칙 이름은 비워 둘 수 없습니다.",
        "cmd_scope_rule": "규칙 '{name}'",
        "cmd_scope_selected": "선택된 {n}개 규칙",
        "sched_on": "자동 실행: ON",
        "sched_off": "자동 실행: OFF",
        "btn_app_settings": "설정 / 정보",
        "nl_label": "자연어 규칙 생성:",
        "nl_placeholder": "예: 다운로드에서 7일 지난 dmg 휴지통으로 제거",
        "nl_mode_local": "로컬 파서 (즉시)",
        "nl_mode_llm": "LLM 생성 (하네스)",
        "btn_nl_go": "규칙 생성",
        "rules_count": "규칙 ({n})",
        "btn_new_rule": "+ 새 규칙",
        "btn_on_off": "ON/OFF",
        "btn_duplicate": "복제",
        "btn_delete": "삭제",
        "tab_form": "규칙 편집기",
        "tab_raw": "전체 YAML",
        "tab_manual": "사용 매뉴얼",
        "console_title": "실행 출력 콘솔",
        "btn_clear_console": "출력 지우기",
        "chk_enabled": "규칙 활성화 (enabled)",
        "chk_subfolders": "하위 폴더 포함 (subfolders)",
        "lbl_rule_name": "규칙 이름:",
        "lbl_tags": "태그 (쉼표 구분):",
        "lbl_targets": "대상 타입:",
        "lbl_filter_mode": "필터 모드:",
        "lbl_locations": "감시 폴더 (locations, 한 줄에 하나)",
        "btn_add_folder": "+ 폴더 선택…",
        "lbl_filters": "필터 (filters YAML)",
        "lbl_actions": "액션 (actions YAML)",
        "lbl_raw_yaml": "config.yaml 전체 원문",
        "btn_apply_raw": "YAML 변경사항 반영",
        "lbl_recipes": "예제 규칙 바로 추가:",
        "settings_title": "앱 설정 및 정보",
        "settings_lang": "표시 언어:",
        "settings_lang_note": "※ 영어 및 일본어 번역은 Gemini Neon을 통해 작성되었습니다.",
        "settings_version": "현재 버전:",
        "settings_repo": "GitHub 리포지토리:",
        "settings_upstream": "연동 원본 프로젝트:",
        "settings_engine": "엔진 / 실행 파일 경로",
        "settings_engine_status": "현재 엔진:",
        "settings_engine_active": "현재 경로:",
        "settings_engine_path": "사용자 지정 경로:",
        "settings_engine_browse": "찾아보기…",
        "settings_engine_save": "경로 저장",
        "settings_engine_reset": "번들 기본값으로 초기화",
        "settings_engine_note": (
            "비워 두면 Homebrew가 libexec에 설치한 번들 엔진을 사용합니다. "
            "pipx/uv 등으로 직접 관리하는 organize가 있으면 실행 파일 전체 경로를 지정하세요."
        ),
        "settings_attribution": "Powered by tfeldmann/organize (MIT License)",
        "settings_versions": "Organize GUI v{gui} · organize 엔진 v{engine}",
        "settings_versions_no_engine": "Organize GUI v{gui} · organize 엔진 없음",
        "engine_source_custom": "사용자 지정",
        "engine_source_bundled": "번들",
        "engine_source_path": "시스템 PATH",
        "engine_status": "{source} (organize v{version})",
        "engine_status_missing": "엔진을 찾을 수 없습니다",
        "engine_err_not_found": "파일이 없습니다: {path}",
        "engine_err_not_executable": "실행 권한이 없거나 실행할 수 없습니다: {path}",
        "engine_err_timeout": "`--version` 응답 시간이 초과되었습니다: {path}",
        "engine_err_run_failed": "`--version` 실행에 실패했습니다: {path}\n{detail}",
        "engine_err_bad_output": "버전 문자열을 확인할 수 없습니다: {path}\n{detail}",
        "engine_validation_title": "organize 엔진 확인 실패",
        "engine_saved_title": "엔진 경로 저장됨",
        "engine_saved_body": "{path}\n(organize v{version}) 엔진을 사용합니다.",
        "engine_reset_title": "번들 엔진으로 초기화",
        "engine_reset_body": "사용자 지정 경로를 지우고 번들 기본 엔진으로 돌아왔습니다.",
        "engine_startup_fallback": (
            "저장된 사용자 지정 엔진을 사용할 수 없어 번들/PATH 엔진으로 대체했습니다.\n\n{err}"
        ),
        "engine_startup_missing": (
            "`organize` 엔진을 찾을 수 없습니다.\n"
            "설정 / 정보 → 엔진 / 실행 파일 경로에서 직접 지정해 주세요.\n\n{err}"
        ),
        "engine_launchd_resynced": "자동 실행 스케줄을 새 엔진 경로로 갱신했습니다.",
        "engine_launchd_resync_failed": "자동 실행 스케줄 갱신 실패: {err}",
        "settings_donate": "저자 후원 (기부):",
        "settings_privacy": (
            "• 기본 기능(편집·로컬 파서·실행·launchd)은 100% 오프라인으로 동작하며\n"
            "  어떠한 개인정보도 수집하거나 외부로 전송하지 않습니다.\n"
            "• LLM 기능 사용 시 전송되는 프롬프트와 관련된 개인정보 처리는\n"
            "  사용자와 선택한 LLM 서버 제공자 간의 책임이며 이 앱은 무관합니다."
        ),
        "btn_open_repo": "GitHub 저장소 열기",
        "btn_open_upstream": "tfeldmann/organize 열기",
        "btn_open_donate": "후원 페이지 열기 (GitHub Sponsors)",
        "btn_close": "닫기",
        "btn_apply": "적용",
        "btn_cancel": "취소",
        "btn_save_plain": "저장",
        "lang_applied": "언어가 변경되었습니다.",
        "llm_title": "LLM 프로바이더 및 엔드포인트 설정",
        "llm_provider": "프로바이더:",
        "llm_model": "모델 (선택/직접 입력):",
        "llm_endpoint": "엔드포인트 (Base URL):",
        "llm_api_key": "API Key:",
        "llm_show": "표시",
        "llm_reset_url": "기본 URL 복원",
        "sched_title": "자동 실행 스케줄 (macOS launchd)",
        "sched_status_on": "상태: 활성 (launchd 등록됨 — 앱을 꺼도 백그라운드 실행)",
        "sched_status_off": "상태: 비활성",
        "sched_mode_frame": "실행 방식",
        "sched_mode_interval": "주기 실행 (N분마다)",
        "sched_mode_daily": "매일 정해진 시각",
        "sched_mode_weekly": "매주 정해진 요일·시각",
        "sched_mode_watch": "폴더 변경 감지 (WatchPaths — 파일 추가 시 즉시 실행)",
        "sched_interval": "간격(분):",
        "sched_time": "시각(시:분):",
        "sched_weekday": "요일:",
        "sched_watch_lbl": "감시 폴더 (WatchPaths 모드용, 한 줄에 하나):",
        "sched_fill_rules": "현재 규칙 폴더 가져오기",
        "sched_run_at_load": "로그인 시 바로 1회 실행 (RunAtLoad)",
        "sched_view_logs": "실행 로그 보기",
        "sched_disable": "자동 실행 끄기",
        "sched_enable": "적용 (켜기)",
        "console_ready": (
            "준비됨. 왼쪽에서 규칙을 선택해 편집하고, 상단의 '시뮬레이션' 버튼으로 안전하게 테스트해 보세요.\n"
            "처음이시라면 오른쪽 '사용 매뉴얼' 탭에서 한글 가이드와 원클릭 예제 규칙을 확인할 수 있습니다."
        ),
        "err_generic_title": "오류",
        "err_config_title": "설정 파일 오류",
        "err_config_body": "설정 파일을 불러오는 데 실패해 새 시작 설정으로 진행합니다.\n파일: {path}\n오류: {err}\n\n저장하면 기존 파일이 config.yaml.bak으로 백업된 뒤 새로 기록됩니다.",
        "err_yaml_form": "YAML 형식 오류: {err}",
        "err_yaml_title": "입력 오류",
        "raw_applied": "전체 YAML을 규칙 목록에 반영했습니다.",
        "raw_applied_title": "YAML 반영 완료",
        "err_raw_title": "YAML 오류",
        "dlg_pick_folder": "감시할 폴더 선택",
        "recipe_added": "예제 규칙이 추가되었습니다: {name}\n먼저 '시뮬레이션' 버튼으로 결과를 확인해 보세요.",
        "recipe_added_title": "예제 규칙 추가됨",
        "recipe_dmg_label": "7일 지난 DMG 제거",
        "recipe_dmg_name": "다운받은 지 7일 지난 DMG 제거",
        "recipe_screenshots_label": "데스크톱 스크린샷 정리",
        "recipe_screenshots_name": "데스크톱 스크린샷 폴더로 이동",
        "recipe_archives_label": "30일 지난 압축파일 정리",
        "recipe_archives_name": "30일 지난 다운로드 압축파일 휴지통",
        "danger_marker_hint": "⚠ 표시: 실행·저장 시 3단계 경고가 뜨는 위험 규칙",
        "confirm_del_title": "규칙 삭제",
        "confirm_del_body": "'{name}' 규칙을 삭제할까요?",
        "confirm_del_multi_body": "선택한 {n}개 규칙을 삭제할까요?\n{rules}",
        "confirm_discard_title": "저장되지 않은 변경사항",
        "confirm_discard_body": "저장하지 않은 변경사항을 버리고 다른 파일을 열까요?",
        "dlg_open_config": "organize config.yaml 열기",
        "loaded": "불러옴: {path}",
        "loaded_title": "파일 열기 완료",
        "err_open_title": "파일 열기 오류",
        "dlg_save_as": "config.yaml 다른 이름으로 저장",
        "saved": "저장 완료: {path}",
        "saved_backup": "백업 생성됨: {path}",
        "saved_title": "저장 완료",
        "err_save_title": "저장 실패",
        "confirm_run_title": "실제 실행 확인",
        "confirm_run_body": "실제로 `organize run`을 실행할까요?\n규칙에 따라 파일이 이동되거나 휴지통으로 옮겨질 수 있습니다.",
        "confirm_run_selected_title": "선택 규칙 실제 실행",
        "confirm_run_rule_body": "'{name}' 규칙만 실제 실행할까요?\n규칙에 따라 파일이 이동되거나 휴지통으로 옮겨질 수 있습니다.",
        "confirm_run_selected_body": "선택한 {n}개 규칙만 실제 실행할까요?\n{rules}\n\n규칙에 따라 파일이 이동되거나 휴지통으로 옮겨질 수 있습니다.",
        "confirm_run_unsaved_note": "저장하지 않은 편집 내용을 기준으로 실행됩니다.",
        "danger_title": "팻핑거 경고 — 되돌릴 수 없는 작업",
        "danger_body": "⚠️ 이 {context} 작업은 되돌릴 수 없는 파일 손실이나 파멸적인 결과를 일으킬 수 있습니다.\n\n{details}\n\n계속하려면 경고를 3회 모두 확인해야 합니다. ({step}/3)\n취소하면 아무 작업도 진행되지 않습니다.",
        "danger_context_create": "규칙 생성",
        "danger_context_run": "규칙 실행",
        "danger_context_schedule": "자동 실행(루틴) 등록",
        "danger_context_custom": "사용자 정의 하네스 사용",
        "danger_permanent_heading": "영구 손실 위험:",
        "danger_other_heading": "파멸적 결과 위험:",
        "danger_reason_delete": "'delete' 액션은 휴지통을 거치지 않는 즉시 영구 삭제입니다.",
        "danger_reason_shell": "'shell' 액션은 임의의 명령을 실행해 파일을 영구 삭제하거나 덮어쓸 수 있습니다.",
        "danger_reason_python_action": "'python' 액션은 임의의 코드를 실행해 파일을 영구 삭제하거나 덮어쓸 수 있습니다.",
        "danger_reason_python_filter": "'python' 필터는 임의의 코드를 실행해 파일을 영구 삭제하거나 덮어쓸 수 있습니다.",
        "danger_reason_unsafe_template": "템플릿(중괄호) 안의 메서드 호출이나 코드 블록은 시뮬레이션 중에도 파일을 영구 삭제하거나 변경할 수 있습니다.",
        "danger_reason_write": "'write' 액션은 기존 파일 내용을 덮어쓰거나 변경할 수 있습니다.",
        "danger_reason_overwrite_conflict": "'on_conflict: overwrite'는 대상에 이미 있는 파일을 영구 삭제한 뒤 덮어씁니다.",
        "danger_reason_link_creation": "심볼릭/하드링크 생성은 다른 경로의 파일에 영향을 줄 수 있습니다.",
        "danger_reason_unfiltered_operation": "대상을 좁히는 필터가 없거나 전체 매칭 필터뿐이라 폴더의 모든 항목이 삭제·이동·이름 변경·링크될 수 있습니다.",
        "danger_reason_dangerous_location": "대상 경로가 홈 전체·시스템·민감 폴더·볼륨 루트 또는 경로 이탈을 포함합니다.",
        "danger_reason_dangerous_destination": "이동/복사/링크 대상 경로가 시스템·민감 폴더·볼륨 루트 또는 안전하지 않은 플레이스홀더를 포함합니다.",
        "danger_reason_integrity_unverified": "내장 하네스 무결성 검증에 실패해 위험도를 확인할 수 없습니다. 안전을 위해 파멸적 결과 위험으로 간주합니다.",
        "danger_reason_custom_harness": "사용자 정의 하네스는 신뢰하는 로컬 Python 코드를 그대로 실행합니다. 내장 안전 정책·무결성 검증을 우회할 수 있으며 파일 유실을 포함한 어떤 동작도 할 수 있습니다.",
        "danger_cancelled": "위험 경고를 취소해 작업을 진행하지 않았습니다.",
        "approved_tag": "[허가 됨]",
        "harness_section": "규칙 생성 하네스 (외부 의존성)",
        "harness_builtin_radio": "기본 하네스 (무결성 검증)",
        "harness_custom_radio": "사용자 정의 하네스",
        "harness_path_label": "하네스 파일:",
        "harness_browse": "찾기…",
        "harness_create": "생성",
        "harness_note_builtin": "기본 하네스는 외부 organize-harness 패키지이며, 실행 전에 SHA-256 무결성을 검증합니다.",
        "harness_note_custom": "직접 작성한 Python 파일을 실행합니다. 저장·사용(생성) 시 팻핑거 3회 경고 후 실행되며 무결성 검증 대상이 아닙니다. 신뢰하는 코드만 선택하세요.",
        "harness_status_builtin": "기본 하네스 {version} — 무결성 확인됨",
        "harness_status_custom": "사용자 정의 하네스: {path}",
        "harness_status_error": "하네스 오류: {err}",
        "harness_custom_no_path": "하네스 파일을 선택하거나 '생성'으로 새 템플릿을 만드세요.",
        "harness_status_custom_missing": "하네스 파일 없음: {path}",
        "harness_error_title": "하네스 오류",
        "cmd_running": "실행 중…",
        "cmd_running_title": "organize {action} 실행 중",
        "status_ok": "성공",
        "status_err": "오류 (code={code})",
        "nl_need_title": "입력 필요",
        "nl_need_body": "자연어로 원하는 규칙을 입력해 주세요.\n예: 다운로드에서 7일 지난 dmg 제거",
        "nl_local_running": "로컬 파서로 규칙 생성 중…",
        "nl_running_title": "자연어 규칙 생성 중",
        "nl_llm_running": "LLM({provider}/{model})으로 규칙 생성 및 organize v3 문법 하네스 검증 중…",
        "err_local_title": "로컬 파서 오류",
        "err_llm_title": "LLM 규칙 생성 오류",
        "nl_harness_warnings": "[하네스 자동 보정 / 경고]",
        "nl_check_first": "상단의 '시뮬레이션' 버튼으로 결과를 먼저 확인해 보세요.",
        "nl_done_title": "자연어 규칙 생성 완료",
        "llm_hint_nokey": "로컬/커스텀 서버는 API 키 없이도 동작합니다.",
        "llm_hint_env": "키를 비워 두면 환경변수 {env}를 자동으로 사용합니다.",
        "err_sched_nums_title": "입력값 오류",
        "err_sched_nums": "간격, 시, 분은 숫자여야 합니다.",
        "confirm_quit_title": "저장 확인",
        "confirm_quit_body": "저장하지 않은 변경사항이 있습니다. 저장하고 종료할까요?",
        "btn_stop": "■ 중지",
        "cmd_stopping": "중지하는 중… (organize 프로세스를 종료합니다)",
        "cmd_err_engine_not_found": "`organize` CLI를 찾을 수 없습니다.\nHomebrew 설치라면 `brew reinstall organize-gui`로 번들 엔진을 복구하거나,\n설정 / 정보 → 엔진 / 실행 파일 경로에서 직접 지정해 주세요.\n설치 예시: uv tool install organize-tool  또는  pip install organize-tool",
        "cmd_err_timeout": "문법 검사가 제한 시간을 넘겨 중단되었습니다.",
        "cmd_err_cancelled": "사용자가 중지했습니다. 중지 전에 이미 처리된 파일은 위 출력에서 확인하세요.",
        "status_cancelled": "중지됨",
        "sched_res_installed": "macOS launchd 자동 실행이 등록되었습니다.\n파일: {plist}\n로그: {log}",
        "sched_res_engine_not_found": "`organize` CLI를 찾을 수 없어 자동 실행을 등록하지 못했습니다.\n설정 / 정보 → 엔진 / 실행 파일 경로를 확인해 주세요.",
        "sched_res_bootstrap_failed": "plist는 생성되었으나 launchctl 등록에 실패했습니다: {err}\n파일: {plist}",
        "sched_res_uninstalled": "macOS launchd 자동 실행을 해제했습니다.",
        "sched_log_stdout": "표준 출력 (organize-gui-schedule.log)",
        "sched_log_stderr": "오류 출력 (organize-gui-schedule.err.log)",
        "sched_log_omitted": "...(생략)...",
        "sched_log_empty": "아직 기록된 자동 실행 로그가 없습니다.",
        "danger_schedule_note": "⏰ 자동 실행(launchd)이 켜져 있습니다. 저장하면 이 규칙은 다음 예약 시점에 확인 창 없이 실행됩니다.",
        "quit_invalid_form_title": "반영할 수 없는 편집",
        "quit_running_title": "organize 실행 중",
        "quit_running_body": "organize가 아직 실행 중입니다.\n\n중지하고 종료할까요? 중지 전에 처리된 파일은 그대로 남습니다.",
        "quit_invalid_form_body": "폼의 필터/액션에 잘못된 YAML이 있어 저장할 수 없습니다.\n\n이 편집을 버리고 종료할까요?",
        "err_filters_list": "filters는 YAML 리스트(- …) 형식이어야 합니다.",
        "err_actions_list": "actions는 YAML 리스트(- …) 형식이어야 합니다.",
        "err_rules_list": "최상위에 'rules' 리스트가 있어야 합니다.",
        "list_empty_hint": "규칙이 없습니다 — '+ 새 규칙'으로 시작하세요",
        "confirm_sched_off_body": "launchd 자동 실행을 해제할까요?\n해제하면 파일이 자동으로 정리되지 않습니다.",
    },
    "en": {
        "config_file": "Config:",
        "btn_open": "Open…",
        "btn_save_as": "Save As…",
        "btn_save": "Save (⌘S)",
        "btn_check": "Check",
        "btn_sim": "Simulate",
        "btn_run": "Run",

        "btn_sim_all": "Simulate All",
        "btn_run_all": "Run All",
        "btn_sim_selected": "Simulate {n} Selected",
        "btn_run_selected": "Run {n} Selected",
        "menu_check_rule": "Check This Rule Only",
        "menu_sim_rule": "Simulate This Rule Only",
        "menu_run_rule": "Run This Rule Only…",
        "menu_rename": "Rename…",
        "menu_duplicate": "Duplicate",
        "menu_duplicate_many": "Duplicate {n} Selected",
        "menu_activate": "Enable",
        "menu_deactivate": "Disable",
        "menu_activate_all": "Enable All Selected",
        "menu_deactivate_all": "Disable All Selected",
        "menu_move_up": "Move Up",
        "menu_move_down": "Move Down",
        "menu_delete": "Delete…",
        "menu_delete_many": "Delete {n} Selected…",
        "rename_title": "Rename Rule",
        "rename_prompt": "New rule name:",
        "rename_empty": "A rule name cannot be empty.",
        "cmd_scope_rule": "rule '{name}'",
        "cmd_scope_selected": "{n} selected rules",
        "sched_on": "Auto-Run: ON",
        "sched_off": "Auto-Run: OFF",
        "btn_app_settings": "Settings / About",
        "nl_label": "Natural Language Rule:",
        "nl_placeholder": "e.g., move dmg files older than 7 days in Downloads to trash",
        "nl_mode_local": "Local Parser (Instant)",
        "nl_mode_llm": "LLM (With Harness)",
        "btn_nl_go": "Generate",
        "rules_count": "Rules ({n})",
        "btn_new_rule": "+ New Rule",
        "btn_on_off": "ON/OFF",
        "btn_duplicate": "Clone",
        "btn_delete": "Delete",
        "tab_form": "Rule Editor",
        "tab_raw": "Full YAML",
        "tab_manual": "Manual",
        "console_title": "Output Console",
        "btn_clear_console": "Clear",
        "chk_enabled": "Enable rule (enabled)",
        "chk_subfolders": "Include subfolders (subfolders)",
        "lbl_rule_name": "Rule Name:",
        "lbl_tags": "Tags (comma-separated):",
        "lbl_targets": "Targets:",
        "lbl_filter_mode": "Filter Mode:",
        "lbl_locations": "Watched Folders (locations, one per line)",
        "btn_add_folder": "+ Choose Folder…",
        "lbl_filters": "Filters (YAML)",
        "lbl_actions": "Actions (YAML)",
        "lbl_raw_yaml": "Full config.yaml Source",
        "btn_apply_raw": "Apply YAML",
        "lbl_recipes": "Quick Sample Rules:",
        "settings_title": "Settings & About",
        "settings_lang": "Display Language:",
        "settings_lang_note": "* English and Japanese translations were created with Gemini Neon.",
        "settings_version": "Current Version:",
        "settings_repo": "GitHub Repository:",
        "settings_upstream": "Upstream Engine:",
        "settings_engine": "Engine / Binary Path",
        "settings_engine_status": "Active engine:",
        "settings_engine_active": "Active path:",
        "settings_engine_path": "Custom path:",
        "settings_engine_browse": "Browse…",
        "settings_engine_save": "Save Path",
        "settings_engine_reset": "Reset to Bundled Default",
        "settings_engine_note": (
            "Leave empty to use the bundled engine installed by Homebrew in libexec. "
            "If you manage organize yourself with pipx/uv, point this at the full executable path."
        ),
        "settings_attribution": "Powered by tfeldmann/organize (MIT License)",
        "settings_versions": "Organize GUI v{gui} · organize engine v{engine}",
        "settings_versions_no_engine": "Organize GUI v{gui} · organize engine not found",
        "engine_source_custom": "Custom",
        "engine_source_bundled": "Bundled",
        "engine_source_path": "System PATH",
        "engine_status": "{source} (organize v{version})",
        "engine_status_missing": "Engine not found",
        "engine_err_not_found": "File not found: {path}",
        "engine_err_not_executable": "Not executable: {path}",
        "engine_err_timeout": "`--version` timed out: {path}",
        "engine_err_run_failed": "`--version` failed: {path}\n{detail}",
        "engine_err_bad_output": "Could not parse a version string: {path}\n{detail}",
        "engine_validation_title": "organize Engine Check Failed",
        "engine_saved_title": "Engine Path Saved",
        "engine_saved_body": "{path}\nUsing organize v{version}.",
        "engine_reset_title": "Reset to Bundled Engine",
        "engine_reset_body": "The custom path was removed; the bundled default engine is active again.",
        "engine_startup_fallback": (
            "The saved custom engine is unusable, so the bundled/PATH engine was selected instead.\n\n{err}"
        ),
        "engine_startup_missing": (
            "No `organize` engine could be found.\n"
            "Set one in Settings / About → Engine / Binary Path.\n\n{err}"
        ),
        "engine_launchd_resynced": "The auto-run schedule was updated to the new engine path.",
        "engine_launchd_resync_failed": "Could not update the auto-run schedule: {err}",
        "settings_donate": "Support the Author (Donate):",
        "settings_privacy": (
            "• Core features (editor, local parser, organize runner, launchd) run 100% offline\n"
            "  and collect or transmit zero personal data.\n"
            "• When using the optional LLM feature, any privacy or data handling matter is\n"
            "  strictly between you and your chosen LLM provider; organize-gui assumes no responsibility."
        ),
        "btn_open_repo": "Open GitHub Repo",
        "btn_open_upstream": "Open tfeldmann/organize",
        "btn_open_donate": "Open Sponsor Page (GitHub Sponsors)",
        "btn_close": "Close",
        "btn_apply": "Apply",
        "btn_cancel": "Cancel",
        "btn_save_plain": "Save",
        "lang_applied": "Display language updated.",
        "llm_title": "LLM Provider & Endpoint Settings",
        "llm_provider": "Provider:",
        "llm_model": "Model (select or type):",
        "llm_endpoint": "Endpoint (Base URL):",
        "llm_api_key": "API Key:",
        "llm_show": "Show",
        "llm_reset_url": "Reset URL",
        "sched_title": "Auto-Run Schedule (macOS launchd)",
        "sched_status_on": "Status: Active (registered in launchd — runs even when app is closed)",
        "sched_status_off": "Status: Inactive",
        "sched_mode_frame": "Trigger Mode",
        "sched_mode_interval": "Interval (every N minutes)",
        "sched_mode_daily": "Daily at fixed time",
        "sched_mode_weekly": "Weekly on day & time",
        "sched_mode_watch": "Watch Folders (WatchPaths — run when files arrive)",
        "sched_interval": "Every (min):",
        "sched_time": "Time (H:M):",
        "sched_weekday": "Day:",
        "sched_watch_lbl": "Watched Folders (for WatchPaths, one per line):",
        "sched_fill_rules": "Import from Rules",
        "sched_run_at_load": "Run once at login (RunAtLoad)",
        "sched_view_logs": "View Logs",
        "sched_disable": "Disable Auto-Run",
        "sched_enable": "Apply (Enable)",
        "console_ready": (
            "Ready. Select a rule on the left to edit it, then use the 'Simulate' "
            "button above to test it safely.\n"
            "First time? See the 'Manual' tab on the right for the guide and one-click sample rules."
        ),
        "err_generic_title": "Error",
        "err_config_title": "Config file error",
        "err_config_body": "Failed to load the config file; continuing with a fresh starter config.\nFile: {path}\nError: {err}\n\nOn save, the existing file is backed up to config.yaml.bak first.",
        "err_yaml_form": "YAML syntax error: {err}",
        "err_yaml_title": "Input error",
        "raw_applied": "Applied the full YAML to the rule list.",
        "raw_applied_title": "YAML applied",
        "err_raw_title": "YAML error",
        "dlg_pick_folder": "Choose a folder to watch",
        "recipe_added": "Sample rule added: {name}\nRun 'Simulate' first to preview the result.",
        "recipe_added_title": "Sample rule added",
        "recipe_dmg_label": "Trash DMGs older than 7 days",
        "recipe_dmg_name": "Trash downloaded DMGs older than 7 days",
        "recipe_screenshots_label": "Tidy desktop screenshots",
        "recipe_screenshots_name": "Move desktop screenshots to a folder",
        "recipe_archives_label": "Trash archives older than 30 days",
        "recipe_archives_name": "Trash downloaded archives older than 30 days",
        "danger_marker_hint": "⚠ = dangerous rule: running or saving it shows the 3-step warning",
        "confirm_del_title": "Delete rule",
        "confirm_del_body": "Delete the rule '{name}'?",
        "confirm_del_multi_body": "Delete the {n} selected rules?\n{rules}",
        "confirm_discard_title": "Unsaved changes",
        "confirm_discard_body": "Discard unsaved changes and open another file?",
        "dlg_open_config": "Open organize config.yaml",
        "loaded": "Loaded: {path}",
        "loaded_title": "File opened",
        "err_open_title": "Open failed",
        "dlg_save_as": "Save config.yaml as…",
        "saved": "Saved: {path}",
        "saved_backup": "Backup created: {path}",
        "saved_title": "Saved",
        "err_save_title": "Save failed",
        "confirm_run_title": "Confirm real run",
        "confirm_run_body": "Run `organize run` for real?\nFiles may be moved or sent to Trash according to your rules.",
        "confirm_run_selected_title": "Run Selected Rules",
        "confirm_run_rule_body": "Run only the rule '{name}'?\nFiles may be moved or sent to Trash according to your rules.",
        "confirm_run_selected_body": "Run only the {n} selected rules?\n{rules}\n\nFiles may be moved or sent to Trash according to your rules.",
        "confirm_run_unsaved_note": "Unsaved edits are included in this run.",
        "danger_title": "Fat-finger warning — irreversible action",
        "danger_body": "⚠️ This {context} can cause irreversible file loss or other catastrophic results.\n\n{details}\n\nAll 3 warnings must be confirmed to continue. ({step}/3)\nCancelling changes nothing.",
        "danger_context_create": "rule creation",
        "danger_context_run": "rule run",
        "danger_context_schedule": "auto-run (routine) registration",
        "danger_context_custom": "custom harness use",
        "danger_permanent_heading": "Risk of permanent loss:",
        "danger_other_heading": "Risk of catastrophic results:",
        "danger_reason_delete": "The 'delete' action permanently deletes files immediately, bypassing the Trash.",
        "danger_reason_shell": "The 'shell' action runs arbitrary commands that can permanently delete or overwrite files.",
        "danger_reason_python_action": "The 'python' action runs arbitrary code that can permanently delete or overwrite files.",
        "danger_reason_python_filter": "The 'python' filter runs arbitrary code that can permanently delete or overwrite files.",
        "danger_reason_unsafe_template": "A method call or code block inside a curly-brace template can permanently delete or change files, even during a simulation.",
        "danger_reason_write": "The 'write' action can overwrite or alter existing file contents.",
        "danger_reason_overwrite_conflict": "'on_conflict: overwrite' permanently deletes any existing destination file before overwriting it.",
        "danger_reason_link_creation": "Creating symlinks/hardlinks can affect files at other paths.",
        "danger_reason_unfiltered_operation": "There is no genuinely narrowing filter (or only match-all filters), so every item in the folder could be deleted, moved, renamed, or linked.",
        "danger_reason_dangerous_location": "A target location covers the whole home, system folders, sensitive folders, a volume root, or a path traversal.",
        "danger_reason_dangerous_destination": "A move/copy/link destination hits a system/sensitive folder, a volume root, or an unsafe placeholder.",
        "danger_reason_integrity_unverified": "Built-in harness integrity verification failed, so the risk cannot be assessed. Treating this as catastrophic to fail safely.",
        "danger_reason_custom_harness": "A custom harness executes trusted local Python code directly. It can bypass the built-in safety policy and integrity checks and can perform any action, including file loss.",
        "danger_cancelled": "The warning was cancelled; nothing was changed.",
        "approved_tag": "[Approved]",
        "harness_section": "Rule-generation harness (external dependency)",
        "harness_builtin_radio": "Built-in harness (integrity verified)",
        "harness_custom_radio": "Custom harness",
        "harness_path_label": "Harness file:",
        "harness_browse": "Find…",
        "harness_create": "Create",
        "harness_note_builtin": "The built-in harness is the external organize-harness package; its SHA-256 integrity is verified before use.",
        "harness_note_custom": "Runs a Python file you provide. Saving or using it for generation shows the 3-step fat-finger warning first; it is not integrity-checked. Choose only trusted code.",
        "harness_status_builtin": "Built-in harness {version} — integrity verified",
        "harness_status_custom": "Custom harness: {path}",
        "harness_status_error": "Harness error: {err}",
        "harness_custom_no_path": "Choose a harness file or use Create to make a new template.",
        "harness_status_custom_missing": "Harness file not found: {path}",
        "harness_error_title": "Harness error",
        "cmd_running": "Running…",
        "cmd_running_title": "organize {action} running",
        "status_ok": "OK",
        "status_err": "Error (code={code})",
        "nl_need_title": "Input needed",
        "nl_need_body": "Describe the rule you want in natural language.\ne.g., remove dmg files older than 7 days in Downloads",
        "nl_local_running": "Generating a rule with the local parser…",
        "nl_running_title": "Generating rule from natural language",
        "nl_llm_running": "Generating a rule with LLM({provider}/{model}) and validating it against the organize v3 syntax harness…",
        "err_local_title": "Local parser error",
        "err_llm_title": "LLM rule generation error",
        "nl_harness_warnings": "[Harness auto-fixes / warnings]",
        "nl_check_first": "Use the 'Simulate' button above to preview the result first.",
        "nl_done_title": "Rule generated",
        "llm_hint_nokey": "Local/custom servers work without an API key.",
        "llm_hint_env": "If left blank, the environment variable {env} is used automatically.",
        "err_sched_nums_title": "Invalid input",
        "err_sched_nums": "Interval, hour, and minute must be numbers.",
        "confirm_quit_title": "Save changes?",
        "confirm_quit_body": "You have unsaved changes. Save before quitting?",
        "btn_stop": "■ Stop",
        "cmd_stopping": "Stopping… (terminating the organize process)",
        "cmd_err_engine_not_found": "The `organize` CLI could not be found.\nFor a Homebrew install, run `brew reinstall organize-gui` to restore the bundled engine,\nor set it in Settings / About → Engine / Binary Path.\nInstall example: uv tool install organize-tool  or  pip install organize-tool",
        "cmd_err_timeout": "The syntax check exceeded its time limit and was stopped.",
        "cmd_err_cancelled": "Stopped by you. Files already processed before stopping are listed in the output above.",
        "status_cancelled": "Stopped",
        "sched_res_installed": "macOS launchd auto-run is registered.\nFile: {plist}\nLog: {log}",
        "sched_res_engine_not_found": "Could not register auto-run because the `organize` CLI was not found.\nCheck Settings / About → Engine / Binary Path.",
        "sched_res_bootstrap_failed": "The plist was written but launchctl registration failed: {err}\nFile: {plist}",
        "sched_res_uninstalled": "macOS launchd auto-run has been turned off.",
        "sched_log_stdout": "Standard output (organize-gui-schedule.log)",
        "sched_log_stderr": "Error output (organize-gui-schedule.err.log)",
        "sched_log_omitted": "...(truncated)...",
        "sched_log_empty": "No auto-run logs have been recorded yet.",
        "danger_schedule_note": "⏰ Auto-run (launchd) is ON. Once saved, this rule will run at the next scheduled time without any confirmation.",
        "quit_invalid_form_title": "Edit cannot be applied",
        "quit_running_title": "organize is running",
        "quit_running_body": "organize is still running.\n\nStop it and quit? Files already processed stay as they are.",
        "quit_invalid_form_body": "The form's filters/actions contain invalid YAML, so they cannot be saved.\n\nDiscard this edit and quit?",
        "err_filters_list": "filters must be a YAML list (- …).",
        "err_actions_list": "actions must be a YAML list (- …).",
        "err_rules_list": "The top level must contain a 'rules' list.",
        "list_empty_hint": "No rules yet — start with '+ New Rule'",
        "confirm_sched_off_body": "Disable the launchd auto-run schedule?\nFiles won't be organized automatically until it is re-enabled.",
    },
    "ja": {
        "config_file": "設定ファイル:",
        "btn_open": "開く…",
        "btn_save_as": "別名で保存…",
        "btn_save": "保存 (⌘S)",
        "btn_check": "構文チェック",
        "btn_sim": "シミュレーション",
        "btn_run": "実行",

        "btn_sim_all": "すべてシミュレーション",
        "btn_run_all": "すべて実行",
        "btn_sim_selected": "選択した{n}件をシミュレーション",
        "btn_run_selected": "選択した{n}件を実行",
        "menu_check_rule": "このルールのみチェック",
        "menu_sim_rule": "このルールのみシミュレーション",
        "menu_run_rule": "このルールのみ実行…",
        "menu_rename": "名前を変更…",
        "menu_duplicate": "複製",
        "menu_duplicate_many": "選択した{n}件を複製",
        "menu_activate": "有効化",
        "menu_deactivate": "無効化",
        "menu_activate_all": "選択をすべて有効化",
        "menu_deactivate_all": "選択をすべて無効化",
        "menu_move_up": "上へ移動",
        "menu_move_down": "下へ移動",
        "menu_delete": "削除…",
        "menu_delete_many": "選択した{n}件を削除…",
        "rename_title": "ルール名の変更",
        "rename_prompt": "新しいルール名:",
        "rename_empty": "ルール名は空にできません。",
        "cmd_scope_rule": "ルール「{name}」",
        "cmd_scope_selected": "選択した{n}件のルール",
        "sched_on": "自動実行: ON",
        "sched_off": "自動実行: OFF",
        "btn_app_settings": "設定 / 情報",
        "nl_label": "自然言語ルール作成:",
        "nl_placeholder": "例: Downloads の 7日以上前の dmg ファイルをゴミ箱へ移動",
        "nl_mode_local": "ローカル解析 (即時)",
        "nl_mode_llm": "LLM 生成 (ハーネス)",
        "btn_nl_go": "ルール生成",
        "rules_count": "ルール ({n})",
        "btn_new_rule": "+ 新規ルール",
        "btn_on_off": "ON/OFF",
        "btn_duplicate": "複製",
        "btn_delete": "削除",
        "tab_form": "ルール編集",
        "tab_raw": "YAML 全体",
        "tab_manual": "マニュアル",
        "console_title": "実行コンソール",
        "btn_clear_console": "クリア",
        "chk_enabled": "ルールを有効化 (enabled)",
        "chk_subfolders": "サブフォルダを含む (subfolders)",
        "lbl_rule_name": "ルール名:",
        "lbl_tags": "タグ (カンマ区切り):",
        "lbl_targets": "対象タイプ:",
        "lbl_filter_mode": "フィルター結合:",
        "lbl_locations": "監視フォルダ (locations・1行に1つ)",
        "btn_add_folder": "+ フォルダ選択…",
        "lbl_filters": "フィルター (filters YAML)",
        "lbl_actions": "アクション (actions YAML)",
        "lbl_raw_yaml": "config.yaml 全体ソース",
        "btn_apply_raw": "YAML を反映",
        "lbl_recipes": "サンプルルールをすぐ追加:",
        "settings_title": "アプリ設定とバージョン情報",
        "settings_lang": "表示言語:",
        "settings_lang_note": "※ 英語および日本語の翻訳は Gemini Neon により作成されました。",
        "settings_version": "現在のバージョン:",
        "settings_repo": "GitHub リポジトリ:",
        "settings_upstream": "連携元の本体プロジェクト:",
        "settings_engine": "エンジン / 実行ファイルのパス",
        "settings_engine_status": "現在のエンジン:",
        "settings_engine_active": "現在のパス:",
        "settings_engine_path": "カスタムパス:",
        "settings_engine_browse": "参照…",
        "settings_engine_save": "パスを保存",
        "settings_engine_reset": "同梱の既定値に戻す",
        "settings_engine_note": (
            "空欄の場合は Homebrew が libexec にインストールした同梱エンジンを使用します。"
            "pipx/uv 等で管理している organize がある場合は実行ファイルの絶対パスを指定してください。"
        ),
        "settings_attribution": "Powered by tfeldmann/organize (MIT License)",
        "settings_versions": "Organize GUI v{gui} · organize エンジン v{engine}",
        "settings_versions_no_engine": "Organize GUI v{gui} · organize エンジンなし",
        "engine_source_custom": "カスタム",
        "engine_source_bundled": "同梱",
        "engine_source_path": "システム PATH",
        "engine_status": "{source} (organize v{version})",
        "engine_status_missing": "エンジンが見つかりません",
        "engine_err_not_found": "ファイルがありません: {path}",
        "engine_err_not_executable": "実行権限がないか実行できません: {path}",
        "engine_err_timeout": "`--version` がタイムアウトしました: {path}",
        "engine_err_run_failed": "`--version` の実行に失敗しました: {path}\n{detail}",
        "engine_err_bad_output": "バージョン文字列を確認できません: {path}\n{detail}",
        "engine_validation_title": "organize エンジンの確認に失敗しました",
        "engine_saved_title": "エンジンパスを保存しました",
        "engine_saved_body": "{path}\n(organize v{version}) エンジンを使用します。",
        "engine_reset_title": "同梱エンジンに戻しました",
        "engine_reset_body": "カスタムパスを削除し、同梱の既定エンジンに戻しました。",
        "engine_startup_fallback": (
            "保存されたカスタムエンジンを使用できないため、同梱/PATH のエンジンに切り替えました。\n\n{err}"
        ),
        "engine_startup_missing": (
            "`organize` エンジンが見つかりません。\n"
            "設定 / 情報 → エンジン / 実行ファイルのパスで指定してください。\n\n{err}"
        ),
        "engine_launchd_resynced": "自動実行スケジュールを新しいエンジンパスに更新しました。",
        "engine_launchd_resync_failed": "自動実行スケジュールの更新に失敗しました: {err}",
        "settings_donate": "作者への支援（寄付）:",
        "settings_privacy": (
            "• 基本機能（編集・ローカル解析・実行・launchd）は完全にオフラインで動作し、\n"
            "  個人情報の収集や外部送信は一切行いません。\n"
            "• LLM 機能を利用する際のプライバシーやデータ取り扱いは利用者と選択した\n"
            "  LLM サーバー提供者との間の問題であり、本アプリは一切関与しません。"
        ),
        "btn_open_repo": "GitHub リポジトリを開く",
        "btn_open_upstream": "tfeldmann/organize を開く",
        "btn_open_donate": "スポンサーページを開く（GitHub Sponsors）",
        "btn_close": "閉じる",
        "btn_apply": "適用",
        "btn_cancel": "キャンセル",
        "btn_save_plain": "保存",
        "lang_applied": "表示言語を変更しました。",
        "llm_title": "LLM プロバイダーとエンドポイント設定",
        "llm_provider": "プロバイダー:",
        "llm_model": "モデル (選択または直接入力):",
        "llm_endpoint": "エンドポイント (Base URL):",
        "llm_api_key": "API キー:",
        "llm_show": "表示",
        "llm_reset_url": "デフォルト URL に戻す",
        "sched_title": "自動実行スケジュール (macOS launchd)",
        "sched_status_on": "状態: 有効 (launchd 登録済み — アプリ終了中もバックグラウンド実行)",
        "sched_status_off": "状態: 無効",
        "sched_mode_frame": "実行方式",
        "sched_mode_interval": "定期実行 (N分ごと)",
        "sched_mode_daily": "毎日指定時刻",
        "sched_mode_weekly": "毎週指定曜日・時刻",
        "sched_mode_watch": "フォルダ監視 (WatchPaths — ファイル追加時に即時実行)",
        "sched_interval": "間隔(分):",
        "sched_time": "時刻(時:分):",
        "sched_weekday": "曜日:",
        "sched_watch_lbl": "監視フォルダ (WatchPaths 用・1行に1つ):",
        "sched_fill_rules": "現在のルールから取得",
        "sched_run_at_load": "ログイン時に1回実行 (RunAtLoad)",
        "sched_view_logs": "実行ログを見る",
        "sched_disable": "自動実行をオフ",
        "sched_enable": "適用 (オン)",
        "console_ready": (
            "準備完了。左のリストからルールを選んで編集し、上部の「シミュレーション」ボタンで安全にテストしてください。\n"
            "初めての方は右の「マニュアル」タブでガイドとワンクリックのサンプルルールを確認できます。"
        ),
        "err_generic_title": "エラー",
        "err_config_title": "設定ファイルのエラー",
        "err_config_body": "設定ファイルの読み込みに失敗したため、新しい初期設定で続行します。\nファイル: {path}\nエラー: {err}\n\n保存時に既存ファイルは config.yaml.bak へバックアップされてから上書きされます。",
        "err_yaml_form": "YAML 構文エラー: {err}",
        "err_yaml_title": "入力エラー",
        "raw_applied": "YAML 全体をルール一覧に反映しました。",
        "raw_applied_title": "YAML 反映完了",
        "err_raw_title": "YAML エラー",
        "dlg_pick_folder": "監視フォルダを選択",
        "recipe_added": "サンプルルールを追加しました: {name}\nまず「シミュレーション」で結果を確認してください。",
        "recipe_added_title": "サンプルルール追加済み",
        "recipe_dmg_label": "7日以上前の DMG を削除",
        "recipe_dmg_name": "ダウンロードから7日以上経った DMG をゴミ箱へ",
        "recipe_screenshots_label": "デスクトップのスクショ整理",
        "recipe_screenshots_name": "デスクトップのスクリーンショットをフォルダへ移動",
        "recipe_archives_label": "30日以上前の圧縮ファイル整理",
        "recipe_archives_name": "ダウンロードの30日以上前の圧縮ファイルをゴミ箱へ",
        "danger_marker_hint": "⚠ = 危険なルール: 実行・保存時に3段階の警告が表示されます",
        "confirm_del_title": "ルール削除",
        "confirm_del_body": "ルール「{name}」を削除しますか?",
        "confirm_del_multi_body": "選択した{n}件のルールを削除しますか?\n{rules}",
        "confirm_discard_title": "未保存の変更",
        "confirm_discard_body": "未保存の変更を破棄して別のファイルを開きますか?",
        "dlg_open_config": "organize config.yaml を開く",
        "loaded": "読み込みました: {path}",
        "loaded_title": "ファイルを開きました",
        "err_open_title": "ファイルを開けませんでした",
        "dlg_save_as": "config.yaml を別名で保存…",
        "saved": "保存しました: {path}",
        "saved_backup": "バックアップを作成しました: {path}",
        "saved_title": "保存完了",
        "err_save_title": "保存に失敗しました",
        "confirm_run_title": "実行の確認",
        "confirm_run_body": "実際に `organize run` を実行しますか?\nルールに従ってファイルの移動やゴミ箱への移動が行われることがあります。",
        "confirm_run_selected_title": "選択ルールの実行",
        "confirm_run_rule_body": "ルール「{name}」のみ実行しますか?\nルールに従ってファイルが移動またはゴミ箱へ移動することがあります。",
        "confirm_run_selected_body": "選択した{n}件のルールのみ実行しますか?\n{rules}\n\nルールに従ってファイルが移動またはゴミ箱へ移動することがあります。",
        "confirm_run_unsaved_note": "保存していない編集内容を基準に実行されます。",
        "danger_title": "誤操作警告 — 元に戻せない操作",
        "danger_body": "⚠️ この{context}は、元に戻せないファイル損失や破滅的な結果を引き起こす可能性があります。\n\n{details}\n\n続行するには警告を3回すべて確認する必要があります。({step}/3)\nキャンセルすると何も変更されません。",
        "danger_context_create": "ルール作成",
        "danger_context_run": "ルール実行",
        "danger_context_schedule": "自動実行（ルーティン）登録",
        "danger_context_custom": "ユーザー定義ハーネスの使用",
        "danger_permanent_heading": "恒久的な損失の危険:",
        "danger_other_heading": "破滅的な結果の危険:",
        "danger_reason_delete": "'delete' アクションはゴミ箱を経由せず即座に完全削除します。",
        "danger_reason_shell": "'shell' アクションは任意のコマンドを実行し、ファイルを完全削除・上書きする可能性があります。",
        "danger_reason_python_action": "'python' アクションは任意のコードを実行し、ファイルを完全削除・上書きする可能性があります。",
        "danger_reason_python_filter": "'python' フィルタは任意のコードを実行し、ファイルを完全削除・上書きする可能性があります。",
        "danger_reason_unsafe_template": "テンプレート(波括弧)内のメソッド呼び出しやコードブロックは、シミュレーション中でもファイルを完全削除・変更する可能性があります。",
        "danger_reason_write": "'write' アクションは既存ファイルの内容を上書き・変更する可能性があります。",
        "danger_reason_overwrite_conflict": "'on_conflict: overwrite' は移動先の既存ファイルを完全削除してから上書きします。",
        "danger_reason_link_creation": "シンボリックリンク/ハードリンク作成は別パスのファイルに影響する可能性があります。",
        "danger_reason_unfiltered_operation": "対象を絞り込むフィルタがない（または全体一致フィルタのみ）ため、フォルダ内の全項目が削除・移動・改名・リンクされる可能性があります。",
        "danger_reason_dangerous_location": "対象パスがホーム全体・システム・機密フォルダ・ボリュームルート・パス逸脱を含みます。",
        "danger_reason_dangerous_destination": "移動/コピー/リンク先がシステム・機密フォルダ・ボリュームルート・安全でないプレースホルダーを含みます。",
        "danger_reason_integrity_unverified": "標準ハーネスの整合性検証に失敗したため危険度を確認できません。安全のため破滅的な結果の危険とみなします。",
        "danger_reason_custom_harness": "ユーザー定義ハーネスは信頼するローカル Python コードをそのまま実行します。標準の安全ポリシー・整合性検証を回避でき、ファイル損失を含む任意の動作が可能です。",
        "danger_cancelled": "警告をキャンセルしたため操作は実行されませんでした。",
        "approved_tag": "[許可済み]",
        "harness_section": "ルール生成ハーネス（外部依存）",
        "harness_builtin_radio": "標準ハーネス（整合性検証あり）",
        "harness_custom_radio": "ユーザー定義ハーネス",
        "harness_path_label": "ハーネスファイル:",
        "harness_browse": "検索…",
        "harness_create": "作成",
        "harness_note_builtin": "標準ハーネスは外部の organize-harness パッケージで、使用前に SHA-256 整合性を検証します。",
        "harness_note_custom": "自分で書いた Python ファイルを実行します。保存・生成に使用する際は 3 回の誤操作警告の後に実行され、整合性検証の対象外です。信頼できるコードのみ選択してください。",
        "harness_status_builtin": "標準ハーネス {version} — 整合性確認済み",
        "harness_status_custom": "ユーザー定義ハーネス: {path}",
        "harness_status_error": "ハーネスエラー: {err}",
        "harness_custom_no_path": "ハーネスファイルを選択するか「作成」で新しいテンプレートを作成してください。",
        "harness_status_custom_missing": "ハーネスファイルがありません: {path}",
        "harness_error_title": "ハーネスエラー",
        "cmd_running": "実行中…",
        "cmd_running_title": "organize {action} 実行中",
        "status_ok": "成功",
        "status_err": "エラー (code={code})",
        "nl_need_title": "入力が必要です",
        "nl_need_body": "自然言語で作成したいルールを入力してください。\n例: Downloads の 7日以上前の dmg ファイルを削除",
        "nl_local_running": "ローカル解析でルールを生成中…",
        "nl_running_title": "自然言語からルールを生成中",
        "nl_llm_running": "LLM({provider}/{model}) でルールを生成し、organize v3 構文ハーネスで検証中…",
        "err_local_title": "ローカル解析エラー",
        "err_llm_title": "LLM ルール生成エラー",
        "nl_harness_warnings": "[ハーネス自動修正 / 警告]",
        "nl_check_first": "上部の「シミュレーション」ボタンで先に結果を確認してください。",
        "nl_done_title": "ルール生成完了",
        "llm_hint_nokey": "ローカル/カスタムサーバーは API キーなしで動作します。",
        "llm_hint_env": "空欄の場合は環境変数 {env} を自動的に使用します。",
        "err_sched_nums_title": "入力エラー",
        "err_sched_nums": "間隔・時・分は数値で入力してください。",
        "confirm_quit_title": "保存の確認",
        "confirm_quit_body": "未保存の変更があります。保存して終了しますか?",
        "btn_stop": "■ 停止",
        "cmd_stopping": "停止しています…（organize プロセスを終了します）",
        "cmd_err_engine_not_found": "`organize` CLI が見つかりません。\nHomebrew でインストールした場合は `brew reinstall organize-gui` で同梱エンジンを復旧するか、\n設定 / 情報 → エンジン / 実行ファイルパス で指定してください。\nインストール例: uv tool install organize-tool  または  pip install organize-tool",
        "cmd_err_timeout": "構文チェックが制限時間を超えたため中断しました。",
        "cmd_err_cancelled": "ユーザーが停止しました。停止前に処理済みのファイルは上の出力で確認してください。",
        "status_cancelled": "停止",
        "sched_res_installed": "macOS launchd 自動実行を登録しました。\nファイル: {plist}\nログ: {log}",
        "sched_res_engine_not_found": "`organize` CLI が見つからないため自動実行を登録できませんでした。\n設定 / 情報 → エンジン / 実行ファイルパス を確認してください。",
        "sched_res_bootstrap_failed": "plist は作成されましたが launchctl への登録に失敗しました: {err}\nファイル: {plist}",
        "sched_res_uninstalled": "macOS launchd 自動実行を解除しました。",
        "sched_log_stdout": "標準出力 (organize-gui-schedule.log)",
        "sched_log_stderr": "エラー出力 (organize-gui-schedule.err.log)",
        "sched_log_omitted": "...(省略)...",
        "sched_log_empty": "自動実行のログはまだ記録されていません。",
        "danger_schedule_note": "⏰ 自動実行 (launchd) がオンです。保存すると、このルールは次の予定時刻に確認なしで実行されます。",
        "quit_invalid_form_title": "反映できない編集",
        "quit_running_title": "organize 実行中",
        "quit_running_body": "organize はまだ実行中です。\n\n停止して終了しますか? 停止前に処理されたファイルはそのまま残ります。",
        "quit_invalid_form_body": "フォームのフィルター/アクションに不正な YAML があるため保存できません。\n\nこの編集を破棄して終了しますか?",
        "err_filters_list": "filters は YAML リスト(- …)形式である必要があります。",
        "err_actions_list": "actions は YAML リスト(- …)形式である必要があります。",
        "err_rules_list": "最上位に 'rules' リストが必要です。",
        "list_empty_hint": "ルールがありません — 「+ 新規ルール」で始めましょう",
        "confirm_sched_off_body": "launchd 自動実行を解除しますか?\n解除するとファイルは自動整理されません。",
    },
}

MANUAL_TEXT: dict[str, str] = {
    "ko": """# Organize GUI 한글 사용 매뉴얼 — organize v3 기준

## 1. 기본 사용 순서
  ① 왼쪽 상단 **[+ 새 규칙]** 버튼으로 규칙을 추가하거나, 상단의 **[예제 규칙 바로 추가]** 버튼을 누릅니다.
  ② **[규칙 편집기]** 탭에서 감시 폴더(locations), 필터(filters), 액션(actions)을 설정합니다.
  ③ 상단 **[시뮬레이션]** 버튼을 눌러 실제 파일이 어떻게 처리될지 안전하게 먼저 확인합니다.
     (시뮬레이션은 파일을 실제로 옮기거나 지우지 않습니다.)
  ④ 결과가 의도한 대로 맞으면 **[실제 실행]** 버튼을 눌러 적용합니다.
  ⑤ 저장(⌘S) 시 기존 config.yaml은 같은 폴더에 config.yaml.bak으로 자동 백업됩니다.
  ⑥ 규칙 목록에서 클릭·⌘클릭·Shift+클릭으로 여러 규칙을 선택할 수 있습니다.
     - 선택된 규칙이 있으면 **[시뮬레이션]**/**[실제 실행]** 버튼이 **'선택된 N개의 …'**로 바뀌며
       선택한 규칙만 검사·시뮬레이션·실행합니다. (config.yaml은 저장하지 않고 현재 편집 스냅샷 사용)
     - 선택 해제: 목록 빈 영역 클릭 또는 Esc. 선택이 없으면 '전체 …'로 모든 규칙을 실행합니다.
     - 규칙 우클릭: 이 규칙만 검사/시뮬레이션/실행, 이름 변경, 복제, 활성/비활성, 위/아래 이동, 삭제.

## 2. 대표 예제: 다운받은 지 7일 지난 .dmg 파일 제거
  - 감시 폴더(locations): ~/Downloads
  - 필터 모드(filter_mode): all
  - 필터(filters):
      - extension: dmg
      - lastmodified:
          days: 7
          mode: older
  - 액션(actions):
      - trash          # 휴지통으로 이동 (안전, 추천)

## 3. 자주 쓰는 필터 (filters)
  - extension: pdf              # 단일 확장자 또는 [pdf, dmg, zip]
  - name: {startswith: Screenshot}
  - lastmodified / created: {days: 7, mode: older}
  - size: "> 100MB"
  - filecontent: '정규식'       # PDF/DOCX/TXT 내용 추출
  - duplicate / empty

## 4. 자주 쓰는 액션 (actions)
  - move / copy: {dest: ~/Downloads/Sorted/, on_conflict: rename_new}
  - rename: "{path.stem}_backup{path.suffix}"
  - trash (휴지통) / delete (영구 삭제, 주의)
  - macos_tags: ["정리됨"] / echo

## 5. 오프라인·개인정보 안내
  - 기본 기능은 100% 오프라인으로 동작하며 어떠한 데이터도 수집·전송하지 않습니다.
  - LLM 생성 기능 사용 시 프롬프트 전송 및 개인정보 처리는 사용자와 선택한 LLM 제공자 간의 책임입니다.

## 6. LLM 규칙 생성과 파일 유형 분류 (선택)
  - 자연어 규칙 생성에서 LLM 모드를 선택하면, 하네스가 organize v3 문법을 검증·보정합니다.
  - "문서 정리", "스프레드시트 정리", "발표자료 정리"처럼 요청하면 확장자 필터를 해당 카테고리의 확장자 목록으로 만듭니다. 문서에는 PDF·Office 외에 한국 한컴(hwp/hwpx/hwt/hml/gul), 일본 Ichitaro(jtd/jtt), 중국 WPS(wps/wpt)·OFD/CAJ/CEB, iWork(pages/numbers/key), OpenDocument(odt/ods/odp), WordPerfect(wpd), AbiWord(abw), StarOffice(sxw/sxc/sxi), XPS(xps/oxps) 등 각국의 비주류 문서도 포함됩니다.
  - CSV는 스프레드시트+데이터, JSON·YAML은 데이터+설정, HTML은 웹+코드처럼 여러 카테고리에 걸칠 수 있습니다. TOML=설정, BLEND=3D, PPTX=프레젠테이션, XCF=디자인, XLSX=스프레드시트로 분류합니다.

## 7. 자동 생성 안전 정책 (부정 사용·사보타주 대비)
  - LLM과 로컬 파서가 만든 규칙은 편집기에 추가되기 전에 아래 정책을 강제로 통과합니다. 수동 편집/YAML 작성 규칙에는 이 정책을 강제하지 않습니다(별도 팻핑거 3회 경고는 8장 참고).
  - 금지 액션: shell, python, write, symlink, hardlink, 영구 delete. 자동 생성 규칙의 삭제는 휴지통(trash)만 허용됩니다.
  - 금지 필터: python (임의 코드 실행).
  - 대상 경로: 사용자 홈 아래 콘텐츠 폴더(~/Downloads, ~/Desktop, ~/Documents, ~/Pictures, ~/Music, ~/Movies, ~/Public 및 하위 폴더)와 /Volumes/<드라이브>/<하위 폴더>만 허용. /, ~, ~/Library, ~/Applications, ~/.ssh, ~/.config, ~/.aws, 시스템 폴더, 사용자/볼륨 루트, .. 경로 이탈, 첫 폴더의 와일드카드/플레이스홀더는 거부됩니다. 이동/복사 대상의 파일 내용 기반 플레이스홀더({filecontent...}, {regex...}, {exif...} 등)도 거부됩니다.
  - trash/rename처럼 파일을 삭제·이름 변경하는 규칙에는 실질적인 필터(확장자, 구체적 이름, 0보다 큰 기간/크기, mimetype, duplicate, empty 등)가 최소 1개 필요합니다. name "*" / regex ".*" / not 전용 / filter_mode "none" / hash / 빈 태그 / 1년을 넘는 newer 기간 / 상한만 있는 size 등은 전체 매칭으로 간주해 거부합니다.
  - 위반 시 LLM은 오류를 피드백받아 1회 자동 수정하며, 그래도 위반이면 규칙을 만들지 않고 오류를 표시합니다. LLM이 refusal로 거부하면 사유를 바로 보여 줍니다. 고급 액션·영구 삭제·시스템 경로는 수동 편집이나 YAML 탭에서 직접 작성하세요.

## 8. 팻핑거 가드 — 되돌릴 수 없는 작업 **3회 경고**와 **허가 됨**
  - **대상**: 영구 손실(`delete`, `shell`/`python` 액션·필터, `write`, `on_conflict: overwrite`, 파일 내용 기반 대상 경로 등) 또는 파멸적 결과(필터 없음·전체 매칭 상태의 `trash`·`move`·`copy`·`rename`·링크, 홈 전체·시스템·민감 폴더·볼륨 루트·경로 이탈 대상, `symlink`/`hardlink` 생성). `trash`는 복구 가능하므로 필터가 있으면 경고하지 않습니다.
  - **생성 시 마다 무조건 3회**: 원문 YAML 적용, 액션·필터 프리셋 삽입, 레시피 추가, 규칙 복제, LLM·로컬 생성 결과 적용, 폼에서 저장하는 모든 위험 규칙(이미 불러온 규칙 포함)에 대해 기본값 `아니오`인 확인창을 3회 연속 표시합니다. 하나라도 취소하면 적용·저장하지 않습니다.
  - **실행 시 3회 → `[허가 됨]` 태그**: 전체·선택·우클릭 실제 실행에서 위험 규칙이면 3회 확인 후 실행하며, 그 규칙에 **`[허가 됨]` 태그**를 붙입니다(규칙 목록에 표시, `~/.config/organize-gui/approved_rules.json`에 규칙 내용 해시로 저장). **허가 된 규칙**은 이후 생성·실행·루틴 등록에서 팻핑거 3회 경고를 건너뜁니다(일반 실행 확인 1회는 유지). 규칙 내용을 조금이라도 고치면 해시가 달라져 허가가 풀리고 다시 3회 경고합니다.
  - **시뮬레이션·루틴**: `python` 필터나 `run_in_simulation` 코드가 있는 시뮬레이션만 3회 경고하며, 일반 `delete` 시뮬레이션은 경고하지 않습니다. 자동 실행(루틴) 등록은 활성 위험 규칙마다 3회 경고하고, 루틴 등록만으로는 허가되지 않습니다.

## 9. 외부 하네스 의존성과 사용자 정의 하네스
  - **제작자 제공 하네스(기본)**: 규칙 생성 하네스는 앱 저장소 내부가 아니라 **별도 GitHub 저장소** [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness)의 패키지(`v1.0.1` 태그 고정)로 **완전히 분리**되어 있으며, 앱은 고정 SHA-256 매니페스트(`organize_gui/harness_manifest.json`)와 일치할 때만 이를 호출합니다. 불일치 시 자동 생성은 거부되고 팻핑거 가드는 안전하게 파멸적 위험으로 간주합니다.
  - **선택 UI**: LLM 설정 창의 **규칙 생성 하네스**에서 `제작자 제공 하네스` 또는 `사용자 정의 하네스` 라디오 버튼을 고릅니다. **제작자 제공 하네스**를 고르면 사용자 정의 하네스 영역(경로·찾기·생성·안내)은 **취소선 + 회색 글씨로 비활성화**되며, 기본 하네스만 호출됩니다.
  - **사용자 정의 하네스**: `찾기…`로 Finder에서 Python 하네스 파일을 고르거나, `생성`을 눌러 OrGui 설정 영역(`~/.config/organize-gui/harnesses/`)에 템플릿 파일을 만들고 경로를 지정합니다. 이 파일은 신뢰하는 로컬 Python 코드로 그대로 실행되며 무결성 검증 대상이 아닙니다.
  - **사용자 정의 하네스에도 팻핑거 가드**: 사용자 정의 하네스를 **저장할 때**와 이를 사용해 규칙을 **생성할 때마다** 기본값 `아니오`인 3회 경고가 먼저 표시되며, 취소하면 저장·생성하지 않습니다. 하네스를 바꿔도 규칙 위험 평가와 팻핑거 가드는 검증된 제작자 제공 하네스 기준으로 계속 동작합니다.""",
    "en": """# Organize GUI User Manual — organize v3
> (English translation created with Gemini Neon)

## 1. Quick Workflow
  1) Click **[+ New Rule]** on the left or pick a sample rule above.
  2) Configure watched folders (locations), filters, and actions in **[Rule Editor]**.
  3) Always click **[Simulate]** first to preview changes safely without touching files.
  4) Click **[Run]** when the simulation output matches your expectations.
  5) Saving (⌘S) automatically creates a config.yaml.bak backup in the same folder.
  6) Multi-select rules with click / ⌘-click / Shift-click in the rule list.
     - With a selection, **[Simulate]**/**[Run]** read **"N Selected"** and test only those rules via
       an in-memory snapshot (config.yaml is not saved).
     - Clear the selection by clicking empty list space or pressing Esc; **"All"** runs every rule.
     - Right-click a rule: check/simulate/run only that rule, rename, duplicate, enable/disable,
       move up/down, or delete.

## 2. Example: Trash .dmg files older than 7 days in Downloads
  - locations: ~/Downloads
  - filter_mode: all
  - filters:
      - extension: dmg
      - lastmodified:
          days: 7
          mode: older
  - actions:
      - trash          # Moves to macOS Trash (recommended)

## 3. Common Filters
  - extension: pdf  (or [pdf, dmg, zip])
  - name: {startswith: Screenshot}
  - lastmodified / created: {days: 7, mode: older}
  - size: "> 100MB"
  - filecontent: 'regex'   # Extract text from PDF/DOCX/TXT
  - duplicate / empty

## 4. Common Actions
  - move / copy: {dest: ~/Downloads/Sorted/, on_conflict: rename_new}
  - rename: "{path.stem}_backup{path.suffix}"
  - trash / delete (permanent — use with caution)
  - macos_tags: ["Organized"] / echo

## 5. Offline & Privacy
  - All core features operate 100% offline with zero telemetry or data collection.
  - If you enable the optional LLM feature, data handling is solely between you and your chosen LLM provider.

## 6. LLM Rule Generation & File-Type Classification (optional)
  - Choosing LLM mode in natural-language rule generation makes the harness validate and repair organize v3 syntax.
  - Requests like "organize documents", "organize spreadsheets", or "organize slides" become extension filters containing that category's formats. Documents also include regional/non-mainstream formats: Korean Hancom (hwp/hwpx/hwt/hml/gul), Japanese Ichitaro (jtd/jtt), Chinese WPS (wps/wpt) and OFD/CAJ/CEB, iWork (pages/numbers/key), OpenDocument (odt/ods/odp), WordPerfect (wpd), AbiWord (abw), StarOffice (sxw/sxc/sxi), and XPS (xps/oxps).
  - Some formats belong to more than one category: CSV = spreadsheets + data; JSON/YAML = data + config; HTML = web + code. TOML = config; BLEND = 3D; PPTX = presentations; XCF = design; XLSX = spreadsheets.

## 7. Auto-Generation Safety Policy (abuse/sabotage resistance)
  - Rules made by the LLM or local parser must pass this policy before being added to the editor. Hand-written rules/raw YAML are not subject to this generation policy (see section 8 for the separate 3-step fat-finger warning).
  - Blocked actions: shell, python, write, symlink, hardlink, permanent delete. Auto-generated cleanup may only use trash.
  - Blocked filters: python (arbitrary code execution).
  - Allowed targets: content folders under your home (~/Downloads, ~/Desktop, ~/Documents, ~/Pictures, ~/Music, ~/Movies, ~/Public and subfolders) and /Volumes/<drive>/<subfolder>. Rejected: /, ~, ~/Library, ~/Applications, ~/.ssh, ~/.config, ~/.aws, system folders, user/volume roots, .. traversal, wildcard/placeholder first folder names, and content-derived destination placeholders ({filecontent...}, {regex...}, {exif...}, etc.).
  - trash/rename rules need at least one genuinely narrowing filter (extension, concrete name, time window/search older than N, size lower bound above zero, mimetype, duplicate, empty, etc.). name "*", regex ".*", only not, filter_mode "none", hash, empty tags, a newer window over 1 year, or upper-bound-only size do not count.
  - On violation the LLM gets error feedback and one automatic repair try; if still invalid no rule is added and an error is shown. An LLM refusal shows its reason immediately. Use manual editing/raw YAML for advanced actions, permanent deletion, or system paths.

## 8. Fat-finger guard — **3 warnings** for irreversible actions and **Approved** rules
  - **Targets**: permanent loss (`delete`, `shell`/`python` actions or filters, `write`, `on_conflict: overwrite`, content-derived destination paths) or catastrophic results (unfiltered/match-all `trash`/`move`/`copy`/`rename`/links, whole-home/system/sensitive-folder/volume-root/traversal targets, `symlink`/`hardlink` creation). `trash` is recoverable, so a filtered trash rule is not warned.
  - **Creation ALWAYS warns 3 times**: raw YAML apply, action/filter preset insert, recipe add, duplicate, applying LLM/local generation results, and saving any dangerous rule from the form (including freshly loaded rules) show three consecutive `No`-default confirmations. Cancelling any one aborts the apply/save.
  - **Run: 3 warnings → `[Approved]` tag**: when a dangerous rule is actually run (all, selected, or right-click), three confirmations are required and the rule then receives the **`[Approved]` tag** in the rule list (persisted by rule-content hash in `~/.config/organize-gui/approved_rules.json`). **Approved rules** skip the 3-step fat-finger warning for later creation/run/schedule checks (the normal single run confirmation remains). Any content edit changes the hash, revokes approval, and restores the 3 warnings.
  - **Simulation / routines**: simulate warns only when a `python` filter or `run_in_simulation` code is present; a plain `delete` simulation does not warn. Auto-run (routine) registration warns 3 times per active dangerous rule; registering alone does not approve a rule.

## 9. External harness dependency and custom harness
  - **Creator-provided harness (default)**: the rule-generation harness lives in its own GitHub repository [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness) (pinned `v1.0.1` tag), not in the app repository, and is invoked only when the pinned SHA-256 manifest (`organize_gui/harness_manifest.json`) matches. On mismatch generation is refused and the fat-finger guard fails closed as catastrophic.
  - **Selection UI**: in LLM settings → **Rule-generation harness**, choose the `Creator-provided harness` or `Custom harness` radio button. Selecting **Creator-provided harness** disables the whole custom area (path, Find, Create, note) with **strikethrough + gray text**, and only the built-in harness is called.
  - **Custom harness**: use `Find…` to pick a Python harness file in Finder, or `Create` to generate a template under the OrGui config area (`~/.config/organize-gui/harnesses/`) and set its path. That file is executed as trusted local Python code and is not integrity-checked.
  - **Fat-finger guard applies to the custom harness too**: **saving** a custom harness and **each generation** that uses it show the 3-step No-default warning first; cancelling aborts the save/generation. Rule-risk assessment and the fat-finger guard always keep using the verified creator-provided harness even when a custom harness is selected.""",
    "ja": """# Organize GUI ユーザーマニュアル — organize v3 対応
> （日本語翻訳は Gemini Neon により作成されました）

## 1. 基本的な使い方
  ① 左上の **[+ 新規ルール]** または上のサンプルルール追加ボタンからルールを作成します。
  ② **[ルール編集]** タブで監視フォルダ (locations)、フィルター (filters)、アクション (actions) を設定します。
  ③ 必ず最初に **[シミュレーション]** を実行し、ファイルがどう処理されるか安全に確認してください。
  ④ 結果に問題がなければ **[実行]** を押して適用します。
  ⑤ 保存 (⌘S) 時に既存の config.yaml は config.yaml.bak として自動バックアップされます。
  ⑥ ルール一覧でクリック・⌘クリック・Shift+クリックによる複数選択ができます。
     - 選択がある場合、**[シミュレーション]**/**[実行]** ボタンは「選択したN件を…」に変わり、
       選択したルールのみを検査・シミュレーション・実行します（config.yaml は保存せず現在の編集内容を使用）。
     - 選択解除: 一覧の空き領域をクリック、または Esc。選択がない場合は「すべて…」で全ルールを実行します。
     - ルールを右クリック: このルールのみチェック/シミュレーション/実行、名前変更、複製、有効/無効、上下移動、削除。

## 2. 代表例: ダウンロードから7日以上経過した .dmg ファイルをゴミ箱へ移動
  - locations: ~/Downloads
  - filter_mode: all
  - filters:
      - extension: dmg
      - lastmodified:
          days: 7
          mode: older
  - actions:
      - trash          # macOS のゴミ箱へ移動（安全・推奨）

## 3. よく使うフィルター (filters)
  - extension: pdf （または [pdf, dmg, zip]）
  - name: {startswith: Screenshot}
  - lastmodified / created: {days: 7, mode: older}
  - size: "> 100MB"
  - filecontent: '正規表現'  # PDF/DOCX/TXT 本文の抽出
  - duplicate / empty

## 4. よく使うアクション (actions)
  - move / copy: {dest: ~/Downloads/Sorted/, on_conflict: rename_new}
  - rename: "{path.stem}_backup{path.suffix}"
  - trash（ゴミ箱） / delete（完全削除・注意）
  - macos_tags: ["整理済み"] / echo

## 5. オフライン動作とプライバシー
  - 基本機能は100%オフラインで動作し、個人情報の収集や外部送信は一切行いません。
  - LLM 機能を使用する場合のプライバシー管理は利用者と選択した LLM 提供者との間の責任となります。

## 6. LLM ルール生成とファイル種別分類（任意）
  - 自然言語ルール生成で LLM モードを選ぶと、ハーネスが organize v3 構文を検証・補正します。
  - 「文書を整理」「スプレッドシートを整理」「プレゼン資料を整理」のような依頼は、そのカテゴリの拡張子リストを `extension` フィルタにします。文書には PDF・Office 以外に、韓国ハンコム(hwp/hwpx/hwt/hml/gul)、日本 Ichitaro(jtd/jtt)、中国 WPS(wps/wpt)・OFD/CAJ/CEB、iWork(pages/numbers/key)、OpenDocument(odt/ods/odp)、WordPerfect(wpd)、AbiWord(abw)、StarOffice(sxw/sxc/sxi)、XPS(xps/oxps) など各国の非主流形式も含まれます。
  - CSV はスプレッドシート+データ、JSON・YAML はデータ+設定、HTML はウェブ+コードのように複数カテゴリにまたがります。TOML=設定、BLEND=3D、PPTX=プレゼンテーション、XCF=デザイン、XLSX=スプレッドシートです。

## 7. 自動生成セーフティポリシー（不正利用・サボタージュ対策）
  - LLM とローカル解析が作ったルールは、エディタに追加される前に下記ポリシーを強制検査されます。手動編集/YAML のルールにはこの自動生成ポリシーを強制しません（別途の 3 回の誤操作警告は 8 章参照）。
  - 禁止アクション: shell, python, write, symlink, hardlink, 永久 delete。自動生成ルールの削除はゴミ箱 (trash) のみ許可されます。
  - 禁止フィルタ: python（任意コード実行）。
  - 対象パス: ユーザーホーム配下のコンテンツフォルダ (~/Downloads, ~/Desktop, ~/Documents, ~/Pictures, ~/Music, ~/Movies, ~/Public とそのサブフォルダ) および /Volumes/<ドライブ>/<サブフォルダ> のみ許可。/, ~, ~/Library, ~/Applications, ~/.ssh, ~/.config, ~/.aws, システムフォルダ, ユーザー/ボリュームルート, .. による逸脱, 先頭フォルダのワイルドカード/プレースホルダーは拒否されます。移動/コピー先のファイル内容由来プレースホルダー ({filecontent...}, {regex...}, {exif...} など) も拒否されます。
  - trash/rename のようにファイルを削除・改名するルールには、実効的な絞り込みフィルタ（拡張子、具体的な名前、0 より大きい期間/サイズ、mimetype、duplicate、empty など）が最低 1 個必要です。name "*", regex ".*", not のみ, filter_mode "none", hash, 空のタグ, 1 年を超える newer 期間, 上限だけの size などは全体一致とみなし拒否します。
  - 違反時は LLM にエラーを返して 1 回自動修正し、それでも違反ならルールを作らずエラーを表示します。LLM が refusal で拒否した場合は理由をすぐ表示します。高度なアクション・永久削除・システムパスは手動編集または YAML タブで記述してください。

## 8. 誤操作ガード — 元に戻せない操作への **3 回警告**と **許可済み**
  - **対象**: 恒久的な損失（`delete`、`shell`/`python` アクション・フィルタ、`write`、`on_conflict: overwrite`、ファイル内容由来の移動先パスなど）または破滅的な結果（フィルタなし・全体一致の `trash`・`move`・`copy`・`rename`・リンク、ホーム全体・システム・機密フォルダ・ボリュームルート・パス逸脱先、`symlink`/`hardlink` 作成）。`trash` は復元可能なため、フィルタ付きなら警告しません。
  - **作成時は毎回必ず 3 回**: YAML 原文適用、アクション・フィルタのプリセット挿入、レシピ追加、複製、LLM・ローカル生成結果の適用、フォーム保存されるすべての危険ルール（読み込み済みも含む）で、既定値「いいえ」の確認を 3 回連続表示します。1 回でもキャンセルすると適用・保存しません。
  - **実行時に 3 回 → `[許可済み]` タグ**: 全体・選択・右クリック実行で危険ルールなら 3 回確認後に実行し、そのルールに **`[許可済み]` タグ**を付けます（ルール一覧に表示、`~/.config/organize-gui/approved_rules.json` に内容ハッシュで保存）。**許可済みルール**は以後の作成・実行・ルーティン登録で 3 回の誤操作警告を省略します（通常の実行確認 1 回は残る）。内容を少しでも編集するとハッシュが変わり許可が解除され、再び 3 回警告します。
  - **シミュレーション・ルーティン**: `python` フィルタや `run_in_simulation` コードがあるシミュレーションのみ 3 回警告し、通常の `delete` シミュレーションでは警告しません。自動実行（ルーティン）登録は有効な危険ルールごとに 3 回警告し、登録だけでは許可されません。

## 9. 外部ハーネス依存とユーザー定義ハーネス
  - **制作者提供ハーネス（既定）**: ルール生成ハーネスはアプリのリポジトリ内ではなく、**別の GitHub リポジトリ** [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness) のパッケージ（`v1.0.1` タグ固定）として完全に分離され、固定 SHA-256 マニフェスト（`organize_gui/harness_manifest.json`）と一致する場合のみ呼び出します。不一致時は自動生成を拒否し、誤操作ガードは安全のため破滅的危険とみなします。
  - **選択 UI**: LLM 設定の **ルール生成ハーネス** で `制作者提供ハーネス` または `ユーザー定義ハーネス` のラジオボタンを選びます。**制作者提供ハーネス** を選ぶと、ユーザー定義ハーネス領域（パス・検索・作成・案内）は **取り消し線 + グレー文字で無効化** され、標準ハーネスのみ呼び出されます。
  - **ユーザー定義ハーネス**: `検索…` で Finder から Python ハーネスファイルを選ぶか、`作成` で OrGui 設定領域（`~/.config/organize-gui/harnesses/`）にテンプレートを生成してパスを設定します。このファイルは信頼するローカル Python コードとしてそのまま実行され、整合性検証の対象外です。
  - **ユーザー定義ハーネスにも誤操作ガード**: ユーザー定義ハーネスを **保存するとき** と、それを使って **生成するたび** に、既定値「いいえ」の 3 回警告を先に表示し、キャンセルすると保存・生成しません。ハーネスを切り替えても、ルールの危険度評価と誤操作ガードは検証済みの制作者提供ハーネス基準で動作し続けます。""",
}


def tr(lang: str, key: str, **kwargs: object) -> str:
    table = TRANSLATIONS.get(lang, TRANSLATIONS["ko"])
    text = table.get(key, TRANSLATIONS["ko"].get(key, key))
    return text.format(**kwargs) if kwargs else text


#: Weekday names in launchd order (0 = Sunday .. 6 = Saturday).
WEEKDAY_NAMES: dict[str, tuple[str, ...]] = {
    "ko": ("일요일", "월요일", "화요일", "수요일", "목요일", "금요일", "토요일"),
    "en": ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"),
    "ja": ("日曜日", "月曜日", "火曜日", "水曜日", "木曜日", "金曜日", "土曜日"),
}


def weekday_names(lang: str) -> tuple[str, ...]:
    """Localized weekday names; index == launchd ``Weekday`` value."""
    return WEEKDAY_NAMES.get(lang, WEEKDAY_NAMES["ko"])


def get_manual(lang: str) -> str:
    return MANUAL_TEXT.get(lang, MANUAL_TEXT["ko"])


def load_language(path: Path = UI_SETTINGS_PATH) -> str:
    if not path.exists():
        return "ko"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        lang = str(raw.get("language", "ko"))
        return lang if lang in TRANSLATIONS else "ko"
    except Exception:
        return "ko"


def save_language(lang: str, path: Path = UI_SETTINGS_PATH) -> None:
    if lang not in TRANSLATIONS:
        lang = "ko"
    atomic_write_text(path, json.dumps({"language": lang}, ensure_ascii=False, indent=2))
