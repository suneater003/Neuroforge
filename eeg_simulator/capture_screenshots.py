"""
Screenshot Capture Script for Visual Quality & Aesthetic Verification.
Renders high-resolution PNG snapshots of the laboratory dashboard across scenarios.
"""

import os
import sys
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"

import numpy as np
import pygame

from config import CHANNEL_NAMES, NUM_CHANNELS, SCREEN_HEIGHT, SCREEN_WIDTH
from eeg_generator import SyntheticEEGSource
from metrics import PerformanceTracker
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


def capture_laboratory_snapshots() -> None:
    pygame.init()
    pygame.font.init()

    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    clock = pygame.time.Clock()

    eeg_source = SyntheticEEGSource()
    eeg_source.start()

    dsp = SignalProcessingPipeline()
    scenario_ctrl = ScenarioController(eeg_source)
    udp = UDPSender()
    udp.start()
    tracker = PerformanceTracker()
    dashboard = Dashboard(screen, scenario_ctrl)
    dashboard.btn_udp.active = True

    output_dir = os.path.join(os.path.dirname(__file__), "snapshots")
    os.makedirs(output_dir, exist_ok=True)

    # 1. Warm up under REST scenario (60 frames)
    for _ in range(60):
        dt = 1.0 / 60.0
        eeg_source.update(dt)
        raw = eeg_source.get_buffer()
        filtered, metrics = dsp.process(raw)
        ch_activities = {name: float(metrics["channel_activities"][i]) for i, name in enumerate(CHANNEL_NAMES)}
        udp.send_metrics(ch_activities, metrics)
        tracker.update_frame()
        dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), dt)
        pygame.display.flip()

    rest_path = os.path.join(output_dir, "snapshot_rest.png")
    pygame.image.save(screen, rest_path)
    print(f"Saved snapshot: {rest_path}")

    # 2. Switch to HIGH ALPHA scenario (60 frames)
    dashboard._select_scenario("HIGH ALPHA")
    for _ in range(60):
        dt = 1.0 / 60.0
        eeg_source.update(dt)
        raw = eeg_source.get_buffer()
        filtered, metrics = dsp.process(raw)
        ch_activities = {name: float(metrics["channel_activities"][i]) for i, name in enumerate(CHANNEL_NAMES)}
        udp.send_metrics(ch_activities, metrics)
        tracker.update_frame()
        dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), dt)
        pygame.display.flip()

    alpha_path = os.path.join(output_dir, "snapshot_high_alpha.png")
    pygame.image.save(screen, alpha_path)
    print(f"Saved snapshot: {alpha_path}")

    # 3. Switch to NOISY ENVIRONMENT scenario (60 frames)
    dashboard._select_scenario("NOISY ENVIRONMENT")
    for _ in range(60):
        dt = 1.0 / 60.0
        eeg_source.update(dt)
        raw = eeg_source.get_buffer()
        filtered, metrics = dsp.process(raw)
        ch_activities = {name: float(metrics["channel_activities"][i]) for i, name in enumerate(CHANNEL_NAMES)}
        udp.send_metrics(ch_activities, metrics)
        tracker.update_frame()
        dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), dt)
        pygame.display.flip()

    noisy_path = os.path.join(output_dir, "snapshot_noisy.png")
    pygame.image.save(screen, noisy_path)
    print(f"Saved snapshot: {noisy_path}")

    # 4. Enable Debug Overlay
    dashboard.show_debug = True
    dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), 1.0 / 60.0)
    pygame.display.flip()

    debug_path = os.path.join(output_dir, "snapshot_debug.png")
    pygame.image.save(screen, debug_path)
    print(f"Saved snapshot: {debug_path}")

    udp.stop()
    eeg_source.stop()
    pygame.quit()
    print("All snapshots captured successfully!")


if __name__ == "__main__":
    capture_laboratory_snapshots()
