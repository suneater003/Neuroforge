"""
Comprehensive Verification and High-Resolution Screenshot Capture for EEG Laboratory.
Captures all required states across standard and compact resolutions:
6. EEG at REST (1440x900 & 1280x720)
7. EEG at HIGH ALPHA (1440x900)
8. EEG at HIGH BETA (1440x900)
9. EEG at CUSTOM scenario with sliders visible and highlighted (1440x900)
10. EEG Help overlay open (1440x900 & 1280x720)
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

from config import CHANNEL_NAMES, NUM_CHANNELS, SCREEN_HEIGHT, SCREEN_WIDTH
from eeg_generator import SyntheticEEGSource
from metrics import PerformanceTracker
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


def capture_all() -> None:
    pygame.init()
    pygame.font.init()

    snapshot_dir = os.path.join(pkg_dir, "snapshots")
    os.makedirs(snapshot_dir, exist_ok=True)

    resolutions = [
        ("standard", 1440, 900),
        ("compact", 1280, 720),
    ]

    for res_name, sw, sh in resolutions:
        screen = pygame.display.set_mode((sw, sh))
        eeg_source = SyntheticEEGSource()
        eeg_source.start()
        dsp = SignalProcessingPipeline()
        scenario_ctrl = ScenarioController(eeg_source)
        udp = UDPSender()
        udp.start()
        tracker = PerformanceTracker()
        dashboard = Dashboard(screen, scenario_ctrl)
        dashboard.resize((sw, sh))
        dashboard.in_startup = False
        dashboard.startup_timer = 0.0

        def run_frames(n: int = 45):
            dt = 1.0 / 60.0
            for _ in range(n):
                eeg_source.update(dt)
                raw = eeg_source.get_buffer()
                filtered, metrics = dsp.process(raw)
                ch_acts = {name: float(metrics["channel_activities"][i]) for i, name in enumerate(CHANNEL_NAMES)}
                udp.send_metrics(ch_acts, metrics)
                tracker.update_fps(60.0)
                tracker.update_dsp_latency(metrics["latency_ms"])
                tracker.update_udp_stats(udp.is_active(), udp.current_packet_rate, udp.packets_sent, udp.bytes_sent)
                dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), dt)

        # 6. EEG at REST
        dashboard._select_scenario("REST")
        run_frames(50)
        p = os.path.join(snapshot_dir, f"eeg_06_rest_{res_name}.png")
        pygame.image.save(screen, p)
        print(f"Captured: {p}")

        # 7. EEG at HIGH ALPHA
        dashboard._select_scenario("HIGH ALPHA")
        run_frames(50)
        p = os.path.join(snapshot_dir, f"eeg_07_high_alpha_{res_name}.png")
        pygame.image.save(screen, p)
        print(f"Captured: {p}")

        # 8. EEG at HIGH BETA
        dashboard._select_scenario("HIGH BETA")
        run_frames(50)
        p = os.path.join(snapshot_dir, f"eeg_08_high_beta_{res_name}.png")
        pygame.image.save(screen, p)
        print(f"Captured: {p}")

        # 9. EEG at CUSTOM scenario with sliders visible and highlighted
        dashboard._select_scenario("CUSTOM")
        dashboard.sliders["alpha_amp"].set_value(55.0)
        dashboard.sliders["beta_amp"].set_value(32.0)
        dashboard.sliders["noise_level"].set_value(12.0)
        run_frames(50)
        p = os.path.join(snapshot_dir, f"eeg_09_custom_sliders_{res_name}.png")
        pygame.image.save(screen, p)
        print(f"Captured: {p}")

        # 10. EEG Help overlay
        dashboard.toggle_help()
        run_frames(2)
        p = os.path.join(snapshot_dir, f"eeg_10_help_overlay_{res_name}.png")
        pygame.image.save(screen, p)
        print(f"Captured: {p}")
        dashboard.toggle_help()

        eeg_source.stop()
        udp.stop()

    print("All EEG screenshots captured successfully!")


if __name__ == "__main__":
    capture_all()

