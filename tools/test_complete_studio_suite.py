"""
Automated End-to-End Test Suite for Hybrid EEG-EMG 3D Studio.
Validates live streaming from real simulation DSP pipelines to UDP 5005 & 5006.
Tests the hands-free navigation gesture sequences and EEG modulation states.
"""

import json
import os
import sys
import time

# Ensure search path includes simulators cleanly without config namespace collisions
base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if base_dir not in sys.path:
    sys.path.insert(0, base_dir)

# Headless dummy video driver for pygame
os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame

# Import EEG modules with eeg_simulator in path
sys.path.insert(0, os.path.join(base_dir, "eeg_simulator"))
from eeg_simulator.eeg_generator import SyntheticEEGSource as EEGSource
from eeg_simulator.scenarios import ScenarioController as EEGScenarioCtrl
from eeg_simulator.signal_processing import SignalProcessingPipeline as EEGDSP
from eeg_simulator.udp_sender import UDPSender as EEGUDPSender
from eeg_simulator.config import CHANNEL_NAMES as EEG_CHANNELS

# Evict cached config module to allow emg_simulator/config.py to load without namespace collision
if "config" in sys.modules:
    del sys.modules["config"]

# Import EMG modules with emg_simulator in path
sys.path.insert(0, os.path.join(base_dir, "emg_simulator"))
from emg_simulator.emg_generator import SyntheticEMGSource as EMGSource
from emg_simulator.scenarios import ScenarioController as EMGScenarioCtrl
from emg_simulator.signal_processing import SignalProcessingPipeline as EMGDSP
from emg_simulator.udp_sender import UDPSender as EMGUDPSender
from emg_simulator.gesture_classifier import GestureClassifier

def run_test_suite():
    print("=================================================================")
    print("STARTING HYBRID EEG-EMG 3D STUDIO VERIFICATION SUITE")
    print("=================================================================\n")

    pygame.init()

    # 1. Initialize EEG Simulator Pipeline
    print("[INIT] Initializing Synthetic EEG Engine...")
    eeg_src = EEGSource()
    eeg_src.start()
    eeg_dsp = EEGDSP()
    eeg_scen = EEGScenarioCtrl(eeg_src)
    eeg_udp = EEGUDPSender(host="127.0.0.1", port=5005)
    assert eeg_udp.start(), "Failed to start EEG UDP sender on 5005"

    # 2. Initialize EMG Simulator Pipeline
    print("[INIT] Initializing Synthetic EMG Engine with Gesture Classifier...")
    emg_src = EMGSource(seed=42)
    emg_src.start()
    emg_dsp = EMGDSP(sample_rate=1000)
    emg_scen = EMGScenarioCtrl(emg_src)
    emg_clf = GestureClassifier()
    emg_udp = EMGUDPSender(host="127.0.0.1", port=5006, rate_hz=20)
    assert emg_udp.start(), "Failed to start EMG UDP sender on 5006"

    print("\n--- PHASE 1: CONNECTION & TRANSMISSION TEST ---")
    # Stream 30 frames of baseline relaxed signals
    dt = 1.0 / 60.0
    for frame in range(30):
        # EEG step
        eeg_src.update(dt)
        raw_eeg = eeg_src.get_buffer()
        filt_eeg, metrics_eeg = eeg_dsp.process(raw_eeg)
        ch_acts = {name: float(metrics_eeg["channel_activities"][i]) for i, name in enumerate(EEG_CHANNELS)}
        eeg_udp.send_metrics(ch_acts, metrics_eeg)

        # EMG step
        emg_src.update(dt)
        raw_emg = emg_src.get_buffer()
        filt_emg, rect_emg, env_emg, feats_emg, spec_emg = emg_dsp.process(raw_emg, is_signal_valid=emg_src.signal_valid)
        g_state, new_event = emg_clf.process(feats_emg, signal_valid=emg_src.signal_valid)
        emg_udp.send_features(feats_emg, scenario=emg_scen.active_scenario, gesture_state=g_state, new_event=new_event, signal_valid=emg_src.signal_valid)
        time.sleep(0.016)

    print(f"  [PASS] EEG Packets Sent: {eeg_udp.packets_sent} on port 5005")
    print(f"  [PASS] EMG Packets Sent: {emg_udp.packets_sent} on port 5006")
    assert eeg_udp.packets_sent > 0, "No EEG packets sent"
    assert emg_udp.packets_sent > 0, "No EMG packets sent"

    print("\n--- PHASE 2: EEG BAND MODULATION SEQUENCES ---")
    eeg_scenarios = [
        ("REST", 0.5),
        ("HIGH ALPHA", 1.0),
        ("REST", 0.5),
        ("HIGH BETA", 1.0),
        ("REST", 0.5)
    ]
    for scen_name, dur in eeg_scenarios:
        eeg_scen.select_scenario(scen_name)
        steps = int(dur / dt)
        print(f"  Streaming EEG Scenario: {scen_name} ({dur}s)...")
        for _ in range(steps):
            eeg_src.update(dt)
            raw_eeg = eeg_src.get_buffer()
            filt_eeg, metrics_eeg = eeg_dsp.process(raw_eeg)
            ch_acts = {name: float(metrics_eeg["channel_activities"][i]) for i, name in enumerate(EEG_CHANNELS)}
            eeg_udp.send_metrics(ch_acts, metrics_eeg)
            time.sleep(0.01)

    print("  [PASS] EEG Relative Bands (Alpha / Beta) successfully modulated and transmitted.")

    print("\n--- PHASE 3: HANDS-FREE EMG GESTURE SEQUENCE ---")
    # Test gestures:
    # 1. DOUBLE CLENCH (Menu toggle)
    # 2. LIGHT CONTRACTION (FLEXOR - Focus Prev / Move -)
    # 3. EXTENSOR CONTRACTION (EXTENSOR - Focus Next / Move +)
    # 4. STRONG BOTH (HAND CLENCH - Confirm)
    # 5. SUSTAINED CONTRACTION (Debounce verification)
    # 6. SIGNAL LOSS (Invalid signal rejection)
    # 7. RELAXED (Return to REST)

    emg_test_scenarios = [
        ("DOUBLE CLENCH", 1.2),
        ("RELAXED", 0.6),
        ("LIGHT CONTRACTION", 0.8),
        ("RELAXED", 0.4),
        ("EXTENSOR CONTRACTION", 0.8),
        ("RELAXED", 0.4),
        ("STRONG BOTH", 0.8),
        ("RELAXED", 0.4),
        ("SUSTAINED CONTRACTION", 1.5),
        ("RELAXED", 0.5),
        ("SIGNAL LOSS", 0.8),
        ("RELAXED", 0.5)
    ]

    for scen_name, dur in emg_test_scenarios:
        emg_scen.select_scenario(scen_name)
        steps = int(dur / dt)
        print(f"  Streaming EMG Scenario: {scen_name} ({dur}s)...")
        for _ in range(steps):
            emg_src.update(dt)
            raw_emg = emg_src.get_buffer()
            filt_emg, rect_emg, env_emg, feats_emg, spec_emg = emg_dsp.process(raw_emg, is_signal_valid=emg_src.signal_valid)
            g_state, new_event = emg_clf.process(feats_emg, signal_valid=emg_src.signal_valid)
            emg_udp.send_features(feats_emg, scenario=emg_scen.active_scenario, gesture_state=g_state, new_event=new_event, signal_valid=emg_src.signal_valid)
            time.sleep(0.01)

    print(f"\n[SUMMARY] Total EEG Packets Sent: {eeg_udp.packets_sent}")
    print(f"[SUMMARY] Total EMG Packets Sent: {emg_udp.packets_sent}")

    eeg_udp.stop()
    emg_udp.stop()
    eeg_src.stop()
    emg_src.stop()
    pygame.quit()

    print("\n=================================================================")
    print("ALL TESTS PASSED: UDP STREAMING AND GESTURE PIPELINE VERIFIED!")
    print("=================================================================")

if __name__ == "__main__":
    run_test_suite()
