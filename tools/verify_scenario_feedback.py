"""
Scenario-switching feedback verification through the REAL background pipeline.

For each simulator this spawns the real pipeline process (main._service_entry, the same
child process the visible dashboard uses), builds the dashboard exactly as main.py does
(shadow objects behind MirrorProxy, counted command forwarding, snapshot draining, shadow
re-sync, pipeline_feedback every frame) on a headless display, and then drives it with real
pygame mouse clicks, key presses and the control port's SCENARIO command:

  * every scenario (EEG 8, EMG 13), each entered from the resting scenario;
  * mouse, keyboard and external (control-port) switching;
  * SIGNAL LOSS and recovery;
  * a stalled snapshot stream -> TIMEOUT (never APPLIED) -> late acknowledgement;
  * custom controls (only the intended parameter changes, confirmed by the pipeline).

Invariant checked on every frame: the tracker only enters APPLIED on a pipeline snapshot whose
scenario equals the request and whose command sequence number covers the request.

Usage:  python tools/verify_scenario_feedback.py [eeg|emg|all]
Output: docs/screenshots/scenario_feedback/*.png and tools/acceptance/results/scenario_feedback_<sim>.json
Exit code 0 only if every check passed.
"""
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "docs", "screenshots", "scenario_feedback")
RESULTS = os.path.join(ROOT, "tools", "acceptance", "results")
FINAL = ("PASS", "OBSERVED", "MISMATCH", "INVALID")


class Harness:
    def __init__(self, sim):
        self.sim = sim
        d = os.path.join(ROOT, sim + "_simulator")
        os.chdir(d)
        sys.path.insert(0, d)
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        import multiprocessing as mp
        import pygame
        import main as M
        from process_bridge import MirrorProxy
        from visualization import Dashboard
        self.pg = pygame
        self.port = 5015 if sim == "eeg" else 5016
        ctx = mp.get_context("spawn")
        self.pc, cc = ctx.Pipe()
        self.proc = ctx.Process(target=M._service_entry, args=(cc, False, ""), daemon=True)
        self.proc.start()
        cc.close()
        self.sent = [0]
        self.frozen = False
        self.snap = None
        t_end = time.time() + 20
        while self.snap is None and time.time() < t_end:
            if self.pc.poll(0.1):
                msg = self.pc.recv()
                if "fatal" in msg:
                    raise SystemExit(msg["fatal"])
                self.snap = msg
        assert self.snap is not None, "pipeline did not start"
        pygame.init()
        self.screen = pygame.display.set_mode((1366, 768))
        if sim == "eeg":
            from eeg_generator import SyntheticEEGSource as Src
            from scenarios import ScenarioController, SCENARIO_LIST
            from metrics import PerformanceTracker
            self.order = list(SCENARIO_LIST)
            self.tel = PerformanceTracker().get_summary_strings()
            self.rest, self.attr, self.params_key = "REST", "current_scenario", "custom_params"
        else:
            from emg_generator import SyntheticEMGSource as Src
            from scenarios import ScenarioController, SCENARIOS
            from data_models import TelemetryState
            self.order = [s.key for s in SCENARIOS]
            self.tel = TelemetryState()
            self.rest, self.attr, self.params_key = "RELAXED", "active_scenario", "source_params"
        self.shadow_src = Src()
        self.shadow_scen = ScenarioController(self.shadow_src)
        sp = MirrorProxy(self.shadow_src, "src", self.send)
        self.scen = MirrorProxy(self.shadow_scen, "scen", self.send, children={"source": sp})
        self.dash = Dashboard(self.screen, self.scen)
        self.dash.sent_seq = lambda: self.sent[0]
        self.dash.btn_udp.callback = lambda: None
        if sim == "eeg":
            self.dash.in_startup = False
            self.send(("acq", True))
        self.violations = []
        self.toasts = []
        self._last_toast = None
        self.t_prev = time.monotonic()

    # ---------------------------------------------------------------- plumbing (as main.py)
    def send(self, cmd):
        self.pc.send(cmd)
        if cmd[0] in ("call", "set"):
            self.sent[0] += 1

    def frame(self):
        if not self.frozen:
            while self.pc.poll():
                self.snap = self.pc.recv()
        snap = self.snap
        ext = snap.get("scenario_ack", snap.get("scenario"))
        if ext and ext != getattr(self.shadow_scen, self.attr) and snap.get("cmd_seq", 0) >= self.sent[0]:
            self.shadow_scen.apply_scenario(ext)
            if self.sim == "emg":
                self.dash._update_scenario_button_states()
        tr = self.dash.tracker
        before = (tr.state, tr.t_applied)
        self.dash.pipeline_feedback(ext, snap.get("cmd_seq", 0), snap.get(self.params_key))
        if tr.state == "APPLIED" and (tr.state, tr.t_applied) != before:
            if ext != tr.requested or snap.get("cmd_seq", 0) < tr.need_seq:
                self.violations.append(f"APPLIED {tr.requested} without matching snapshot (snap {ext}, seq {snap.get('cmd_seq')} < {tr.need_seq})")
        now = time.monotonic()
        dt, self.t_prev = min(0.1, now - self.t_prev), now
        st = snap["stats"]
        self.dash.runtime = {"udp_active": False, "send_rate": 0.0, "packets_sent": st["udp_packets_sent"], "send_errors": 0,
                             "last_error": "", "pipeline_hz": st.get("tick_rate_hz", 0.0), "fps": 30.0,
                             "samples": st["samples_generated"], "uptime": ""}
        if self.sim == "eeg":
            self.dash.draw(snap["raw"], snap["filtered"], snap["metrics"], self.tel, dt)
        else:
            self.tel.signal_valid = snap["signal_valid"]
            self.dash.draw(snap["raw"], snap["filtered"], snap["rectified"], snap["envelope"], snap["features"],
                           snap["spectral"], self.tel, snap["gesture_state"], dt)
        t = self.dash.toast
        if t.t > 0 and (t.msg, t.kind) != self._last_toast:
            self._last_toast = (t.msg, t.kind)
            self.toasts.append({"t": round(time.time(), 2), "msg": t.msg, "kind": t.kind})
        time.sleep(max(0.0, 1 / 30 - (time.monotonic() - now)))

    def run_for(self, sec):
        end = time.monotonic() + sec
        while time.monotonic() < end:
            self.frame()

    def shot(self, name):
        self.pg.image.save(self.screen, os.path.join(SHOTS, f"{self.sim}_{name}.png"))

    def view(self, v):
        self.dash._on_nav_tab_click(v)
        self.frame()

    def click(self, pos):
        E = self.pg.event.Event
        self.dash.handle_event(E(self.pg.MOUSEBUTTONDOWN, {"pos": pos, "button": 1}))
        self.dash.handle_event(E(self.pg.MOUSEBUTTONUP, {"pos": pos, "button": 1}))

    def key(self, k):
        self.dash.handle_event(self.pg.event.Event(self.pg.KEYDOWN, {"key": k, "mod": 0, "unicode": ""}))

    def drag(self, sl, f0, f1):
        E, pg = self.pg.event.Event, self.pg
        x0, x1, y = sl.rect.x + int(sl.rect.w * f0), sl.rect.x + int(sl.rect.w * f1), sl.rect.centery
        self.dash.handle_event(E(pg.MOUSEBUTTONDOWN, {"pos": (x0, y), "button": 1}))
        self.dash.handle_event(E(pg.MOUSEMOTION, {"pos": (x1, y), "rel": (x1 - x0, 0), "buttons": (1, 0, 0)}))
        self.dash.handle_event(E(pg.MOUSEBUTTONUP, {"pos": (x1, y), "button": 1}))

    def card(self, name):
        rows = self.dash.scenario_rows if self.sim == "eeg" else self.dash.scenario_cards
        return next(r for r, n in rows if n == name)

    def hotkey(self, name):
        pg = self.pg
        if self.sim == "eeg":
            return pg.K_1 + self.order.index(name)
        special = {"50 Hz MAINS INTERFERENCE": pg.K_m, "POOR ELECTRODE CONTACT": pg.K_p, "CUSTOM": pg.K_c, "SIGNAL LOSS": pg.K_0}
        return special.get(name, pg.K_1 + self.order.index(name))

    # ---------------------------------------------------------------- one switch
    def switch(self, name, how, max_wait, shots=None):
        from service_control import query
        d, tr = self.dash, self.dash.tracker
        shots = shots or {}
        t0 = time.monotonic()
        if how == "mouse":
            self.view("SCENARIOS")
            self.click(self.card(name).center)
        elif how == "keyboard":
            self.key(self.hotkey(name))
        else:
            reply = query(self.port, f"SCENARIO {name}")
            assert json.loads(reply).get("ok") is True, f"control port reply {reply!r}"
        immediate = tr.state
        rec = {"scenario": name, "input": how, "state_right_after_input": immediate}
        statuses, ack_t, final_t = [], None, None
        if "selected" in shots:
            self.frame()
            self.shot(shots["selected"])
        while time.monotonic() - t0 < max_wait:
            self.frame()
            ev = d.evaluation["status"]
            if tr.state == "APPLIED" and tr.requested == name and ack_t is None:
                ack_t = time.monotonic() - t0
                rec["state_sequence"] = []
            if not statuses or statuses[-1] != ev:
                statuses.append(ev)
                if ev == "SETTLING" and "settling" in shots:
                    self.run_for(0.4)
                    self.shot(shots["settling"])
                if ev == "WAITING" and "waiting" in shots:
                    self.shot(shots["waiting"])
            if ack_t is not None and ev in FINAL:
                final_t = time.monotonic() - t0
                decided = ev
                # keep watching 1.5 s: the live status must not flip back afterwards
                end = time.monotonic() + 1.5
                while time.monotonic() < end:
                    self.frame()
                    if d.evaluation["status"] != decided:
                        rec.setdefault("flips_after_decision", []).append(d.evaluation["status"])
                break
        if "final" in shots:
            self.shot(shots["final"])
        rec.update({
            "acknowledged": ack_t is not None, "ack_ms": round(ack_t * 1000) if ack_t else None,
            "tracker_source": tr.source, "status_sequence": statuses,
            "final_status": d.evaluation["status"], "time_to_final_s": round(final_t, 2) if final_t else None,
            "observed": d.evaluation["observed"], "detail": d.evaluation["detail"],
        })
        snap = self.snap
        if self.sim == "eeg":
            from visualization import EEG_EXPECT, signal_quality
            rel = snap["metrics"].get("relative_powers", {})
            rec["expected"] = EEG_EXPECT[name]
            rec["band_pct"] = {b: round(rel.get(b, 0) * 100, 1) for b in ("delta", "theta", "alpha", "beta")}
            rec["quality"] = signal_quality(snap["raw"], snap["filtered"])[0]
            rec["baseline_pct"] = {b: round(v * 100, 1) for b, v in (d.baseline or {}).items()}
        else:
            from visualization import EXPECTED, emg_quality
            gs = snap["gesture_state"]
            ev = d.evaluation.get("event")
            rec["expected"] = EXPECTED[name]
            rec["gesture"] = gs.current_gesture
            rec["confidence_pct"] = round(gs.confidence * 100)
            rec["flexor_pct"] = round(snap["features"]["forearm_flexor"].activation * 100)
            rec["extensor_pct"] = round(snap["features"]["forearm_extensor"].activation * 100)
            rec["last_event"] = ev.gesture if ev is not None else None
            rec["quality"] = emg_quality(snap["raw"], snap["filtered"], snap["signal_valid"])[0]
        return rec

    def close(self):
        try:
            self.send(("stop",))
        except Exception:
            pass
        self.proc.join(4)
        if self.proc.is_alive():
            self.proc.terminate()


def run_sim(sim):
    os.makedirs(SHOTS, exist_ok=True)
    os.makedirs(RESULTS, exist_ok=True)
    h = Harness(sim)
    out = {"sim": sim, "scenarios": [], "checks": {}}
    fails = []
    try:
        h.view("SCENARIOS")
        h.run_for(1.0)
        rest = h.rest
        # Each scenario entered from rest. Inputs rotate over mouse / keyboard / external.
        targets = [n for n in h.order if n != rest]
        inputs = ["mouse", "keyboard", "external"]
        r = h.switch(rest, "mouse", 8.0, shots={"final": "rest_pass"})
        out["scenarios"].append(r)
        for i, name in enumerate(targets):
            how = inputs[i % 3]
            if how == "keyboard":
                h.view("OVERVIEW" if i % 2 else "SIGNALS")   # badge must be visible on every tab
            tag = name.lower().replace(" ", "_").replace("-", "_")
            shots = {"final": f"{tag}_{how}"}
            if sim == "eeg" and name == "HIGH ALPHA":
                shots.update(selected="high_alpha_applying", settling="high_alpha_settling")
            if sim == "emg" and name == "LIGHT CONTRACTION":   # mouse-driven: shows SELECTED/APPLYING
                shots.update(selected="light_contraction_applying", waiting="light_contraction_waiting")
            wait = 13.0 if sim == "emg" else 11.0
            if name == "CUSTOM":
                wait = 6.0
            r = h.switch(name, how, wait, shots)
            out["scenarios"].append(r)
            back = h.switch(rest, "keyboard" if i % 2 else "mouse", 9.0)
            back["note"] = f"return to {rest} after {name}"
            out["scenarios"].append(back)
        # Same scenarios, explicit recovery check after SIGNAL LOSS.
        loss = next(x for x in out["scenarios"] if x["scenario"] == "SIGNAL LOSS")
        rec_after = out["scenarios"][out["scenarios"].index(loss) + 1]
        out["checks"]["signal_loss_then_recovery"] = {
            "signal_loss": [loss["final_status"], loss["quality"]], "recovery": [rec_after["final_status"], rec_after["quality"]],
            "ok": loss["final_status"] == "PASS" and loss["quality"] == "INVALID" and rec_after["final_status"] == "PASS" and rec_after["quality"] == "VALID"}

        # Stalled snapshot stream: TIMEOUT, never APPLIED, error toast; then late acknowledgement.
        h.view("SCENARIOS")
        name = targets[0]
        h.frozen = True
        h.click(h.card(name).center)
        saw_applied = False
        t0 = time.monotonic()
        while time.monotonic() - t0 < 2.6:
            h.frame()
            saw_applied |= h.dash.tracker.state == "APPLIED"
        h.shot("timeout")
        state_frozen = h.dash.tracker.state
        err_toast = any(t["kind"] == "error" and "NOT ACKNOWLEDGED" in t["msg"] for t in h.toasts)
        h.frozen = False
        h.run_for(1.0)
        late = h.dash.tracker.state
        out["checks"]["stalled_pipeline_timeout"] = {"applied_while_stalled": saw_applied, "state_after_2_6s": state_frozen,
                                                     "error_toast": err_toast, "state_after_resume": late,
                                                     "ok": (not saw_applied) and state_frozen == "TIMEOUT" and err_toast and late == "APPLIED"}
        h.switch(rest, "mouse", 9.0)

        # Custom controls: only the intended parameter changes, confirmed by the pipeline.
        h.view("SCENARIOS")
        customs = []
        sliders = list(h.dash.sliders.items()) if sim == "eeg" else [(s.param_id, s) for s in h.dash.sliders]
        for key, sl in sliders:
            h.drag(sl, 0.25, 0.7)
            pf0 = dict(h.dash.param_fb) if h.dash.param_fb else {}
            t0 = time.monotonic()
            while time.monotonic() - t0 < 2.5:
                h.frame()
                if h.dash.param_fb and h.dash.param_fb["state"] in ("APPLIED", "TIMEOUT", "LOCAL"):
                    break
            pf = h.dash.param_fb or {}
            if key in ("alpha_amp", "ch1"):
                h.run_for(0.15)
                h.shot(f"custom_{key}_confirmed")
            ok = (pf.get("state") == "LOCAL") if key == "scale" else (pf.get("state") == "APPLIED" and pf.get("changed") == [key])
            customs.append({"param": key, "immediate_state": pf0.get("state"), "text": pf.get("text"), "state": pf.get("state"),
                            "changed": pf.get("changed"), "ok": ok,
                            "scenario": h.dash.tracker.requested, "scenario_state": h.dash.tracker.state})
        out["checks"]["custom_controls"] = customs
        h.run_for(3.0)
        out["custom_live"] = {"status": h.dash.evaluation["status"], "observed": h.dash.evaluation["observed"]}
        h.shot("custom_live")
        h.view("OVERVIEW")
        h.run_for(0.2)
        h.shot("overview_badge")
    finally:
        h.close()
    out["violations"] = h.violations
    out["toasts"] = h.toasts

    for r in out["scenarios"]:
        if not r["acknowledged"]:
            fails.append(f"{r['scenario']} ({r['input']}) not acknowledged")
        if r["input"] != "external" and r["state_right_after_input"] != "SELECTED":
            fails.append(f"{r['scenario']} state right after input {r['state_right_after_input']}")
        if r.get("flips_after_decision"):
            fails.append(f"{r['scenario']} ({r['input']}) status flipped after decision: {r['flips_after_decision'][:5]}")
        if r["final_status"] not in ("PASS", "OBSERVED"):
            fails.append(f"{r['scenario']} ({r['input']}) final {r['final_status']}: {r['observed']}")
        if r["input"] == "external" and r["tracker_source"] != "external":
            fails.append(f"{r['scenario']} external change not reported as external")
    for k, v in out["checks"].items():
        if isinstance(v, dict) and not v["ok"]:
            fails.append(f"check {k}: {v}")
    for c in out["checks"]["custom_controls"]:
        if not c["ok"]:
            fails.append(f"custom {c['param']}: {c}")
    fails += out["violations"]
    applied_toasts = [t["msg"] for t in h.toasts if t["msg"].startswith("SCENARIO APPLIED")]
    out["applied_toasts"] = applied_toasts
    out["failures"] = fails
    with open(os.path.join(RESULTS, f"scenario_feedback_{sim}.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
    for r in out["scenarios"]:
        print(f"{r['scenario']:26s} {r['input']:9s} ack {str(r['ack_ms']):>5} ms  {' > '.join(r['status_sequence']):40s} "
              f"final {r['final_status']:8s} {r['time_to_final_s']} s | {r['observed']}")
    for k, v in out["checks"].items():
        print(k, json.dumps(v, ensure_ascii=False))
    print("FAILURES:" if fails else "ALL CHECKS PASSED", *fails, sep="\n  ")
    return 0 if not fails else 1


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("eeg", "emg") and "--child" in sys.argv:
        sys.exit(run_sim(which))
    rc = 0
    for sim in (["eeg", "emg"] if which == "all" else [which]):
        r = subprocess.run([sys.executable, os.path.abspath(__file__), sim, "--child"], timeout=900,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        rc |= r.returncode
    sys.exit(rc)


if __name__ == "__main__":
    main()
