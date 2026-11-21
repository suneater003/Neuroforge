"""
Automated Unit Tests for the Synthetic Surface EMG Generator.
Verifies finite numbers, bounded buffer constraints, Henneman recruitment scaling,
seed determinism, 50 Hz interference, and signal-loss behavior.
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


class TestEMGGenerator(unittest.TestCase):
    """Test suite for SyntheticEMGSource."""

    def setUp(self) -> None:
        self.generator = SyntheticEMGSource(seed=12345)
        self.generator.start()

    def tearDown(self) -> None:
        self.generator.stop()

    def test_finite_samples_generated(self) -> None:
        """1. Both channels must generate finite numerical samples (no NaN or Inf)."""
        # Step forward by 0.1 seconds (100 samples)
        n = self.generator.update(0.1)
        self.assertGreater(n, 0)

        buf = self.generator.get_buffer()
        self.assertEqual(buf.shape, (NUM_CHANNELS, BUFFER_SIZE_SAMPLES))
        self.assertTrue(np.all(np.isfinite(buf)), "Generated buffer contains non-finite numbers!")

    def test_buffer_remains_bounded(self) -> None:
        """2. Circular rolling buffer must maintain invariant bounded dimensions over time."""
        initial_shape = self.generator.get_buffer().shape
        for _ in range(50):
            self.generator.update(0.016)
        final_shape = self.generator.get_buffer().shape
        self.assertEqual(initial_shape, final_shape)
        self.assertEqual(final_shape, (NUM_CHANNELS, BUFFER_SIZE_SAMPLES))

    def test_strong_contraction_produces_higher_envelope_than_relaxed(self) -> None:
        """3. Strong contraction must produce higher average amplitude/envelope than relaxation."""
        gen_relaxed = SyntheticEMGSource(seed=999)
        gen_relaxed.start()
        gen_relaxed.set_activations(0.04, 0.04)
        for _ in range(30):
            gen_relaxed.update(0.02)
        relaxed_buf = gen_relaxed.get_buffer()[0, -1000:]
        relaxed_rms = np.sqrt(np.mean(relaxed_buf ** 2))
        gen_relaxed.stop()

        gen_strong = SyntheticEMGSource(seed=999)
        gen_strong.start()
        gen_strong.set_activations(0.90, 0.90)
        for _ in range(30):
            gen_strong.update(0.02)
        strong_buf = gen_strong.get_buffer()[0, -1000:]
        strong_rms = np.sqrt(np.mean(strong_buf ** 2))
        gen_strong.stop()

        self.assertGreater(
            strong_rms,
            relaxed_rms * 2.0,
            f"Strong RMS ({strong_rms:.2f} µV) should substantially exceed Relaxed RMS ({relaxed_rms:.2f} µV)",
        )

    def test_signal_loss_mode(self) -> None:
        """6. Signal-loss mode reports invalid data and flat line."""
        self.generator.set_parameters(signal_valid=False)
        self.assertFalse(self.generator.is_connected())
        self.generator.update(0.05)
        latest_samples = self.generator.get_buffer()[:, -50:]
        self.assertTrue(np.all(latest_samples == 0.0), "Signal loss should produce zero potentials.")

    def test_mains_interference_component(self) -> None:
        """7. 50 Hz power-line interference introduces the intended frequency component."""
        gen_clean = SyntheticEMGSource(seed=777)
        gen_clean.start()
        gen_clean.set_activations(0.0, 0.0)
        gen_clean.set_parameters(noise_floor_uv=0.0, mains_50hz_amp_uv=0.0)
        for _ in range(100):
            gen_clean.update(0.02)
        clean_buf = gen_clean.get_buffer()[0, -1000:]
        gen_clean.stop()

        gen_mains = SyntheticEMGSource(seed=777)
        gen_mains.start()
        gen_mains.set_activations(0.0, 0.0)
        gen_mains.set_parameters(noise_floor_uv=0.0, mains_50hz_amp_uv=40.0)
        for _ in range(100):
            gen_mains.update(0.02)
        mains_buf = gen_mains.get_buffer()[0, -1000:]
        gen_mains.stop()

        # The mains buffer should have higher standard deviation due to the 50 Hz sinusoidal wave
        self.assertGreater(np.std(mains_buf), np.std(clean_buf) + 15.0)

    def test_deterministic_seed(self) -> None:
        """Generator must produce identical outputs when initialized with identical seeds."""
        g1 = SyntheticEMGSource(seed=4242)
        g1.start()
        g1.set_activations(0.5, 0.5)
        for _ in range(10):
            g1.update(0.016)
        b1 = g1.get_buffer()
        g1.stop()

        g2 = SyntheticEMGSource(seed=4242)
        g2.start()
        g2.set_activations(0.5, 0.5)
        for _ in range(10):
            g2.update(0.016)
        b2 = g2.get_buffer()
        g2.stop()

        np.testing.assert_allclose(b1, b2, atol=1e-5, err_msg="Identical seeds must yield deterministic output.")


if __name__ == "__main__":
    unittest.main()
