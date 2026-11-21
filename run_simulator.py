"""
Convenience Root Launcher for the Real-Time EEG Simulation Laboratory.
Allows running the laboratory test bench directly from the workspace root:
    python run_simulator.py
"""

import os
import sys

# Add eeg_simulator directory to python path
pkg_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eeg_simulator")
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

try:
    from eeg_simulator.main import main
except ImportError:
    from main import main  # type: ignore[import-not-found]

if __name__ == "__main__":
    main()
