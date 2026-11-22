"""
Synthetic Surface EMG (sEMG) Signal Generator Module.
Provides abstract base class EMGSource and high-fidelity SyntheticEMGSource.
Simulates motor unit action potential (MUAP) recruitment, Henneman's size principle,
firing rate coding, fatigue-induced spectral compression, motion artifacts, 50 Hz mains,
poor electrode contact, and signal loss.
"""

from abc import ABC, abstractmethod
import math
import threading
from typing import Dict, List, Optional, Tuple
import numpy as np

from config import (
    BUFFER_SIZE_SAMPLES,
    CHANNEL_KEYS,
    CHANNEL_NAMES,
    NUM_CHANNELS,
    SAMPLE_PERIOD_SEC,
    SAMPLE_RATE_HZ,
)


class EMGSource(ABC):
    """Abstract Base Class for all EMG data acquisition sources.
    
    Ensures seamless modularity between synthetic software simulation and
    future physical acquisition hardware (e.g. ADS1292/ADS1299/MyoWare/custom analog front-ends).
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
        """Step acquisition forward by dt seconds. Returns number of new samples generated."""
        pass

    @abstractmethod
    def get_buffer(self) -> np.ndarray:
        """Return rolling buffer of shape (NUM_CHANNELS, BUFFER_SIZE_SAMPLES)."""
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
    def channel_keys(self) -> List[str]:
        return CHANNEL_KEYS


class MotorUnit:
    """Represents a single motor unit within a simulated skeletal muscle compartment.
    
    Adheres to Henneman's size principle:
    - Low recruitment threshold units have smaller MUAP amplitudes and lower initial firing rates.
    - High recruitment threshold units have larger MUAP amplitudes and higher maximum firing rates.
    """

    def __init__(
        self,
        mu_id: int,
        recruitment_threshold: float,
        amp_uv: float,
        base_rate_hz: float,
        max_rate_hz: float,
        muap_duration_ms: float = 10.0,
    ) -> None:
        self.mu_id = mu_id
        self.recruitment_threshold = recruitment_threshold  # 0.0 to 1.0 activation
        self.amp_uv = amp_uv
        self.base_rate_hz = base_rate_hz
        self.max_rate_hz = max_rate_hz
        self.muap_duration_ms = muap_duration_ms

        # State tracking
        self.time_to_next_fire_sec: float = 0.0
        self.is_firing: bool = False


class SyntheticEMGSource(EMGSource):
    """Production-grade deterministic 2-channel synthetic surface EMG generator.
    
    Synthesizes physiologically plausible surface EMG potentials:
    - 25 simulated motor units per channel governed by Henneman's Size Principle.
    - Triphasic Hermite-Rodriguez MUAP spatial-temporal waveforms.
    - Stochastic firing interval jitter (Gaussian renewal process, CV ~ 18%).
    - Dynamic motor unit recruitment and rate-coding curves.
    - Asynchronous spatial summation forming continuous interference patterns.
    - Low-frequency tissue filtering and 1/f ambient bio-electric noise floor.
    - Fatigue-like demonstration: sarcolemma conduction slowing -> MUAP temporal dilation
      -> downward spectral compression (MDF/MNF shift) + synchronization.
    - Configurable motion artifact (cable movement/electrode slippage).
    - Configurable 50 Hz power-line mains interference.
    - Configurable poor electrode contact (high impedance noise & baseline drift).
    - Signal loss simulation with validity flags.
    - Independent activation control for Forearm Flexor and Forearm Extensor.
    """

    def __init__(self, seed: Optional[int] = 42) -> None:
        self._lock = threading.Lock()
        self._running: bool = False
        self._time: float = 0.0
        self._sample_fraction_accum: float = 0.0

        # Deterministic random generator
        self.seed = seed
        self.rng = np.random.RandomState(seed)

        # Preallocate circular rolling buffer (2 channels x BUFFER_SIZE_SAMPLES)
        self._buffer = np.zeros((NUM_CHANNELS, BUFFER_SIZE_SAMPLES), dtype=np.float32)

        # Configurable target parameters
        self.target_activation = [0.05, 0.05]       # [CH1 Flexor, CH2 Extensor] (0.0 to 1.0)
        self.current_activation = [0.05, 0.05]      # Smoothly interpolated
        self.activation_smoothing_rate: float = 8.0 # 1/s exponential convergence rate

        # Interference & artifact settings
        self.noise_floor_uv: float = 3.5            # Baseline thermal/amplifier noise (µV)
        self.mains_50hz_amp_uv: float = 0.0         # 50 Hz power-line interference (µV)
        self.artifact_strength: float = 0.0         # Motion artifact scale (0.0 to 1.0)
        self.poor_contact_strength: float = 0.0     # Impedance noise factor (0.0 to 1.0)
        self.signal_valid: bool = True              # Signal loss flag

        # Scenario & fatigue state
        self.active_scenario: str = "RELAXED"
        self.fatigue_level: float = 0.0             # 0.0 (fresh) to 1.0 (exhausted)
        self.is_intermittent: bool = False
        self.intermittent_period_sec: float = 3.5
        self.is_double_clench_cycle: bool = False
        self.double_clench_period_sec: float = 3.2

        # Transient motion artifact state
        self._artifact_time_remaining: float = 0.0
        self._artifact_amp_uv: float = 0.0
        self._artifact_freq_hz: float = 2.5

        # Precompute Motor Units pool for each channel (25 motor units per channel)
        self.motor_units: List[List[MotorUnit]] = self._build_motor_unit_pools()

        # Precompute normalized canonical MUAP shape (triphasic Hermite function)
        # Length = 25 ms at 1000 Hz = 25 samples
        self.muap_len_samples = 25
        t_muap = np.linspace(-3.0, 3.0, self.muap_len_samples, dtype=np.float32)
        # Second derivative of Gaussian: (1 - t^2) * exp(-t^2 / 2) -> classic triphasic sEMG spike
        canonical_muap = (1.0 - t_muap**2) * np.exp(-0.5 * t_muap**2)
        self.canonical_muap = (canonical_muap / np.max(np.abs(canonical_muap))).astype(np.float32)

        # Baseline fill
        self._fill_initial_buffer()

    def _build_motor_unit_pools(self) -> List[List[MotorUnit]]:
        """Construct motor unit populations with exponential recruitment distributions."""
        pools = []
        for ch in range(NUM_CHANNELS):
            channel_mus: List[MotorUnit] = []
            num_mus = 25
            # Exponential recruitment threshold distribution: R(i) = exp(ln(R_max) * i / N)
            for i in range(num_mus):
                frac = (i + 1) / float(num_mus)
                # Threshold from 0.02 (first recruited unit) to 0.88 (last high-threshold unit)
                recruitment_thresh = float(0.02 + 0.86 * (frac ** 2.2))
                # Amplitude scales with unit size: 15 µV for small units to 180 µV for large units
                amp_uv = float(15.0 + 165.0 * (frac ** 1.8))
                # Firing rate: starts at 8 Hz, caps at 35 Hz for small units, up to 45 Hz for large units
                base_rate = 8.0 + 3.0 * frac
                max_rate = 26.0 + 18.0 * frac
                mu = MotorUnit(
                    mu_id=i,
                    recruitment_threshold=recruitment_thresh,
                    amp_uv=amp_uv,
                    base_rate_hz=base_rate,
                    max_rate_hz=max_rate,
                    muap_duration_ms=12.0 - 4.0 * frac,
                )
                # Randomize initial fire offsets
                mu.time_to_next_fire_sec = float(self.rng.uniform(0.0, 1.0 / base_rate))
                channel_mus.append(mu)
            pools.append(channel_mus)
        return pools

    def _fill_initial_buffer(self) -> None:
        """Pre-fill rolling buffer with realistic baseline signal."""
        # Generate initial samples without advancing public time clock
        init_samples = self._synthesize_batch(BUFFER_SIZE_SAMPLES)
        self._buffer[:, :] = init_samples

    def start(self) -> None:
        with self._lock:
            self._running = True

    def stop(self) -> None:
        with self._lock:
            self._running = False

    def is_connected(self) -> bool:
        with self._lock:
            return self._running and self.signal_valid

    def get_buffer(self) -> np.ndarray:
        with self._lock:
            return self._buffer.copy()

    def set_activations(self, ch1_flexor: float, ch2_extensor: float) -> None:
        """Set target activation levels (clamped between 0.0 and 1.0)."""
        with self._lock:
            self.target_activation[0] = max(0.0, min(1.0, float(ch1_flexor)))
            self.target_activation[1] = max(0.0, min(1.0, float(ch2_extensor)))

    def set_parameters(
        self,
        noise_floor_uv: Optional[float] = None,
        mains_50hz_amp_uv: Optional[float] = None,
        artifact_strength: Optional[float] = None,
        poor_contact_strength: Optional[float] = None,
        signal_valid: Optional[bool] = None,
    ) -> None:
        """Update configurable signal properties."""
        with self._lock:
            if noise_floor_uv is not None:
                self.noise_floor_uv = max(0.0, min(50.0, float(noise_floor_uv)))
            if mains_50hz_amp_uv is not None:
                self.mains_50hz_amp_uv = max(0.0, min(150.0, float(mains_50hz_amp_uv)))
            if artifact_strength is not None:
                self.artifact_strength = max(0.0, min(2.0, float(artifact_strength)))
            if poor_contact_strength is not None:
                self.poor_contact_strength = max(0.0, min(2.0, float(poor_contact_strength)))
            if signal_valid is not None:
                self.signal_valid = bool(signal_valid)

    def trigger_transient_artifact(self, amplitude_uv: float = 120.0, duration_sec: float = 0.4) -> None:
        """Trigger an immediate transient motion/cable artifact."""
        with self._lock:
            self._artifact_time_remaining = duration_sec
            self._artifact_amp_uv = amplitude_uv
            self._artifact_freq_hz = float(self.rng.uniform(2.0, 6.0))

    def reset(self) -> None:
        """Reset generator state to default relaxed condition."""
        with self._lock:
            self.target_activation = [0.05, 0.05]
            self.current_activation = [0.05, 0.05]
            self.noise_floor_uv = 3.5
            self.mains_50hz_amp_uv = 0.0
            self.artifact_strength = 0.0
            self.poor_contact_strength = 0.0
            self.signal_valid = True
            self.fatigue_level = 0.0
            self.is_intermittent = False
            self.is_double_clench_cycle = False
            self.active_scenario = "RELAXED"
            self._artifact_time_remaining = 0.0
            self._sample_fraction_accum = 0.0
            self._fill_initial_buffer()

    def update(self, dt: float) -> int:
        """Step acquisition forward by dt seconds.
        
        Uses an exact fractional accumulator to guarantee accurate 1000 Hz
        sample rate independent of Pygame rendering frame rate.
        """
        if not self._running:
            return 0

        with self._lock:
            # Smoothly interpolate activations toward targets
            alpha = 1.0 - math.exp(-self.activation_smoothing_rate * dt)
            for ch in range(NUM_CHANNELS):
                self.current_activation[ch] += (
                    self.target_activation[ch] - self.current_activation[ch]
                ) * alpha

            # Intermittent contraction state machine
            if self.is_intermittent:
                # Cyclic 2.0s contraction / 1.5s relaxation
                cycle_phase = (self._time % self.intermittent_period_sec)
                if cycle_phase < 2.0:
                    # Contraction phase (flexor active)
                    self.target_activation[0] = 0.75
                    self.target_activation[1] = 0.12
                else:
                    # Relaxation phase
                    self.target_activation[0] = 0.06
                    self.target_activation[1] = 0.06

            # Double-clench cyclic state machine (Pulse 1 -> Gap -> Pulse 2 -> Rest)
            if self.is_double_clench_cycle:
                cycle_phase = (self._time % self.double_clench_period_sec)
                # Pulse timing is matched to the measurement chain rather than the classifier
                # being loosened: activation smoothing (tau ~125 ms) + 150 ms envelope window +
                # 100 ms minimum-duration confirmation. The former 220 ms pulses peaked at a
                # measured activation of ~0.35-0.40 and never sustained the 0.35 ON threshold
                # for 100 ms, so no DOUBLE_CLENCH was ever produced (Phase 1.5 evidence).
                # Pulse 1: 0.00s - 0.45s (450 ms)
                # Release gap: 0.45s - 0.75s (300 ms; measured activation falls below OFF 0.20)
                # Pulse 2: 0.75s - 1.20s (450 ms; confirmed well inside the 700 ms window)
                # Rest: 1.20s - 3.20s (2.0 s)
                if (0.0 <= cycle_phase < 0.45) or (0.75 <= cycle_phase < 1.20):
                    self.target_activation[0] = 0.85
                    self.target_activation[1] = 0.82
                else:
                    self.target_activation[0] = 0.04
                    self.target_activation[1] = 0.04

            # Fatigue progression in FATIGUE scenario
            if self.active_scenario == "FATIGUE-LIKE SIMULATION":
                # Gradually accumulate fatigue during sustained activation
                active_level = max(self.current_activation)
                if active_level > 0.3:
                    # Accumulate fatigue up to 1.0 over ~25 seconds
                    self.fatigue_level = min(1.0, self.fatigue_level + (dt / 25.0) * active_level)
            else:
                # Slowly recover fatigue when not in fatigue scenario
                self.fatigue_level = max(0.0, self.fatigue_level - dt * 0.1)

            # Motion artifact duration decay
            if self._artifact_time_remaining > 0.0:
                self._artifact_time_remaining = max(0.0, self._artifact_time_remaining - dt)

            # Compute number of integer samples required for elapsed dt
            self._sample_fraction_accum += dt * SAMPLE_RATE_HZ
            num_samples = int(self._sample_fraction_accum)
            if num_samples <= 0:
                return 0
            self._sample_fraction_accum -= num_samples

            # Generate batch of synthetic samples
            new_samples = self._synthesize_batch(num_samples)

            # Update rolling circular buffer
            self._buffer = np.roll(self._buffer, -num_samples, axis=1)
            self._buffer[:, -num_samples:] = new_samples
            self._time += num_samples * SAMPLE_PERIOD_SEC

            return num_samples

    def _synthesize_batch(self, n: int) -> np.ndarray:
        """Synthesize n discrete surface EMG samples for both channels."""
        output = np.zeros((NUM_CHANNELS, n), dtype=np.float32)

        # Handle complete Signal Loss immediately
        if not self.signal_valid:
            # Produce flat invalid line or microvolt ADC quantization noise
            return output

        t_batch = self._time + np.arange(n, dtype=np.float32) * SAMPLE_PERIOD_SEC

        for ch in range(NUM_CHANNELS):
            act = self.current_activation[ch]

            # ------------------------------------------------------------------
            # 1. Motor Unit Summation (Interference Pattern)
            # ------------------------------------------------------------------
            ch_signal = np.zeros(n, dtype=np.float32)
            active_mus = self.motor_units[ch]

            # In fatigue: MUAPs temporally dilate (slower conduction velocity)
            # Dilation factor from 1.0 (fresh) to 1.8 (exhausted)
            dilation = 1.0 + 0.8 * self.fatigue_level

            # Calculate firing and contributions of recruited motor units
            for mu in active_mus:
                if act >= mu.recruitment_threshold:
                    # Unit is active: determine firing rate
                    # Rate increases monotonically with activation above threshold
                    excess_act = (act - mu.recruitment_threshold) / max(0.01, 1.0 - mu.recruitment_threshold)
                    firing_rate_hz = mu.base_rate_hz + (mu.max_rate_hz - mu.base_rate_hz) * (excess_act ** 0.8)

                    # In fatigue: firing rate may decline slightly (~15%)
                    if self.fatigue_level > 0.0:
                        firing_rate_hz *= (1.0 - 0.15 * self.fatigue_level)

                    mean_ipi_sec = 1.0 / max(4.0, firing_rate_hz)
                    mean_ipi_samples = mean_ipi_sec * SAMPLE_RATE_HZ

                    # Step through batch interval to identify firing spike times
                    curr_sample = int(mu.time_to_next_fire_sec * SAMPLE_RATE_HZ)
                    while curr_sample < n:
                        if curr_sample >= 0:
                            # Convolve MUAP waveform into output batch
                            # MUAP amplitude with slight physiological variation (+-10%)
                            jitter_amp = mu.amp_uv * (1.0 + self.rng.normal(0.0, 0.08))

                            # Slower conduction in fatigue -> MUAP widens
                            muap_pts = int(self.muap_len_samples * dilation)
                            indices = np.linspace(0, self.muap_len_samples - 1, muap_pts)
                            stretched_muap = np.interp(indices, np.arange(self.muap_len_samples), self.canonical_muap)

                            end_sample = min(n, curr_sample + muap_pts)
                            len_to_copy = end_sample - curr_sample
                            ch_signal[curr_sample:end_sample] += stretched_muap[:len_to_copy] * jitter_amp

                        # Advance to next fire time with Gaussian renewal jitter (CV ~ 0.18)
                        ipi_jitter = self.rng.normal(1.0, 0.18)
                        ipi_samples = max(int(0.008 * SAMPLE_RATE_HZ), int(mean_ipi_samples * max(0.4, ipi_jitter)))
                        curr_sample += ipi_samples

                    # Save residual fire offset for next batch
                    mu.time_to_next_fire_sec = float(curr_sample - n) * SAMPLE_PERIOD_SEC

            # ------------------------------------------------------------------
            # 2. Dense Asynchronous Asymptotic Background Summation
            # ------------------------------------------------------------------
            # For moderate to high activation, the thousands of deeper muscle fibers
            # generate an interference Gaussian noise colored by the tissue volume conductor.
            # Volume conductor peaks at ~80-120 Hz with a bandpass shape.
            if act > 0.05:
                # Synthesis colored noise via recursive difference equation
                # Bandpass characteristic: center ~90 Hz, bandwidth ~100 Hz
                w0 = 2.0 * np.pi * (90.0 / dilation) * SAMPLE_PERIOD_SEC
                bw = 2.0 * np.pi * 70.0 * SAMPLE_PERIOD_SEC
                r = 1.0 - bw / 2.0
                b0 = (1.0 - r) * np.sqrt(1.0 - 2.0 * r * np.cos(2.0 * w0) + r * r)
                a1 = -2.0 * r * np.cos(w0)
                a2 = r * r

                white = self.rng.normal(0.0, 1.0, n).astype(np.float32)
                diffuse = np.zeros(n, dtype=np.float32)
                y1, y2 = 0.0, 0.0
                for k in range(n):
                    yk = b0 * white[k] - a1 * y1 - a2 * y2
                    diffuse[k] = yk
                    y2 = y1
                    y1 = yk

                # Scale diffuse energy with activation (RMS scales ~ nonlinearly with contraction)
                diffuse_scale = (act ** 1.3) * 65.0
                ch_signal += diffuse * diffuse_scale

            # ------------------------------------------------------------------
            # 3. Baseline Thermal / Electrochemical Noise Floor
            # ------------------------------------------------------------------
            effective_noise_floor = self.noise_floor_uv
            if self.poor_contact_strength > 0.0:
                effective_noise_floor += self.poor_contact_strength * 18.0

            baseline_noise = self.rng.normal(0.0, effective_noise_floor, n).astype(np.float32)
            ch_signal += baseline_noise

            # ------------------------------------------------------------------
            # 4. 50 Hz Power-line Mains Interference
            # ------------------------------------------------------------------
            mains_amp = self.mains_50hz_amp_uv
            if self.poor_contact_strength > 0.0:
                # Poor contact increases susceptibility to mains pickup
                mains_amp += self.poor_contact_strength * 25.0

            if mains_amp > 0.1:
                # Fundamental 50 Hz + small 3rd harmonic (150 Hz)
                phase_ch = 0.0 if ch == 0 else 0.45
                mains = (
                    np.sin(2.0 * np.pi * 50.0 * t_batch + phase_ch) * 0.90 +
                    np.sin(2.0 * np.pi * 150.0 * t_batch + phase_ch * 2.0) * 0.10
                )
                ch_signal += (mains * mains_amp).astype(np.float32)

            # ------------------------------------------------------------------
            # 5. Motion Artifacts (< 5 Hz baseline sway and transients)
            # ------------------------------------------------------------------
            if self.artifact_strength > 0.0 or self._artifact_time_remaining > 0.0:
                # Slow baseline wander (1.5 Hz & 3.2 Hz)
                wander = (
                    np.sin(2.0 * np.pi * 1.5 * t_batch) * 0.7 +
                    np.sin(2.0 * np.pi * 3.2 * t_batch) * 0.3
                )
                ch_signal += (wander * (self.artifact_strength * 45.0)).astype(np.float32)

                # Transient shock if active
                if self._artifact_time_remaining > 0.0:
                    transient = np.sin(2.0 * np.pi * self._artifact_freq_hz * t_batch) * self._artifact_amp_uv
                    ch_signal += transient.astype(np.float32)

            output[ch, :] = ch_signal

        return output
