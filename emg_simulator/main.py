"""
Master Entry Point for the EMG Simulation Laboratory.
Orchestrates 1000 Hz synthetic sEMG signal generation, SciPy DSP pipeline,
continuous muscle control, deterministic rule-based gesture classification,
rate-limited UDP transmission (port 5006), and 60 FPS Pygame responsive dashboard.
Phase 2 of Hybrid EEG + EMG Digital Twin Architecture.
"""

import argparse
import json
import os
import sys
import time
import traceback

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
    SERVICE_CONTROL_PORT,
    RENDER_FPS_DEFAULT,
)
from data_models import TelemetryState
from pipeline_worker import EMGPipelineWorker
from service_control import ServiceControl
from process_bridge import MirrorProxy, SnapshotPublisher, apply_command
from emg_generator import SyntheticEMGSource
from gesture_classifier import GestureClassifier
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="EMG Simulation Laboratory")
    ap.add_argument("--headless", action="store_true",
                    help="Background service mode: no window; UDP starts automatically.")
    ap.add_argument("--udp", action="store_true", help="Start UDP streaming immediately.")
    ap.add_argument("--render-fps", type=int, default=RENDER_FPS_DEFAULT,
                    help="Dashboard render cap (does not affect acquisition/DSP/UDP).")
    ap.add_argument("--log", default="", help="Append stdout/stderr to this log file.")
    return ap.parse_args(argv)


def build_status(worker, udp_sender, scenario_ctrl, mode: str) -> dict:
    snap = worker.snapshot() or {}
    gs = snap.get("gesture_state")
    return {
        "service": "emg", "mode": mode, "worker_alive": worker.is_alive(),
        "tick_rate_hz": round(worker.tick_rate_hz, 2),
        "last_tick_ms": round(worker.last_tick_duration_ms, 3),
        "max_tick_ms": round(worker.max_tick_duration_ms, 3),
        "acquisition_gaps": worker.acquisition_gaps,
        "udp_active": udp_sender.is_active(), "udp_port": UDP_PORT,
        "packets_sent": udp_sender.packets_sent, "send_rate": round(udp_sender.current_packet_rate, 2),
        "send_errors": udp_sender.send_errors, "last_error": udp_sender.last_error,
        "scenario": scenario_ctrl.active_scenario,
        "gesture": getattr(gs, "current_gesture", "REST"),
        "signal_valid": snap.get("signal_valid", True),
    }


def run_service(udp_on: bool, mode: str, conn=None, log_path: str = "") -> int:
    """Real-time pipeline process: acquisition, DSP, classifier, UDP and control port.

    Headless mode runs this directly. Visible mode runs it in a child process (`conn` is
    the Pipe to the dashboard) so dashboard rendering cannot slow the pipeline.
    """
    if log_path:
        log_f = open(log_path, "a", buffering=1, encoding="utf-8")
        sys.stdout = log_f
        sys.stderr = log_f
    sys.setswitchinterval(0.0005)

    emg_source = SyntheticEMGSource()
    emg_source.start()
    dsp_pipeline = SignalProcessingPipeline(sample_rate=SAMPLE_RATE_HZ)
    gesture_classifier = GestureClassifier()
    scenario_ctrl = ScenarioController(emg_source)
    udp_sender = UDPSender(host=UDP_HOST, port=UDP_PORT)
    paused = [False]
    worker = EMGPipelineWorker(emg_source, dsp_pipeline, gesture_classifier, scenario_ctrl, udp_sender,
                               is_paused=lambda: paused[0])
    running = [True]

    def request_stop():
        running[0] = False

    control = ServiceControl(
        SERVICE_CONTROL_PORT,
        status_fn=lambda: build_status(worker, udp_sender, scenario_ctrl, mode),
        commands={"STOP": request_stop, "UDP_ON": udp_sender.start, "UDP_OFF": udp_sender.stop},
        arg_commands={"SCENARIO": lambda name: set_scenario(name)},
    )

    def set_scenario(name: str) -> bool:
        from scenarios import SCENARIOS
        key = name.strip().upper()
        aliases = {"REST": "RELAXED", "FLEXOR_ACTIVATION": "LIGHT CONTRACTION",
                   "EXTENSOR_ACTIVATION": "EXTENSOR CONTRACTION", "HAND_CLENCH": "STRONG BOTH",
                   "DOUBLE_CLENCH": "DOUBLE CLENCH"}
        key = aliases.get(key, key)
        # Case-insensitive match: "50 Hz MAINS INTERFERENCE" contains lower-case letters.
        key = {s.key.upper(): s.key for s in SCENARIOS}.get(key)
        if key is None:
            return False
        with worker.lock:
            scenario_ctrl.apply_scenario(key)
        return True

    if not control.acquire():
        msg = (f"[EMG Simulator] Another instance already owns control port {SERVICE_CONTROL_PORT}. "
               "Refusing to start a duplicate UDP stream.")
        print(msg)
        if conn is not None:
            try:
                conn.send({"fatal": msg})
            except Exception:
                pass
        emg_source.stop()
        return 3

    print("==================================================")
    print("EMG SIMULATION LABORATORY | PHASE 2 DIGITAL TWIN")
    print("==================================================")
    print(f"Mode: {mode.upper()}  (pipeline pid {os.getpid()}, control port {SERVICE_CONTROL_PORT})")
    print(f"Channels: {NUM_CHANNELS} ({' | '.join(CHANNEL_NAMES)})")
    print(f"Sampling Rate: {SAMPLE_RATE_HZ} Hz (dedicated pipeline process, DSP/classifier 30 Hz)")
    print(f"UDP Telemetry Endpoint: {UDP_HOST}:{UDP_PORT} ({'auto-start' if udp_on else 'disabled by default'})")
    print("==================================================")
    if udp_on:
        udp_sender.start()

    targets = {"scen": scenario_ctrl, "src": emg_source}
    publisher = None
    # Acknowledgement counter (see eeg_simulator/main.py): read before the parameters below.
    cmd_seq = [0]
    if conn is not None:
        def get_snapshot():
            snap = worker.snapshot()
            if snap is None:
                return worker.ticks, None
            payload = dict(snap)
            payload["cmd_seq"] = cmd_seq[0]
            payload["scenario_ack"] = scenario_ctrl.active_scenario
            payload["source_params"] = {
                "ch1": float(emg_source.target_activation[0]), "ch2": float(emg_source.target_activation[1]),
                "noise": float(emg_source.noise_floor_uv), "mains": float(emg_source.mains_50hz_amp_uv),
                "artifact": float(emg_source.artifact_strength)}
            payload["stats"] = {
                "samples_generated": worker.samples_generated,
                "tick_rate_hz": worker.tick_rate_hz,
                "udp_active": udp_sender.is_active(),
                "udp_packet_rate": udp_sender.current_packet_rate,
                "udp_packets_sent": udp_sender.packets_sent,
                "udp_bytes_sent": udp_sender.bytes_sent,
                "udp_send_errors": udp_sender.send_errors,
                "udp_socket_errors": udp_sender.socket_errors,
                "udp_last_successful_send_time": udp_sender.last_successful_send_time,
                "udp_last_error": udp_sender.last_error,
            }
            return worker.ticks, payload
        publisher = SnapshotPublisher(conn, get_snapshot)

    worker.process_once(0.0)
    worker.start()
    if publisher is not None:
        publisher.start()
    print("SYSTEM READY")
    last_report = time.perf_counter()
    try:
        while running[0]:
            if conn is not None:
                try:
                    while conn.poll(0.005):
                        cmd = conn.recv()
                        kind = cmd[0]
                        if kind == "stop":
                            running[0] = False
                        elif kind == "pause":
                            paused[0] = bool(cmd[1])
                        elif kind == "udp":
                            udp_sender.start() if cmd[1] else udp_sender.stop()
                        elif kind == "classifier_reset":
                            with worker.lock:
                                gesture_classifier.reset()
                        else:
                            with worker.lock:
                                apply_command(cmd, targets)
                            cmd_seq[0] += 1
                except (EOFError, BrokenPipeError, OSError):
                    print("[EMG Simulator] Dashboard connection closed; stopping pipeline.")
                    running[0] = False
                if publisher is not None and publisher.broken:
                    running[0] = False
            else:
                time.sleep(0.2)
            if mode == "headless" and time.perf_counter() - last_report >= 30.0:
                last_report = time.perf_counter()
                print("[EMG Simulator] status " + json.dumps(build_status(worker, udp_sender, scenario_ctrl, mode)))
    except KeyboardInterrupt:
        print("\n[EMG Simulator] Shutting down on user keyboard interrupt...")
    finally:
        print("[EMG Simulator] Cleaning up resources...")
        if publisher is not None:
            publisher.stop()
        worker.stop()
        udp_sender.stop()
        emg_source.stop()
        control.close()
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        print("[EMG Simulator] Clean shutdown complete.")
    return 0


def _service_entry(conn, udp_on, log_path):
    """multiprocessing target (spawn): run the pipeline process for the visible dashboard."""
    sys.exit(run_service(udp_on, "visible", conn=conn, log_path=log_path))


def main(argv=None) -> None:
    """Visible diagnostic dashboard (pipeline in a child process) or headless service."""
    args = parse_args(argv)
    if args.headless:
        sys.exit(run_service(True, "headless", log_path=args.log))
    if args.log:
        log_f = open(args.log, "a", buffering=1, encoding="utf-8")
        sys.stdout = log_f
        sys.stderr = log_f
    _run_dashboard(args)


def _run_dashboard(args) -> None:
    import multiprocessing as mp
    import pygame
    from visualization import Dashboard

    ctx = mp.get_context("spawn")
    parent_conn, child_conn = ctx.Pipe()
    proc = ctx.Process(target=_service_entry, args=(child_conn, bool(args.udp), args.log),
                       name="EMGPipelineProcess", daemon=True)
    proc.start()
    child_conn.close()

    sent_seq = [0]   # call/set commands forwarded to the pipeline (matched by its cmd_seq)

    def send(cmd):
        try:
            parent_conn.send(cmd)
            if cmd[0] in ("call", "set"):
                sent_seq[0] += 1
        except (BrokenPipeError, OSError):
            pass

    # Wait for the first snapshot (or a fatal duplicate-instance message).
    snap = None
    t_wait = time.perf_counter() + 15.0
    while snap is None and time.perf_counter() < t_wait and proc.is_alive():
        if parent_conn.poll(0.1):
            msg = parent_conn.recv()
            if "fatal" in msg:
                print(msg["fatal"])
                proc.join(2.0)
                sys.exit(3)
            snap = msg
    if snap is None:
        print("[EMG Simulator] Pipeline process failed to start.")
        proc.terminate()
        sys.exit(4)

    pygame.init()
    pygame.font.init()
    current_width = SCREEN_WIDTH
    current_height = SCREEN_HEIGHT
    screen = pygame.display.set_mode((current_width, current_height), pygame.RESIZABLE)
    pygame.display.set_caption(WINDOW_TITLE)
    clock = pygame.time.Clock()

    # Shadow simulator objects (never generate signal) behind forwarding proxies.
    shadow_source = SyntheticEMGSource()
    shadow_scen = ScenarioController(shadow_source)
    source_proxy = MirrorProxy(shadow_source, "src", send)
    scen_proxy = MirrorProxy(shadow_scen, "scen", send, children={"source": source_proxy})
    dashboard = Dashboard(screen, scen_proxy)
    dashboard.sent_seq = lambda: sent_seq[0]

    orig_reset_callback = dashboard.btn_reset.callback

    def reset_with_classifier() -> None:
        if orig_reset_callback:
            orig_reset_callback()
        send(("classifier_reset",))
    dashboard.btn_reset.callback = reset_with_classifier

    udp_state = {"active": bool(snap["stats"]["udp_active"])}

    def toggle_udp_stream() -> None:
        on = not udp_state["active"]
        send(("udp", on))
        udp_state["active"] = on
        dashboard.trigger_toast("UDP Streaming on Port 5006" if on else "UDP Stream Stopped")
    dashboard.btn_udp.callback = toggle_udp_stream

    gs0 = snap["gesture_state"]
    telemetry = TelemetryState(
        fps=60.0, sample_rate_hz=SAMPLE_RATE_HZ, voltage_scale_uv=dashboard.voltage_scale_uv,
        flexor_activation=snap["features"]["forearm_flexor"].activation,
        extensor_activation=snap["features"]["forearm_extensor"].activation,
        gesture_current=gs0.current_gesture, gesture_state=gs0.current_state,
        gesture_confidence=gs0.confidence, gesture_duration_ms=gs0.duration_ms,
    )
    is_fullscreen = False
    windowed_size = (SCREEN_WIDTH, SCREEN_HEIGHT)
    last_paused = False
    last_toast_ts = None
    err_seen = [0, -1e9]
    t_start = time.perf_counter()
    print(f"Dashboard: {current_width}x{current_height} (Resizable), render cap {args.render_fps} FPS; "
          f"pipeline pid {proc.pid}")

    running = True
    try:
        while running:
            dt_ms = clock.tick(max(10, args.render_fps))
            dt = min(0.1, dt_ms / 1000.0)  # animation step only; acquisition runs in the pipeline process

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.VIDEORESIZE:
                    new_w = max(MIN_WINDOW_WIDTH, event.w)
                    new_h = max(MIN_WINDOW_HEIGHT, event.h)
                    screen = pygame.display.set_mode((new_w, new_h), pygame.RESIZABLE)
                    dashboard.surface = screen
                    dashboard.resize((new_w, new_h))
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                    is_fullscreen = not is_fullscreen
                    if is_fullscreen:
                        windowed_size = screen.get_size()
                        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                    else:
                        screen = pygame.display.set_mode(windowed_size, pygame.RESIZABLE)
                    dashboard.surface = screen
                    dashboard.resize(screen.get_size())
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    if is_fullscreen:
                        is_fullscreen = False
                        screen = pygame.display.set_mode(windowed_size, pygame.RESIZABLE)
                        dashboard.surface = screen
                        dashboard.resize(screen.get_size())
                    else:
                        dashboard.exit_dialog_open = not dashboard.exit_dialog_open
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                    reset_with_classifier()
                else:
                    dashboard.handle_event(event)

            # Drain to the latest snapshot; detect pipeline exit (e.g. Unity sent STOP).
            try:
                while parent_conn.poll():
                    snap = parent_conn.recv()
            except (EOFError, OSError):
                print("[EMG Simulator] Pipeline process ended; closing dashboard.")
                break
            if not proc.is_alive():
                print("[EMG Simulator] Pipeline process exited; closing dashboard.")
                break
            if dashboard.is_paused != last_paused:
                last_paused = dashboard.is_paused
                send(("pause", last_paused))

            try:
                features = snap["features"]
                gesture_state = snap["gesture_state"]
                st = snap["stats"]
                udp_state["active"] = bool(st["udp_active"])
                ext = snap.get("scenario_ack", snap.get("scenario"))
                # Re-sync only once the pipeline has applied every forwarded command, so an
                # older snapshot never reverts a selection that is still in flight.
                if ext and ext != shadow_scen.active_scenario and snap.get("cmd_seq", 0) >= sent_seq[0]:
                    shadow_scen.apply_scenario(ext)   # local shadow only (external change)
                    dashboard._update_scenario_button_states()
                dashboard.pipeline_feedback(ext, snap.get("cmd_seq", 0), snap.get("source_params"))
                le = gesture_state.last_event
                if le is not None and le.timestamp != last_toast_ts:
                    if last_toast_ts is not None:
                        dashboard.trigger_toast(f"GESTURE DETECTED: {le.gesture}", duration=1.8)
                    last_toast_ts = le.timestamp

                telemetry.fps = clock.get_fps()
                telemetry.dsp_latency_ms = snap["dsp_latency_ms"]
                telemetry.scenario_name = snap["scenario"]
                telemetry.signal_valid = snap["signal_valid"]
                telemetry.samples_generated_total = st["samples_generated"]
                telemetry.udp_active = st["udp_active"]
                telemetry.udp_packet_rate = st["udp_packet_rate"]
                telemetry.udp_packets_sent = st["udp_packets_sent"]
                telemetry.udp_bytes_sent = st["udp_bytes_sent"]
                telemetry.udp_send_errors = st["udp_send_errors"]
                telemetry.udp_socket_errors = st["udp_socket_errors"]
                telemetry.udp_last_successful_send_time = st["udp_last_successful_send_time"]
                telemetry.udp_last_error = st["udp_last_error"]
                telemetry.voltage_scale_uv = dashboard.voltage_scale_uv
                telemetry.is_paused = dashboard.is_paused
                telemetry.filter_mode_raw = not dashboard.is_filtered_view
                telemetry.flexor_activation = features["forearm_flexor"].activation if "forearm_flexor" in features else 0.0
                telemetry.extensor_activation = features["forearm_extensor"].activation if "forearm_extensor" in features else 0.0
                telemetry.gesture_current = gesture_state.current_gesture
                telemetry.gesture_state = gesture_state.current_state
                telemetry.gesture_confidence = gesture_state.confidence
                telemetry.gesture_duration_ms = gesture_state.duration_ms
                telemetry.gesture_last_event_name = gesture_state.last_event.gesture if gesture_state.last_event else "NONE"
                telemetry.recent_events_log = [ev.format_log_entry() for ev in gesture_state.recent_events]

                if st["udp_send_errors"] > err_seen[0]:
                    err_seen[0], err_seen[1] = st["udp_send_errors"], time.perf_counter()
                elapsed = int(time.perf_counter() - t_start)
                dashboard.runtime = {
                    "pipeline_hz": st.get("tick_rate_hz", 0.0),
                    "error_recent": time.perf_counter() - err_seen[1] < 3.0,
                    "uptime": f"Session {elapsed // 3600:02d}:{elapsed % 3600 // 60:02d}:{elapsed % 60:02d}",
                }

                dashboard.draw(
                    raw_buffer=snap["raw"], filtered_buffer=snap["filtered"],
                    rectified_buffer=snap["rectified"], envelope_buffer=snap["envelope"],
                    features=features, spectral_metrics=snap["spectral"], telemetry=telemetry,
                    gesture_state=gesture_state, dt=dt,
                )
                pygame.display.flip()
            except Exception as loop_err:
                print(f"[ERROR] Non-fatal loop exception: {loop_err}")
                traceback.print_exc()
                dashboard.trigger_toast(f"Error: {str(loop_err)[:40]}")
    except KeyboardInterrupt:
        print("\n[EMG Simulator] Shutting down on user keyboard interrupt...")
    finally:
        send(("stop",))
        proc.join(3.0)
        if proc.is_alive():
            proc.terminate()
        pygame.quit()
        print("[EMG Simulator] Dashboard closed.")


if __name__ == "__main__":
    main()
