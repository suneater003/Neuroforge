"""
Real-time EMG pipeline worker (acquisition -> DSP -> classifier -> UDP).

Runs on a dedicated thread with a monotonic deadline scheduler so that acquisition,
feature extraction, gesture classification and UDP transmission are independent of
Pygame rendering speed. The renderer only reads the latest published snapshot.

Scheduling rules:
  * Acquisition advances by the real elapsed monotonic time (exact 1000 Hz sample count
    through the generator's accumulator). A stall longer than MAX_ACQ_STEP_SEC is clipped
    and counted in `acquisition_gaps` instead of generating a catch-up burst.
  * DSP + classifier run at DSP_RATE_HZ on fixed deadlines; if the worker falls more than
    one period behind, the deadline is re-based (no burst of back-to-back ticks).
  * The UDP sender applies its own 20 Hz deadline scheduler; confirmed gesture events
    bypass it so no discrete event can be lost.
"""

import threading
import time
from typing import Any, Callable, Dict, Optional

DSP_RATE_HZ = 30.0
MAX_ACQ_STEP_SEC = 0.25


class EMGPipelineWorker:
    def __init__(self, source, dsp, classifier, scenario_ctrl, sender,
                 is_paused: Callable[[], bool] = lambda: False,
                 on_event: Optional[Callable[[Any], None]] = None,
                 dsp_rate_hz: float = DSP_RATE_HZ) -> None:
        self.source = source
        self.dsp = dsp
        self.classifier = classifier
        self.scenario_ctrl = scenario_ctrl
        self.sender = sender
        self.is_paused = is_paused
        self.on_event = on_event
        self.period = 1.0 / dsp_rate_hz

        # Guards source / DSP / classifier / scenario state. The UI thread must hold it
        # while handling events that mutate simulator parameters.
        self.lock = threading.RLock()
        self._snap_lock = threading.Lock()
        self._snapshot: Optional[Dict[str, Any]] = None
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

        # Diagnostics
        self.ticks = 0
        self.acquisition_gaps = 0
        self.samples_generated = 0
        self.tick_rate_hz = 0.0
        self.last_tick_duration_ms = 0.0
        self.max_tick_duration_ms = 0.0
        self._rate_t0 = time.perf_counter()
        self._rate_n = 0

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="EMGPipelineWorker", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)
        self._thread = None

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def snapshot(self) -> Optional[Dict[str, Any]]:
        with self._snap_lock:
            return self._snapshot

    # ------------------------------------------------------------------ processing
    def process_once(self, elapsed_sec: float) -> Dict[str, Any]:
        """One acquisition + DSP + classification + UDP step. Public for tests."""
        t0 = time.perf_counter()
        new_event = None
        with self.lock:
            if not self.is_paused():
                step = elapsed_sec
                if step > MAX_ACQ_STEP_SEC:
                    step = MAX_ACQ_STEP_SEC
                    self.acquisition_gaps += 1
                n = self.source.update(step)
                self.samples_generated += n
            raw = self.source.get_buffer()
            filtered, rectified, envelope, features, spectral = self.dsp.process(
                raw, is_signal_valid=self.source.signal_valid)
            gesture_state, new_event = self.classifier.process(
                features, timestamp=time.time(), signal_valid=self.source.signal_valid)
            scenario = self.scenario_ctrl.active_scenario
            signal_valid = self.source.signal_valid

        if self.sender.is_active():
            self.sender.send_features(features, scenario=scenario, gesture_state=gesture_state,
                                      new_event=new_event, signal_valid=signal_valid)
        if new_event is not None and self.on_event is not None:
            try:
                self.on_event(new_event)
            except Exception:
                pass

        snap = {
            "raw": raw, "filtered": filtered, "rectified": rectified, "envelope": envelope,
            "features": features, "spectral": spectral, "gesture_state": gesture_state,
            "new_event": new_event, "dsp_latency_ms": self.dsp.latest_latency_ms,
            "signal_valid": signal_valid, "scenario": scenario,
        }
        with self._snap_lock:
            self._snapshot = snap

        dur = (time.perf_counter() - t0) * 1000.0
        self.last_tick_duration_ms = dur
        self.max_tick_duration_ms = max(self.max_tick_duration_ms, dur)
        self.ticks += 1
        self._rate_n += 1
        now = time.perf_counter()
        if now - self._rate_t0 >= 1.0:
            self.tick_rate_hz = self._rate_n / (now - self._rate_t0)
            self._rate_n = 0
            self._rate_t0 = now
        return snap

    def _run(self) -> None:
        last_acq = time.perf_counter()
        next_due = last_acq
        while not self._stop.is_set():
            now = time.perf_counter()
            elapsed = now - last_acq
            last_acq = now
            try:
                self.process_once(elapsed)
            except Exception as exc:  # keep the service alive; surface the error
                print(f"[EMGPipelineWorker] tick error: {exc}")
            next_due += self.period
            now = time.perf_counter()
            if now - next_due > self.period:
                next_due = now + self.period  # re-base, never burst
            delay = next_due - now
            if delay > 0:
                # time.sleep uses a high-resolution waitable timer on Windows (Py 3.11+);
                # Event.wait is quantized to the ~15.6 ms system tick.
                time.sleep(delay)
