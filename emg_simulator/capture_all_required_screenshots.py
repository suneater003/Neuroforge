"""
Comprehensive Verification and High-Resolution Screenshot Capture for EMG Laboratory.
Captures all required states across standard and compact resolutions:
1. EMG at REST (1440x900 & 1280x720)
2. EMG at FLEXOR ACT (1440x900)
3. EMG at HAND CLENCH (1440x900)
4. EMG at CUSTOM scenario with sliders visible and highlighted (1440x900)
5. EMG Help overlay open (1440x900 & 1280x720)
"""

import os
import sys
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"

import numpy as np
import pygame

pkg_dir = os.path.dirname(os.path.abspath(__file__))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

from config import SAMPLE_RATE_HZ, SCREEN_HEIGHT, SCREEN_WIDTH
from data_models import TelemetryState
from emg_generator import SyntheticEMGSource
from gesture_classifier import GestureClassifier
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


def capture_all() -> None:
    pygame.init()
    pygame.font.init()

    snapshot_dir = os.path.join(pkg_dir, "snapshots", "emerald_glassmorphic_redesign")
    os.makedirs(snapshot_dir, exist_ok=True)

    resolutions = [
        ("1280x720", 1280, 720),
        ("1366x768", 1366, 768),
        ("1440x900", 1440, 900),
        ("1600x900", 1600, 900),
        ("1920x1080", 1920, 1080),
    ]

    for res_name, sw, sh in resolutions:
        screen = pygame.display.set_mode((sw, sh))
        emg_source = SyntheticEMGSource(seed=777)
        emg_source.start()
        dsp = SignalProcessingPipeline(sample_rate=SAMPLE_RATE_HZ)
        scenario_ctrl = ScenarioController(emg_source)
        udp = UDPSender()
        dashboard = Dashboard(screen, scenario_ctrl)
        dashboard.resize((sw, sh))
        telemetry = TelemetryState(fps=60.0, sample_rate_hz=SAMPLE_RATE_HZ)
        classifier = GestureClassifier()

        def run_frames(n: int = 40):
            dt = 1.0 / 60.0
            for _ in range(n):
                emg_source.update(dt)
                raw = emg_source.get_buffer()
                filt, rect, env, feats, spec = dsp.process(raw, is_signal_valid=emg_source.signal_valid)
                g_state, _ = classifier.process(feats, signal_valid=emg_source.signal_valid)
                telemetry.fps = 60.0
                telemetry.dsp_latency_ms = dsp.latest_latency_ms
                telemetry.scenario_name = scenario_ctrl.active_scenario
                telemetry.signal_valid = emg_source.signal_valid
                telemetry.voltage_scale_uv = dashboard.voltage_scale_uv
                dashboard.draw(raw, filt, rect, env, feats, spec, telemetry, g_state, dt)

        # 1. EMG at REST
        dashboard.select_scenario("RELAXED")
        classifier.reset()
        run_frames(45)
        p = os.path.join(snapshot_dir, f"emg_01_rest_{res_name}.png")
        pygame.image.save(screen, p)
        print(f"Captured: {p}")

        # 2. EMG at FLEXOR ACT
        dashboard.select_scenario("LIGHT CONTRACTION")
        classifier.reset()
        run_frames(45)
        p = os.path.join(snapshot_dir, f"emg_02_flexor_act_{res_name}.png")
        pygame.image.save(screen, p)
        print(f"Captured: {p}")

        # 3. EMG at HAND CLENCH
        dashboard.select_scenario("STRONG BOTH")
        classifier.reset()
        run_frames(50)
        p = os.path.join(snapshot_dir, f"emg_03_hand_clench_{res_name}.png")
        pygame.image.save(screen, p)
        print(f"Captured: {p}")

        # 4. EMG at CUSTOM scenario with sliders visible
        dashboard.select_scenario("CUSTOM")
        dashboard.slider_ch1_act.set_value(0.72)
        dashboard.slider_ch2_act.set_value(0.45)
        dashboard.slider_noise.set_value(6.0)
        dashboard.slider_mains.set_value(15.0)
        run_frames(45)
        p = os.path.join(snapshot_dir, f"emg_04_custom_sliders_{res_name}.png")
        pygame.image.save(screen, p)
        print(f"Captured: {p}")

        # 5. EMG Help overlay
        dashboard.toggle_help()

        # Navigation and beginner-facing help validation at the primary size.
        if sw == 1440 and sh == 900:
            for tab_name in ("SIGNALS", "SCENARIOS"):
                dashboard.active_nav_tab = tab_name
                run_frames(2)
                p = os.path.join(snapshot_dir, f"emg_{tab_name.lower()}_view.png")
                pygame.image.save(screen, p)
                print(f"Captured: {p}")
            dashboard.active_nav_tab = "OVERVIEW"
            for help_idx, help_name in ((0, "getting_started"), (1, "scenarios"), (4, "gesture_guide"), (5, "connecting_unity")):
                dashboard.help_overlay.active_tab = help_idx
                dashboard.help_overlay.open()
                run_frames(2)
                p = os.path.join(snapshot_dir, f"emg_help_{help_name}.png")
                pygame.image.save(screen, p)
                print(f"Captured: {p}")
                dashboard.help_overlay.close()
        run_frames(2)
        p = os.path.join(snapshot_dir, f"emg_05_help_overlay_{res_name}.png")
        pygame.image.save(screen, p)
        print(f"Captured: {p}")
        dashboard.toggle_help()

        emg_source.stop()

    print("All EMG screenshots captured successfully!")


if __name__ == "__main__":
    capture_all()

