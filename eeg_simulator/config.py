"""
Centralized Configuration for the Real-Time EEG Simulation Laboratory.
Scientific laboratory test bench configuration for 4-channel HIL BCI Digital Twin.
Black & Orange Glassmorphic Neural Studio Design System — Inspired by NeuroFlow & BrainMed+.
"""

from typing import Dict, List, Tuple

# ==============================================================================
# 1. WINDOW & DESKTOP DISPLAY SPECIFICATIONS
# ==============================================================================
WINDOW_TITLE: str = "Hybrid EEG Simulation Laboratory | 4-Channel BCI"

# Default windowed resolution (fits comfortably on laptops and scaled desktops)
SCREEN_WIDTH: int = 1440
SCREEN_HEIGHT: int = 900

# Minimum window bounds to prevent panel disappearance
MIN_WINDOW_WIDTH: int = 1100
MIN_WINDOW_HEIGHT: int = 700

# Responsive layout breakpoint
LAYOUT_BREAKPOINT_COMPACT: int = 1350

TARGET_FPS: int = 60

# ==============================================================================
# 2. ACQUISITION & CHANNEL SPECIFICATIONS
# ==============================================================================
SAMPLE_RATE_HZ: int = 256
SAMPLE_PERIOD_SEC: float = 1.0 / SAMPLE_RATE_HZ

# 4-Channel Architecture
NUM_CHANNELS: int = 4
CHANNEL_NAMES: List[str] = ["Fp1", "Fp2", "C3", "O1"]
CHANNEL_LABELS: List[str] = ["CH1: Fp1", "CH2: Fp2", "CH3: C3", "CH4: O1"]

CHANNEL_DESCRIPTIONS: Dict[str, str] = {
    "Fp1": "Frontal Left (Prefrontal / Ocular Sensitivity)",
    "Fp2": "Frontal Right (Prefrontal / Bilateral Symmetry)",
    "C3":  "Central Left (Sensorimotor Cortex / SMR)",
    "O1":  "Occipital Left (Visual Cortex / Posterior Alpha)",
}

# Buffer & Window Configurations
BUFFER_DURATION_SEC: float = 10.0
BUFFER_SIZE_SAMPLES: int = int(BUFFER_DURATION_SEC * SAMPLE_RATE_HZ)  # 2560 samples

DISPLAY_WINDOW_SEC: float = 5.0
DISPLAY_SAMPLES: int = int(DISPLAY_WINDOW_SEC * SAMPLE_RATE_HZ)       # 1280 samples

ANALYSIS_WINDOW_SEC: float = 1.5
ANALYSIS_WINDOW_SAMPLES: int = int(ANALYSIS_WINDOW_SEC * SAMPLE_RATE_HZ) # 384 samples

# ==============================================================================
# 3. FREQUENCY BANDS & DIGITAL SIGNAL PROCESSING (DSP)
# ==============================================================================
# Scientifically standardized EEG frequency band limits (Hz)
BANDS: Dict[str, Tuple[float, float]] = {
    "delta": (0.5, 4.0),
    "theta": (4.0, 8.0),
    "alpha": (8.0, 13.0),
    "beta":  (13.0, 30.0),
}

# Bandpass filter settings
FILTER_LOWCUT_HZ: float = 0.5
FILTER_HIGHCUT_HZ: float = 45.0
FILTER_ORDER: int = 4

# 50 Hz Mains notch filter settings
NOTCH_FREQ_HZ: float = 50.0
NOTCH_QUALITY_FACTOR: float = 30.0

# PSD Frequency Spectrum Settings
PSD_FMAX_HZ: float = 45.0
PSD_NPERSEG: int = ANALYSIS_WINDOW_SAMPLES

# Microvolt voltage scaling & oscilloscope bounds (µV)
VOLTAGE_SCALE_UV: float = 50.0  # nominal ±50 µV full scale per channel strip

# ==============================================================================
# 4. UDP STREAMING (UNITY DIGITAL TWIN INTERFACE)
# ==============================================================================
UDP_HOST: str = "127.0.0.1"
UDP_PORT: int = 5005
UDP_TRANSMIT_RATE_HZ: int = 20  # 20 packets/sec for smooth network consumption
SERVICE_CONTROL_PORT: int = 5015  # Localhost TCP: single-instance guard + STATUS/UDP_ON/UDP_OFF/STOP control
RENDER_FPS_DEFAULT: int = 60     # Dashboard render cap; acquisition/DSP/UDP run on their own thread

# ==============================================================================
# 5. USER INTERFACE & RENDERING THEME (TRUE BLACK & ORANGE GLASSMORPHISM)
# ==============================================================================
# 12-Tone Master Palette Tokens
COLOR_NEAR_BLACK = (8, 9, 13)            # #08090D Near-black base
COLOR_CHARCOAL = (16, 19, 26)            # #10131A Charcoal
COLOR_ESPRESSO = (26, 8, 7)              # #1A0807 Espresso
COLOR_DEEP_BROWN = (50, 17, 11)          # #32110B Deep brown
COLOR_BURNT_BROWN = (85, 32, 20)         # #552014 Burnt brown
COLOR_TERRACOTTA = (135, 52, 24)         # #873418 Terracotta
COLOR_BURNT_ORANGE = (195, 74, 32)       # #C34A20 Burnt orange
COLOR_PRIMARY_ACCENT = (241, 90, 42)     # #F15A2A Primary orange accent
COLOR_LUMINOUS_ORANGE = (255, 128, 61)   # #FF803D Luminous orange
COLOR_AMBER_HIGHLIGHT = (255, 180, 111)  # #FFB46F Warm amber
COLOR_WARM_PALE = (255, 209, 168)        # #FFD1A8 Peach highlight
COLOR_PRIMARY_TEXT = (255, 240, 227)     # #FFF0E3 Primary text

# Backward-compatible palette aliases
COLOR_DEEP_BG = COLOR_NEAR_BLACK
COLOR_TERRACOTTA_DARK = COLOR_BURNT_BROWN
COLOR_BURNT_SIENNA = COLOR_TERRACOTTA
COLOR_WARM_ORANGE = COLOR_BURNT_ORANGE
COLOR_BG_SEC = COLOR_CHARCOAL
COLOR_BG = COLOR_NEAR_BLACK
COLOR_PANEL_BG = (18, 20, 28)           # Dark charcoal-glass surface
COLOR_PANEL_ALT = (28, 26, 32)          # Card hover / active glass fill
COLOR_PANEL_BORDER = (75, 34, 24)       # Subtle warm terracotta glass border
COLOR_PANEL_BORDER_GLOW = (241, 90, 42) # Active glowing border
COLOR_PANEL_HEADER = (14, 15, 22)       # Glass panel header
COLOR_SECONDARY_ACCENT = COLOR_AMBER_HIGHLIGHT
COLOR_SECONDARY_TEXT = COLOR_WARM_PALE
COLOR_TEXT_PRIMARY = COLOR_PRIMARY_TEXT
COLOR_TEXT_SECONDARY = COLOR_SECONDARY_TEXT
COLOR_TEXT_MUTED = (160, 120, 105)
COLOR_GRID_LINE = (30, 32, 42)

# Signal & Accent Colors
COLOR_CYAN = COLOR_PRIMARY_ACCENT       # Primary accent → terracotta-orange
COLOR_BLUE = COLOR_AMBER_HIGHLIGHT      # Secondary accent → warm amber
COLOR_EMERALD = (16, 185, 129)          # Semantic green: Healthy / Online / UDP Active
COLOR_AMBER = (245, 158, 11)            # Semantic amber: Warning / Paused
COLOR_PURPLE = COLOR_WARM_PALE          # Pale highlight
COLOR_ROSE = (244, 63, 94)              # Semantic rose: Alert / Signal Loss

# Distinct Channel Trace Colors (Warm coordinated palette)
CHANNEL_COLORS: List[Tuple[int, int, int]] = [
    (255, 180, 111),  # CH1 (Fp1): Amber Highlight #FFB46F
    (255, 128, 61),   # CH2 (Fp2): Luminous Orange #FF803D
    (241, 90, 42),    # CH3 (C3):  Primary Orange Accent #F15A2A
    (225, 125, 140),  # CH4 (O1):  Dusty Rose / Coral
]

# Band Colors for Spectrum & Cards
BAND_COLORS: Dict[str, Tuple[int, int, int]] = {
    "delta": (205, 95, 115),   # Rose / Deep Amber (0.5–4 Hz)
    "theta": (225, 115, 55),   # Burnt Sienna / Warm Bronze (4–8 Hz)
    "alpha": (241, 90, 42),    # Primary Terracotta Orange (8–13 Hz)
    "beta":  (255, 180, 80),   # Luminous Golden Amber (13–30 Hz)
}

# Scalp 10-20 Normalized Coordinate Anchors on 2D Head Map
ELECTRODE_POSITIONS: Dict[str, Tuple[float, float]] = {
    "Fp1": (0.34, 0.24),  # Frontal pole left
    "Fp2": (0.66, 0.24),  # Frontal pole right
    "C3":  (0.32, 0.50),  # Central left / motor strip
    "O1":  (0.36, 0.78),  # Occipital left / visual cortex
}

# Disclaimer & Label Notices
DISCLAIMER_TEXT = "SYNTHETIC EEG SIMULATION - NOT A MEDICAL DEVICE - NO COGNITIVE MIND READING"
VIS_LEGEND_TEXT = "Visualization = simulated EEG channel activity (not anatomical neurons)"
