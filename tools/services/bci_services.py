"""
Start / stop / status for the EEG and EMG simulator services (outside Unity).

    python tools/services/bci_services.py start   [eeg|emg|all] [--visible]
    python tools/services/bci_services.py stop    [eeg|emg|all]
    python tools/services/bci_services.py status  [eeg|emg|all]

Uses each simulator's localhost control port (EEG 5015, EMG 5016): an already-running
service is detected and never duplicated; stop is a graceful STOP command, so no
process is ever killed blindly (unrelated Python processes are never touched).
Services are started detached without inheriting this console's handles.
"""
import json
import os
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SERVICES = {"eeg": (5015, "eeg_simulator"), "emg": (5016, "emg_simulator")}
LOG_DIR = os.path.join(ROOT, "logs")


def query(port, cmd, timeout=0.8):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout) as c:
            c.sendall((cmd + "\n").encode("ascii"))
            return c.recv(65536).decode("ascii").strip()
    except OSError:
        return None


def status(name):
    port, _ = SERVICES[name]
    r = query(port, "STATUS")
    if r is None:
        print(f"{name.upper()}: stopped")
        return False
    d = json.loads(r)
    print(f"{name.upper()}: running pid={d['pid']} mode={d['mode']} dsp={d['tick_rate_hz']} Hz "
          f"udp={'on' if d['udp_active'] else 'off'} {d['send_rate']} pkt/s sent={d['packets_sent']} errors={d['send_errors']}")
    return True


def start(name, visible):
    port, folder = SERVICES[name]
    if query(port, "STATUS") is not None:
        print(f"{name.upper()}: already running - not starting a duplicate")
        return
    os.makedirs(LOG_DIR, exist_ok=True)
    log = os.path.join(LOG_DIR, f"{name}_service.log")
    args = [sys.executable, "main.py"] + (["--udp"] if visible else ["--headless"]) + ["--log", log]
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(args, cwd=os.path.join(ROOT, folder), creationflags=flags, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        time.sleep(0.25)
        if query(port, "STATUS") is not None:
            print(f"{name.upper()}: started ({'visible' if visible else 'headless'}), log {log}")
            return
    print(f"{name.upper()}: did not answer within 15 s - see {log}")


def stop(name):
    port, _ = SERVICES[name]
    if query(port, "STOP") is None:
        print(f"{name.upper()}: not running")
        return
    for _ in range(40):
        time.sleep(0.25)
        if query(port, "STATUS", 0.3) is None:
            print(f"{name.upper()}: stopped")
            return
    print(f"{name.upper()}: still answering after STOP")


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("start", "stop", "status"):
        print(__doc__)
        sys.exit(2)
    cmd = sys.argv[1]
    which = sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] in ("eeg", "emg", "all") else "all"
    names = ["eeg", "emg"] if which == "all" else [which]
    for n in names:
        if cmd == "start":
            start(n, "--visible" in sys.argv)
        elif cmd == "stop":
            stop(n)
        else:
            status(n)


if __name__ == "__main__":
    main()
