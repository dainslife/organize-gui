"""organize v3 syntax harness: system prompt, auto-migration, and strict validation."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any

import yaml

from organize_gui.config import find_organize_binary, run_organize_command

VALID_RULE_KEYS: set[str] = {
    "name",
    "enabled",
    "locations",
    "subfolders",
    "max_depth",
    "targets",
    "filter_mode",
    "tags",
    "filters",
    "actions",
    "system_files",
}

VALID_FILTERS: set[str] = {
    "created",
    "date_added",
    "date_lastused",
    "duplicate",
    "empty",
    "exif",
    "extension",
    "filecontent",
    "hash",
    "lastmodified",
    "macos_tags",
    "mimetype",
    "name",
    "not",
    "python",
    "regex",
    "size",
}

VALID_ACTIONS: set[str] = {
    "confirm",
    "copy",
    "delete",
    "echo",
    "hardlink",
    "macos_tags",
    "move",
    "python",
    "rename",
    "shell",
    "symlink",
    "trash",
    "write",
}

PARAMETERLESS_FILTERS: set[str] = {"duplicate", "empty"}
PARAMETERLESS_ACTIONS: set[str] = {"trash", "delete"}

#: Items that run arbitrary code when organize executes the rule. A rule that
#: came from an LLM (or a pasted snippet) must never carry these silently.
CODE_EXECUTING_ACTIONS: set[str] = {"shell", "python"}
CODE_EXECUTING_FILTERS: set[str] = {"python"}
#: Actions that remove files from where the user expects them.
DESTRUCTIVE_ACTIONS: set[str] = {"delete", "trash"}

DEPRECATED_FILTER_MAP: dict[str, str] = {
    "filename": "name",
    "filesize": "size",
}

ORGANIZE_V3_SYSTEM_PROMPT = """You are an expert rule generator for `tfeldmann/organize` v3 (macOS file automation tool).
Convert the user's natural language request into ONE valid `organize` v3 YAML rule object.

STRICT OUTPUT RULES:
1. Output ONLY valid YAML for a single rule mapping (no prose, no explanations, no markdown outside optional ```yaml fences).
2. Use ONLY `organize` v3 syntax:
   - Allowed top-level rule keys: name, enabled, locations, subfolders, max_depth, targets, filter_mode, tags, system_files, filters, actions.
   - `locations` MUST be a list of paths (e.g., `["~/Downloads"]`). NEVER use `folders` (v1 deprecated).
   - `targets` must be `files` or `dirs`. `filter_mode` must be `all`, `any`, or `none`.
3. Allowed filters ONLY:
   - extension (str or list, e.g. `dmg` or `[pdf, docx]`)
   - name (e.g. `{startswith: "Screenshot"}`, `{contains: "invoice"}`, `{endswith: "_old"}`) — NEVER use `filename`
   - lastmodified / created (e.g. `{days: 7, mode: older}` or `{hours: 24, mode: newer}`)
   - size (e.g. `"> 100MB"`, `"< 10KB"`) — NEVER use `filesize`
   - regex (regex string with optional named groups `(?P<name>...)`)
   - filecontent (regex string for PDF/DOCX/TXT text with optional named groups `(?P<vendor>...)`)
   - mimetype, exif, macos_tags, hash, python, not
   - Parameterless filters MUST be plain strings: `"duplicate"`, `"empty"`
4. Allowed actions ONLY:
   - move / copy (e.g. `{dest: "~/Documents/Sorted/", on_conflict: rename_new}`)
   - rename (template string, e.g. `"{created.strftime('%Y-%m-%d')}_{path.name}"`)
   - macos_tags (list of strings)
   - echo (string), shell (string), python (string), symlink, hardlink, write, confirm
   - Parameterless actions MUST be plain strings: `"trash"`, `"delete"`
   - Prefer `"trash"` over `"delete"` unless the user explicitly demands permanent deletion (영구 삭제 / 완전 삭제).
5. Placeholders:
   - Use `{path}`, `{path.name}`, `{path.stem}`, `{path.suffix}`, `{created.strftime('%Y-%m-%d')}`, `{now().strftime('%Y-%m-%d')}`, `{filecontent.group}`, `{regex.group}`.
   - NEVER use deprecated `{basedir}` or `{now}` (without parentheses).
"""


def extract_yaml_block(text: str) -> str:
    """Extract YAML content from raw text or fenced markdown code block."""
    cleaned = text.strip()
    match = re.search(r"```(?:ya?ml)?\s*\n(.*?)```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return cleaned


def _unwrap_single_rule(parsed: Any) -> dict[str, Any]:
    """Accept either a single rule dict, a 1-item list, or `{rules: [rule]}`."""
    if isinstance(parsed, dict):
        if "rules" in parsed and isinstance(parsed["rules"], list) and parsed["rules"]:
            first = parsed["rules"][0]
            if isinstance(first, dict):
                return dict(first)
        return dict(parsed)
    if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
        return dict(parsed[0])
    raise ValueError("생성된 YAML이 단일 규칙(mapping) 형식이 아닙니다.")


def sanitize_and_validate_rule(raw_yaml_or_dict: str | dict[str, Any]) -> tuple[dict[str, Any], list[str], list[str]]:
    """
    Validate and auto-repair an organize v3 rule.
    Returns (sanitized_rule, warnings, errors).
    """
    warnings: list[str] = []
    errors: list[str] = []

    if isinstance(raw_yaml_or_dict, str):
        yaml_text = extract_yaml_block(raw_yaml_or_dict)
        try:
            parsed = yaml.safe_load(yaml_text)
        except yaml.YAMLError as exc:
            return {}, warnings, [f"YAML 파싱 오류: {exc}"]
        try:
            rule = _unwrap_single_rule(parsed)
        except ValueError as exc:
            return {}, warnings, [str(exc)]
    elif isinstance(raw_yaml_or_dict, dict):
        rule = _unwrap_single_rule(raw_yaml_or_dict)
    else:
        return {}, warnings, ["규칙 입력은 YAML 문자열 또는 딕셔너리여야 합니다."]

    # Auto-migrate deprecated top-level key `folders` -> `locations`
    if "folders" in rule and "locations" not in rule:
        rule["locations"] = rule.pop("folders")
        warnings.append("v1 키 'folders'를 v3 'locations'로 자동 변환했습니다.")

    # Check unknown top-level keys
    for key in list(rule.keys()):
        if key not in VALID_RULE_KEYS:
            errors.append(f"지원하지 않는 규칙 키입니다: '{key}'")

    # Required / normalized fields
    rule.setdefault("name", "생성된 자동화 규칙")
    rule.setdefault("enabled", True)

    locs = rule.get("locations")
    if not locs:
        errors.append("'locations' (감시 폴더)가 비어 있습니다.")
    elif isinstance(locs, str):
        rule["locations"] = [locs]
    elif not isinstance(locs, list):
        errors.append("'locations'는 폴더 경로 리스트여야 합니다.")

    if "targets" in rule:
        targets = rule["targets"]
        if not isinstance(targets, str) or targets not in {"files", "dirs"}:
            errors.append(f"'targets'는 'files' 또는 'dirs'여야 합니다: {targets!r}")
    if "filter_mode" in rule:
        mode = rule["filter_mode"]
        if not isinstance(mode, str) or mode not in {"all", "any", "none"}:
            errors.append(f"'filter_mode'는 'all', 'any', 'none' 중 하나여야 합니다: {mode!r}")

    # Validate & sanitize filters
    raw_filters = rule.get("filters", [])
    if raw_filters is None:
        raw_filters = []
    if not isinstance(raw_filters, list):
        errors.append("'filters'는 리스트 형식이어야 합니다.")
        raw_filters = []

    clean_filters: list[Any] = []
    for item in raw_filters:
        if isinstance(item, str):
            name = DEPRECATED_FILTER_MAP.get(item, item)
            if name != item:
                warnings.append(f"구버전 필터 '{item}'을 '{name}'으로 자동 변환했습니다.")
            if name not in VALID_FILTERS:
                errors.append(f"알 수 없는 필터입니다: '{item}'")
            else:
                clean_filters.append(name)
        elif isinstance(item, dict) and len(item) == 1:
            key, val = next(iter(item.items()))
            mapped = DEPRECATED_FILTER_MAP.get(key, key)
            if mapped != key:
                warnings.append(f"구버전 필터 '{key}'을 '{mapped}'으로 자동 변환했습니다.")
            if mapped not in VALID_FILTERS:
                errors.append(f"알 수 없는 필터입니다: '{key}'")
                continue
            if mapped in PARAMETERLESS_FILTERS and val in (True, None, ""):
                clean_filters.append(mapped)
                warnings.append(f"인자 없는 필터 '{mapped}'를 문자열 형식으로 정규화했습니다.")
            else:
                clean_filters.append({mapped: val})
        else:
            errors.append(f"잘못된 필터 항목 형식입니다: {item!r}")
    rule["filters"] = clean_filters

    # Validate & sanitize actions
    raw_actions = rule.get("actions", [])
    if raw_actions is None or raw_actions == []:
        errors.append("'actions'가 최소 1개 이상 필요합니다.")
        raw_actions = []
    elif not isinstance(raw_actions, list):
        errors.append("'actions'는 리스트 형식이어야 합니다.")
        raw_actions = []

    clean_actions: list[Any] = []
    for item in raw_actions:
        if isinstance(item, str):
            if item not in VALID_ACTIONS:
                errors.append(f"알 수 없는 액션입니다: '{item}'")
            else:
                clean_actions.append(item)
        elif isinstance(item, dict) and len(item) == 1:
            key, val = next(iter(item.items()))
            if key not in VALID_ACTIONS:
                errors.append(f"알 수 없는 액션입니다: '{key}'")
                continue
            if key in PARAMETERLESS_ACTIONS and val in (True, None, ""):
                clean_actions.append(key)
                warnings.append(f"인자 없는 액션 '{key}'를 문자열 형식으로 정규화했습니다.")
            else:
                clean_actions.append({key: val})
        else:
            errors.append(f"잘못된 액션 항목 형식입니다: {item!r}")
    rule["actions"] = clean_actions

    warnings.extend(safety_warnings(rule))

    # Check deprecated placeholder usage
    rendered = yaml.safe_dump(rule, allow_unicode=True)
    if "{basedir}" in rendered:
        errors.append("구버전 플레이스홀더 '{basedir}'는 organize v3에서 제거되었습니다.")
    if re.search(r"\{now\}", rendered):
        warnings.append("'{now}'는 v3에서 '{now()}'로 사용해야 합니다.")

    return rule, warnings, errors


def _item_name(item: Any) -> str | None:
    if isinstance(item, str):
        return item
    if isinstance(item, dict) and len(item) == 1:
        return str(next(iter(item)))
    return None


def safety_warnings(rule: dict[str, Any]) -> list[str]:
    """Plain-language warnings for rules that run code or remove files.

    These are not errors (the user may want them), but the GUI shows harness
    warnings right after a rule is generated, before anything is saved or run.
    """
    out: list[str] = []
    actions = {_item_name(a) for a in rule.get("actions") or []} - {None}
    filters = [f for f in rule.get("filters") or [] if _item_name(f)]
    filter_names = {_item_name(f) for f in filters}

    for name in sorted(actions & CODE_EXECUTING_ACTIONS):
        out.append(
            f"⚠️ '{name}' 액션은 실행 시 임의의 명령/코드를 실행합니다. 내용을 직접 확인한 뒤에만 실행하세요."
        )
    for name in sorted(filter_names & CODE_EXECUTING_FILTERS):
        out.append(f"⚠️ '{name}' 필터는 매칭할 때 임의의 Python 코드를 실행합니다. 내용을 직접 확인하세요.")
    if "delete" in actions:
        out.append("⚠️ 'delete'는 휴지통을 거치지 않는 영구 삭제입니다. 되돌릴 수 없습니다.")
    if actions & DESTRUCTIVE_ACTIONS and not filters:
        out.append(
            "⚠️ 필터가 없어 대상 폴더의 모든 항목이 삭제/휴지통 대상이 됩니다. 먼저 시뮬레이션으로 확인하세요."
        )
    return out


def validate_with_organize_cli(rule: dict[str, Any]) -> str | None:
    """If `organize` CLI is installed, run `organize check` on a temp config. Returns error or None."""
    if not find_organize_binary():
        return None
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".yaml", prefix="organize-gui-harness-", delete=False, encoding="utf-8"
    ) as tmp:
        yaml.safe_dump({"rules": [rule]}, tmp, allow_unicode=True, sort_keys=False)
        tmp_path = Path(tmp.name)
    try:
        res = run_organize_command("check", tmp_path)
        return None if res.ok else res.combined_output
    finally:
        tmp_path.unlink(missing_ok=True)
