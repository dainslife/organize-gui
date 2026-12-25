"""3-step fat-finger guard: risk lookup, approvals and confirmations.

Mixed into :class:`organize_gui.gui.OrganizeGUI`; methods use its widgets
and state through ``self``.
"""

from __future__ import annotations

from pathlib import Path
from tkinter import messagebox
from typing import Any

from organize_gui.fatfinger import (
    approve_rule,
    is_approved,
    save_approvals,
)
from organize_gui.harness_runtime import assess_rule_risk
from organize_gui.i18n import tr
from organize_gui.scheduler_launchd import is_launchd_loaded




class FatFingerGuardMixin:
    def _catastrophic_rules(
        self, rules: list[Any], *, enabled_only: bool = False
    ) -> list[tuple[dict[str, Any], Any]]:
        out: list[tuple[dict[str, Any], Any]] = []
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            if enabled_only and rule.get("enabled", True) is False:
                continue
            assessment = assess_rule_risk(rule, home=Path.home())
            if assessment.catastrophic:
                out.append((rule, assessment))
        return out

    def _unapproved_dangerous_rules(
        self, rules: list[Any], *, enabled_only: bool = False
    ) -> list[tuple[dict[str, Any], Any]]:
        return [
            (rule, assessment)
            for rule, assessment in self._catastrophic_rules(rules, enabled_only=enabled_only)
            if not is_approved(rule, self.approvals)
        ]

    def _approve_rules(self, dangerous: list[tuple[dict[str, Any], Any]]) -> bool:
        """Mark rules approved after a confirmed execution and show the tag."""
        changed = False
        for rule, _assessment in dangerous:
            if approve_rule(rule, self.approvals):
                changed = True
        if changed:
            try:
                save_approvals(self._approvals_path, self.approvals)
            except Exception:  # noqa: BLE001 — approval still applies this session
                pass
            self._refresh_rule_list()
        return changed

    def _confirm_three_warnings(
        self, details: str, context_key: str, *, extra_note: str = ""
    ) -> bool:
        """Show three consecutive No-default confirmations; any cancel aborts."""
        if extra_note:
            details = (details + "\n\n" + extra_note).strip()
        title = tr(self.lang, "danger_title")
        context = tr(self.lang, context_key)
        for step in (1, 2, 3):
            body = tr(self.lang, "danger_body", context=context, step=step, details=details)
            if not messagebox.askyesno(
                title,
                body,
                icon=messagebox.WARNING,
                default=messagebox.NO,
            ):
                return False
        return True

    def _confirm_catastrophic_rules(
        self,
        dangerous: list[tuple[dict[str, Any], Any]],
        context_key: str,
        *,
        extra_note: str = "",
    ) -> bool:
        if not dangerous:
            return True
        lines: list[str] = []
        for rule, assessment in dangerous:
            name = str(rule.get("name") or "Rule")
            lines.append(f"• {name}")
            if assessment.permanent_loss:
                lines.append(tr(self.lang, "danger_permanent_heading"))
                for code in assessment.permanent_loss:
                    lines.append("  - " + tr(self.lang, f"danger_reason_{code}"))
            if assessment.other_catastrophic:
                lines.append(tr(self.lang, "danger_other_heading"))
                for code in assessment.other_catastrophic:
                    lines.append("  - " + tr(self.lang, f"danger_reason_{code}"))
            lines.append("")
        return self._confirm_three_warnings(
            "\n".join(lines).rstrip(), context_key, extra_note=extra_note
        )

    def _confirm_custom_harness(self, path: str) -> bool:
        """3-step fat-finger warning before executing a user-authored harness."""
        details = (
            f"• {tr(self.lang, 'harness_custom_radio')}: {path or '-'}\n"
            + tr(self.lang, "danger_reason_custom_harness")
        )
        return self._confirm_three_warnings(details, "danger_context_custom")

    def _guard_created_rules(self, rules: list[Any]) -> bool:
        """Warn on every creation of a dangerous, not-yet-approved rule."""
        dangerous = self._unapproved_dangerous_rules(rules)
        if not dangerous:
            return True
        return self._confirm_catastrophic_rules(dangerous, "danger_context_create")

    def _confirm_for_run(
        self, rules: list[Any], *, extra_note: str = ""
    ) -> tuple[bool, bool]:
        """Warn for unapproved dangerous rules and approve them on confirmation.

        Returns (allowed, had_danger). An already-approved dangerous rule has
        no fat-finger guard, so ``had_danger`` is False and the normal single
        run confirmation still applies.
        """
        dangerous = self._unapproved_dangerous_rules(rules, enabled_only=True)
        if not dangerous:
            return True, False
        allowed = self._confirm_catastrophic_rules(
            dangerous, "danger_context_run", extra_note=extra_note
        )
        if allowed:
            # The user confirmed a real execution: attach "[허가 됨]" so future
            # fat-finger checks skip this exact rule content.
            self._approve_rules(dangerous)
        return allowed, True

    def _simulation_hazard_rules(self, rules: list[Any]) -> list[tuple[dict[str, Any], Any]]:
        """Unapproved rules that can execute code or have side effects in simulate mode."""
        hazards: list[tuple[dict[str, Any], Any]] = []
        for rule in rules:
            if not isinstance(rule, dict) or rule.get("enabled", True) is False:
                continue
            if is_approved(rule, self.approvals):
                continue
            assessment = assess_rule_risk(rule, home=Path.home())
            # Filters and templates are evaluated in simulations too.
            if {"python_filter", "unsafe_template"} & set(assessment.permanent_loss):
                hazards.append((rule, assessment))
                continue
            for action in rule.get("actions") or []:
                if not isinstance(action, dict) or len(action) != 1:
                    continue
                name, value = next(iter(action.items()))
                if (
                    name in {"shell", "python"}
                    and isinstance(value, dict)
                    and bool(value.get("run_in_simulation"))
                ):
                    hazards.append((rule, assessment))
                    break
        return hazards

    def _schedule_note(self, dangerous: list[tuple[dict[str, Any], Any]]) -> str:
        """Extra warning text when launchd will run saved rules unattended.

        Only adds information to the 3-step warning; it never changes how
        many confirmations are required.
        """
        if not any(rule.get("enabled", True) is not False for rule, _ in dangerous):
            return ""
        return tr(self.lang, "danger_schedule_note") if is_launchd_loaded() else ""

    def _confirm_for_schedule(self, rules: list[Any]) -> bool:
        dangerous = self._unapproved_dangerous_rules(rules, enabled_only=True)
        if not dangerous:
            return True
        return self._confirm_catastrophic_rules(dangerous, "danger_context_schedule")
