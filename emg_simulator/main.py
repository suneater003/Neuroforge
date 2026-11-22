"""
Master Entry Point for the EMG Simulation Laboratory.
Orchestrates 1000 Hz synthetic sEMG signal generation, SciPy DSP pipeline,
continuous muscle control, deterministic rule-based gesture classification,
rate-limited UDP transmission (port 5006), and 60 FPS Pygame responsive dashboard.
Phase 2 of Hybrid EEG + EMG Digital Twin Architecture.
"""

import os
import sys
import time
import traceback
import pygame

# 1. Enable Windows DPI Awareness before video subsystem initialization
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

from config import (
    CHANNEL_NAMES,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    NUM_CHANNELS,
    SAMPLE_RATE_HZ,
    SCREEN_HEIGHT,
    SCREEN_WIDTH,
    TARGET_FPS,
    UDP_HOST,
    UDP_PORT,
    WINDOW_TITLE,
)
from data_models import TelemetryState
from emg_generator import SyntheticEMGSource
from gesture_classifier import GestureClassifier
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard


def main() -> None:
    """Initialize and run the EMG Simulation Laboratory test bench."""
    pygame.init()
    pygame.font.init()

    # Create resizable desktop window (default 1440x900)
    current_width = SCREEN_WIDTH
    current_height = SCREEN_HEIGHT
    screen = pygame.display.set_mode((current_width, current_height), pygame.RESIZABLE)
    pygame.display.set_caption(WINDOW_TITLE)

    clock = pygame.time.Clock()

    # 1. Acquisition Source (1000 Hz 2-Channel Synthetic Surface EMG Generator)
    emg_source = SyntheticEMGSource()
    emg_source.start()

    # 2. Digital Signal Processing Pipeline
    dsp_pipeline = SignalProcessingPipeline(sample_rate=SAMPLE_RATE_HZ)

    # 3. Layer 2: Feature-Based Gesture Classifier (State Machine)
    gesture_classifier = GestureClassifier()

    # 4. 12-Scenario State Machine Controller
    scenario_ctrl = ScenarioController(emg_source)

    # 5. UDP Transmitter (Port 5006 for Unity Digital Twin)
    udp_sender = UDPSender(host=UDP_HOST, port=UDP_PORT)

    # 6. Master Dashboard
    dashboard = Dashboard(screen, scenario_ctrl)

    # Chain reset button to also clear classifier state machine
    orig_reset_callback = dashboard.btn_reset.callback
    def reset_with_classifier() -> None:
        if orig_reset_callback:
            orig_reset_callback()
        gesture_classifier.reset()
    dashboard.btn_reset.callback = reset_with_classifier

    # Wire UDP toggle button
    def toggle_udp_stream() -> None:
        if udp_sender.is_active():
            udp_sender.stop()
            dashboard.btn_udp.active = False
            dashboard.btn_udp.text = "START UDP"
            dashboard.trigger_toast("UDP Stream Stopped")
        else:
            success = udp_sender.start()
            dashboard.btn_udp.active = success
            dashboard.btn_udp.text = "STOP UDP" if success else "UDP ERROR"
            dashboard.trigger_toast("UDP Streaming on Port 5006" if success else "UDP Socket Error")

    dashboard.btn_udp.callback = toggle_udp_stream

    # Fullscreen & Window tracking state
    is_fullscreen = False
    windowed_size = (SCREEN_WIDTH, SCREEN_HEIGHT)

    # Prime DSP pipeline and classifier with initial buffer
    raw_buffer = emg_source.get_buffer()
    filtered_buffer, rectified_buffer, envelope_buffer, features, spectral_metrics = dsp_pipeline.process(
        raw_buffer, is_signal_valid=emg_source.signal_valid
    )
    gesture_state, _ = gesture_classifier.process(
        features, timestamp=time.time(), signal_valid=emg_source.signal_valid
    )

    telemetry = TelemetryState(
        fps=60.0,
        sample_rate_hz=SAMPLE_RATE_HZ,
        voltage_scale_uv=dashboard.voltage_scale_uv,
        flexor_activation=features["forearm_flexor"].activation,
        extensor_activation=features["forearm_extensor"].activation,
        gesture_current=gesture_state.current_gesture,
        gesture_state=gesture_state.current_state,
        gesture_confidence=gesture_state.confidence,
        gesture_duration_ms=gesture_state.duration_ms,
    )

    last_dsp_time = time.perf_counter()
    dsp_interval = 1.0 / 30.0  # Execute DSP & Classifier at 30 Hz

    print("==================================================")
    print("EMG SIMULATION LABORATORY | PHASE 2 DIGITAL TWIN")
    print("==================================================")
    print(f"Channels: {NUM_CHANNELS} ({' | '.join(CHANNEL_NAMES)})")
    print(f"Sampling Rate: {SAMPLE_RATE_HZ} Hz (Acquisition step independent of render FPS)")
    print(f"Target Render FPS: {TARGET_FPS}")
    print(f"Initial Window: {current_width}x{current_height} (Resizable)")
    print(f"Gesture Classifier: ACTIVE (Deterministic Rule-Based FSM)")
    print(f"UDP Telemetry Endpoint: {UDP_HOST}:{UDP_PORT} (Disabled by default)")
    print("==================================================")
    print("SYSTEM READY")
    print("==================================================")

    running = True
    try:
        while running:
            # 60 FPS Frame Limiting
            dt_ms = clock.tick(TARGET_FPS)
            dt = min(0.05, dt_ms / 1000.0)

            # Process Window and Input Events
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.VIDEORESIZE:
                    new_w = max(MIN_WINDOW_WIDTH, event.w)
                    new_h = max(MIN_WINDOW_HEIGHT, event.h)
                    screen = pygame.display.set_mode((new_w, new_h), pygame.RESIZABLE)
                    dashboard.surface = screen
                    dashboard.resize((new_w, new_h))
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_F11:
                        # Fullscreen Toggle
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
                            is_fullscreen = False
                            screen = pygame.display.set_mode(windowed_size, pygame.RESIZABLE)
                            dashboard.surface = screen
                            dashboard.resize(screen.get_size())
                        else:
                            dashboard.exit_dialog_open = not dashboard.exit_dialog_open
                    elif event.key == pygame.K_r:
                        reset_with_classifier()
                    else:
                        dashboard.handle_event(event)
                else:
                    dashboard.handle_event(event)

            # Frame Execution with non-fatal error trapping
            try:
                # 1. Update Synthetic EMG Signal (exact 1000 Hz temporal accumulator)
                if not dashboard.is_paused:
                    new_samples = emg_source.update(dt)
                    telemetry.samples_generated_total += new_samples

                # 2. Periodic DSP & Gesture Classifier Processing (at 30 Hz)
                now = time.perf_counter()
                now_wall = time.time()
                new_event = None
                if (now - last_dsp_time) >= dsp_interval:
                    last_dsp_time = now
                    raw_buffer = emg_source.get_buffer()
                    filtered_buffer, rectified_buffer, envelope_buffer, features, spectral_metrics = dsp_pipeline.process(
                        raw_buffer, is_signal_valid=emg_source.signal_valid
                    )

                    # Step Layer 2: Gesture Classifier State Machine
                    gesture_state, new_event = gesture_classifier.process(
                        features,
                        timestamp=now_wall,
                        signal_valid=emg_source.signal_valid,
                    )

                    # Trigger visual toast when a confirmed discrete event occurs
                    if new_event is not None:
                        dashboard.trigger_toast(f"GESTURE DETECTED: {new_event.gesture}", duration=1.8)

                    # 3. Stream UDP features + discrete gesture event to Unity (non-blocking, 20 pkt/s)
                    if udp_sender.is_active():
                        udp_sender.send_features(
                            features,
                            scenario=scenario_ctrl.active_scenario,
                            gesture_state=gesture_state,
                            new_event=new_event,
                            signal_valid=emg_source.signal_valid,
                        )

                # 4. Update Diagnostics Telemetry
                telemetry.fps = clock.get_fps()
                telemetry.dsp_latency_ms = dsp_pipeline.latest_latency_ms
                telemetry.scenario_name = scenario_ctrl.active_scenario
                telemetry.signal_valid = emg_source.signal_valid
                telemetry.udp_active = udp_sender.is_active()
                telemetry.udp_packet_rate = udp_sender.current_packet_rate
                telemetry.udp_packets_sent = udp_sender.packets_sent
                telemetry.udp_bytes_sent = udp_sender.bytes_sent
                telemetry.udp_send_errors = udp_sender.send_errors
                telemetry.udp_socket_errors = udp_sender.socket_errors
                telemetry.udp_last_successful_send_time = udp_sender.last_successful_send_time
                telemetry.udp_last_error = udp_sender.last_error
                telemetry.voltage_scale_uv = dashboard.voltage_scale_uv
                telemetry.is_paused = dashboard.is_paused
                telemetry.filter_mode_raw = not dashboard.is_filtered_view

                # Live continuous activation updates
                telemetry.flexor_activation = features["forearm_flexor"].activation if "forearm_flexor" in features else 0.0
                telemetry.extensor_activation = features["forearm_extensor"].activation if "forearm_extensor" in features else 0.0

                # Live discrete gesture updates
                telemetry.gesture_current = gesture_state.current_gesture
                telemetry.gesture_state = gesture_state.current_state
                telemetry.gesture_confidence = gesture_state.confidence
                telemetry.gesture_duration_ms = gesture_state.duration_ms
                telemetry.gesture_last_event_name = gesture_state.last_event.gesture if gesture_state.last_event else "NONE"
                telemetry.recent_events_log = [ev.format_log_entry() for ev in gesture_state.recent_events]

                # 5. Render Responsive Dashboard Frame
                dashboard.draw(
                    raw_buffer=raw_buffer,
                    filtered_buffer=filtered_buffer,
                    rectified_buffer=rectified_buffer,
                    envelope_buffer=envelope_buffer,
                    features=features,
                    spectral_metrics=spectral_metrics,
                    telemetry=telemetry,
                    gesture_state=gesture_state,
                    dt=dt,
                )
                pygame.display.flip()

            except Exception as loop_err:
                print(f"[ERROR] Non-fatal loop exception: {loop_err}")
                traceback.print_exc()
                dashboard.trigger_toast(f"Error: {str(loop_err)[:40]}")

    except KeyboardInterrupt:
        print("\n[EMG Simulator] Shutting down on user keyboard interrupt...")
    except Exception as fatal_err:
        print(f"\n[FATAL ERROR] Unexpected termination: {fatal_err}")
        traceback.print_exc()
    finally:
        print("[EMG Simulator] Cleaning up resources...")
        udp_sender.stop()
        emg_source.stop()
        pygame.quit()
        print("[EMG Simulator] Clean shutdown complete.")


if __name__ == "__main__":
    main()
