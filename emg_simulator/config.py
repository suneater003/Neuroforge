"""
Centralized Configuration for the Real-Time EMG Simulation Laboratory.
Scientific laboratory test bench configuration for 2-channel sEMG Digital Twin.
Phase 2 of Hybrid EEG + EMG Digital Twin Architecture.
"""

from typing import Dict, List, Tuple

# ==============================================================================
# 1. WINDOW & DESKTOP DISPLAY SPECIFICATIONS
# ==============================================================================
WINDOW_TITLE: str = "EMG Simulation Laboratory | 2-Channel Synthetic sEMG"

# Default windowed resolution (optimal for desktop and laptop displays)
SCREEN_WIDTH: int = 1440
SCREEN_HEIGHT: int = 900

# Minimum window boundaries to preserve layout integrity
MIN_WINDOW_WIDTH: int = 1100
MIN_WINDOW_HEIGHT: int = 700

# Responsive layout breakpoints
LAYOUT_BREAKPOINT_COMPACT: int = 1320
LAYOUT_BREAKPOINT_NARROW: int = 1180

TARGET_FPS: int = 60

# ==============================================================================
# 2. ACQUISITION & CHANNEL SPECIFICATIONS
# ==============================================================================
SAMPLE_RATE_HZ: int = 1000
SAMPLE_PERIOD_SEC: float = 1.0 / SAMPLE_RATE_HZ

# 2-Channel sEMG Architecture
NUM_CHANNELS: int = 2
CHANNEL_KEYS: List[str] = ["forearm_flexor", "forearm_extensor"]
CHANNEL_NAMES: List[str] = ["CH1: Forearm Flexor", "CH2: Forearm Extensor"]
CHANNEL_SHORT_NAMES: List[str] = ["Flexor", "Extensor"]

CHANNEL_DESCRIPTIONS: Dict[str, str] = {
    "forearm_flexor": "Anterior Forearm (Wrist/Finger Flexion — Antagonist/Agonist)",
    "forearm_extensor": "Posterior Forearm (Wrist/Finger Extension — Antagonist/Agonist)",
}

# Buffer & Window Configurations
BUFFER_DURATION_SEC: float = 5.0
BUFFER_SIZE_SAMPLES: int = int(BUFFER_DURATION_SEC * SAMPLE_RATE_HZ)  # 5000 samples

DISPLAY_WINDOW_SEC: float = 3.0
DISPLAY_SAMPLES: int = int(DISPLAY_WINDOW_SEC * SAMPLE_RATE_HZ)       # 3000 samples

ANALYSIS_WINDOW_SEC: float = 0.5
ANALYSIS_WINDOW_SAMPLES: int = int(ANALYSIS_WINDOW_SEC * SAMPLE_RATE_HZ) # 500 samples

# Feature Extraction Window (RMS / MAV)
FEATURE_WINDOW_SEC: float = 0.150
FEATURE_WINDOW_SAMPLES: int = int(FEATURE_WINDOW_SEC * SAMPLE_RATE_HZ)   # 150 samples

# Envelope Smoothing Cutoff Frequency (Hz)
ENVELOPE_CUTOFF_HZ: float = 6.0
ENVELOPE_FILTER_ORDER: int = 2

# ==============================================================================
# 3. DIGITAL SIGNAL PROCESSING (DSP) SPECIFICATIONS
# ==============================================================================
# Bandpass filter settings (Standard surface EMG educational passband: 20 - 450 Hz)
FILTER_LOWCUT_HZ: float = 20.0
FILTER_HIGHCUT_HZ: float = 450.0
FILTER_ORDER: int = 4

# 50 Hz Power-line Mains notch filter settings
NOTCH_FREQ_HZ: float = 50.0
NOTCH_QUALITY_FACTOR: float = 30.0

# PSD Frequency Spectrum Settings (Welch estimator)
PSD_FMAX_HZ: float = 500.0  # Up to Nyquist at 1000 Hz
PSD_NPERSEG: int = ANALYSIS_WINDOW_SAMPLES

# Microvolt voltage scaling & oscilloscope bounds (µV)
# Nominal full scale: ±250 µV (expands up to ±500 µV during maximal contraction)
DEFAULT_VOLTAGE_SCALE_UV: float = 250.0

# Reference Maximum Level for Normalized Simulated Activation Index (µV RMS)
REFERENCE_MAX_RMS_UV: float = 220.0

# ==============================================================================
# 4. UDP STREAMING (UNITY DIGITAL TWIN INTERFACE)
# ==============================================================================
UDP_HOST: str = "127.0.0.1"
UDP_PORT: int = 5006  # Distinct port from EEG (5005) to avoid port collision
UDP_TRANSMIT_RATE_HZ: int = 20  # 20 packets/sec for smooth network consumption
SERVICE_CONTROL_PORT: int = 5016  # Localhost TCP: single-instance guard + STATUS/UDP_ON/UDP_OFF/STOP control
RENDER_FPS_DEFAULT: int = 60     # Dashboard render cap; acquisition/DSP/UDP run on their own thread

# ==============================================================================
# 5. USER INTERFACE & RENDERING THEME (DARK LABORATORY AESTHETIC)
# ==============================================================================
# Palette - Near-black / charcoal / espresso with restrained emerald accents
COLOR_BG = (7, 9, 10)              # Near-black laboratory canvas
COLOR_PANEL_BG = (16, 20, 20)      # Charcoal glass surface
COLOR_PANEL_ALT = (28, 26, 23)     # Warm charcoal / espresso secondary surface
COLOR_PANEL_BORDER = (48, 70, 61)  # Restrained green-grey edge
COLOR_PANEL_HEADER = (11, 14, 14)  # Header depth layer

# Channel Trace Colors
COLOR_CH1 = (145, 221, 181)        # Mint green Flexor #91DDB5
COLOR_CH2 = (218, 241, 165)        # Yellow-green Extensor #DAF1A5
CHANNEL_COLORS: List[Tuple[int, int, int]] = [COLOR_CH1, COLOR_CH2]

# Envelope Colors
COLOR_CH1_ENV = (41, 168, 122)     # Emerald green Flexor envelope #29A87A
COLOR_CH2_ENV = (142, 182, 155)    # Sage green Extensor envelope #8EB69B
ENVELOPE_COLORS: List[Tuple[int, int, int]] = [COLOR_CH1_ENV, COLOR_CH2_ENV]

# Status & Diagnostic Accents
COLOR_CYAN = (41, 168, 122)        # Primary accent → emerald #29A87A
COLOR_BLUE = (91, 206, 162)        # Secondary accent → light emerald
COLOR_EMERALD = (41, 168, 122)     # Healthy / Active / Online #29A87A
COLOR_AMBER = (245, 158, 11)       # Keep amber: Warning (semantic)
COLOR_PURPLE = (145, 221, 181)     # → mint highlight
COLOR_ROSE = (244, 63, 94)         # Keep red: Alert / Signal Loss (semantic)

# Typography & Grid
COLOR_TEXT_PRIMARY = (231, 247, 212)    # Warm green-white #E7F7D4
COLOR_TEXT_SECONDARY = (142, 182, 155)  # Sage green #8EB69B
COLOR_TEXT_MUTED = (55, 100, 80)        # Dark muted green
COLOR_GRID_LINE = (12, 40, 32)          # Very subtle green grid
COLOR_GRID_SUBTLE = (8, 28, 22)         # Even subtler grid subdivision

# Disclaimers & Regulatory Notices
DISCLAIMER_TEXT = "SYNTHETIC EMG SIMULATION — NOT A MEDICAL DEVICE — NOT A REAL MUSCLE MEASUREMENT"
VIS_LEGEND_TEXT = "Abstract Simulation: Motor unit action potential summation (not anatomical imaging)"
CLASSIFIER_LABEL_TEXT = "Synthetic EMG Gesture Classifier — Inferred from Simulated Muscle Potentials"

# ==============================================================================
# 6. GESTURE CLASSIFIER SPECIFICATIONS & FUTURE UNITY COMMAND MAPPINGS
# ==============================================================================
# Continuous Activation Thresholds with Hysteresis (0.0 to 1.0)
GESTURE_ACTIVATION_ON_THRESH: float = 0.35   # Trigger threshold for active contraction
GESTURE_ACTIVATION_OFF_THRESH: float = 0.20  # Release threshold (hysteresis prevents chatter)
GESTURE_REST_THRESH: float = 0.15            # Both channels must be below this for REST

# Channel isolation ratio: Channel A must exceed Channel B * ratio for isolated gesture
GESTURE_ISOLATION_RATIO: float = 1.6

# Temporal Debounce and Double-Clench Timing (Milliseconds)
MIN_GESTURE_DURATION_MS: float = 100.0        # Sustained duration required to confirm a gesture
GESTURE_COOLDOWN_MS: float = 300.0           # Minimum quiet refractory time between events
DOUBLE_CLENCH_MIN_GAP_MS: float = 60.0       # Minimum release duration required between clenches
DOUBLE_CLENCH_MAX_INTERVAL_MS: float = 700.0  # Maximum allowed window from release to second clench

# Future Unity 3D Musculoskeletal / Digital Twin Command Identifiers
FUTURE_UNITY_COMMANDS: Dict[str, str] = {
    "REST": "NONE",
    "FLEXOR_ACTIVATION": "MOVE_OBJECT_POS",
    "EXTENSOR_ACTIVATION": "MOVE_OBJECT_NEG",
    "HAND_CLENCH": "CREATE_CUBE",
    "DOUBLE_CLENCH": "DELETE_OBJECT",
    "UNKNOWN": "NONE",
}

