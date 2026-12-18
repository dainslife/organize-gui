# 0001 — The fat-finger guard always asks three times

- Status: accepted
- Date: 2026-12-18

## Context

The fat-finger guard (`organize_gui/ui/guard.py`) shows three consecutive
No-default confirmations before a dangerous rule (permanent loss or ruinous
scope, as judged by the verified built-in harness) is created, saved, run or
scheduled, and before a user-authored harness is executed.

A code review suggested reducing warning fatigue, e.g. warning on save only for
rules that changed, or merging the save and run warnings.

## Decision

The guard is **always exactly three warnings**. Its count and its triggers are
not reduced, scoped down or merged, even when that means the user sees the
warning more than once in one flow (for example, save then run).

What may change is the *information* in a warning — for example, the save
warning now says when an active launchd schedule will run the rule unattended,
and the rule list marks rules that will trigger the guard with ⚠. Neither
changes when or how often the guard fires.

Approval (`[Approved]`, `fatfinger.py`) remains the only way a rule stops
triggering the guard: it is granted by confirming a real execution and revoked
by any content edit.

## Consequences

- Proposals to cut the number of confirmations should be declined with a
  reference to this ADR.
- Tests assert exactly three `askyesno` calls with `default=NO` per guarded
  action (`tests/test_gui_fatfinger.py`, `tests/test_review_regressions.py`).
