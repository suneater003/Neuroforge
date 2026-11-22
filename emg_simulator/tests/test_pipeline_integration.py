"""
Regression tests for the full synthetic EMG chain (generator -> DSP -> classifier) and for
the real-time scheduling of the pipeline worker / UDP sender.

Unlike test_classifier.py (idealised feature inputs), these run the real signal chain at
the production 30 Hz processing cadence, which is where the original DOUBLE CLENCH
scenario failed (Phase 1.5).
"""

import os
import socket
import sys
import threading
import time
import unittest
from collections import Counter

pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

from config import SAMPLE_RATE_HZ
from emg_generator import SyntheticEMGSource
from gesture_classifier import GestureClassifier
from pipeline_worker import EMGPipelineWorker
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender

DSP_DT = 1.0 / 30.0


def run_chain(schedule, seed=7):
    """schedule: list of (duration_s, scenario_key). Returns list of (t, event_name)."""
    src = SyntheticEMGSource(seed=seed) if "seed" in SyntheticEMGSource.__init__.__code__.co_varnames else SyntheticEMGSource()
    src.start()
    dsp = SignalProcessingPipeline(sample_rate=SAMPLE_RATE_HZ)
    cls = GestureClassifier()
    scen = ScenarioController(src)
    t = 0.0
    events = []
    src.update(1.0)  # prime buffers
    for dur, key in schedule:
        scen.apply_scenario(key)
        end = t + dur
        while t < end - 1e-9:
            src.update(DSP_DT)
            t += DSP_DT
            raw = src.get_buffer()
            _, _, _, feats, _ = dsp.process(raw, is_signal_valid=src.signal_valid)
            _, ev = cls.process(feats, timestamp=1_000_000.0 + t, signal_valid=src.signal_valid)
            if ev is not None:
                events.append((round(t, 3), ev.gesture))
    src.stop()
    return events


class TestSyntheticChain(unittest.TestCase):
    def test_double_clench_scenario_one_event_per_cycle(self):
        """Stock DOUBLE CLENCH scenario: exactly one DOUBLE_CLENCH per 3.2 s cycle."""
        cycles = 6
        events = run_chain([(2.0, "RELAXED"), (3.2 * cycles, "DOUBLE CLENCH"), (1.5, "RELAXED")])
        counts = Counter(e for _, e in events)
        self.assertEqual(counts["DOUBLE_CLENCH"], cycles, events)
        # The classifier emits HAND_CLENCH for the first pulse of each pair (by design);
        # nothing else may appear.
        self.assertEqual(counts["HAND_CLENCH"], cycles, events)
        self.assertEqual(set(counts) - {"DOUBLE_CLENCH", "HAND_CLENCH"}, set(), events)

    def test_rest_produces_no_events(self):
        events = run_chain([(20.0, "RELAXED")])
        self.assertEqual(events, [])

    def test_single_sustained_clench_produces_one_event(self):
        events = run_chain([(2.0, "RELAXED"), (0.9, "STRONG BOTH"), (2.5, "RELAXED")])
        self.assertEqual([e for _, e in events], ["HAND_CLENCH"], events)

    def test_isolated_flexor_and_extensor_pulses(self):
        events = run_chain([(2.0, "RELAXED"), (1.2, "LIGHT CONTRACTION"), (1.6, "RELAXED"),
                            (1.2, "EXTENSOR CONTRACTION"), (1.6, "RELAXED")])
        self.assertEqual([e for _, e in events], ["FLEXOR_ACTIVATION", "EXTENSOR_ACTIVATION"], events)


class _CaptureSender:
    def __init__(self):
        self.calls = []

    def is_active(self):
        return True

    def send_features(self, features, scenario, gesture_state=None, new_event=None, signal_valid=True):
        self.calls.append(time.perf_counter())
        return True


class TestRealTimeScheduling(unittest.TestCase):
    def test_worker_runs_at_30hz_independent_of_rendering(self):
        src = SyntheticEMGSource()
        src.start()
        sender = _CaptureSender()
        worker = EMGPipelineWorker(src, SignalProcessingPipeline(sample_rate=SAMPLE_RATE_HZ),
                                   GestureClassifier(), ScenarioController(src), sender)
        worker.start()
        time.sleep(3.0)
        worker.stop()
        src.stop()
        ticks = sender.calls
        rate = (len(ticks) - 1) / (ticks[-1] - ticks[0])
        self.assertGreater(rate, 27.0)
        self.assertLess(rate, 31.0)
        gaps = [b - a for a, b in zip(ticks, ticks[1:])]
        self.assertGreater(min(gaps), 0.015, "burst of back-to-back ticks detected")
        # Acquisition must track real time: ~1000 samples per second.
        self.assertAlmostEqual(worker.samples_generated / 3.0, SAMPLE_RATE_HZ, delta=80)

    def test_sender_deadline_scheduler_reaches_20hz_from_30hz_calls(self):
        from data_models import ChannelFeatures
        port = 5028
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        rx.bind(("127.0.0.1", port))
        rx.settimeout(0.2)
        received = []

        def drain():
            while True:
                try:
                    rx.recvfrom(4096)
                    received.append(time.perf_counter())
                except socket.timeout:
                    if stop.is_set():
                        break
                except OSError:
                    break
        stop = threading.Event()
        th = threading.Thread(target=drain, daemon=True)
        th.start()
        sender = UDPSender(host="127.0.0.1", port=port, rate_hz=20)
        sender.start()
        f = {"forearm_flexor": ChannelFeatures(0, 0, 0, 0, 0, 0, 0.1),
             "forearm_extensor": ChannelFeatures(0, 0, 0, 0, 0, 0, 0.1)}
        t_end = time.perf_counter() + 3.0
        nxt = time.perf_counter()
        while time.perf_counter() < t_end:
            sender.send_features(f, scenario="RELAXED")
            nxt += DSP_DT
            time.sleep(max(0.0, nxt - time.perf_counter()))
        sender.stop()
        stop.set()
        th.join(1.0)
        rx.close()
        rate = len(received) / 3.0
        self.assertGreater(rate, 18.5, rate)
        self.assertLess(rate, 21.0, rate)


if __name__ == "__main__":
    unittest.main()
