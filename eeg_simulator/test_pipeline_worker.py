"""
EEG pipeline worker / sender scheduling test (function-style, like the other EEG tests).
Run from eeg_simulator/:  python test_pipeline_worker.py
"""
import json
import socket
import threading
import time

from config import SAMPLE_RATE_HZ
from eeg_generator import SyntheticEEGSource
from pipeline_worker import EEGPipelineWorker
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender

TEST_PORT = 5025  # isolated from Unity's 5005


def main():
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    rx.bind(("127.0.0.1", TEST_PORT))
    rx.settimeout(0.2)
    stamps, packets, stop = [], [], threading.Event()

    def drain():
        while not stop.is_set():
            try:
                data, _ = rx.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            stamps.append(time.perf_counter())
            packets.append(json.loads(data))

    th = threading.Thread(target=drain, daemon=True)
    th.start()

    src = SyntheticEEGSource()
    src.start()
    src.update(1.5)
    sender = UDPSender(host="127.0.0.1", port=TEST_PORT)
    assert sender.start()
    worker = EEGPipelineWorker(src, SignalProcessingPipeline(), sender)
    worker.start()
    time.sleep(4.0)
    worker.stop()
    sender.stop()
    src.stop()
    time.sleep(0.3)
    stop.set()
    th.join(1.0)
    rx.close()

    tick_rate = worker.ticks / 4.0
    udp_rate = len(stamps) / 4.0
    sps = worker.samples_generated / 4.0
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    ts = [p["timestamp"] for p in packets]
    print(f"DSP ticks/s: {tick_rate:.2f}  UDP pkt/s: {udp_rate:.2f}  samples/s: {sps:.1f}  "
          f"min gap {min(gaps)*1000:.1f} ms  max gap {max(gaps)*1000:.1f} ms  acquisition gaps {worker.acquisition_gaps}")
    assert 27.0 <= tick_rate <= 31.0, tick_rate
    assert 18.5 <= udp_rate <= 21.0, udp_rate
    assert abs(sps - SAMPLE_RATE_HZ) < 25, sps
    assert min(gaps) > 0.015, "burst detected"
    assert all(b > a for a, b in zip(ts, ts[1:])), "timestamps must be strictly increasing"
    assert set(packets[0]) == {"timestamp", "channels", "bands", "relative_bands", "activity_index"}
    print("EEG pipeline worker scheduling test PASSED!")


if __name__ == "__main__":
    main()
