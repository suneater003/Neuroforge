import numpy as np
from eeg_generator import SyntheticEEGSource
from signal_processing import SignalProcessingPipeline

def main():
    src = SyntheticEEGSource()
    src.start()
    src.update(1.5)

    dsp = SignalProcessingPipeline()
    raw = src.get_buffer()
    filtered, metrics = dsp.process(raw)

    print("Filtered buffer shape:", filtered.shape)
    print("DSP Latency:", f"{metrics['latency_ms']:.2f} ms")
    print("Band powers:", {k: f"{v:.2f}" for k, v in metrics['band_powers'].items()})
    print("Relative powers:", {k: f"{v:.3f}" for k, v in metrics['relative_powers'].items()})
    rel_sum = sum(metrics['relative_powers'].values())
    print("Sum of relative powers:", f"{rel_sum:.4f}")
    assert abs(rel_sum - 1.0) < 1e-4, f"Relative sum is not 1.0: {rel_sum}"
    print("Activity Index:", f"{metrics['activity_index']:.2f}")
    print("Channel activities:", metrics['channel_activities'])
    print("Signal Processing tests PASSED!")

if __name__ == "__main__":
    main()
