"""
Headless Visual Verification and Snapshot Capture Script for EMG Laboratory.
Saves high-resolution PNG captures of the dashboard across multiple scenarios:
1. Relaxed baseline state
2. Strong contraction state (showing muscle glow and envelope dynamics)
3. 50 Hz Mains interference state (showing spectral peak)
4. Motion artifact state
5. Signal loss state
6. Engineering diagnostic debug overlay
"""

import os
import sys
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame
import numpy as np

# Ensure emg_simulator package path is present
pkg_dir = os.path.dirname(os.path.abspath(__file__))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

from config import SAMPLE_RATE_HZ, SCREEN_HEIGHT, SCREEN_WIDTH
from data_models import TelemetryState
from emg_generator import SyntheticEMGSource
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


def capture_all_snapshots() -> None:
    pygame.init()
    pygame.font.init()

    snapshot_dir = os.path.join(pkg_dir, "snapshots")
    os.makedirs(snapshot_dir, exist_ok=True)

    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    emg_source = SyntheticEMGSource(seed=555)
    emg_source.start()

    dsp = SignalProcessingPipeline(sample_rate=SAMPLE_RATE_HZ)
    scenario_ctrl = ScenarioController(emg_source)
    udp = UDPSender()
    dashboard = Dashboard(screen, scenario_ctrl)
    telemetry = TelemetryState(fps=60.0, sample_rate_hz=SAMPLE_RATE_HZ)

    from gesture_classifier import GestureClassifier

    classifier = GestureClassifier()

    def step_and_render(num_frames: int = 40) -> None:
        dt = 1.0 / 60.0
        for _ in range(num_frames):
            emg_source.update(dt)
            raw_buf = emg_source.get_buffer()
            filt_buf, rect_buf, env_buf, feats, spec = dsp.process(raw_buf, is_signal_valid=emg_source.signal_valid)
            g_state, _ = classifier.process(feats, signal_valid=emg_source.signal_valid)
            telemetry.fps = 60.0
            telemetry.dsp_latency_ms = dsp.latest_latency_ms
            telemetry.scenario_name = scenario_ctrl.active_scenario
            telemetry.signal_valid = emg_source.signal_valid
            telemetry.voltage_scale_uv = dashboard.voltage_scale_uv
            dashboard.draw(
                raw_buffer=raw_buf,
                filtered_buffer=filt_buf,
                rectified_buffer=rect_buf,
                envelope_buffer=env_buf,
                features=feats,
                spectral_metrics=spec,
                telemetry=telemetry,
                gesture_state=g_state,
                dt=dt,
            )

    # 1. Snapshot: Relaxed State -> REST
    dashboard.select_scenario("RELAXED")
    classifier.reset()
    step_and_render(40)
    path_relaxed = os.path.join(snapshot_dir, "01_emg_relaxed_baseline.png")
    pygame.image.save(screen, path_relaxed)
    print(f"[Captured] {path_relaxed}")

    # 2. Snapshot: Flexor Activation
    dashboard.select_scenario("LIGHT CONTRACTION")
    classifier.reset()
    step_and_render(40)
    path_flexor = os.path.join(snapshot_dir, "02_emg_flexor_activation.png")
    pygame.image.save(screen, path_flexor)
    print(f"[Captured] {path_flexor}")

    # 3. Snapshot: Strong Contraction -> HAND_CLENCH
    dashboard.select_scenario("STRONG CONTRACTION")
    classifier.reset()
    step_and_render(40)
    path_strong = os.path.join(snapshot_dir, "03_emg_hand_clench.png")
    pygame.image.save(screen, path_strong)
    print(f"[Captured] {path_strong}")

    # 4. Snapshot: Double Clench Scenario
    dashboard.select_scenario("DOUBLE CLENCH")
    classifier.reset()
    step_and_render(65)
    path_double = os.path.join(snapshot_dir, "04_emg_double_clench.png")
    pygame.image.save(screen, path_double)
    print(f"[Captured] {path_double}")

    # 5. Snapshot: Signal Loss State -> UNKNOWN
    dashboard.select_scenario("SIGNAL LOSS")
    step_and_render(40)
    path_loss = os.path.join(snapshot_dir, "05_emg_signal_loss_unknown.png")
    pygame.image.save(screen, path_loss)
    print(f"[Captured] {path_loss}")

    # 6. Snapshot: Debug Overlay ON
    dashboard.select_scenario("STRONG CONTRACTION")
    dashboard.show_debug = True
    step_and_render(40)
    path_debug = os.path.join(snapshot_dir, "06_emg_debug_overlay.png")
    pygame.image.save(screen, path_debug)
    print(f"[Captured] {path_debug}")

    udp.stop()
    emg_source.stop()
    pygame.quit()
    print("[Verification] All visual snapshots captured successfully!")


if __name__ == "__main__":
    capture_all_snapshots()
