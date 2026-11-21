"""
Automated Multi-Resolution Verification & Snapshot Generator.
Runs EEG and EMG dashboard captures in clean isolated processes to avoid namespace collision.
"""

import os
import subprocess
import sys

base_dir = os.path.dirname(os.path.abspath(__file__))

def run_isolated_captures():
    out_dir = os.path.join(base_dir, "assets", "anatomy", "previews", "dashboard_integration")
    os.makedirs(out_dir, exist_ok=True)

    print("=================================================================")
    print("STARTING ANATOMICAL DASHBOARD INTEGRATION TEST & CAPTURE")
    print("=================================================================\n")

    # 1. Capture EMG
    print("--- CAPTURING EMG DASHBOARDS ---")
    emg_script = """
import os, sys
os.environ['SDL_VIDEODRIVER'] = 'dummy'
import pygame
base_dir = r'{base_dir}'
sys.path.insert(0, os.path.join(base_dir, 'emg_simulator'))

from emg_simulator.emg_generator import SyntheticEMGSource as EMGSource
from emg_simulator.scenarios import ScenarioController as EMGScenarioCtrl
from emg_simulator.signal_processing import SignalProcessingPipeline as EMGDSP
from emg_simulator.data_models import TelemetryState
from emg_simulator.gesture_classifier import GestureClassifier
from emg_simulator.visualization import Dashboard as EMGDashboard

pygame.init()
pygame.font.init()
out_dir = r'{out_dir}'

emg_src = EMGSource(seed=42)
emg_src.start()
emg_dsp = EMGDSP(sample_rate=1000)
emg_scen = EMGScenarioCtrl(emg_src)
emg_clf = GestureClassifier()
dt = 1.0 / 60.0

resolutions = [
    (1280, 720, '1280x720_hd'),
    (1366, 768, '1366x768_laptop'),
    (1440, 900, '1440x900_recommended'),
    (1920, 1080, '1920x1080_fhd'),
]

for w, h, name in resolutions:
    screen = pygame.display.set_mode((w, h))
    dash = EMGDashboard(screen, emg_scen)
    dash.resize((w, h))
    emg_scen.apply_scenario('LIGHT CONTRACTION')
    for _ in range(30):
        emg_src.update(dt)
        raw = emg_src.get_buffer()
        filt, rect, env, feats, spec = emg_dsp.process(raw, is_signal_valid=emg_src.signal_valid)
        g_state, _ = emg_clf.process(feats, signal_valid=emg_src.signal_valid)
        telem = TelemetryState(fps=60.0, dsp_latency_ms=1.5, scenario_name='LIGHT CONTRACTION', gesture_current='FLEXOR_ACTIVATION', gesture_confidence=0.92)
        dash.draw(raw, filt, rect, env, feats, spec, telem, g_state, dt)

    snap_path = os.path.join(out_dir, f'emg_anatomy_{{name}}.png')
    pygame.image.save(screen, snap_path)
    print(f'  [PASS] Captured EMG ({{w}}x{{h}}): {{snap_path}}')
""".format(base_dir=base_dir, out_dir=out_dir)

    res_emg = subprocess.run([sys.executable, "-c", emg_script], capture_output=True, text=True)
    print(res_emg.stdout)
    if res_emg.returncode != 0:
        print("[FAIL] EMG capture error:", res_emg.stderr)
        return False

    # 2. Capture EEG
    print("--- CAPTURING EEG DASHBOARDS ---")
    eeg_script = """
import os, sys
os.environ['SDL_VIDEODRIVER'] = 'dummy'
import pygame
base_dir = r'{base_dir}'
sys.path.insert(0, os.path.join(base_dir, 'eeg_simulator'))

from eeg_simulator.eeg_generator import SyntheticEEGSource as EEGSource
from eeg_simulator.scenarios import ScenarioController as EEGScenarioCtrl
from eeg_simulator.signal_processing import SignalProcessingPipeline as EEGDSP
from eeg_simulator.metrics import PerformanceTracker as EEGTracker
from eeg_simulator.visualization import Dashboard as EEGDashboard

pygame.init()
pygame.font.init()
out_dir = r'{out_dir}'

eeg_src = EEGSource()
eeg_src.start()
eeg_dsp = EEGDSP()
eeg_scen = EEGScenarioCtrl(eeg_src)
eeg_tracker = EEGTracker()
dt = 1.0 / 60.0

resolutions = [
    (1280, 720, '1280x720_hd'),
    (1366, 768, '1366x768_laptop'),
    (1440, 900, '1440x900_recommended'),
    (1920, 1080, '1920x1080_fhd'),
]

for w, h, name in resolutions:
    screen = pygame.display.set_mode((w, h))
    dash = EEGDashboard(screen, eeg_scen)
    dash.in_startup = False
    dash.resize((w, h))
    if '1920x1080' in name:
        dash.brain_vis.current_view = 'OBLIQUE'
    else:
        dash.brain_vis.current_view = 'LATERAL'

    eeg_scen.apply_scenario('HIGH ALPHA')
    for _ in range(30):
        eeg_src.update(dt)
        raw = eeg_src.get_buffer()
        filt, metrics = eeg_dsp.process(raw)
        eeg_tracker.update_frame()
        dash.draw(raw, filt, metrics, eeg_tracker.get_summary_strings(), dt)

    snap_path = os.path.join(out_dir, f'eeg_anatomy_{{name}}.png')
    pygame.image.save(screen, snap_path)
    print(f'  [PASS] Captured EEG ({{w}}x{{h}}): {{snap_path}}')
""".format(base_dir=base_dir, out_dir=out_dir)

    res_eeg = subprocess.run([sys.executable, "-c", eeg_script], capture_output=True, text=True)
    print(res_eeg.stdout)
    if res_eeg.returncode != 0:
        print("[FAIL] EEG capture error:", res_eeg.stderr)
        return False

    print("=================================================================")
    print("ALL INTEGRATION TESTS AND RESOLUTION CAPTURES SUCCEEDED!")
    print("=================================================================")
    return True

if __name__ == "__main__":
    success = run_isolated_captures()
    sys.exit(0 if success else 1)
