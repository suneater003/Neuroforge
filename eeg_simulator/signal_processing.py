"""
Digital Signal Processing (DSP) Pipeline Module.
Implements Butterworth band-pass, IIR notch, Hanning windowing, Welch PSD,
absolute/relative band power extraction, and scientifically neutral activity indices.
"""

import time
from typing import Dict, Tuple
import numpy as np
from scipy import signal

from config import (
    ANALYSIS_WINDOW_SAMPLES,
    BANDS,
    FILTER_HIGHCUT_HZ,
    FILTER_LOWCUT_HZ,
    FILTER_ORDER,
    NOTCH_FREQ_HZ,
    NOTCH_QUALITY_FACTOR,
    NUM_CHANNELS,
    PSD_FMAX_HZ,
    SAMPLE_RATE_HZ,
)


class SignalProcessingPipeline:
    """Production-grade DSP Pipeline for 4-Channel EEG Test Bench.
    
    Transforms raw microvolt potentials into filtered waveforms, continuous PSD,
    and standardized physiological band power metrics.
    """

    def __init__(self) -> None:
        self.sample_rate = SAMPLE_RATE_HZ
        self.notch_enabled = True

        # Precompute Second-Order Sections (SOS) for 4th-order Butterworth bandpass (0.5 - 45 Hz)
        # SOS format provides optimal numerical stability compared to [b, a] transfer functions
        self.sos_bandpass = signal.butter(
            N=FILTER_ORDER,
            Wn=[FILTER_LOWCUT_HZ, FILTER_HIGHCUT_HZ],
            btype="bandpass",
            fs=self.sample_rate,
            output="sos",
        )

        # Precompute 50 Hz Notch filter (IIR filter)
        self.b_notch, self.a_notch = signal.iirnotch(
            w0=NOTCH_FREQ_HZ,
            Q=NOTCH_QUALITY_FACTOR,
            fs=self.sample_rate,
        )

        # State storage for latest processed metrics
        self.latest_latency_ms: float = 0.0
        self.latest_psd_freqs: np.ndarray = np.array([], dtype=np.float32)
        self.latest_psd_curves: np.ndarray = np.array([], dtype=np.float32) # (channels, freqs)
        self.latest_mean_psd: np.ndarray = np.array([], dtype=np.float32)   # (freqs,)

        self.latest_band_powers: Dict[str, float] = {b: 0.0 for b in BANDS}
        self.latest_relative_powers: Dict[str, float] = {b: 0.25 for b in BANDS}
        self.latest_total_power: float = 1.0
        self.latest_activity_index: float = 0.5

        # Per-channel metrics
        self.latest_channel_activities: np.ndarray = np.zeros(NUM_CHANNELS, dtype=np.float32)
        self.latest_channel_band_powers: Dict[str, np.ndarray] = {
            b: np.zeros(NUM_CHANNELS, dtype=np.float32) for b in BANDS
        }

    def filter_signal(self, raw_buffer: np.ndarray) -> np.ndarray:
        """Apply zero-phase Butterworth bandpass (0.5-45 Hz) and optional 50 Hz notch."""
        # raw_buffer shape: (num_channels, n_samples)
        if raw_buffer.shape[1] < (FILTER_ORDER * 3):
            return raw_buffer.copy()

        # Zero-phase forward-backward filtering using SOS
        filtered = signal.sosfiltfilt(self.sos_bandpass, raw_buffer, axis=1)

        # Apply 50 Hz notch if enabled
        if self.notch_enabled:
            # Zero-phase IIR notch filtering
            filtered = signal.filtfilt(self.b_notch, self.a_notch, filtered, axis=1)

        return filtered

    def process(self, raw_buffer: np.ndarray) -> Tuple[np.ndarray, Dict]:
        """Execute full DSP pipeline on current signal buffer.
        
        Returns:
            filtered_signal: np.ndarray of shape (num_channels, buffer_len)
            metrics_dict: Dictionary with computed PSD, band powers, and activity index
        """
        t_start = time.perf_counter()

        # Step 1 & 2: Bandpass & Notch filtering
        filtered = self.filter_signal(raw_buffer)

        # Step 3: Analysis Window extraction (last ANALYSIS_WINDOW_SAMPLES)
        n_samples = min(raw_buffer.shape[1], ANALYSIS_WINDOW_SAMPLES)
        analysis_data = filtered[:, -n_samples:]

        # Step 4: Power Spectral Density (PSD) using Welch's method with Hann window
        freqs, psd = signal.welch(
            analysis_data,
            fs=self.sample_rate,
            window="hann",
            nperseg=n_samples,
            scaling="density",
            axis=1,
        )

        # Mask frequencies up to PSD_FMAX_HZ (45 Hz)
        f_mask = (freqs >= 0.5) & (freqs <= PSD_FMAX_HZ)
        freqs_bounded = freqs[f_mask]
        psd_bounded = psd[:, f_mask]  # shape: (NUM_CHANNELS, len(freqs_bounded))
        mean_psd = np.mean(psd_bounded, axis=0)

        # Step 5: Numerical Band Power Integration across physiological frequency bands
        band_powers_per_channel: Dict[str, np.ndarray] = {}
        global_band_powers: Dict[str, float] = {}

        for band_name, (f_low, f_high) in BANDS.items():
            band_mask = (freqs_bounded >= f_low) & (freqs_bounded <= f_high)
            if np.any(band_mask):
                # Trapezoidal integration across frequency bins: µV²
                # Uses scipy.integrate.trapezoid for NumPy 2.0+ compatibility
                try:
                    from scipy.integrate import trapezoid
                    ch_power = trapezoid(psd_bounded[:, band_mask], freqs_bounded[band_mask], axis=1)
                except ImportError:
                    ch_power = np.sum(psd_bounded[:, band_mask], axis=1) * (freqs_bounded[1] - freqs_bounded[0])
            else:
                ch_power = np.zeros(NUM_CHANNELS, dtype=np.float32)
            band_powers_per_channel[band_name] = ch_power
            global_band_powers[band_name] = float(np.mean(ch_power))

        # Step 6: Total Power across all physiological bands (µV²)
        total_power = sum(global_band_powers.values())
        if total_power <= 1e-6:
            total_power = 1e-6

        # Step 7: Relative Band Powers (dimensionless ratio, sum = 1.0)
        relative_powers: Dict[str, float] = {
            b: global_band_powers[b] / total_power for b in BANDS
        }

        # Step 8: Scientifically Neutral EEG Activity Index
        # Ratio of high-frequency cognitive rhythms (Alpha + Beta) to slow rhythms (Delta + Theta)
        # Transformed smoothly via sigmoid-like saturation into [0.0, 1.0]
        slow_power = global_band_powers["delta"] + global_band_powers["theta"] + 1e-6
        fast_power = global_band_powers["alpha"] + global_band_powers["beta"]
        spectral_ratio = fast_power / slow_power
        # Bounded index in [0, 1] using algebraic sigmoid
        activity_index = float(spectral_ratio / (1.0 + spectral_ratio))

        # Step 9: Per-Channel Instantaneous Activity (normalized RMS over recent window)
        recent_window = filtered[:, -int(0.25 * self.sample_rate):] # 250ms RMS
        rms = np.sqrt(np.mean(recent_window ** 2, axis=1))
        # Normalize RMS (nominal 15-40 µV maps to ~0.3 - 0.8)
        norm_activity = np.clip(rms / 45.0, 0.05, 1.0)

        # Store cache
        self.latest_latency_ms = (time.perf_counter() - t_start) * 1000.0
        self.latest_psd_freqs = freqs_bounded
        self.latest_psd_curves = psd_bounded
        self.latest_mean_psd = mean_psd
        self.latest_band_powers = global_band_powers
        self.latest_relative_powers = relative_powers
        self.latest_total_power = total_power
        self.latest_activity_index = activity_index
        self.latest_channel_activities = norm_activity
        self.latest_channel_band_powers = band_powers_per_channel

        metrics = {
            "latency_ms": self.latest_latency_ms,
            "freqs": freqs_bounded,
            "psd": psd_bounded,
            "mean_psd": mean_psd,
            "band_powers": global_band_powers,
            "relative_powers": relative_powers,
            "total_power": total_power,
            "activity_index": activity_index,
            "channel_activities": norm_activity,
            "channel_band_powers": band_powers_per_channel,
        }

        return filtered, metrics
