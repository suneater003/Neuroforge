"""
Simultaneous Dual-Stream Transmitter for Unity 3D Studio Acceptance Testing.
Runs EEG simulator on port 5005 and EMG simulator on port 5006 concurrently.
Demonstrates live biosignal streaming and hands-free interaction sequences.
"""

import json
import os
import socket
import sys
import threading
import time

def stream_eeg():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print("[EEG Live Stream] Starting UDP transmission on port 5005...")
    
    scenarios = [
        ("REST", 0.15, 0.10, 0.50),
        ("HIGH ALPHA", 0.75, 0.08, 0.40),
        ("REST", 0.18, 0.10, 0.45),
        ("HIGH BETA", 0.12, 0.65, 0.85),
        ("REST", 0.15, 0.12, 0.45)
    ]
    
    start_time = time.time()
    for scen_name, alpha, beta, act in scenarios:
        for _ in range(30): # ~1.5s per scenario
            pkt = {
                "timestamp": time.time(),
                "channels": {"Fp1": 0.4, "Fp2": 0.4, "C3": 0.35, "O1": 0.5},
                "bands": {"delta": 0.1, "theta": 0.15, "alpha": alpha, "beta": beta},
                "relative_bands": {"delta": 0.1, "theta": 0.15, "alpha": alpha, "beta": beta},
                "activity_index": act
            }
            data = json.dumps(pkt).encode("utf-8")
            sock.sendto(data, ("127.0.0.1", 5005))
            time.sleep(0.05)
            
    sock.close()
    print("[EEG Live Stream] Completed.")

def stream_emg():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    print("[EMG Live Stream] Starting UDP transmission on port 5006...")
    
    # Sequence of gestures for acceptance workflow:
    # 1. REST (baseline)
    # 2. DOUBLE_CLENCH (open menu)
    # 3. REST
    # 4. EXTENSOR_ACTIVATION (navigate menu next)
    # 5. REST
    # 6. HAND_CLENCH (confirm create primitive)
    # 7. REST
    # 8. EXTENSOR_ACTIVATION (continuous positive transform)
    # 9. FLEXOR_ACTIVATION (continuous negative transform)
    # 10. REST (motion stop)
    
    sequence = [
        ("REST", "NONE", 0.03, 0.03, 20),
        ("DOUBLE_CLENCH", "DOUBLE_CLENCH", 0.85, 0.82, 8),
        ("REST", "NONE", 0.04, 0.03, 10),
        ("EXTENSOR_ACTIVATION", "EXTENSOR_ACTIVATION", 0.08, 0.75, 8),
        ("REST", "NONE", 0.04, 0.03, 10),
        ("HAND_CLENCH", "HAND_CLENCH", 0.90, 0.88, 8),
        ("REST", "NONE", 0.04, 0.03, 10),
        ("EXTENSOR_ACTIVATION", "NONE", 0.05, 0.80, 20), # continuous differential +
        ("FLEXOR_ACTIVATION", "NONE", 0.75, 0.05, 20),   # continuous differential -
        ("REST", "NONE", 0.03, 0.03, 20)
    ]
    
    for gesture, event, flex, ext, count in sequence:
        for i in range(count):
            pkt = {
                "schema_version": 2,
                "source": "synthetic_emg",
                "timestamp_unix": time.time(),
                "sample_rate_hz": 1000,
                "channels": {
                    "forearm_flexor": {"raw": flex, "filtered": flex, "rectified": flex, "envelope": flex, "rms": flex, "mav": flex, "activation": flex},
                    "forearm_extensor": {"raw": ext, "filtered": ext, "rectified": ext, "envelope": ext, "rms": ext, "mav": ext, "activation": ext}
                },
                "gesture": {
                    "current": gesture,
                    "event": event if i == 0 else "NONE",
                    "confidence": 0.95,
                    "duration_ms": 150.0,
                    "future_command": "NONE"
                },
                "scenario": gesture,
                "signal_valid": True
            }
            data = json.dumps(pkt).encode("utf-8")
            sock.sendto(data, ("127.0.0.1", 5006))
            time.sleep(0.05)
            
    sock.close()
    print("[EMG Live Stream] Completed.")

if __name__ == "__main__":
    t1 = threading.Thread(target=stream_eeg)
    t2 = threading.Thread(target=stream_emg)
    
    t1.start()
    t2.start()
    
    t1.join()
    t2.join()
    print("[SUCCESS] Simultaneous dual-stream transmission complete.")

