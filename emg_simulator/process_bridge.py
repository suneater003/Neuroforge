"""
Process bridge between the diagnostic dashboard and the real-time pipeline process.

Why a separate process: with the pipeline on a thread in the Pygame process, the GIL
convoy effect between rendering and numpy/scipy DSP cut the EMG processing rate to
~15-25 Hz (measured). Running acquisition/DSP/classification/UDP in its own process
gives it its own interpreter and GIL, so dashboard rendering can no longer slow it down.

Command path (dashboard -> pipeline):
    The dashboard keeps *shadow* instances of the real ScenarioController / source classes
    (they never generate signal). `MirrorProxy` applies every method call and attribute
    write to the shadow immediately (so reads such as slider re-synchronisation stay
    consistent) and forwards the identical operation to the pipeline process.

Snapshot path (pipeline -> dashboard):
    A publisher thread in the pipeline process sends the latest snapshot at <= 30 Hz.
    It is a separate thread so a slow dashboard can never block the worker thread.
"""

import threading
import time


class MirrorProxy:
    """Applies calls/sets to a local shadow object and forwards them to the pipeline."""

    def __init__(self, shadow, path, send, children=None):
        object.__setattr__(self, "_shadow", shadow)
        object.__setattr__(self, "_path", path)
        object.__setattr__(self, "_send", send)
        object.__setattr__(self, "_children", children or {})

    def __getattr__(self, name):
        children = object.__getattribute__(self, "_children")
        if name in children:
            return children[name]
        shadow = object.__getattribute__(self, "_shadow")
        value = getattr(shadow, name)
        if callable(value) and not isinstance(value, type):
            path = object.__getattribute__(self, "_path")
            send = object.__getattribute__(self, "_send")

            def forwarded(*args, **kwargs):
                result = value(*args, **kwargs)
                send(("call", path, name, args, kwargs))
                return result
            return forwarded
        return value

    def __setattr__(self, name, value):
        shadow = object.__getattribute__(self, "_shadow")
        setattr(shadow, name, value)
        object.__getattribute__(self, "_send")(
            ("set", object.__getattribute__(self, "_path"), name, value))


class SnapshotPublisher:
    """Sends the worker's latest snapshot over a Pipe from its own thread (<= rate_hz)."""

    def __init__(self, conn, get_snapshot, rate_hz=30.0):
        """get_snapshot() -> (tick_counter, payload_dict or None)."""
        self.conn = conn
        self.get_snapshot = get_snapshot
        self.period = 1.0 / rate_hz
        self._stop = threading.Event()
        self.broken = False
        self._thread = threading.Thread(target=self._run, name="SnapshotPublisher", daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        last_tick = None
        while not self._stop.is_set():
            tick, snap = self.get_snapshot()
            if snap is not None and tick != last_tick:
                last_tick = tick
                try:
                    self.conn.send(snap)
                except (BrokenPipeError, EOFError, OSError):
                    self.broken = True
                    return
            time.sleep(self.period)


def apply_command(cmd, targets):
    """Apply a forwarded ('call'|'set', path, name, ...) command to real objects."""
    kind = cmd[0]
    if kind == "call":
        _, path, name, args, kwargs = cmd
        getattr(targets[path], name)(*args, **kwargs)
        return True
    if kind == "set":
        _, path, name, value = cmd
        setattr(targets[path], name, value)
        return True
    return False
