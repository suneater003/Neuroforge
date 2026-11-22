"""
Real-time EEG pipeline worker (acquisition -> DSP -> UDP) on a dedicated thread.

Same scheduling contract as the EMG worker:
  * Acquisition advances by real elapsed monotonic time (exact 256 Hz sample count via the
    generator's accumulator). Stalls longer than MAX_ACQ_STEP_SEC are clipped and counted
    (`acquisition_gaps`) rather than producing a catch-up burst.
  * DSP runs on fixed 30 Hz deadlines; the deadline is re-based if more than one period late.
  * The UDP sender applies its own 20 Hz monotonic deadline scheduler.
The Pygame dashboard only renders the latest published snapshot.
"""

import threading
import time
from typing import Any, Callable, Dict, Optional

from config import CHANNEL_NAMES

DSP_RATE_HZ = 30.0
MAX_ACQ_STEP_SEC = 0.25


class EEGPipelineWorker:
    def __init__(self, source, dsp, sender,
                 acquisition_enabled: Callable[[], bool] = lambda: True,
                 dsp_rate_hz: float = DSP_RATE_HZ) -> None:
        self.source = source
        self.dsp = dsp
        self.sender = sender
        self.acquisition_enabled = acquisition_enabled
        self.period = 1.0 / dsp_rate_hz
        self.lock = threading.RLock()
        self._snap_lock = threading.Lock()
        self._snapshot: Optional[Dict[str, Any]] = None
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.ticks = 0
        self.acquisition_gaps = 0
        self.samples_generated = 0
        self.tick_rate_hz = 0.0
        self.last_tick_duration_ms = 0.0
        self.max_tick_duration_ms = 0.0
        self._rate_t0 = time.perf_counter()
        self._rate_n = 0

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="EEGPipelineWorker", daemon=True)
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

    def process_once(self, elapsed_sec: float) -> Dict[str, Any]:
        t0 = time.perf_counter()
        with self.lock:
            if self.acquisition_enabled() and elapsed_sec > 0:
                step = elapsed_sec
                if step > MAX_ACQ_STEP_SEC:
                    step = MAX_ACQ_STEP_SEC
                    self.acquisition_gaps += 1
                self.samples_generated += self.source.update(step)
            raw = self.source.get_buffer()
            filtered, metrics = self.dsp.process(raw)

        if self.sender.is_active():
            ch = {name: float(metrics["channel_activities"][i]) for i, name in enumerate(CHANNEL_NAMES)}
            self.sender.send_metrics(ch, metrics)

        snap = {"raw": raw, "filtered": filtered, "metrics": metrics}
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
            except Exception as exc:
                print(f"[EEGPipelineWorker] tick error: {exc}")
            next_due += self.period
            now = time.perf_counter()
            if now - next_due > self.period:
                next_due = now + self.period
            delay = next_due - now
            if delay > 0:
                time.sleep(delay)
