"""
Digital Signal Processing (DSP) Pipeline Module for Surface EMG.
Implements:
1. Zero-phase Butterworth band-pass filter (20 - 450 Hz) with Nyquist validation.
2. 50 Hz IIR notch filter for mains suppression.
3. Full-wave rectification (|x[n]|).
4. Linear envelope low-pass smoothing filter (6 Hz cutoff).
5. Moving-window Root Mean Square (RMS).
6. Moving-window Mean Absolute Value (MAV).
7. Normalized simulated muscle activation index.
8. Welch Power Spectral Density (PSD) with Median Frequency (MDF) and Mean Frequency (MNF).
"""

import time
from typing import Dict, Optional, Tuple, Any
import numpy as np
from scipy import signal

from config import (
    ANALYSIS_WINDOW_SAMPLES,
    CHANNEL_KEYS,
    DEFAULT_VOLTAGE_SCALE_UV,
    ENVELOPE_CUTOFF_HZ,
    ENVELOPE_FILTER_ORDER,
    FEATURE_WINDOW_SAMPLES,
    FILTER_HIGHCUT_HZ,
    FILTER_LOWCUT_HZ,
    FILTER_ORDER,
    NOTCH_FREQ_HZ,
    NOTCH_QUALITY_FACTOR,
    NUM_CHANNELS,
    PSD_FMAX_HZ,
    REFERENCE_MAX_RMS_UV,
    SAMPLE_RATE_HZ,
)
from data_models import ChannelFeatures


class SignalProcessingPipeline:
    """Production-grade DSP Pipeline for 2-Channel Surface EMG Simulation."""

    def __init__(self, sample_rate: int = SAMPLE_RATE_HZ) -> None:
        self.sample_rate = sample_rate
        self.notch_enabled = True
        self.reference_max_rms_uv = REFERENCE_MAX_RMS_UV
        self.envelope_cutoff_hz = ENVELOPE_CUTOFF_HZ

        # Validate and construct digital filters
        self._init_filters()

        # Cache for latest processed results
        self.latest_latency_ms: float = 0.0
        self.latest_features: Dict[str, ChannelFeatures] = {
            key: ChannelFeatures() for key in CHANNEL_KEYS
        }
        self.latest_freqs: np.ndarray = np.array([], dtype=np.float32)
        self.latest_psd: np.ndarray = np.zeros((NUM_CHANNELS, 0), dtype=np.float32)
        self.latest_mean_psd: np.ndarray = np.array([], dtype=np.float32)

    def _init_filters(self) -> None:
        """Validate filter boundaries against Nyquist limit and build SOS filters."""
        nyquist = self.sample_rate / 2.0

        # Educational bandpass: 20 Hz to 450 Hz
        # Strictly clamp highcut below 95% of Nyquist to prevent mathematical instability
        lowcut = max(1.0, min(FILTER_LOWCUT_HZ, nyquist - 10.0))
        highcut = min(FILTER_HIGHCUT_HZ, nyquist * 0.92)

        if lowcut >= highcut:
            lowcut = 10.0
            highcut = max(20.0, nyquist * 0.8)

        # SOS (Second-Order Sections) format provides superior numerical stability
        self.sos_bandpass = signal.butter(
            N=FILTER_ORDER,
            Wn=[lowcut, highcut],
            btype="bandpass",
            fs=self.sample_rate,
            output="sos",
        )

        # 50 Hz Notch filter
        if NOTCH_FREQ_HZ < (nyquist - 2.0):
            self.b_notch, self.a_notch = signal.iirnotch(
                w0=NOTCH_FREQ_HZ,
                Q=NOTCH_QUALITY_FACTOR,
                fs=self.sample_rate,
            )
            self.has_notch = True
        else:
            self.has_notch = False

        # Envelope low-pass filter (typically 4 - 10 Hz, default 6 Hz)
        env_cut = max(0.5, min(self.envelope_cutoff_hz, nyquist * 0.45))
        self.sos_envelope = signal.butter(
            N=ENVELOPE_FILTER_ORDER,
            Wn=env_cut,
            btype="lowpass",
            fs=self.sample_rate,
            output="sos",
        )

    def set_envelope_cutoff(self, cutoff_hz: float) -> None:
        """Update envelope smoothing cutoff frequency with validation."""
        self.envelope_cutoff_hz = max(1.0, min(25.0, float(cutoff_hz)))
        self._init_filters()

    def filter_signal(self, raw_buffer: np.ndarray) -> np.ndarray:
        """Apply zero-phase Butterworth bandpass (20-450 Hz) and optional 50 Hz notch."""
        # raw_buffer shape: (NUM_CHANNELS, n_samples)
        if raw_buffer.shape[1] < (FILTER_ORDER * 4):
            return raw_buffer.copy()

        # Zero-phase forward-backward filtering using SOS
        filtered = signal.sosfiltfilt(self.sos_bandpass, raw_buffer, axis=1)

        # Optional 50 Hz notch filter
        if self.notch_enabled and self.has_notch:
            filtered = signal.filtfilt(self.b_notch, self.a_notch, filtered, axis=1)

        return filtered

    def rectify_signal(self, filtered_buffer: np.ndarray) -> np.ndarray:
        """Full-wave rectification: |x[n]|."""
        return np.abs(filtered_buffer)

    def extract_envelope(self, rectified_buffer: np.ndarray) -> np.ndarray:
        """Linear envelope extraction via low-pass filtering the rectified signal."""
        if rectified_buffer.shape[1] < (ENVELOPE_FILTER_ORDER * 4):
            return rectified_buffer.copy()

        # Low-pass filter rectified potentials to trace muscle activation dynamics
        envelope = signal.sosfiltfilt(self.sos_envelope, rectified_buffer, axis=1)
        # Enforce non-negativity on physical envelope
        return np.maximum(0.0, envelope)

    @staticmethod
    def compute_rms(signal_window: np.ndarray) -> float:
        """Calculate Root Mean Square (RMS) over a temporal window."""
        if signal_window.size == 0:
            return 0.0
        return float(np.sqrt(np.mean(signal_window ** 2)))

    @staticmethod
    def compute_mav(signal_window: np.ndarray) -> float:
        """Calculate Mean Absolute Value (MAV) over a temporal window."""
        if signal_window.size == 0:
            return 0.0
        return float(np.mean(np.abs(signal_window)))

    @staticmethod
    def compute_spectral_indices(freqs: np.ndarray, psd: np.ndarray) -> Tuple[float, float]:
        """Compute Median Frequency (MDF) and Mean Frequency (MNF) from power spectrum."""
        if freqs.size == 0 or np.sum(psd) <= 1e-12:
            return 0.0, 0.0

        total_power = np.sum(psd)
        # Mean Frequency: spectral centroid
        mnf = float(np.sum(freqs * psd) / total_power)

        # Median Frequency: 50% cumulative power point
        cum_power = np.cumsum(psd)
        idx_half = np.searchsorted(cum_power, total_power * 0.5)
        idx_half = min(idx_half, len(freqs) - 1)
        mdf = float(freqs[idx_half])

        return mdf, mnf

    def process(
        self,
        raw_buffer: np.ndarray,
        is_signal_valid: bool = True,
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray, Dict[str, ChannelFeatures], Dict[str, Any]]:
        """Execute full real-time DSP pipeline on current signal buffer.
        
        Returns:
            filtered_buffer: (NUM_CHANNELS, N)
            rectified_buffer: (NUM_CHANNELS, N)
            envelope_buffer: (NUM_CHANNELS, N)
            features: Dict[str, ChannelFeatures]
            spectral_metrics: Dict with frequencies, PSD curves, MDF, MNF, and latency
        """
        t_start = time.perf_counter()

        # Step 1: Bandpass & Notch filtering
        filtered_buffer = self.filter_signal(raw_buffer)

        # Step 2: Full-wave rectification
        rectified_buffer = self.rectify_signal(filtered_buffer)

        # Step 3: Linear envelope smoothing
        envelope_buffer = self.extract_envelope(rectified_buffer)

        # Step 4: Windowed feature extraction (last FEATURE_WINDOW_SAMPLES)
        feat_samples = min(raw_buffer.shape[1], FEATURE_WINDOW_SAMPLES)
        features: Dict[str, ChannelFeatures] = {}

        # Step 5: Frequency Spectrum Estimation (Welch PSD on last ANALYSIS_WINDOW_SAMPLES)
        spec_samples = min(raw_buffer.shape[1], ANALYSIS_WINDOW_SAMPLES)
        analysis_data = filtered_buffer[:, -spec_samples:]

        if is_signal_valid and spec_samples >= 64:
            freqs, psd = signal.welch(
                analysis_data,
                fs=self.sample_rate,
                window="hann",
                nperseg=spec_samples,
                scaling="density",
                axis=1,
            )
            # Mask up to PSD_FMAX_HZ
            f_mask = (freqs >= 5.0) & (freqs <= PSD_FMAX_HZ)
            freqs_bounded = freqs[f_mask]
            psd_bounded = psd[:, f_mask]
            mean_psd = np.mean(psd_bounded, axis=0) if psd_bounded.shape[0] > 0 else np.array([])
        else:
            freqs_bounded = np.array([], dtype=np.float32)
            psd_bounded = np.zeros((NUM_CHANNELS, 0), dtype=np.float32)
            mean_psd = np.array([], dtype=np.float32)

        # Compute per-channel scalar metrics
        for ch_idx, key in enumerate(CHANNEL_KEYS):
            if is_signal_valid:
                ch_filt_win = filtered_buffer[ch_idx, -feat_samples:]
                ch_rect_win = rectified_buffer[ch_idx, -feat_samples:]
                ch_env_latest = float(envelope_buffer[ch_idx, -1]) if envelope_buffer.shape[1] > 0 else 0.0

                rms_val = self.compute_rms(ch_filt_win)
                mav_val = self.compute_mav(ch_filt_win)

                # Normalized simulated activation index (0.0 to 1.0)
                # Activation index = RMS / Reference_Max_RMS (clamped to 1.0)
                # Note: Educational simulation index, not clinical MVC.
                norm_act = min(1.0, max(0.0, rms_val / self.reference_max_rms_uv))

                # Spectral indices
                if psd_bounded.shape[1] > 0:
                    mdf, mnf = self.compute_spectral_indices(freqs_bounded, psd_bounded[ch_idx])
                else:
                    mdf, mnf = 0.0, 0.0

                raw_val = float(raw_buffer[ch_idx, -1]) if raw_buffer.shape[1] > 0 else 0.0
                filt_val = float(filtered_buffer[ch_idx, -1]) if filtered_buffer.shape[1] > 0 else 0.0
                rect_val = float(rectified_buffer[ch_idx, -1]) if rectified_buffer.shape[1] > 0 else 0.0

                cf = ChannelFeatures(
                    raw=raw_val,
                    filtered=filt_val,
                    rectified=rect_val,
                    envelope=ch_env_latest,
                    rms=rms_val,
                    mav=mav_val,
                    activation=norm_act,
                    mdf=mdf,
                    mnf=mnf,
                )
            else:
                cf = ChannelFeatures(
                    raw=0.0,
                    filtered=0.0,
                    rectified=0.0,
                    envelope=0.0,
                    rms=0.0,
                    mav=0.0,
                    activation=0.0,
                    mdf=0.0,
                    mnf=0.0,
                )
            features[key] = cf

        # Latency benchmark
        latency_ms = (time.perf_counter() - t_start) * 1000.0
        self.latest_latency_ms = latency_ms
        self.latest_features = features
        self.latest_freqs = freqs_bounded
        self.latest_psd = psd_bounded
        self.latest_mean_psd = mean_psd

        spectral_metrics = {
            "freqs": freqs_bounded,
            "psd": psd_bounded,
            "mean_psd": mean_psd,
            "latency_ms": latency_ms,
        }

        return filtered_buffer, rectified_buffer, envelope_buffer, features, spectral_metrics
