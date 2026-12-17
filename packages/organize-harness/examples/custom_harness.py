"""Template custom harness for organize-gui.

Copy this file (e.g. ``~/my_harness.py``), edit the values below, then select
it in LLM settings → Generation harness → Custom harness. The app executes
this file as trusted local Python code; the built-in SHA-256 pin does not
apply to custom harnesses.
"""

from organize_harness import (
    GENERATION_MAX_REPLY_CHARS,
    HARNESS_API_VERSION as BUILTIN_API_VERSION,
    ORGANIZE_V3_SYSTEM_PROMPT,
    extract_refusal as builtin_extract_refusal,
    generation_safety_errors as builtin_generation_safety_errors,
    sanitize_and_validate_rule as builtin_sanitize_and_validate_rule,
)

# Required protocol version (currently 1).
HARNESS_API_VERSION = BUILTIN_API_VERSION
__version__ = "my-harness-1"

# Change the instructions given to the LLM. Keep the safety policy wording if
# you still want the model to refuse sabotage requests.
SYSTEM_PROMPT = (
    ORGANIZE_V3_SYSTEM_PROMPT
    + "\n8. USER HARNESS EXTRA RULES:\n"
    + "   - Prefer moving files into ~/Downloads/Sorted/ when the user is unsure.\n"
    + "   - Answer in YAML only.\n"
)
MAX_REPLY_CHARS = GENERATION_MAX_REPLY_CHARS


def sanitize_and_validate_rule(raw_yaml_or_dict):
    return builtin_sanitize_and_validate_rule(raw_yaml_or_dict)


def generation_safety_errors(rule, *, home=None):
    return builtin_generation_safety_errors(rule, home=home)


def extract_refusal(text):
    return builtin_extract_refusal(text)
