"""
UDP Transmitter Module.
Streams processed real-time EEG feature packets as JSON to localhost (127.0.0.1:5005)
for consumption by external systems such as the Unity BCI Digital Twin.
"""

import json
import socket
import threading
import time
from typing import Dict, Optional

from config import CHANNEL_NAMES, UDP_HOST, UDP_PORT, UDP_TRANSMIT_RATE_HZ


class UDPSender:
    """Thread-safe, deadline-scheduled UDP transmitter for real-time BCI feature packets.

    Scheduling uses a monotonic clock (time.perf_counter). Each accepted send advances the
    next deadline by exactly one interval, so ~30 Hz DSP calls yield a true ~20 Hz average
    instead of being rounded down to every second call (15 Hz). If the caller falls more
    than one interval behind, the deadline is re-based (no catch-up bursts).
    """

    MAX_CONSECUTIVE_ERRORS = 25

    def __init__(self, host: str = UDP_HOST, port: int = UDP_PORT) -> None:
        self.host = host
        self.port = port
        self.interval_sec = 1.0 / UDP_TRANSMIT_RATE_HZ
        self._next_send_due = 0.0

        self._lock = threading.Lock()
        self._socket: Optional[socket.socket] = None
        self._active = False

        # Performance metrics
        self.packets_sent: int = 0
        self.bytes_sent: int = 0
        self.send_errors: int = 0
        self.socket_errors: int = 0
        self.consecutive_errors: int = 0
        self.last_error: str = ""
        self.last_successful_send_time: float = 0.0
        self.current_packet_rate: float = 0.0
        self._rate_window_start = time.perf_counter()
        self._rate_counter: int = 0

    def start(self) -> bool:
        """Initialize UDP socket and start streaming."""
        with self._lock:
            if self._active:
                return True
            try:
                self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                self._active = True
                self.packets_sent = 0
                self.bytes_sent = 0
                self.send_errors = 0
                self.socket_errors = 0
                self.consecutive_errors = 0
                self.last_error = ""
                self.last_successful_send_time = 0.0
                self.current_packet_rate = 0.0
                self._next_send_due = 0.0
                self._rate_window_start = time.perf_counter()
                self._rate_counter = 0
                return True
            except Exception as e:
                print(f"[UDPSender] Error initializing socket: {e}")
                self.last_error = str(e)
                self._active = False
                if self._socket is not None:
                    try:
                        self._socket.close()
                    except OSError:
                        pass
                self._socket = None
                return False

    def stop(self) -> None:
        """Stop streaming and close socket."""
        with self._lock:
            self._active = False
            self.current_packet_rate = 0.0
            if self._socket is not None:
                try:
                    self._socket.close()
                except Exception:
                    pass
                self._socket = None

    def is_active(self) -> bool:
        with self._lock:
            return self._active and self._socket is not None

    def send_metrics(self, channel_activities: Dict[str, float], metrics: Dict) -> bool:
        """Send processed EEG feature packet if the next transmit deadline has been reached.

        Packet Schema (unchanged, Unity Digital Twin specification):
        {
          "timestamp": float,               # Unix seconds, millisecond precision
          "channels": {"Fp1": float, "Fp2": float, "C3": float, "O1": float},
          "bands": {"delta": float, "theta": float, "alpha": float, "beta": float},
          "relative_bands": {"delta": float, "theta": float, "alpha": float, "beta": float},
          "activity_index": float
        }
        """
        now_m = time.perf_counter()
        if not self.is_active() or now_m < self._next_send_due:
            return False
        now = time.time()
        try:
            packet = {
                "timestamp": round(now, 3),
                "channels": {
                    name: round(float(channel_activities.get(name, 0.0)), 3)
                    for name in CHANNEL_NAMES
                },
                "bands": {
                    k: round(float(v), 3) for k, v in metrics.get("band_powers", {}).items()
                },
                "relative_bands": {
                    k: round(float(v), 3) for k, v in metrics.get("relative_powers", {}).items()
                },
                "activity_index": round(float(metrics.get("activity_index", 0.5)), 3),
            }
            payload = json.dumps(packet).encode("utf-8")
        except Exception as e:
            with self._lock:
                self.send_errors += 1
                self.last_error = f"packet build: {e}"
            return False

        with self._lock:
            if not self._active or self._socket is None:
                return False
            # Advance the schedule even if the send fails, so errors cannot cause bursts.
            if now_m - self._next_send_due > self.interval_sec:
                self._next_send_due = now_m + self.interval_sec
            else:
                self._next_send_due += self.interval_sec
            try:
                self._socket.sendto(payload, (self.host, self.port))
            except OSError as e:
                self.send_errors += 1
                self.socket_errors += 1
                self.consecutive_errors += 1
                self.last_error = str(e)
                if self.consecutive_errors >= self.MAX_CONSECUTIVE_ERRORS:
                    # Persistent socket failure: stop so the UI cannot show ACTIVE falsely.
                    self._active = False
                    self.current_packet_rate = 0.0
                    try:
                        self._socket.close()
                    except OSError:
                        pass
                    self._socket = None
                return False
            self.consecutive_errors = 0
            self.packets_sent += 1
            self.bytes_sent += len(payload)
            self._rate_counter += 1
            self.last_successful_send_time = now
            elapsed = now_m - self._rate_window_start
            if elapsed >= 1.0:
                self.current_packet_rate = self._rate_counter / elapsed
                self._rate_counter = 0
                self._rate_window_start = now_m
        return True
