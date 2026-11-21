# Hybrid EEG + EMG Digital Twin Laboratory

Hardware-in-the-Loop (HIL) Hybrid EEG + EMG BCI Digital Twin — Multi-Modal Neural & Muscular Simulation Bench.
Final-Year B.Tech Computer Science Engineering Major Project.

---

### Module Laboratories

1. **EEG Simulation Laboratory (Stage 1)**
   - 4-Channel Synthetic Electroencephalogram (256 Hz)
   - Real-time SciPy DSP (Butterworth bandpass, 50 Hz notch, Welch PSD, standardized frequency bands)
   - 2D side-profile brain activity visualizer & responsive Pygame test bench
   - UDP Output: `127.0.0.1:5005`
   - Detailed Documentation: [eeg_simulator/README.md](file:///d:/programs/major/eeg_simulator/README.md)

2. **EMG Simulation Laboratory (Stage 2)**
   - 2-Channel Synthetic Surface Electromyogram (1000 Hz)
   - Forearm Flexor (CH1) and Forearm Extensor (CH2)
   - Physiological motor unit recruitment, rate coding, fatigue spectral shift, full-wave rectification, and linear envelope smoothing
   - 2D vector forearm muscle activity visualizer & 12 interactive scenarios
   - UDP Output: `127.0.0.1:5006`
   - Detailed Documentation: [emg_simulator/README.md](file:///d:/programs/major/emg_simulator/README.md)

---

### Quickstart

#### Launch EMG Simulation Laboratory (Phase 2):
```bash
python run_emg_simulator.py
```
Or from inside the module:
```bash
cd emg_simulator
python main.py
```

#### Launch EEG Simulation Laboratory (Phase 1):
```bash
python run_simulator.py
```
Or from inside the module:
```bash
cd eeg_simulator
python main.py
```

#### Run Automated Test Suites:
```bash
# Run EMG Simulation Laboratory Tests (20/20 Passing)
python -m unittest discover -s emg_simulator/tests -p "test_*.py" -v

# Run EEG Simulation Laboratory Tests
python eeg_simulator/test_final_polish.py
```
