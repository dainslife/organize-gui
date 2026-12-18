"""Natural language rule parser (Cal366-style local parser + optional LLM with harness)."""

from __future__ import annotations

import json
import os
import re
import ssl
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from organize_gui import __version__
from organize_gui.i18n import REPO_URL
from organize_gui.config import migrated_config_path
from organize_gui.fsutil import atomic_write_text
from organize_gui.harness_runtime import (
    get_active_harness,
    validate_with_organize_cli,
)

SETTINGS_PATH = migrated_config_path("settings.json")
_OPENCODE_SESSION_ID = f"organize-gui-{uuid.uuid4().hex[:12]}"

PROVIDER_CATALOG: dict[str, dict[str, Any]] = {
    "gemini": {
        "label": "Google Gemini",
        "default_base_url": "https://generativelanguage.googleapis.com/v1beta",
        "models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
        "env_var": "GEMINI_API_KEY",
        "requires_key": True,
    },
    "openai": {
        "label": "OpenAI",
        "default_base_url": "https://api.openai.com/v1",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"],
        "env_var": "OPENAI_API_KEY",
        "requires_key": True,
    },
    "anthropic": {
        "label": "Anthropic Claude",
        "default_base_url": "https://api.anthropic.com/v1",
        "models": ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"],
        "env_var": "ANTHROPIC_API_KEY",
        "requires_key": True,
    },
    "grok": {
        "label": "xAI Grok",
        "default_base_url": "https://api.x.ai/v1",
        "models": ["grok-4.6", "grok-4.5", "grok-4.3"],
        "env_var": "XAI_API_KEY",
        "requires_key": True,
    },
    "openrouter": {
        "label": "OpenRouter",
        "default_base_url": "https://openrouter.ai/api/v1",
        "models": [
            "google/gemini-2.5-flash",
            "anthropic/claude-haiku-5.5",
            "openai/gpt-4o-mini",
            "meta-llama/llama-3.3-70b-instruct",
        ],
        "env_var": "OPENROUTER_API_KEY",
        "requires_key": True,
    },
    "opencode_go": {
        "label": "OpenCode Go",
        "default_base_url": "https://opencode.ai/inference/go",
        "models": [
            "deepseek-v4.1-flash",
            "glm-5.3-flash",
            "kimi-k2.6",
            "glm-5.1",
            "mimo-v2.5",
        ],
        "env_var": "OPENCODE_API_KEY",
        "requires_key": True,
    },
    "ollama": {
        "label": "Ollama (로컬)",
        "default_base_url": "http://localhost:11434/v1",
        "models": ["llama3.2", "qwen2.5:7b", "gemma3:4b", "mistral"],
        "env_var": "",
        "requires_key": False,
    },
    "openai_compat": {
        "label": "OpenAI 호환 커스텀 (LM Studio / vLLM / Groq 등)",
        "default_base_url": "http://localhost:1234/v1",
        "models": ["local-model"],
        "env_var": "OPENAI_API_KEY",
        "requires_key": False,
    },
}

#: Providers that speak the OpenAI ``/chat/completions`` wire format.
OPENAI_COMPATIBLE_PROVIDERS: frozenset[str] = frozenset(
    {"openai", "openrouter", "grok", "opencode_go", "ollama", "openai_compat"}
)

DEFAULT_MODELS: dict[str, str] = {
    key: meta["models"][0] for key, meta in PROVIDER_CATALOG.items()
}

#: Extensions the offline parser recognizes when written explicitly. The LLM
#: harness has the full category taxonomy in harness.py; this list stays
#: curated/safe because the local parser has no LLM to disambiguate English
#: words (e.g. "key", "pages", "log", "ai") from extensions. Only add entries
#: that are unambiguous next to the existing AMBIGUOUS_EXTENSION_WORDS guard.
KNOWN_EXTENSIONS: set[str] = {
    "dmg", "pkg", "zip", "tar", "gz", "tgz", "7z", "rar", "alz",
    "pdf", "docx", "doc", "xlsx", "xls", "pptx", "ppt", "hwp", "hwpx", "txt", "md", "csv", "tsv",
    "odt", "ods", "odp", "odg", "rtf", "ofd", "wps", "wpt", "jtd", "jtt", "caj",
    "json", "jsonl", "html", "htm", "toml", "yaml", "yml", "xml", "parquet", "sqlite",
    "png", "jpg", "jpeg", "gif", "webp", "heic", "svg", "psd", "raw", "xcf", "blend", "kra", "indd",
    "mp4", "mov", "mkv", "avi", "mp3", "wav", "m4a", "flac", "ogg", "opus", "webm",
    "crdownload", "download", "part",
}

#: Extensions that are also ordinary English words ("download folder",
#: "part of"). They only count when written with a dot
#: (".download", ".part") so a sentence never silently narrows a rule.
AMBIGUOUS_EXTENSION_WORDS: frozenset[str] = frozenset({"download", "part"})


@dataclass
class LLMSettings:
    provider: str = "gemini"
    api_key: str = ""
    model: str = "gemini-2.5-flash"
    base_url: str = ""

    def resolved_api_key(self) -> str:
        if self.api_key.strip():
            return self.api_key.strip()
        env_var = PROVIDER_CATALOG.get(self.provider, {}).get("env_var", "")
        return os.environ.get(env_var, "").strip() if env_var else ""

    def resolved_base_url(self) -> str:
        if self.base_url.strip():
            return self.base_url.strip().rstrip("/")
        return str(PROVIDER_CATALOG.get(self.provider, {}).get("default_base_url", "")).rstrip("/")

    def resolved_model(self) -> str:
        if self.model.strip():
            return self.model.strip()
        return DEFAULT_MODELS.get(self.provider, "gemini-2.5-flash")


@dataclass
class ParseResult:
    rule: dict[str, Any]
    source: str  # "local" | "llm"
    warnings: list[str] = field(default_factory=list)
    notes: str = ""


def load_llm_settings(path: Path = SETTINGS_PATH) -> LLMSettings:
    if not path.exists():
        return LLMSettings()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        provider = str(raw.get("provider", "gemini"))
        if provider not in PROVIDER_CATALOG:
            provider = "openai_compat"
        return LLMSettings(
            provider=provider,
            api_key=str(raw.get("api_key", "")),
            model=str(raw.get("model") or DEFAULT_MODELS.get(provider, "gemini-2.5-flash")),
            base_url=str(raw.get("base_url", "")),
        )
    except Exception:
        return LLMSettings()


def save_llm_settings(settings: LLMSettings, path: Path = SETTINGS_PATH) -> None:
    payload = {
        "provider": settings.provider,
        "api_key": settings.api_key.strip(),
        "model": settings.resolved_model(),
        "base_url": settings.base_url.strip(),
    }
    # The file holds an API key: create it 0o600 from the start.
    atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2), mode=0o600)


def _is_valid_abs_path(candidate: str) -> bool:
    """Reject numeric-only slash matches like '/12/07' (from dates such as '2026/12/07')."""
    if candidate.startswith("~/"):
        return True
    segments = [seg for seg in candidate.strip("/").split("/") if seg]
    if len(segments) < 2:
        return False
    return not all(seg.isdigit() for seg in segments)


# "7일", "7 days", "7d". The Korean form is matched without a trailing \b so
# that "7일이 지난" / "7일된" work: a Korean particle right after 일 is a word
# character, and requiring \b there silently dropped the age filter, turning
# "delete zips older than 7 days" into "delete every zip".
_DAY_COUNT_RE = re.compile(r"(\d+)\s*(?:일|days?\b|d\b)")
# A preceding "<n>월" means a calendar date ("12월 7일"), not an age.
_CALENDAR_MONTH_BEFORE_RE = re.compile(r"\d+\s*월\s*$")


def _find_day_count(lower: str) -> int | None:
    """Return the first ``<n>일`` / ``<n> days`` age in ``lower`` (or None)."""
    for match in _DAY_COUNT_RE.finditer(lower):
        if _CALENDAR_MONTH_BEFORE_RE.search(lower[: match.start()]):
            continue
        return int(match.group(1))
    return None


def _has_keyword(lower: str, keywords: tuple[str, ...]) -> bool:
    """Keyword test for the local parser.

    Korean keywords match as substrings (particles attach directly: "태그를",
    "중복된"). ASCII keywords must be whole words, so "tag" no longer fires on
    "stage"/"vintage" or "sort" on "resort". Common inflections ("moves",
    "sorted", "tagged") still count.
    """
    for keyword in keywords:
        if keyword.isascii():
            if re.search(rf"(?<![a-z0-9]){re.escape(keyword)}(?:s|es|d|ed|ged)?(?![a-z0-9])", lower):
                return True
        elif keyword in lower:
            return True
    return False


def parse_local_nl(prompt: str) -> ParseResult:
    """
    Cal366-style deterministic Korean/English natural-language parser.
    Works completely offline with zero API keys.
    """
    text = prompt.strip()
    if not text:
        raise ValueError("규칙 설명을 입력해 주세요.")

    lower = text.lower()
    filters: list[Any] = []
    actions: list[Any] = []

    # 1. Detect explicit destination path (e.g., "~/Desktop/Screenshots로 이동")
    # Absolute paths require >= 2 segments (`+`) with a 2+ char first segment,
    # and all-numeric matches like "/12/07" (from "2026/12/07") are filtered out.
    abs_path_pattern = r"\/[A-Za-z0-9._\-]{2,}(?:\/[A-Za-z0-9._\-]+)+"
    raw_explicit_paths = re.findall(r"(~\/[^\s,\"'으로에]+|" + abs_path_pattern + r")", text)
    explicit_paths = [p for p in raw_explicit_paths if _is_valid_abs_path(p)]
    dest_path: str | None = None
    source_locations: list[str] = []

    dest_match = re.search(
        r"(?:(~\/[^\s,\"']+?|" + abs_path_pattern + r")\s*으?로\s*(?:이동|옮|복사|정리)"
        r"|\b(?:to|into)\s+(~\/[^\s,\"']+|" + abs_path_pattern + r"))",
        text,
    )
    matched_dest: str | None = None
    if dest_match:
        candidate = dest_match.group(1) or dest_match.group(2)
        if candidate and _is_valid_abs_path(candidate):
            matched_dest = candidate
            dest_path = candidate.rstrip("/") + "/"

    # Map Korean/English folder aliases for source locations (excluding the destination path text)
    source_text = text.replace(matched_dest, "") if matched_dest else text
    source_lower = source_text.lower()
    folder_aliases = [
        (["다운로드", "다운받은", "downloads"], "~/Downloads"),
        (["바탕화면", "데스크톱", "데스크탑", "desktop"], "~/Desktop"),
        (["문서", "documents"], "~/Documents"),
        (["사진", "pictures"], "~/Pictures"),
    ]
    for keywords, folder in folder_aliases:
        if any(k in source_lower for k in keywords):
            if folder not in source_locations:
                source_locations.append(folder)

    for p in explicit_paths:
        norm_p = p.rstrip("/")
        if dest_path and norm_p == dest_path.rstrip("/"):
            continue
        if norm_p not in source_locations:
            source_locations.append(norm_p)

    if not source_locations:
        source_locations = ["~/Downloads"]

    # 2. Extensions
    found_exts: list[str] = []
    # The destination folder name is not an extension hint ("~/Archive/zip로
    # 이동" must not add a zip filter). Source paths stay: "~/Downloads/*.pdf".
    ext_text = lower.replace(matched_dest.lower(), " ") if matched_dest else lower
    for dot, token in re.findall(r"(?<![a-z0-9])(\.?)([a-z0-9]{2,10})(?![a-z0-9])", ext_text):
        if token not in KNOWN_EXTENSIONS or token in found_exts:
            continue
        if token in AMBIGUOUS_EXTENSION_WORDS and not dot:
            continue
        found_exts.append(token)
    if "압축" in text and not any(e in found_exts for e in ("zip", "tar", "gz", "7z")):
        found_exts.extend(["zip", "tar", "gz", "7z"])
    if "이미지" in text and not any(e in found_exts for e in ("png", "jpg", "jpeg")):
        found_exts.extend(["png", "jpg", "jpeg", "heic"])

    if len(found_exts) == 1:
        filters.append({"extension": found_exts[0]})
    elif len(found_exts) > 1:
        filters.append({"extension": found_exts})

    # 3. Age / Time filter (e.g., "7일 지난", "30일 이상", "2주 지난", "24시간 지난", "older than 7 days")
    age_days: int | None = None
    age_hours: int | None = None
    mode = "newer" if any(k in lower for k in ("이내", "최근", "newer", "within")) else "older"

    m_day = _find_day_count(lower)
    m_week = re.search(r"(\d+)\s*(?:주|주일|weeks?)", lower)
    m_month = re.search(r"(\d+)\s*(?:개월|달|months?)", lower)
    m_hour = re.search(r"(\d+)\s*(?:시간|hours?)", lower)

    if m_day is not None:
        age_days = m_day
    elif m_week:
        age_days = int(m_week.group(1)) * 7
    elif m_month:
        age_days = int(m_month.group(1)) * 30
    elif m_hour:
        age_hours = int(m_hour.group(1))

    if age_days is not None or age_hours is not None:
        time_key = "created" if any(k in text for k in ("생성", "만든", "만들어진")) else "lastmodified"
        time_val: dict[str, Any] = {"mode": mode}
        if age_days is not None:
            time_val["days"] = age_days
        if age_hours is not None:
            time_val["hours"] = age_hours
        filters.append({time_key: time_val})

    # 4. Size filter (e.g., "100MB 이상", "1GB 초과", "50MB 이하")
    m_size = re.search(r"(\d+(?:\.\d+)?)\s*(kb|mb|gb|tb)\s*(이상|초과|이하|미만)?", lower)
    if m_size:
        num, unit, cmp_word = m_size.group(1), m_size.group(2).upper(), m_size.group(3) or "이상"
        op = "<=" if cmp_word == "이하" else "<" if cmp_word == "미만" else ">" if cmp_word == "초과" else ">="
        filters.append({"size": f"{op} {num}{unit}"})

    # 5. Filename / Screenshot / Duplicate / Empty / PDF content
    if _has_keyword(lower, ("스크린샷", "screenshot", "screenshots")):
        # macOS names screenshots by system language (Screenshot / Korean form).
        # The second escape is the NFD form some Korean names are stored in.
        filters.append({"name": {"contains": ["Screenshot", "\uc2a4\ud06c\ub9b0\uc0f7", "\u1109\u1173\u110f\u1173\u1105\u1175\u11ab\u1109\u1163\u11ba"]}})
    else:
        quoted = re.search(r"['\"]([^'\"]+)['\"]", text)
        if quoted and any(k in text for k in ("포함", "시작", "끝", "이름")):
            q = quoted.group(1)
            if "시작" in text:
                filters.append({"name": {"startswith": q}})
            elif "끝" in text:
                filters.append({"name": {"endswith": q}})
            else:
                filters.append({"name": {"contains": q}})

    if _has_keyword(lower, ("중복", "duplicate", "duplicates")):
        filters.append("duplicate")
    if _has_keyword(lower, ("빈 파일", "빈 폴더", "빈폴더", "비어있는", "empty")):
        filters.append("empty")

    # 6. Action detection
    if _has_keyword(lower, ("영구 삭제", "완전 삭제", "영구제거", "permanently delete")):
        actions.append("delete")
    elif _has_keyword(lower, ("제거", "삭제", "지워", "지우", "휴지통", "trash", "remove", "delete")):
        actions.append("trash")
    elif _has_keyword(lower, ("복사", "백업", "copy", "backup")):
        actions.append({"copy": {"dest": dest_path or "~/Downloads/Backup/", "on_conflict": "skip"}})
    elif _has_keyword(lower, ("이동", "옮겨", "옮기", "정리", "분류", "move", "sort")):
        if not dest_path:
            if _has_keyword(lower, ("스크린샷", "screenshot", "screenshots")):
                dest_path = "~/Desktop/Screenshots/"
            elif found_exts:
                dest_path = f"~/Downloads/{found_exts[0].upper()}/"
            else:
                dest_path = "~/Downloads/Sorted/"
        actions.append({"move": {"dest": dest_path, "on_conflict": "rename_new"}})

    if _has_keyword(lower, ("태그", "tag", "tags")):
        tag_m = re.search(r"['\"]([^'\"]+)['\"]", text)
        actions.append({"macos_tags": [tag_m.group(1) if tag_m else "정리됨"]})

    if not actions:
        actions.append({"echo": "Matched: {path}"})

    raw_rule: dict[str, Any] = {
        "name": text[:48],
        "enabled": True,
        "locations": source_locations,
        "subfolders": any(k in text for k in ("하위 폴더", "하위폴더", "서브폴더", "subfolders")),
        "targets": "dirs" if any(k in text for k in ("빈 폴더", "폴더만")) else "files",
        "filter_mode": "any" if "하나라도" in text else "all",
        "filters": filters,
        "actions": actions,
    }

    harness = get_active_harness()
    clean_rule, warnings, errors = harness.sanitize_and_validate_rule(raw_rule)
    if errors:
        raise ValueError("로컬 파서 검증 오류: " + "; ".join(errors))
    # Auto-generated rules (local parser included) must also pass the hard
    # generation safety policy before touching organize check / the editor.
    policy_errors = harness.generation_safety_errors(clean_rule)
    if policy_errors:
        raise ValueError("로컬 파서 안전 정책 오류: " + "; ".join(policy_errors))

    cli_err = validate_with_organize_cli(clean_rule)
    if cli_err:
        warnings.append(f"organize check 경고: {cli_err}")

    return ParseResult(
        rule=clean_rule,
        source="local",
        warnings=warnings,
        notes="로컬 자연어 파서로 규칙을 생성했습니다.",
    )


def _build_ssl_context() -> ssl.SSLContext:
    """Build a verified SSLContext that works with macOS python.org installs.

    python.org macOS builds often have default cafile=None unless
    Install Certificates.command was run; fall back to certifi or /etc/ssl/cert.pem.
    """
    if ssl.get_default_verify_paths().cafile:
        return ssl.create_default_context()
    try:
        import certifi  # type: ignore[import-not-found]

        ca_path = certifi.where()
        if ca_path and os.path.exists(ca_path):
            return ssl.create_default_context(cafile=ca_path)
    except Exception:
        pass
    for candidate in (
        "/etc/ssl/cert.pem",
        "/opt/homebrew/etc/openssl@3/cert.pem",
        "/usr/local/etc/openssl@3/cert.pem",
    ):
        if os.path.exists(candidate):
            return ssl.create_default_context(cafile=candidate)
    return ssl.create_default_context()


def _join_endpoint(base: str, suffix: str) -> str:
    """Append endpoint suffix unless the user already pasted the full endpoint URL."""
    clean_base = base.rstrip("/")
    clean_suffix = "/" + suffix.lstrip("/")
    if clean_base.endswith(clean_suffix):
        return clean_base
    return clean_base + clean_suffix


def _http_post_json(url: str, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": f"organize-gui/{__version__}", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45, context=_build_ssl_context()) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"LLM API HTTP {exc.code}: {body[:400]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"LLM API 연결 실패: {exc.reason}") from exc


def _reply_text(data: Any, *path: str | int) -> str:
    """Pull the reply text out of a provider response.

    A safety block, an empty ``choices`` list, or a proxy's error JSON used to
    surface as a bare ``KeyError: 'candidates'``. Report it as a readable
    error that includes the start of the response instead.
    """
    node = data
    try:
        for key in path:
            node = node[key]
    except (KeyError, IndexError, TypeError):
        node = None
    if not isinstance(node, str) or not node.strip():
        snippet = json.dumps(data, ensure_ascii=False)[:400] if data is not None else "null"
        raise RuntimeError(f"LLM 응답에 텍스트가 없습니다 (차단되었거나 형식이 다름): {snippet}")
    return node


def _call_llm_provider(settings: LLMSettings, messages: list[dict[str, str]]) -> str:
    provider = settings.provider
    meta = PROVIDER_CATALOG.get(provider)
    if meta is None:
        raise ValueError(f"지원하지 않는 LLM 제공자입니다: {provider}")

    api_key = settings.resolved_api_key()
    model = settings.resolved_model()
    base = settings.resolved_base_url()

    if meta["requires_key"] and not api_key:
        raise ValueError(
            f"{meta['label']} API 키가 설정되지 않았습니다. 상단의 LLM 설정 버튼에서 키를 입력해 주세요."
        )

    system_prompt = next(
        (m["content"] for m in messages if m.get("role") == "system"), ""
    )

    if provider == "gemini":
        # Send the key via header instead of the URL query string so it never
        # lands in proxy/server access logs.
        url = base if ":generateContent" in base else f"{base}/models/{model}:generateContent"
        headers = {"x-goog-api-key": api_key}
        contents = []
        for m in messages:
            if m["role"] == "system":
                continue
            role = "model" if m["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": m["content"]}]})
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.1},
        }
        data = _http_post_json(url, headers, payload)
        return _reply_text(data, "candidates", 0, "content", "parts", 0, "text")

    if provider in OPENAI_COMPATIBLE_PROVIDERS:
        url = _join_endpoint(base, "/chat/completions")
        headers: dict[str, str] = {}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        if provider == "openrouter":
            # Identify this app, not the upstream engine project: organize-gui
            # is not affiliated with tfeldmann/organize.
            headers["HTTP-Referer"] = REPO_URL
            headers["X-Title"] = "organize-gui"
        if provider == "opencode_go" or "opencode.ai" in base.lower():
            headers["x-opencode-session"] = _OPENCODE_SESSION_ID
        payload = {
            "model": model,
            "temperature": 0.1,
            "messages": messages,
        }
        data = _http_post_json(url, headers, payload)
        return _reply_text(data, "choices", 0, "message", "content")

    if provider == "anthropic":
        url = _join_endpoint(base, "/messages")
        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
        user_msgs = [m for m in messages if m["role"] != "system"]
        payload = {
            "model": model,
            "max_tokens": 1024,
            "temperature": 0.1,
            "system": system_prompt,
            "messages": user_msgs,
        }
        data = _http_post_json(url, headers, payload)
        return _reply_text(data, "content", 0, "text")

    raise ValueError(f"지원하지 않는 LLM 제공자입니다: {provider}")


def generate_with_llm(prompt: str, settings: LLMSettings) -> ParseResult:
    """
    Generate an organize v3 rule via LLM with strict syntax-harness validation
    and 1 automatic repair retry if validation fails.
    """
    text = prompt.strip()
    if not text:
        raise ValueError("규칙 설명을 입력해 주세요.")

    harness = get_active_harness()
    messages: list[dict[str, str]] = [
        {"role": "system", "content": harness.system_prompt},
        {"role": "user", "content": f"다음 요청을 organize v3 규칙 YAML로 만들어줘:\n{text}"},
    ]

    last_errors: list[str] = []
    for attempt in range(2):
        raw_reply = _call_llm_provider(settings, messages)
        refusal = harness.extract_refusal(raw_reply)
        if refusal is not None:
            # The model followed the safety policy's refusal contract; do not
            # retry a refusal into compliance.
            raise RuntimeError(f"자동 생성 안전 정책으로 요청을 거부했습니다: {refusal}")
        if len(raw_reply) > harness.max_reply_chars:
            rule, warnings = {}, []
            errors = [
                f"LLM 응답이 너무 큽니다({len(raw_reply)}자, 최대 {harness.max_reply_chars}자). "
                "하나의 짧은 규칙만 출력하세요."
            ]
        else:
            rule, warnings, errors = harness.sanitize_and_validate_rule(raw_reply)
            if not errors:
                # Independent of the prompt: reject sabotage-capable output even
                # if the model was prompt-injected or simply ignored the policy.
                errors.extend(harness.generation_safety_errors(rule))
        if not errors:
            cli_err = validate_with_organize_cli(rule)
            if cli_err:
                errors.append(f"organize check 실패: {cli_err}")

        if not errors:
            suffix = " (하네스 자동 복구 1회 적용)" if attempt > 0 else ""
            return ParseResult(
                rule=rule,
                source="llm",
                warnings=warnings,
                notes=f"LLM({settings.provider}/{settings.resolved_model()}) + 문법 하네스 검증 통과{suffix}",
            )

        last_errors = errors
        messages.append({"role": "assistant", "content": raw_reply})
        messages.append(
            {
                "role": "user",
                "content": (
                    "문법 하네스 검증에서 아래 오류가 발생했습니다. 오류를 모두 수정한 유효한 organize v3 YAML만 다시 출력하세요:\n- "
                    + "\n- ".join(errors)
                ),
            }
        )

    raise RuntimeError("LLM 출력이 문법 하네스 검증을 통과하지 못했습니다:\n- " + "\n- ".join(last_errors))
