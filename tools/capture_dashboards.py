"""
Render the EEG and EMG diagnostic dashboards headless (dummy video driver) with real
pipeline snapshots and save PNGs at the four acceptance resolutions.
Usage: python tools/capture_dashboards.py   (writes docs/screenshots/dashboards/*.png)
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
sim, w, h, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
d = os.path.join(r"{root}", sim + "_simulator"); os.chdir(d); sys.path.insert(0, d)
import pygame
pygame.init(); pygame.font.init()
screen = pygame.display.set_mode((w, h))
from visualization import Dashboard
class Off:
    def is_active(self): return False
if sim == "emg":
    from emg_generator import SyntheticEMGSource as Src
    from signal_processing import SignalProcessingPipeline
    from gesture_classifier import GestureClassifier
    from scenarios import ScenarioController
    from pipeline_worker import EMGPipelineWorker
    from data_models import TelemetryState
    src = Src(); src.start(); sc = ScenarioController(src); sc.apply_scenario("STRONG BOTH")
    wk = EMGPipelineWorker(src, SignalProcessingPipeline(), GestureClassifier(), sc, Off())
    dash = Dashboard(screen, sc)
    for _ in range(60): snap = wk.process_once(1/30)
    tel = TelemetryState(); tel.flexor_activation = snap["features"]["forearm_flexor"].activation; tel.extensor_activation = snap["features"]["forearm_extensor"].activation
    gs = snap["gesture_state"]; tel.gesture_current = gs.current_gesture; tel.gesture_confidence = gs.confidence
    for _ in range(40):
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
    for _ in range(40): dash.draw(snap["raw"], snap["filtered"], snap["metrics"], tel, 1/30)
pygame.image.save(screen, out)
print("saved", out)
'''


def main():
    os.makedirs(OUT, exist_ok=True)
    script = WORKER.replace("{root}", ROOT)
    for sim in ("eeg", "emg"):
        for w, h in RES:
            out = os.path.join(OUT, f"{sim}_dashboard_{w}x{h}.png")
            r = subprocess.run([sys.executable, "-c", script, sim, str(w), str(h), out], capture_output=True, text=True, timeout=180)
            print((r.stdout.strip().splitlines() or [""])[-1] if r.returncode == 0 else f"FAILED {sim} {w}x{h}: {r.stderr[-400:]}")


if __name__ == "__main__":
    main()
