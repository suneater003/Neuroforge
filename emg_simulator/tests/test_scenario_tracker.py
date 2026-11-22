"""
Unit tests for ui_kit.ScenarioTracker (identical copy in eeg_simulator/ui_kit.py): a scenario
change may only be shown as APPLIED from a pipeline snapshot that reports the requested
scenario with a command sequence number covering the request.
"""
import os
import sys
import unittest

os.environ["SDL_VIDEODRIVER"] = "dummy"
pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

import ui_kit as K


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def tracker(initial="RELAXED"):
    tr = K.ScenarioTracker(initial)
    clk = Clock()
    tr._t = clk
    tr.t_request = clk.t
    return tr, clk


class TestScenarioTracker(unittest.TestCase):
    def test_click_alone_never_applies(self):
        tr, clk = tracker()
        tr.feedback("RELAXED", 0)
        self.assertEqual(tr.state, "APPLIED")
        tr.request("STRONG BOTH", seq=5, source="mouse")
        self.assertEqual(tr.state, "SELECTED")
        # snapshot still shows the old scenario -> applying, not applied
        tr.feedback("RELAXED", 4)
        self.assertEqual(tr.state, "APPLYING")
        # right scenario but an older command sequence (stale snapshot) -> still applying
        tr.feedback("STRONG BOTH", 4)
        self.assertEqual(tr.state, "APPLYING")
        tr.feedback("STRONG BOTH", 5)
        self.assertEqual(tr.state, "APPLIED")
        self.assertEqual(tr.applied, "STRONG BOTH")
        self.assertIn(("SCENARIO APPLIED: STRONG BOTH", False), tr.notices)

    def test_timeout_then_late_ack(self):
        tr, clk = tracker()
        tr.feedback("RELAXED", 0)
        tr.request("DOUBLE CLENCH", seq=1)
        clk.t += 1.0
        tr.feedback("RELAXED", 0)
        self.assertEqual(tr.state, "APPLYING")
        clk.t += 1.5
        tr.feedback("RELAXED", 0)
        self.assertEqual(tr.state, "TIMEOUT")
        self.assertTrue(any(err for _, err in tr.notices))
        tr.feedback("DOUBLE CLENCH", 1)
        self.assertEqual(tr.state, "APPLIED")
        self.assertTrue(tr.notices[-1][0].endswith("(late)"))

    def test_no_snapshot_times_out(self):
        tr, clk = tracker()
        tr.request("SIGNAL LOSS", seq=1)
        clk.t += 2.5
        tr.feedback(None, None)
        self.assertEqual(tr.state, "TIMEOUT")

    def test_external_change_detected(self):
        tr, clk = tracker()
        tr.feedback("RELAXED", 3)
        tr.feedback("STRONG BOTH", 3)    # changed by the control port, not the dashboard
        self.assertEqual(tr.state, "APPLIED")
        self.assertEqual(tr.applied, "STRONG BOTH")
        self.assertEqual(tr.source, "external")
        self.assertIn(("SCENARIO APPLIED (external): STRONG BOTH", False), tr.notices)

    def test_badge_and_icons_are_text(self):
        tr, clk = tracker()
        tr.request("CUSTOM", seq=0)
        self.assertEqual(tr.badge(), "› CUSTOM · SELECTED")
        tr.feedback("CUSTOM", 0)
        self.assertEqual(tr.badge(), "CUSTOM · APPLIED")


if __name__ == "__main__":
    unittest.main()
