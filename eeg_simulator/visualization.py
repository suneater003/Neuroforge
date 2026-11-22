"""
EEG Simulation Laboratory - diagnostic dashboard (redesigned on the shared ui_kit design system).

Views (Tab / header tabs):
  OVERVIEW  - brain reference + 10-20 electrode map, live 4-channel EEG, Welch spectrum,
              band power (absolute uV^2 and relative %), Activity Index, signal quality,
              Unity mapping and UDP sender status.
  SIGNALS   - large waveforms, per-channel spectra, per-channel band power and amplitude tables.
  SCENARIOS - the 8 scenarios and the 7 independent custom parameters.

Terminology follows the shared glossary (docs/DASHBOARD_REDESIGN_REPORT.md):
  UDP sender OFF / SENDING / ERROR (never implies Unity reception); signal quality
  VALID / DEGRADED / INVALID; Activity Index = R/(1+R), R = (alpha+beta)/(delta+theta).
The dashboard renders snapshots only; all signal processing runs in the pipeline process.
"""

import os
from typing import Dict, List, Optional, Tuple

import numpy as np
import pygame

from scipy.signal import welch

from config import BANDS, CHANNEL_NAMES, DISPLAY_SAMPLES, SAMPLE_RATE_HZ, UDP_HOST, UDP_PORT
from scenarios import SCENARIO_DESCRIPTIONS, SCENARIO_LIST, SCENARIO_PRESETS, ScenarioController
import ui_kit as K
from ui_kit import Button, Slider

THEME = K.EEG_THEME
BAND_ORDER = ["delta", "theta", "alpha", "beta"]
BAND_NAMES = {"delta": "Delta", "theta": "Theta", "alpha": "Alpha", "beta": "Beta"}
BAND_SYMBOL = {"delta": "δ", "theta": "θ", "alpha": "α", "beta": "β"}
BAND_COLORS = {"delta": (200, 96, 96), "theta": (232, 140, 72), "alpha": (244, 194, 86), "beta": (140, 170, 232)}
CH_COLORS = [(244, 166, 98), (226, 120, 88), (246, 200, 110), (214, 140, 176)]
CH_POSITION = {"Fp1": "left prefrontal", "Fp2": "right prefrontal", "C3": "left central", "O1": "left occipital"}
UNITY_ROLE = {"alpha": "→ Deformation", "beta": "→ Material Glow and Light", "delta": "not mapped", "theta": "not mapped"}
EEG_SCALE_UV = 60.0
WINDOW_SEC = DISPLAY_SAMPLES / SAMPLE_RATE_HZ
QUALITY_SAMPLES = int(1.5 * SAMPLE_RATE_HZ)
HF_SHARE_LIMIT = 0.20
SLOW_EXCURSION_UV = 60.0
SCEN_SHORT = {"NOISY ENVIRONMENT": "NOISY ENV", "MOTION ARTIFACT": "MOTION ARTIFACT"}

CUSTOM_DEFS = [  # key, label, min, max, unit, group
    ("alpha_amp", "Alpha amplitude", 0.0, 80.0, "µV", "Band amplitudes"),
    ("beta_amp", "Beta amplitude", 0.0, 50.0, "µV", "Band amplitudes"),
    ("theta_amp", "Theta amplitude", 0.0, 60.0, "µV", "Band amplitudes"),
    ("delta_amp", "Delta amplitude", 0.0, 50.0, "µV", "Band amplitudes"),
    ("noise_level", "Noise", 0.0, 35.0, "µV", "Environment"),
    ("mains_50hz_level", "50 Hz mains", 0.0, 40.0, "µV", "Environment"),
    ("artifact_strength", "Artifact strength", 0.0, 3.0, "×", "Environment"),
]


CUSTOM_HELP = {
    "alpha_amp": "8–13 Hz rhythm amplitude", "beta_amp": "13–30 Hz rhythm amplitude",
    "theta_amp": "4–8 Hz rhythm amplitude", "delta_amp": "0.5–4 Hz rhythm amplitude",
    "noise_level": "broadband background noise", "mains_50hz_level": "power-line interference",
    "artifact_strength": "blink / motion artifact gain",
}


def signal_quality(raw: np.ndarray, filtered: np.ndarray) -> Tuple[str, str]:
    """Display-side quality heuristic (not transmitted to Unity). Thresholds were set from
    measurements of all 8 scenarios through the real generator (SCENARIO_FEEDBACK_REPORT.md):
      INVALID  - non-finite samples, or a flat channel (< 0.5 uV RMS filtered, last 0.5 s).
      DEGRADED - high-frequency share > 0.20: power >= 45 Hz / power >= 0.5 Hz of the raw signal
                 over the last 1.5 s (clean scenarios <= 0.04, NOISY ENVIRONMENT >= 0.45); or
               - slow excursion > 60 uV: largest |0.25 s moving average| of the mean-removed raw
                 signal (clean scenarios <= 26 uV, MOTION ARTIFACT transients 100-320 uV)."""
    n = int(0.5 * SAMPLE_RATE_HZ)
    r_all = np.asarray(raw)
    if not np.all(np.isfinite(r_all[:, -QUALITY_SAMPLES:])):
        return "INVALID", "non-finite samples"
    f = np.asarray(filtered)[:, -n:]
    rms = np.sqrt(np.mean(f ** 2, axis=1))
    flat = [CHANNEL_NAMES[i] for i, v in enumerate(rms) if v < 0.5]
    if flat:
        return "INVALID", "flat channel: " + ", ".join(flat) + " (< 0.5 µV RMS)"
    r = r_all[:, -QUALITY_SAMPLES:]
    freqs, pxx = welch(r, fs=SAMPLE_RATE_HZ, nperseg=min(256, r.shape[1]), axis=1)
    total = np.sum(pxx[:, freqs >= 0.5], axis=1)
    hf = np.sum(pxx[:, freqs >= 45.0], axis=1) / np.maximum(total, 1e-12)
    if np.max(hf) > HF_SHARE_LIMIT:
        ch = CHANNEL_NAMES[int(np.argmax(hf))]
        return "DEGRADED", f"{ch}: high-frequency noise share {np.max(hf):.2f} (limit {HF_SHARE_LIMIT:.2f})"
    k = int(0.25 * SAMPLE_RATE_HZ)
    centred = r - r.mean(axis=1, keepdims=True)
    slow = np.array([np.max(np.abs(np.convolve(c, np.ones(k) / k, mode="valid"))) for c in centred])
    if np.max(slow) > SLOW_EXCURSION_UV:
        ch = CHANNEL_NAMES[int(np.argmax(slow))]
        return "DEGRADED", f"{ch}: movement excursion {np.max(slow):.0f} µV (limit {SLOW_EXCURSION_UV:.0f} µV)"
    return "VALID", "all 4 channels within range"


# Scenario feedback -----------------------------------------------------------------------
SETTLE_S = 2.5          # 1.5 s Welch window + band-power smoothing (measured: shares stable after ~2 s)
BASELINE_MARGIN = 0.05
EVAL_TAU_S = 0.75       # smoothing of band shares used for the PASS/WAITING decision  # band share must exceed the REST baseline by >= 5 percentage points
DOMINANT = {"HIGH ALPHA": "alpha", "HIGH BETA": "beta", "HIGH THETA": "theta"}
EEG_EXPECT = {
    "REST": "Alpha is the dominant band (resting rhythm). Recorded as the REST baseline used for comparison.",
    "HIGH ALPHA": "Alpha becomes the dominant band and rises at least 5 percentage points above the REST baseline.",
    "HIGH BETA": "Beta becomes the dominant band and rises at least 5 percentage points above the REST baseline.",
    "HIGH THETA": "Theta becomes the dominant band and rises at least 5 percentage points above the REST baseline.",
    "NOISY ENVIRONMENT": "Broadband noise and 50 Hz pickup: signal quality DEGRADED (high-frequency share above 20 %).",
    "MOTION ARTIFACT": "Large slow movement excursions: signal quality DEGRADED (movement) while they occur.",
    "SIGNAL LOSS": "A detached (flat) channel: signal quality INVALID.",
    "CUSTOM": "Depends on the 7 custom parameters. The observed response is shown; there is no fixed expectation.",
}
STATE_TEXT = {"SELECTED": "Request sent to the pipeline.",
              "APPLYING": "Waiting for a pipeline snapshot that confirms the change.",
              "TIMEOUT": "Not acknowledged within 2 s. The previous scenario may still be active."}


class Dashboard:
    """EEG diagnostic dashboard. Public API kept for main.py and the existing tests."""

    VIEWS = ["OVERVIEW", "SIGNALS", "SCENARIOS"]

    def __init__(self, surface: pygame.Surface, scenario_ctrl: ScenarioController) -> None:
        self.surface = surface
        self.scenario_ctrl = scenario_ctrl
        self.ui = K.UI(THEME)
        self.toast = K.Toast()
        self.active_view = "OVERVIEW"
        self.active_nav_tab = "OVERVIEW"
        self.show_filtered = True
        self.is_paused = False
        self.show_debug = False
        self.show_help = False
        self.exit_dialog_open = False
        self.in_startup = True
        self.startup_timer = 1.5
        self.brain_view = "LATERAL"
        self.warning_msg = ""
        self.warning_timer = 0.0
        self.runtime: Dict = {}            # set by main.py each frame (sender/service stats)
        self.active_slider: Optional[Slider] = None
        self._brain_src: Dict[str, Optional[pygame.Surface]] = {}
        self._brain_scaled: Dict[Tuple, pygame.Surface] = {}
        self.scenario_rows: List[Tuple[pygame.Rect, str]] = []
        self._eeg_scale = EEG_SCALE_UV

        # Buttons (header actions keep their public names)
        self.nav_buttons = [Button(v, lambda v=v: self._on_nav_tab_click(v), kind="tab") for v in self.VIEWS]
        self.btn_pause = Button("Pause", self._toggle_pause, hint="Space")
        self.btn_reset = Button("Reset", self._reset_simulation, hint="R")
        self.btn_udp = Button("START UDP", None, kind="primary", hint="U")
        self.btn_udp.kind = "default"
        self.btn_debug = Button("Debug", self._toggle_debug, hint="D")
        self.btn_help = Button("Help", self.toggle_help, hint="H")
        self.btn_raw = Button("Raw", self._toggle_raw)
        self.btn_filt = Button("Filtered", self._toggle_filtered)
        self.btn_filt.active = True
        self.btn_brain = Button("Lateral", self._toggle_brain_view, hint="V")
        self.btn_exit_cancel = Button("Cancel", self._cancel_exit)
        self.btn_exit_confirm = Button("Exit", self._confirm_exit, kind="danger")
        self.scenario_buttons: List[Button] = []
        for name in SCENARIO_LIST:
            b = Button(SCEN_SHORT.get(name, name), lambda n=name: self._select_scenario(n))
            b.target_scenario = name
            b.active = (name == scenario_ctrl.current_scenario)
            self.scenario_buttons.append(b)

        # Seven independent custom parameter sliders (keys preserved)
        curr = K.local_view(scenario_ctrl).get_custom_parameters()
        self.sliders: Dict[str, Slider] = {}
        for k, lbl, mn, mx, unit, _ in CUSTOM_DEFS:
            fmt = "{:.2f}" if unit == "×" else "{:.1f}"
            self.sliders[k] = Slider(lbl, mn, mx, curr.get(k, SCENARIO_PRESETS["CUSTOM"].get(k, mn)), unit,
                                     callback=lambda v, key=k: self._on_custom_param(key, v), param_id=k, fmt=fmt,
                                     help_text=CUSTOM_HELP.get(k, ""))
        self._sync_sliders_to_scenario(scenario_ctrl.current_scenario)
        # Scenario feedback: APPLIED only from pipeline snapshots (pipeline_feedback()).
        self.tracker = K.ScenarioTracker(scenario_ctrl.current_scenario)
        self.sent_seq = lambda: 0          # main.py: number of commands forwarded to the pipeline
        self.param_fb: Optional[Dict] = None
        self._acked_params: Optional[Dict[str, float]] = None
        self._applied_mark: Optional[float] = None
        self._degraded_seen = False
        self._rel_ema: Dict[str, float] = {}
        self._last_clean: Optional[str] = None
        self._bl_sum: Dict[str, float] = {}
        self._bl_n = 0
        self.baseline: Optional[Dict[str, float]] = None
        self.evaluation: Dict = {"status": "APPLYING", "observed": "", "detail": ""}
        self.resize(surface.get_size())

    # ------------------------------------------------------------------ public API
    def resize(self, size: Tuple[int, int]) -> None:
        w, h = size
        self.ui.set_size(w, h)
        self._brain_scaled.clear()
        self._layout(w, h)

    def trigger_warning(self, msg: str) -> None:
        self.warning_msg, self.warning_timer = msg, 4.0

    def trigger_toast(self, msg: str, duration: float = 2.2) -> None:
        self.toast.show(msg, duration)

    def toggle_help(self) -> None:
        self.show_help = not self.show_help

    # ------------------------------------------------------------------ actions
    def _on_nav_tab_click(self, tab: str) -> None:
        self.active_view = self.active_nav_tab = tab
        self._layout(*self.surface.get_size())

    def _toggle_raw(self) -> None:
        self.show_filtered = False
        self.btn_raw.active, self.btn_filt.active = True, False

    def _toggle_filtered(self) -> None:
        self.show_filtered = True
        self.btn_raw.active, self.btn_filt.active = False, True

    def _toggle_pause(self) -> None:
        self.is_paused = not self.is_paused
        self.btn_pause.text = "Resume" if self.is_paused else "Pause"
        self.btn_pause.active = self.is_paused
        self.toast.show("Simulation paused" if self.is_paused else "Simulation resumed")

    def _reset_simulation(self) -> None:
        self._select_scenario("REST")
        self.toast.show("Reset to REST scenario")

    def _toggle_debug(self) -> None:
        self.show_debug = not self.show_debug
        self.btn_debug.active = self.show_debug

    def _toggle_brain_view(self) -> None:
        self.brain_view = "OBLIQUE" if self.brain_view == "LATERAL" else "LATERAL"
        self.btn_brain.text = self.brain_view.title()

    def _cancel_exit(self) -> None:
        self.exit_dialog_open = False

    def _confirm_exit(self) -> None:
        self.exit_dialog_open = False
        pygame.event.post(pygame.event.Event(pygame.QUIT))

    def _sync_sliders_to_scenario(self, scen: str) -> None:
        vals = K.local_view(self.scenario_ctrl).get_custom_parameters() if scen == "CUSTOM" else SCENARIO_PRESETS.get(scen, {})
        for k, s in self.sliders.items():
            if k in vals:
                s.set_value(vals[k])
            s.is_highlighted = scen == "CUSTOM"

    def _select_scenario(self, scen_name: str, source: str = "dashboard") -> None:
        self.scenario_ctrl.apply_scenario(scen_name)
        self.tracker.request(scen_name, self.sent_seq(), source)
        for b in self.scenario_buttons:
            b.active = b.target_scenario == scen_name
        self._sync_sliders_to_scenario(scen_name)
        self.toast.show(f"SCENARIO SELECTED: {scen_name} — applying…", 1.5)

    def _on_custom_param(self, key: str, val: float) -> None:
        """Independent update: only `key` changes; switches to CUSTOM if needed."""
        if self.scenario_ctrl.current_scenario != "CUSTOM":
            self.scenario_ctrl.apply_scenario("CUSTOM")
            for b in self.scenario_buttons:
                b.active = b.target_scenario == "CUSTOM"
            for s in self.sliders.values():
                s.is_highlighted = True
            self.tracker.request("CUSTOM", self.sent_seq(), "slider")
        self.scenario_ctrl.set_custom_parameter(key, val)
        if key in self.sliders:
            self.sliders[key].set_value(val)
        self._param_changed(key, val)

    def _param_changed(self, key: str, val: float) -> None:
        """Immediate 'CUSTOM — PARAMETERS UPDATED' feedback; confirmed later by the pipeline."""
        d = next(x for x in CUSTOM_DEFS if x[0] == key)
        fmt = "{:.2f}" if d[4] == "×" else "{:.1f}"
        prev = self.param_fb
        before = prev["before"] if (prev and prev["key"] == key and prev["state"] == "APPLYING") else self._acked_params
        self.param_fb = {"key": key, "label": d[1], "value": float(val), "text": f"{d[1]} {fmt.format(val)} {d[4]}",
                         "need": self.sent_seq(), "state": "APPLYING", "t": K.time.monotonic(), "before": before,
                         "changed": None}
        self.toast.show(f"CUSTOM — PARAMETERS UPDATED: {self.param_fb['text']} (applying…)", 1.5)

    # ------------------------------------------------------------------ pipeline acknowledgement
    def pipeline_feedback(self, scenario: Optional[str], cmd_seq: Optional[int],
                          params: Optional[Dict[str, float]] = None) -> None:
        """Called once per frame with the pipeline snapshot's scenario, command sequence number
        and custom parameters. This is the only path that can mark a change APPLIED."""
        tr = self.tracker
        tr.feedback(scenario, cmd_seq)
        for msg, err in tr.notices:
            self.toast.show(msg, 3.0 if err else 2.4, "error" if err else "success")
        tr.notices.clear()
        if tr.state == "APPLIED" and tr.t_applied != self._applied_mark:
            self._applied_mark = tr.t_applied
            self._degraded_seen = False
            self._last_clean = None
            if tr.source == "external":   # keep cards/sliders consistent with the pipeline
                for b in self.scenario_buttons:
                    b.active = b.target_scenario == tr.applied
                self._sync_sliders_to_scenario(tr.applied)
        seq = int(cmd_seq or 0)
        pf = self.param_fb
        if pf is not None and pf["state"] == "APPLYING":
            want = K.local_view(self.scenario_ctrl).get_custom_parameters()
            if params is not None and seq >= pf["need"] and all(abs(params.get(k, 1e18) - v) <= 1e-6 for k, v in want.items()):
                before = pf["before"] or {}
                pf["changed"] = [k for k in params if k in before and abs(params[k] - before[k]) > 1e-6]
                pf["state"], pf["t"] = "APPLIED", K.time.monotonic()
                only = pf["changed"] == [pf["key"]]
                self.toast.show(f"CUSTOM — PARAMETERS UPDATED: {pf['text']}" + ("" if only else " (other parameters changed)"),
                                2.4, "success" if only else "error")
            elif K.time.monotonic() - pf["t"] > K.ScenarioTracker.TIMEOUT_S:
                pf["state"] = "TIMEOUT"
                self.toast.show(f"PARAMETER NOT ACKNOWLEDGED: {pf['text']}", 3.0, "error")
        if params is not None and seq >= self.sent_seq():
            self._acked_params = dict(params)

    # ------------------------------------------------------------------ events
    def handle_event(self, event: pygame.event.Event) -> bool:
        if self.in_startup:
            if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.in_startup = False
                self.startup_timer = 0.0
                if event.type == pygame.KEYDOWN and event.key == pygame.K_u and self.btn_udp.callback:
                    self.btn_udp.callback()
            return True
        if self.exit_dialog_open:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_y:
                self._confirm_exit()
            elif event.type == pygame.KEYDOWN and event.key in (pygame.K_n, pygame.K_ESCAPE):
                self._cancel_exit()
            self.btn_exit_cancel.handle_event(event)
            self.btn_exit_confirm.handle_event(event)
            return True
        if self.show_help:
            if (event.type == pygame.KEYDOWN and event.key in (pygame.K_h, pygame.K_F1, pygame.K_ESCAPE)) or \
               (event.type == pygame.MOUSEBUTTONDOWN):
                self.show_help = False
            return True
        if event.type == pygame.KEYDOWN:
            k = event.key
            if k in (pygame.K_h, pygame.K_F1):
                self.toggle_help()
            elif k == pygame.K_d:
                self._toggle_debug()
            elif k == pygame.K_SPACE:
                self._toggle_pause()
            elif k == pygame.K_r:
                self._reset_simulation()
            elif k == pygame.K_u:
                if self.btn_udp.callback:
                    self.btn_udp.callback()
            elif k == pygame.K_v:
                self._toggle_brain_view()
            elif k == pygame.K_f:
                self._toggle_raw() if self.show_filtered else self._toggle_filtered()
            elif k == pygame.K_TAB:
                i = (self.VIEWS.index(self.active_view) + 1) % len(self.VIEWS)
                self._on_nav_tab_click(self.VIEWS[i])
            elif pygame.K_1 <= k <= pygame.K_8:
                idx = k - pygame.K_1
                if idx < len(SCENARIO_LIST):
                    self._select_scenario(SCENARIO_LIST[idx], "keyboard")
            return True

        # Sliders: one active slider captures the drag (hit-boxes never overlap).
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.active_view == "SCENARIOS":
            for s in self.sliders.values():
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

        for b in self._all_buttons():
            if b.handle_event(event):
                return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for r, name in self.scenario_rows:
                if r.collidepoint(event.pos):
                    self._select_scenario(name, "mouse")
                    return True
        return False

    def _all_buttons(self) -> List[Button]:
        out = self.nav_buttons + [self.btn_pause, self.btn_reset, self.btn_udp, self.btn_debug, self.btn_help]
        if self.active_view in ("OVERVIEW", "SIGNALS"):
            out += [self.btn_raw, self.btn_filt]
        if self.active_view == "OVERVIEW":
            out += [self.btn_brain] + self.scenario_buttons
        return out

    # ------------------------------------------------------------------ layout
    def _layout(self, w: int, h: int) -> None:
        ui = self.ui
        self.m = ui.px(12)
        self.gap = ui.px(10)
        self.row1_h = max(ui.px(32), ui.line_h("brand") + ui.line_h("tiny")) + ui.px(14)
        self.rect_header = pygame.Rect(0, 0, w, self.row1_h + ui.px(28) + ui.px(12))
        self.rect_footer = pygame.Rect(0, h - 32, w, 32)
        self.rect_content = pygame.Rect(self.m, self.rect_header.bottom + self.gap, w - 2 * self.m,
                                        self.rect_footer.y - self.rect_header.bottom - 2 * self.gap)
        # header row 1: brand | tabs | actions
        bh = ui.px(32)
        y1 = (self.row1_h - bh) // 2
        x = ui.px(16) + max(ui.width("EEG Simulation Laboratory", "brand"), ui.width("Synthetic 4-channel EEG · 256 Hz", "tiny")) + ui.px(24)
        tw = ui.px(118)
        for b in self.nav_buttons:
            b.rect = pygame.Rect(x, y1, tw, bh)
            x += tw + ui.px(4)
        acts = [self.btn_help, self.btn_debug, self.btn_udp, self.btn_reset, self.btn_pause]
        widths = [ui.px(70), ui.px(84), ui.px(132), ui.px(76), ui.px(86)]
        xr = w - ui.px(14)
        for b, bw in zip(acts, widths):
            xr -= bw
            b.rect = pygame.Rect(xr, y1, bw, bh)
            xr -= ui.px(6)
        c = self.rect_content
        g = self.gap
        if self.active_view == "OVERVIEW":
            top, bot = K.split_v(c, [0.6, 0.4], g)
            self.r_brain, self.r_wave, self.r_psd = K.split_h(top, [0.23, 0.47, 0.30], g)
            self.r_bands, self.r_ai, self.r_unity = K.split_h(bot, [0.46, 0.25, 0.29], g)
        elif self.active_view == "SIGNALS":
            self.r_wave, right = K.split_h(c, [0.66, 0.34], g)
            self.r_psd, self.r_table = K.split_v(right, [0.5, 0.5], g)
        else:
            self.r_scen, right = K.split_h(c, [0.38, 0.62], g)
            self.r_custom, self.r_live = K.split_v(right, [0.5, 0.5], g)
        # exit dialog buttons
        dw, dh = ui.px(420), ui.px(170)
        self.rect_exit_dialog = pygame.Rect((w - dw) // 2, (h - dh) // 2, dw, dh)
        self.btn_exit_cancel.rect = pygame.Rect(self.rect_exit_dialog.x + ui.px(24), self.rect_exit_dialog.bottom - ui.px(52), ui.px(170), ui.px(34))
        self.btn_exit_confirm.rect = pygame.Rect(self.rect_exit_dialog.right - ui.px(194), self.rect_exit_dialog.bottom - ui.px(52), ui.px(170), ui.px(34))
        # place sliders now so hit-boxes exist even before the first draw (tests rely on it)
        if self.active_view == "SCENARIOS":
            self._layout_sliders()
        else:
            for s in self.sliders.values():
                s.set_rect(pygame.Rect(0, 0, 0, 0), 0)

    # ------------------------------------------------------------------ drawing
    def draw(self, raw_buffer: np.ndarray, filtered_buffer: np.ndarray, metrics: Dict,
             telemetry: Dict[str, str], dt: float) -> None:
        s = self.surface
        self.ui.theme = THEME
        if (self.rect_header.w, self.rect_footer.bottom) != s.get_size():
            self.resize(s.get_size())
        s.fill(K.BG)
        if self.in_startup:
            self.startup_timer -= dt
            if self.startup_timer <= 0:
                self.in_startup = False
            self._draw_startup()
            return
        rt = self._runtime(telemetry)
        quality = signal_quality(raw_buffer, filtered_buffer)
        self.evaluation = self._evaluate(metrics, quality, dt)
        self._draw_header(rt, quality)
        if self.active_view == "OVERVIEW":
            self._draw_brain(self.r_brain, metrics)
            self._draw_waves(self.r_wave, raw_buffer, filtered_buffer, compact=True)
            self._draw_psd(self.r_psd, metrics)
            self._draw_bands(self.r_bands, metrics)
            self._draw_ai(self.r_ai, metrics, quality)
            self._draw_unity(self.r_unity, metrics, rt)
        elif self.active_view == "SIGNALS":
            self._draw_waves(self.r_wave, raw_buffer, filtered_buffer, compact=False)
            self._draw_psd(self.r_psd, metrics, per_channel=True)
            self._draw_channel_table(self.r_table, raw_buffer, filtered_buffer, metrics)
        else:
            self._draw_scenarios(self.r_scen)
            self._draw_custom(self.r_custom)
            self._draw_live_summary(self.r_live, metrics, quality)
        self._draw_transition()
        self._draw_footer(rt, metrics)
        if self.show_debug:
            self._draw_debug(metrics, raw_buffer, rt)
        if self.warning_timer > 0:
            self.warning_timer -= dt
            self._draw_warning()
        self.toast.draw(self.ui, s, dt, THEME.accent, self.rect_footer.y)
        if self.show_help:
            self._draw_help()
        if self.exit_dialog_open:
            self._draw_exit()

    # -- runtime info (sender/service) --------------------------------------------
    def _runtime(self, telemetry: Dict[str, str]) -> Dict:
        rt = dict(self.runtime)
        if "udp_active" not in rt:  # fallback for callers that only pass tracker strings
            rt["udp_active"] = telemetry.get("udp", "") == "UDP: ACTIVE"
        rt.setdefault("send_rate", 0.0)
        rt.setdefault("packets_sent", 0)
        rt.setdefault("send_errors", 0)
        rt.setdefault("last_error", "")
        rt.setdefault("pipeline_hz", 0.0)
        rt.setdefault("fps", 0.0)
        rt.setdefault("dsp_ms", 0.0)
        rt.setdefault("samples", 0)
        rt.setdefault("uptime", telemetry.get("uptime", ""))
        if rt["udp_active"]:
            rt["sender_state"] = "ERROR" if rt.get("error_recent") else "SENDING"
        else:
            rt["sender_state"] = "ERROR" if rt["last_error"] else "OFF"
        self.btn_udp.active = bool(rt["udp_active"])
        self.btn_udp.text = "Stop sending" if rt["udp_active"] else "Start sending"
        return rt

    # -- header / footer ------------------------------------------------------------
    def _draw_header(self, rt: Dict, quality: Tuple[str, str]) -> None:
        ui, s = self.ui, self.surface
        hr = self.rect_header
        pygame.draw.rect(s, (13, 14, 17), hr)
        pygame.draw.line(s, K.EDGE_SOFT, (0, hr.bottom - 1), (hr.w, hr.bottom - 1))
        by = (self.row1_h - ui.line_h("brand") - ui.line_h("tiny")) // 2
        pygame.draw.rect(s, THEME.accent, (ui.px(16), by + ui.px(3), ui.px(4), ui.line_h("brand") + ui.line_h("tiny") - ui.px(6)), border_radius=2)
        ui.text(s, "EEG Simulation Laboratory", (ui.px(26), by), "brand", K.TEXT)
        ui.text(s, "Synthetic 4-channel EEG · 256 Hz", (ui.px(26), by + ui.line_h("brand")), "tiny", K.MUTED)
        for b in self.nav_buttons:
            b.active = b.text == self.active_view
            b.draw(ui, s, THEME.accent)
        for b in (self.btn_pause, self.btn_reset, self.btn_udp, self.btn_debug, self.btn_help):
            b.draw(ui, s, THEME.accent)
        # status strip (row 2): chips dropped right-to-left before they could overlap
        y2 = self.row1_h
        ch = ui.px(28)
        ev = self.evaluation
        chips = [
            ("SCENARIO", self.tracker.badge(), self.tracker.state),
            ("RESPONSE", ev["status"], ev["status"]),
            ("SERVICE", "RUNNING", "RUNNING"),
            ("UDP SENDER", f"{rt['sender_state']} · {rt['send_rate']:.1f} packets/s" if rt["udp_active"] else rt["sender_state"], rt["sender_state"]),
            ("SIGNAL QUALITY", quality[0], quality[0]),
            ("SIMULATION", "PAUSED" if self.is_paused else "RUNNING", "PAUSED" if self.is_paused else "RUNNING"),
            ("PIPELINE", f"{rt['pipeline_hz']:.1f} Hz feature update" if rt["pipeline_hz"] else "30 Hz feature update", "NEUTRAL"),
        ]
        x = ui.px(16)
        for lbl, val, st in chips:
            wneed = K.chip_width(ui, lbl, val)
            if x + wneed > hr.w - ui.px(16):
                break
            K.chip(ui, s, x, y2, lbl, val, st, ch)
            x += wneed + ui.px(8)

    # -- scenario response evaluation ---------------------------------------------------
    def _evaluate(self, metrics: Dict, quality: Tuple[str, str], dt: float = 1 / 30) -> Dict:
        """Compare the observed response with the scenario's expectation. Never evaluates
        before the pipeline acknowledged the scenario, and reports SETTLING (not failure)
        while the 1.5 s analysis window still contains the previous scenario."""
        tr = self.tracker
        name = tr.requested
        raw_rel = metrics.get("relative_powers", {}) or {}
        # Evaluate on band shares smoothed over ~0.75 s so a single noisy update cannot flip
        # PASS <-> WAITING (the displayed live values stay unsmoothed).
        # Windows containing an artifact (quality not VALID) are excluded from the smoothing.
        a = min(1.0, dt / EVAL_TAU_S)
        if raw_rel and (quality[0] == "VALID" or not self._rel_ema):
            self._rel_ema = {b: (1 - a) * self._rel_ema.get(b, raw_rel.get(b, 0.0)) + a * raw_rel.get(b, 0.0) for b in BAND_ORDER}
        rel = self._rel_ema
        dom = max(BAND_ORDER, key=lambda b: rel.get(b, 0.0)) if rel else None
        shares = " · ".join(f"{BAND_SYMBOL[b]} {rel.get(b, 0) * 100:.1f} %" for b in BAND_ORDER)
        base_obs = f"Dominant band {BAND_NAMES.get(dom, '—')} · quality {quality[0]}"
        if tr.state != "APPLIED":
            return {"status": tr.state, "observed": base_obs, "detail": STATE_TEXT.get(tr.state, "")}
        t = tr.since_applied()
        if quality[0] == "DEGRADED" and t >= 0.5:
            self._degraded_seen = True
        if t < SETTLE_S:
            return {"status": "SETTLING", "observed": base_obs,
                    "detail": f"Signals settling {t:.1f} / {SETTLE_S:.1f} s (1.5 s analysis window + smoothing). Not evaluated yet."}
        late = t > SETTLE_S + 3.0   # still not matching 3 s after settling -> mismatch
        if name == "CUSTOM":
            return {"status": "OBSERVED", "observed": f"{base_obs} · {shares}",
                    "detail": "No fixed expectation for custom parameters; observed response only."}
        if quality[0] == "INVALID" and name != "SIGNAL LOSS":
            return {"status": "INVALID", "observed": f"Quality INVALID: {quality[1]}", "detail": "Signal invalid; band shares not meaningful."}
        if quality[0] == "DEGRADED" and (name == "REST" or name in DOMINANT):
            # Transient artifact (e.g. the simulated blinks REST/band scenarios contain): band
            # shares are contaminated, so the last clean decision is held instead of re-judged.
            held = self._last_clean or "WAITING"
            return {"status": held, "observed": f"Transient artifact, quality DEGRADED ({quality[1]}); band shares paused",
                    "detail": "Holding the last result from artifact-free data." if self._last_clean else "Waiting for artifact-free data."}
        if name == "REST":
            ok = dom == "alpha"
            if ok and quality[0] == "VALID":
                for b in BAND_ORDER:
                    self._bl_sum[b] = self._bl_sum.get(b, 0.0) + rel.get(b, 0.0)
                self._bl_n += 1
                if self._bl_n > 600:     # keep a recent baseline (~20 s at 30 Hz)
                    self._bl_sum = {b: v * 0.5 for b, v in self._bl_sum.items()}
                    self._bl_n //= 2
                self.baseline = {b: v / self._bl_n for b, v in self._bl_sum.items()}
            obs = f"α {rel.get('alpha', 0) * 100:.1f} % · dominant {BAND_NAMES.get(dom, '—')}"
            self._last_clean = "PASS" if ok else ("MISMATCH" if late else "WAITING")
            return {"status": self._last_clean, "observed": obs,
                    "detail": "REST baseline recorded." if ok else "Alpha not dominant yet."}
        if name in DOMINANT:
            b = DOMINANT[name]
            share = rel.get(b, 0.0)
            base = self.baseline
            if base:
                d = share - base[b]
                obs = f"{BAND_SYMBOL[b]} {share * 100:.1f} % vs REST {base[b] * 100:.1f} % ({d * 100:+.1f} pp) · dominant {BAND_NAMES.get(dom, '—')}"
                ok = dom == b and d >= BASELINE_MARGIN
            else:
                obs = f"{BAND_SYMBOL[b]} {share * 100:.1f} % · dominant {BAND_NAMES.get(dom, '—')} (no REST baseline yet: select REST once)"
                ok = dom == b
            self._last_clean = "PASS" if ok else ("MISMATCH" if late else "WAITING")
            return {"status": self._last_clean, "observed": obs,
                    "detail": "Matches the expectation." if ok else f"{BAND_NAMES[b]} is not yet dominant / above baseline."}
        if name == "NOISY ENVIRONMENT":
            ok = quality[0] == "DEGRADED"
        elif name == "MOTION ARTIFACT":
            ok = self._degraded_seen
        else:   # SIGNAL LOSS
            ok = quality[0] == "INVALID"
        obs = f"Quality {quality[0]}: {quality[1]}"
        if name == "MOTION ARTIFACT" and ok and quality[0] != "DEGRADED":
            obs = f"Quality DEGRADED seen since apply (now {quality[0]}: the artifact is intermittent)"
        return {"status": "PASS" if ok else ("MISMATCH" if late else "WAITING"), "observed": obs,
                "detail": "Matches the expectation." if ok else "Expected quality state not observed yet."}

    def _draw_transition(self) -> None:
        tr = self.tracker
        now = K.time.monotonic()
        if tr.state in ("SELECTED", "APPLYING"):
            K.transition_banner(self.ui, self.surface, self.rect_content,
                                f"APPLYING {tr.requested} … waiting for pipeline acknowledgement",
                                (now - tr.t_request) / tr.TIMEOUT_S, K.WARN)
        elif tr.state == "TIMEOUT":
            K.transition_banner(self.ui, self.surface, self.rect_content,
                                f"! {tr.requested} NOT ACKNOWLEDGED by the pipeline (2 s timeout)", 1.0, K.BAD)
        elif tr.state == "APPLIED" and tr.since_applied() < SETTLE_S:
            K.transition_banner(self.ui, self.surface, self.rect_content,
                                f"{tr.requested} APPLIED · signals settling {tr.since_applied():.1f} / {SETTLE_S:.1f} s",
                                tr.since_applied() / SETTLE_S, K.GOOD)

    def _draw_footer(self, rt: Dict, metrics: Dict) -> None:
        ui, s = self.ui, self.surface
        fr = self.rect_footer
        pygame.draw.rect(s, (13, 14, 17), fr)
        pygame.draw.line(s, K.EDGE_SOFT, (0, fr.y), (fr.w, fr.y))
        items = [
            f"{rt['fps']:.0f} FPS", f"DSP execution {metrics.get('latency_ms', 0.0):.1f} ms",
            f"Sample rate {SAMPLE_RATE_HZ} Hz", f"Samples {rt['samples']:,}",
            f"Packets sent {rt['packets_sent']:,}", f"Send errors {rt['send_errors']}",
            f"Destination {UDP_HOST}:{UDP_PORT}", rt["uptime"] or "",
        ]
        x = ui.px(14)
        hint = "1–8 scenario · Space pause · R reset · U UDP · F raw/filtered · V brain view · Tab view · D debug · H help"
        hw = ui.width(hint, "tiny")
        for it in items:
            if not it:
                continue
            iw = ui.width(it, "tiny")
            if x + iw > fr.w - hw - ui.px(30):
                break
            ui.text(s, it, (x, fr.centery), "tiny", K.TEXT_2, anchor="midleft")
            x += iw + ui.px(18)
        ui.text(s, hint, (fr.right - ui.px(14), fr.centery), "tiny", K.MUTED, anchor="midright", max_w=max(0, fr.w - x - ui.px(20)))

    # -- brain & electrodes -----------------------------------------------------------
    def _brain_image(self, view: str, w: int, h: int) -> Optional[pygame.Surface]:
        key = (view, w, h)
        if key in self._brain_scaled:
            return self._brain_scaled[key]
        if view not in self._brain_src:
            path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "anatomy", "previews",
                                "brain", f"brain_{view.lower()}.png")
            try:
                img = pygame.image.load(path).convert_alpha()
                img = img.subsurface(img.get_bounding_rect(min_alpha=10)).copy()
                # Tone down the bright render so it reads as a reference, not a signal.
                img.fill((205, 200, 196, 255), special_flags=pygame.BLEND_RGBA_MULT)
                self._brain_src[view] = img
            except Exception:
                self._brain_src[view] = None
        src = self._brain_src[view]
        if src is None or w < 10 or h < 10:
            return None
        sc = min(w / src.get_width(), h / src.get_height())
        out = pygame.transform.smoothscale(src, (max(1, int(src.get_width() * sc)), max(1, int(src.get_height() * sc))))
        self._brain_scaled[key] = out
        return out

    def _draw_brain(self, rect: pygame.Rect, metrics: Dict) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Brain reference & electrodes", accent=THEME.accent)
        self.btn_brain.rect = pygame.Rect(c.right - ui.px(84), rect.y + ui.px(7), ui.px(84), ui.px(24))
        self.btn_brain.draw(ui, s, THEME.accent)
        img_r, map_r = K.split_v(c, [0.42, 0.58], ui.px(6))
        img = self._brain_image(self.brain_view, img_r.w, img_r.h - ui.line_h("tiny"))
        if img is not None:
            s.blit(img, img.get_rect(midtop=(img_r.centerx, img_r.y)))
        ui.text(s, "Structural reference model · not source localisation", (img_r.centerx, img_r.bottom), "tiny", K.MUTED,
                anchor="midbottom", max_w=img_r.w)
        self._draw_scalp(map_r, metrics)

    def _draw_scalp(self, r: pygame.Rect, metrics: Dict) -> None:
        ui, s = self.ui, self.surface
        rad = int(min(r.w * 0.42, (r.h - ui.px(18)) * 0.46))
        cx, cy = r.centerx, r.y + rad + ui.px(10)
        pygame.draw.circle(s, K.SURFACE_2, (cx, cy), rad)
        pygame.draw.circle(s, K.EDGE, (cx, cy), rad, 2)
        pygame.draw.polygon(s, K.EDGE, [(cx - ui.px(9), cy - rad + 2), (cx, cy - rad - ui.px(12)), (cx + ui.px(9), cy - rad + 2)], 2)
        for sx in (-1, 1):
            pygame.draw.ellipse(s, K.EDGE, (cx + sx * rad - ui.px(6) - (ui.px(6) if sx < 0 else 0), cy - ui.px(14), ui.px(12), ui.px(28)), 2)
        pygame.draw.line(s, K.GRID, (cx - rad, cy), (cx + rad, cy))
        pygame.draw.line(s, K.GRID, (cx, cy - rad), (cx, cy + rad))
        pos = {"Fp1": (-0.30, -0.80), "Fp2": (0.30, -0.80), "C3": (-0.48, 0.0), "O1": (-0.30, 0.80)}
        faint = {"F3": (-0.4, -0.42), "F4": (0.4, -0.42), "Cz": (0, 0), "C4": (0.48, 0), "P3": (-0.4, 0.42), "P4": (0.4, 0.42), "O2": (0.30, 0.80), "Fz": (0, -0.4), "Pz": (0, 0.4)}
        for n, (fx, fy) in faint.items():
            pygame.draw.circle(s, K.EDGE, (int(cx + fx * rad), int(cy + fy * rad)), ui.px(4))
        acts = metrics.get("channel_activities", np.zeros(4))
        for i, ch in enumerate(CHANNEL_NAMES):
            fx, fy = pos[ch]
            ex, ey = int(cx + fx * rad), int(cy + fy * rad)
            a = float(acts[i]) if i < len(acts) else 0.0
            col = CH_COLORS[i]
            pygame.draw.circle(s, K.lerp_color(K.SURFACE_3, col, 0.25 + 0.75 * a), (ex, ey), ui.px(11))
            pygame.draw.circle(s, col, (ex, ey), ui.px(11), 2)
            ui.text(s, ch, (ex, ey), "tiny", K.BG if a > 0.55 else K.TEXT, anchor="center")
        ui.text(s, "10–20 montage · fill = channel activity (normalised RMS)", (r.centerx, r.bottom), "tiny", K.MUTED, anchor="midbottom", max_w=r.w)

    # -- waveforms ------------------------------------------------------------------------
    def _draw_waves(self, rect: pygame.Rect, raw: np.ndarray, filtered: np.ndarray, compact: bool) -> None:
        ui, s = self.ui, self.surface
        mode = "Filtered (0.5–45 Hz band-pass)" if self.show_filtered else "Raw (unfiltered)"
        c = K.panel(ui, s, rect, "Live EEG · 4 channels", right=None, accent=THEME.accent)
        bw = ui.px(84)
        self.btn_filt.rect = pygame.Rect(c.right - bw, rect.y + ui.px(7), bw, ui.px(24))
        self.btn_raw.rect = pygame.Rect(c.right - 2 * bw - ui.px(6), rect.y + ui.px(7), bw, ui.px(24))
        self.btn_raw.draw(ui, s, THEME.accent)
        self.btn_filt.draw(ui, s, THEME.accent)
        data = filtered if self.show_filtered else raw
        # Shared adaptive full scale (same for all channels so amplitudes stay comparable).
        peak = float(np.max(np.abs(np.asarray(data)[:, -DISPLAY_SAMPLES:]))) if np.size(data) else 0.0
        scale = next((v for v in (50.0, 100.0, 200.0, 400.0) if peak <= v * 0.95), 400.0)
        self._eeg_scale = scale
        strips = K.split_v(pygame.Rect(c.x, c.y, c.w, c.h - ui.line_h("tiny") * 2 - ui.px(6)), [1, 1, 1, 1], ui.px(4))
        for i, (ch, sr) in enumerate(zip(CHANNEL_NAMES, strips)):
            area = K.plot_area(ui, sr, left=46, bottom=2)
            ticks = [-scale / 2, 0, scale / 2]
            K.axes(ui, s, area, (-WINDOW_SEC, 0), (-scale, scale), [-4, -3, -2, -1], ticks,
                   show_x=False, y_fmt="{:+.0f}")
            ys = np.asarray(data[i, -DISPLAY_SAMPLES:])
            K.trace(s, area, ys, (-scale, scale), CH_COLORS[i], 2 if not compact else 1)
            cur = float(ys[-1]) if ys.size else 0.0
            lbl = ch if compact else f"{ch}  {CH_POSITION[ch]}"
            self._plate(area.x + ui.px(4), area.y + ui.px(3), lbl, "body_b" if compact else "small", CH_COLORS[i])
            self._plate(area.right - ui.px(4), area.y + ui.px(3), f"{cur:+.1f} µV", "small", K.TEXT_2, right=True)
        last = strips[-1]
        area = K.plot_area(ui, last, left=46, bottom=2)
        for xv in [-5, -4, -3, -2, -1, 0]:
            x = area.x + int((xv + WINDOW_SEC) / WINDOW_SEC * area.w)
            ui.text(s, f"{xv:g}", (x, area.bottom + ui.px(3)), "tiny", K.MUTED, anchor="midtop")
        ui.text(s, f"Time (s)  ·  amplitude µV, ±{self._eeg_scale:.0f} µV full scale (auto)  ·  {mode}",
                (area.centerx, c.bottom), "tiny", K.TEXT_2, anchor="midbottom", max_w=c.w)

    def _plate(self, x: int, y: int, text: str, role: str, color, right: bool = False) -> None:
        """Label on a dark plate so it stays readable over a trace."""
        ui, s = self.ui, self.surface
        img = ui.render(text, role, color)
        r = pygame.Rect(0, 0, img.get_width() + ui.px(10), img.get_height() + ui.px(2))
        if right:
            r.topright = (x, y)
        else:
            r.topleft = (x, y)
        pygame.draw.rect(s, (10, 11, 13), r, border_radius=ui.px(4))
        s.blit(img, (r.x + ui.px(5), r.y + ui.px(1)))

    # -- spectrum -------------------------------------------------------------------------
    def _draw_psd(self, rect: pygame.Rect, metrics: Dict, per_channel: bool = False) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Power spectrum (Welch)", right="mean of 4 channels" if not per_channel else "per channel", accent=THEME.accent)
        freqs = metrics.get("freqs")
        if freqs is None or len(freqs) < 2:
            return
        mean_psd = np.asarray(metrics.get("mean_psd"))
        psd = np.asarray(metrics.get("psd"))
        top = float(np.max(psd) if per_channel else np.max(mean_psd)) * 1.15 + 1e-6
        yt = K.nice_ticks(0, top, 3)
        top = max(top, yt[-1])
        area = K.plot_area(ui, c, left=48, x_label=True)
        K.axes(ui, s, area, (0, 45), (0, top), [0, 10, 20, 30, 40], yt, x_label="Frequency (Hz)", y_label="PSD µV²/Hz",
               y_fmt="{:.0f}" if top >= 10 else "{:.1f}")
        for b in BAND_ORDER:
            lo, hi = BANDS[b]
            x0 = area.x + int(lo / 45 * area.w)
            x1 = area.x + int(min(hi, 45) / 45 * area.w)
            band = pygame.Surface((max(1, x1 - x0), area.h), pygame.SRCALPHA)
            band.fill((*BAND_COLORS[b], 22))
            s.blit(band, (x0, area.y))
            ui.text(s, BAND_SYMBOL[b], ((x0 + x1) // 2, area.y + ui.line_h("tiny") + ui.px(8)), "small", BAND_COLORS[b], anchor="midtop")
        if per_channel:
            for i in range(min(4, psd.shape[0])):
                K.trace(s, area, psd[i], (0, top), CH_COLORS[i], 2, xs=freqs, x_range=(0, 45))
            lx = area.right - ui.px(8)
            for i, ch in reversed(list(enumerate(CHANNEL_NAMES))):
                r = ui.text(s, ch, (lx, area.y + ui.px(4)), "small", CH_COLORS[i], anchor="topright")
                lx = r.x - ui.px(10)
        else:
            for i in range(min(4, psd.shape[0])):
                K.trace(s, area, psd[i], (0, top), K.lerp_color(K.SURFACE_3, CH_COLORS[i], 0.45), 1, xs=freqs, x_range=(0, 45))
            K.trace(s, area, mean_psd, (0, top), THEME.accent, 2, xs=freqs, x_range=(0, 45))

    # -- band power ----------------------------------------------------------------------
    def _draw_bands(self, rect: pygame.Rect, metrics: Dict) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Band power", right="absolute µV² · relative % of total", accent=THEME.accent)
        absp = metrics.get("band_powers", {})
        rel = metrics.get("relative_powers", {})
        cells = K.split_h(c, [1, 1, 1, 1], ui.px(10))
        for b, r in zip(BAND_ORDER, cells):
            pygame.draw.rect(s, K.SURFACE_2, r, border_radius=ui.px(6))
            pygame.draw.rect(s, BAND_COLORS[b], (r.x, r.y, ui.px(3), r.h), border_radius=2)
            x = r.x + ui.px(12)
            lo, hi = BANDS[b]
            ui.text(s, f"{BAND_SYMBOL[b]}  {BAND_NAMES[b]}", (x, r.y + ui.px(8)), "body_b", BAND_COLORS[b], max_w=r.w - ui.px(18))
            ui.text(s, f"{lo:g}–{hi:g} Hz", (x, r.y + ui.px(8) + ui.line_h("body_b")), "tiny", K.MUTED)
            ymid = r.y + ui.px(10) + ui.line_h("body_b") + ui.line_h("tiny") + ui.px(6)
            ui.text(s, "Absolute", (x, ymid), "tiny", K.MUTED)
            ui.text(s, f"{absp.get(b, 0.0):,.1f} µV²", (x, ymid + ui.line_h("tiny")), "metric", K.TEXT, max_w=r.w - ui.px(18))
            yrel = ymid + ui.line_h("tiny") + ui.line_h("metric") + ui.px(6)
            pct = rel.get(b, 0.0) * 100
            ui.text(s, "Relative", (x, yrel), "tiny", K.MUTED)
            ui.text(s, f"{pct:.1f} %", (r.right - ui.px(10), yrel), "body_b", K.TEXT, anchor="topright")
            mr = pygame.Rect(x, yrel + ui.line_h("tiny") + ui.px(4), r.w - ui.px(22), ui.px(8))
            if mr.bottom < r.bottom - ui.line_h("tiny") - ui.px(4):
                K.meter(ui, s, mr, pct / 100, BAND_COLORS[b])
            ui.text(s, f"Unity: {UNITY_ROLE[b]}", (x, r.bottom - ui.px(6)), "tiny",
                    K.TEXT_2 if b in ("alpha", "beta") else K.MUTED, anchor="bottomleft", max_w=r.w - ui.px(18))

    # -- activity index & quality ------------------------------------------------------
    def _draw_ai(self, rect: pygame.Rect, metrics: Dict, quality: Tuple[str, str]) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Activity Index & signal quality", accent=THEME.accent)
        ai = float(metrics.get("activity_index", 0.0))
        y = c.y
        ui.text(s, "Activity Index", (c.x, y), "small", K.TEXT_2)
        ui.text(s, f"{ai:.3f}", (c.x, y + ui.line_h("small")), "big", THEME.accent)
        ui.text(s, "range 0–1", (c.right, y + ui.line_h("small") + ui.px(12)), "tiny", K.MUTED, anchor="topright")
        y += ui.line_h("small") + ui.line_h("big") + ui.px(2)
        K.meter(ui, s, pygame.Rect(c.x, y, c.w, ui.px(8)), ai, THEME.accent)
        y += ui.px(14)
        y = K.draw_wrapped(ui, s, "AI = R / (1 + R),  R = (α + β) / (δ + θ) absolute power", pygame.Rect(c.x, y, c.w, ui.line_h("tiny") * 2), "tiny", K.MUTED)
        y += ui.px(8)
        pygame.draw.line(s, K.EDGE_SOFT, (c.x, y), (c.right, y))
        y += ui.px(8)
        ui.text(s, "Signal quality", (c.x, y), "small", K.TEXT_2)
        K.chip(ui, s, c.right - K.chip_width(ui, "", quality[0]), y - ui.px(4), "", quality[0], quality[0], ui.px(24))
        y += ui.line_h("small") + ui.px(4)
        y = K.draw_wrapped(ui, s, quality[1], pygame.Rect(c.x, y, c.w, ui.line_h("tiny") * 2), "tiny", K.MUTED, max_lines=2)
        tp = float(metrics.get("total_power", 0.0))
        if y + ui.line_h("small") < c.bottom:
            ui.text(s, f"Total power {tp:,.1f} µV²", (c.x, c.bottom), "small", K.TEXT_2, anchor="bottomleft", max_w=c.w)

    # -- Unity mapping & sender --------------------------------------------------------
    def _draw_unity(self, rect: pygame.Rect, metrics: Dict, rt: Dict) -> None:
        ui, s = self.ui, self.surface
        prof = K.unity_settings().get("eegProfile", "FORM")
        c = K.panel(ui, s, rect, "Unity mapping & UDP sender", right=f"studio profile {prof}", accent=THEME.accent)
        rel = metrics.get("relative_powers", {})
        rows = [
            ("α Alpha", f"{rel.get('alpha', 0) * 100:.1f} %", "Deformation" + ("" if prof == "FORM" else " (LIGHT: optional)")),
            ("β Beta", f"{rel.get('beta', 0) * 100:.1f} %", "Material Glow and Light"),
            ("Activity Index", f"{metrics.get('activity_index', 0):.3f}", "Transform Responsiveness" + ("" if prof == "FORM" else " (FORM only)")),
        ]
        y = c.y
        lh = ui.line_h("small")
        for name, val, role in rows:
            ui.text(s, name, (c.x, y), "small", K.TEXT)
            ui.text(s, val, (c.x + int(c.w * 0.42), y), "small", THEME.accent, anchor="topright")
            ui.text(s, "→ " + role, (c.x + int(c.w * 0.46), y), "small", K.TEXT_2, max_w=c.w - int(c.w * 0.46))
            y += lh + ui.px(3)
        y += ui.px(4)
        pygame.draw.line(s, K.EDGE_SOFT, (c.x, y), (c.right, y))
        y += ui.px(8)
        ui.text(s, "UDP sender", (c.x, y), "small", K.TEXT_2)
        st = rt["sender_state"]
        K.chip(ui, s, c.right - K.chip_width(ui, "", st), y - ui.px(4), "", st, st, ui.px(24))
        y += lh + ui.px(6)
        lines = [f"{UDP_HOST}:{UDP_PORT} · {rt['send_rate']:.1f} packets/s",
                 f"Packets sent {rt['packets_sent']:,} · send errors {rt['send_errors']}"]
        if rt["last_error"]:
            lines.append("Last error: " + rt["last_error"])
        for ln in lines:
            if y + ui.line_h("tiny") > c.bottom - ui.line_h("tiny"):
                break
            ui.text(s, ln, (c.x, y), "tiny", K.TEXT_2, max_w=c.w)
            y += ui.line_h("tiny") + ui.px(2)
        ui.text(s, "Unity reception is shown in the studio (CONNECTED / STALE).", (c.x, c.bottom), "tiny", K.MUTED, anchor="bottomleft", max_w=c.w)

    # -- signals view table ---------------------------------------------------------------
    def _draw_channel_table(self, rect: pygame.Rect, raw: np.ndarray, filtered: np.ndarray, metrics: Dict) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Per-channel band power & amplitude", accent=THEME.accent)
        cbp = metrics.get("channel_band_powers", {})
        n = int(0.5 * SAMPLE_RATE_HZ)
        rms = np.sqrt(np.mean(np.asarray(filtered)[:, -n:] ** 2, axis=1))
        cols = ["Ch", "δ µV²", "θ µV²", "α µV²", "β µV²", "RMS µV"]
        cw = c.w / len(cols)
        lh = ui.line_h("small") + ui.px(8)
        for j, h in enumerate(cols):
            ui.text(s, h, (int(c.x + j * cw + (0 if j == 0 else cw - ui.px(4))), c.y), "tiny", K.MUTED,
                    anchor="topleft" if j == 0 else "topright")
        y = c.y + ui.line_h("tiny") + ui.px(6)
        for i, ch in enumerate(CHANNEL_NAMES):
            if y + lh > c.bottom:
                break
            pygame.draw.rect(s, K.SURFACE_2, (c.x, y - ui.px(3), c.w, lh - ui.px(2)), border_radius=ui.px(4))
            ui.text(s, ch, (c.x + ui.px(6), y), "body_b", CH_COLORS[i])
            vals = [float(cbp.get(b, np.zeros(4))[i]) for b in BAND_ORDER] + [float(rms[i])]
            for j, v in enumerate(vals, start=1):
                ui.text(s, f"{v:,.1f}", (int(c.x + j * cw + cw - ui.px(4)), y), "small", K.TEXT, anchor="topright")
            y += lh
        if y + ui.line_h("tiny") * 2 < c.bottom:
            K.draw_wrapped(ui, s, "Band power per channel from the Welch PSD (1.5 s window, 0.5–45 Hz). RMS over the last 0.5 s of the filtered signal.",
                           pygame.Rect(c.x, y + ui.px(4), c.w, c.bottom - y - ui.px(4)), "tiny", K.MUTED)

    # -- scenarios view ------------------------------------------------------------------
    def _draw_scenarios(self, rect: pygame.Rect) -> None:
        ui, s = self.ui, self.surface
        c = K.panel(ui, s, rect, "Scenarios (synthetic stimuli)", right="keys 1–8", accent=THEME.accent)
        rows = K.split_v(c, [1] * len(SCENARIO_LIST), ui.px(6))
        self.scenario_rows = []
        tr = self.tracker
        for i, (name, r) in enumerate(zip(SCENARIO_LIST, rows)):
            active = name == tr.requested
            col = K.STATE_COLORS.get(tr.state, THEME.accent) if active else THEME.accent
            pygame.draw.rect(s, K.lerp_color(K.SURFACE_2, col, 0.18) if active else K.SURFACE_2, r, border_radius=ui.px(6))
            tag_w = 0
            if active:
                pygame.draw.rect(s, col, r, 3, border_radius=ui.px(6))
                tag_w = K.card_state_tag(ui, s, r, tr.state, col)
            ui.text(s, str(i + 1), (r.x + ui.px(12), r.y + ui.px(6)), "body_b", col if active else K.MUTED)
            ui.text(s, name, (r.x + ui.px(34), r.y + ui.px(6)), "body_b", K.TEXT, max_w=r.w - ui.px(44) - tag_w)
            desc = SCENARIO_DESCRIPTIONS.get(name, "Independent custom parameters." if name == "CUSTOM" else "")
            K.draw_wrapped(ui, s, desc, pygame.Rect(r.x + ui.px(34), r.y + ui.px(8) + ui.line_h("body_b"), r.w - ui.px(44),
                                                    r.h - ui.line_h("body_b") - ui.px(10)), "tiny", K.TEXT_2, max_lines=2)
            self.scenario_rows.append((r, name))

    def _custom_rows(self) -> Tuple[pygame.Rect, pygame.Rect]:
        ui = self.ui
        r = self.r_custom
        c = pygame.Rect(r.x + ui.px(14), r.y + ui.px(10) + ui.line_h("section") + ui.px(8),
                        r.w - ui.px(28), r.h - ui.px(24) - ui.line_h("section") - ui.px(8))
        body = pygame.Rect(c.x, c.y, c.w, c.h - ui.line_h("tiny") * 2 - ui.px(6))
        return tuple(K.split_v(body, [1, 1], ui.px(10)))

    def _layout_sliders(self) -> None:
        """Two rows (band amplitudes, environment); sliders side by side with gaps, so
        hit-boxes are disjoint and a click between two sliders activates neither."""
        ui = self.ui
        for row, group in zip(self._custom_rows(), ("Band amplitudes", "Environment")):
            keys = [d[0] for d in CUSTOM_DEFS if d[5] == group]
            cells = K.split_h(pygame.Rect(row.x, row.y, row.w, row.h), [1] * 4, ui.px(26))
            ty = row.y + max(ui.line_h("section") + ui.line_h("small") + ui.px(22), row.h // 2 - ui.px(4))
            for k, cell in zip(keys, cells):
                self.sliders[k].set_rect(pygame.Rect(cell.x + ui.px(4), ty, cell.w - ui.px(8), ui.px(16)),
                                         grab=ui.px(14))

    def _draw_custom(self, rect: pygame.Rect) -> None:
        ui, s = self.ui, self.surface
        is_custom = self.scenario_ctrl.current_scenario == "CUSTOM"
        pf = self.param_fb
        recent = pf is not None and K.time.monotonic() - pf["t"] < 4.0
        right = ("CUSTOM — PARAMETERS UPDATED" if recent else "CUSTOM active") if is_custom else "moving a control switches to CUSTOM"
        c = K.panel(ui, s, rect, "Custom parameters (7 independent controls)", right=right,
                    accent=THEME.accent, right_color=K.GOOD if is_custom else K.MUTED)
        self._layout_sliders()
        for row, title in zip(self._custom_rows(), ("BAND AMPLITUDES (µV)", "ENVIRONMENT & ARTIFACTS")):
            pygame.draw.rect(s, K.SURFACE_2, row, border_radius=ui.px(6))
            ui.text(s, title, (row.x + ui.px(10), row.y + ui.px(8)), "section", K.TEXT_2)
        for sl in self.sliders.values():
            sl.draw(ui, s, THEME.accent)
        pf = self.param_fb
        if pf is not None and K.time.monotonic() - pf["t"] < 4.0 and pf["key"] in self.sliders:
            K.changed_param_frame(ui, s, self.sliders[pf["key"]], pf["state"])
        note = "Each control changes only its own parameter. Selecting another scenario restores that scenario's preset; CUSTOM values are kept."
        K.draw_wrapped(ui, s, note, pygame.Rect(c.x, c.bottom - ui.line_h("tiny") * 2, c.w, ui.line_h("tiny") * 2), "tiny", K.MUTED)

    def _draw_live_summary(self, rect: pygame.Rect, metrics: Dict, quality: Tuple[str, str]) -> None:
        ui, s = self.ui, self.surface
        tr, ev = self.tracker, self.evaluation
        c = K.panel(ui, s, rect, f"Live response · {tr.requested}", right=f"signal quality {quality[0]}", accent=THEME.accent,
                    right_color=K.STATE_COLORS.get(quality[0], K.MUTED))
        bands_h = ui.line_h("small") + ui.line_h("metric") + ui.px(12)
        pf = self.param_fb
        show_pf = pf is not None and tr.requested == "CUSTOM" and K.time.monotonic() - pf["t"] < 8.0
        pf_h = ui.line_h("small") + ui.px(6) if show_pf else 0
        top = pygame.Rect(c.x, c.y, c.w, c.h - bands_h - pf_h - ui.px(8))
        left, right = K.split_h(top, [0.34, 0.66], ui.px(14))
        K.status_chip(ui, s, left, ev["status"], ev["detail"])
        K.expected_observed(ui, s, right, EEG_EXPECT.get(tr.requested, ""), ev["observed"])
        if show_pf:
            ui.text(s, K.param_feedback_text(pf), (c.x, top.bottom + ui.px(4)), "small",
                    K.STATE_COLORS.get(pf["state"], K.WARN), max_w=c.w)
        by = c.bottom - bands_h
        rel = metrics.get("relative_powers", {})
        cols = K.split_h(pygame.Rect(c.x, by, c.w, bands_h), [1, 1, 1, 1, 1.2], ui.px(12))
        base = self.baseline
        for b, r in zip(BAND_ORDER, cols):
            lbl = f"{BAND_SYMBOL[b]} {BAND_NAMES[b]}" + (f" · REST {base[b] * 100:.0f} %" if base else "")
            ui.text(s, lbl, (r.x, r.y), "small", BAND_COLORS[b], max_w=r.w)
            ui.text(s, f"{rel.get(b, 0) * 100:.1f} %", (r.x, r.y + ui.line_h("small")), "metric", K.TEXT)
            K.meter(ui, s, pygame.Rect(r.x, r.y + ui.line_h("small") + ui.line_h("metric") + ui.px(2), r.w, ui.px(6)), rel.get(b, 0), BAND_COLORS[b])
        r = cols[-1]
        ui.text(s, "Activity Index", (r.x, r.y), "small", K.TEXT_2)
        ui.text(s, f"{metrics.get('activity_index', 0):.3f}", (r.x, r.y + ui.line_h("small")), "metric", THEME.accent)

    # -- overlays ------------------------------------------------------------------------
    def _draw_startup(self) -> None:
        ui, s = self.ui, self.surface
        w, h = s.get_size()
        ui.text(s, "EEG Simulation Laboratory", (w // 2, h // 2 - ui.px(30)), "big", K.TEXT, anchor="center")
        ui.text(s, "Synthetic 4-channel EEG · 256 Hz · diagnostic dashboard for BCI 3D Studio", (w // 2, h // 2 + ui.px(8)), "body", K.TEXT_2, anchor="center")
        ui.text(s, "Press any key to continue · U starts the UDP sender", (w // 2, h // 2 + ui.px(36)), "small", K.MUTED, anchor="center")

    def _draw_warning(self) -> None:
        ui, s = self.ui, self.surface
        r = pygame.Rect(self.m, self.rect_header.bottom + ui.px(4), s.get_width() - 2 * self.m, ui.px(30))
        pygame.draw.rect(s, (70, 24, 28), r, border_radius=ui.px(6))
        ui.text(s, "Warning: " + self.warning_msg, (r.x + ui.px(12), r.centery), "small", K.TEXT, anchor="midleft", max_w=r.w - ui.px(24))

    def _draw_debug(self, metrics: Dict, raw: np.ndarray, rt: Dict) -> None:
        ui, s = self.ui, self.surface
        r = pygame.Rect(s.get_width() - ui.px(380) - self.m, self.rect_header.bottom + ui.px(8), ui.px(380), ui.px(220))
        pygame.draw.rect(s, (12, 13, 16), r, border_radius=ui.px(8))
        pygame.draw.rect(s, THEME.accent, r, 1, border_radius=ui.px(8))
        lines = [
            "DEBUG", f"raw buffer {raw.shape} · display {DISPLAY_SAMPLES} samples",
            f"PSD bins {len(metrics.get('freqs', []))} · Δf {np.diff(metrics.get('freqs', [0, 0]))[0] if len(metrics.get('freqs', [])) > 1 else 0:.3f} Hz",
            f"DSP execution {metrics.get('latency_ms', 0):.2f} ms · feature update {rt['pipeline_hz']:.1f} Hz",
            f"channel activity {np.round(metrics.get('channel_activities', np.zeros(4)), 2).tolist()}",
            f"relative sum {sum(metrics.get('relative_powers', {}).values()):.4f}",
            f"sender {rt['sender_state']} · {rt['send_rate']:.2f} packets/s · errors {rt['send_errors']}",
        ]
        y = r.y + ui.px(10)
        for ln in lines:
            ui.text(s, ln, (r.x + ui.px(12), y), "mono", K.TEXT_2 if ln != "DEBUG" else THEME.accent, max_w=r.w - ui.px(24))
            y += ui.line_h("mono") + ui.px(2)

    def _draw_help(self) -> None:
        ui, s = self.ui, self.surface
        c = K.modal_frame(ui, s, 0.62, 0.74, "Help & terminology", THEME.accent)
        left, right = K.split_h(c, [1, 1], ui.px(24))
        sections_l = [
            ("Navigation", "Tab or header tabs: Overview, Signals, Scenarios. Keys 1–8 select a scenario. Space pause, R reset, U start/stop UDP sender, F raw/filtered, V brain view, D debug, H help, Esc exit."),
            ("Units", "Amplitude µV · absolute band power µV² · relative band power % of total · PSD µV²/Hz · sample rate Hz · DSP execution ms · feature update Hz · UDP packets/s · rendering FPS."),
            ("Activity Index", "AI = R/(1+R) with R = (α+β)/(δ+θ) from absolute band power. Range 0–1; higher means relatively more fast-band power."),
        ]
        sections_r = [
            ("Status vocabulary", "UDP sender OFF / SENDING / ERROR describes this program only - it cannot confirm reception. Unity shows CONNECTED / STALE / DISCONNECTED / INVALID. Signal quality VALID / DEGRADED / INVALID is a display-side check."),
            ("Unity mapping", "α → Deformation, β → Material Glow and Light, Activity Index → Transform Responsiveness (FORM profile). Mesh density is never EEG-driven."),
            ("Disclaimer", "Synthetic EEG for engineering evaluation. Not thought decoding and not a medical device."),
        ]
        for col, secs in ((left, sections_l), (right, sections_r)):
            y = col.y
            for t, body in secs:
                ui.text(s, t, (col.x, y), "body_b", THEME.accent)
                y = K.draw_wrapped(ui, s, body, pygame.Rect(col.x, y + ui.line_h("body_b"), col.w, col.bottom - y), "small", K.TEXT_2) + ui.px(12)
        ui.text(s, "Click or press H to close", (c.right, c.bottom), "tiny", K.MUTED, anchor="bottomright")

    def _draw_exit(self) -> None:
        ui, s = self.ui, self.surface
        shade = pygame.Surface(s.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 170))
        s.blit(shade, (0, 0))
        c = K.panel(ui, s, self.rect_exit_dialog, "Exit EEG simulator?", accent=THEME.accent)
        ui.text(s, "The UDP sender stops and the pipeline shuts down.", (c.x, c.y), "small", K.TEXT_2, max_w=c.w)
        ui.text(s, "Y = exit · N / Esc = cancel", (c.x, c.y + ui.line_h("small") + ui.px(4)), "tiny", K.MUTED)
        self.btn_exit_cancel.draw(ui, s, THEME.accent)
        self.btn_exit_confirm.draw(ui, s, THEME.accent)
