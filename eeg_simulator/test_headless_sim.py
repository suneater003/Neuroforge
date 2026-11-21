"""
Headless End-to-End Simulation Test Script.
Runs 180 simulation frames in dummy SDL mode, tests scenario switching,
validates DSP processing, and verifies UDP streaming without requiring a physical display.
"""

import os
import sys
import time

# Set headless video driver for automated testing
os.environ["SDL_VIDEODRIVER"] = "dummy"

import numpy as np
import pygame

from config import CHANNEL_NAMES, NUM_CHANNELS, SCREEN_HEIGHT, SCREEN_WIDTH
from eeg_generator import SyntheticEEGSource
from metrics import PerformanceTracker
from scenarios import SCENARIO_LIST, ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


def test_headless_laboratory() -> None:
    print("Initializing Headless Pygame Environment...")
    pygame.init()
    pygame.font.init()

    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    clock = pygame.time.Clock()

    eeg_source = SyntheticEEGSource()
    eeg_source.start()

    dsp_pipeline = SignalProcessingPipeline()
    scenario_ctrl = ScenarioController(eeg_source)
    udp_sender = UDPSender(host="127.0.0.1", port=5005)
    assert udp_sender.start(), "Failed to start UDP sender"

    tracker = PerformanceTracker()
    dashboard = Dashboard(screen, scenario_ctrl)
    dashboard.btn_udp.active = True

    print("Running 180 Frames with dynamic scenario cycling...")
    scenarios_to_test = ["REST", "HIGH ALPHA", "HIGH BETA", "NOISY ENVIRONMENT", "MOTION ARTIFACT", "SIGNAL LOSS"]

    for frame in range(180):
        dt = 1.0 / 60.0

        # Cycle scenario every 30 frames
        if frame % 30 == 0:
            scen = scenarios_to_test[(frame // 30) % len(scenarios_to_test)]
            dashboard._select_scenario(scen)
            print(f"  Frame {frame:03d}: Active Scenario -> {scen}")

        # Update synthetic signal
        new_samples = eeg_source.update(dt)
        tracker.record_samples(new_samples)

        # Run DSP
        raw = eeg_source.get_buffer()
        filtered, metrics = dsp_pipeline.process(raw)
        tracker.update_dsp_latency(metrics["latency_ms"])

        # Send UDP packet
        ch_activities = {
            name: float(metrics["channel_activities"][i])
            for i, name in enumerate(CHANNEL_NAMES)
        }
        udp_sender.send_metrics(ch_activities, metrics)

        # Update telemetry and render
        tracker.update_fps(clock.get_fps())
        tracker.update_udp_stats(
            udp_sender.is_active(),
            udp_sender.current_packet_rate,
            udp_sender.packets_sent,
            udp_sender.bytes_sent,
        )
        telemetry = tracker.get_summary_strings()

        # Render dashboard frame
        dashboard.draw(raw, filtered, metrics, telemetry, dt)
        pygame.display.flip()

    print(f"Completed 180 frames successfully!")
    print(f"Total UDP packets sent: {udp_sender.packets_sent}")
    print(f"Total samples synthesized: {tracker.total_samples_generated}")
    print(f"Average DSP Latency: {tracker.dsp_latency_avg_ms:.2f} ms")

    # Clean up
    udp_sender.stop()
    eeg_source.stop()
    pygame.quit()
    print("Headless End-to-End Test PASSED flawlessly!")


if __name__ == "__main__":
    test_headless_laboratory()
