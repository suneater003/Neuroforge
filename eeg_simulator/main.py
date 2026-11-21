"""
Master Entry Point for the Hybrid EEG Simulation Laboratory.
Orchestrates 256 Hz signal generation, SciPy DSP pipeline, UDP transmission to Unity,
and 60 FPS Pygame responsive scientific dashboard rendering.
"""

import os
import sys
import time
import traceback
import pygame

# 1. Enable Windows DPI Awareness before initializing video subsystem
if sys.platform == "win32":
    try:
        import ctypes
        # Per-monitor DPI awareness (Windows 8.1+)
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            # Fallback for Windows Vista/7/8
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

from config import (
    CHANNEL_NAMES,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    NUM_CHANNELS,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TARGET_FPS,
    UDP_HOST,
    UDP_PORT,
    WINDOW_TITLE,
)
from eeg_generator import SyntheticEEGSource
from metrics import PerformanceTracker
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


def main() -> None:
    """Initialize and run the Hybrid EEG Simulation Laboratory test bench."""
    pygame.init()
    pygame.font.init()

    # Create resizable window (default 1440x900)
    current_width = SCREEN_WIDTH
    current_height = SCREEN_HEIGHT
    screen = pygame.display.set_mode((current_width, current_height), pygame.RESIZABLE)
    pygame.display.set_caption(WINDOW_TITLE)

    clock = pygame.time.Clock()

    # Acquisition Source (256 Hz 4-Channel Synthetic Generator)
    eeg_source = SyntheticEEGSource()
    eeg_source.start()

    # DSP Pipeline
    dsp_pipeline = SignalProcessingPipeline()

    # Scenario Controller
    scenario_ctrl = ScenarioController(eeg_source)

    # UDP Transmitter (Localhost 5005 for Unity Digital Twin)
    udp_sender = UDPSender(host=UDP_HOST, port=UDP_PORT)

    # Performance & Diagnostics Tracker
    tracker = PerformanceTracker()

    # Master UI Dashboard
    dashboard = Dashboard(screen, scenario_ctrl)

    # Wire UDP toggle button
    def toggle_udp_stream() -> None:
        if udp_sender.is_active():
            udp_sender.stop()
            dashboard.btn_udp.active = False
            dashboard.btn_udp.text = "START UDP"
        else:
            success = udp_sender.start()
            dashboard.btn_udp.active = success
            dashboard.btn_udp.text = "STOP UDP" if success else "UDP ERROR"

    dashboard.btn_udp.callback = toggle_udp_stream

    # Fullscreen & Window State Tracking
    is_fullscreen = False
    windowed_size = (SCREEN_WIDTH, SCREEN_HEIGHT)

    running = True
    last_dsp_time = time.perf_counter()
    dsp_interval = 1.0 / 30.0  # DSP execution at 30 Hz for optimal efficiency

    # Initial priming
    eeg_source.update(1.5)
    raw_buffer = eeg_source.get_buffer()
    filtered_buffer, metrics = dsp_pipeline.process(raw_buffer)

    print("==================================================")
    print("HYBRID EEG SIMULATION LABORATORY")
    print("==================================================")
    print(f"Channels: {NUM_CHANNELS}")
    print(f"{' | '.join(CHANNEL_NAMES)}")
    print(f"Sampling Rate: {eeg_source.sample_rate} Hz")
    print(f"Target FPS: {TARGET_FPS}")
    print(f"Window: {current_width}x{current_height}")
    print("Mode: WINDOWED (Resizable)")
    print(f"UDP: {UDP_HOST}:{UDP_PORT}")
    print("==================================================")
    print("SYSTEM READY")
    print("==================================================")

    try:
        while running:
            # 60 FPS Frame Limiting
            dt_ms = clock.tick(TARGET_FPS)
            dt = min(0.05, dt_ms / 1000.0)

            # Process UI Events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.VIDEORESIZE:
                    # Enforce minimum size boundaries
                    new_w = max(MIN_WINDOW_WIDTH, event.w)
                    new_h = max(MIN_WINDOW_HEIGHT, event.h)
                    screen = pygame.display.set_mode((new_w, new_h), pygame.RESIZABLE)
                    dashboard.surface = screen
                    dashboard.resize((new_w, new_h))
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_F11:
                        # Toggle Fullscreen / Windowed
                        is_fullscreen = not is_fullscreen
                        if is_fullscreen:
                            windowed_size = screen.get_size()
                            screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                        else:
                            screen = pygame.display.set_mode(windowed_size, pygame.RESIZABLE)
                        dashboard.surface = screen
                        dashboard.resize(screen.get_size())
                    elif event.key == pygame.K_ESCAPE:
                        if is_fullscreen:
                            # Drop back to windowed mode first
                            is_fullscreen = False
                            screen = pygame.display.set_mode(windowed_size, pygame.RESIZABLE)
                            dashboard.surface = screen
                            dashboard.resize(screen.get_size())
                        else:
                            # Prompt exit confirmation modal
                            dashboard.exit_dialog_open = not dashboard.exit_dialog_open
                    else:
                        dashboard.handle_event(event)
                else:
                    dashboard.handle_event(event)

            # Main Frame Execution with non-fatal error trapping
            try:
                # 1. Update Synthetic Signal (exact 256 Hz temporal step)
                if not dashboard.is_paused and not dashboard.in_startup:
                    new_samples = eeg_source.update(dt)
                    tracker.record_samples(new_samples)

                # 2. Periodic DSP Processing (at ~30 Hz)
                now = time.perf_counter()
                if (now - last_dsp_time) >= dsp_interval:
                    last_dsp_time = now
                    raw_buffer = eeg_source.get_buffer()
                    filtered_buffer, metrics = dsp_pipeline.process(raw_buffer)
                    tracker.update_dsp_latency(metrics["latency_ms"])

                    # 3. Stream UDP features to Unity (non-blocking)
                    if udp_sender.is_active():
                        ch_activities = {
                            name: float(metrics["channel_activities"][i])
                            for i, name in enumerate(CHANNEL_NAMES)
                        }
                        udp_sender.send_metrics(ch_activities, metrics)

                # 4. Update Diagnostics Telemetry (FPS driven by clock.get_fps())
                tracker.update_fps(clock.get_fps())
                tracker.update_udp_stats(
                    udp_sender.is_active(),
                    udp_sender.current_packet_rate,
                    udp_sender.packets_sent,
                    udp_sender.bytes_sent,
                )
                telemetry = tracker.get_summary_strings()

                # 5. Render Responsive Dashboard Frame
                dashboard.draw(raw_buffer, filtered_buffer, metrics, telemetry, dt)
                pygame.display.flip()

            except Exception as loop_err:
                print(f"[ERROR] Non-fatal exception in main render loop: {loop_err}")
                traceback.print_exc()
                dashboard.trigger_warning(f"{type(loop_err).__name__}: {str(loop_err)[:60]}")

    except KeyboardInterrupt:
        print("\n[EEG Simulator] Shutting down on user keyboard interrupt...")
    except Exception as fatal_err:
        print(f"\n[FATAL ERROR] Unexpected termination: {fatal_err}")
        traceback.print_exc()
    finally:
        print("[EEG Simulator] Shutting down on user exit...")
        print("[EEG Simulator] Cleaning up resources...")
        udp_sender.stop()
        eeg_source.stop()
        pygame.quit()
        print("[EEG Simulator] Shutdown complete.")


if __name__ == "__main__":
    main()
