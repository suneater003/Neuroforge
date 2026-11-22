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
    """Thread-safe, rate-limited UDP transmitter for real-time BCI feature packets."""

    def __init__(self, host: str = UDP_HOST, port: int = UDP_PORT) -> None:
        self.host = host
        self.port = port
        self.interval_sec = 1.0 / UDP_TRANSMIT_RATE_HZ
        self._last_send_time = 0.0

        self._lock = threading.Lock()
        self._socket: Optional[socket.socket] = None
        self._active = False

        # Performance metrics
        self.packets_sent: int = 0
        self.bytes_sent: int = 0
        self.send_errors: int = 0
        self.socket_errors: int = 0
        self.last_error: str = ""
        self.last_successful_send_time: float = 0.0
        self.current_packet_rate: float = 0.0
        self._rate_window_start = time.time()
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
                self.last_error = ""
                self.last_successful_send_time = 0.0
                self._rate_window_start = time.time()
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
        """Send processed EEG feature packet if rate interval has elapsed.
        
        Packet Schema conforms precisely to Unity Digital Twin specification:
        {
          "timestamp": float,
          "channels": {"Fp1": float, "Fp2": float, "C3": float, "O1": float},
          "bands": {"delta": float, "theta": float, "alpha": float, "beta": float},
          "relative_bands": {"delta": float, "theta": float, "alpha": float, "beta": float},
          "activity_index": float
        }
        """
        try:
            now = time.time()
            if not self.is_active() or (now - self._last_send_time) < self.interval_sec:
                return False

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
            with self._lock:
                if not self._active or self._socket is None:
                    return False
                self._socket.sendto(payload, (self.host, self.port))
                self._last_send_time = now
                self.packets_sent += 1
                self.bytes_sent += len(payload)
                self._rate_counter += 1
                self.last_successful_send_time = now

            # Update rolling packet rate once per second
            elapsed = now - self._rate_window_start
            if elapsed >= 1.0:
                self.current_packet_rate = self._rate_counter / elapsed
                self._rate_counter = 0
                self._rate_window_start = now

            return True
        except Exception as e:
            with self._lock:
                self.send_errors += 1
                self.socket_errors += 1
                self.last_error = str(e)
                self._active = False
                if self._socket is not None:
                    try:
                        self._socket.close()
                    except OSError:
                        pass
                    self._socket = None
            return False
