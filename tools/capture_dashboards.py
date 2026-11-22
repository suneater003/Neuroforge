"""
Render the EEG and EMG diagnostic dashboards headless (dummy video driver) with real
pipeline snapshots, for every view, and save PNGs at the four acceptance resolutions.

Usage: python tools/capture_dashboards.py [eeg|emg|all]
Output: docs/screenshots/dashboards/<sim>_<view>_<W>x<H>.png
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "screenshots", "dashboards")
RES = [(1920, 1080), (1600, 900), (1366, 768), (1280, 720)]

WORKER = r'''
import os, sys
os.environ["SDL_VIDEODRIVER"] = "dummy"
sim, w, h, outdir = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
d = os.path.join(r"{root}", sim + "_simulator"); os.chdir(d); sys.path.insert(0, d)
import pygame
pygame.init(); pygame.font.init()
screen = pygame.display.set_mode((w, h))
from visualization import Dashboard
class Off:
    def is_active(self): return False
rt = {"udp_active": True, "send_rate": 20.0, "packets_sent": 4812, "send_errors": 0, "last_error": "",
      "pipeline_hz": 30.0, "fps": 60.0, "samples": 61440, "uptime": "Session 00:04:00"}
if sim == "emg":
    from emg_generator import SyntheticEMGSource as Src
    from signal_processing import SignalProcessingPipeline
    from gesture_classifier import GestureClassifier
    from scenarios import ScenarioController
    from pipeline_worker import EMGPipelineWorker
    from data_models import TelemetryState
    src = Src(); src.start(); sc = ScenarioController(src)
    wk = EMGPipelineWorker(src, SignalProcessingPipeline(), GestureClassifier(), sc, Off())
    dash = Dashboard(screen, sc)
    for _ in range(40): wk.process_once(1/30)
    sc.apply_scenario("LIGHT CONTRACTION")
    for _ in range(45): snap = wk.process_once(1/30)
    tel = TelemetryState(fps=60.0, udp_active=True, udp_packet_rate=20.0, udp_packets_sent=4810, dsp_latency_ms=snap["dsp_latency_ms"])
    gs = snap["gesture_state"]
    tel.flexor_activation = snap["features"]["forearm_flexor"].activation; tel.extensor_activation = snap["features"]["forearm_extensor"].activation
    tel.gesture_current = gs.current_gesture; tel.gesture_confidence = gs.confidence; tel.gesture_duration_ms = gs.duration_ms
    tel.scenario_name = sc.active_scenario; tel.samples_generated_total = 240000
    dash.runtime = dict(rt, samples=240000)
    # In-process pipeline: acknowledge from the real controller (seq 0 = nothing forwarded). The
    # classifier ran faster than real time here, so the live result honestly shows WAITING; the
    # real-time feedback states are captured by tools/verify_scenario_feedback.py.
    dash.tracker.request(sc.active_scenario, 0); dash.pipeline_feedback(sc.active_scenario, 0, dash._source_params())
    def draw():
        dash.draw(raw_buffer=snap["raw"], filtered_buffer=snap["filtered"], rectified_buffer=snap["rectified"], envelope_buffer=snap["envelope"],
                  features=snap["features"], spectral_metrics=snap["spectral"], telemetry=tel, gesture_state=gs, dt=1/30)
else:
    from eeg_generator import SyntheticEEGSource as Src
    from signal_processing import SignalProcessingPipeline
    from scenarios import ScenarioController
    from pipeline_worker import EEGPipelineWorker
    from metrics import PerformanceTracker
    src = Src(); src.start(); sc = ScenarioController(src); sc.apply_scenario("HIGH ALPHA"); src.update(2.0)
    wk = EEGPipelineWorker(src, SignalProcessingPipeline(), Off())
    dash = Dashboard(screen, sc); dash.in_startup = False
    for _ in range(60): snap = wk.process_once(1/30)
    tel = PerformanceTracker().get_summary_strings()
    dash.runtime = rt
    dash.tracker.request(sc.current_scenario, 0); dash.pipeline_feedback(sc.current_scenario, 0, sc.get_custom_parameters())
    dash.tracker.t_applied -= 10.0   # 60 pipeline ticks (2 s of signal) already ran: past SETTLING
    def draw(): dash.draw(snap["raw"], snap["filtered"], snap["metrics"], tel, 1/30)
for view in ("OVERVIEW", "SIGNALS", "SCENARIOS"):
    dash._on_nav_tab_click(view)
    for _ in range(3): draw()
    out = os.path.join(outdir, f"{sim}_{view.lower()}_{w}x{h}.png")
    pygame.image.save(screen, out)
    print("saved", out)
'''


def main():
    os.makedirs(OUT, exist_ok=True)
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    script = WORKER.replace("{root}", ROOT)
    for sim in (["eeg", "emg"] if which == "all" else [which]):
        for w, h in RES:
            r = subprocess.run([sys.executable, "-c", script, sim, str(w), str(h), OUT], capture_output=True, text=True, timeout=240)
            if r.returncode != 0:
                print(f"FAILED {sim} {w}x{h}: {r.stderr[-1200:]}")
            else:
                print(f"{sim} {w}x{h}: {len([l for l in r.stdout.splitlines() if l.startswith('saved')])} views saved")


if __name__ == "__main__":
    main()
