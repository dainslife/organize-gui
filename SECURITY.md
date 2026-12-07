# Security Policy

## Supported versions

Security fixes are applied to `main` and released in the newest tagged version. Older releases do not receive patches.

## Reporting a vulnerability

Please do **not** open a public issue for security reports.

- Preferred: open a **private** report via GitHub — if "Report a vulnerability" is available on this repository, use it.
- Otherwise: contact the repository owner (**gmu-d**) directly, e.g. via a GitHub issue with minimal detail asking for a private channel, or by email once established.

Please include: affected version/commit, reproduction steps, and impact. You can expect an initial response within 7 days.

## Scope

- `organize_gui` package code, `scripts/build_app.py`, and the macOS bundle launcher.
- Out of scope: the upstream [`organize` tool](https://github.com/tfeldmann/organize) (report there), and issues requiring a malicious local user (the app stores API keys at `~/.config/organize-gui/settings.json` with `chmod 600`; a local attacker with your user privileges can read them regardless).

## Notes

- LLM API keys are stored locally only (never in this repository) and sent to the configured LLM provider over HTTPS.
- Secret scanning and push protection are enabled on this public repository; commit history was also audited manually before publication (no secrets or personal data found).
