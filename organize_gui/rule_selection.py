"""Pure rule-list selection state and batch index transforms.

Kept free of Tk so modifier-click selection and batch duplicate/delete/move
behavior can be unit-tested on headless CI. The GUI owns the actual widget
highlight and calls these helpers to decide what to select or reorder.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class RuleSelection:
    """Selected rule indices (sorted), shift anchor and primary (editor) rule."""

    selected: tuple[int, ...] = ()
    anchor: int | None = None
    primary: int | None = None

    @property
    def count(self) -> int:
        return len(self.selected)

    @property
    def empty(self) -> bool:
        return not self.selected

    def __contains__(self, index: object) -> bool:
        return index in self.selected

    def sanitized(self, total: int) -> "RuleSelection":
        """Drop out-of-range indices after rules are replaced/removed."""
        selected = tuple(sorted({i for i in self.selected if 0 <= i < total}))
        if not selected:
            return RuleSelection()
        primary = self.primary if self.primary in selected else selected[0]
        anchor = self.anchor if self.anchor in selected else primary
        return RuleSelection(selected, anchor, primary)


def click(
    selection: RuleSelection,
    index: int,
    total: int,
    *,
    toggle: bool = False,
    extend: bool = False,
) -> RuleSelection:
    """Selection after clicking ``index``.

    * plain click collapses to that one rule,
    * Command/Ctrl click toggles it (anchor/primary follow the clicked row),
    * Shift click selects the range from the existing anchor (focus = clicked).
    """
    if total <= 0 or not (0 <= index < total):
        return selection.sanitized(total)
    current = selection.sanitized(total)

    if extend:
        anchor = current.anchor if current.anchor is not None else index
        lo, hi = sorted((anchor, index))
        return RuleSelection(tuple(range(lo, hi + 1)), anchor, index)

    if toggle:
        chosen = set(current.selected)
        if index in chosen:
            chosen.remove(index)
            if not chosen:
                return RuleSelection()
            remaining = tuple(sorted(chosen))
            anchor = current.anchor if current.anchor in remaining else remaining[0]
            primary = current.primary if current.primary in remaining else anchor
            return RuleSelection(remaining, anchor, primary)
        chosen.add(index)
        # The newly toggled row becomes the anchor so a following Shift click
        # extends from the last row the user explicitly picked.
        return RuleSelection(tuple(sorted(chosen)), index, index)

    return RuleSelection((index,), index, index)


def right_click(selection: RuleSelection, index: int, total: int) -> RuleSelection:
    """Right click keeps a multi-selection; an unselected row becomes selected."""
    current = selection.sanitized(total)
    if 0 <= index < total and index in current.selected:
        return current
    return click(current, index, total)


def select_all(selection: RuleSelection, total: int) -> RuleSelection:
    if total <= 0:
        return RuleSelection()
    current = selection.sanitized(total)
    primary = current.primary if current.primary is not None else 0
    anchor = current.anchor if current.anchor is not None else primary
    return RuleSelection(tuple(range(total)), anchor, primary)


def focus_index(
    selection: RuleSelection,
    index: int,
    total: int,
    *,
    extend: bool = False,
) -> RuleSelection:
    """Move keyboard focus to ``index`` (optionally extending from anchor)."""
    if total <= 0:
        return RuleSelection()
    index = max(0, min(total - 1, index))
    current = selection.sanitized(total)
    if extend:
        anchor = current.anchor
        if anchor is None:
            anchor = current.primary if current.primary is not None else index
        lo, hi = sorted((anchor, index))
        return RuleSelection(tuple(range(lo, hi + 1)), anchor, index)
    return RuleSelection((index,), index, index)


def move_focus(
    selection: RuleSelection,
    delta: int,
    total: int,
    *,
    extend: bool = False,
) -> RuleSelection:
    """Arrow-key navigation; Shift+Arrow extends the selection."""
    if total <= 0:
        return RuleSelection()
    current = selection.sanitized(total)
    if current.primary is not None:
        base = current.primary
    elif current.anchor is not None:
        base = current.anchor
    else:
        # With nothing selected, the first arrow press lands on the first or
        # last rule; later presses move from there.
        first = 0 if delta >= 0 else total - 1
        return RuleSelection((first,), first, first)
    if extend and current.anchor is None:
        current = RuleSelection((base,), base, base)
    return focus_index(current, base + delta, total, extend=extend)


def bulk_enabled_value(states: Sequence[bool]) -> bool:
    """Bulk toggle target: all enabled -> disable all; otherwise enable all."""
    return not all(states)


def duplicate_plan(selection: RuleSelection, total: int) -> tuple[list[int], list[int]]:
    """Return ``(insert_positions, copy_indices)`` for duplicating a selection.

    Copies are inserted immediately after their originals; positions account
    for earlier insertions shifting later rules. Both lists are ascending.
    """
    selected = selection.sanitized(total).selected
    positions: list[int] = []
    copies: list[int] = []
    offset = 0
    for index in selected:
        position = index + 1 + offset
        positions.append(position)
        copies.append(position)
        offset += 1
    return positions, copies


def selection_after_duplicate(copies: Sequence[int]) -> RuleSelection:
    if not copies:
        return RuleSelection()
    selected = tuple(copies)
    return RuleSelection(selected, selected[0], selected[0])


def selection_after_delete(selection: RuleSelection, total: int) -> RuleSelection:
    """Selection after removing the selected indices (single nearest rule)."""
    selected = selection.sanitized(total).selected
    if not selected:
        return selection.sanitized(total)
    remaining = total - len(selected)
    if remaining <= 0:
        return RuleSelection()
    primary = min(selected[0], remaining - 1)
    return RuleSelection((primary,), primary, primary)


def move_order(
    selection: RuleSelection,
    delta: int,
    total: int,
) -> tuple[tuple[int, ...], RuleSelection]:
    """Move selected rules by ``delta`` slots, preserving relative order.

    Returns ``(order, new_selection)`` where ``order[new_pos] = old_index``.
    ``delta`` is typically +1 (down) or -1 (up); larger steps repeat the
    one-slot move. Selected rules that hit a boundary or a selected neighbor
    without room stay put.
    """
    current = selection.sanitized(total)
    identity = tuple(range(total))
    if total <= 0 or current.empty or delta == 0:
        return identity, current

    order = list(range(total))
    selected = set(current.selected)
    step = 1 if delta > 0 else -1
    for _ in range(abs(delta)):
        moved = False
        positions = sorted(selected, reverse=step > 0)
        for position in positions:
            target = position + step
            if 0 <= target < total and target not in selected:
                order[position], order[target] = order[target], order[position]
                selected.remove(position)
                selected.add(target)
                moved = True
        if not moved:
            break

    def new_position(old: int | None) -> int | None:
        if old is None:
            return None
        return order.index(old) if old in order else None

    new_primary = new_position(current.primary)
    if new_primary is None or new_primary not in selected:
        new_primary = new_position(current.anchor)
    if new_primary is None or new_primary not in selected:
        new_primary = min(selected) if selected else None
    new_anchor = new_position(current.anchor)
    if new_anchor is None or new_anchor not in selected:
        new_anchor = new_primary
    return tuple(order), RuleSelection(tuple(sorted(selected)), new_anchor, new_primary)
