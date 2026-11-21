"""
EEG Signal Generator Module.
Provides abstract base class EEGSource, real-time SyntheticEEGSource, and
HardwareEEGSource stub for future ADS1294/ADS1299 hardware integration.
"""

from abc import ABC, abstractmethod
import math
import threading
import time
from typing import Dict, List, Optional
import numpy as np

from config import (
    BUFFER_SIZE_SAMPLES,
    CHANNEL_NAMES,
    NUM_CHANNELS,
    SAMPLE_PERIOD_SEC,
    SAMPLE_RATE_HZ,
)


class EEGSource(ABC):
    """Abstract Base Class for all EEG data acquisition sources.
    
    Guarantees seamless interchangeability between synthetic software simulation
    and future physical acquisition hardware (ADS1294/ADS1299).
    """

    @abstractmethod
    def start(self) -> None:
        """Start acquisition."""
        pass

    @abstractmethod
    def stop(self) -> None:
        """Stop acquisition."""
        pass

    @abstractmethod
    def update(self, dt: float) -> int:
        """Step acquisition forward by dt seconds. Returns number of new samples."""
        pass

    @abstractmethod
    def get_buffer(self) -> np.ndarray:
        """Return rolling buffer of shape (num_channels, buffer_size_samples)."""
        pass

    @abstractmethod
    def get_latest_samples(self, n: int) -> np.ndarray:
        """Return the latest n samples of shape (num_channels, n)."""
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """Check if source is active and streaming."""
        pass

    @property
    def sample_rate(self) -> int:
        return SAMPLE_RATE_HZ

    @property
    def num_channels(self) -> int:
        return NUM_CHANNELS

    @property
    def channel_names(self) -> List[str]:
        return CHANNEL_NAMES


class SyntheticEEGSource(EEGSource):
    """High-fidelity real-time 4-channel synthetic EEG generator.
    
    Synthesizes physiologically realistic electroencephalographic potentials
    combining:
    - Delta (0.5-4 Hz), Theta (4-8 Hz), Alpha (8-13 Hz), Beta (13-30 Hz) rhythms
    - Waxing/waning spindle envelopes (amplitude modulation)
    - 1/f pink noise background and AR(1) coloured noise
    - Slow baseline drift (0.05-0.2 Hz)
    - Optional 50 Hz power-line interference
    - Transient motion artifacts and frontal ocular blinks
    - Channel-specific regional biological weighting (Fp1, Fp2, C3, O1)
    - Smooth parameter transition engine (no abrupt waveform jumps)
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running: bool = False
        self._time: float = 0.0
        self._sample_fraction_accum: float = 0.0

        # Preallocate rolling buffer (channels x samples)
        self._buffer = np.zeros((NUM_CHANNELS, BUFFER_SIZE_SAMPLES), dtype=np.float32)

        # Active synthesis parameters
        self.params: Dict[str, float] = {
            "delta_amp": 15.0,        # µV
            "theta_amp": 10.0,        # µV
            "alpha_amp": 25.0,        # µV (baseline rest)
            "beta_amp": 8.0,          # µV
            "noise_level": 5.0,       # µV Gaussian noise
            "mains_50hz_level": 0.0,  # µV 50 Hz interference
            "artifact_prob": 0.02,    # Probability per second of artifact event
            "artifact_strength": 1.0, # Multiplier
        }

        # Target parameters for smooth interpolation
        self.target_params: Dict[str, float] = dict(self.params)
        self.transition_rate: float = 2.0  # exponential interpolation rate (1/sec)

        # Channel specific masks & loss
        self.channel_loss_mask: np.ndarray = np.ones(NUM_CHANNELS, dtype=np.float32)
        self.target_channel_loss_mask: np.ndarray = np.ones(NUM_CHANNELS, dtype=np.float32)

        # Channel regional spectral sensitivities (Fp1, Fp2, C3, O1)
        # Scalp physiology:
        # Fp1, Fp2: High blink/ocular artifact, high delta, moderate theta/alpha, low-mid beta
        # C3: Central sensorimotor, balanced alpha/mu rhythm, active beta
        # O1: Occipital visual cortex, strong dominant posterior alpha rhythm, low ocular
        self.channel_weights = {
            "delta":   np.array([1.25, 1.20, 0.90, 0.70], dtype=np.float32),
            "theta":   np.array([1.10, 1.10, 0.95, 0.85], dtype=np.float32),
            "alpha":   np.array([0.55, 0.55, 0.95, 1.85], dtype=np.float32), # O1 dominant alpha
            "beta":    np.array([0.70, 0.70, 1.30, 0.90], dtype=np.float32), # C3 sensorimotor beta
            "blink":   np.array([1.00, 0.95, 0.12, 0.03], dtype=np.float32), # Frontal blink
            "drift":   np.array([1.15, 1.10, 0.85, 0.75], dtype=np.float32),
        }

        # Channel phase offsets to prevent artificial identical cross-channel coherence
        self.phase_offsets = np.array([
            [0.00, 0.35, 1.20, 2.80],  # Delta phase offsets
            [0.10, 0.45, 1.70, 3.14],  # Theta phase offsets
            [0.20, 0.50, 1.10, 0.05],  # Alpha phase offsets
            [0.40, 0.80, 2.10, 1.50],  # Beta phase offsets
        ], dtype=np.float32)

        # AR(1) coloured noise state per channel
        self._noise_state = np.zeros(NUM_CHANNELS, dtype=np.float32)

        # Active transient artifact state: [active_bool, elapsed_time, duration, amplitude, type]
        self._active_artifact: Optional[Dict[str, float]] = None

        # Pre-fill rolling buffer with 10 seconds of realistic baseline signal
        self._buffer = self._synthesize_samples(BUFFER_SIZE_SAMPLES)
        self._time = BUFFER_SIZE_SAMPLES * SAMPLE_PERIOD_SEC

    def start(self) -> None:
        with self._lock:
            self._running = True

    def stop(self) -> None:
        with self._lock:
            self._running = False

    def is_connected(self) -> bool:
        return self._running

    def set_target_parameters(self, new_params: Dict[str, float]) -> None:
        """Update target synthesis parameters with smooth transition."""
        with self._lock:
            for k, v in new_params.items():
                if k in self.target_params:
                    self.target_params[k] = float(v)

    def set_channel_loss(self, channel_indices: List[int], is_lost: bool) -> None:
        """Temporarily drop or restore signal from specific channels."""
        with self._lock:
            for ch in channel_indices:
                if 0 <= ch < NUM_CHANNELS:
                    self.target_channel_loss_mask[ch] = 0.0 if is_lost else 1.0

    def trigger_motion_artifact(self, strength: float = 1.0) -> None:
        """Trigger an immediate transient motion/blink artifact."""
        with self._lock:
            self._start_artifact(strength)

    def _start_artifact(self, strength: float) -> None:
        artifact_type = np.random.choice(["blink", "motion"])
        if artifact_type == "blink":
            duration = np.random.uniform(0.20, 0.35)  # 200-350 ms ocular blink
            amp = np.random.uniform(60.0, 140.0) * strength
        else:
            duration = np.random.uniform(0.60, 1.20)  # Slow high-amplitude motion sway
            amp = np.random.uniform(80.0, 180.0) * strength
        self._active_artifact = {
            "type": artifact_type,
            "duration": duration,
            "elapsed": 0.0,
            "amp": amp,
        }

    def _interpolate_parameters(self, dt: float) -> None:
        """Exponential moving average transition toward target parameters."""
        alpha = 1.0 - math.exp(-self.transition_rate * dt)
        for k in self.params:
            self.params[k] += (self.target_params[k] - self.params[k]) * alpha

        # Interpolate channel loss mask
        self.channel_loss_mask += (self.target_channel_loss_mask - self.channel_loss_mask) * alpha

    def update(self, dt: float) -> int:
        """Advance time and generate new synthetic EEG samples.
        
        Guarantees exact 256 Hz temporal alignment independent of render frame rate.
        """
        if not self._running:
            return 0

        with self._lock:
            self._interpolate_parameters(dt)

            # Compute number of integer samples required for elapsed dt
            self._sample_fraction_accum += dt * SAMPLE_RATE_HZ
            num_samples = int(self._sample_fraction_accum)
            if num_samples <= 0:
                return 0
            self._sample_fraction_accum -= num_samples

            # Generate batch of synthetic samples
            new_samples = self._synthesize_samples(num_samples)

            # Roll circular buffer and append new samples
            self._buffer = np.roll(self._buffer, -num_samples, axis=1)
            self._buffer[:, -num_samples:] = new_samples
            self._time += num_samples * SAMPLE_PERIOD_SEC

            return num_samples

    def _synthesize_samples(self, n: int) -> np.ndarray:
        """Generate n samples for all 4 channels."""
        t = self._time + np.arange(n, dtype=np.float32) * SAMPLE_PERIOD_SEC
        output = np.zeros((NUM_CHANNELS, n), dtype=np.float32)

        # ----------------------------------------------------------------------
        # 1. Band-limited neural rhythms with physiological frequency dispersion
        # ----------------------------------------------------------------------
        # Delta: 0.5 - 4 Hz (Slow exploratory oscillations: 1.2 Hz & 2.4 Hz)
        delta_sig = (
            np.sin(2.0 * np.pi * 1.2 * t[:, None] + self.phase_offsets[0]) * 0.65 +
            np.sin(2.0 * np.pi * 2.4 * t[:, None] + self.phase_offsets[0] * 1.3) * 0.35
        ).T # Shape: (NUM_CHANNELS, n)
        output += delta_sig * (self.params["delta_amp"] * self.channel_weights["delta"][:, None])

        # Theta: 4 - 8 Hz (Drowsiness / memory coordination: 5.5 Hz & 6.8 Hz)
        theta_sig = (
            np.sin(2.0 * np.pi * 5.5 * t[:, None] + self.phase_offsets[1]) * 0.70 +
            np.sin(2.0 * np.pi * 6.8 * t[:, None] + self.phase_offsets[1] * 1.2) * 0.30
        ).T
        output += theta_sig * (self.params["theta_amp"] * self.channel_weights["theta"][:, None])

        # Alpha: 8 - 13 Hz (Posterior resting rhythm: 10.2 Hz with 0.25 Hz waxing/waning spindles)
        spindle_envelope = 0.75 + 0.25 * np.sin(2.0 * np.pi * 0.25 * t[:, None]).T
        alpha_sig = (
            np.sin(2.0 * np.pi * 10.2 * t[:, None] + self.phase_offsets[2]) * 0.75 +
            np.sin(2.0 * np.pi * 11.4 * t[:, None] + self.phase_offsets[2] * 1.4) * 0.25
        ).T * spindle_envelope
        output += alpha_sig * (self.params["alpha_amp"] * self.channel_weights["alpha"][:, None])

        # Beta: 13 - 30 Hz (Active cognitive processing: 18.0 Hz & 24.0 Hz bursts)
        beta_mod = 0.80 + 0.20 * np.sin(2.0 * np.pi * 1.8 * t[:, None]).T
        beta_sig = (
            np.sin(2.0 * np.pi * 18.0 * t[:, None] + self.phase_offsets[3]) * 0.65 +
            np.sin(2.0 * np.pi * 24.5 * t[:, None] + self.phase_offsets[3] * 1.5) * 0.35
        ).T * beta_mod
        output += beta_sig * (self.params["beta_amp"] * self.channel_weights["beta"][:, None])

        # ----------------------------------------------------------------------
        # 2. Slow baseline drift (0.05 - 0.15 Hz electrochemical skin drift)
        # ----------------------------------------------------------------------
        drift = (
            np.sin(2.0 * np.pi * 0.08 * t[:, None] + 0.7) * 6.0 +
            np.sin(2.0 * np.pi * 0.15 * t[:, None] + 1.9) * 3.0
        ).T * self.channel_weights["drift"][:, None]
        output += drift

        # ----------------------------------------------------------------------
        # 3. 50 Hz Mains electrical interference (optional)
        # ----------------------------------------------------------------------
        if self.params["mains_50hz_level"] > 0.01:
            mains = np.sin(2.0 * np.pi * 50.0 * t[:, None]).T * self.params["mains_50hz_level"]
            output += mains

        # ----------------------------------------------------------------------
        # 4. Realistic 1/f Coloured Noise & Gaussian noise
        # ----------------------------------------------------------------------
        # AR(1) coloured noise process: x[k] = 0.85 * x[k-1] + w[k]
        noise_level = self.params["noise_level"]
        if noise_level > 0.01:
            white = np.random.normal(0.0, noise_level * 0.6, (NUM_CHANNELS, n)).astype(np.float32)
            for i in range(n):
                self._noise_state = 0.82 * self._noise_state + white[:, i]
                output[:, i] += self._noise_state
            # Additional fine uncorrelated Gaussian white noise
            output += np.random.normal(0.0, noise_level * 0.4, (NUM_CHANNELS, n)).astype(np.float32)

        # ----------------------------------------------------------------------
        # 5. Motion & Ocular blink artifacts
        # ----------------------------------------------------------------------
        # Random artifact generation trigger check
        dt_chunk = n * SAMPLE_PERIOD_SEC
        if self._active_artifact is None:
            if np.random.rand() < (self.params["artifact_prob"] * dt_chunk):
                self._start_artifact(self.params["artifact_strength"])

        # Inject active artifact waveform
        if self._active_artifact is not None:
            art = self._active_artifact
            for i in range(n):
                if art["elapsed"] < art["duration"]:
                    # Normalized artifact phase [0, 1]
                    phase = art["elapsed"] / art["duration"]
                    if art["type"] == "blink":
                        # Half-sine bell curve pulse (predominantly frontal)
                        pulse = math.sin(phase * math.pi) ** 2 * art["amp"]
                        output[:, i] += pulse * self.channel_weights["blink"]
                    else:
                        # Full biphasic motion swing
                        swing = math.sin(phase * 2.0 * math.pi) * art["amp"]
                        output[:, i] += swing * (0.8 + 0.4 * self.channel_weights["blink"])
                    art["elapsed"] += SAMPLE_PERIOD_SEC
                else:
                    self._active_artifact = None
                    break

        # ----------------------------------------------------------------------
        # 6. Apply channel loss mask (e.g. disconnected/poor impedance lead)
        # ----------------------------------------------------------------------
        output *= self.channel_loss_mask[:, None]

        return output

    def get_buffer(self) -> np.ndarray:
        with self._lock:
            return np.copy(self._buffer)

    def get_latest_samples(self, n: int) -> np.ndarray:
        with self._lock:
            n = min(n, BUFFER_SIZE_SAMPLES)
            return np.copy(self._buffer[:, -n:])


class HardwareEEGSource(EEGSource):
    """Stub / Interface for physical 4-channel EEG Acquisition Hardware.
    
    Compatible with future ADS1294, ADS1299, or OpenBCI Ganglion SPI/UART/BLE receiver.
    Implements the identical EEGSource interface so the downstream DSP pipeline,
    UDP transmitter, and visualization remain unchanged.
    """

    def __init__(self, port: str = "COM3", baud_rate: int = 115200) -> None:
        self.port = port
        self.baud_rate = baud_rate
        self._connected = False
        self._buffer = np.zeros((NUM_CHANNELS, BUFFER_SIZE_SAMPLES), dtype=np.float32)

    def start(self) -> None:
        """Initialize serial connection to microcontroller / ADS1299."""
        # Future implementation:
        # self.serial = serial.Serial(self.port, self.baud_rate, timeout=0.1)
        self._connected = True

    def stop(self) -> None:
        """Close hardware connection."""
        self._connected = False

    def update(self, dt: float) -> int:
        """Read incoming serial packets from hardware and push to rolling buffer."""
        if not self._connected:
            return 0
        # Future implementation: read hardware FIFO, unpack 24-bit ADC words, convert to µV
        return 0

    def get_buffer(self) -> np.ndarray:
        return np.copy(self._buffer)

    def get_latest_samples(self, n: int) -> np.ndarray:
        n = min(n, BUFFER_SIZE_SAMPLES)
        return np.copy(self._buffer[:, -n:])

    def is_connected(self) -> bool:
        return self._connected
