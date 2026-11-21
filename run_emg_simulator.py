"""
Convenience Root Launcher for the Real-Time EMG Simulation Laboratory.
Allows running the EMG laboratory test bench directly from the workspace root:
    python run_emg_simulator.py
"""

import os
import sys

# Add emg_simulator directory to python search path
pkg_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "emg_simulator")
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

try:
    from emg_simulator.main import main
except ImportError:
    from main import main  # type: ignore[import-not-found]

if __name__ == "__main__":
    main()
