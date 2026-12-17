# organize-harness

Standalone dependency of [organize-gui](../..): the organize v3 syntax
validator/auto-repair layer, LLM system prompt + file-type taxonomy, and the
abusive-generation safety policy. It has **no dependency on the GUI app**, so
it can be versioned, reviewed, and distributed separately.

`organize-gui` pins the exact source content with
`organize_gui/harness_manifest.json` (SHA-256 over the package's `.py` files)
and refuses to use a built-in harness whose digest does not match. Regenerate
the manifest after an intentional change:

```sh
python3 scripts/update_harness_integrity.py
```

Local development install (required for `pip install .` of the app):

```sh
pip install -e packages/organize-harness
```

The built `Organize GUI.app` bundles a copy of this package next to
`organize_gui` inside `Contents/Resources/app/`; the same pinned manifest is
verified at runtime.

## Public API (API version 1)

```python
HARNESS_API_VERSION = 1
SYSTEM_PROMPT: str
MAX_REPLY_CHARS: int

sanitize_and_validate_rule(raw_yaml_or_dict) -> (rule, warnings, errors)
generation_safety_errors(rule, *, home=None) -> list[str]
extract_refusal(text) -> str | None
```

Also exported: `assess_rule_risk(rule, *, home=None) -> RiskAssessment` (used
by the app's fat-finger guard), taxonomy tables, and `safety_warnings(rule)`.

## Custom user harness

In **LLM settings** choose *Custom harness* and point to a `.py` file that is
either a module exposing the API above, or a module exposing a `HARNESS` object
with those attributes/methods. `examples/custom_harness.py` is a ready template
that starts from the built-in behavior and only changes the prompt:

```sh
cp packages/organize-harness/examples/custom_harness.py ~/my_harness.py
```

Custom harnesses are explicit opt-in and are **trusted local Python code**:
they are executed in-process and are not covered by the built-in SHA-256 pin.
The app's fat-finger risk assessment always uses the verified built-in
`assess_rule_risk`, never the custom harness.
