"""
Capture Visual Acceptance Screenshots for True Black/Orange Glassmorphism:
- 1440 x 900 (Baseline)
- 1920 x 1080 (Full HD)
- 1280 x 720 (Compact HD)
And update Phase 3.1 artifacts.
"""

import os
import shutil
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame
import numpy as np

pkg_dir = os.path.dirname(os.path.abspath(__file__))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

from eeg_generator import SyntheticEEGSource
from metrics import PerformanceTracker
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from visualization import Dashboard

SNAPSHOT_DIR = os.path.join(pkg_dir, "snapshots")
os.makedirs(SNAPSHOT_DIR, exist_ok=True)

def capture_resolutions():
    pygame.init()
    pygame.font.init()

    resolutions = [
        (1440, 900, "eeg_glassmorphic_1440x900.png"),
        (1920, 1080, "eeg_glassmorphic_1920x1080.png"),
        (1280, 720, "eeg_glassmorphic_1280x720.png"),
    ]

    for w, h, fname in resolutions:
        screen = pygame.display.set_mode((w, h))
        generator = SyntheticEEGSource()
        generator.start()
        dsp = SignalProcessingPipeline()
        scenario_ctrl = ScenarioController(generator)
        tracker = PerformanceTracker()
        dashboard = Dashboard(screen, scenario_ctrl)
        dashboard.resize((w, h))
        dashboard.in_startup = False
        dashboard.startup_timer = 0.0

        # Warm up 60 frames
        dt = 1.0 / 60.0
        for _ in range(60):
            generator.update(dt)
            raw = generator.get_buffer()
            filtered, metrics = dsp.process(raw)
            tracker.update_fps(60.0)
            tracker.update_dsp_latency(metrics["latency_ms"])

        telemetry = tracker.get_summary_strings()

        for _ in range(5):
            generator.update(dt)
            raw = generator.get_buffer()
            filtered, metrics = dsp.process(raw)
            dashboard.draw(raw, filtered, metrics, telemetry, dt)

        snap_path = os.path.join(SNAPSHOT_DIR, fname)
        pygame.image.save(screen, snap_path)
        print(f"[CAPTURED] {fname} ({w}x{h}) -> {snap_path}")

    # Also update eeg_phase3_1_overview.png
    shutil.copy2(os.path.join(SNAPSHOT_DIR, "eeg_glassmorphic_1440x900.png"), os.path.join(SNAPSHOT_DIR, "eeg_phase3_1_overview.png"))
    print("[UPDATED] eeg_phase3_1_overview.png")

if __name__ == "__main__":
    capture_resolutions()

