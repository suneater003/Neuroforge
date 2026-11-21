"""
Comprehensive Multi-Resolution Responsive Layout Test Script.
Tests and captures snapshots at:
- 1440x900 (Recommended Default)
- 1366x768 (Standard Laptop)
- 1920x1080 (Full HD Desktop)
- 1100x700 (Minimum Bound)
- Startup Screen
"""

import os
import sys
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"

import numpy as np
import pygame

from config import CHANNEL_NAMES, NUM_CHANNELS
from eeg_generator import SyntheticEEGSource
from metrics import PerformanceTracker
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


def test_responsive_pipeline() -> None:
    pygame.init()
    pygame.font.init()

    output_dir = os.path.join(os.path.dirname(__file__), "snapshots")
    os.makedirs(output_dir, exist_ok=True)

    eeg_source = SyntheticEEGSource()
    eeg_source.start()
    dsp = SignalProcessingPipeline()
    scenario_ctrl = ScenarioController(eeg_source)
    udp = UDPSender()
    udp.start()
    tracker = PerformanceTracker()

    # -------------------------------------------------------------
    # 1. Startup Screen Test
    # -------------------------------------------------------------
    screen = pygame.display.set_mode((1440, 900))
    dashboard = Dashboard(screen, scenario_ctrl)

    # Capture startup splash snapshot
    dashboard.in_startup = True
    dashboard.startup_timer = 0.5
    raw = eeg_source.get_buffer()
    filtered, metrics = dsp.process(raw)
    dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), 1.0 / 60.0)
    pygame.image.save(screen, os.path.join(output_dir, "resp_startup.png"))
    print("Captured: resp_startup.png")

    # Complete startup
    dashboard.in_startup = False
    dashboard.startup_timer = 0.0

    # -------------------------------------------------------------
    # 2. Test 1440x900 (Default Recommended Window)
    # -------------------------------------------------------------
    screen = pygame.display.set_mode((1440, 900))
    dashboard.surface = screen
    dashboard.resize((1440, 900))
    dashboard.btn_udp.active = True

    for _ in range(60):
        dt = 1.0 / 60.0
        eeg_source.update(dt)
        raw = eeg_source.get_buffer()
        filtered, metrics = dsp.process(raw)
        ch_acts = {name: float(metrics["channel_activities"][i]) for i, name in enumerate(CHANNEL_NAMES)}
        udp.send_metrics(ch_acts, metrics)
        tracker.update_frame()
        dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), dt)
        pygame.display.flip()

    pygame.image.save(screen, os.path.join(output_dir, "resp_1440x900.png"))
    print("Captured: resp_1440x900.png")

    # -------------------------------------------------------------
    # 3. Test 1366x768 (Standard Laptop Window)
    # -------------------------------------------------------------
    screen = pygame.display.set_mode((1366, 768))
    dashboard.surface = screen
    dashboard.resize((1366, 768))
    dashboard._select_scenario("HIGH ALPHA")

    for _ in range(60):
        dt = 1.0 / 60.0
        eeg_source.update(dt)
        raw = eeg_source.get_buffer()
        filtered, metrics = dsp.process(raw)
        ch_acts = {name: float(metrics["channel_activities"][i]) for i, name in enumerate(CHANNEL_NAMES)}
        udp.send_metrics(ch_acts, metrics)
        tracker.update_frame()
        dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), dt)
        pygame.display.flip()

    pygame.image.save(screen, os.path.join(output_dir, "resp_1366x768.png"))
    print("Captured: resp_1366x768.png")

    # -------------------------------------------------------------
    # 4. Test 1920x1080 (Full HD Desktop Window / Maximized)
    # -------------------------------------------------------------
    screen = pygame.display.set_mode((1920, 1080))
    dashboard.surface = screen
    dashboard.resize((1920, 1080))
    dashboard._select_scenario("HIGH BETA")

    for _ in range(60):
        dt = 1.0 / 60.0
        eeg_source.update(dt)
        raw = eeg_source.get_buffer()
        filtered, metrics = dsp.process(raw)
        ch_acts = {name: float(metrics["channel_activities"][i]) for i, name in enumerate(CHANNEL_NAMES)}
        udp.send_metrics(ch_acts, metrics)
        tracker.update_frame()
        dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), dt)
        pygame.display.flip()

    pygame.image.save(screen, os.path.join(output_dir, "resp_1920x1080.png"))
    print("Captured: resp_1920x1080.png")

    # -------------------------------------------------------------
    # 5. Test 1100x700 (Minimum Size Bound)
    # -------------------------------------------------------------
    screen = pygame.display.set_mode((1100, 700))
    dashboard.surface = screen
    dashboard.resize((1100, 700))
    dashboard._select_scenario("REST")

    for _ in range(60):
        dt = 1.0 / 60.0
        eeg_source.update(dt)
        raw = eeg_source.get_buffer()
        filtered, metrics = dsp.process(raw)
        ch_acts = {name: float(metrics["channel_activities"][i]) for i, name in enumerate(CHANNEL_NAMES)}
        udp.send_metrics(ch_acts, metrics)
        tracker.update_frame()
        dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), dt)
        pygame.display.flip()

    pygame.image.save(screen, os.path.join(output_dir, "resp_1100x700_min.png"))
    print("Captured: resp_1100x700_min.png")

    # -------------------------------------------------------------
    # 6. Test Exit Dialog Modal
    # -------------------------------------------------------------
    dashboard.exit_dialog_open = True
    dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), 1.0 / 60.0)
    pygame.display.flip()
    pygame.image.save(screen, os.path.join(output_dir, "resp_exit_modal.png"))
    print("Captured: resp_exit_modal.png")

    udp.stop()
    eeg_source.stop()
    pygame.quit()
    print("Responsive multi-resolution tests completed successfully!")


if __name__ == "__main__":
    test_responsive_pipeline()
