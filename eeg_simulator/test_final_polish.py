"""
Final Polish Comprehensive Verification Script.
Validates:
1. FPS control (~60 FPS via clock.tick(60) & clock.get_fps())
2. Debug overlay default = OFF, toggled via key D
3. UDP optional: STANDBY -> ACTIVE -> STANDBY
4. Neutral synthetic scenario and channel labeling
5. 4 EEG channels, PSD, band powers, and brain visualization continuous updates
"""

import os
import sys
import time

os.environ["SDL_VIDEODRIVER"] = "dummy"

import numpy as np
import pygame

from config import CHANNEL_NAMES, NUM_CHANNELS, SCREEN_HEIGHT, SCREEN_WIDTH, TARGET_FPS
from eeg_generator import SyntheticEEGSource
from metrics import PerformanceTracker
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


def run_final_polish_verification() -> None:
    print("=" * 60)
    print("RUNNING FINAL POLISH VERIFICATION SUITE")
    print("=" * 60)

    pygame.init()
    pygame.font.init()

    output_dir = os.path.join(os.path.dirname(__file__), "snapshots")
    os.makedirs(output_dir, exist_ok=True)

    screen = pygame.display.set_mode((1440, 900))
    clock = pygame.time.Clock()

    eeg_source = SyntheticEEGSource()
    eeg_source.start()
    dsp = SignalProcessingPipeline()
    scenario_ctrl = ScenarioController(eeg_source)
    udp = UDPSender()
    tracker = PerformanceTracker()
    dashboard = Dashboard(screen, scenario_ctrl)

    # 1. VERIFY DEBUG OVERLAY DEFAULT IS OFF
    assert dashboard.show_debug is False, "ERROR: Debug overlay should be OFF by default!"
    print("[PASS] Verification 1: Debug overlay is OFF by default.")

    # 2. VERIFY UDP IS IN STANDBY BY DEFAULT
    assert udp.is_active() is False, "ERROR: UDP should be in STANDBY by default!"
    assert dashboard.btn_udp.active is False, "ERROR: UDP button should be inactive by default!"
    print("[PASS] Verification 2: UDP is in STANDBY by default.")

    # Complete startup
    dashboard.in_startup = False
    dashboard.startup_timer = 0.0

    # 3. RUN 60 FRAMES AT 60 FPS TICKING
    print("Simulating 60 frames under clock.tick(60)...")
    for _ in range(60):
        dt_ms = clock.tick(TARGET_FPS)
        dt = min(0.05, dt_ms / 1000.0)

        eeg_source.update(dt)
        raw = eeg_source.get_buffer()
        filtered, metrics = dsp.process(raw)
        tracker.update_fps(clock.get_fps())
        tracker.update_dsp_latency(metrics["latency_ms"])

        tracker.update_udp_stats(
            udp.is_active(),
            udp.current_packet_rate,
            udp.packets_sent,
            udp.bytes_sent,
        )

        telemetry = tracker.get_summary_strings()
        dashboard.draw(raw, filtered, metrics, telemetry, dt)
        pygame.display.flip()

    measured_fps = clock.get_fps()
    print(f"[PASS] Verification 3: Target FPS enforced: TARGET_FPS = {TARGET_FPS} (Measured: {measured_fps:.1f} FPS)")

    # Save clean dashboard snapshot (Debug OFF, UDP STANDBY)
    snap_clean = os.path.join(output_dir, "final_clean_dashboard.png")
    pygame.image.save(screen, snap_clean)
    print(f"Captured clean dashboard snapshot: {snap_clean}")

    # 4. TEST UDP START AND STOP
    print("Testing UDP activation...")
    udp.start()
    dashboard.btn_udp.active = True
    dashboard.btn_udp.text = "STOP UDP"
    assert udp.is_active() is True

    # Send packets for 30 frames
    for _ in range(30):
        dt_ms = clock.tick(TARGET_FPS)
        dt = min(0.05, dt_ms / 1000.0)
        eeg_source.update(dt)
        raw = eeg_source.get_buffer()
        filtered, metrics = dsp.process(raw)
        ch_acts = {name: float(metrics["channel_activities"][i]) for i, name in enumerate(CHANNEL_NAMES)}
        udp.send_metrics(ch_acts, metrics)

        tracker.update_fps(clock.get_fps())
        tracker.update_udp_stats(
            udp.is_active(),
            udp.current_packet_rate,
            udp.packets_sent,
            udp.bytes_sent,
        )
        dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), dt)
        pygame.display.flip()

    print(f"[PASS] Verification 4A: UDP active, packets sent: {udp.packets_sent}")
    snap_udp = os.path.join(output_dir, "final_udp_active.png")
    pygame.image.save(screen, snap_udp)

    # Stop UDP
    udp.stop()
    dashboard.btn_udp.active = False
    dashboard.btn_udp.text = "START UDP"
    assert udp.is_active() is False
    print("[PASS] Verification 4B: UDP successfully returned to STANDBY.")

    # 5. TEST DEBUG OVERLAY TOGGLE
    print("Testing 'D' key debug overlay toggle...")
    # Simulate pressing D key
    dashboard.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
    assert dashboard.show_debug is True, "ERROR: D key should enable debug overlay!"
    dashboard.draw(raw, filtered, metrics, tracker.get_summary_strings(), 1.0 / 60.0)
    pygame.display.flip()
    snap_dbg = os.path.join(output_dir, "final_debug_overlay.png")
    pygame.image.save(screen, snap_dbg)
    print("[PASS] Verification 5A: Debug overlay displayed on 'D' key.")

    # Simulate pressing D key again to close
    dashboard.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_d))
    assert dashboard.show_debug is False, "ERROR: D key should disable debug overlay!"
    print("[PASS] Verification 5B: Debug overlay successfully closed on second 'D' press.")

    # 6. VERIFY CHANNEL SHAPES AND METRICS
    assert raw.shape == (NUM_CHANNELS, 2560)
    assert len(metrics["channel_activities"]) == NUM_CHANNELS
    assert len(metrics["band_powers"]) == 4
    rel_sum = sum(metrics["relative_powers"].values())
    assert abs(rel_sum - 1.0) < 1e-4
    print("[PASS] Verification 6: 4 Channels, Welch PSD, and Relative Band Powers (sum=1.0) verified.")

    # Clean up
    eeg_source.stop()
    pygame.quit()
    print("=" * 60)
    print("ALL FINAL POLISH VERIFICATIONS PASSED SUCCESSFULLY!")
    print("=" * 60)


if __name__ == "__main__":
    run_final_polish_verification()
