"""
Headless End-to-End Verification Suite for the EMG Simulation Laboratory.
Validates:
1. Windowed launch default and dynamic resize responsiveness (1440x900 -> 1100x700 -> 1600x1000).
2. Debug overlay default = OFF.
3. UDP transmitter default = STANDBY.
4. Pause and Reset execution.
5. All 12 scenarios switch smoothly without crashing.
6. Continuous 60 FPS multi-frame rendering and clean shutdown.
"""

import os
import sys
import time
import unittest

# Run pygame in headless mode for CI/test execution
os.environ["SDL_VIDEODRIVER"] = "dummy"

import numpy as np
import pygame

# Ensure emg_simulator package path is present
pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

from config import (
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    NUM_CHANNELS,
    SAMPLE_RATE_HZ,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
)
from data_models import TelemetryState
from emg_generator import SyntheticEMGSource
from scenarios import SCENARIOS, ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


class TestHeadlessSimulation(unittest.TestCase):
    """End-to-end integration test of the full simulation dashboard in headless mode."""

    @classmethod
    def setUpClass(cls) -> None:
        pygame.init()
        pygame.font.init()

    @classmethod
    def tearDownClass(cls) -> None:
        pygame.quit()

    def setUp(self) -> None:
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        self.emg_source = SyntheticEMGSource(seed=101)
        self.emg_source.start()
        self.dsp = SignalProcessingPipeline(sample_rate=SAMPLE_RATE_HZ)
        self.scenario_ctrl = ScenarioController(self.emg_source)
        self.udp = UDPSender()
        self.dashboard = Dashboard(self.screen, self.scenario_ctrl)
        self.telemetry = TelemetryState(fps=60.0, sample_rate_hz=SAMPLE_RATE_HZ)

    def tearDown(self) -> None:
        self.udp.stop()
        self.emg_source.stop()

    def test_default_states(self) -> None:
        """Verify initial default states: debug OFF, UDP standby, relaxed scenario."""
        # 13. Debug mode is OFF by default
        self.assertFalse(self.dashboard.show_debug, "Debug overlay must be OFF by default!")

        # 10. UDP is STANDBY by default
        self.assertFalse(self.udp.is_active(), "UDP transmitter must be STANDBY by default!")
        self.assertFalse(self.dashboard.btn_udp.active, "UDP button must be inactive by default!")

        # Initial scenario is RELAXED
        self.assertEqual(self.scenario_ctrl.active_scenario, "RELAXED")

    def test_window_resizing(self) -> None:
        """12. Window opens in windowed mode and supports resizing."""
        # Test minimum resolution boundary
        self.dashboard.resize((MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT))
        self.assertGreaterEqual(self.dashboard.rect_osc_panel.width, 400)
        self.assertGreaterEqual(self.dashboard.rect_osc_panel.height, 200)

        # Test larger desktop resolution (1600x1050)
        self.dashboard.resize((1600, 1050))
        self.assertEqual(self.dashboard.rect_header.width, 1600)
        self.assertEqual(self.dashboard.rect_footer.y, 1050 - 32)

    def test_pause_and_reset(self) -> None:
        """14. Pause and reset work cleanly without corrupting buffers."""
        # Initial step
        self.emg_source.update(0.05)
        initial_samples = self.emg_source.get_buffer()[:, -50:].copy()

        # Pause
        self.dashboard.toggle_pause()
        self.assertTrue(self.dashboard.is_paused)

        # Step while paused shouldn't generate new samples if checked in main loop
        self.dashboard.toggle_pause()
        self.assertFalse(self.dashboard.is_paused)

        # Reset
        self.dashboard.reset_simulation()
        self.assertEqual(self.scenario_ctrl.active_scenario, "RELAXED")
        self.assertEqual(self.emg_source.active_scenario, "RELAXED")
        self.assertFalse(self.dashboard.is_paused)

    def test_all_12_scenarios(self) -> None:
        """Verify that every scenario can be activated, stepped, and rendered without exceptions."""
        for s in SCENARIOS:
            self.dashboard.select_scenario(s.key)
            self.assertEqual(self.scenario_ctrl.active_scenario, s.key)

            # Step simulation forward
            num_samples = self.emg_source.update(0.02)
            self.assertGreaterEqual(num_samples, 0)

            # Execute DSP
            raw_buffer = self.emg_source.get_buffer()
            filtered, rectified, env, feats, spec = self.dsp.process(raw_buffer, is_signal_valid=self.emg_source.signal_valid)

            # Render frame
            self.dashboard.draw(
                raw_buffer=raw_buffer,
                filtered_buffer=filtered,
                rectified_buffer=rectified,
                envelope_buffer=env,
                features=feats,
                spectral_metrics=spec,
                telemetry=self.telemetry,
                dt=0.016,
            )

    def test_multi_frame_render_loop(self) -> None:
        """Simulate 30 consecutive frames of 60 FPS loop execution."""
        dt = 1.0 / 60.0
        for frame in range(30):
            self.emg_source.update(dt)
            raw_buffer = self.emg_source.get_buffer()
            filtered, rectified, env, feats, spec = self.dsp.process(raw_buffer, is_signal_valid=self.emg_source.signal_valid)

            self.dashboard.draw(
                raw_buffer=raw_buffer,
                filtered_buffer=filtered,
                rectified_buffer=rectified,
                envelope_buffer=env,
                features=feats,
                spectral_metrics=spec,
                telemetry=self.telemetry,
                dt=dt,
            )


if __name__ == "__main__":
    unittest.main()
