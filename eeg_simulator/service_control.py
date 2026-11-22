"""
Single-instance guard + localhost control channel for the simulator service.

A simulator binds an exclusive TCP listener on 127.0.0.1:<control_port>. A second
instance therefore fails fast instead of producing duplicate UDP streams. The same
port accepts one-line text commands (used by the Unity service manager and the
start/stop scripts):

    STATUS   -> one JSON line with live service status
    UDP_ON   -> start UDP streaming
    UDP_OFF  -> stop UDP streaming
    STOP     -> graceful shutdown
    SCENARIO <name> -> switch the synthetic scenario (simulation-first stimulus)

Only loopback connections are accepted.
"""

import json
import os
import socket
import threading
from typing import Callable, Dict


class ServiceControl:
    def __init__(self, port: int, status_fn: Callable[[], Dict],
                 commands: Dict[str, Callable[[], object]],
                 arg_commands: Dict[str, Callable[[str], bool]] = None) -> None:
        self.port = port
        self.status_fn = status_fn
        self.commands = commands
        # Commands with one argument, e.g. "SCENARIO HIGH ALPHA" (used for simulator-driven
        # calibration stimuli and automated acceptance tests).
        self.arg_commands = arg_commands or {}
        self._sock = None
        self._thread = None
        self._stop = threading.Event()

    def acquire(self) -> bool:
        """Bind the control port exclusively. Returns False if another instance owns it."""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            s.bind(("127.0.0.1", self.port))
        except OSError:
            s.close()
            return False
        s.listen(4)
        s.settimeout(0.5)
        self._sock = s
        self._thread = threading.Thread(target=self._serve, name="ServiceControl", daemon=True)
        self._thread.start()
        return True

    def close(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with conn:
                if addr[0] != "127.0.0.1":
                    continue
                conn.settimeout(1.0)
                try:
                    raw = conn.recv(256).decode("ascii", "replace").strip()
                    cmd, _, arg = raw.partition(" ")
                    cmd = cmd.upper()
                    arg = arg.strip()
                    if cmd == "STATUS":
                        status = dict(self.status_fn())
                        status["pid"] = os.getpid()
                        reply = json.dumps(status)
                    elif cmd in self.arg_commands and arg:
                        ok = self.arg_commands[cmd](arg)
                        reply = json.dumps({"ok": bool(ok), "command": cmd, "arg": arg})
                    elif cmd in self.commands:
                        self.commands[cmd]()
                        reply = json.dumps({"ok": True, "command": cmd})
                    else:
                        reply = json.dumps({"ok": False, "error": "unknown command"})
                    conn.sendall((reply + "\n").encode("ascii"))
                except Exception as exc:
                    try:
                        conn.sendall((json.dumps({"ok": False, "error": str(exc)}) + "\n").encode("ascii"))
                    except Exception:
                        pass


def query(port: int, command: str, timeout: float = 1.0) -> str:
    """Client helper used by scripts/tests."""
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as c:
        c.sendall((command + "\n").encode("ascii"))
        return c.recv(65536).decode("ascii").strip()
