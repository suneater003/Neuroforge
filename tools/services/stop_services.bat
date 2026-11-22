@echo off
REM Gracefully stop EEG + EMG simulator services via their control ports.
python "%~dp0bci_services.py" stop all
