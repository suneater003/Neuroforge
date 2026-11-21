"""
Verify UDP Transmission to Unity Studio Ports 5005 (EEG) and 5006 (EMG).
Sends test packets adhering strictly to the schema contracts.
"""

import json
import socket
import time

def test_transmissions():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    
    # 1. EEG Packet
    eeg_payload = {
        "timestamp": time.time(),
        "channels": {
            "Fp1": 0.32,
            "Fp2": 0.41,
            "C3": 0.28,
            "O1": 0.55
        },
        "bands": {
            "delta": 0.12,
            "theta": 0.18,
            "alpha": 0.65,
            "beta": 0.38
        },
        "relative_bands": {
            "delta": 0.12,
            "theta": 0.18,
            "alpha": 0.65,
            "beta": 0.38
        },
        "activity_index": 0.58
    }
    
    # 2. EMG Packet - HAND_CLENCH
    emg_payload_clench = {
        "schema_version": 2,
        "source": "synthetic_emg",
        "timestamp_unix": time.time(),
        "sample_rate_hz": 1000,
        "channels": {
            "forearm_flexor": {
                "raw": 0.45,
                "filtered": 0.42,
                "rectified": 0.42,
                "envelope": 0.65,
                "rms": 0.55,
                "mav": 0.48,
                "activation": 0.72
            },
            "forearm_extensor": {
                "raw": 0.38,
                "filtered": 0.35,
                "rectified": 0.35,
                "envelope": 0.58,
                "rms": 0.49,
                "mav": 0.42,
                "activation": 0.68
            }
        },
        "gesture": {
            "current": "HAND_CLENCH",
            "event": "HAND_CLENCH",
            "confidence": 0.94,
            "duration_ms": 150.0,
            "future_command": "SPAWN_OBJECT"
        },
        "scenario": "HAND_CLENCH",
        "signal_valid": True
    }

    # 3. EMG Packet - REST
    emg_payload_rest = {
        "schema_version": 2,
        "source": "synthetic_emg",
        "timestamp_unix": time.time(),
        "sample_rate_hz": 1000,
        "channels": {
            "forearm_flexor": {"raw": 0.02, "filtered": 0.01, "rectified": 0.01, "envelope": 0.02, "rms": 0.02, "mav": 0.02, "activation": 0.05},
            "forearm_extensor": {"raw": 0.02, "filtered": 0.01, "rectified": 0.01, "envelope": 0.02, "rms": 0.02, "mav": 0.02, "activation": 0.04}
        },
        "gesture": {
            "current": "REST",
            "event": "NONE",
            "confidence": 0.99,
            "duration_ms": 500.0,
            "future_command": "NONE"
        },
        "scenario": "RELAXED",
        "signal_valid": True
    }

    print("[UDP Test] Sending packets to 127.0.0.1:5005 (EEG) and 127.0.0.1:5006 (EMG)...")
    
    # Send bursts of packets
    for i in range(10):
        # EEG
        eeg_bytes = json.dumps(eeg_payload).encode("utf-8")
        sock.sendto(eeg_bytes, ("127.0.0.1", 5005))
        
        # EMG
        payload = emg_payload_clench if i < 5 else emg_payload_rest
        emg_bytes = json.dumps(payload).encode("utf-8")
        sock.sendto(emg_bytes, ("127.0.0.1", 5006))
        
        time.sleep(0.05)

    print("[UDP Test] Successfully transmitted 10 EEG packets and 10 EMG packets.")
    sock.close()

if __name__ == "__main__":
    test_transmissions()

