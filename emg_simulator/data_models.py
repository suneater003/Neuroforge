"""
Data Models and Serialization Schemas for the EMG Simulation Laboratory.
Defines typed structures for live channel features, discrete gesture classes,
gesture events, UDP serialization (Schema Version 2), and dashboard telemetry.
"""

from dataclasses import dataclass, field
from enum import Enum
import json
import time
from typing import Dict, List, Optional, Any

from config import FUTURE_UNITY_COMMANDS


class GestureClass(str, Enum):
    """Discrete gesture classes inferred from synthetic forearm muscle potentials."""
    REST = "REST"
    FLEXOR_ACTIVATION = "FLEXOR_ACTIVATION"
    EXTENSOR_ACTIVATION = "EXTENSOR_ACTIVATION"
    HAND_CLENCH = "HAND_CLENCH"
    DOUBLE_CLENCH = "DOUBLE_CLENCH"
    UNKNOWN = "UNKNOWN"


class ClassifierState(str, Enum):
    """Internal states for the deterministic feature-based gesture state machine."""
    IDLE = "IDLE"
    FLEXOR = "FLEXOR"
    EXTENSOR = "EXTENSOR"
    CLENCH = "CLENCH"
    WAITING_FOR_SECOND_CLENCH = "WAITING_FOR_SECOND_CLENCH"
    COOLDOWN = "COOLDOWN"


@dataclass
class GestureEvent:
    """A single discrete confirmed gesture event."""
    gesture: str
    timestamp: float
    confidence: float
    duration_ms: float
    future_unity_command: str = "NONE"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gesture": self.gesture,
            "timestamp": round(self.timestamp, 4),
            "confidence": round(self.confidence, 3),
            "duration_ms": round(self.duration_ms, 1),
            "future_unity_command": self.future_unity_command,
        }

    def format_log_entry(self) -> str:
        """Formatted line for dashboard history: HH:MM:SS.mmm GESTURE."""
        local_time = time.localtime(self.timestamp)
        millis = int((self.timestamp % 1.0) * 1000)
        time_str = f"{local_time.tm_hour:02d}:{local_time.tm_min:02d}:{local_time.tm_sec:02d}.{millis:03d}"
        return f"{time_str}  {self.gesture}"


@dataclass
class ChannelFeatures:
    """Live computed signal features for a single EMG channel."""
    raw: float = 0.0
    filtered: float = 0.0
    rectified: float = 0.0
    envelope: float = 0.0
    rms: float = 0.0
    mav: float = 0.0
    activation: float = 0.0
    mdf: float = 0.0  # Median Frequency in Hz
    mnf: float = 0.0  # Mean Frequency in Hz

    def to_packet_dict(self) -> Dict[str, float]:
        """Convert to dictionary matching the strict UDP packet specification."""
        return {
            "raw": round(float(self.raw), 3),
            "filtered": round(float(self.filtered), 3),
            "rectified": round(float(self.rectified), 3),
            "rms": round(float(self.rms), 3),
            "mav": round(float(self.mav), 3),
            "envelope": round(float(self.envelope), 3),
            "activation": round(float(self.activation), 4),
        }


@dataclass
class GestureState:
    """Current live state of the gesture classifier layer."""
    current_gesture: str = GestureClass.REST.value
    current_state: str = ClassifierState.IDLE.value
    confidence: float = 0.0
    duration_ms: float = 0.0
    last_event: Optional[GestureEvent] = None
    recent_events: List[GestureEvent] = field(default_factory=list)


@dataclass
class EMGPacket:
    """Conforms strictly to the Phase 2 Hybrid Digital Twin UDP transmission schema (v2)."""
    schema_version: int = 2
    source: str = "synthetic_emg"
    timestamp_unix: float = 0.0
    sample_rate_hz: int = 1000
    channels: Dict[str, Dict[str, float]] = None
    gesture: Dict[str, Any] = None
    scenario: str = "RELAXED"
    signal_valid: bool = True

    def to_json(self) -> str:
        """Serialize packet into a UTF-8 JSON string."""
        payload = {
            "schema_version": self.schema_version,
            "source": self.source,
            "timestamp_unix": round(self.timestamp_unix, 4),
            "sample_rate_hz": self.sample_rate_hz,
            "channels": self.channels if self.channels is not None else {},
            "gesture": self.gesture if self.gesture is not None else {
                "current": GestureClass.REST.value,
                "event": None,
                "confidence": 0.0,
                "duration_ms": 0,
            },
            "scenario": self.scenario,
            "signal_valid": self.signal_valid,
        }
        return json.dumps(payload, ensure_ascii=True)

    @classmethod
    def create_live(
        cls,
        features: Dict[str, ChannelFeatures],
        scenario: str,
        sample_rate_hz: int,
        gesture_state: Optional[GestureState] = None,
        new_event: Optional[GestureEvent] = None,
        signal_valid: bool = True,
    ) -> "EMGPacket":
        """Factory method constructing schema v2 packet."""
        ch_dict = {
            ch_name: feats.to_packet_dict()
            for ch_name, feats in features.items()
        }

        gesture_dict = {
            "current": gesture_state.current_gesture if gesture_state else GestureClass.REST.value,
            "event": new_event.gesture if new_event is not None else None,
            "confidence": round(gesture_state.confidence, 3) if gesture_state else 0.0,
            "duration_ms": round(gesture_state.duration_ms, 1) if gesture_state else 0.0,
            "future_command": (
                FUTURE_UNITY_COMMANDS.get(new_event.gesture, "NONE")
                if new_event is not None
                else FUTURE_UNITY_COMMANDS.get(gesture_state.current_gesture, "NONE")
                if gesture_state
                else "NONE"
            ),
        }

        return cls(
            schema_version=2,
            source="synthetic_emg",
            timestamp_unix=time.time(),
            sample_rate_hz=sample_rate_hz,
            channels=ch_dict,
            gesture=gesture_dict,
            scenario=scenario,
            signal_valid=signal_valid,
        )


@dataclass
class TelemetryState:
    """System diagnostic metrics for display and verification."""
    fps: float = 0.0
    sample_rate_hz: int = 1000
    samples_generated_total: int = 0
    dsp_latency_ms: float = 0.0
    scenario_name: str = "RELAXED"
    signal_valid: bool = True
    udp_active: bool = False
    udp_packet_rate: float = 0.0
    udp_packets_sent: int = 0
    udp_bytes_sent: int = 0
    udp_send_errors: int = 0
    udp_socket_errors: int = 0
    udp_last_successful_send_time: float = 0.0
    udp_last_error: str = ""
    voltage_scale_uv: float = 250.0
    is_paused: bool = False
    filter_mode_raw: bool = False

    # Live continuous activation values
    flexor_activation: float = 0.0
    extensor_activation: float = 0.0

    # Live discrete gesture metrics
    gesture_current: str = GestureClass.REST.value
    gesture_state: str = ClassifierState.IDLE.value
    gesture_confidence: float = 0.0
    gesture_duration_ms: float = 0.0
    gesture_last_event_name: str = "NONE"
    recent_events_log: List[str] = field(default_factory=list)
