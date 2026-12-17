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
    "extensions": "extension",
    "file_extensions": "extension",
}

#: Curated file-type vocabulary for the LLM prompt and for repairing
#: ``extension`` filters. The order is meaningful: when an extension appears
#: in several categories (csv, json, html, ...), the first category listed
#: here is its primary category (see ``EXTENSION_CATEGORIES``).
#:
#: This is intentionally a personal classification, not a universal standard.
#: Examples:
#:   - json -> data, config                (structured data / config)
#:   - html -> web, code                   (web markup/source)
#:   - csv  -> spreadsheets, data          (tabular data)
#:   - toml -> config                      (configuration)
#:   - blend -> 3d                         (Blender project)
#:   - pptx -> presentations
#:   - xcf  -> design                      (GIMP working file, not a final image)
#:   - xlsx -> spreadsheets
#: Regional/legacy office formats (hwp/hwpx, jtd/jtt, wps/et/dps, ofd/caj/ceb,
#: pages/numbers/key, wpd/abw/sxw/sxc/sxi, odt/ods/odp/odg, xps/oxps, ...) are
#: listed under documents/spreadsheets/presentations/ebooks/archives.
CATEGORY_ALIASES: dict[str, tuple[str, ...]] = {
    "documents": (
        "documents", "document", "docs", "doc files", "word", "word documents",
        "문서", "문서파일", "도큐먼트", "워드",
        "文書", "ドキュメント", "ワード",
    ),
    "spreadsheets": (
        "spreadsheets", "spreadsheet", "sheets", "excel",
        "스프레드시트", "엑셀", "시트", "표",
        "表計算", "スプレッドシート", "エクセル",
    ),
    "presentations": (
        "presentations", "presentation", "slides", "slide deck", "powerpoint",
        "프레젠테이션", "발표", "발표자료", "슬라이드", "피피티",
        "プレゼンテーション", "スライド", "パワーポイント",
    ),
    "ebooks": (
        "ebooks", "ebook", "e-books", "e-book", "books", "comics",
        "전자책", "이북", "만화", "책",
        "電子書籍", "漫画", "コミック",
    ),
    "images": (
        "images", "image", "photos", "photo", "pictures", "picture",
        "이미지", "이미지파일", "사진", "그림",
        "画像", "写真",
    ),
    "design": (
        "design", "designs", "design files", "creative", "source files", "graphics",
        "디자인", "디자인파일", "원본", "작업파일",
        "デザイン", "制作データ",
    ),
    "3d": (
        "3d", "3d models", "3d model", "3d files", "modeling", "cad",
        "3d모델", "3d모델링", "모델링",
        "3dモデル",
    ),
    "audio": (
        "audio", "music", "sound", "sounds",
        "오디오", "음악", "음성", "사운드",
        "音声", "音楽", "オーディオ",
    ),
    "video": (
        "video", "videos", "movies", "movie",
        "비디오", "영상", "동영상",
        "動画", "ビデオ",
    ),
    "archives": (
        "archives", "archive", "compressed", "compressed files",
        "압축", "압축파일", "아카이브",
        "アーカイブ", "圧縮", "圧縮ファイル",
    ),
    "data": (
        "data", "dataset", "datasets", "data files", "structured data",
        "데이터", "데이터파일", "데이터셋",
        "データ", "データセット",
    ),
    "config": (
        "config", "configs", "configuration", "configurations", "settings", "preferences",
        "설정", "설정파일", "환경설정",
        "設定", "設定ファイル", "コンフィグ",
    ),
    "web": (
        "web", "website", "websites", "web files", "frontend",
        "웹", "웹사이트", "웹파일",
        "ウェブ",
    ),
    "code": (
        "code", "source", "source code", "sourcecode", "programming", "scripts",
        "코드", "코드파일", "소스", "소스코드", "스크립트",
        "コード", "ソースコード",
    ),
    "fonts": (
        "fonts", "font", "typefaces",
        "폰트", "글꼴", "서체",
        "フォント",
    ),
    "disk_images_installers": (
        "disk images", "disk image", "disk-images", "isos", "installers", "installer",
        "installer files", "setup files",
        "디스크이미지", "디스크 이미지", "설치파일", "설치프로그램", "인스톨러",
        "ディスクイメージ", "インストーラ", "セットアップ",
    ),
    "email": (
        "email", "emails", "mail", "mails", "email files",
        "이메일", "메일",
        "メール",
    ),
    "calendars_contacts": (
        "calendar", "calendars", "contacts", "contact", "address book",
        "캘린더", "일정", "연락처", "주소록",
        "カレンダー", "連絡先",
    ),
    "subtitles": (
        "subtitles", "subtitle", "captions", "subtitle files",
        "자막", "자막파일",
        "字幕",
    ),
    "temporary": (
        "temporary", "temporary files", "logs", "log files",
        "임시", "임시파일", "로그", "로그파일",
        "一時", "一時ファイル", "ログ", "キャッシュ",
    ),
}

#: Short labels shown in the prompt next to each category key.
CATEGORY_LABELS: dict[str, str] = {
    "documents": "문서/文書",
    "spreadsheets": "스프레드시트/表計算",
    "presentations": "프레젠테이션/プレゼン",
    "ebooks": "전자책·만화/電子書籍",
    "images": "이미지/画像",
    "design": "디자인 원본/デザイン",
    "3d": "3D·CAD/3D",
    "audio": "오디오/音声",
    "video": "비디오/動画",
    "archives": "압축/圧縮",
    "data": "데이터/データ",
    "config": "설정/設定",
    "web": "웹/Web",
    "code": "코드/コード",
    "fonts": "폰트/フォント",
    "disk_images_installers": "디스크 이미지·설치파일/ディスクイメージ・インストーラ",
    "email": "이메일/メール",
    "calendars_contacts": "캘린더·연락처/カレンダー・連絡先",
    "subtitles": "자막/字幕",
    "temporary": "임시 파일·로그/一時ファイル・ログ",
}

#: Extensions per category. Keep only real, common suffixes; do not add
#: dotfiles (.gitignore) or compound names (tar.gz -> gz) here.
CATEGORY_EXTENSIONS: dict[str, tuple[str, ...]] = {
    "documents": (
        "pdf", "doc", "docx", "docm", "dot", "dotx", "dotm", "odt", "ott", "fodt",
        "rtf", "txt", "text", "md", "markdown", "tex", "latex", "pages",
        "wpd", "abw", "sxw", "stw", "cwk", "xps", "oxps",
        # Regional / non-mainstream office formats
        "hwp", "hwpx", "hwt", "hml", "gul",            # Korean Hancom
        "jtd", "jtt",                                  # Japanese Ichitaro
        "wps", "wpt",                                  # Chinese Kingsoft Writer
        "ofd", "caj", "ceb", "djvu",                  # Chinese OFD/CAJ/CEB + DjVu
    ),
    "spreadsheets": (
        "xls", "xlsx", "xlsm", "xlsb", "xlt", "xltx", "xltm", "ods", "ots", "fods",
        "numbers", "et", "ett", "cell", "sxc", "csv", "tsv", "dif",
    ),
    "presentations": (
        "ppt", "pptx", "pptm", "pps", "ppsx", "ppsm", "pot", "potx", "potm",
        "odp", "otp", "fodp", "key", "dps", "dpt", "show", "sxi",
    ),
    "ebooks": (
        "epub", "mobi", "azw", "azw3", "kfx", "fb2", "fb3", "djvu",
        "cbz", "cbr", "cba", "cb7", "ibooks", "lit", "prc", "caj", "ceb",
    ),
    "images": (
        "jpg", "jpeg", "jpe", "jfif", "png", "gif", "webp", "heic", "heif",
        "avif", "jxl", "tif", "tiff", "bmp", "ico", "svg",
        "raw", "cr2", "cr3", "nef", "nrw", "arw", "srf", "sr2", "dng", "orf",
        "rw2", "raf", "pef", "rwl", "3fr", "erf", "mrw", "x3f",
    ),
    "design": (
        "psd", "psb", "ai", "eps", "xcf", "kra", "ora", "odg", "afdesign", "afphoto",
        "sketch", "fig", "indd", "idml", "cdr", "cdrx", "clip", "sai", "sai2",
        "aseprite", "ase", "procreate", "xd", "fw",
    ),
    "3d": (
        "blend", "blend1", "blend2", "obj", "fbx", "stl", "gltf", "glb", "3ds",
        "dae", "usd", "usda", "usdc", "usdz", "ply", "3mf", "lwo", "lws",
        "ma", "mb", "c4d", "max", "f3d", "f3z", "skp", "dwg", "dxf",
        "step", "stp", "iges", "igs", "x_t", "x_b",
        "sldprt", "sldasm", "slddrw", "ipt", "iam", "idw", "gcode", "gco",
    ),
    "audio": (
        "mp3", "wav", "m4a", "aac", "flac", "alac", "ogg", "oga", "opus", "wma",
        "aiff", "aif", "aifc", "mid", "midi", "amr", "ape", "mka", "dsf", "dff",
        "caf", "au",
    ),
    "video": (
        "mp4", "m4v", "mov", "mkv", "avi", "webm", "wmv", "flv", "f4v",
        "mpg", "mpeg", "mpe", "m2ts", "mts", "vob", "ogv", "3gp", "3g2",
        "rm", "rmvb", "asf", "divx", "dv", "mxf",
    ),
    "archives": (
        "zip", "zipx", "rar", "7z", "tar", "gz", "tgz", "bz2", "tbz2", "tbz",
        "xz", "txz", "zst", "tzst", "lz", "lzma", "cab", "arj", "ace",
        "alz", "egg", "cpio", "jar", "war", "ear",
    ),
    "data": (
        "json", "jsonl", "ndjson", "jsonc", "json5", "xml", "yaml", "yml",
        "parquet", "avro", "orc", "feather", "arrow", "csv", "tsv",
        "sqlite", "sqlite3", "db", "db3", "mdb", "accdb", "dbf",
        "rds", "rdata", "rda", "sav", "dta", "sas7bdat", "xpt",
        "mat", "h5", "hdf5", "npy", "npz", "pkl", "pickle", "joblib",
    ),
    "config": (
        "toml", "yaml", "yml", "json", "jsonc", "json5", "ini", "cfg", "conf",
        "properties", "env", "plist",
    ),
    "web": (
        "html", "htm", "xhtml", "xht", "mhtml", "mht",
        "css", "scss", "sass", "less", "styl",
        "js", "mjs", "cjs", "jsx", "ts", "tsx", "vue", "svelte", "astro",
        "php", "phtml", "asp", "aspx", "jsp", "erb", "haml", "slim",
        "hbs", "handlebars", "mustache", "ejs", "pug", "liquid", "twig", "njk",
        "xml", "wasm",
    ),
    "code": (
        "py", "pyw", "pyi", "ipynb", "rb", "php", "java", "kt", "kts", "scala",
        "groovy", "gradle", "swift", "m", "mm", "h", "c", "cc", "cpp", "cxx",
        "hpp", "hh", "cs", "fs", "fsx", "go", "rs", "sh", "bash", "zsh", "fish",
        "ps1", "bat", "cmd", "lua", "pl", "pm", "r", "jl", "dart", "ex", "exs",
        "erl", "clj", "cljs", "hs", "elm", "ml", "mli", "vb", "asm", "sql",
        "graphql", "gql", "proto", "sol", "zig", "nim", "v", "pas", "f90",
        "cob", "cbl", "tcl", "awk", "sed",
        "html", "htm", "css", "scss", "sass", "less", "js", "mjs", "cjs", "jsx",
        "ts", "tsx", "vue", "svelte", "astro", "asp", "aspx", "jsp", "erb", "hbs",
        "ejs", "pug",
    ),
    "fonts": (
        "ttf", "otf", "ttc", "otc", "woff", "woff2", "pfb", "pfm", "afm",
        "dfont", "eot", "fon", "fnt",
    ),
    "disk_images_installers": (
        "dmg", "iso", "img", "ima", "sparseimage", "sparsebundle", "toast",
        "vcd", "vhd", "vhdx", "vmdk", "vdi", "qcow2", "qcow", "wim",
        "pkg", "mpkg", "msi", "msp", "msix", "appx", "exe", "deb", "rpm",
        "apk", "ipa", "xapk", "apkm", "xip", "aab", "appimage",
    ),
    "email": (
        "eml", "emlx", "msg", "mbox", "mbx", "olm", "pst", "ost", "nsf",
    ),
    "calendars_contacts": (
        "ics", "ical", "ifb", "vcs", "vcf", "vcard",
    ),
    "subtitles": (
        "srt", "ass", "ssa", "vtt", "sub", "idx", "sup", "sbv", "smi", "sami",
        "usf", "ttml", "dfxp", "lrc",
    ),
    "temporary": (
        "log", "tmp", "temp", "bak", "backup", "old", "orig", "part",
        "crdownload", "download", "cache", "lock", "lck", "dmp", "swp", "swn",
        "pid",
    ),
}

#: extension -> categories, primary category first (derived from the order of
#: CATEGORY_EXTENSIONS). Only first-party consumers/tests need this; the LLM
#: prompt uses the category->extensions direction.
_extension_categories: dict[str, list[str]] = {}
for _category, _exts in CATEGORY_EXTENSIONS.items():
    for _ext in _exts:
        _extension_categories.setdefault(_ext, []).append(_category)
EXTENSION_CATEGORIES: dict[str, tuple[str, ...]] = {
    _ext: tuple(_cats) for _ext, _cats in _extension_categories.items()
}

KNOWN_EXTENSIONS: frozenset[str] = frozenset(EXTENSION_CATEGORIES)


def _alias_key(text: str) -> str:
    return " ".join(text.strip().strip("'\"").lower().split())


_CATEGORY_ALIAS_LOOKUP: dict[str, str] = {
    _alias_key(alias): category
    for category, aliases in CATEGORY_ALIASES.items()
    for alias in aliases
}

_EXTENSION_RE = re.compile(r"^[a-z0-9][a-z0-9+_-]*$")


def _normalize_extension_filter(value: Any) -> tuple[Any, list[str], list[str]]:
    """Repair an ``extension`` filter value from an LLM before organize checks it.

    Accepts a string, a list of strings, or a comma-separated string. Removes
    wildcards/dots, lowercases, splits ``tar.gz`` to its matching suffix ``gz``,
    expands category words (documents, 문서, 스프레드시트, ...) to their full
    extension list, dedupes while preserving order, and warns about extensions
    that are not in the classification table. Returns (normalized_value,
    warnings, errors); on errors the value is not meaningful.
    """
    warnings: list[str] = []
    errors: list[str] = []
    if isinstance(value, str):
        raw_items: list[Any] = [value]
    elif isinstance(value, list):
        raw_items = value
    else:
        return value, warnings, ["'extension' 필터는 확장자 문자열 또는 리스트여야 합니다."]

    expanded: list[str] = []
    seen: set[str] = set()

    def add(ext: str) -> None:
        if ext not in seen:
            seen.add(ext)
            expanded.append(ext)

    def consume(raw_value: Any) -> None:
        if not isinstance(raw_value, str):
            errors.append(f"'extension' 필터의 확장자는 문자열이어야 합니다: {raw_value!r}")
            return
        stripped = raw_value.strip().strip("'\"").strip()
        lower = _alias_key(stripped)
        if not lower:
            errors.append("'extension' 필터에 빈 확장자가 있습니다.")
            return
        # Category words expand to a concrete list. An extension that shares a
        # spelling with an alias (none today) would be handled as an extension.
        category = _CATEGORY_ALIAS_LOOKUP.get(lower)
        if category is not None and lower not in KNOWN_EXTENSIONS:
            exts = CATEGORY_EXTENSIONS[category]
            warnings.append(
                f"확장자 필터의 카테고리 '{stripped}'을(를) '{category}' 카테고리의 "
                f"확장자 {len(exts)}개로 자동 확장했습니다."
            )
            for ext in exts:
                add(ext)
            return
        token = lower.lstrip("*.")
        if "." in token:
            # organize matches the final suffix (path.suffix), so tar.gz -> gz.
            token = token.rsplit(".", 1)[-1]
        token = token.lstrip(".")
        if not token or not _EXTENSION_RE.fullmatch(token):
            errors.append(f"'extension' 필터에 잘못된 확장자입니다: '{raw_value}'")
            return
        if token != lower:
            warnings.append(f"확장자 '{stripped}'을(를) '{token}'(으)로 정규화했습니다.")
        if token not in KNOWN_EXTENSIONS:
            warnings.append(
                f"분류 목록에 없는 확장자입니다: '{token}' (organize는 그대로 사용합니다)."
            )
        add(token)

    for raw in raw_items:
        if isinstance(raw, str) and "," in raw:
            parts = [part.strip() for part in raw.split(",") if part.strip()]
            if len(parts) > 1 or raw.strip().startswith(",") or raw.strip().endswith(","):
                warnings.append(
                    f"확장자 '{raw.strip()}'을(를) 쉼표로 구분된 목록으로 변환했습니다."
                )
                for part in parts:
                    consume(part)
                continue
        consume(raw)

    if not expanded and not errors:
        errors.append("'extension' 필터에는 최소 1개의 확장자가 필요합니다.")
    if not expanded:
        return value, warnings, errors
    return (expanded[0] if len(expanded) == 1 else expanded), warnings, errors


def _build_file_type_guide() -> str:
    lines = [
        "6. FILE TYPE CATEGORIES (extensions are the vocabulary for `extension` filters):",
        "   - If the user names ONE format ('hwp', 'json', 'xlsx', 'blend'), use only that extension.",
        "   - If the user asks for a CATEGORY ('문서', '스프레드시트', '발표자료', 'images', 'design files', '3D'), emit the full extension list from that category below.",
        "   - NEVER put a category word ('documents', '문서', 'spreadsheets', '설정', ...) in `extension`; always emit extension names.",
        "   - Key placements: csv/tsv -> spreadsheets+data; json/jsonc/json5 and yaml/yml -> data+config; xml -> data+web; html -> web+code; toml -> config; xcf -> design; blend -> 3d; pptx -> presentations; xlsx -> spreadsheets.",
        "   - When expanding a category, copy its extension names exactly; do not substitute category labels. For a single named format, emit just that extension.",
    ]
    for key, exts in CATEGORY_EXTENSIONS.items():
        lines.append(f"   - {key} [{CATEGORY_LABELS[key]}]: {', '.join(exts)}")
    lines.extend(
        [
            "   - Regional/legacy office formats are part of the lists above: Korean Hancom hwp/hwpx/hwt/hml/gul (documents), cell (spreadsheets), show (presentations), alz/egg (archives); Japanese Ichitaro jtd/jtt (documents); Chinese Kingsoft WPS wps/wpt (documents), et/ett (spreadsheets), dps/dpt (presentations); Chinese OFD/CAJ/CEB ofd/caj/ceb (documents); Apple iWork pages/numbers/key; WordPerfect wpd, AbiWord abw, StarOffice sxw/sxc/sxi, OpenDocument odt/ods/odp/odg, XPS xps/oxps; ebooks epub/mobi/azw/azw3/fb2/djvu/cbz/cbr.",
            "   - When the user asks for '문서' or 'documents', include the regional formats too (hwp, hwpx, jtd, wps, ofd, ...), not only PDF/Office files.",
        ]
    )
    return "\n".join(lines)


ORGANIZE_V3_SYSTEM_PROMPT = """You are an expert rule generator for `tfeldmann/organize` v3 (macOS file automation tool).
Convert the user's natural language request into ONE valid `organize` v3 YAML rule object.

STRICT OUTPUT RULES:
1. Output ONLY valid YAML for a single rule mapping (no prose, no explanations, no markdown outside optional ```yaml fences).
2. Use ONLY `organize` v3 syntax:
   - Allowed top-level rule keys: name, enabled, locations, subfolders, max_depth, targets, filter_mode, tags, system_files, filters, actions.
   - `locations` MUST be a list of paths (e.g., `["~/Downloads"]`). NEVER use `folders` (v1 deprecated).
   - `targets` must be `files` or `dirs`. `filter_mode` must be `all`, `any`, or `none`.
3. Allowed filters ONLY:
   - extension (str or list, e.g. `dmg` or `[pdf, docx, hwp]`) — singular `extension`, NEVER write `extensions`; see FILE TYPE CATEGORIES in section 6 before choosing values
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
""" + "\n" + _build_file_type_guide() + "\n"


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
            elif name == "extension":
                errors.append("'extension' 필터에는 확장자 문자열 또는 리스트가 필요합니다.")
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
            if mapped == "extension":
                # LLM repair: normalize dots/case/wildcards, expand category
                # words (문서, spreadsheets, ...), dedupe and validate suffixes.
                ext_value, ext_warnings, ext_errors = _normalize_extension_filter(val)
                warnings.extend(ext_warnings)
                if ext_errors:
                    errors.extend(ext_errors)
                    continue
                clean_filters.append({mapped: ext_value})
            elif mapped in PARAMETERLESS_FILTERS and val in (True, None, ""):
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
