"""
Master Entry Point for the Hybrid EEG Simulation Laboratory.
Orchestrates 256 Hz signal generation, SciPy DSP pipeline, UDP transmission to Unity,
and 60 FPS Pygame responsive scientific dashboard rendering.
"""

import argparse
import json
import os
import sys
import time
import traceback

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
    SERVICE_CONTROL_PORT,
    RENDER_FPS_DEFAULT,
)
from eeg_generator import SyntheticEEGSource
from metrics import PerformanceTracker
from scenarios import ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from pipeline_worker import EEGPipelineWorker
from service_control import ServiceControl
from process_bridge import MirrorProxy, SnapshotPublisher, apply_command


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="Hybrid EEG Simulation Laboratory")
    ap.add_argument("--headless", action="store_true",
                    help="Background service mode: no window; UDP starts automatically.")
    ap.add_argument("--udp", action="store_true", help="Start UDP streaming immediately.")
    ap.add_argument("--render-fps", type=int, default=RENDER_FPS_DEFAULT,
                    help="Dashboard render cap (does not affect acquisition/DSP/UDP).")
    ap.add_argument("--log", default="", help="Append stdout/stderr to this log file.")
    return ap.parse_args(argv)


def build_status(worker, udp_sender, scenario_ctrl, mode: str) -> dict:
    snap = worker.snapshot() or {}
    metrics = snap.get("metrics") or {}
    rel = metrics.get("relative_powers", {})
    return {
        "service": "eeg", "mode": mode, "worker_alive": worker.is_alive(),
        "tick_rate_hz": round(worker.tick_rate_hz, 2),
        "last_tick_ms": round(worker.last_tick_duration_ms, 3),
        "max_tick_ms": round(worker.max_tick_duration_ms, 3),
        "acquisition_gaps": worker.acquisition_gaps,
        "udp_active": udp_sender.is_active(), "udp_port": UDP_PORT,
        "packets_sent": udp_sender.packets_sent, "send_rate": round(udp_sender.current_packet_rate, 2),
        "send_errors": udp_sender.send_errors, "last_error": udp_sender.last_error,
        "scenario": getattr(scenario_ctrl, "current_scenario", ""),
        "alpha": round(float(rel.get("alpha", 0.0)), 3), "beta": round(float(rel.get("beta", 0.0)), 3),
    }


def run_service(udp_on: bool, mode: str, conn=None, log_path: str = "", acq_enabled: bool = True) -> int:
    """Real-time EEG pipeline process (acquisition, DSP, UDP, control port)."""
    if log_path:
        log_f = open(log_path, "a", buffering=1, encoding="utf-8")
        sys.stdout = log_f
        sys.stderr = log_f
    sys.setswitchinterval(0.0005)

    eeg_source = SyntheticEEGSource()
    eeg_source.start()
    dsp_pipeline = SignalProcessingPipeline()
    scenario_ctrl = ScenarioController(eeg_source)
    udp_sender = UDPSender(host=UDP_HOST, port=UDP_PORT)
    acq = [acq_enabled]
    worker = EEGPipelineWorker(eeg_source, dsp_pipeline, udp_sender, acquisition_enabled=lambda: acq[0])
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
        from scenarios import SCENARIO_PRESETS
        key = name.strip().upper()
        if key not in SCENARIO_PRESETS:
            return False
        with worker.lock:
            scenario_ctrl.apply_scenario(key)
        return True

    if not control.acquire():
        msg = (f"[EEG Simulator] Another instance already owns control port {SERVICE_CONTROL_PORT}. "
               "Refusing to start a duplicate UDP stream.")
        print(msg)
        if conn is not None:
            try:
                conn.send({"fatal": msg})
            except Exception:
                pass
        eeg_source.stop()
        return 3

    with worker.lock:
        eeg_source.update(1.5)  # prime the 1.5 s analysis window
    worker.process_once(0.0)

    print("==================================================")
    print("HYBRID EEG SIMULATION LABORATORY")
    print("==================================================")
    print(f"Mode: {mode.upper()}  (pipeline pid {os.getpid()}, control port {SERVICE_CONTROL_PORT})")
    print(f"Channels: {NUM_CHANNELS} ({' | '.join(CHANNEL_NAMES)})")
    print(f"Sampling Rate: {eeg_source.sample_rate} Hz (dedicated pipeline process, DSP 30 Hz)")
    print(f"UDP: {UDP_HOST}:{UDP_PORT} ({'auto-start' if udp_on else 'disabled by default'})")
    print("==================================================")
    if udp_on:
        udp_sender.start()

    publisher = None
    # Acknowledgement counter: number of dashboard call/set commands applied to the real
    # objects. Read before the scenario/params below, so a snapshot carrying cmd_seq >= N
    # reflects at least the first N commands (the dashboard never shows APPLIED otherwise).
    cmd_seq = [0]
    if conn is not None:
        def get_snapshot():
            snap = worker.snapshot()
            if snap is None:
                return worker.ticks, None
            payload = dict(snap)
            payload["cmd_seq"] = cmd_seq[0]
            payload["scenario"] = scenario_ctrl.current_scenario
            payload["custom_params"] = dict(scenario_ctrl.get_custom_parameters())
            payload["stats"] = {
                "samples_generated": worker.samples_generated, "ticks": worker.ticks,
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

    targets = {"scen": scenario_ctrl, "src": eeg_source}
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
                        elif kind == "acq":
                            acq[0] = bool(cmd[1])
                        elif kind == "udp":
                            udp_sender.start() if cmd[1] else udp_sender.stop()
                        else:
                            with worker.lock:
                                apply_command(cmd, targets)
                            cmd_seq[0] += 1
                except (EOFError, BrokenPipeError, OSError):
                    print("[EEG Simulator] Dashboard connection closed; stopping pipeline.")
                    running[0] = False
                if publisher is not None and publisher.broken:
                    running[0] = False
            else:
                time.sleep(0.2)
            if mode == "headless" and time.perf_counter() - last_report >= 30.0:
                last_report = time.perf_counter()
                print("[EEG Simulator] status " + json.dumps(build_status(worker, udp_sender, scenario_ctrl, mode)))
    except KeyboardInterrupt:
        print("\n[EEG Simulator] Shutting down on user keyboard interrupt...")
    finally:
        print("[EEG Simulator] Cleaning up resources...")
        if publisher is not None:
            publisher.stop()
        worker.stop()
        udp_sender.stop()
        eeg_source.stop()
        control.close()
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        print("[EEG Simulator] Shutdown complete.")
    return 0


def _service_entry(conn, udp_on, log_path):
    sys.exit(run_service(udp_on, "visible", conn=conn, log_path=log_path, acq_enabled=False))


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
                       name="EEGPipelineProcess", daemon=True)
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
        print("[EEG Simulator] Pipeline process failed to start.")
        proc.terminate()
        sys.exit(4)

    pygame.init()
    pygame.font.init()
    current_width = SCREEN_WIDTH
    current_height = SCREEN_HEIGHT
    screen = pygame.display.set_mode((current_width, current_height), pygame.RESIZABLE)
    pygame.display.set_caption(WINDOW_TITLE)
    clock = pygame.time.Clock()

    shadow_source = SyntheticEEGSource()
    shadow_scen = ScenarioController(shadow_source)
    source_proxy = MirrorProxy(shadow_source, "src", send)
    scen_proxy = MirrorProxy(shadow_scen, "scen", send, children={"source": source_proxy})
    tracker = PerformanceTracker()
    dashboard = Dashboard(screen, scen_proxy)
    dashboard.sent_seq = lambda: sent_seq[0]

    def toggle_udp_stream() -> None:
        send(("udp", not bool(snap["stats"]["udp_active"])))
    dashboard.btn_udp.callback = toggle_udp_stream

    is_fullscreen = False
    windowed_size = (SCREEN_WIDTH, SCREEN_HEIGHT)
    last_acq = None
    last_samples = snap["stats"]["samples_generated"]
    last_ticks = snap["stats"]["ticks"]
    print(f"Dashboard: {current_width}x{current_height} (Resizable), render cap {args.render_fps} FPS; "
          f"pipeline pid {proc.pid}")

    running = True
    err_seen = [0, -1e9]
    t_start = time.perf_counter()
    try:
        while running:
            dt_ms = clock.tick(max(10, args.render_fps))
            dt = min(0.1, dt_ms / 1000.0)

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
                else:
                    dashboard.handle_event(event)

            try:
                while parent_conn.poll():
                    snap = parent_conn.recv()
            except (EOFError, OSError):
                print("[EEG Simulator] Pipeline process ended; closing dashboard.")
                break
            if not proc.is_alive():
                print("[EEG Simulator] Pipeline process exited; closing dashboard.")
                break
            # Preserve existing behaviour: no acquisition while paused or during the splash.
            acq_now = (not dashboard.is_paused) and (not dashboard.in_startup)
            if acq_now != last_acq:
                last_acq = acq_now
                send(("acq", acq_now))

            ext = snap.get("scenario")
            # Re-sync the shadow only once the pipeline has applied every forwarded command;
            # an older snapshot must not revert a selection that is still in flight.
            if ext and ext != shadow_scen.current_scenario and snap.get("cmd_seq", 0) >= sent_seq[0]:
                shadow_scen.apply_scenario(ext)   # local shadow only (change came from the pipeline)
            dashboard.pipeline_feedback(ext, snap.get("cmd_seq", 0), snap.get("custom_params"))
            try:
                st = snap["stats"]
                metrics = snap["metrics"]
                if st["ticks"] != last_ticks:
                    last_ticks = st["ticks"]
                    tracker.update_dsp_latency(metrics["latency_ms"])
                if st["samples_generated"] != last_samples:
                    tracker.record_samples(st["samples_generated"] - last_samples)
                    last_samples = st["samples_generated"]
                tracker.update_fps(clock.get_fps())
                tracker.update_udp_stats(
                    st["udp_active"], st["udp_packet_rate"], st["udp_packets_sent"], st["udp_bytes_sent"],
                    st["udp_send_errors"], st["udp_socket_errors"], st["udp_last_successful_send_time"],
                    st["udp_last_error"],
                )
                telemetry = tracker.get_summary_strings()
                if st["udp_send_errors"] > err_seen[0]:
                    err_seen[0], err_seen[1] = st["udp_send_errors"], time.perf_counter()
                elapsed = int(time.perf_counter() - t_start)
                dashboard.runtime = {
                    "udp_active": st["udp_active"], "send_rate": st["udp_packet_rate"],
                    "packets_sent": st["udp_packets_sent"], "send_errors": st["udp_send_errors"],
                    "last_error": st["udp_last_error"], "error_recent": time.perf_counter() - err_seen[1] < 3.0,
                    "pipeline_hz": st.get("tick_rate_hz", 0.0), "fps": clock.get_fps(),
                    "samples": st["samples_generated"],
                    "uptime": f"Session {elapsed // 3600:02d}:{elapsed % 3600 // 60:02d}:{elapsed % 60:02d}",
                }
                dashboard.draw(snap["raw"], snap["filtered"], metrics, telemetry, dt)
                pygame.display.flip()
            except Exception as loop_err:
                print(f"[ERROR] Non-fatal exception in main render loop: {loop_err}")
                traceback.print_exc()
                dashboard.trigger_warning(f"{type(loop_err).__name__}: {str(loop_err)[:60]}")
    except KeyboardInterrupt:
        print("\n[EEG Simulator] Shutting down on user keyboard interrupt...")
    finally:
        send(("stop",))
        proc.join(3.0)
        if proc.is_alive():
            proc.terminate()
        pygame.quit()
        print("[EEG Simulator] Dashboard closed.")


if __name__ == "__main__":
    main()
