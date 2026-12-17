"""Unit tests for pure rule-list selection and batch transforms."""

from __future__ import annotations

import unittest

from organize_gui.rule_selection import (
    RuleSelection,
    bulk_enabled_value,
    click,
    duplicate_plan,
    focus_index,
    move_focus,
    move_order,
    right_click,
    select_all,
    selection_after_delete,
    selection_after_duplicate,
)


class TestClickSelection(unittest.TestCase):
    def test_plain_click_selects_only_that_rule(self) -> None:
        current = RuleSelection((1, 2), anchor=1, primary=2)
        result = click(current, 0, 4)
        self.assertEqual(result, RuleSelection((0,), 0, 0))

    def test_shift_click_selects_range_from_anchor(self) -> None:
        current = click(RuleSelection(), 1, 5)
        result = click(current, 3, 5, extend=True)
        self.assertEqual(result.selected, (1, 2, 3))
        self.assertEqual(result.anchor, 1)
        self.assertEqual(result.primary, 3)
        # Shift-clicking back above the anchor shrinks/flips the range.
        result = click(result, 0, 5, extend=True)
        self.assertEqual(result.selected, (0, 1))
        self.assertEqual(result.anchor, 1)
        self.assertEqual(result.primary, 0)

    def test_cmd_click_toggles_individual_rules(self) -> None:
        current = click(RuleSelection(), 0, 5)
        current = click(current, 2, 5, toggle=True)
        current = click(current, 4, 5, toggle=True)
        self.assertEqual(current.selected, (0, 2, 4))
        self.assertEqual(current.primary, 4)
        # Toggling the primary off falls back without losing the rest.
        current = click(current, 4, 5, toggle=True)
        self.assertEqual(current.selected, (0, 2))
        self.assertIn(current.primary, current.selected)
        self.assertIn(current.anchor, current.selected)
        # Toggling the last selected rule off yields the whole-config state.
        current = click(click(RuleSelection(), 1, 5), 1, 5, toggle=True)
        self.assertTrue(current.empty)
        self.assertIsNone(current.primary)
        self.assertIsNone(current.anchor)

    def test_cmd_click_after_shift_keeps_anchor_on_new_row(self) -> None:
        current = click(click(RuleSelection(), 1, 5), 3, 5, extend=True)
        current = click(current, 4, 5, toggle=True)
        self.assertEqual(current.selected, (1, 2, 3, 4))
        self.assertEqual(current.anchor, 4)
        self.assertEqual(current.primary, 4)

    def test_right_click_preserves_selection_inside_and_collapses_outside(self) -> None:
        current = click(click(RuleSelection(), 1, 5), 3, 5, extend=True)
        self.assertEqual(right_click(current, 2, 5), current)
        collapsed = right_click(current, 0, 5)
        self.assertEqual(collapsed, RuleSelection((0,), 0, 0))

    def test_select_all_and_sanitize(self) -> None:
        current = RuleSelection((2,), anchor=2, primary=2)
        self.assertEqual(select_all(current, 4).selected, (0, 1, 2, 3))
        self.assertEqual(select_all(RuleSelection(), 3).primary, 0)
        self.assertEqual(select_all(RuleSelection(), 0), RuleSelection())
        self.assertEqual(
            RuleSelection((0, 9), anchor=9, primary=9).sanitized(3),
            RuleSelection((0,), 0, 0),
        )
        self.assertEqual(RuleSelection((5,), 5, 5).sanitized(3), RuleSelection())

    def test_keyboard_focus_and_shift_extension(self) -> None:
        current = move_focus(RuleSelection(), 1, 4)
        self.assertEqual(current, RuleSelection((0,), 0, 0))
        current = move_focus(current, 1, 4)
        self.assertEqual(current, RuleSelection((1,), 1, 1))
        extended = move_focus(RuleSelection((0,), 0, 0), 2, 4, extend=True)
        self.assertEqual(extended.selected, (0, 1, 2))
        self.assertEqual(extended.anchor, 0)
        self.assertEqual(extended.primary, 2)
        self.assertEqual(focus_index(extended, 3, 4, extend=True).selected, (0, 1, 2, 3))


class TestBatchTransforms(unittest.TestCase):
    def test_bulk_toggle_enables_unless_all_enabled(self) -> None:
        self.assertFalse(bulk_enabled_value([True, True]))
        self.assertTrue(bulk_enabled_value([True, False]))
        self.assertTrue(bulk_enabled_value([False, False]))

    def test_duplicate_plan_inserts_after_each_original(self) -> None:
        positions, copies = duplicate_plan(RuleSelection((0, 2), 0, 0), 4)
        self.assertEqual(positions, [1, 4])
        self.assertEqual(copies, [1, 4])
        selection = selection_after_duplicate(copies)
        self.assertEqual(selection.selected, (1, 4))
        self.assertEqual(selection.primary, 1)
        self.assertEqual(duplicate_plan(RuleSelection(), 4), ([], []))

    def test_delete_selection_chooses_nearest_remaining_rule(self) -> None:
        self.assertEqual(
            selection_after_delete(RuleSelection((1, 3), 1, 1), 5),
            RuleSelection((1,), 1, 1),
        )
        self.assertEqual(
            selection_after_delete(RuleSelection((2, 3), 2, 2), 4),
            RuleSelection((1,), 1, 1),
        )
        self.assertEqual(selection_after_delete(RuleSelection((0,), 0, 0), 1), RuleSelection())

    def _rules(self) -> list[str]:
        return ["A", "B", "C", "D"]

    def test_move_single_rule_down_and_up(self) -> None:
        rules = self._rules()
        order, selection = move_order(RuleSelection((0,), 0, 0), 1, 4)
        rules = [rules[i] for i in order]
        self.assertEqual(rules, ["B", "A", "C", "D"])
        self.assertEqual(selection, RuleSelection((1,), 1, 1))
        order, selection = move_order(selection, -1, 4)
        rules = [rules[i] for i in order]
        self.assertEqual(rules, ["A", "B", "C", "D"])
        self.assertEqual(selection, RuleSelection((0,), 0, 0))

    def test_move_contiguous_block_moves_as_a_block(self) -> None:
        order, selection = move_order(RuleSelection((0, 1), 0, 0), 1, 4)
        self.assertEqual([self._rules()[i] for i in order], ["C", "A", "B", "D"])
        self.assertEqual(selection.selected, (1, 2))
        self.assertEqual(selection.primary, 1)

    def test_move_noncontiguous_selection_shifts_each_rule(self) -> None:
        order, selection = move_order(RuleSelection((0, 2), 0, 0), 1, 4)
        self.assertEqual([self._rules()[i] for i in order], ["B", "A", "D", "C"])
        self.assertEqual(selection.selected, (1, 3))

    def test_move_stops_at_boundary_without_dirtying_order(self) -> None:
        identity, selection = move_order(RuleSelection((2, 3), 0, 0), 1, 4)
        self.assertEqual(identity, (0, 1, 2, 3))
        self.assertEqual(selection.selected, (2, 3))
        self.assertEqual(move_order(RuleSelection((0,), 0, 0), -1, 4)[0], (0, 1, 2, 3))

    def test_move_primary_follows_its_rule(self) -> None:
        selection = RuleSelection((1, 2), anchor=1, primary=2)
        order, moved = move_order(selection, 1, 4)
        self.assertEqual([self._rules()[i] for i in order], ["A", "D", "B", "C"])
        self.assertEqual(moved.selected, (2, 3))
        self.assertEqual(moved.primary, 3)
        self.assertEqual(moved.anchor, 2)


if __name__ == "__main__":
    unittest.main()
