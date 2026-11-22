"""
EMG Simulation Laboratory - diagnostic dashboard (redesigned on the shared ui_kit design system).

Views (Tab / header tabs):
  OVERVIEW  - dual-channel oscilloscope, rectified signal + linear envelope, continuous muscle
              activation (illustrative anatomy, CH1/CH2 meters, centre-zero differential) and
              discrete gesture recognition (gesture, confidence, duration, events, Unity mapping).
  SIGNALS   - oscilloscope, envelope, Welch spectrum with MDF/MNF markers, per-channel features.
  SCENARIOS - the 13 scenarios (stimulus -> expected classifier output) and the 6 custom controls.

Terminology (shared glossary, docs/DASHBOARD_REDESIGN_REPORT.md): scenarios are stimuli
(e.g. RELAXED), the classifier reports states (e.g. REST) and Unity executes commands
(e.g. CONFIRM). Recognised gesture and Unity command are shown separately; the Unity
command is the studio's documented mapping for the active gesture profile (read from the
studio's settings file), not a confirmation of reception or execution.
"""

import os
from typing import Dict, List, Optional, Tuple

import numpy as np
import pygame

from config import DISPLAY_SAMPLES, SAMPLE_RATE_HZ, UDP_HOST, UDP_PORT
from data_models import GestureState, TelemetryState
from scenarios import SCENARIOS, ScenarioController
import ui_kit as K
from ui_kit import Button, Slider

THEME = K.EMG_THEME
FLEX_C = (52, 211, 153)     # CH1 flexor - emerald
EXT_C = (64, 190, 236)      # CH2 extensor - teal/sky
WINDOW_SEC = DISPLAY_SAMPLES / SAMPLE_RATE_HZ
CHANNELS = [("forearm_flexor", "CH1 Flexor", "anterior forearm", FLEX_C),
            ("forearm_extensor", "CH2 Extensor", "posterior forearm", EXT_C)]
HOTKEYS = {"RELAXED": "1", "LIGHT CONTRACTION": "2", "EXTENSOR CONTRACTION": "3", "STRONG BOTH": "4",
           "SUSTAINED CONTRACTION": "5", "INTERMITTENT CONTRACTION": "6", "DOUBLE CLENCH": "7",
           "FATIGUE-LIKE SIMULATION": "8", "MOTION ARTIFACT": "9", "50 Hz MAINS INTERFERENCE": "M",
           "POOR ELECTRODE CONTACT": "P", "SIGNAL LOSS": "0", "CUSTOM": "C"}
# Expected classifier output per scenario - measured through the real generator->DSP->classifier
# chain (8 s per scenario, see DASHBOARD_REDESIGN_REPORT.md).
EXPECTED = {"RELAXED": "REST", "LIGHT CONTRACTION": "FLEXOR_ACTIVATION", "EXTENSOR CONTRACTION": "EXTENSOR_ACTIVATION",
            "STRONG BOTH": "HAND_CLENCH", "SUSTAINED CONTRACTION": "HAND_CLENCH (one event)",
            "INTERMITTENT CONTRACTION": "repeated FLEXOR_ACTIVATION", "DOUBLE CLENCH": "HAND_CLENCH then DOUBLE_CLENCH",
            "FATIGUE-LIKE SIMULATION": "HAND_CLENCH, falling MDF", "MOTION ARTIFACT": "REST · quality DEGRADED",
            "50 Hz MAINS INTERFERENCE": "REST · quality DEGRADED", "POOR ELECTRODE CONTACT": "REST · quality DEGRADED",
            "SIGNAL LOSS": "UNKNOWN · quality INVALID", "CUSTOM": "depends on the custom levels"}
# Stimulus-only descriptions (what the synthetic generator does). Classifier states are shown
# separately as the expected output, so stimulus and detected state are never mixed.
STIMULUS = {
    "RELAXED": "Baseline activity on both channels, low noise floor.",
    "LIGHT CONTRACTION": "Isolated flexor contraction: high CH1, low CH2.",
    "EXTENSOR CONTRACTION": "Isolated extensor contraction: high CH2, low CH1.",
    "STRONG BOTH": "Bilateral co-contraction: both channels high together.",
    "SUSTAINED CONTRACTION": "Co-contraction held continuously over time.",
    "INTERMITTENT CONTRACTION": "Cyclic flexor contraction and relaxation.",
    "DOUBLE CLENCH": "Two 450 ms co-contraction pulses, 300 ms apart, every 3.2 s.",
    "FATIGUE-LIKE SIMULATION": "Sustained co-contraction with a slowly falling median frequency.",
    "MOTION ARTIFACT": "Cable movement: low-frequency sway and transients.",
    "50 Hz MAINS INTERFERENCE": "Power-line pickup: 50 Hz sinusoid in the raw signal.",
    "POOR ELECTRODE CONTACT": "High skin impedance: elevated noise and instability.",
    "SIGNAL LOSS": "Detached lead: no physiological signal, flagged invalid.",
    "CUSTOM": "Direct control of activation and environment levels.",
}
SCEN_TITLE = {"LIGHT CONTRACTION": "FLEXOR CONTRACTION", "STRONG BOTH": "CO-CONTRACTION (CLENCH)",
              "FATIGUE-LIKE SIMULATION": "FATIGUE-LIKE", "50 Hz MAINS INTERFERENCE": "50 Hz MAINS",
              "POOR ELECTRODE CONTACT": "POOR CONTACT", "INTERMITTENT CONTRACTION": "INTERMITTENT",
              "SUSTAINED CONTRACTION": "SUSTAINED CLENCH"}


# Live-result rules per scenario, derived from the measured outputs above (real chain, 8 s each).
# kind: "current"  -> the current classifier state must be in the set;
#       "event"    -> a confirmed event (or the current state) in the set after the change;
#       "repeat"   -> at least two confirmed events in the set after the change;
#       "quality"  -> the given signal-quality state is observed and no gesture events fire.
EMG_RULES = {
    "RELAXED": ("current", {"REST"}), "LIGHT CONTRACTION": ("event", {"FLEXOR_ACTIVATION"}),
    "EXTENSOR CONTRACTION": ("event", {"EXTENSOR_ACTIVATION"}), "STRONG BOTH": ("event", {"HAND_CLENCH"}),
    "SUSTAINED CONTRACTION": ("event", {"HAND_CLENCH"}), "INTERMITTENT CONTRACTION": ("repeat", {"FLEXOR_ACTIVATION"}),
    "DOUBLE CLENCH": ("event", {"DOUBLE_CLENCH"}), "FATIGUE-LIKE SIMULATION": ("event", {"HAND_CLENCH"}),
    "MOTION ARTIFACT": ("quality", "DEGRADED"), "50 Hz MAINS INTERFERENCE": ("quality", "DEGRADED"),
    "POOR ELECTRODE CONTACT": ("quality", "DEGRADED"), "SIGNAL LOSS": ("quality", "INVALID"),
}
# Seconds after acknowledgement before a missing response is reported as MISMATCH (WAITING before).
EMG_WINDOW = {"INTERMITTENT CONTRACTION": 9.0, "DOUBLE CLENCH": 7.5}
EMG_WINDOW_DEFAULT = 3.5
EMG_SETTLE_S = 0.6   # quality uses the last 0.5 s, so nothing is judged before it holds only new data
GESTURE_EVENTS = ("FLEXOR_ACTIVATION", "EXTENSOR_ACTIVATION", "HAND_CLENCH", "DOUBLE_CLENCH")
STATE_TEXT = {"SELECTED": "Request sent to the pipeline.",
              "APPLYING": "Waiting for a pipeline snapshot that confirms the change.",
              "TIMEOUT": "Not acknowledged within 2 s. The previous scenario may still be active."}
PARAM_LABEL = {"ch1": "CH1 flexor activation", "ch2": "CH2 extensor activation", "noise": "Noise floor",
               "mains": "50 Hz mains", "artifact": "Motion artifact", "scale": "Oscilloscope range"}


def unity_mapping(gesture: str, duration_ms: float, profile: str) -> Tuple[str, str]:
    """(menu command, continuous-mode effect) the studio applies to a recognised gesture."""
    imm = profile != "Classic"
    if gesture == "FLEXOR_ACTIVATION":
        return ("BACK (hold ≥ 1 s)" if imm and duration_ms >= 1000 else "PREVIOUS"), "move −"
    if gesture == "EXTENSOR_ACTIVATION":
        return "NEXT", "move +"
    if gesture == "HAND_CLENCH":
        return ("CONFIRM" if imm else "CONFIRM after double-clench window"), "lock / finish"
    if gesture == "DOUBLE_CLENCH":
        return ("ignored (clench already confirmed)" if imm else "BACK"), "lock / finish"
    if gesture == "UNKNOWN":
        return "none (invalid signal)", "neutral"
    return "none", "stop (neutral)"


def emg_quality(raw: np.ndarray, filtered: np.ndarray, signal_valid: bool) -> Tuple[str, str]:
    """INVALID: generator reports no valid signal. DEGRADED: out-of-band residual (raw-filtered)
    exceeds 50 % of raw variance on a channel (measured: normal scenarios <= 0.33,
    artifact/mains/poor-contact >= 0.57). Display-side check; not transmitted."""
    if not signal_valid:
        return "INVALID", "signal flagged invalid (lead off / signal loss)"
    n = int(0.5 * SAMPLE_RATE_HZ)
    r, f = np.asarray(raw)[:, -n:], np.asarray(filtered)[:, -n:]
    resid = np.var(r - f, axis=1) / np.maximum(np.var(r, axis=1), 1e-9)
    if np.max(resid) > 0.5:
        ch = "CH1" if resid[0] >= resid[1] else "CH2"
        return "DEGRADED", f"{ch}: out-of-band residual ratio {np.max(resid):.2f} (limit 0.50)"
    return "VALID", "both channels within band"


class _Anatomy:
    """Pre-processed illustrative forearm views: cropped to the limb, rotated horizontal,
    base darkened/desaturated (the source renders are overexposed), masks recoloured."""

    def __init__(self):
        self.ok = False
        self.views: Dict[str, Tuple[pygame.Surface, pygame.Surface]] = {}
        self._scaled: Dict[Tuple, Tuple[pygame.Surface, pygame.Surface]] = {}
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "anatomy")
        try:
            for view, base, mask, col in (
                ("anterior", "previews/upper_limb/forearm_anterior_base.png", "masks/flexor_mask_anterior.png", FLEX_C),
                ("posterior", "previews/upper_limb/forearm_posterior_base.png", "masks/extensor_mask_posterior.png", EXT_C),
            ):
                b = pygame.image.load(os.path.join(root, base)).convert_alpha()
                m = pygame.image.load(os.path.join(root, mask)).convert_alpha()
                # Masks are greyscale (opaque RGBA after load): bound them by brightness, not alpha.
                mg = pygame.surfarray.array3d(m).max(axis=2)
                xs, ys = np.nonzero(mg > 8)
                mbox = pygame.Rect(int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1))
                box = b.get_bounding_rect(min_alpha=20).union(mbox).inflate(16, 8).clip(b.get_rect())
                b, m = b.subsurface(box).copy(), m.subsurface(box).copy()
                b, m = pygame.transform.rotate(b, 90), pygame.transform.rotate(m, 90)
                arr = pygame.surfarray.pixels3d(b)
                grey = arr.mean(axis=2, keepdims=True)
                arr[...] = np.clip((0.35 * arr + 0.65 * grey) * 0.52 + 6, 0, 255).astype(np.uint8)
                del arr
                tint = pygame.Surface(m.get_size(), pygame.SRCALPHA)
                tint.fill((*col, 0))
                ma = pygame.surfarray.array3d(m).mean(axis=2) if m.get_bitsize() >= 24 else np.zeros(m.get_size())
                alpha = pygame.surfarray.pixels_alpha(tint)
                mask_alpha = pygame.surfarray.array_alpha(m)
                alpha[...] = np.clip(np.minimum(ma, mask_alpha) * 1.0, 0, 255).astype(np.uint8)
                del alpha
                self.views[view] = (b, tint)
            self.ok = True
        except Exception as exc:  # missing assets: panel shows meters only
            print(f"[EMG dashboard] anatomy assets unavailable: {exc}")

    def scaled(self, view: str, h: int) -> Optional[Tuple[pygame.Surface, pygame.Surface]]:
        if not self.ok or h < 8:
            return None
        key = (view, h)
        if key not in self._scaled:
            b, t = self.views[view]
            w = int(b.get_width() * h / b.get_height())
            self._scaled[key] = (pygame.transform.smoothscale(b, (w, h)), pygame.transform.smoothscale(t, (w, h)))
        return self._scaled[key]


class Dashboard:
    """EMG diagnostic dashboard. Public API kept for main.py and the existing tests."""

    VIEWS = ["OVERVIEW", "SIGNALS", "SCENARIOS"]

    def __init__(self, surface: pygame.Surface, scenario_ctrl: ScenarioController) -> None:
        self.surface = surface
        self.scenario_ctrl = scenario_ctrl
        self.source = scenario_ctrl.source
        self.ui = K.UI(THEME)
        self.toast = K.Toast()
        self.active_view = "OVERVIEW"
        self.active_nav_tab = "OVERVIEW"
        self.is_paused = False
        self.show_debug = False
        self.show_help = False
        self.exit_dialog_open = False
        self.is_filtered_view = True
        self.voltage_scale_uv = 250.0
        self.runtime: Dict = {}
        self.active_slider: Optional[Slider] = None
        self.scenario_cards: List[Tuple[pygame.Rect, str]] = []
        self._anatomy: Optional[_Anatomy] = None

        self.nav_buttons = [Button(v, lambda v=v: self._on_nav_tab_click(v), kind="tab") for v in self.VIEWS]
        self.btn_pause = Button("Pause", self.toggle_pause)
        self.btn_reset = Button("Reset", self.reset_simulation)
        self.btn_udp = Button("Start sending", None)
        self.btn_debug = Button("Debug", self._toggle_debug)
        self.btn_help = Button("Help", self.toggle_help)
        self.btn_raw = Button("Raw", lambda: self._set_filtered(False))
        self.btn_filt = Button("Filtered", lambda: self._set_filtered(True))
        self.btn_filt.active = True
        self.btn_exit_cancel = Button("Cancel", lambda: setattr(self, "exit_dialog_open", False))
        self.btn_exit_confirm = Button("Exit", self._confirm_exit, kind="danger")

        src = self.source
        pct = "{:.0%}"
        self.slider_ch1_act = Slider("CH1 flexor activation", 0.0, 1.0, src.target_activation[0], "", self._on_ch1_slider, "ch1", pct, "target level (switches to CUSTOM)")
        self.slider_ch2_act = Slider("CH2 extensor activation", 0.0, 1.0, src.target_activation[1], "", self._on_ch2_slider, "ch2", pct, "target level (switches to CUSTOM)")
        self.slider_noise = Slider("Noise floor", 0.5, 20.0, src.noise_floor_uv, "µV", lambda v: src.set_parameters(noise_floor_uv=v), "noise", help_text="broadband electrode noise")
        self.slider_mains = Slider("50 Hz mains", 0.0, 80.0, src.mains_50hz_amp_uv, "µV", lambda v: src.set_parameters(mains_50hz_amp_uv=v), "mains", help_text="power-line interference")
        self.slider_artifact = Slider("Motion artifact", 0.0, 2.0, src.artifact_strength, "×", lambda v: src.set_parameters(artifact_strength=v), "artifact", "{:.2f}", "movement artifact gain")
        self.slider_scale = Slider("Oscilloscope range", 100.0, 600.0, self.voltage_scale_uv, "µV", self._on_scale_slider, "scale", "{:.0f}", "display only (±)")
        self.sliders = [self.slider_ch1_act, self.slider_ch2_act, self.slider_noise, self.slider_mains, self.slider_artifact, self.slider_scale]
        for sl in self.sliders:   # every control reports which parameter it changed
            sl.callback = (lambda v, sl=sl, cb=sl.callback: (cb(v), self._param_changed(sl, v)))
        # Scenario feedback: APPLIED only from pipeline snapshots (pipeline_feedback()).
        self.tracker = K.ScenarioTracker(scenario_ctrl.active_scenario)
        self.sent_seq = lambda: 0          # main.py: number of commands forwarded to the pipeline
        self.param_fb: Optional[Dict] = None
        self._acked_params: Optional[Dict[str, float]] = None
        self._applied_mark: Optional[float] = None
        self._quality_seen: set = set()
        self.evaluation: Dict = {"status": "APPLYING", "observed": "", "detail": "", "event": None}
        self._update_scenario_button_states()
        self.resize(surface.get_size())

    # ------------------------------------------------------------------ public API
    def resize(self, size: Tuple[int, int]) -> None:
        self.ui.set_size(*size)
        self._layout(*size)

    def trigger_toast(self, msg: str, duration: float = 2.2) -> None:
        self.toast.show(msg, duration)

    def toggle_help(self) -> None:
        self.show_help = not self.show_help

    def toggle_pause(self) -> None:
        self.is_paused = not self.is_paused
        self.btn_pause.active = self.is_paused
        self.btn_pause.text = "Resume" if self.is_paused else "Pause"
        self.trigger_toast("Simulation paused" if self.is_paused else "Simulation resumed")

    def reset_simulation(self) -> None:
        self.source.reset()
        self.scenario_ctrl.apply_scenario("RELAXED")
        self.tracker.request("RELAXED", self.sent_seq(), "reset")
        self.is_paused = False
        self.btn_pause.active = False
        self.btn_pause.text = "Pause"
        self._sync_sliders()
        self._update_scenario_button_states()
        self.trigger_toast("Reset to RELAXED scenario")

    def select_scenario(self, scenario_key: str, source: str = "dashboard") -> None:
        self.scenario_ctrl.apply_scenario(scenario_key)
        self.tracker.request(scenario_key, self.sent_seq(), source)
        self._update_scenario_button_states()
        self._sync_sliders()
        self.trigger_toast(f"SCENARIO SELECTED: {scenario_key} — applying…", 1.5)

    def _update_scenario_button_states(self) -> None:
        is_custom = self.scenario_ctrl.active_scenario == "CUSTOM"
        for s in self.sliders[:5]:
            s.is_highlighted = is_custom
        self.slider_scale.is_highlighted = True

    # ------------------------------------------------------------------ actions
    def _sync_sliders(self) -> None:
        src = self.source
        self.slider_ch1_act.set_value(src.target_activation[0])
        self.slider_ch2_act.set_value(src.target_activation[1])
        self.slider_noise.set_value(src.noise_floor_uv)
        self.slider_mains.set_value(src.mains_50hz_amp_uv)
        self.slider_artifact.set_value(src.artifact_strength)

    def _to_custom(self) -> None:
        was = self.scenario_ctrl.active_scenario
        self.scenario_ctrl.active_scenario = "CUSTOM"
        self.source.active_scenario = "CUSTOM"
        if was != "CUSTOM":
            self.tracker.request("CUSTOM", self.sent_seq(), "slider")

    def _source_params(self) -> Dict[str, float]:
        src = self.source
        return {"ch1": float(src.target_activation[0]), "ch2": float(src.target_activation[1]),
                "noise": float(src.noise_floor_uv), "mains": float(src.mains_50hz_amp_uv), "artifact": float(src.artifact_strength)}

    def _param_changed(self, sl: Slider, val: float) -> None:
        """Immediate 'PARAMETERS UPDATED' feedback; pipeline parameters confirmed later."""
        text = f"{sl.label} {sl.fmt.format(val)}{(' ' + sl.unit) if sl.unit else ''}"
        prev = self.param_fb
        before = prev["before"] if (prev and prev["key"] == sl.param_id and prev["state"] == "APPLYING") else self._acked_params
        local = sl.param_id == "scale"
        self.param_fb = {"key": sl.param_id, "text": text, "need": self.sent_seq(), "state": "LOCAL" if local else "APPLYING",
                         "t": K.time.monotonic(), "before": before, "changed": None}
        head = "CUSTOM — PARAMETERS UPDATED" if self.scenario_ctrl.active_scenario == "CUSTOM" else "PARAMETERS UPDATED"
        self.trigger_toast(f"{head}: {text}" + (" (display only)" if local else " (applying…)"), 1.5)

    # ------------------------------------------------------------------ pipeline acknowledgement
    def pipeline_feedback(self, scenario: Optional[str], cmd_seq: Optional[int],
                          params: Optional[Dict[str, float]] = None) -> None:
        """Called once per frame with the pipeline snapshot's scenario, command sequence number
        and source parameters. This is the only path that can mark a change APPLIED."""
        tr = self.tracker
        tr.feedback(scenario, cmd_seq)
        for msg, err in tr.notices:
            self.toast.show(msg, 3.0 if err else 2.4, "error" if err else "success")
        tr.notices.clear()
        if tr.state == "APPLIED" and tr.t_applied != self._applied_mark:
            self._applied_mark = tr.t_applied
            self._quality_seen = set()
            if tr.source == "external":
                self._sync_sliders()
                self._update_scenario_button_states()
        seq = int(cmd_seq or 0)
        pf = self.param_fb
        if pf is not None and pf["state"] == "APPLYING":
            want = self._source_params()
            if params is not None and seq >= pf["need"] and all(abs(params.get(k, 1e18) - v) <= 1e-6 for k, v in want.items()):
                before = pf["before"] or {}
                pf["changed"] = [k for k in params if k in before and abs(params[k] - before[k]) > 1e-6]
                pf["state"], pf["t"] = "APPLIED", K.time.monotonic()
                only = pf["changed"] == [pf["key"]]
                head = "CUSTOM — PARAMETERS UPDATED" if tr.requested == "CUSTOM" else "PARAMETERS UPDATED"
                self.toast.show(f"{head}: {pf['text']}" + ("" if only else " (other parameters changed)"), 2.4,
                                "success" if only else "error")
            elif K.time.monotonic() - pf["t"] > K.ScenarioTracker.TIMEOUT_S:
                pf["state"] = "TIMEOUT"
                self.toast.show(f"PARAMETER NOT ACKNOWLEDGED: {pf['text']}", 3.0, "error")
        if params is not None and seq >= self.sent_seq():
            self._acked_params = dict(params)

    def _evaluate(self, gs, quality: Tuple[str, str], features: Dict) -> Dict:
        """Expected vs actual classifier output after the pipeline acknowledged the scenario."""
        tr = self.tracker
        name = tr.requested
        cur = getattr(gs, "current_gesture", "REST")
        if tr.state != "APPLIED":
            return {"status": tr.state, "observed": f"Gesture {cur} · quality {quality[0]}", "detail": STATE_TEXT.get(tr.state, ""), "event": None}
        t = tr.since_applied()
        if t >= 0.5:
            self._quality_seen.add(quality[0])
        evs = [e for e in getattr(gs, "recent_events", []) if e.timestamp >= tr.wall_applied]
        last = evs[-1] if evs else None
        ev_txt = f"last event {last.gesture} ({last.confidence * 100:.0f} %)" if last else "no confirmed event since the change"
        late = t > EMG_WINDOW.get(name, EMG_WINDOW_DEFAULT)
        res = {"event": last}
        if name == "CUSTOM":
            res.update(status="OBSERVED", observed=f"Gesture {cur} · {ev_txt}", detail="No fixed expectation for custom levels; observed output only.")
            return res
        if t < EMG_SETTLE_S:
            res.update(status="WAITING", observed=f"Gesture {cur} · quality {quality[0]}",
                       detail=f"Settling: the 0.5 s quality window still holds the previous scenario ({t:.1f} / {EMG_SETTLE_S:.1f} s).")
            return res
        if quality[0] == "INVALID" and name != "SIGNAL LOSS":
            res.update(status="INVALID", observed=f"Quality INVALID: {quality[1]}", detail="Signal invalid; classifier output not meaningful.")
            return res
        kind, want = EMG_RULES[name]
        if kind == "current":
            ok = cur in want and quality[0] == "VALID"
            obs = f"Gesture {cur} · quality {quality[0]}"
        elif kind == "event":
            hits = [e for e in evs if e.gesture in want]
            ok = bool(hits) or cur in want
            if hits:
                res["event"] = hits[-1]
                ev_txt = f"{hits[-1].gesture} confirmed ({hits[-1].confidence * 100:.0f} %)"
            obs = f"Gesture {cur} · {ev_txt}"
        elif kind == "repeat":
            n = sum(1 for e in evs if e.gesture in want)
            ok = n >= 2
            obs = f"{n} × {next(iter(want))} since the change · gesture {cur}"
        else:
            stray = [e for e in evs if e.gesture in GESTURE_EVENTS and e.timestamp >= tr.wall_applied + 1.0]
            ok = want in self._quality_seen and not stray
            obs = f"Quality {quality[0]} ({quality[1]}) · gesture {cur}" + (f" · unexpected {stray[-1].gesture}" if stray else "")
            if ok and quality[0] != want:
                obs = f"Quality {want} seen since the change (now {quality[0]}) · gesture {cur}"
        res.update(status="PASS" if ok else ("MISMATCH" if late else "WAITING"), observed=obs,
                   detail="Matches the expected classifier output." if ok else
                   (f"Not observed within {EMG_WINDOW.get(name, EMG_WINDOW_DEFAULT):.1f} s." if late else "Waiting for the expected output…"))
        return res

    def _draw_transition(self) -> None:
        tr = self.tracker
        if tr.state in ("SELECTED", "APPLYING"):
            K.transition_banner(self.ui, self.surface, self.rect_content,
                                f"APPLYING {tr.requested} … waiting for pipeline acknowledgement",
                                (K.time.monotonic() - tr.t_request) / tr.TIMEOUT_S, K.WARN)
        elif tr.state == "TIMEOUT":
            K.transition_banner(self.ui, self.surface, self.rect_content,
                                f"! {tr.requested} NOT ACKNOWLEDGED by the pipeline (2 s timeout)", 1.0, K.BAD)
        elif tr.state == "APPLIED" and self.evaluation.get("status") == "WAITING":
            win = EMG_WINDOW.get(tr.requested, EMG_WINDOW_DEFAULT)
            K.transition_banner(self.ui, self.surface, self.rect_content,
                                f"{tr.requested} APPLIED · waiting for the classifier response {tr.since_applied():.1f} / {win:.1f} s",
                                tr.since_applied() / win, K.GOOD)

    def _on_ch1_slider(self, val: float) -> None:
        self._to_custom()
        self._update_scenario_button_states()
        self.source.set_activations(val, self.source.target_activation[1])

    def _on_ch2_slider(self, val: float) -> None:
        self._to_custom()
        self._update_scenario_button_states()
        self.source.set_activations(self.source.target_activation[0], val)

    def _on_scale_slider(self, val: float) -> None:
        self.voltage_scale_uv = float(val)

    def _on_nav_tab_click(self, tab: str) -> None:
        self.active_view = self.active_nav_tab = tab
        self._layout(*self.surface.get_size())

    def _set_filtered(self, on: bool) -> None:
        self.is_filtered_view = on
        self.btn_filt.active, self.btn_raw.active = on, not on

    def _toggle_debug(self) -> None:
        self.show_debug = not self.show_debug
        self.btn_debug.active = self.show_debug

    def _confirm_exit(self) -> None:
        self.exit_dialog_open = False
        pygame.event.post(pygame.event.Event(pygame.QUIT))

    # ------------------------------------------------------------------ events
    def handle_event(self, event: pygame.event.Event) -> bool:
        if self.exit_dialog_open:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_y:
                self._confirm_exit()
            elif event.type == pygame.KEYDOWN and event.key in (pygame.K_n, pygame.K_ESCAPE):
                self.exit_dialog_open = False
            self.btn_exit_cancel.handle_event(event)
            self.btn_exit_confirm.handle_event(event)
            return True
        if self.show_help:
            if (event.type == pygame.KEYDOWN and event.key in (pygame.K_h, pygame.K_F1, pygame.K_ESCAPE)) or event.type == pygame.MOUSEBUTTONDOWN:
                self.show_help = False
            return True
        if event.type == pygame.KEYDOWN:
            k = event.key
            keymap = {pygame.K_m: "50 Hz MAINS INTERFERENCE", pygame.K_p: "POOR ELECTRODE CONTACT",
                      pygame.K_c: "CUSTOM", pygame.K_0: "SIGNAL LOSS"}
            order = [s.key for s in SCENARIOS]
            if k in (pygame.K_h, pygame.K_F1):
                self.toggle_help()
            elif k == pygame.K_d:
                self._toggle_debug()
            elif k == pygame.K_SPACE:
                self.toggle_pause()
            elif k == pygame.K_u and self.btn_udp.callback:
                self.btn_udp.callback()
            elif k == pygame.K_f:
                self._set_filtered(not self.is_filtered_view)
            elif k == pygame.K_TAB:
                self._on_nav_tab_click(self.VIEWS[(self.VIEWS.index(self.active_view) + 1) % 3])
            elif k in keymap:
                self.select_scenario(keymap[k], "keyboard")
            elif pygame.K_1 <= k <= pygame.K_9:
                self.select_scenario(order[k - pygame.K_1], "keyboard")
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for s in self.sliders:
                if s.contains_point(event.pos):
                    self.active_slider = s
                    s.start_drag(event.pos)
                    return True
        if event.type == pygame.MOUSEMOTION and self.active_slider is not None:
            self.active_slider.update_drag(event.pos)
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.active_slider is not None:
            self.active_slider.end_drag()
            self.active_slider = None
            return True
        for b in self._buttons():
            if b.handle_event(event):
                return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for r, key in self.scenario_cards:
                if r.collidepoint(event.pos):
                    self.select_scenario(key, "mouse")
                    return True
        return False

    def _buttons(self) -> List[Button]:
        out = self.nav_buttons + [self.btn_pause, self.btn_reset, self.btn_udp, self.btn_debug, self.btn_help]
        if self.active_view != "SCENARIOS":
            out += [self.btn_raw, self.btn_filt]
        return out

    # ------------------------------------------------------------------ layout
    def _layout(self, w: int, h: int) -> None:
        ui = self.ui
        m, g = ui.px(12), ui.px(10)
        self.m, self.gap = m, g
        self.row1_h = max(ui.px(32), ui.line_h("brand") + ui.line_h("tiny")) + ui.px(14)
        self.rect_header = pygame.Rect(0, 0, w, self.row1_h + ui.px(28) + ui.px(12))
        self.rect_footer = pygame.Rect(0, h - 32, w, 32)
        c = pygame.Rect(m, self.rect_header.bottom + g, w - 2 * m, self.rect_footer.y - self.rect_header.bottom - 2 * g)
        self.rect_content = c
        bh = ui.px(32)
        y1 = (self.row1_h - bh) // 2
        x = ui.px(16) + max(ui.width("EMG Simulation Laboratory", "brand"), ui.width("Synthetic 2-channel surface EMG · 1000 Hz", "tiny")) + ui.px(24)
        for b in self.nav_buttons:
            b.rect = pygame.Rect(x, y1, ui.px(118), bh)
            x += ui.px(122)
        xr = w - ui.px(14)
        for b, bw in zip([self.btn_help, self.btn_debug, self.btn_udp, self.btn_reset, self.btn_pause],
                         [70, 84, 132, 76, 86]):
            xr -= ui.px(bw)
            b.rect = pygame.Rect(xr, y1, ui.px(bw), bh)
            xr -= ui.px(6)
        for s in self.sliders:
            s.set_rect(pygame.Rect(0, 0, 0, 0), 0)
        if self.active_view == "OVERVIEW":
            left, right = K.split_h(c, [0.58, 0.42], g)
            self.rect_osc_panel, self.rect_env_panel = K.split_v(left, [0.55, 0.45], g)
            self.rect_act_panel, self.rect_gesture_panel = K.split_v(right, [0.56, 0.44], g)
        elif self.active_view == "SIGNALS":
            left, right = K.split_h(c, [0.6, 0.4], g)
            self.rect_osc_panel, self.rect_env_panel = K.split_v(left, [0.55, 0.45], g)
            self.rect_psd_panel, self.rect_feat_panel = K.split_v(right, [0.55, 0.45], g)
        else:
            self.rect_scen_panel, right = K.split_h(c, [0.56, 0.44], g)
            self.rect_custom_panel, self.rect_live_panel = K.split_v(right, [0.5, 0.5], g)
            self.rect_osc_panel = self.rect_scen_panel  # (kept for API consumers)
            self._layout_sliders()
        dw, dh = ui.px(420), ui.px(170)
        self.rect_exit_dialog = pygame.Rect((w - dw) // 2, (h - dh) // 2, dw, dh)
        self.btn_exit_cancel.rect = pygame.Rect(self.rect_exit_dialog.x + ui.px(24), self.rect_exit_dialog.bottom - ui.px(52), ui.px(170), ui.px(34))
        self.btn_exit_confirm.rect = pygame.Rect(self.rect_exit_dialog.right - ui.px(194), self.rect_exit_dialog.bottom - ui.px(52), ui.px(170), ui.px(34))

    def _custom_rows(self) -> List[pygame.Rect]:
        ui = self.ui
        r = self.rect_custom_panel
        c = pygame.Rect(r.x + ui.px(14), r.y + ui.px(10) + ui.line_h("section") + ui.px(8), r.w - ui.px(28),
                        r.h - ui.px(24) - ui.line_h("section") - ui.px(8))
        return K.split_v(c, [1, 1], ui.px(10))

    def _layout_sliders(self) -> None:
        ui = self.ui
        rows = self._custom_rows()
        groups = [(rows[0], [self.slider_ch1_act, self.slider_ch2_act, self.slider_scale]),
                  (rows[1], [self.slider_noise, self.slider_mains, self.slider_artifact])]
        for row, sl in groups:
            cells = K.split_h(row, [1, 1, 1], ui.px(26))
            ty = row.y + max(ui.line_h("section") + ui.line_h("small") + ui.px(22), row.h // 2 - ui.px(4))
            for s, cell in zip(sl, cells):
                s.set_rect(pygame.Rect(cell.x + ui.px(4), ty, cell.w - ui.px(8), ui.px(16)), grab=ui.px(14))

    # ------------------------------------------------------------------ drawing
    def draw(self, raw_buffer: np.ndarray, filtered_buffer: np.ndarray, rectified_buffer: np.ndarray,
             envelope_buffer: np.ndarray, features: Dict, spectral_metrics: Dict, telemetry: TelemetryState,
             gesture_state=None, dt: float = 1 / 60) -> None:
        s = self.surface
        if gesture_state is None:   # original signature allowed omitting it
            gesture_state = GestureState()
        if (self.rect_header.w, self.rect_footer.bottom) != s.get_size():
            self.resize(s.get_size())
        if self._anatomy is None:
            self._anatomy = _Anatomy()
        s.fill(K.BG)
        rt = self._runtime(telemetry)
        quality = emg_quality(raw_buffer, filtered_buffer, telemetry.signal_valid)
        self.evaluation = self._evaluate(gesture_state, quality, features)
        self._draw_header(rt, quality, gesture_state)
        if self.active_view == "OVERVIEW":
            self._draw_osc(self.rect_osc_panel, raw_buffer, filtered_buffer, features)
            self._draw_envelope(self.rect_env_panel, rectified_buffer, envelope_buffer)
            self._draw_activation(self.rect_act_panel, features, telemetry, gesture_state)
            self._draw_gesture(self.rect_gesture_panel, gesture_state, rt)
        elif self.active_view == "SIGNALS":
            self._draw_osc(self.rect_osc_panel, raw_buffer, filtered_buffer, features)
            self._draw_envelope(self.rect_env_panel, rectified_buffer, envelope_buffer)
            self._draw_psd(self.rect_psd_panel, spectral_metrics, features)
            self._draw_features(self.rect_feat_panel, features)
        else:
            self._draw_scenarios(self.rect_scen_panel)
            self._draw_custom(self.rect_custom_panel)
            self._draw_live(self.rect_live_panel, features, gesture_state, quality)
        self._draw_transition()
        self._draw_footer(rt, telemetry)
        if self.show_debug:
            self._draw_debug(raw_buffer, features, spectral_metrics, rt, gesture_state)
        self.toast.draw(self.ui, s, dt, THEME.accent, self.rect_footer.y)
        if self.show_help:
            self._draw_help()
        if self.exit_dialog_open:
            self._draw_exit()

    def _runtime(self, t: TelemetryState) -> Dict:
        rt = {"udp_active": t.udp_active, "send_rate": t.udp_packet_rate, "packets_sent": t.udp_packets_sent,
              "send_errors": t.udp_send_errors, "last_error": t.udp_last_error, "fps": t.fps,
              "dsp_ms": t.dsp_latency_ms, "samples": t.samples_generated_total, "pipeline_hz": 0.0, "uptime": ""}
        rt.update(self.runtime)
        rt["sender_state"] = ("ERROR" if rt.get("error_recent") else "SENDING") if rt["udp_active"] else ("ERROR" if rt["last_error"] else "OFF")
        self.btn_udp.active = bool(rt["udp_active"])
        self.btn_udp.text = "Stop sending" if rt["udp_active"] else "Start sending"
        return rt

    # -- header / footer -----------------------------------------------------------
    def _draw_header(self, rt: Dict, quality: Tuple[str, str], gs) -> None:
        ui, s = self.ui, self.surface
        hr = self.rect_header
        pygame.draw.rect(s, (12, 15, 14), hr)
        pygame.draw.line(s, K.EDGE_SOFT, (0, hr.bottom - 1), (hr.w, hr.bottom - 1))
        by = (self.row1_h - ui.line_h("brand") - ui.line_h("tiny")) // 2
        pygame.draw.rect(s, THEME.accent, (ui.px(16), by + ui.px(3), ui.px(4), ui.line_h("brand") + ui.line_h("tiny") - ui.px(6)), border_radius=2)
        ui.text(s, "EMG Simulation Laboratory", (ui.px(26), by), "brand", K.TEXT)
        ui.text(s, "Synthetic 2-channel surface EMG · 1000 Hz", (ui.px(26), by + ui.line_h("brand")), "tiny", K.MUTED)
        for b in self.nav_buttons:
            b.active = b.text == self.active_view
            b.draw(ui, s, THEME.accent)
        for b in (self.btn_pause, self.btn_reset, self.btn_udp, self.btn_debug, self.btn_help):
            b.draw(ui, s, THEME.accent)
        cur = getattr(gs, "current_gesture", "REST")
        ev = self.evaluation
        chips = [
            ("SCENARIO", self.tracker.badge(), self.tracker.state),
            ("RESPONSE", ev["status"], ev["status"]),
            ("SERVICE", "RUNNING", "RUNNING"),
            ("UDP SENDER", f"{rt['sender_state']} · {rt['send_rate']:.1f} packets/s" if rt["udp_active"] else rt["sender_state"], rt["sender_state"]),
            ("SIGNAL QUALITY", quality[0], quality[0]),
            ("CURRENT GESTURE", cur, "NEUTRAL"),
            ("SIMULATION", "PAUSED" if self.is_paused else "RUNNING", "PAUSED" if self.is_paused else "RUNNING"),
        ]
        x = ui.px(16)
        for lbl, val, st in chips:
            wn = K.chip_width(ui, lbl, val)
            if x + wn > hr.w - ui.px(16):
                break
            K.chip(ui, s, x, self.row1_h, lbl, val, st, ui.px(28))
            x += wn + ui.px(8)

    def _draw_footer(self, rt: Dict, t: TelemetryState) -> None:
        ui, s = self.ui, self.surface
        fr = self.rect_footer
        pygame.draw.rect(s, (12, 15, 14), fr)
        pygame.draw.line(s, K.EDGE_SOFT, (0, fr.y), (fr.w, fr.y))
        items = [f"{rt['fps']:.0f} FPS", f"DSP execution {rt['dsp_ms']:.1f} ms",
                 f"Feature update {rt['pipeline_hz']:.1f} Hz" if rt["pipeline_hz"] else "Feature update 30 Hz",
                 f"Sample rate {SAMPLE_RATE_HZ} Hz", f"Samples {rt['samples']:,}", f"Packets sent {rt['packets_sent']:,}",
                 f"Send errors {rt['send_errors']}", f"Destination {UDP_HOST}:{UDP_PORT}", rt.get("uptime", "")]
        hint = "1–9 · 0 · M · P · C scenario · Space pause · R reset · U UDP · F raw/filtered · Tab view · D debug · H help"
        hw = ui.width(hint, "tiny")
        x = ui.px(14)
        for it in items:
            if not it:
                continue
            iw = ui.width(it, "tiny")
            if x + iw > fr.w - hw - ui.px(30):
                break
            ui.text(s, it, (x, fr.centery), "tiny", K.TEXT_2, anchor="midleft")
            x += iw + ui.px(18)
        ui.text(s, hint, (fr.right - ui.px(14), fr.centery), "tiny", K.MUTED, anchor="midright", max_w=max(0, fr.w - x - ui.px(20)))

    def _plate(self, x: int, y: int, text: str, role: str, color, right: bool = False) -> None:
        ui, s = self.ui, self.surface
        img = ui.render(text, role, color)
        r = pygame.Rect(0, 0, img.get_width() + ui.px(10), img.get_height() + ui.px(2))
        if right:
            r.topright = (x, y)
        else:
            r.topleft = (x, y)
        pygame.draw.rect(s, (10, 12, 12), r, border_radius=ui.px(4))
        s.blit(img, (r.x + ui.px(5), r.y + ui.px(1)))

    # -- signals ------------------------------------------------------------------------
    def _draw_osc(self, rect: pygame.Rect, raw: np.ndarray, filtered: np.ndarray, features: Dict) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Dual-channel oscilloscope", accent=THEME.accent)
        bw = ui.px(84)
        self.btn_filt.rect = pygame.Rect(c.right - bw, rect.y + ui.px(7), bw, ui.px(24))
        self.btn_raw.rect = pygame.Rect(c.right - 2 * bw - ui.px(6), rect.y + ui.px(7), bw, ui.px(24))
        self.btn_raw.draw(ui, s, THEME.accent)
        self.btn_filt.draw(ui, s, THEME.accent)
        data = filtered if self.is_filtered_view else raw
        sc = self.voltage_scale_uv
        strips = K.split_v(pygame.Rect(c.x, c.y, c.w, c.h - ui.line_h("tiny") * 2 - ui.px(6)), [1, 1], ui.px(6))
        for i, ((key, name, pos, col), sr) in enumerate(zip(CHANNELS, strips)):
            area = K.plot_area(ui, sr, left=50, bottom=2)
            K.axes(ui, s, area, (-WINDOW_SEC, 0), (-sc, sc), [-2, -1], [-sc / 2, 0, sc / 2], show_x=False, y_fmt="{:+.0f}")
            ys = np.asarray(data[i, -DISPLAY_SAMPLES:])
            K.trace(s, area, ys, (-sc, sc), col, 1)
            self._plate(area.x + ui.px(4), area.y + ui.px(3), f"{name} · {pos}", "small", col)
            rms = features.get(key).rms if key in features else 0.0
            self._plate(area.right - ui.px(4), area.y + ui.px(3), f"RMS {rms:.1f} µV", "small", K.TEXT_2, right=True)
        area = K.plot_area(ui, strips[-1], left=50, bottom=2)
        for xv in (-3, -2, -1, 0):
            x = area.x + int((xv + WINDOW_SEC) / WINDOW_SEC * area.w)
            ui.text(s, f"{xv:g}", (x, area.bottom + ui.px(3)), "tiny", K.MUTED, anchor="midtop")
        mode = "filtered 20–450 Hz" if self.is_filtered_view else "raw"
        ui.text(s, f"Time (s)  ·  amplitude µV, ±{sc:.0f} µV range  ·  {mode}", (area.centerx, c.bottom), "tiny", K.TEXT_2, anchor="midbottom", max_w=c.w)

    def _draw_envelope(self, rect: pygame.Rect, rect_buf: np.ndarray, env_buf: np.ndarray) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Rectified signal & linear envelope", right="envelope = 6 Hz low-pass of rectified", accent=THEME.accent)
        n = DISPLAY_SAMPLES
        rb, eb = np.asarray(rect_buf)[:, -n:], np.asarray(env_buf)[:, -n:]
        top = max(30.0, float(np.max(eb)) * 1.4 if eb.size else 30.0)
        yt = K.nice_ticks(0, top, 3)
        top = max(top, yt[-1])
        area = K.plot_area(ui, c, left=50, x_label=True)
        K.axes(ui, s, area, (-WINDOW_SEC, 0), (0, top), [-3, -2, -1, 0], yt, x_label="Time (s)", y_label="µV", y_fmt="{:.0f}")
        for i, (_, name, _, col) in enumerate(CHANNELS):
            K.trace(s, area, rb[i], (0, top), K.lerp_color(K.BG, col, 0.16), 1)
        for i, (_, name, _, col) in enumerate(CHANNELS):
            K.trace(s, area, eb[i], (0, top), col, 2)
        y = area.y + ui.px(4)
        for _, name, _, col in CHANNELS:
            self._plate(area.right - ui.px(4), y, name + " envelope", "small", col, right=True)
            y += ui.line_h("small") + ui.px(6)
        self._plate(area.right - ui.px(4), y, "faint: full-wave rectified", "tiny", K.MUTED, right=True)

    def _draw_psd(self, rect: pygame.Rect, spec: Dict, features: Dict) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Power spectrum (Welch) & MDF / MNF", accent=THEME.accent)
        freqs, psd = spec.get("freqs"), spec.get("psd")
        if freqs is None or psd is None or len(freqs) < 2:
            return
        psd = np.asarray(psd)
        top = float(np.max(psd)) * 1.15 + 1e-9
        yt = K.nice_ticks(0, top, 3)
        top = max(top, yt[-1])
        area = K.plot_area(ui, c, left=56, x_label=True)
        K.axes(ui, s, area, (0, 500), (0, top), [0, 100, 200, 300, 400, 500], yt, x_label="Frequency (Hz)",
               y_label="PSD µV²/Hz", y_fmt="{:.0f}" if top >= 10 else "{:.2f}")
        for i, (key, name, _, col) in enumerate(CHANNELS):
            K.trace(s, area, psd[i], (0, top), col, 2, xs=freqs, x_range=(0, 500))
            f = features.get(key)
            if f is None:
                continue
            for val, dash in ((f.mdf, 4), (f.mnf, 9)):
                x = area.x + int(min(500, max(0, val)) / 500 * area.w)
                for yy in range(area.y, area.bottom, dash * 2):
                    pygame.draw.line(s, col, (x, yy), (x, min(area.bottom, yy + dash)), 1)
        y = area.y + ui.px(4)
        for key, name, _, col in CHANNELS:
            f = features.get(key)
            if f is not None:
                self._plate(area.right - ui.px(4), y, f"{name}: MDF {f.mdf:.0f} Hz · MNF {f.mnf:.0f} Hz", "small", col, right=True)
            y += ui.line_h("small") + ui.px(6)

    def _draw_features(self, rect: pygame.Rect, features: Dict) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Per-channel features (150 ms window)", accent=THEME.accent)
        rows = [("Activation", lambda f: f"{f.activation * 100:.0f} %"), ("RMS", lambda f: f"{f.rms:.1f} µV"),
                ("MAV", lambda f: f"{f.mav:.1f} µV"), ("Envelope", lambda f: f"{f.envelope:.1f} µV"),
                ("MDF (median frequency)", lambda f: f"{f.mdf:.0f} Hz"), ("MNF (mean frequency)", lambda f: f"{f.mnf:.0f} Hz")]
        cw = [0.46, 0.27, 0.27]
        xs = [c.x, c.x + int(c.w * cw[0]), c.x + int(c.w * (cw[0] + cw[1]))]
        ui.text(s, "Feature", (xs[0], c.y), "tiny", K.MUTED)
        for j, (_, name, _, col) in enumerate(CHANNELS):
            ui.text(s, name, (xs[j + 1] + int(c.w * 0.27) - ui.px(6), c.y), "small", col, anchor="topright")
        lh = ui.line_h("small") + ui.px(7)
        y = c.y + ui.line_h("small") + ui.px(6)
        for label, fn in rows:
            if y + lh > c.bottom:
                break
            pygame.draw.rect(s, K.SURFACE_2, (c.x, y - ui.px(3), c.w, lh - ui.px(2)), border_radius=ui.px(4))
            ui.text(s, label, (xs[0] + ui.px(6), y), "small", K.TEXT_2, max_w=int(c.w * cw[0]))
            for j, (key, *_rest) in enumerate(CHANNELS):
                f = features.get(key)
                ui.text(s, fn(f) if f is not None else "-", (xs[j + 1] + int(c.w * 0.27) - ui.px(6), y), "small", K.TEXT, anchor="topright")
            y += lh

    # -- continuous activation ------------------------------------------------------------
    def _draw_activation(self, rect: pygame.Rect, features: Dict, t: TelemetryState, gs) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Continuous muscle activation", right="simulated, illustrative", accent=THEME.accent)
        flex = features["forearm_flexor"].activation if "forearm_flexor" in features else 0.0
        ext = features["forearm_extensor"].activation if "forearm_extensor" in features else 0.0
        valid = t.signal_valid
        img_h = int(min(c.h * 0.38, (c.w / 2 - ui.px(10)) / 3.0))
        cols = K.split_h(pygame.Rect(c.x, c.y, c.w, img_h + ui.line_h("small") + ui.px(4)), [1, 1], ui.px(12))
        for (view, act, (key, name, pos, col)), cell in zip((("anterior", flex, CHANNELS[0]), ("posterior", ext, CHANNELS[1])), cols):
            pygame.draw.rect(s, K.SURFACE_2, (cell.x, cell.y, cell.w, img_h), border_radius=ui.px(6))
            sc = self._anatomy.scaled(view, img_h - ui.px(8)) if self._anatomy else None
            if sc:
                base, tint = sc
                bx = cell.x + (cell.w - base.get_width()) // 2
                s.blit(base, (bx, cell.y + ui.px(4)))
                if valid:
                    tint.set_alpha(int(25 + 230 * max(0.0, min(1.0, act))))
                    s.blit(tint, (bx, cell.y + ui.px(4)))
            if not valid:
                ui.text(s, "NO VALID SIGNAL", (cell.centerx, cell.y + img_h // 2), "small", K.BAD, anchor="center")
            ui.text(s, f"{name.split()[1]} · {pos}", (cell.x, cell.y + img_h + ui.px(3)), "tiny", K.TEXT_2, max_w=cell.w)
        y = cols[0].bottom + ui.px(10) + ui.line_h("body_b")
        mh = ui.px(14)
        for (key, name, _, col), act in zip(CHANNELS, (flex, ext)):
            K.meter(ui, s, pygame.Rect(c.x, y, c.w, mh), act if valid else 0.0, col, f"{name} activation", f"{act * 100:.0f} %" if valid else "—")
            y += mh + ui.line_h("body_b") + ui.px(10)
        diff = (ext - flex) if valid else 0.0
        ui.text(s, "Differential (extensor − flexor)", (c.x, y - ui.px(4)), "small", K.TEXT_2, anchor="bottomleft")
        ui.text(s, f"{diff:+.2f}", (c.right, y - ui.px(2)), "body_b", K.TEXT, anchor="bottomright")
        K.center_gauge(ui, s, pygame.Rect(c.x, y, c.w, mh), diff, FLEX_C, EXT_C, "− flexor (move −)", "extensor (move +) +", dead_zone=0.10)
        note = "Unity's continuous control uses this signed difference after calibration and a neutral zone. Illustrative simulated activation — not measured muscle force."
        K.draw_wrapped(ui, s, note, pygame.Rect(c.x, y + mh + ui.line_h("tiny") + ui.px(8), c.w, c.bottom - (y + mh + ui.line_h("tiny") + ui.px(8))), "tiny", K.MUTED, max_lines=2)

    # -- discrete gesture recognition -------------------------------------------------------
    def _draw_gesture(self, rect: pygame.Rect, gs, rt: Dict) -> None:
        ui, s = self.ui, self.surface
        prof = K.unity_settings().get("interactionProfile", "Immediate")
        c = K.panel(ui, s, rect, "Discrete gesture recognition", right=f"studio gesture profile {prof}", accent=THEME.accent)
        cur = getattr(gs, "current_gesture", "REST")
        conf = getattr(gs, "confidence", 0.0)
        dur = getattr(gs, "duration_ms", 0.0)
        left, right = K.split_h(c, [0.5, 0.5], ui.px(16))
        ui.text(s, "Recognised gesture (current)", (left.x, left.y), "tiny", K.MUTED)
        ui.text(s, cur, (left.x, left.y + ui.line_h("tiny")), "metric", THEME.accent if cur != "REST" else K.TEXT, max_w=left.w)
        y = left.y + ui.line_h("tiny") + ui.line_h("metric") + ui.px(6)
        K.meter(ui, s, pygame.Rect(left.x, y + ui.line_h("small"), left.w, ui.px(8)), conf, THEME.accent, "Confidence", f"{conf * 100:.0f} %")
        y += ui.line_h("small") + ui.px(16)
        ui.text(s, f"Duration {dur:,.0f} ms · state {getattr(gs, 'current_state', '')}", (left.x, y), "small", K.TEXT_2, max_w=left.w)
        y += ui.line_h("small") + ui.px(6)
        menu_cmd, cont = unity_mapping(cur, dur, prof)
        ui.text(s, "Unity command (studio mapping)", (left.x, y), "tiny", K.MUTED)
        ui.text(s, f"menus: {menu_cmd}", (left.x, y + ui.line_h("tiny")), "small", K.TEXT, max_w=left.w)
        ui.text(s, f"transform/camera: {cont}", (left.x, y + ui.line_h("tiny") + ui.line_h("small")), "small", K.TEXT_2, max_w=left.w)
        ui.text(s, "Mapping only - execution is shown in the studio.", (left.x, left.bottom), "tiny", K.MUTED, anchor="bottomleft", max_w=left.w)
        ui.text(s, "Confirmed events (newest first)", (right.x, right.y), "tiny", K.MUTED)
        ry = right.y + ui.line_h("tiny") + ui.px(4)
        events = list(reversed(getattr(gs, "recent_events", [])))
        if not events:
            ui.text(s, "No events yet", (right.x, ry), "small", K.MUTED)
        for ev in events[:8]:
            if ry + ui.line_h("small") > right.bottom:
                break
            ts = ev.format_log_entry().split("|")[0].strip() if hasattr(ev, "format_log_entry") else ""
            ui.text(s, f"{ev.gesture}", (right.x, ry), "small", K.TEXT, max_w=int(right.w * 0.62))
            ui.text(s, f"{ev.confidence * 100:.0f} % · {ev.duration_ms:.0f} ms", (right.right, ry), "small", K.TEXT_2, anchor="topright")
            ry += ui.line_h("small") + ui.px(3)

    # -- scenarios view --------------------------------------------------------------------
    def _draw_scenarios(self, rect: pygame.Rect) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Scenarios (synthetic stimuli) → expected classifier output", accent=THEME.accent)
        cards = K.grid(c, 3, 5, ui.px(8), ui.px(8))
        self.scenario_cards = []
        tr = self.tracker
        for info, r in zip(SCENARIOS, cards):
            active = info.key == tr.requested
            col = K.STATE_COLORS.get(tr.state, THEME.accent) if active else THEME.accent
            pygame.draw.rect(s, K.lerp_color(K.SURFACE_2, col, 0.18) if active else K.SURFACE_2, r, border_radius=ui.px(6))
            tag_w = 0
            if active:
                pygame.draw.rect(s, col, r, 3, border_radius=ui.px(6))
                tag_w = K.card_state_tag(ui, s, r, tr.state, col)
            hk = ui.text(s, HOTKEYS.get(info.key, ""), (r.x + ui.px(10), r.y + ui.px(6)), "body_b", col if active else K.MUTED)
            tx = max(r.x + ui.px(28), hk.right + ui.px(8))
            ui.text(s, SCEN_TITLE.get(info.key, info.key), (tx, r.y + ui.px(6)), "small", K.TEXT, max_w=r.right - tx - ui.px(6) - tag_w)
            yy = r.y + ui.px(8) + ui.line_h("small")
            ui.text(s, "→ " + EXPECTED.get(info.key, ""), (r.x + ui.px(10), yy), "tiny", K.GOOD if active else K.TEXT_2, max_w=r.w - ui.px(16))
            K.draw_wrapped(ui, s, STIMULUS.get(info.key, info.description), pygame.Rect(r.x + ui.px(10), yy + ui.line_h("tiny") + ui.px(2), r.w - ui.px(16),
                                                               r.bottom - yy - ui.line_h("tiny") - ui.px(6)), "tiny", K.MUTED, max_lines=2)
            self.scenario_cards.append((r, info.key))

    def _draw_custom(self, rect: pygame.Rect) -> None:
        ui, s = self.ui, self.surface
        is_custom = self.scenario_ctrl.active_scenario == "CUSTOM"
        pf = self.param_fb
        recent = pf is not None and pf["state"] != "LOCAL" and K.time.monotonic() - pf["t"] < 4.0
        right = ("CUSTOM — PARAMETERS UPDATED" if recent else "CUSTOM active") if is_custom else \
            ("PARAMETERS UPDATED" if recent else "activation controls switch to CUSTOM")
        c = K.panel(ui, s, rect, "Custom controls (6)", right=right,
                    accent=THEME.accent, right_color=K.GOOD if (is_custom or recent) else K.MUTED)
        self._layout_sliders()
        for row, title in zip(self._custom_rows(), ("MUSCLE ACTIVATION & DISPLAY", "SIGNAL ENVIRONMENT")):
            pygame.draw.rect(s, K.SURFACE_2, row, border_radius=ui.px(6))
            ui.text(s, title, (row.x + ui.px(10), row.y + ui.px(8)), "section", K.TEXT_2)
        for sl in self.sliders:
            sl.draw(ui, s, THEME.accent)
        pf = self.param_fb
        if pf is not None and K.time.monotonic() - pf["t"] < 4.0:
            sl = next((x for x in self.sliders if x.param_id == pf["key"]), None)
            if sl is not None:
                K.changed_param_frame(ui, s, sl, pf["state"])

    def _draw_live(self, rect: pygame.Rect, features: Dict, gs, quality: Tuple[str, str]) -> None:
        ui, s = self.ui, self.surface
        tr, ev = self.tracker, self.evaluation
        c = K.panel(ui, s, rect, f"Live result · {SCEN_TITLE.get(tr.requested, tr.requested)}", right=f"signal quality {quality[0]}",
                    accent=THEME.accent, right_color=K.STATE_COLORS.get(quality[0], K.MUTED))
        flex = features["forearm_flexor"].activation if "forearm_flexor" in features else 0.0
        ext = features["forearm_extensor"].activation if "forearm_extensor" in features else 0.0
        cur = getattr(gs, "current_gesture", "REST")
        conf = getattr(gs, "confidence", 0.0)
        meters_h = ui.line_h("small") + ui.px(30)
        pf = self.param_fb
        show_pf = pf is not None and K.time.monotonic() - pf["t"] < 8.0
        pf_h = ui.line_h("small") + ui.px(6) if show_pf else 0
        top = pygame.Rect(c.x, c.y, c.w, c.h - meters_h - pf_h - ui.px(8))
        left, right = K.split_h(top, [0.34, 0.66], ui.px(14))
        K.status_chip(ui, s, left, ev["status"], ev["detail"])
        prof = K.unity_settings().get("interactionProfile", "Immediate")
        last = ev.get("event")
        shown = last.gesture if last is not None else cur
        menu_cmd, cont = unity_mapping(shown, last.duration_ms if last is not None else getattr(gs, "duration_ms", 0.0), prof)
        K.expected_observed(ui, s, right, f"{EXPECTED.get(tr.requested, '')}  ·  stimulus: {STIMULUS.get(tr.requested, '')}",
                            ev["observed"],
                            extra=[("OBSERVED GESTURE", f"{cur} · confidence {conf * 100:.0f} %"),
                                   ("LAST CONFIRMED EVENT", f"{last.gesture} · {last.confidence * 100:.0f} % · {last.duration_ms:.0f} ms" if last is not None
                                    else "none since the change"),
                                   ("UNITY COMMAND (studio mapping, " + prof + ")", f"{shown}: menus {menu_cmd} · transform {cont}")])
        if show_pf:
            ui.text(s, K.param_feedback_text(pf), (c.x, top.bottom + ui.px(4)), "small", K.STATE_COLORS.get(pf["state"], K.WARN), max_w=c.w)
        my = c.bottom - ui.px(12)
        l, m = K.split_h(pygame.Rect(c.x, my - ui.line_h("small"), c.w, ui.line_h("small") + ui.px(12)), [1, 1], ui.px(16))
        K.meter(ui, s, pygame.Rect(l.x, my, l.w, ui.px(10)), flex, FLEX_C, "CH1 Flexor", f"{flex * 100:.0f} %")
        K.meter(ui, s, pygame.Rect(m.x, my, m.w, ui.px(10)), ext, EXT_C, "CH2 Extensor", f"{ext * 100:.0f} %")

    # -- overlays -----------------------------------------------------------------------
    def _draw_debug(self, raw, features, spec, rt, gs) -> None:
        ui, s = self.ui, self.surface
        r = pygame.Rect(s.get_width() - ui.px(390) - self.m, self.rect_header.bottom + ui.px(8), ui.px(390), ui.px(210))
        pygame.draw.rect(s, (10, 13, 12), r, border_radius=ui.px(8))
        pygame.draw.rect(s, THEME.accent, r, 1, border_radius=ui.px(8))
        lines = ["DEBUG", f"raw buffer {np.shape(raw)} · display {DISPLAY_SAMPLES} samples",
                 f"PSD bins {len(spec.get('freqs', []))} · DSP execution {rt['dsp_ms']:.2f} ms",
                 f"classifier state {getattr(gs, 'current_state', '')} · gesture {getattr(gs, 'current_gesture', '')}",
                 f"activations {[round(features[k].activation, 3) for k, *_ in CHANNELS if k in features]}",
                 f"sender {rt['sender_state']} · {rt['send_rate']:.2f} packets/s · errors {rt['send_errors']}"]
        y = r.y + ui.px(10)
        for ln in lines:
            ui.text(s, ln, (r.x + ui.px(12), y), "mono", THEME.accent if ln == "DEBUG" else K.TEXT_2, max_w=r.w - ui.px(24))
            y += ui.line_h("mono") + ui.px(2)

    def _draw_help(self) -> None:
        ui, s = self.ui, self.surface
        c = K.modal_frame(ui, s, 0.64, 0.76, "Help & terminology", THEME.accent)
        left, right = K.split_h(c, [1, 1], ui.px(24))
        secs = [
            (left, [("Navigation", "Tab or header tabs: Overview, Signals, Scenarios. Scenario keys 1–9, 0 (signal loss), M (mains), P (poor contact), C (custom). Space pause, R reset, U start/stop UDP sender, F raw/filtered, D debug, H help, Esc exit."),
                    ("Three different things", "A scenario is a synthetic stimulus (e.g. RELAXED). The classifier reports a gesture state (e.g. REST, HAND_CLENCH). The Unity studio executes a command (e.g. CONFIRM) according to its gesture profile."),
                    ("Units", "Amplitude µV · activation % (0–100) · PSD µV²/Hz · MDF/MNF Hz · DSP execution ms · feature update Hz · UDP packets/s · rendering FPS.")]),
            (right, [("Unity mapping", "Immediate profile: FLEXOR pulse PREVIOUS, EXTENSOR pulse NEXT, HAND_CLENCH CONFIRM, FLEXOR held ≥ 1 s BACK, DOUBLE_CLENCH ignored. Classic profile: DOUBLE_CLENCH BACK, HAND_CLENCH confirms after the double-clench window. Transform/camera: extensor +, flexor −, REST stops."),
                     ("Status vocabulary", "UDP sender OFF / SENDING / ERROR describes this program only. Unity reports reception (CONNECTED / STALE / DISCONNECTED / INVALID). Signal quality VALID / DEGRADED / INVALID is a display-side check."),
                     ("Disclaimer", "Simulated illustrative activation, not measured muscle force. Not a medical device.")]),
        ]
        for col, items in secs:
            y = col.y
            for t, body in items:
                ui.text(s, t, (col.x, y), "body_b", THEME.accent)
                y = K.draw_wrapped(ui, s, body, pygame.Rect(col.x, y + ui.line_h("body_b"), col.w, col.bottom - y), "small", K.TEXT_2) + ui.px(12)
        ui.text(s, "Click or press H to close", (c.right, c.bottom), "tiny", K.MUTED, anchor="bottomright")

    def _draw_exit(self) -> None:
        ui, s = self.ui, self.surface
        shade = pygame.Surface(s.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 170))
        s.blit(shade, (0, 0))
        c = K.panel(ui, s, self.rect_exit_dialog, "Exit EMG simulator?", accent=THEME.accent)
        ui.text(s, "The UDP sender stops and the pipeline shuts down.", (c.x, c.y), "small", K.TEXT_2, max_w=c.w)
        ui.text(s, "Y = exit · N / Esc = cancel", (c.x, c.y + ui.line_h("small") + ui.px(4)), "tiny", K.MUTED)
        self.btn_exit_cancel.draw(ui, s, THEME.accent)
        self.btn_exit_confirm.draw(ui, s, THEME.accent)
