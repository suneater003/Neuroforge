@echo off
REM Start EEG + EMG simulator services (headless). Add --visible for diagnostic dashboards.
python "%~dp0bci_services.py" start all %*
