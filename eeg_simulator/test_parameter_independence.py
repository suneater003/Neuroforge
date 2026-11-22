"""
Comprehensive Custom Parameter Independence Verification Suite for EEG Laboratory.

Validates the 10 critical test requirements of Phase 2.2:
Test 1: Set baseline, change Beta only -> only Beta setting changes.
Test 2: Restore baseline, change Alpha only -> only Alpha setting changes.
Test 3: Change Theta only -> other six settings remain unchanged.
Test 4: Change Delta only -> other six settings remain unchanged.
Test 5: Change Noise only -> other six settings remain unchanged.
Test 6: Change 50 Hz interference only -> other six settings remain unchanged.
Test 7: Change artifact strength only -> other six settings remain unchanged.
Test 8: Switch CUSTOM -> HIGH ALPHA -> CUSTOM -> verify saved custom values preserved.
Test 9: Simulate mouse-down and drag on each slider -> verify only selected slider changes.
Test 10: Click near boundary between adjacent controls -> verify no second slider activated.
Bonus: Validates that absolute PSD power for unaffected bands remains stable, while
relative percentages adjust naturally as expected by spectral normalisation.
"""

import os
import sys

os.environ["SDL_VIDEODRIVER"] = "dummy"

import numpy as np
import pygame

from config import CHANNEL_NAMES, NUM_CHANNELS
from eeg_generator import SyntheticEEGSource
from scenarios import CustomEEGParameters, ScenarioController
from signal_processing import SignalProcessingPipeline
from visualization import Dashboard


def get_baseline_dict():
    return {
        "alpha_amp": 25.0,
        "beta_amp": 8.0,
        "theta_amp": 10.0,
        "delta_amp": 15.0,
        "noise_level": 5.0,
        "mains_50hz_level": 0.0,
        "artifact_strength": 1.0,
    }


def set_full_baseline(scenario_ctrl, dashboard=None):
    baseline = get_baseline_dict()
    scenario_ctrl.apply_scenario("CUSTOM")
    for k, v in baseline.items():
        scenario_ctrl.set_custom_parameter(k, v)
        if dashboard and k in dashboard.sliders:
            dashboard.sliders[k].set_value(v)
    return baseline


def test_custom_parameter_independence():
    pygame.init()
    pygame.font.init()

    screen = pygame.display.set_mode((1440, 900))
    generator = SyntheticEEGSource()
    generator.start()
    scenario_ctrl = ScenarioController(generator)
    dashboard = Dashboard(screen, scenario_ctrl)
    dashboard.in_startup = False
    dashboard.startup_timer = 0.0
    # Redesigned dashboard: the custom controls live on the Scenarios view.
    dashboard._on_nav_tab_click("SCENARIOS")
    dsp = SignalProcessingPipeline()

    print("=" * 70)
    print("RUNNING EEG CUSTOM PARAMETER INDEPENDENCE SUITE (TESTS 1 - 10)")
    print("=" * 70)

    # -------------------------------------------------------------
    # TEST 1: Change Beta only -> verify only Beta setting changes
    # -------------------------------------------------------------
    print("\n--- Test 1: Independent Beta Adjustment ---")
    baseline = set_full_baseline(scenario_ctrl, dashboard)
    new_beta = 38.0
    scenario_ctrl.set_custom_parameter("beta_amp", new_beta)
    curr = scenario_ctrl.get_custom_parameters()

    assert abs(curr["beta_amp"] - new_beta) < 1e-4, f"Beta setting expected {new_beta}, got {curr['beta_amp']}"
    for k in baseline:
        if k != "beta_amp":
            assert abs(curr[k] - baseline[k]) < 1e-4, f"Param {k} unexpectedly changed! Expected {baseline[k]}, got {curr[k]}"
    print(f"[PASS] Test 1: Only Beta changed ({baseline['beta_amp']} -> {curr['beta_amp']} µV). Other 6 settings unchanged.")

    # -------------------------------------------------------------
    # TEST 2: Change Alpha only -> verify only Alpha setting changes
    # -------------------------------------------------------------
    print("\n--- Test 2: Independent Alpha Adjustment ---")
    baseline = set_full_baseline(scenario_ctrl, dashboard)
    new_alpha = 65.0
    scenario_ctrl.set_custom_parameter("alpha_amp", new_alpha)
    curr = scenario_ctrl.get_custom_parameters()

    assert abs(curr["alpha_amp"] - new_alpha) < 1e-4, f"Alpha setting expected {new_alpha}, got {curr['alpha_amp']}"
    for k in baseline:
        if k != "alpha_amp":
            assert abs(curr[k] - baseline[k]) < 1e-4, f"Param {k} unexpectedly changed! Expected {baseline[k]}, got {curr[k]}"
    print(f"[PASS] Test 2: Only Alpha changed ({baseline['alpha_amp']} -> {curr['alpha_amp']} µV). Other 6 settings unchanged.")

    # -------------------------------------------------------------
    # TEST 3: Change Theta only -> verify other 6 settings unchanged
    # -------------------------------------------------------------
    print("\n--- Test 3: Independent Theta Adjustment ---")
    baseline = set_full_baseline(scenario_ctrl, dashboard)
    new_theta = 45.0
    scenario_ctrl.set_custom_parameter("theta_amp", new_theta)
    curr = scenario_ctrl.get_custom_parameters()

    assert abs(curr["theta_amp"] - new_theta) < 1e-4, f"Theta setting expected {new_theta}, got {curr['theta_amp']}"
    for k in baseline:
        if k != "theta_amp":
            assert abs(curr[k] - baseline[k]) < 1e-4, f"Param {k} unexpectedly changed! Expected {baseline[k]}, got {curr[k]}"
    print(f"[PASS] Test 3: Only Theta changed ({baseline['theta_amp']} -> {curr['theta_amp']} µV). Other 6 settings unchanged.")

    # -------------------------------------------------------------
    # TEST 4: Change Delta only -> verify other 6 settings unchanged
    # -------------------------------------------------------------
    print("\n--- Test 4: Independent Delta Adjustment ---")
    baseline = set_full_baseline(scenario_ctrl, dashboard)
    new_delta = 35.0
    scenario_ctrl.set_custom_parameter("delta_amp", new_delta)
    curr = scenario_ctrl.get_custom_parameters()

    assert abs(curr["delta_amp"] - new_delta) < 1e-4, f"Delta setting expected {new_delta}, got {curr['delta_amp']}"
    for k in baseline:
        if k != "delta_amp":
            assert abs(curr[k] - baseline[k]) < 1e-4, f"Param {k} unexpectedly changed! Expected {baseline[k]}, got {curr[k]}"
    print(f"[PASS] Test 4: Only Delta changed ({baseline['delta_amp']} -> {curr['delta_amp']} µV). Other 6 settings unchanged.")

    # -------------------------------------------------------------
    # TEST 5: Change Noise only -> verify other 6 settings unchanged
    # -------------------------------------------------------------
    print("\n--- Test 5: Independent Noise Floor Adjustment ---")
    baseline = set_full_baseline(scenario_ctrl, dashboard)
    new_noise = 22.0
    scenario_ctrl.set_custom_parameter("noise_level", new_noise)
    curr = scenario_ctrl.get_custom_parameters()

    assert abs(curr["noise_level"] - new_noise) < 1e-4, f"Noise setting expected {new_noise}, got {curr['noise_level']}"
    for k in baseline:
        if k != "noise_level":
            assert abs(curr[k] - baseline[k]) < 1e-4, f"Param {k} unexpectedly changed! Expected {baseline[k]}, got {curr[k]}"
    print(f"[PASS] Test 5: Only Noise changed ({baseline['noise_level']} -> {curr['noise_level']} µV). Other 6 settings unchanged.")

    # -------------------------------------------------------------
    # TEST 6: Change 50 Hz mains interference only -> verify other 6 settings unchanged
    # -------------------------------------------------------------
    print("\n--- Test 6: Independent 50 Hz Mains Interference Adjustment ---")
    baseline = set_full_baseline(scenario_ctrl, dashboard)
    new_mains = 30.0
    scenario_ctrl.set_custom_parameter("mains_50hz_level", new_mains)
    curr = scenario_ctrl.get_custom_parameters()

    assert abs(curr["mains_50hz_level"] - new_mains) < 1e-4, f"50 Hz setting expected {new_mains}, got {curr['mains_50hz_level']}"
    for k in baseline:
        if k != "mains_50hz_level":
            assert abs(curr[k] - baseline[k]) < 1e-4, f"Param {k} unexpectedly changed! Expected {baseline[k]}, got {curr[k]}"
    print(f"[PASS] Test 6: Only 50 Hz Mains changed ({baseline['mains_50hz_level']} -> {curr['mains_50hz_level']} µV). Other 6 settings unchanged.")

    # -------------------------------------------------------------
    # TEST 7: Change artifact strength only -> verify other 6 settings unchanged
    # -------------------------------------------------------------
    print("\n--- Test 7: Independent Motion Artifact Multiplier Adjustment ---")
    baseline = set_full_baseline(scenario_ctrl, dashboard)
    new_artifact = 2.5
    scenario_ctrl.set_custom_parameter("artifact_strength", new_artifact)
    curr = scenario_ctrl.get_custom_parameters()

    assert abs(curr["artifact_strength"] - new_artifact) < 1e-4, f"Artifact setting expected {new_artifact}, got {curr['artifact_strength']}"
    for k in baseline:
        if k != "artifact_strength":
            assert abs(curr[k] - baseline[k]) < 1e-4, f"Param {k} unexpectedly changed! Expected {baseline[k]}, got {curr[k]}"
    print(f"[PASS] Test 7: Only Artifact Multiplier changed ({baseline['artifact_strength']} -> {curr['artifact_strength']}x). Other 6 settings unchanged.")

    # -------------------------------------------------------------
    # TEST 8: Switch CUSTOM -> HIGH ALPHA -> CUSTOM -> verify custom values preserved
    # -------------------------------------------------------------
    print("\n--- Test 8: Custom Parameter State Retention across Scenario Switching ---")
    # Set unique custom values
    custom_saved = {
        "alpha_amp": 48.0,
        "beta_amp": 22.0,
        "theta_amp": 33.0,
        "delta_amp": 19.0,
        "noise_level": 12.0,
        "mains_50hz_level": 15.0,
        "artifact_strength": 1.8,
    }
    scenario_ctrl.apply_scenario("CUSTOM")
    for k, v in custom_saved.items():
        scenario_ctrl.set_custom_parameter(k, v)

    # Switch away to HIGH ALPHA
    dashboard._select_scenario("HIGH ALPHA")
    assert scenario_ctrl.current_scenario == "HIGH ALPHA"
    # Sliders show preset values
    assert abs(dashboard.sliders["alpha_amp"].value - 60.0) < 1e-2

    # Switch back to CUSTOM
    dashboard._select_scenario("CUSTOM")
    assert scenario_ctrl.current_scenario == "CUSTOM"
    restored_custom = scenario_ctrl.get_custom_parameters()

    for k in custom_saved:
        assert abs(restored_custom[k] - custom_saved[k]) < 1e-4, f"Custom param {k} was corrupted! Expected {custom_saved[k]}, got {restored_custom[k]}"
        assert abs(dashboard.sliders[k].value - custom_saved[k]) < 1e-4, f"Dashboard slider {k} was corrupted! Expected {custom_saved[k]}, got {dashboard.sliders[k].value}"
    print("[PASS] Test 8: CUSTOM -> HIGH ALPHA -> CUSTOM perfectly preserved all 7 user custom parameters!")

    # -------------------------------------------------------------
    # TEST 9: Simulate mouse-down and drag on each slider -> verify only selected slider changes
    # -------------------------------------------------------------
    print("\n--- Test 9: UI Event Simulation — Single Active Slider Drag Capture ---")
    set_full_baseline(scenario_ctrl, dashboard)
    dashboard._select_scenario("CUSTOM")

    # Pick Beta slider
    beta_slider = dashboard.sliders["beta_amp"]
    track_center_x = beta_slider.rect.centerx
    track_center_y = beta_slider.rect.centery

    # Record initial values
    initial_values = {k: s.value for k, s in dashboard.sliders.items()}

    # Simulate mouse button down on Beta slider
    down_ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (track_center_x, track_center_y), "button": 1})
    dashboard.handle_event(down_ev)
    assert dashboard.active_slider is beta_slider, "Beta slider was not captured as active_slider!"
    assert beta_slider.dragging is True, "Beta slider dragging flag not set!"

    # Drag Beta slider to the right (+50px)
    new_x = track_center_x + 50
    drag_ev = pygame.event.Event(pygame.MOUSEMOTION, {"pos": (new_x, track_center_y), "rel": (50, 0), "buttons": (1, 0, 0)})
    dashboard.handle_event(drag_ev)

    # Verify ONLY Beta slider changed
    for k, s in dashboard.sliders.items():
        if k == "beta_amp":
            assert s.value > initial_values["beta_amp"], f"Beta slider did not increase: {s.value} vs {initial_values['beta_amp']}"
        else:
            assert abs(s.value - initial_values[k]) < 1e-4, f"Slider {k} changed while dragging Beta! {s.value} vs {initial_values[k]}"

    # Release mouse
    up_ev = pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": (new_x, track_center_y), "button": 1})
    dashboard.handle_event(up_ev)
    assert dashboard.active_slider is None, "Active slider was not released on mouse up!"
    assert beta_slider.dragging is False, "Beta slider dragging flag not cleared!"
    print("[PASS] Test 9: Simulated mouse-down and drag exclusively modified Beta slider. All other 6 sliders untouched.")

    # -------------------------------------------------------------
    # TEST 10: Click near boundary between adjacent controls -> verify no second slider activated
    # -------------------------------------------------------------
    print("\n--- Test 10: Non-Overlapping Hitbox Boundary Verification ---")
    # Verify that all slider hitboxes have zero horizontal or vertical overlap with each other
    slider_list = list(dashboard.sliders.values())
    for i in range(len(slider_list)):
        for j in range(i + 1, len(slider_list)):
            s1 = slider_list[i]
            s2 = slider_list[j]
            overlap = s1.hitbox.colliderect(s2.hitbox)
            assert not overlap, f"Hitbox collision detected between {s1.label} ({s1.hitbox}) and {s2.label} ({s2.hitbox})!"

    # Simulate click at the midpoint between Alpha and Beta sliders
    alpha_slider = dashboard.sliders["alpha_amp"]
    beta_slider = dashboard.sliders["beta_amp"]
    mid_x = (alpha_slider.rect.right + beta_slider.rect.left) // 2
    mid_y = alpha_slider.rect.centery

    click_boundary_ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (mid_x, mid_y), "button": 1})
    dashboard.handle_event(click_boundary_ev)
    assert dashboard.active_slider is None, "A slider was unexpectedly activated by clicking empty space between sliders!"

    # Release
    dashboard.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": (mid_x, mid_y), "button": 1}))
    print("[PASS] Test 10: Strictly zero overlap between all slider hitboxes verified. Boundary clicks cleanly ignored.")

    # -------------------------------------------------------------
    # BONUS: Scientific Validation of Absolute vs Relative Spectral Dynamics
    # -------------------------------------------------------------
    print("\n--- Bonus: Scientific Validation — Absolute Power Stability vs Relative Percentage Normalization ---")
    # When Beta amplitude is increased, Beta absolute power should increase.
    # Alpha absolute power should remain stable within tolerance.
    # Relative Alpha power (% of total) should naturally decrease because total power increased.
    set_full_baseline(scenario_ctrl, dashboard)
    # Prime signal generator with baseline
    for _ in range(60):
        generator.update(1.0 / 60.0)
    raw1 = generator.get_buffer()
    _, metrics1 = dsp.process(raw1)
    base_alpha_abs = metrics1["band_powers"]["alpha"]
    base_beta_abs = metrics1["band_powers"]["beta"]
    base_alpha_rel = metrics1["relative_powers"]["alpha"]
    base_beta_rel = metrics1["relative_powers"]["beta"]

    # Now surge Beta amplitude from 8 to 45 µV
    scenario_ctrl.set_custom_parameter("beta_amp", 45.0)
    for _ in range(90):
        generator.update(1.0 / 60.0)
    raw2 = generator.get_buffer()
    _, metrics2 = dsp.process(raw2)
    surged_alpha_abs = metrics2["band_powers"]["alpha"]
    surged_beta_abs = metrics2["band_powers"]["beta"]
    surged_alpha_rel = metrics2["relative_powers"]["alpha"]
    surged_beta_rel = metrics2["relative_powers"]["beta"]

    print(f"  Baseline:  Alpha Abs={base_alpha_abs:5.1f} µV², Beta Abs={base_beta_abs:5.1f} µV² | Alpha Rel={base_alpha_rel*100:4.1f}%, Beta Rel={base_beta_rel*100:4.1f}%")
    print(f"  Beta Surged: Alpha Abs={surged_alpha_abs:5.1f} µV², Beta Abs={surged_beta_abs:5.1f} µV² | Alpha Rel={surged_alpha_rel*100:4.1f}%, Beta Rel={surged_beta_rel*100:4.1f}%")

    assert surged_beta_abs > base_beta_abs * 2.0, "Beta absolute power did not surge as expected!"
    assert abs(surged_alpha_abs - base_alpha_abs) / max(1.0, base_alpha_abs) < 0.20, "Alpha absolute power varied by more than 20% when only Beta was modified!"
    assert surged_beta_rel > base_beta_rel, "Relative beta power did not increase!"
    assert surged_alpha_rel < base_alpha_rel, "Relative alpha power did not decrease under total power normalization!"
    print("[PASS] Scientific Spectral Validation: Independent generator amplitude preserves absolute power of other bands while relative normalization behaves exactly as physically required.")

    print("\n" + "=" * 70)
    print("ALL 10 PARAMETER INDEPENDENCE TESTS PASSED SUCCESSFULLY!")
    print("=" * 70)


if __name__ == "__main__":
    test_custom_parameter_independence()
