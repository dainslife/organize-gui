# Security Policy

## Supported versions

Security fixes are applied to `main` and released in the newest tagged version. Older releases do not receive patches.

## Reporting a vulnerability

Please do **not** open a public issue for security reports.

- Preferred: open a **private** report via GitHub — if "Report a vulnerability" is available on this repository, use it.
- Otherwise: contact the repository owner (**gmu-d**) directly, e.g. via a GitHub issue with minimal detail asking for a private channel, or by email once established.

Please include: affected version/commit, reproduction steps, and impact. You can expect an initial response within 7 days.

## Scope

- `organize_gui` package code, `scripts/build_app.py`, and the macOS bundle launcher. The external harness dependency lives in its own repository: [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness) (report harness vulnerabilities there or privately to the owner; the app pins a tag and verifies a SHA-256 manifest).
- Out of scope: the upstream [`organize` tool](https://github.com/tfeldmann/organize) (report there), and issues requiring a malicious local user (the app stores API keys at `~/.config/organize-gui/settings.json` with `chmod 600`; a local attacker with your user privileges can read them regardless).

## Notes

- LLM API keys are stored locally only (never in this repository) and sent to the configured LLM provider over HTTPS.
- The built-in harness is pinned by SHA-256 in `organize_gui/harness_manifest.json`; a mismatch is rejected. This detects accidental or third-party tampering of the installed/bundled harness package, but it is **not** a cryptographic code signature: an attacker who can modify both the app code and its manifest, or who can replace the app bundle entirely, is outside this control (use a signed/notarized release for that threat model).
- A user-authored harness selected in LLM settings is executed in-process as trusted local Python code and is intentionally not covered by the built-in hash pin. Selecting/saving a custom harness or generating with it requires the 3-step fat-finger confirmation first; selecting, creating, or merely typing a path does not execute the file. The 3-step rule-risk fat-finger guard always uses the verified built-in harness regardless of the selected generator harness.
- Fat-finger approvals ("허가 됨") are stored locally in `~/.config/organize-gui/approved_rules.json` (`0600`) keyed by the SHA-256 of the canonical rule content. Editing a rule revokes its approval. Approvals are a UX safety acknowledgement, not a security boundary against a local attacker who can edit app config/state files.
- Secret scanning and push protection are enabled on this public repository; commit history was also audited manually before publication (no secrets or personal data found).
