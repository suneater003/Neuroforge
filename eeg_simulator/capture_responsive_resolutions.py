"""
Multi-Resolution Responsive Layout Verification and Screenshot Capture.

Tests the EEG Laboratory at:
- 1280x720 (Standard HD Compact)
- 1366x768 (Standard Laptop)
- 1440x900 (Recommended Baseline)
- 1600x900 (HD+ Desktop)
- 1920x1080 (Full HD Desktop)

Verifies:
1. Scenario header is readable and does not overlap active scenario description.
2. Active scenario description is in its own region without collision.
3. All 8 scenario buttons are visible and non-overlapping.
4. All 7 custom parameter sliders remain independently accessible.
5. Slider hitboxes do not overlap horizontally or vertically.
6. Transport controls remain fully visible on the header bar.
7. No element extends outside the bottom control panel.
8. Captures clean snapshots of each resolution.
"""

import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"

import numpy as np
import pygame

pkg_dir = os.path.dirname(os.path.abspath(__file__))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

from config import CHANNEL_NAMES
from eeg_generator import SyntheticEEGSource
from metrics import PerformanceTracker
from scenarios import SCENARIO_LIST, ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


TARGET_RESOLUTIONS = [
    (1280, 720, "1280x720"),
    (1366, 768, "1366x768"),
    (1440, 900, "1440x900"),
    (1600, 900, "1600x900"),
    (1920, 1080, "1920x1080"),
]


def verify_and_capture_responsive_layouts():
    pygame.init()
    pygame.font.init()

    snapshot_dir = os.path.join(pkg_dir, "snapshots")
    os.makedirs(snapshot_dir, exist_ok=True)

    print("=" * 70)
    print("RUNNING MULTI-RESOLUTION RESPONSIVE VERIFICATION & CAPTURE")
    print("=" * 70)

    for w, h, label in TARGET_RESOLUTIONS:
        print(f"\n--- Testing Resolution: {label} ({w}x{h}) ---")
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

        # Select CUSTOM to display highlighted sliders
        dashboard._select_scenario("CUSTOM")
        scenario_ctrl.set_custom_parameter("alpha_amp", 35.0)
        scenario_ctrl.set_custom_parameter("beta_amp", 20.0)
        dashboard.sliders["alpha_amp"].set_value(35.0)
        dashboard.sliders["beta_amp"].set_value(20.0)

        # 1. Check Panel Bounds
        b_rect = dashboard.rect_bottom
        assert b_rect.bottom <= h - 26, f"[{label}] Bottom panel extends below status bar! {b_rect.bottom} > {h - 26}"
        assert b_rect.top >= dashboard.rect_header.bottom, f"[{label}] Bottom panel overlaps top header!"

        # 2. Check Header Region Separation
        title_rect = dashboard.rect_bottom_title
        status_rect = dashboard.rect_bottom_status
        transport_x = dashboard.btn_pause.rect.left

        assert title_rect.right <= status_rect.left, f"[{label}] Title overlaps status region! {title_rect.right} > {status_rect.left}"
        assert status_rect.right <= transport_x, f"[{label}] Status region overlaps transport controls! {status_rect.right} > {transport_x}"
        print(f"  [PASS] Row 1 layout verified: Title ({title_rect.width}px) | Status ({status_rect.width}px) | Transport ({dashboard.btn_debug.rect.right - transport_x}px) strictly non-overlapping.")

        # 3. Check All 8 Scenario Buttons
        assert len(dashboard.scenario_buttons) == 8, f"[{label}] Expected 8 scenario buttons, got {len(dashboard.scenario_buttons)}"
        for i, btn in enumerate(dashboard.scenario_buttons):
            assert btn.rect.width >= 50, f"[{label}] Button {btn.text} is too narrow! width={btn.rect.width}"
            assert b_rect.contains(btn.rect), f"[{label}] Button {btn.text} extends outside bottom panel!"
            if i > 0:
                prev_btn = dashboard.scenario_buttons[i - 1]
                assert btn.rect.left >= prev_btn.rect.right, f"[{label}] Scenario button overlap between {prev_btn.text} and {btn.text}!"
        print(f"  [PASS] Row 2 layout verified: All 8 scenario buttons visible, non-overlapping, and contained in panel.")

        # 4. Check All 7 Custom Parameter Sliders
        assert len(dashboard.sliders) == 7, f"[{label}] Expected 7 sliders, got {len(dashboard.sliders)}"
        slider_keys = ["alpha_amp", "beta_amp", "theta_amp", "delta_amp", "noise_level", "mains_50hz_level", "artifact_strength"]

        # Check Row 3 (first 4 sliders)
        row3_sliders = [dashboard.sliders[k] for k in slider_keys[:4]]
        for i, s in enumerate(row3_sliders):
            assert s.rect.width >= 100, f"[{label}] Slider {s.label} too narrow: {s.rect.width}px"
            assert b_rect.contains(s.hitbox), f"[{label}] Slider {s.label} hitbox extends outside bottom panel!"
            if i > 0:
                prev_s = row3_sliders[i - 1]
                assert s.hitbox.left >= prev_s.hitbox.right, f"[{label}] Horizontal hitbox overlap between {prev_s.label} and {s.label}!"

        # Check Row 4 (last 3 sliders)
        row4_sliders = [dashboard.sliders[k] for k in slider_keys[4:]]
        for i, s in enumerate(row4_sliders):
            assert s.rect.width >= 120, f"[{label}] Slider {s.label} too narrow: {s.rect.width}px"
            assert b_rect.contains(s.hitbox), f"[{label}] Slider {s.label} hitbox extends outside bottom panel!"
            if i > 0:
                prev_s = row4_sliders[i - 1]
                assert s.hitbox.left >= prev_s.hitbox.right, f"[{label}] Horizontal hitbox overlap between {prev_s.label} and {s.label}!"

        # Check Row 3 vs Row 4 vertical separation
        assert row4_sliders[0].hitbox.top >= row3_sliders[0].hitbox.bottom, f"[{label}] Vertical overlap between Row 3 and Row 4 sliders!"
        # Check Row 2 vs Row 3 vertical separation
        assert row3_sliders[0].hitbox.top >= dashboard.scenario_buttons[0].rect.bottom, f"[{label}] Vertical overlap between scenario buttons and Row 3 sliders!"

        print(f"  [PASS] Rows 3 & 4 layout verified: 7 sliders in 4+3 balanced grid, zero hitbox collision.")

        # 5. Render frames and capture actual screenshot
        dt = 1.0 / 60.0
        for _ in range(30):
            generator.update(dt)
            raw = generator.get_buffer()
            filtered, metrics = dsp.process(raw)
            tracker.update_fps(60.0)
            tracker.update_dsp_latency(metrics["latency_ms"])
            telemetry = tracker.get_summary_strings()
            dashboard.draw(raw, filtered, metrics, telemetry, dt)

        snap_path = os.path.join(snapshot_dir, f"responsive_{label}_verified.png")
        pygame.image.save(screen, snap_path)
        print(f"  [SAVED] Screenshot: {snap_path}")

    print("\n" + "=" * 70)
    print("ALL 5 RESPONSIVE RESOLUTIONS VERIFIED AND CAPTURED SUCCESSFULLY!")
    print("=" * 70)


if __name__ == "__main__":
    verify_and_capture_responsive_layouts()

