"""cu_confirm input event classification: physical vs synthetic.

Windows low-level hooks flag injected events: LLKHF_INJECTED (0x10) and
LLKHF_LOWER_INJECTED (0x02) for keyboard; LLMHF_INJECTED (0x01) and
LLMHF_LOWER_INJECTED (0x02) for mouse. Only non-injected events count as
physical human input. Synthetic events (SendInput, keybd_event, pynput,
MCP-driven automation) must never approve.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "extensions" / "computer-use"))

import cu_confirm


class TestEventClassification(unittest.TestCase):
    def test_physical_keyboard(self):
        self.assertTrue(cu_confirm.is_physical_key(flags=0x00))

    def test_injected_keyboard_rejected(self):
        self.assertFalse(cu_confirm.is_physical_key(flags=0x10))
        self.assertFalse(cu_confirm.is_physical_key(flags=0x02))
        self.assertFalse(cu_confirm.is_physical_key(flags=0x12))

    def test_physical_mouse(self):
        self.assertTrue(cu_confirm.is_physical_mouse(flags=0x00))

    def test_injected_mouse_rejected(self):
        self.assertFalse(cu_confirm.is_physical_mouse(flags=0x01))
        self.assertFalse(cu_confirm.is_physical_mouse(flags=0x02))
        self.assertFalse(cu_confirm.is_physical_mouse(flags=0x03))

    def test_extended_keyflag_still_physical(self):
        # LLKHF_EXTENDED (0x01) is a physical-key attribute, not injection
        self.assertTrue(cu_confirm.is_physical_key(flags=0x01))


class TestApprovalLogic(unittest.TestCase):
    def test_approve_requires_physical_yes(self):
        events = [
            {"kind": "key", "vk": ord("Y"), "injected": True, "t": 1.0},
        ]
        self.assertFalse(cu_confirm.evaluate_approval(events, timeout_t=2.0))

    def test_physical_yes_approves(self):
        events = [
            {"kind": "key", "vk": ord("Y"), "injected": False, "t": 1.0},
        ]
        self.assertTrue(cu_confirm.evaluate_approval(events, timeout_t=2.0))

    def test_physical_no_denies(self):
        events = [
            {"kind": "key", "vk": ord("N"), "injected": False, "t": 1.0},
        ]
        self.assertFalse(cu_confirm.evaluate_approval(events, timeout_t=2.0))

    def test_physical_escape_denies(self):
        events = [
            {"kind": "key", "vk": 0x1B, "injected": False, "t": 1.0},
        ]
        self.assertFalse(cu_confirm.evaluate_approval(events, timeout_t=2.0))

    def test_empty_events_timeout_denies(self):
        self.assertFalse(cu_confirm.evaluate_approval([], timeout_t=2.0))

    def test_injected_yes_then_physical_yes_approves_on_physical_only(self):
        # the injected yes is ignored; only the physical one counts
        events = [
            {"kind": "key", "vk": ord("Y"), "injected": True, "t": 1.0},
            {"kind": "key", "vk": ord("Y"), "injected": False, "t": 1.5},
        ]
        self.assertTrue(cu_confirm.evaluate_approval(events, timeout_t=2.0))

    def test_physical_mouse_click_in_button_rect_approves(self):
        events = [
            {"kind": "mouse", "event": "lbd", "x": 110, "y": 210, "injected": False, "t": 1.0},
            {"kind": "mouse", "event": "lbu", "x": 110, "y": 210, "injected": False, "t": 1.05},
        ]
        rect = (100, 200, 160, 230)
        self.assertTrue(cu_confirm.evaluate_approval(events, timeout_t=2.0, approve_rect=rect))

    def test_injected_click_in_rect_never_approves(self):
        events = [
            {"kind": "mouse", "event": "lbd", "x": 110, "y": 210, "injected": True, "t": 1.0},
            {"kind": "mouse", "event": "lbu", "x": 110, "y": 210, "injected": True, "t": 1.05},
        ]
        rect = (100, 200, 160, 230)
        self.assertFalse(cu_confirm.evaluate_approval(events, timeout_t=2.0, approve_rect=rect))

    def test_physical_click_outside_rect_does_not_approve(self):
        events = [
            {"kind": "mouse", "event": "lbd", "x": 500, "y": 500, "injected": False, "t": 1.0},
        ]
        rect = (100, 200, 160, 230)
        self.assertFalse(cu_confirm.evaluate_approval(events, timeout_t=2.0, approve_rect=rect))


if __name__ == "__main__":
    unittest.main()
