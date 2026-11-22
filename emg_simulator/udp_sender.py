"""
UDP Transmitter Module for the EMG Simulation Laboratory.
Streams rate-limited JSON telemetry packets to localhost:5006 for future
consumption by the Unity Hybrid Digital Twin and sensor fusion coordinators.
"""

import socket
import threading
import time
from typing import Dict, Optional

from config import SAMPLE_RATE_HZ, UDP_HOST, UDP_PORT, UDP_TRANSMIT_RATE_HZ
from data_models import ChannelFeatures, EMGPacket, GestureEvent, GestureState


class UDPSender:
    """Thread-safe, non-blocking UDP transmitter for real-time sEMG feature packets."""

    def __init__(self, host: str = UDP_HOST, port: int = UDP_PORT, rate_hz: int = UDP_TRANSMIT_RATE_HZ) -> None:
        self.host = host
        self.port = port
        self.interval_sec = 1.0 / rate_hz
        # Monotonic deadline scheduler: see send_features().
        self._next_send_due = 0.0

        self._lock = threading.Lock()
        self._socket: Optional[socket.socket] = None
        self._active = False

        # Diagnostic metrics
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

    MAX_CONSECUTIVE_ERRORS = 25

    def start(self) -> bool:
        """Initialize non-blocking UDP socket and start streaming."""
        with self._lock:
            if self._active:
                return True
            try:
                self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                self._socket.setblocking(False)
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
                print(f"[UDPSender] Error initializing UDP socket: {e}")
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
        """Stop streaming and release socket resources cleanly."""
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
            return self._active

    def send_features(
        self,
        features: Dict[str, ChannelFeatures],
        scenario: str,
        gesture_state: Optional[GestureState] = None,
        new_event: Optional[GestureEvent] = None,
        signal_valid: bool = True,
    ) -> bool:
        """Send processed EMG feature packet if the rate interval has elapsed.
        
        Conforms strictly to the Phase 2 Hybrid Digital Twin JSON schema (v2):
        {
          "schema_version": 2,
          "source": "synthetic_emg",
          "timestamp_unix": float,
          "sample_rate_hz": int,
          "channels": { ... },
          "gesture": {
            "current": "REST",
            "event": null,  // only populated on newly confirmed gesture event
            "confidence": 0.0,
            "duration_ms": 0,
            "future_command": "NONE"
          },
          "scenario": str,
          "signal_valid": bool
        }
        """
        # A confirmed gesture event appears on exactly one classifier tick and is never
        # repeated, so a packet carrying one must bypass the scheduler; otherwise the
        # event is silently lost and Unity never receives the discrete command.
        now_m = time.perf_counter()
        due = now_m >= self._next_send_due
        if not self._active or (not due and new_event is None):
            return False
        now = time.time()

        # Create structured packet (Schema v2)
        packet = EMGPacket.create_live(
            features=features,
            scenario=scenario,
            sample_rate_hz=SAMPLE_RATE_HZ,
            gesture_state=gesture_state,
            new_event=new_event,
            signal_valid=signal_valid,
        )
        payload_str = packet.to_json()
        payload_bytes = payload_str.encode("utf-8")

        with self._lock:
            if not self._active or self._socket is None:
                return False
            if due:
                # Deadline advances by exactly one interval (true 20 Hz average from
                # 30 Hz calls); re-base when more than one interval late (no bursts).
                if now_m - self._next_send_due > self.interval_sec:
                    self._next_send_due = now_m + self.interval_sec
                else:
                    self._next_send_due += self.interval_sec
            try:
                self._socket.sendto(payload_bytes, (self.host, self.port))
                self.consecutive_errors = 0
                self.packets_sent += 1
                self.bytes_sent += len(payload_bytes)
                self._rate_counter += 1
                self.last_successful_send_time = now

                dt_rate = now_m - self._rate_window_start
                if dt_rate >= 1.0:
                    self.current_packet_rate = self._rate_counter / dt_rate
                    self._rate_counter = 0
                    self._rate_window_start = now_m
                return True
            except OSError as err:
                # Includes BlockingIOError (full non-blocking buffer).
                self.send_errors += 1
                self.socket_errors += 1
                self.consecutive_errors += 1
                self.last_error = str(err)
                if self.consecutive_errors >= self.MAX_CONSECUTIVE_ERRORS:
                    self._active = False
                    self.current_packet_rate = 0.0
                    try:
                        self._socket.close()
                    except OSError:
                        pass
                    self._socket = None
                return False
            except Exception as err:
                self.send_errors += 1
                self.last_error = str(err)
                print(f"[UDPSender] Non-fatal transmission exception: {err}")
                return False
