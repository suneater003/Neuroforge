"""
Automated Unit Tests for the EMG Digital Signal Processing (DSP) Pipeline.
Verifies Butterworth bandpass stability, Nyquist validation, full-wave rectification,
linear envelope extraction, RMS, MAV, and Welch PSD spectral metrics.
"""

import os
import sys
import unittest
import numpy as np

# Ensure emg_simulator package path is present
pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

from config import BUFFER_SIZE_SAMPLES, NUM_CHANNELS, SAMPLE_RATE_HZ
from emg_generator import SyntheticEMGSource
from signal_processing import SignalProcessingPipeline


class TestEMGDSP(unittest.TestCase):
    """Test suite for SignalProcessingPipeline."""

    def setUp(self) -> None:
        self.dsp = SignalProcessingPipeline(sample_rate=SAMPLE_RATE_HZ)
        self.generator = SyntheticEMGSource(seed=888)
        self.generator.start()

    def tearDown(self) -> None:
        self.generator.stop()

    def test_nyquist_and_filter_validation(self) -> None:
        """8. Filter parameters must be safely validated against Nyquist limit."""
        # 1000 Hz sampling rate: Nyquist is 500 Hz. 450 Hz highcut is strictly valid.
        dsp_1000 = SignalProcessingPipeline(sample_rate=1000)
        self.assertTrue(dsp_1000.has_notch)
        self.assertIsNotNone(dsp_1000.sos_bandpass)

        # 500 Hz sampling rate: Nyquist is 250 Hz. 450 Hz highcut MUST be clamped safely.
        dsp_500 = SignalProcessingPipeline(sample_rate=500)
        self.assertIsNotNone(dsp_500.sos_bandpass)
        self.assertTrue(dsp_500.has_notch)

        # Low sampling rate (e.g. 80 Hz): Nyquist 40 Hz < 50 Hz notch -> notch disabled cleanly
        dsp_80 = SignalProcessingPipeline(sample_rate=80)
        self.assertFalse(dsp_80.has_notch)

    def test_rectification_non_negative(self) -> None:
        """5. Full-wave rectification must produce non-negative values."""
        raw_buffer = self.generator.get_buffer()
        filtered = self.dsp.filter_signal(raw_buffer)
        rectified = self.dsp.rectify_signal(filtered)

        self.assertTrue(np.all(rectified >= 0.0), "Rectified signal contains negative values!")
        np.testing.assert_allclose(rectified, np.abs(filtered), err_msg="Rectification must equal abs(filtered).")

    def test_linear_envelope_extraction(self) -> None:
        """Linear envelope must be non-negative and smoother than raw rectified signal."""
        raw_buffer = self.generator.get_buffer()
        filtered = self.dsp.filter_signal(raw_buffer)
        rectified = self.dsp.rectify_signal(filtered)
        envelope = self.dsp.extract_envelope(rectified)

        self.assertTrue(np.all(envelope >= 0.0), "Linear envelope contains negative values!")
        self.assertEqual(envelope.shape, rectified.shape)

        # Envelope high-frequency noise variance should be markedly lower than raw rectified spikes
        diff_rect = np.diff(rectified[0])
        diff_env = np.diff(envelope[0])
        self.assertLess(np.var(diff_env), np.var(diff_rect) * 0.2, "Envelope must exhibit low-pass smoothing.")

    def test_rms_and_mav_finite_and_non_negative(self) -> None:
        """4. RMS and MAV must be finite, non-negative, and mathematically bounded."""
        raw_buffer = self.generator.get_buffer()
        filtered, rectified, envelope, features, spectral = self.dsp.process(raw_buffer)

        for ch_key, feats in features.items():
            self.assertGreaterEqual(feats.rms, 0.0, f"RMS for {ch_key} is negative!")
            self.assertGreaterEqual(feats.mav, 0.0, f"MAV for {ch_key} is negative!")
            self.assertTrue(np.isfinite(feats.rms), f"RMS for {ch_key} is not finite!")
            self.assertTrue(np.isfinite(feats.mav), f"MAV for {ch_key} is not finite!")
            # For zero-mean or quasi-zero-mean signals, RMS >= MAV always holds by Cauchy-Schwarz inequality
            self.assertGreaterEqual(feats.rms, feats.mav * 0.95)

    def test_welch_psd_and_frequency_indices(self) -> None:
        """Welch PSD power spectrum and MDF/MNF calculations."""
        raw_buffer = self.generator.get_buffer()
        filtered, rectified, envelope, features, spectral = self.dsp.process(raw_buffer)

        freqs = spectral["freqs"]
        psd = spectral["psd"]
        self.assertGreater(len(freqs), 0)
        self.assertEqual(psd.shape[0], NUM_CHANNELS)
        self.assertTrue(np.all(psd >= 0.0), "PSD must be non-negative!")
        self.assertLessEqual(np.max(freqs), 500.0, "Frequencies should not exceed 500 Hz (Nyquist).")

        for ch_key, feats in features.items():
            self.assertGreater(feats.mdf, 10.0, f"Median frequency for {ch_key} is unexpectedly low!")
            self.assertGreater(feats.mnf, 10.0, f"Mean frequency for {ch_key} is unexpectedly low!")


if __name__ == "__main__":
    unittest.main()
