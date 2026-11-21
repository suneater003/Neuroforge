"""
Capture Phase 3.1 Snapshots:
1. Overview View (Default balanced interface)
2. Signals View (Focused live measurement workspace)
3. Scenarios View (Focused simulation control workspace)
4. Help Centre - Section 1: Getting Started
5. Help Centre - Section 3: EEG Frequency Bands
6. Help Centre - Section 6: Connecting Unity (Visual flow diagram & formatted schema)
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

ARTIFACT_DIR = r"C:\Users\User\.gemini\antigravity\brain\d5d84882-bef1-435f-a0ea-311ef75940d9"
SNAPSHOT_DIR = os.path.join(pkg_dir, "snapshots")
os.makedirs(SNAPSHOT_DIR, exist_ok=True)
os.makedirs(ARTIFACT_DIR, exist_ok=True)

def capture_phase3_1():
    pygame.init()
    pygame.font.init()

    w, h = 1440, 900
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

    # Warm up signal processing buffer
    dt = 1.0 / 60.0
    for _ in range(60):
        generator.update(dt)
        raw = generator.get_buffer()
        filtered, metrics = dsp.process(raw)
        tracker.update_fps(60.0)
        tracker.update_dsp_latency(metrics["latency_ms"])

    telemetry = tracker.get_summary_strings()

    captures = [
        ("eeg_phase3_1_overview.png", "OVERVIEW", None),
        ("eeg_phase3_1_signals.png", "SIGNALS", None),
        ("eeg_phase3_1_scenarios.png", "SCENARIOS", None),
        ("eeg_phase3_1_help_section1.png", "OVERVIEW", 0),
        ("eeg_phase3_1_help_section3.png", "OVERVIEW", 2),
        ("eeg_phase3_1_help_section6.png", "OVERVIEW", 5),
    ]

    for fname, view_mode, help_section in captures:
        dashboard.active_view = view_mode
        if help_section is not None:
            dashboard.help_overlay.open(help_section)
        else:
            dashboard.help_overlay.close()

        # Render 3 frames for clean display
        for _ in range(3):
            generator.update(dt)
            raw = generator.get_buffer()
            filtered, metrics = dsp.process(raw)
            dashboard.draw(raw, filtered, metrics, telemetry, dt)

        snap_path = os.path.join(SNAPSHOT_DIR, fname)
        pygame.image.save(screen, snap_path)
        art_path = os.path.join(ARTIFACT_DIR, fname)
        shutil.copy2(snap_path, art_path)
        print(f"[CAPTURED] {fname} -> {snap_path} & {art_path}")

    print("\nPhase 3.1 Snapshots captured successfully!")

if __name__ == "__main__":
    capture_phase3_1()

