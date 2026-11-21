"""
Automated Unit Tests for the EMG Gesture Classifier Layer.
Verifies all 10 requirements from Section 12:
- TEST 1: Both channels low -> REST
- TEST 2: Flexor high / extensor low -> FLEXOR_ACTIVATION
- TEST 3: Extensor high / flexor low -> EXTENSOR_ACTIVATION
- TEST 4: Both channels high simultaneously -> HAND_CLENCH
- TEST 5: Two distinct clench pulses -> DOUBLE_CLENCH
- TEST 6: One long clench -> HAND_CLENCH (NOT DOUBLE_CLENCH)
- TEST 7: Signal fluctuating around threshold -> Hysteresis prevents chatter
- TEST 8: Signal loss -> UNKNOWN (signal_valid = False)
- TEST 9: No duplicate events during one sustained gesture
- TEST 10: Cooldown prevents rapid repeated events
"""

import os
import sys
import unittest

# Ensure emg_simulator package path is present
pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

from data_models import ChannelFeatures, ClassifierState, GestureClass
from gesture_classifier import GestureClassifier


def make_features(flexor_act: float, extensor_act: float) -> dict:
    """Helper to create synthetic ChannelFeatures."""
    return {
        "forearm_flexor": ChannelFeatures(
            raw=flexor_act * 100.0,
            filtered=flexor_act * 100.0,
            rectified=flexor_act * 100.0,
            envelope=flexor_act * 100.0,
            rms=flexor_act * 120.0,
            mav=flexor_act * 90.0,
            activation=flexor_act,
        ),
        "forearm_extensor": ChannelFeatures(
            raw=extensor_act * 100.0,
            filtered=extensor_act * 100.0,
            rectified=extensor_act * 100.0,
            envelope=extensor_act * 100.0,
            rms=extensor_act * 120.0,
            mav=extensor_act * 90.0,
            activation=extensor_act,
        ),
    }


class TestGestureClassifier(unittest.TestCase):
    """Test suite verifying deterministic gesture classification, hysteresis, and debounce."""

    def setUp(self) -> None:
        self.classifier = GestureClassifier(
            on_thresh=0.35,
            off_thresh=0.20,
            rest_thresh=0.15,
            min_duration_ms=100.0,
            cooldown_ms=300.0,
            double_clench_max_interval_ms=700.0,
            double_clench_min_gap_ms=60.0,
        )

    def test_1_both_channels_low_is_rest(self) -> None:
        """TEST 1: Both channels low -> REST."""
        t = 1000.0
        # Feed 150 ms of quiet resting signal (flexor=0.04, extensor=0.04)
        for _ in range(15):
            t += 0.010
            state, event = self.classifier.process(make_features(0.04, 0.04), timestamp=t)

        self.assertEqual(state.current_gesture, GestureClass.REST.value)
        self.assertIsNone(event, "Rest should not emit an active command event.")
        self.assertGreaterEqual(state.confidence, 0.5)

    def test_2_flexor_high_is_flexor_activation(self) -> None:
        """TEST 2: Flexor high / extensor low -> FLEXOR_ACTIVATION."""
        t = 1000.0
        # 50 ms before confirmation (should not trigger yet)
        for _ in range(5):
            t += 0.010
            state, event = self.classifier.process(make_features(0.65, 0.05), timestamp=t)
        self.assertIsNone(event, "Must not confirm before min_duration_ms (100 ms).")

        # Advance past 100 ms debounce threshold
        confirmed_event = None
        for _ in range(8):
            t += 0.010
            state, ev = self.classifier.process(make_features(0.65, 0.05), timestamp=t)
            if ev is not None:
                confirmed_event = ev

        self.assertIsNotNone(confirmed_event)
        self.assertEqual(confirmed_event.gesture, GestureClass.FLEXOR_ACTIVATION.value)
        self.assertEqual(state.current_gesture, GestureClass.FLEXOR_ACTIVATION.value)

    def test_3_extensor_high_is_extensor_activation(self) -> None:
        """TEST 3: Extensor high / flexor low -> EXTENSOR_ACTIVATION."""
        t = 1000.0
        confirmed_event = None
        for _ in range(15):
            t += 0.010
            state, ev = self.classifier.process(make_features(0.05, 0.65), timestamp=t)
            if ev is not None:
                confirmed_event = ev

        self.assertIsNotNone(confirmed_event)
        self.assertEqual(confirmed_event.gesture, GestureClass.EXTENSOR_ACTIVATION.value)
        self.assertEqual(state.current_gesture, GestureClass.EXTENSOR_ACTIVATION.value)

    def test_4_both_channels_high_is_hand_clench(self) -> None:
        """TEST 4: Both channels high simultaneously -> HAND_CLENCH."""
        t = 1000.0
        confirmed_event = None
        for _ in range(15):
            t += 0.010
            state, ev = self.classifier.process(make_features(0.80, 0.78), timestamp=t)
            if ev is not None:
                confirmed_event = ev

        self.assertIsNotNone(confirmed_event)
        self.assertEqual(confirmed_event.gesture, GestureClass.HAND_CLENCH.value)
        self.assertEqual(state.current_gesture, GestureClass.HAND_CLENCH.value)

    def test_5_two_distinct_clenches_trigger_double_clench(self) -> None:
        """TEST 5: Two distinct clench pulses -> DOUBLE_CLENCH."""
        t = 1000.0
        events = []

        # 1. First Clench pulse: 140 ms
        for _ in range(14):
            t += 0.010
            _, ev = self.classifier.process(make_features(0.85, 0.82), timestamp=t)
            if ev:
                events.append(ev)

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].gesture, GestureClass.HAND_CLENCH.value)

        # 2. Release gap: 120 ms (exceeds min_gap_ms 60 ms and within max_interval 700 ms)
        for _ in range(12):
            t += 0.010
            _, ev = self.classifier.process(make_features(0.04, 0.04), timestamp=t)
            if ev:
                events.append(ev)

        self.assertEqual(len(events), 1, "Release gap must not emit an event.")

        # 3. Second Clench pulse: 140 ms
        for _ in range(14):
            t += 0.010
            state, ev = self.classifier.process(make_features(0.85, 0.82), timestamp=t)
            if ev:
                events.append(ev)

        # Second event must be confirmed as DOUBLE_CLENCH
        self.assertEqual(len(events), 2)
        self.assertEqual(events[1].gesture, GestureClass.DOUBLE_CLENCH.value)
        self.assertEqual(state.current_gesture, GestureClass.DOUBLE_CLENCH.value)

    def test_6_one_long_clench_is_not_double_clench(self) -> None:
        """TEST 6: One continuous long clench -> HAND_CLENCH (NOT DOUBLE_CLENCH)."""
        t = 1000.0
        events = []

        # Hold continuous high clench for 1000 ms (1.0 second) without releasing
        for _ in range(100):
            t += 0.010
            state, ev = self.classifier.process(make_features(0.85, 0.85), timestamp=t)
            if ev:
                events.append(ev)

        # Must generate exactly ONE event: HAND_CLENCH
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].gesture, GestureClass.HAND_CLENCH.value)
        self.assertNotEqual(state.current_gesture, GestureClass.DOUBLE_CLENCH.value)

    def test_7_hysteresis_prevents_rapid_chatter(self) -> None:
        """TEST 7: Signal fluctuating around threshold -> no rapid gesture chatter."""
        t = 1000.0
        # 1. Trigger initial flexor gesture (above on_thresh 0.35)
        for _ in range(14):
            t += 0.010
            self.classifier.process(make_features(0.45, 0.05), timestamp=t)

        self.assertEqual(self.classifier.current_gesture, GestureClass.FLEXOR_ACTIVATION)

        # 2. Oscillate between 0.25 and 0.32 (below ON 0.35, but above OFF 0.20)
        events_during_fluctuation = []
        for i in range(30):
            t += 0.010
            val = 0.25 if (i % 2 == 0) else 0.32
            state, ev = self.classifier.process(make_features(val, 0.05), timestamp=t)
            if ev:
                events_during_fluctuation.append(ev)
            # The active gesture MUST be preserved due to hysteresis (off_thresh = 0.20)
            self.assertEqual(
                state.current_gesture,
                GestureClass.FLEXOR_ACTIVATION.value,
                "Hysteresis should maintain active gesture above off_thresh!",
            )

        self.assertEqual(len(events_during_fluctuation), 0, "Fluctuation must not emit chatter events.")

    def test_8_signal_loss_returns_unknown(self) -> None:
        """TEST 8: Signal loss -> UNKNOWN (signal_valid = False)."""
        t = 1000.0
        state, ev = self.classifier.process(make_features(0.0, 0.0), timestamp=t, signal_valid=False)

        self.assertEqual(state.current_gesture, GestureClass.UNKNOWN.value)
        self.assertIsNone(ev)
        self.assertNotEqual(state.current_gesture, GestureClass.REST.value, "Signal loss must NOT be classified as REST.")

    def test_9_no_duplicate_events_during_sustained_gesture(self) -> None:
        """TEST 9: No duplicate events during one sustained gesture."""
        t = 1000.0
        events = []
        # Hold flexor for 800 ms
        for _ in range(80):
            t += 0.010
            _, ev = self.classifier.process(make_features(0.60, 0.05), timestamp=t)
            if ev:
                events.append(ev)

        self.assertEqual(len(events), 1, "Sustained gesture must emit exactly ONE event!")

    def test_10_cooldown_prevents_repeated_events(self) -> None:
        """TEST 10: Cooldown prevents immediate repeated events upon release."""
        t = 1000.0
        events = []

        # 1. Perform flexor contraction (140 ms)
        for _ in range(14):
            t += 0.010
            _, ev = self.classifier.process(make_features(0.60, 0.05), timestamp=t)
            if ev:
                events.append(ev)
        self.assertEqual(len(events), 1)

        # 2. Release flexor below off_thresh (10 ms) -> transitions to COOLDOWN (300 ms)
        t += 0.010
        self.classifier.process(make_features(0.04, 0.04), timestamp=t)
        self.assertEqual(self.classifier.current_state, ClassifierState.COOLDOWN)

        # 3. Immediately re-attempt contraction 80 ms later (within 300 ms cooldown)
        for _ in range(15):
            t += 0.010
            state, ev = self.classifier.process(make_features(0.60, 0.05), timestamp=t)
            if ev:
                events.append(ev)

        # Event count must still be 1 (second event blocked by cooldown)
        self.assertEqual(len(events), 1, "Cooldown refractory period must block premature repeated events.")


if __name__ == "__main__":
    unittest.main()
