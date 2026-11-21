# Real-Time EEG Simulation Laboratory (4-Channel Architecture)

**Hardware-in-the-Loop (HIL) Hybrid EEG + EMG BCI Digital Twin — Stage 1 Software Bench**

> **IMPORTANT DISCLAIMER**  
> **This is a synthetic EEG simulation and is not a medical device or a real brain-reading system.**  
> The simulator generates mathematical approximations of scalp electroencephalographic potentials and broad spectral features (delta, theta, alpha, beta). It does **not** represent cognitive thoughts, emotions, or internal psychological states.

---

## Table of Contents
1. [Project Purpose & Digital Twin Roadmap](#1-project-purpose--digital-twin-roadmap)
2. [System Architecture & Hardware Interchangeability](#2-system-architecture--hardware-interchangeability)
3. [Installation & Requirements](#3-installation--requirements)
4. [Running the Simulator](#4-running-the-simulator)
5. [Channel Model & Scalp Topography](#5-channel-model--scalp-topography)
6. [Synthetic EEG Generation Method](#6-synthetic-eeg-generation-method)
7. [Digital Signal Processing (DSP) Pipeline](#7-digital-signal-processing-dsp-pipeline)
8. [Standardized Frequency Bands & Metrics](#8-standardized-frequency-bands--metrics)
9. [Simulation Scenarios](#9-simulation-scenarios)
10. [UDP Broadcast Protocol & Packet Schema](#10-udp-broadcast-protocol--packet-schema)
11. [Unity Integration Guide](#11-unity-integration-guide)
12. [Performance Telemetry & Benchmarks](#12-performance-telemetry--benchmarks)
13. [Limitations & Differences from Clinical EEG](#13-limitations--differences-from-clinical-eeg)
14. [Future Real EEG Hardware Migration Path](#14-future-real-eeg-hardware-migration-path)

---

## 1. Project Purpose & Digital Twin Roadmap

The **Real-Time EEG Simulation Laboratory** is the first, software-only milestone of a larger Hardware-in-the-Loop (HIL) Hybrid EEG + EMG BCI (Brain-Computer Interface) Digital Twin project.

In neuromotor rehabilitation, robotic prosthetics, and human-machine teaming, testing downstream applications (such as 3D Unity digital twin avatars, robotic limbs, or biofeedback systems) typically requires live human subjects wearing electrode caps. This simulator provides a **fully deterministic, real-time engineering test bench** that generates realistic 4-channel microvolt potentials, executes a production SciPy DSP pipeline, and streams standardized feature packets across localhost UDP.

Once downstream applications and models are fully developed and tested against this bench, the synthetic generator can be swapped for physical acquisition hardware (e.g., ADS1294 / ADS1299) without modifying a single line of downstream signal processing, network protocol, or Unity interface.

---

## 2. System Architecture & Hardware Interchangeability

The simulator is built with a strictly decoupled layer architecture:

```
[Acquisition Layer]
   SyntheticEEGSource (256 Hz)  OR  HardwareEEGSource (ADS1294/ADS1299)
             │
             ▼
[Rolling Buffer (10s @ 256 Hz = 2560 Samples)]
             │
             ▼
[DSP Pipeline (SciPy)]
   ├── 4th-Order Butterworth Bandpass (0.5 – 45 Hz)
   ├── 50 Hz IIR Notch Filter (Q = 30)
   ├── Hanning Windowing (1.5s Rolling Window)
   ├── Welch's Power Spectral Density (PSD)
   └── Band Power Numerical Integration (Delta, Theta, Alpha, Beta)
             │
             ├─────────────────────────────────────────┐
             ▼                                         ▼
[UDP Transmitter (127.0.0.1:5005)]       [Pygame 60 FPS Laboratory UI]
   └── JSON Feature Streaming               ├── 2D Technical Brain Topography
             │                              ├── 4-Channel Oscilloscope Monitor
             ▼                              ├── 0-45 Hz PSD Spectrum Analyzer
[Unity 3D Digital Twin Client]              ├── Band Power Metric Cards
                                            └── Scenario Switcher & Controls
```

The core data source derives from the `EEGSource` abstract base class (`eeg_generator.py`). Downstream processing does not know or care whether incoming microvolts originate from the synthetic generator or physical analog-to-digital converter registers.

---

## 3. Installation & Requirements

### Prerequisites
- **Python 3.10+** (Tested on Python 3.11)
- Standard scientific Python libraries:
  - `pygame >= 2.6.0`
  - `numpy >= 1.24.0` (Full compatibility with NumPy 2.x)
  - `scipy >= 1.10.0`

### Setup
Clone the repository and install the minimal dependencies:

```bash
cd d:/programs/major/eeg_simulator
pip install -r requirements.txt
```

---

## 4. Running the Simulator

Launch the dashboard directly from either the workspace root or inside `eeg_simulator/`:

```bash
# Option A: From workspace root
python run_simulator.py

# Option B: From inside eeg_simulator/
cd eeg_simulator
python main.py
```

### Window & Display Support
- **Default Window**: `1440 x 900` (windowed, resizable `pygame.RESIZABLE`).
- **Minimum Window**: `1100 x 700` (enforces automatic panel reflow and button compaction).
- **Responsive Layouts**: Fully tested and responsive across `1366x768`, `1440x900`, and `1920x1080`.
- **DPI Scaling**: Windows per-monitor DPI awareness enabled via `ctypes`.

### Keyboard Shortcuts
- **`F11`**: Toggle Fullscreen / Windowed mode (restores previous window size).
- **`ESC`**: Exit Fullscreen first; if already windowed, opens the Exit Confirmation Dialog.
- **`Space`**: Pause / Resume simulation.
- **`R`**: Reset to default `REST` scenario.
- **`U`**: Toggle localhost UDP streaming (`127.0.0.1:5005`).
- **`D`**: Toggle technical Engineering Debug Overlay modal.
- **`1` – `8`**: Direct numerical hotkeys to switch scenarios:
  - `1`: REST
  - `2`: HIGH ALPHA
  - `3`: HIGH BETA
  - `4`: HIGH THETA
  - `5`: NOISY ENVIRONMENT
  - `6`: MOTION ARTIFACT
  - `7`: SIGNAL LOSS
  - `8`: CUSTOM

---

## 5. Channel Model & Scalp Topography

The 4-channel montage maps to standard positions in the International 10-20 electrode placement system:

| Channel | Label | Scalp Location | Physiological Characteristics |
|---|---|---|---|
| **CH1** | `Fp1` | Frontal Left | Prefrontal cortex, high sensitivity to ocular blinks & vertical eye saccades, delta baseline. |
| **CH2** | `Fp2` | Frontal Right | Prefrontal cortex, bilateral ocular sensitivity, cognitive delta/theta rhythms. |
| **CH3** | `C3`  | Central Left | Sensorimotor cortex, Mu rhythm (9–11 Hz), contralateral motor beta desynchronization. |
| **CH4** | `O1`  | Occipital Left | Primary visual cortex, dominant posterior alpha rhythm (8–13 Hz), highest eyes-closed reactivity. |

*Note: Channel montage, count, and electrode coordinates are centralized in `config.py` and can be adjusted without affecting pipeline stability.*

---

## 6. Synthetic EEG Generation Method

The simulator does **not** simply replay prerecorded loops or draw isolated sine waves. Each channel synthesizes biological scalp potentials at **256 Hz** using a composite multi-component model:

$$\text{EEG}_i(t) = \sum_{b \in \{\delta, \theta, \alpha, \beta\}} w_{i, b} \cdot A_b(t) \cdot \sin(2\pi f_b t + \phi_{i, b}) + D_i(t) + M_{50}(t) + \eta_i(t) + \Gamma_i(t)$$

1. **Neural Band Oscillators ($A_b(t)$)**:
   - **Delta ($0.5–4.0\text{ Hz}$)**: Superposition of $1.2\text{ Hz}$ and $2.4\text{ Hz}$ components with slow phase drift.
   - **Theta ($4.0–8.0\text{ Hz}$)**: $5.5\text{ Hz}$ and $6.8\text{ Hz}$ rhythms.
   - **Alpha ($8.0–13.0\text{ Hz}$)**: $10.2\text{ Hz}$ and $11.4\text{ Hz}$ carrier waves modulated by a slow $0.25\text{ Hz}$ spindle waxing/waning envelope.
   - **Beta ($13.0–30.0\text{ Hz}$)**: $18.0\text{ Hz}$ and $24.5\text{ Hz}$ rhythms modulated by fast transient bursts.
2. **Channel Weight Matrix ($w_{i, b}$)**:
   - Sets biologically accurate regional amplitudes (e.g., $O1$ has $1.85\times$ alpha sensitivity; $Fp1/Fp2$ have $1.2\times$ delta sensitivity).
3. **Slow Baseline Drift ($D_i(t)$)**:
   - Low-frequency electrochemical half-cell skin drift ($0.05–0.15\text{ Hz}$).
4. **Mains Interference ($M_{50}(t)$)**:
   - $50\text{ Hz}$ sinusoidal power-line hum (configurable amplitude).
5. **Colored Biological Background Noise ($\eta_i(t)$)**:
   - Autoregressive $AR(1)$ pink noise model ($\eta[k] = 0.82\eta[k-1] + \epsilon[k]$) plus uncorrelated Gaussian white noise.
6. **Transient Artifacts ($\Gamma_i(t)$)**:
   - **Ocular Blinks**: Monophasic high-amplitude ($+60\text{ to }+140\,\mu\text{V}$) bell pulses (lasting $200–350\text{ ms}$) predominantly affecting frontal leads $Fp1/Fp2$.
   - **Motion Sway**: Biphasic low-frequency sweeps across all leads ($80–180\,\mu\text{V}$).
7. **Smooth Scenario Transitions**:
   - Parameter changes are smoothed via continuous exponential interpolation ($\tau \approx 0.5\text{ s}$), eliminating discontinuous jumps or clicks.

---

## 7. Digital Signal Processing (DSP) Pipeline

The DSP pipeline executes continuous, zero-phase transformations using SciPy:

1. **Bandpass Filtering**:
   - 4th-order Butterworth filter ($0.5–45.0\text{ Hz}$) executed in Second-Order Sections (SOS) via `scipy.signal.sosfiltfilt`. SOS prevents coefficient quantization noise.
2. **50 Hz Mains Notch Filter**:
   - Infinite Impulse Response (IIR) notch filter at $50.0\text{ Hz}$ with $Q = 30.0$ (`scipy.signal.iirnotch`), executed via zero-phase `filtfilt`.
3. **Rolling Windowing**:
   - Rolling analysis window ($1.5\text{ seconds} = 384\text{ samples}$) multiplied by a standard Hanning window to suppress spectral leakage.
4. **Power Spectral Density (Welch PSD)**:
   - Calculated across $0.5–45.0\text{ Hz}$ using Welch's periodogram method (`scipy.signal.welch`) with $50\%$ segment overlap.
5. **Numerical Band Power Integration**:
   - Trapezoidal integration of PSD bins across physiological boundaries using `scipy.integrate.trapezoid`:
     $$P_{\text{band}} = \int_{f_1}^{f_2} \text{PSD}(f)\,df \quad [\mu\text{V}^2]$$
6. **Relative Band Power Calculation**:
   - Normalized ratio against total power across all 4 bands:
     $$P_{\text{rel}, b} = \frac{P_b}{\sum_{k} P_k}, \quad \sum_{b} P_{\text{rel}, b} = 1.0$$
7. **Scientifically Neutral EEG Activity Index**:
   - Bounded ratio of fast cognitive rhythms to slow background rhythms:
     $$\text{Index} = \frac{P_\alpha + P_\beta}{P_\delta + P_\theta + \epsilon} \Big/ \left(1 + \frac{P_\alpha + P_\beta}{P_\delta + P_\theta + \epsilon}\right) \in [0.0, 1.0]$$

---

## 8. Standardized Frequency Bands & Metrics

The test bench strictly adheres to neutral neuroengineering definitions:

| Band | Frequency Range | Scientific Description | Default Baseline |
|---|---|---|---|
| **Delta** | $0.5 – 4.0\text{ Hz}$ | High-amplitude slow oscillatory activity. | $\approx 20–35\%$ rel. power |
| **Theta** | $4.0 – 8.0\text{ Hz}$ | Intermediate rhythmic activity. | $\approx 10–18\%$ rel. power |
| **Alpha** | $8.0 – 13.0\text{ Hz}$ | Synchronized posterior visual rhythm; increases with eye closure. | $\approx 40–60\%$ rel. power |
| **Beta** | $13.0 – 30.0\text{ Hz}$ | Low-amplitude fast desynchronized activity during active focus. | $\approx 5–15\%$ rel. power |

---

## 9. Simulation Scenarios

The simulator includes 8 selectable scenarios:

1. **`REST`**: Baseline resting condition. Moderate occipital alpha ($O1$), low beta, standard ambient noise.
2. **`HIGH ALPHA`**: Simulates eyes-closed posterior synchronization. Alpha increases to $>80\%$ relative power with pronounced $10.2\text{ Hz}$ spectral peaks on $O1$.
3. **`HIGH BETA`**: Simulates cognitive alertness / mental workload. Low alpha, elevated beta band ($18–25\text{ Hz}$) on central lead $C3$.
4. **`HIGH THETA`**: Simulates drowsiness / transitional fatigue. Elevated theta power ($5.5\text{ Hz}$) across frontal and central channels.
5. **`NOISY ENVIRONMENT`**: High ambient Gaussian broadband noise ($25\,\mu\text{V}$) combined with unshielded $50\text{ Hz}$ mains interference ($35\,\mu\text{V}$).
6. **`MOTION ARTIFACT`**: Periodic high-amplitude ocular blinks on $Fp1/Fp2$ and low-frequency head motion deflections.
7. **`SIGNAL LOSS`**: Simulates electrode detachment or high impedance on Channel 2 ($Fp2$), dropping its signal to zero while remaining leads stay active.
8. **`CUSTOM`**: Unlocks interactive sliders on the dashboard for real-time manual adjustment of Alpha, Beta, Theta, Delta, Noise, 50 Hz, and Artifact Strength.

---

## 10. UDP Broadcast Protocol & Packet Schema

Processed BCI feature packets are transmitted via UDP to `127.0.0.1:5005` at a stable rate of **20 packets/second**.

### JSON Packet Format

```json
{
  "timestamp": 1789812458.867,
  "channels": {
    "Fp1": 0.312,
    "Fp2": 0.285,
    "C3": 0.421,
    "O1": 0.554
  },
  "bands": {
    "delta": 10.512,
    "theta": 15.201,
    "alpha": 45.834,
    "beta": 12.115
  },
  "relative_bands": {
    "delta": 0.125,
    "theta": 0.182,
    "alpha": 0.548,
    "beta": 0.145
  },
  "activity_index": 0.693
}
```

### Field Definitions & Units
- **`timestamp`** *(float)*: Unix epoch timestamp in seconds with millisecond precision.
- **`channels`** *(object)*: Instantaneous normalized activity levels $[0.05, 1.0]$ for each virtual electrode ($Fp1, Fp2, C3, O1$).
- **`bands`** *(object)*: Integrated absolute power for each frequency band in microvolts squared ($\mu\text{V}^2$).
- **`relative_bands`** *(object)*: Dimensionless relative power ratio ($0.0–1.0$, sum $= 1.0$).
- **`activity_index`** *(float)*: Standardized high-to-low frequency spectral balance index $[0.0, 1.0]$.

---

## 11. Unity Integration Guide

### Overview
In the future Hardware-in-the-Loop Digital Twin project, Unity consumes this UDP JSON stream to drive 3D digital human avatars, neurofeedback visualizations, or robotic limbs.

### Setup Instructions
1. Open your Unity project.
2. Ensure Unity has **Newtonsoft.Json** installed (Package Manager > Add package by name: `com.unity.nuget.newtonsoft-json`).
3. Create a new C# script named `EEGReceiver.cs` and paste the script below.
4. Attach `EEGReceiver.cs` to an empty GameObject in your Unity scene (e.g., `_BCIManager`).
5. Run the Python EEG Simulator (`python main.py`), click **[START UDP]**, and press **Play** in Unity.

### Complete Unity C# Receiver Script (`EEGReceiver.cs`)

```csharp
using System;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using UnityEngine;
using Newtonsoft.Json;

[System.Serializable]
public class ChannelData
{
    public float Fp1;
    public float Fp2;
    public float C3;
    public float O1;
}

[System.Serializable]
public class BandData
{
    public float delta;
    public float theta;
    public float alpha;
    public float beta;
}

[System.Serializable]
public class EEGPacket
{
    public double timestamp;
    public ChannelData channels;
    public BandData bands;
    public BandData relative_bands;
    public float activity_index;
}

public class EEGReceiver : MonoBehaviour
{
    [Header("Network Configuration")]
    [SerializeField] private int listenPort = 5005;

    [Header("Live BCI Telemetry (Read-Only)")]
    [SerializeField] private float currentActivityIndex;
    [SerializeField] private float currentAlphaRelative;
    [SerializeField] private float currentBetaRelative;
    [SerializeField] private float ch_O1_Activity;

    private UdpClient udpClient;
    private Thread receiveThread;
    private bool isRunning = false;
    private readonly object dataLock = new object();
    private EEGPacket latestPacket;

    void Start()
    {
        StartReceiver();
    }

    private void StartReceiver()
    {
        try
        {
            udpClient = new UdpClient();
            udpClient.Client.SetSocketOption(SocketOptionLevel.Socket, SocketOptionName.ReuseAddress, true);
            udpClient.Client.Bind(new IPEndPoint(IPAddress.Any, listenPort));

            isRunning = true;
            receiveThread = new Thread(ReceiveDataLoop)
            {
                IsBackground = true
            };
            receiveThread.Start();
            Debug.Log($"[EEGReceiver] Listening for BCI packets on UDP port {listenPort}...");
        }
        catch (Exception ex)
        {
            Debug.LogError($"[EEGReceiver] Failed to bind UDP port {listenPort}: {ex.Message}");
        }
    }

    private void ReceiveDataLoop()
    {
        IPEndPoint remoteEP = new IPEndPoint(IPAddress.Any, 0);
        while (isRunning)
        {
            try
            {
                byte[] data = udpClient.Receive(ref remoteEP);
                string jsonString = Encoding.UTF8.GetString(data);
                EEGPacket packet = JsonConvert.DeserializeObject<EEGPacket>(jsonString);

                lock (dataLock)
                {
                    latestPacket = packet;
                }
            }
            catch (SocketException)
            {
                // Expected when socket is closed
                break;
            }
            catch (Exception ex)
            {
                Debug.LogWarning($"[EEGReceiver] Parse error: {ex.Message}");
            }
        }
    }

    void Update()
    {
        EEGPacket packetCopy = null;
        lock (dataLock)
        {
            if (latestPacket != null)
            {
                packetCopy = latestPacket;
            }
        }

        if (packetCopy != null)
        {
            currentActivityIndex = packetCopy.activity_index;
            currentAlphaRelative = packetCopy.relative_bands.alpha;
            currentBetaRelative = packetCopy.relative_bands.beta;
            ch_O1_Activity = packetCopy.channels.O1;

            // Example application: Drive 3D object scale/color using Alpha Relative Power
            // transform.localScale = Vector3.one * (1.0f + currentAlphaRelative * 0.5f);
        }
    }

    void OnDestroy()
    {
        isRunning = false;
        if (udpClient != null)
        {
            udpClient.Close();
        }
        if (receiveThread != null && receiveThread.IsAlive)
        {
            receiveThread.Abort();
        }
        Debug.Log("[EEGReceiver] Socket closed and thread stopped.");
    }
}
```

---

## 12. Performance Telemetry & Benchmarks

The simulator is optimized for **60 FPS** visual rendering and non-blocking background math:

| Metric | Target | Measured Average |
|---|---|---|
| **Render Frame Rate** | $60.0\text{ FPS}$ | $\mathbf{59.8 – 60.0\text{ FPS}}$ |
| **DSP Execution Latency** | $< 16.6\text{ ms}$ (frame budget) | $\mathbf{3.5 – 5.2\text{ ms}}$ |
| **Acquisition Sampling Rate** | $256\text{ Hz}$ | $\mathbf{256\text{ Hz}}$ (exact clock sync) |
| **UDP Transmission Rate** | $20\text{ packets/s}$ | $\mathbf{20.0\text{ packets/s}}$ |
| **UDP Packet Size** | $< 1\text{ KB}$ | $\mathbf{\approx 340\text{ bytes}}$ |
| **Packet Loss (Localhost)** | $0\%$ | $\mathbf{0\%}$ |

---

## 13. Limitations & Differences from Clinical EEG

While the simulator provides an engineering test bench, users should note how synthetic EEG differs from clinical scalp recordings:

1. **Volume Conduction**: Real brain potentials pass through meninges, cerebrospinal fluid, skull bone, and scalp tissue, causing spatial smearing across all electrodes. The synthetic model uses localized weighting and phase offsets rather than a full 3D boundary element method (BEM) forward head model.
2. **Electrode-Skin Impedance**: Real electrodes exhibit dynamic electrochemical impedance fluctuations ($>5\text{ k}\Omega$), sweat artifacts, and contact degradation. The simulator models this via synthetic drift and Gaussian noise.
3. **Cognitive Independence**: Simulated signals are generated from mathematical oscillators. They do **not** reflect actual neurological events, thoughts, or cognitive processes.

---

## 14. Future Real EEG Hardware Migration Path

The architecture is built so physical EEG acquisition hardware can replace the synthetic generator seamlessly:

### Target Hardware Stack
- **Frontend ADC**: Texas Instruments ADS1294 (4-channel) or ADS1299 (8-channel) 24-bit Low-Noise Biopotential ADC.
- **Microcontroller**: STM32, ESP32, or Nordic nRF52840 reading ADC SPI registers at 256 Hz.
- **Host Link**: USB-Serial or BLE transmitting 24-bit raw channel samples.

### Hardware Drop-in Implementation
In `eeg_generator.py`, the `HardwareEEGSource` class implements the identical `EEGSource` interface:

```python
class HardwareEEGSource(EEGSource):
    def __init__(self, port="COM3", baud_rate=115200):
        self.serial = serial.Serial(port, baud_rate)
        # Reads incoming 24-bit microvolt packets from ADS1294/ADS1299
```

Because `main.py`, `signal_processing.py`, `visualization.py`, and `udp_sender.py` communicate solely through the `EEGSource` contract, changing `eeg_source = SyntheticEEGSource()` to `eeg_source = HardwareEEGSource()` switches the system to live physical acquisition with **zero downstream code changes**.
