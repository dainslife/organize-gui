"""Sample rules offered as one-click "recipes" above the manual.

The rule bodies are language-neutral; the button label and the rule name are
translated so English/Japanese users do not get Korean rule names.
"""

from __future__ import annotations

import copy
from typing import Any

from organize_gui.i18n import tr

#: (i18n key prefix, rule body without ``name``)
_RECIPES: tuple[tuple[str, dict[str, Any]], ...] = (
    (
        "recipe_dmg",
        {
            "enabled": True,
            "locations": ["~/Downloads"],
            "subfolders": False,
            "targets": "files",
            "filter_mode": "all",
            "filters": [
                {"extension": "dmg"},
                {"lastmodified": {"days": 7, "mode": "older"}},
            ],
            "actions": ["trash"],
        },
    ),
    (
        "recipe_screenshots",
        {
            "enabled": True,
            "locations": ["~/Desktop"],
            "subfolders": False,
            "targets": "files",
            "filter_mode": "all",
            "filters": [
                {"extension": ["png", "jpg"]},
                {"name": {"startswith": "Screenshot"}},
            ],
            "actions": [
                {"move": {"dest": "~/Desktop/Screenshots/", "on_conflict": "rename_new"}}
            ],
        },
    ),
    (
        "recipe_archives",
        {
            "enabled": True,
            "locations": ["~/Downloads"],
            "subfolders": False,
            "targets": "files",
            "filter_mode": "all",
            "filters": [
                {"extension": ["zip", "tar", "gz", "7z"]},
                {"lastmodified": {"days": 30, "mode": "older"}},
            ],
            "actions": ["trash"],
        },
    ),
)

RECIPE_COUNT = len(_RECIPES)


def recipe_label(lang: str, index: int) -> str:
    """Short button text for recipe ``index``."""
    return tr(lang, f"{_RECIPES[index][0]}_label")


def recipe_rule(lang: str, index: int) -> dict[str, Any]:
    """A fresh, editable copy of recipe ``index`` named in ``lang``."""
    key, body = _RECIPES[index]
    rule = {"name": tr(lang, f"{key}_name")}
    rule.update(copy.deepcopy(body))
    return rule
