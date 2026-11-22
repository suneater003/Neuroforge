"""
Scientific Laboratory Dashboard Visualization Module for Surface EMG.
Emerald Research Studio Design System.
Responsive desktop layout supporting resolutions from 1100x700 to 4K.
Renders:
1. Header bar with telemetry, FPS, DSP latency, scenario status, UDP state, and Help button.
2. Dual-channel oscilloscope (CH1 Flexor & CH2 Extensor) with raw/filtered toggle and luminous traces.
3. Rectified & Linear Envelope oscilloscope showing signal conditioning dynamics.
4. Welch Power Spectral Density (PSD) spectrum with MDF and MNF frequency markers.
5. 2D vector forearm muscle activity visualizer (completely dynamic and visibly active).
6. Continuous Muscle Control panel with large visual activation meters (Flexor & Extensor).
7. Dedicated Gesture Classifier panel (Current Gesture, Confidence, Duration, State, Event History).
8. Simulation Scenarios bench (12 standard presets + dedicated CUSTOM scenario button).
9. Continuous parameter sliders bench (Titled "CONTINUOUS CONTROL & SIGNAL PARAMETERS").
10. Bottom operational transport buttons (PAUSE, RESET, MODE, DEBUG, UDP).
11. Persistent scientific disclaimer & keyboard shortcut legend.
12. In-dashboard comprehensive Help & Scientific Reference Modal Overlay ([?] HELP, [H], [F1]).
13. Engineering debug overlay (default OFF).
14. Exit confirmation modal.
"""

from typing import Callable, Dict, List, Optional, Tuple, Any
import numpy as np
import pygame

from config import (
    CHANNEL_COLORS,
    CHANNEL_KEYS,
    CHANNEL_NAMES,
    CLASSIFIER_LABEL_TEXT,
    COLOR_AMBER,
    COLOR_BG,
    COLOR_BLUE,
    COLOR_CH1,
    COLOR_CH2,
    COLOR_CH1_ENV,
    COLOR_CH2_ENV,
    COLOR_CYAN,
    COLOR_EMERALD,
    COLOR_GRID_LINE,
    COLOR_GRID_SUBTLE,
    COLOR_PANEL_ALT,
    COLOR_PANEL_BG,
    COLOR_PANEL_BORDER,
    COLOR_PANEL_HEADER,
    COLOR_PURPLE,
    COLOR_ROSE,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    DEFAULT_VOLTAGE_SCALE_UV,
    DISCLAIMER_TEXT,
    DISPLAY_SAMPLES,
    ENVELOPE_COLORS,
    LAYOUT_BREAKPOINT_COMPACT,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    NUM_CHANNELS,
    PSD_FMAX_HZ,
    SAMPLE_RATE_HZ,
)
from controls import UIButton, UISlider
from dashboard_ui import (
    COLOR_BG_SEC,
    COLOR_PRIMARY_ACCENT,
    COLOR_SECONDARY_ACCENT,
    EMGHelpOverlay,
    draw_card,
    draw_luminous_line,
    draw_status_pill,
    get_radial_glow,
    get_vertical_gradient,
)
from data_models import (
    ChannelFeatures,
    ClassifierState,
    GestureClass,
    GestureEvent,
    GestureState,
    TelemetryState,
)
from muscle_visualization import MuscleVisualization
from scenarios import SCENARIOS, ScenarioController


class Dashboard:
    """Master Desktop Layout and Rendering Orchestrator for EMG Simulation."""

    def __init__(self, surface: pygame.Surface, scenario_ctrl: ScenarioController) -> None:
        self.surface = surface
        self.scenario_ctrl = scenario_ctrl
        self.source = scenario_ctrl.source

        # Display states
        self.is_paused: bool = False
        self.is_filtered_view: bool = True
        self.show_debug: bool = False       # Debug overlay MUST be OFF by default
        self.exit_dialog_open: bool = False
        self.voltage_scale_uv: float = DEFAULT_VOLTAGE_SCALE_UV
        self.active_nav_tab: str = "OVERVIEW"
        self.nav_buttons: Dict[str, pygame.Rect] = {}

        # Visual subcomponents
        self.muscle_vis = MuscleVisualization()
        self.help_overlay = EMGHelpOverlay()

        # Warning / notification toast banner
        self.toast_message: Optional[str] = None
        self.toast_timer: float = 0.0

        # UI Fonts cache
        self._init_fonts()

        # Initialize interactive widgets
        self.scenario_buttons: List[UIButton] = []
        self.sliders: List[UISlider] = []
        self._build_controls()

        # Compute initial layout geometry
        self.resize(self.surface.get_size())

    def _init_fonts(self) -> None:
        """Initialize clean modern typography with system fallbacks."""
        font_candidates = ["Segoe UI", "Inter", "Roboto", "Helvetica Neue", "Arial"]

        def get_font(size: int, bold: bool = False) -> pygame.font.Font:
            for name in font_candidates:
                f = pygame.font.SysFont(name, size, bold=bold)
                if f is not None:
                    return f
            return pygame.font.Font(None, size)

        self.font_title = get_font(18, bold=True)
        self.font_subtitle = get_font(12, bold=False)
        self.font_panel_header = get_font(13, bold=True)
        self.font_body = get_font(12, bold=False)
        self.font_mono = get_font(12, bold=True)
        self.font_mono_small = get_font(11, bold=False)
        self.font_small = get_font(11, bold=False)
        self.font_tiny = get_font(10, bold=False)

    def _build_controls(self) -> None:
        """Instantiate scenario buttons, transport buttons, and parameter sliders."""
        dummy_rect = pygame.Rect(0, 0, 10, 10)

        # 1. Header Help Button
        self.btn_help = UIButton(
            dummy_rect,
            "[?] HELP",
            callback=self.toggle_help,
            color_active=COLOR_PRIMARY_ACCENT,
        )

        # 2. Transport & Utility Buttons
        self.btn_pause = UIButton(
            dummy_rect,
            "PAUSE",
            callback=self.toggle_pause,
            color_active=COLOR_AMBER,
        )
        self.btn_reset = UIButton(
            dummy_rect,
            "RESET",
            callback=self.reset_simulation,
            color_active=COLOR_PRIMARY_ACCENT,
        )
        self.btn_filter_mode = UIButton(
            dummy_rect,
            "MODE: FILTERED",
            callback=self.toggle_filter_mode,
            color_active=COLOR_PRIMARY_ACCENT,
        )
        self.btn_debug = UIButton(
            dummy_rect,
            "DEBUG: OFF",
            callback=self.toggle_debug,
            color_active=COLOR_PURPLE,
        )
        self.btn_udp = UIButton(
            dummy_rect,
            "START UDP",
            color_active=COLOR_EMERALD,
            is_toggle=True,
        )

        # 3. Scenario Bench Buttons (13 Scenarios: 12 Presets + CUSTOM)
        self.scenario_buttons = []
        for s in SCENARIOS:
            btn = UIButton(
                dummy_rect,
                s.label,
                callback=lambda key=s.key: self.select_scenario(key),
                color_active=COLOR_PRIMARY_ACCENT,
                tooltip=s.description,
            )
            if s.key == self.scenario_ctrl.active_scenario:
                btn.active = True
            self.scenario_buttons.append(btn)

        # 4. Interactive Parameter Sliders
        self.slider_ch1_act = UISlider(
            dummy_rect,
            "CH1 Flexor Activation",
            min_val=0.0,
            max_val=1.0,
            initial_val=self.source.current_activation[0],
            unit="",
            callback=lambda val: self._on_ch1_slider(val),
            decimals=2,
        )
        self.slider_ch2_act = UISlider(
            dummy_rect,
            "CH2 Extensor Activation",
            min_val=0.0,
            max_val=1.0,
            initial_val=self.source.current_activation[1],
            unit="",
            callback=lambda val: self._on_ch2_slider(val),
            decimals=2,
        )
        self.slider_noise = UISlider(
            dummy_rect,
            "Baseline Noise Floor",
            min_val=0.5,
            max_val=20.0,
            initial_val=self.source.noise_floor_uv,
            unit="µV",
            callback=lambda val: self.source.set_parameters(noise_floor_uv=val),
            decimals=1,
        )
        self.slider_mains = UISlider(
            dummy_rect,
            "50 Hz Mains Interference",
            min_val=0.0,
            max_val=80.0,
            initial_val=self.source.mains_50hz_amp_uv,
            unit="µV",
            callback=lambda val: self.source.set_parameters(mains_50hz_amp_uv=val),
            decimals=1,
        )
        self.slider_artifact = UISlider(
            dummy_rect,
            "Motion Artifact Strength",
            min_val=0.0,
            max_val=2.0,
            initial_val=self.source.artifact_strength,
            unit="x",
            callback=lambda val: self.source.set_parameters(artifact_strength=val),
            decimals=2,
        )
        self.slider_scale = UISlider(
            dummy_rect,
            "Oscilloscope Range",
            min_val=100.0,
            max_val=600.0,
            initial_val=self.voltage_scale_uv,
            unit="µV",
            callback=lambda val: self._on_scale_slider(val),
            decimals=0,
        )

        self.sliders = [
            self.slider_ch1_act,
            self.slider_ch2_act,
            self.slider_noise,
            self.slider_mains,
            self.slider_artifact,
            self.slider_scale,
        ]

    def toggle_help(self) -> None:
        """Toggle in-dashboard User Guide & Scientific Reference Modal."""
        self.help_overlay.toggle()

    def _on_ch1_slider(self, val: float) -> None:
        self.scenario_ctrl.active_scenario = "CUSTOM"
        self.source.active_scenario = "CUSTOM"
        self._update_scenario_button_states()
        self.source.set_activations(val, self.source.target_activation[1])

    def _on_ch2_slider(self, val: float) -> None:
        self.scenario_ctrl.active_scenario = "CUSTOM"
        self.source.active_scenario = "CUSTOM"
        self._update_scenario_button_states()
        self.source.set_activations(self.source.target_activation[0], val)

    def _on_scale_slider(self, val: float) -> None:
        self.voltage_scale_uv = float(val)

    def select_scenario(self, scenario_key: str) -> None:
        """Trigger scenario change and synchronize slider positions."""
        self.scenario_ctrl.apply_scenario(scenario_key)
        self._update_scenario_button_states()
        # Synchronize sliders
        self.slider_ch1_act.set_value(self.source.target_activation[0])
        self.slider_ch2_act.set_value(self.source.target_activation[1])
        self.slider_noise.set_value(self.source.noise_floor_uv)
        self.slider_mains.set_value(self.source.mains_50hz_amp_uv)
        self.slider_artifact.set_value(self.source.artifact_strength)
        self.trigger_toast(f"Scenario: {scenario_key}")

    def _update_scenario_button_states(self) -> None:
        is_custom = (self.scenario_ctrl.active_scenario == "CUSTOM")
        for btn in self.scenario_buttons:
            for s in SCENARIOS:
                if s.label == btn.text:
                    btn.active = (s.key == self.scenario_ctrl.active_scenario)
        # Highlight sliders when CUSTOM is active
        for s in self.sliders:
            s.is_highlighted = is_custom

    def toggle_pause(self) -> None:
        self.is_paused = not self.is_paused
        self.btn_pause.active = self.is_paused
        self.btn_pause.text = "RESUME" if self.is_paused else "PAUSE"
        self.trigger_toast("Simulation PAUSED" if self.is_paused else "Simulation RESUMED")

    def reset_simulation(self) -> None:
        self.source.reset()
        self.scenario_ctrl.apply_scenario("RELAXED")
        self._update_scenario_button_states()
        self.slider_ch1_act.set_value(0.04)
        self.slider_ch2_act.set_value(0.04)
        self.slider_noise.set_value(3.5)
        self.slider_mains.set_value(0.0)
        self.slider_artifact.set_value(0.0)
        self.is_paused = False
        self.btn_pause.active = False
        self.btn_pause.text = "PAUSE"
        self.trigger_toast("Simulation Reset to Baseline")

    def toggle_filter_mode(self) -> None:
        self.is_filtered_view = not self.is_filtered_view
        self.btn_filter_mode.text = "MODE: FILTERED" if self.is_filtered_view else "MODE: RAW"
        self.btn_filter_mode.active = not self.is_filtered_view

    def toggle_debug(self) -> None:
        self.show_debug = not self.show_debug
        self.btn_debug.active = self.show_debug
        self.btn_debug.text = "DEBUG: ON" if self.show_debug else "DEBUG: OFF"

    def trigger_toast(self, message: str, duration: float = 2.0) -> None:
        self.toast_message = message
        self.toast_timer = duration

    def resize(self, size: Tuple[int, int]) -> None:
        """Dynamically recompute panel bounding rectangles to fit window size."""
        w = max(MIN_WINDOW_WIDTH, size[0])
        h = max(MIN_WINDOW_HEIGHT, size[1])

        # Header: fixed 54px height
        self.rect_header = pygame.Rect(0, 0, w, 58)

        # Footer disclaimer / status bar: fixed 32px height
        self.rect_footer = pygame.Rect(0, h - 32, w, 32)

        # Header Help button
        self.btn_help.rect = pygame.Rect(w - 92, 14, 80, 28)
        nav_x = max(300, w - 390)
        self.nav_buttons = {
            "OVERVIEW": pygame.Rect(nav_x, 14, 88, 28),
            "SIGNALS": pygame.Rect(nav_x + 94, 14, 78, 28),
            "SCENARIOS": pygame.Rect(nav_x + 178, 14, 98, 28),
        }

        # Usable canvas bounds
        content_y = 66
        content_h = h - content_y - 36
        margin = 10

        # Responsive column split
        sidebar_w = 440 if w >= 1400 else (410 if w >= LAYOUT_BREAKPOINT_COMPACT else 380)
        oscilloscope_w = w - sidebar_w - 3 * margin

        self.rect_left_column = pygame.Rect(margin, content_y, oscilloscope_w, content_h)
        self.rect_right_column = pygame.Rect(w - sidebar_w - margin, content_y, sidebar_w, content_h)

        # ----------------------------------------------------------------------
        # Left Column Layout:
        # Top ~48%: Oscilloscope (CH1 Flexor & CH2 Extensor raw/filtered)
        # Middle ~26%: Rectified & Envelope Oscilloscope
        # Bottom ~26%: Power Spectral Density (PSD)
        # ----------------------------------------------------------------------
        gap = 8
        avail_h = content_h - 2 * gap
        h_osc = int(avail_h * 0.48)
        h_rect = int(avail_h * 0.26)
        h_psd = avail_h - h_osc - h_rect

        self.rect_osc_panel = pygame.Rect(self.rect_left_column.x, content_y, oscilloscope_w, h_osc)
        self.rect_rect_panel = pygame.Rect(self.rect_left_column.x, self.rect_osc_panel.bottom + gap, oscilloscope_w, h_rect)
        self.rect_psd_panel = pygame.Rect(self.rect_left_column.x, self.rect_rect_panel.bottom + gap, oscilloscope_w, h_psd)

        # Split main oscilloscope into CH1 and CH2 strips
        osc_inner_h = h_osc - 34
        strip_h = (osc_inner_h - 6) // 2
        self.rect_ch1_strip = pygame.Rect(self.rect_osc_panel.x + 8, self.rect_osc_panel.y + 30, oscilloscope_w - 16, strip_h)
        self.rect_ch2_strip = pygame.Rect(self.rect_osc_panel.x + 8, self.rect_ch1_strip.bottom + 6, oscilloscope_w - 16, strip_h)

        # ----------------------------------------------------------------------
        # Right Column Layout (Integrated Dual-Layer Processing Architecture):
        # 1. Muscle Visualization (3D Anatomical Dual-View) (150-185px)
        # 2. Continuous Muscle Control (Two large activation meters) (68-86px)
        # 3. Dedicated Gesture Classifier Panel (100-130px)
        # 4. Scenarios Bench (12 presets in 4 cols x 3 rows + full CUSTOM button)
        # 5. Sliders Bench ("CONTINUOUS CONTROL & SIGNAL PARAMETERS") (120-150px)
        # 6. Transport Controls Bar (34px)
        # ----------------------------------------------------------------------
        cur_y = content_y
        if h >= 900:
            h_muscle = 185
            h_continuous = 86
            h_gesture = 130
            h_sliders = 150
        elif h >= 760:
            h_muscle = 165
            h_continuous = 78
            h_gesture = 115
            h_sliders = 135
        else:
            h_muscle = 150
            h_continuous = 68
            h_gesture = 100
            h_sliders = 120

        self.rect_muscle_panel = pygame.Rect(self.rect_right_column.x, cur_y, sidebar_w, h_muscle)
        cur_y += h_muscle + gap

        self.rect_continuous_panel = pygame.Rect(self.rect_right_column.x, cur_y, sidebar_w, h_continuous)
        cur_y += h_continuous + gap

        self.rect_gesture_panel = pygame.Rect(self.rect_right_column.x, cur_y, sidebar_w, h_gesture)
        cur_y += h_gesture + gap

        # Bottom operational buttons row (height 34)
        h_transport = 34
        transport_y = self.rect_right_column.bottom - h_transport
        self.rect_transport_panel = pygame.Rect(self.rect_right_column.x, transport_y, sidebar_w, h_transport)

        # Sliders bench sits above transport buttons
        sliders_y = transport_y - gap - h_sliders
        self.rect_sliders_panel = pygame.Rect(self.rect_right_column.x, sliders_y, sidebar_w, h_sliders)

        # Remaining height allocated to Scenarios Bench
        scenarios_h = sliders_y - gap - cur_y
        self.rect_scenarios_panel = pygame.Rect(self.rect_right_column.x, cur_y, sidebar_w, scenarios_h)

        # Layout Transport Buttons
        btn_w = (sidebar_w - 4 * 6) // 5
        self.btn_pause.rect = pygame.Rect(self.rect_transport_panel.x, transport_y, btn_w, h_transport)
        self.btn_reset.rect = pygame.Rect(self.btn_pause.rect.right + 6, transport_y, btn_w, h_transport)
        self.btn_filter_mode.rect = pygame.Rect(self.btn_reset.rect.right + 6, transport_y, btn_w + 14, h_transport)
        self.btn_debug.rect = pygame.Rect(self.btn_filter_mode.rect.right + 6, transport_y, btn_w, h_transport)
        self.btn_udp.rect = pygame.Rect(self.btn_debug.rect.right + 6, transport_y, sidebar_w - (self.btn_debug.rect.right + 6 - self.rect_transport_panel.x), h_transport)

        # Layout Scenario Buttons:
        # First 12 presets in 4 columns x 3 rows!
        # 13th button (CUSTOM) in dedicated bottom row!
        scen_inner_w = sidebar_w - 16
        scen_inner_h = scenarios_h - 28
        h_custom_btn = 24
        grid_avail_h = scen_inner_h - h_custom_btn - 6
        cols = 4
        rows = 3
        col_w = (scen_inner_w - (cols - 1) * 6) // cols
        row_h = (grid_avail_h - (rows - 1) * 6) // rows

        for idx in range(min(12, len(self.scenario_buttons))):
            btn = self.scenario_buttons[idx]
            r = idx // cols
            c = idx % cols
            bx = self.rect_scenarios_panel.x + 8 + c * (col_w + 6)
            by = self.rect_scenarios_panel.y + 24 + r * (row_h + 6)
            btn.rect = pygame.Rect(bx, by, col_w, row_h)

        # 13th button: CUSTOM scenario prominent card
        if len(self.scenario_buttons) >= 13:
            custom_btn = self.scenario_buttons[12]
            custom_y = self.rect_scenarios_panel.y + 24 + 3 * (row_h + 6)
            custom_btn.rect = pygame.Rect(self.rect_scenarios_panel.x + 8, custom_y, scen_inner_w, h_custom_btn)

        # Layout Sliders in 2 columns x 3 rows with generous spacing
        slid_inner_w = sidebar_w - 16
        slid_cols = 2
        slid_w = (slid_inner_w - 12) // 2
        slid_y_step = 38
        for i, s in enumerate(self.sliders):
            col = i % slid_cols
            row = i // slid_cols
            sx = self.rect_sliders_panel.x + 8 + col * (slid_w + 12)
            sy = self.rect_sliders_panel.y + 38 + row * slid_y_step
            s.rect = pygame.Rect(sx, sy, slid_w, 8)

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Process keyboard, mouse, and control bench events."""
        # 1. Help modal intercepts events if open
        if self.help_overlay.handle_event(event, self.surface.get_rect()):
            return True

        # 2. Exit modal intercepts events if open
        if self.exit_dialog_open:
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_y:
                    pygame.event.post(pygame.event.Event(pygame.QUIT))
                    return True
                elif event.key in (pygame.K_n, pygame.K_ESCAPE):
                    self.exit_dialog_open = False
                    return True
            return True

        # 3. Check Header Help Button
        if self.btn_help.handle_event(event):
            return True

        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            for tab, tab_rect in self.nav_buttons.items():
                if tab_rect.collidepoint(event.pos):
                    self.active_nav_tab = tab
                    return True

        # 4. Check sliders first to allow continuous dragging
        for s in self.sliders:
            if s.handle_event(event):
                return True

        # 5. Check scenario buttons
        for btn in self.scenario_buttons:
            if btn.handle_event(event):
                return True

        # 6. Check transport buttons
        if self.btn_pause.handle_event(event):
            return True
        if self.btn_reset.handle_event(event):
            return True
        if self.btn_filter_mode.handle_event(event):
            return True
        if self.btn_debug.handle_event(event):
            return True
        if self.btn_udp.handle_event(event):
            return True

        # 7. Keyboard hotkeys
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_h, pygame.K_F1):
                self.toggle_help()
                return True
            elif event.key == pygame.K_SPACE:
                self.toggle_pause()
                return True
            elif event.key == pygame.K_r:
                self.reset_simulation()
                return True
            elif event.key == pygame.K_d:
                self.toggle_debug()
                return True
            elif event.key == pygame.K_u:
                if self.btn_udp.callback:
                    self.btn_udp.callback()
                return True
            elif event.key == pygame.K_c:
                self.select_scenario("CUSTOM")
                return True
            elif event.key == pygame.K_1:
                self.select_scenario("RELAXED")
                return True
            elif event.key == pygame.K_2:
                self.select_scenario("LIGHT CONTRACTION")
                return True
            elif event.key == pygame.K_3:
                self.select_scenario("EXTENSOR CONTRACTION")
                return True
            elif event.key == pygame.K_4:
                self.select_scenario("STRONG BOTH")
                return True
            elif event.key == pygame.K_5:
                self.select_scenario("SUSTAINED CONTRACTION")
                return True
            elif event.key == pygame.K_6:
                self.select_scenario("INTERMITTENT CONTRACTION")
                return True
            elif event.key == pygame.K_7:
                self.select_scenario("DOUBLE CLENCH")
                return True
            elif event.key == pygame.K_8:
                self.select_scenario("FATIGUE-LIKE SIMULATION")
                return True
            elif event.key == pygame.K_9:
                self.select_scenario("MOTION ARTIFACT")
                return True
            elif event.key == pygame.K_m:
                self.select_scenario("50 Hz MAINS INTERFERENCE")
                return True
            elif event.key == pygame.K_p:
                self.select_scenario("POOR ELECTRODE CONTACT")
                return True
            elif event.key == pygame.K_0:
                self.select_scenario("SIGNAL LOSS")
                return True

        return False

    def draw(
        self,
        raw_buffer: np.ndarray,
        filtered_buffer: np.ndarray,
        rectified_buffer: np.ndarray,
        envelope_buffer: np.ndarray,
        features: Dict[str, ChannelFeatures],
        spectral_metrics: Dict[str, Any],
        telemetry: TelemetryState,
        gesture_state: Optional[GestureState] = None,
        dt: float = 1.0 / 60.0,
    ) -> None:
        """Master render tick executing 60 FPS drawing cycle with multi-layer depth."""
        # Subtle multi-stop vertical background gradient
        grad_bg = get_vertical_gradient(self.surface.get_width(), self.surface.get_height(), COLOR_BG, COLOR_BG_SEC)
        self.surface.blit(grad_bg, (0, 0))

        # Two low-alpha atmospheric fields create depth without a visible orb.
        glow = get_radial_glow(self.surface.get_width(), self.surface.get_height(), (41, 168, 122), max_alpha=13)
        self.surface.blit(glow, (0, 0))
        warm_glow = get_radial_glow(self.surface.get_width() // 2, self.surface.get_height() // 2, (126, 54, 25), max_alpha=10)
        self.surface.blit(warm_glow, (self.surface.get_width() // 2, self.surface.get_height() // 3))

        # 1. Header Bar
        self._draw_header(telemetry)

        show_signals = self.active_nav_tab in ("OVERVIEW", "SIGNALS")
        show_scenarios = self.active_nav_tab in ("OVERVIEW", "SCENARIOS")

        # 2. Dual-channel oscilloscope (Raw or Filtered)
        buffer_to_display = filtered_buffer if self.is_filtered_view else raw_buffer
        if show_signals:
            self._draw_oscilloscope(buffer_to_display)

        # 3. Rectified & Linear Envelope Oscilloscope
        if show_signals:
            self._draw_rectified_envelope(rectified_buffer, envelope_buffer)

        # 4. Welch Power Spectral Density (PSD)
        if show_signals:
            self._draw_psd(spectral_metrics, features)

        # 5. Forearm Muscle Activity Anatomical Dual-View (Real 3D Ground Truth)
        ch1_act = features["forearm_flexor"].activation if "forearm_flexor" in features else 0.0
        ch2_act = features["forearm_extensor"].activation if "forearm_extensor" in features else 0.0
        ch1_env = features["forearm_flexor"].envelope if "forearm_flexor" in features else 0.0
        ch2_env = features["forearm_extensor"].envelope if "forearm_extensor" in features else 0.0
        curr_gest = gesture_state.current_gesture if gesture_state else "REST"
        conf = gesture_state.confidence if gesture_state else 0.0
        last_ev = gesture_state.last_event.format_log_entry() if (gesture_state and gesture_state.last_event) else "None"

        if show_scenarios:
            self.muscle_vis.draw(
                self.surface,
                self.rect_muscle_panel,
                ch1_act,
                ch2_act,
                self.font_panel_header,
                self.font_small,
                dt,
                ch1_envelope=ch1_env,
                ch2_envelope=ch2_env,
                current_gesture=curr_gest,
                gesture_confidence=conf,
                last_event_str=last_ev,
            )

        # 6. Continuous Muscle Control (Large Visual Activation Meters)
        if show_signals or show_scenarios:
            self._draw_continuous_panel(features, telemetry)

        # 7. Dedicated Gesture Classifier Panel (Discrete Control)
        if show_signals or show_scenarios:
            self._draw_gesture_panel(gesture_state, telemetry)

        # 8. Scenario Control Bench
        if show_scenarios:
            self._draw_scenarios_bench()

        # 9. Sliders Bench ("CONTINUOUS CONTROL & SIGNAL PARAMETERS")
        if show_scenarios:
            self._draw_sliders_bench()

        # 10. Operational Transport Buttons Row
        self._draw_transport_bar()

        # 11. Persistent Regulatory Disclaimer Footer
        self._draw_footer(telemetry)

        # 12. Transient Notification Toast
        if self.toast_timer > 0.0 and self.toast_message:
            self.toast_timer -= dt
            self._draw_toast()

        # 13. Diagnostic Debug Overlay
        if self.show_debug:
            self._draw_debug_overlay(telemetry, features, spectral_metrics, gesture_state)

        # 14. Exit Confirmation Modal
        if self.exit_dialog_open:
            self._draw_exit_dialog()

        # 15. In-Dashboard User Guide / Help Modal Overlay
        if self.help_overlay.is_open:
            self.help_overlay.draw(
                self.surface,
                self.font_title,
                self.font_panel_header,
                self.font_body,
                self.font_mono_small,
            )

    def _draw_header(self, telemetry: TelemetryState) -> None:
        """Render futuristic header bar with atmospheric glow, telemetry pills, and help button."""
        draw_card(
            self.surface,
            self.rect_header,
            col_top=(14, 48, 38),
            col_bot=(6, 26, 20),
            col_border=COLOR_PANEL_BORDER,
            border_radius=0,
        )

        # Title & System Subtitle
        title_surf = self.font_title.render("EMG SIMULATION LABORATORY", True, COLOR_TEXT_PRIMARY)
        self.surface.blit(title_surf, (16, 8))

        sub_surf = self.font_subtitle.render("EMERALD RESEARCH STUDIO — 2-CHANNEL sEMG DIGITAL TWIN", True, COLOR_PRIMARY_ACCENT)
        self.surface.blit(sub_surf, (16, 30))

        # Telemetry Status Pills
        px = 380
        pill_y = 12
        pill_h = 28

        # 1. 2-Ch / 1000 Hz indicator
        acq_w = 120
        draw_status_pill(
            self.surface,
            pygame.Rect(px, pill_y, acq_w, pill_h),
            "2-CH | 1000 Hz",
            self.font_small,
            text_color=COLOR_TEXT_PRIMARY,
            bg_color=(8, 38, 30),
            border_color=COLOR_PANEL_BORDER,
            dot_color=COLOR_PRIMARY_ACCENT,
        )
        px += acq_w + 8

        # 2. FPS Pill
        fps_w = 80
        draw_status_pill(
            self.surface,
            pygame.Rect(px, pill_y, fps_w, pill_h),
            f"FPS: {telemetry.fps:.0f}",
            self.font_small,
            text_color=COLOR_PRIMARY_ACCENT,
            bg_color=(8, 38, 30),
            border_color=COLOR_PANEL_BORDER,
        )
        px += fps_w + 8

        # 3. DSP Latency Pill
        lat_w = 95
        draw_status_pill(
            self.surface,
            pygame.Rect(px, pill_y, lat_w, pill_h),
            f"DSP: {telemetry.dsp_latency_ms:.1f} ms",
            self.font_small,
            text_color=COLOR_TEXT_PRIMARY,
            bg_color=(8, 38, 30),
            border_color=COLOR_PANEL_BORDER,
        )
        px += lat_w + 8

        # 4. Status Online/Offline Pill
        stat_w = 85
        is_online = telemetry.signal_valid
        draw_status_pill(
            self.surface,
            pygame.Rect(px, pill_y, stat_w, pill_h),
            "ONLINE" if is_online else "SIG-LOSS",
            self.font_small,
            text_color=COLOR_TEXT_PRIMARY,
            bg_color=(8, 38, 30),
            border_color=COLOR_PRIMARY_ACCENT if is_online else COLOR_ROSE,
            dot_color=COLOR_EMERALD if is_online else COLOR_ROSE,
        )
        px += stat_w + 8

        # Pills must never run under the navigation tabs (observed overlap at 1366 px).
        pill_limit = min((r.x for r in self.nav_buttons.values()), default=self.surface.get_width()) - 8

        # 5. Active Scenario Pill
        scen_w = 140
        if px + scen_w <= pill_limit:
          draw_status_pill(
            self.surface,
            pygame.Rect(px, pill_y, scen_w, pill_h),
            f"SCEN: {self.scenario_ctrl.active_scenario[:11]}",
            self.font_small,
            text_color=COLOR_SECONDARY_ACCENT,
            bg_color=(8, 38, 30),
            border_color=COLOR_PANEL_BORDER,
          )
        px += scen_w + 8

        # 6. UDP Status Pill
        udp_w = 115
        is_udp = telemetry.udp_active
        if px + udp_w <= pill_limit:
          draw_status_pill(
            self.surface,
            pygame.Rect(px, pill_y, udp_w, pill_h),
            "UDP: 5006 ON" if is_udp else "UDP: STANDBY",
            self.font_small,
            text_color=COLOR_EMERALD if is_udp else COLOR_TEXT_MUTED,
            bg_color=(8, 38, 30),
            border_color=COLOR_EMERALD if is_udp else COLOR_PANEL_BORDER,
            dot_color=COLOR_EMERALD if is_udp else None,
          )

        # 7. Quiet navigation tabs: one active surface, no extra card chrome.
        for tab, tab_rect in self.nav_buttons.items():
            selected = tab == self.active_nav_tab
            pygame.draw.rect(
                self.surface,
                (22, 34, 30) if selected else (12, 16, 16),
                tab_rect,
                border_radius=5,
            )
            if selected:
                pygame.draw.rect(self.surface, COLOR_PRIMARY_ACCENT, tab_rect, width=1, border_radius=5)
            label = self.font_small.render(tab, True, COLOR_TEXT_PRIMARY if selected else COLOR_TEXT_SECONDARY)
            self.surface.blit(label, (tab_rect.centerx - label.get_width() // 2, tab_rect.centery - label.get_height() // 2))

        # 8. Draw Header Help Button
        self.btn_help.draw(self.surface, self.font_mono_small)

    def _draw_oscilloscope(self, buffer_data: np.ndarray) -> None:
        """Render dual-channel oscilloscope with glowing traces, grid, and voltage scales."""
        draw_card(
            self.surface,
            self.rect_osc_panel,
            col_top=(14, 45, 38),
            col_bot=(8, 30, 24),
            col_border=COLOR_PANEL_BORDER,
            border_radius=6,
        )

        # Header with view mode indicator
        view_label = "FILTERED VIEW (20-450 Hz)" if self.is_filtered_view else "RAW UNFILTERED VIEW"
        title_surf = self.font_panel_header.render(f"DUAL-CHANNEL OSCILLOSCOPE — {view_label}", True, COLOR_TEXT_PRIMARY)
        scale_surf = self.font_small.render(f"Range: ±{int(self.voltage_scale_uv)} µV | Time: 3.0s (3000 spls)", True, COLOR_TEXT_MUTED)
        self.surface.blit(title_surf, (self.rect_osc_panel.x + 12, self.rect_osc_panel.y + 6))
        self.surface.blit(scale_surf, (self.rect_osc_panel.right - scale_surf.get_width() - 14, self.rect_osc_panel.y + 8))

        # Channel 1: Forearm Flexor
        self._draw_single_oscilloscope_strip(
            self.rect_ch1_strip,
            buffer_data[0, -DISPLAY_SAMPLES:],
            COLOR_CH1,
            "CH1: FOREARM FLEXOR (ANTERIOR)",
        )

        # Channel 2: Forearm Extensor
        self._draw_single_oscilloscope_strip(
            self.rect_ch2_strip,
            buffer_data[1, -DISPLAY_SAMPLES:],
            COLOR_CH2,
            "CH2: FOREARM EXTENSOR (POSTERIOR)",
        )

    def _draw_single_oscilloscope_strip(
        self,
        strip_rect: pygame.Rect,
        signal_data: np.ndarray,
        trace_color: Tuple[int, int, int],
        label_text: str,
    ) -> None:
        """Render an individual isolated channel trace strip with fine grid and glowing waveform."""
        channel_bg = (10, 16, 16) if trace_color == COLOR_CH1 else (16, 15, 12)
        pygame.draw.rect(self.surface, channel_bg, strip_rect, border_radius=4)
        pygame.draw.rect(self.surface, (34, 53, 47), strip_rect, width=1, border_radius=4)

        # Zero baseline and grid divisions
        mid_y = strip_rect.centery
        pygame.draw.line(self.surface, (25, 75, 58), (strip_rect.x, mid_y), (strip_rect.right, mid_y), 1)

        # Grid lines
        for frac in [0.25, 0.75]:
            gy = strip_rect.y + int(strip_rect.height * frac)
            pygame.draw.line(self.surface, COLOR_GRID_SUBTLE, (strip_rect.x, gy), (strip_rect.right, gy), 1)

        for gx_frac in [0.25, 0.5, 0.75]:
            gx = strip_rect.x + int(strip_rect.width * gx_frac)
            pygame.draw.line(self.surface, COLOR_GRID_SUBTLE, (gx, strip_rect.y), (gx, strip_rect.bottom), 1)

        # Channel label and zero voltage reference
        lbl = self.font_small.render(label_text, True, trace_color)
        zero_ref = self.font_tiny.render("0 µV", True, COLOR_TEXT_MUTED)
        self.surface.blit(lbl, (strip_rect.x + 8, strip_rect.y + 4))
        self.surface.blit(zero_ref, (strip_rect.right - zero_ref.get_width() - 8, mid_y - 6))

        # Downsample waveform to match pixel width
        pts = []
        n_samples = len(signal_data)
        pw = strip_rect.width
        step = max(1, n_samples // pw)

        # Max voltage boundary for scaling
        v_scale = max(10.0, self.voltage_scale_uv)

        # Vectorised (same sample indices and integer truncation as the former per-pixel loop).
        if pw > 0 and n_samples > 0:
            px = np.arange(pw)
            idx = np.minimum(n_samples - 1, px * step)
            vals = np.asarray(signal_data, dtype=np.float64)[idx] / v_scale
            py = mid_y - (vals * (strip_rect.height / 2.0 - 4)).astype(np.int64)
            py = np.clip(py, strip_rect.y + 2, strip_rect.bottom - 2)
            pts = np.column_stack((strip_rect.x + px, py)).tolist()

        if len(pts) > 1:
            pygame.draw.lines(self.surface, trace_color, False, pts, 1)

    def _draw_rectified_envelope(
        self,
        rectified_buffer: np.ndarray,
        envelope_buffer: np.ndarray,
    ) -> None:
        """Render Full-Wave Rectified + Linear Envelope oscilloscope."""
        draw_card(
            self.surface,
            self.rect_rect_panel,
            col_top=(14, 45, 38),
            col_bot=(8, 30, 24),
            col_border=COLOR_PANEL_BORDER,
            border_radius=6,
        )

        title_surf = self.font_panel_header.render("SIGNAL CONDITIONING — FULL-WAVE RECTIFICATION & LINEAR ENVELOPE (6 Hz)", True, COLOR_TEXT_PRIMARY)
        leg1 = self.font_small.render("— Flexor Env", True, COLOR_CH1_ENV)
        leg2 = self.font_small.render("— Extensor Env", True, COLOR_CH2_ENV)
        self.surface.blit(title_surf, (self.rect_rect_panel.x + 12, self.rect_rect_panel.y + 6))
        self.surface.blit(leg2, (self.rect_rect_panel.right - leg2.get_width() - 14, self.rect_rect_panel.y + 8))
        self.surface.blit(leg1, (self.rect_rect_panel.right - leg2.get_width() - leg1.get_width() - 24, self.rect_rect_panel.y + 8))

        inner_rect = pygame.Rect(self.rect_rect_panel.x + 8, self.rect_rect_panel.y + 28, self.rect_rect_panel.width - 16, self.rect_rect_panel.height - 34)
        pygame.draw.rect(self.surface, (6, 24, 18), inner_rect, border_radius=4)
        pygame.draw.rect(self.surface, (20, 55, 42), inner_rect, width=1, border_radius=4)

        base_y = inner_rect.bottom - 4

        # Plot rectified background trace for Flexor
        pw = inner_rect.width
        n_samples = DISPLAY_SAMPLES
        step = max(1, n_samples // pw)
        flex_rect = rectified_buffer[0, -n_samples:]
        ext_rect = rectified_buffer[1, -n_samples:]
        flex_env = envelope_buffer[0, -n_samples:]
        ext_env = envelope_buffer[1, -n_samples:]
        observed = np.concatenate((flex_env, ext_env)) if len(flex_env) and len(ext_env) else np.array([0.0])
        env_scale = float(np.max(np.abs(observed))) * 1.35
        v_scale = max(10.0, min(float(self.voltage_scale_uv), max(28.0, env_scale)))

        pts_flex_env = []
        pts_ext_env = []

        # Vectorised (identical indices/truncation to the former per-pixel loop).
        if pw > 0 and len(flex_env) and len(ext_env):
            px = np.arange(pw)
            idx = np.minimum(min(n_samples, len(flex_env), len(ext_env)) - 1, px * step)
            xs = inner_rect.x + px
            gain = (inner_rect.height - 8) / v_scale
            y_fl = base_y - (np.asarray(flex_env, dtype=np.float64)[idx] * gain).astype(np.int64)
            y_ex = base_y - (np.asarray(ext_env, dtype=np.float64)[idx] * gain).astype(np.int64)
            pts_flex_env = np.column_stack((xs, np.clip(y_fl, inner_rect.y + 2, base_y))).tolist()
            pts_ext_env = np.column_stack((xs, np.clip(y_ex, inner_rect.y + 2, base_y))).tolist()

        if len(pts_flex_env) > 1:
            pygame.draw.lines(self.surface, COLOR_CH1_ENV, False, pts_flex_env, 2)
        if len(pts_ext_env) > 1:
            pygame.draw.lines(self.surface, COLOR_CH2_ENV, False, pts_ext_env, 2)

    def _draw_psd(
        self,
        spectral_metrics: Dict[str, Any],
        features: Dict[str, ChannelFeatures],
    ) -> None:
        """Render Welch Power Spectral Density spectrum with MDF and MNF markers."""
        draw_card(
            self.surface,
            self.rect_psd_panel,
            col_top=(14, 45, 38),
            col_bot=(8, 30, 24),
            col_border=COLOR_PANEL_BORDER,
            border_radius=6,
        )

        title_surf = self.font_panel_header.render("FREQUENCY ANALYSIS — WELCH POWER SPECTRAL DENSITY (0 - 500 Hz)", True, COLOR_TEXT_PRIMARY)
        self.surface.blit(title_surf, (self.rect_psd_panel.x + 12, self.rect_psd_panel.y + 6))

        # MDF & MNF tags
        mdf_fl = features["forearm_flexor"].mdf if "forearm_flexor" in features else 0.0
        mnf_fl = features["forearm_flexor"].mnf if "forearm_flexor" in features else 0.0
        mdf_ex = features["forearm_extensor"].mdf if "forearm_extensor" in features else 0.0
        mnf_ex = features["forearm_extensor"].mnf if "forearm_extensor" in features else 0.0

        tags_surf = self.font_small.render(f"CH1 MDF/MNF: {mdf_fl:.0f}/{mnf_fl:.0f} Hz   |   CH2 MDF/MNF: {mdf_ex:.0f}/{mnf_ex:.0f} Hz", True, COLOR_SECONDARY_ACCENT)
        self.surface.blit(tags_surf, (self.rect_psd_panel.right - tags_surf.get_width() - 14, self.rect_psd_panel.y + 8))

        inner_rect = pygame.Rect(self.rect_psd_panel.x + 8, self.rect_psd_panel.y + 28, self.rect_psd_panel.width - 16, self.rect_psd_panel.height - 34)
        pygame.draw.rect(self.surface, (6, 24, 18), inner_rect, border_radius=4)
        pygame.draw.rect(self.surface, (20, 55, 42), inner_rect, width=1, border_radius=4)

        # Plot PSD curves if present
        if "freqs" in spectral_metrics and "psd" in spectral_metrics:
            freqs = spectral_metrics["freqs"]
            psd = spectral_metrics["psd"]
            psd1 = psd[0] if len(psd) > 0 else np.array([])
            psd2 = psd[1] if len(psd) > 1 else np.array([])

            if len(freqs) == 0 or len(psd1) == 0 or len(psd2) == 0:
                return

            # Max power for scaling
            max_p = max(1e-6, max(np.max(psd1), np.max(psd2)))
            pw = inner_rect.width
            f_max = PSD_FMAX_HZ

            pts1 = []
            pts2 = []
            for i, f in enumerate(freqs):
                if f > f_max:
                    break
                px = inner_rect.x + int((f / f_max) * pw)
                py1 = inner_rect.bottom - 4 - int((psd1[i] / max_p) * (inner_rect.height - 10))
                py2 = inner_rect.bottom - 4 - int((psd2[i] / max_p) * (inner_rect.height - 10))
                pts1.append((px, max(inner_rect.y + 2, py1)))
                pts2.append((px, max(inner_rect.y + 2, py2)))

            if len(pts1) > 1:
                pygame.draw.lines(self.surface, COLOR_CH1, False, pts1, 2)
            if len(pts2) > 1:
                pygame.draw.lines(self.surface, COLOR_CH2, False, pts2, 2)

    def _draw_continuous_panel(
        self,
        features: Dict[str, ChannelFeatures],
        telemetry: TelemetryState,
    ) -> None:
        """Render Continuous Muscle Control section with large visual activation meters."""
        draw_card(
            self.surface,
            self.rect_continuous_panel,
            col_top=(14, 45, 38),
            col_bot=(8, 30, 24),
            col_border=COLOR_PANEL_BORDER,
            border_radius=6,
        )

        title_surf = self.font_panel_header.render("CONTINUOUS MUSCLE CONTROL", True, COLOR_TEXT_PRIMARY)
        sub_tag = self.font_tiny.render("Layer 1: Continuous Analog Signals", True, COLOR_PRIMARY_ACCENT)
        self.surface.blit(title_surf, (self.rect_continuous_panel.x + 12, self.rect_continuous_panel.y + 6))
        self.surface.blit(sub_tag, (self.rect_continuous_panel.right - sub_tag.get_width() - 12, self.rect_continuous_panel.y + 8))

        # Flexor & Extensor Meters
        f_act = telemetry.flexor_activation
        e_act = telemetry.extensor_activation
        f_rms = features["forearm_flexor"].rms if "forearm_flexor" in features else 0.0
        e_rms = features["forearm_extensor"].rms if "forearm_extensor" in features else 0.0

        bar_x = self.rect_continuous_panel.x + 100
        bar_w = self.rect_continuous_panel.width - 180
        bar_h = 16

        # Row 1: Flexor (CH1)
        y1 = self.rect_continuous_panel.y + 28
        lbl_fl = self.font_small.render("CH1 FLEXOR", True, COLOR_CH1)
        self.surface.blit(lbl_fl, (self.rect_continuous_panel.x + 12, y1))
        # Meter track
        pygame.draw.rect(self.surface, (6, 24, 18), (bar_x, y1, bar_w, bar_h), border_radius=4)
        pygame.draw.rect(self.surface, (20, 55, 42), (bar_x, y1, bar_w, bar_h), width=1, border_radius=4)
        fw = int(bar_w * max(0.0, min(1.0, f_act)))
        if fw > 0:
            pygame.draw.rect(self.surface, COLOR_PRIMARY_ACCENT, (bar_x, y1, fw, bar_h), border_radius=4)
        val_fl = self.font_mono_small.render(f"{int(f_act*100)}% ({f_rms:.1f}µV)", True, COLOR_TEXT_PRIMARY)
        self.surface.blit(val_fl, (bar_x + bar_w + 10, y1))

        # Row 2: Extensor (CH2)
        y2 = self.rect_continuous_panel.y + 54
        lbl_ex = self.font_small.render("CH2 EXTENSOR", True, COLOR_CH2)
        self.surface.blit(lbl_ex, (self.rect_continuous_panel.x + 12, y2))
        pygame.draw.rect(self.surface, (6, 24, 18), (bar_x, y2, bar_w, bar_h), border_radius=4)
        pygame.draw.rect(self.surface, (20, 55, 42), (bar_x, y2, bar_w, bar_h), width=1, border_radius=4)
        ew = int(bar_w * max(0.0, min(1.0, e_act)))
        if ew > 0:
            pygame.draw.rect(self.surface, (218, 241, 165), (bar_x, y2, ew, bar_h), border_radius=4)
        val_ex = self.font_mono_small.render(f"{int(e_act*100)}% ({e_rms:.1f}µV)", True, COLOR_TEXT_PRIMARY)
        self.surface.blit(val_ex, (bar_x + bar_w + 10, y2))

    def _draw_gesture_panel(
        self,
        gesture_state: Optional[GestureState],
        telemetry: TelemetryState,
    ) -> None:
        """Render dedicated Gesture Classifier panel (Discrete Control Layer)."""
        draw_card(
            self.surface,
            self.rect_gesture_panel,
            col_top=(14, 45, 38),
            col_bot=(8, 30, 24),
            col_border=COLOR_PANEL_BORDER,
            border_radius=6,
        )

        title_surf = self.font_panel_header.render("GESTURE CLASSIFIER — DISCRETE CONTROL", True, COLOR_TEXT_PRIMARY)
        layer_tag = self.font_tiny.render("Layer 2: Rule-Based FSM", True, COLOR_PURPLE)
        self.surface.blit(title_surf, (self.rect_gesture_panel.x + 12, self.rect_gesture_panel.y + 6))
        self.surface.blit(layer_tag, (self.rect_gesture_panel.right - layer_tag.get_width() - 12, self.rect_gesture_panel.y + 8))

        curr_gesture = gesture_state.current_gesture if gesture_state else GestureClass.REST.value
        curr_state = gesture_state.current_state if gesture_state else ClassifierState.IDLE.value
        conf_pct = int((gesture_state.confidence if gesture_state else 0.0) * 100)
        dur_ms = int(gesture_state.duration_ms if gesture_state else 0.0)
        last_event_name = gesture_state.last_event.gesture if (gesture_state and gesture_state.last_event) else "NONE"

        # Badge colors based on gesture class
        if curr_gesture == GestureClass.HAND_CLENCH.value:
            badge_color = COLOR_EMERALD
        elif curr_gesture == GestureClass.DOUBLE_CLENCH.value:
            badge_color = COLOR_PURPLE
        elif curr_gesture == GestureClass.FLEXOR_ACTIVATION.value:
            badge_color = COLOR_CH1
        elif curr_gesture == GestureClass.EXTENSOR_ACTIVATION.value:
            badge_color = COLOR_CH2
        elif curr_gesture == GestureClass.UNKNOWN.value:
            badge_color = COLOR_ROSE
        else:
            badge_color = COLOR_TEXT_SECONDARY

        # Row 1: CURRENT GESTURE & CONFIDENCE
        rx = self.rect_gesture_panel.x + 12
        ry = self.rect_gesture_panel.y + 26

        lbl_cg = self.font_small.render("CURRENT GESTURE:", True, COLOR_TEXT_MUTED)
        self.surface.blit(lbl_cg, (rx, ry))

        val_cg = self.font_mono_small.render(f" {curr_gesture} ", True, COLOR_TEXT_PRIMARY)
        cg_w = val_cg.get_width() + 10
        cg_rect = pygame.Rect(rx + 115, ry - 2, cg_w, 20)
        pygame.draw.rect(self.surface, (14, 48, 38), cg_rect, border_radius=4)
        pygame.draw.rect(self.surface, badge_color, cg_rect, width=1, border_radius=4)
        self.surface.blit(val_cg, (rx + 120, ry))

        # Confidence & State tags on right
        txt_state = self.font_tiny.render(f"STATE: {curr_state}", True, COLOR_TEXT_MUTED)
        txt_conf = self.font_mono_small.render(f"CONF: {conf_pct}%", True, COLOR_EMERALD if conf_pct >= 70 else COLOR_AMBER)
        self.surface.blit(txt_conf, (self.rect_gesture_panel.right - txt_conf.get_width() - 14, ry))
        self.surface.blit(txt_state, (self.rect_gesture_panel.right - txt_state.get_width() - 14, ry + 18))

        # Row 2: Duration & Last Event
        ry2 = ry + 22
        lbl_dur = self.font_tiny.render(f"DURATION: {dur_ms} ms   |   LAST EVENT: {last_event_name}", True, COLOR_TEXT_SECONDARY)
        self.surface.blit(lbl_dur, (rx, ry2))

        # Row 3: Event History Table
        ry_hist = ry2 + 18
        hist_title = self.font_tiny.render("EVENT HISTORY (MOST RECENT FIRST):", True, COLOR_TEXT_MUTED)
        self.surface.blit(hist_title, (rx, ry_hist))

        hist_box = pygame.Rect(rx, ry_hist + 14, self.rect_gesture_panel.width - 24, self.rect_gesture_panel.bottom - ry_hist - 20)
        pygame.draw.rect(self.surface, (6, 24, 18), hist_box, border_radius=4)
        pygame.draw.rect(self.surface, COLOR_PANEL_BORDER, hist_box, width=1, border_radius=4)

        recent_evs = gesture_state.recent_events if gesture_state else []
        if recent_evs:
            max_lines = max(1, hist_box.height // 14)
            for idx, ev in enumerate(recent_evs[:max_lines]):
                ev_str = ev.format_log_entry()
                col = COLOR_EMERALD if "CLENCH" in ev.gesture else (COLOR_CH1 if "FLEXOR" in ev.gesture else (COLOR_CH2 if "EXTENSOR" in ev.gesture else COLOR_TEXT_SECONDARY))
                line_surf = self.font_tiny.render(f"• {ev_str} (conf: {int(ev.confidence*100)}%)", True, col)
                self.surface.blit(line_surf, (hist_box.x + 6, hist_box.y + 3 + idx * 14))
        else:
            empty_surf = self.font_tiny.render("No gesture events recorded yet — perform a muscle contraction.", True, COLOR_TEXT_MUTED)
            self.surface.blit(empty_surf, (hist_box.x + 8, hist_box.y + 8))

    def _draw_scenarios_bench(self) -> None:
        """Render 13-scenario interactive bench (12 Presets + CUSTOM Button)."""
        draw_card(
            self.surface,
            self.rect_scenarios_panel,
            col_top=(14, 45, 38),
            col_bot=(8, 30, 24),
            col_border=COLOR_PANEL_BORDER,
            border_radius=6,
        )

        title_surf = self.font_panel_header.render("SIMULATION SCENARIOS", True, COLOR_TEXT_PRIMARY)
        self.surface.blit(title_surf, (self.rect_scenarios_panel.x + 12, self.rect_scenarios_panel.y + 6))

        for btn in self.scenario_buttons:
            btn.draw(self.surface, self.font_small)

    def _draw_sliders_bench(self) -> None:
        """Render continuous interactive parameter sliders bench."""
        is_custom = (self.scenario_ctrl.active_scenario == "CUSTOM")
        draw_card(
            self.surface,
            self.rect_sliders_panel,
            col_top=(16, 50, 42) if is_custom else (14, 45, 38),
            col_bot=(8, 32, 26),
            col_border=COLOR_PRIMARY_ACCENT if is_custom else COLOR_PANEL_BORDER,
            border_radius=6,
            glow_color=COLOR_PRIMARY_ACCENT if is_custom else None,
        )

        title_surf = self.font_panel_header.render("CONTINUOUS CONTROL & SIGNAL PARAMETERS", True, COLOR_TEXT_PRIMARY)
        self.surface.blit(title_surf, (self.rect_sliders_panel.x + 12, self.rect_sliders_panel.y + 6))

        if is_custom:
            tag = self.font_tiny.render("CUSTOM ACTIVE — MANUAL SLIDERS", True, COLOR_PRIMARY_ACCENT)
            self.surface.blit(tag, (self.rect_sliders_panel.right - tag.get_width() - 12, self.rect_sliders_panel.y + 8))

        for s in self.sliders:
            s.draw(self.surface, self.font_small, self.font_mono_small)

    def _draw_transport_bar(self) -> None:
        """Render transport buttons: Pause, Reset, Mode, Debug, UDP."""
        self.btn_pause.draw(self.surface, self.font_mono_small)
        self.btn_reset.draw(self.surface, self.font_mono_small)
        self.btn_filter_mode.draw(self.surface, self.font_mono_small)
        self.btn_debug.draw(self.surface, self.font_mono_small)
        self.btn_udp.draw(self.surface, self.font_mono_small)

    def _draw_footer(self, telemetry: TelemetryState) -> None:
        """Render persistent bottom regulatory disclaimer and shortcut legend."""
        pygame.draw.rect(self.surface, (5, 22, 17), self.rect_footer)
        pygame.draw.line(self.surface, COLOR_PANEL_BORDER, (0, self.rect_footer.y), (self.rect_footer.right, self.rect_footer.y), 1)

        disc_surf = self.font_small.render(DISCLAIMER_TEXT, True, (244, 150, 150))
        self.surface.blit(disc_surf, (14, self.rect_footer.y + 8))

        shortcuts_text = "[SPACE] Pause | [R] Reset | [D] Debug | [U] UDP | [C] Custom | [H/?] Help | [1-9,M,P,0] Scenarios"
        sc_surf = self.font_tiny.render(shortcuts_text, True, COLOR_TEXT_MUTED)
        self.surface.blit(sc_surf, (self.rect_footer.right - sc_surf.get_width() - 14, self.rect_footer.y + 10))

    def _draw_toast(self) -> None:
        """Render transient notification message."""
        toast_surf = self.font_mono.render(self.toast_message, True, COLOR_TEXT_PRIMARY)
        tw = toast_surf.get_width() + 24
        th = 32
        tx = (self.surface.get_width() - tw) // 2
        ty = 68
        t_rect = pygame.Rect(tx, ty, tw, th)
        draw_card(self.surface, t_rect, (16, 68, 52), (8, 40, 30), COLOR_PRIMARY_ACCENT, border_radius=6, glow_color=COLOR_PRIMARY_ACCENT)
        self.surface.blit(toast_surf, (tx + 12, ty + 6))

    def _draw_debug_overlay(
        self,
        telemetry: TelemetryState,
        features: Dict[str, ChannelFeatures],
        spectral_metrics: Dict[str, Any],
        gesture_state: Optional[GestureState] = None,
    ) -> None:
        """Render translucent engineering debug overlay (Default = OFF)."""
        dw = 440
        dh = 300
        dx = 20
        dy = 70
        d_rect = pygame.Rect(dx, dy, dw, dh)

        draw_card(self.surface, d_rect, (6, 24, 18), (4, 18, 14), COLOR_PURPLE, border_radius=6, glow_color=COLOR_PURPLE)

        title = self.font_mono.render("ENGINEERING DIAGNOSTIC OVERLAY", True, COLOR_PURPLE)
        self.surface.blit(title, (dx + 12, dy + 10))

        curr_gest = gesture_state.current_gesture if gesture_state else "NONE"
        curr_st = gesture_state.current_state if gesture_state else "NONE"
        last_ev = gesture_state.last_event.gesture if (gesture_state and gesture_state.last_event) else "NONE"

        debug_lines = [
            f"Sampling Rate:      {SAMPLE_RATE_HZ} Hz  (Period: 1.0 ms)",
            f"Buffer Allocation:  {self.source.get_buffer().shape} (2ch x 5000 spls)",
            f"Render FPS:         {telemetry.fps:.1f} / 60.0 target",
            f"DSP Cycle Latency:  {telemetry.dsp_latency_ms:.2f} ms",
            f"Active Scenario:    {self.scenario_ctrl.active_scenario}",
            f"Signal Valid Flag:  {self.source.signal_valid}",
            f"Continuous Flexor:  {telemetry.flexor_activation:.3f} (0.0 to 1.0)",
            f"Continuous Extensor:{telemetry.extensor_activation:.3f} (0.0 to 1.0)",
            f"Classifier Gesture: {curr_gest} (Conf: {int((gesture_state.confidence if gesture_state else 0)*100)}%)",
            f"Classifier State:   {curr_st} (Duration: {int(gesture_state.duration_ms if gesture_state else 0)} ms)",
            f"Last Confirmed Ev:  {last_ev}",
            f"UDP Socket State:   {'ACTIVE' if telemetry.udp_active else 'STANDBY'} (Port 5006)",
            f"UDP Broadcast Rate: {telemetry.udp_packet_rate:.1f} pkt/s | Sent: {telemetry.udp_packets_sent}",
            f"Flexor MDF / MNF:   {features['forearm_flexor'].mdf:.1f} Hz / {features['forearm_flexor'].mnf:.1f} Hz",
        ]

        for idx, line in enumerate(debug_lines):
            line_surf = self.font_mono_small.render(line, True, COLOR_TEXT_PRIMARY)
            self.surface.blit(line_surf, (dx + 12, dy + 32 + idx * 18))

    def _draw_exit_dialog(self) -> None:
        """Render exit confirmation modal."""
        dw = 380
        dh = 140
        dx = (self.surface.get_width() - dw) // 2
        dy = (self.surface.get_height() - dh) // 2
        m_rect = pygame.Rect(dx, dy, dw, dh)

        dim_surf = pygame.Surface(self.surface.get_size(), pygame.SRCALPHA)
        dim_surf.fill((0, 0, 0, 180))
        self.surface.blit(dim_surf, (0, 0))

        draw_card(self.surface, m_rect, (14, 45, 38), (8, 28, 22), COLOR_AMBER, border_radius=8, glow_color=COLOR_AMBER)

        t1 = self.font_panel_header.render("CONFIRM TERMINATION", True, COLOR_AMBER)
        t2 = self.font_body.render("Exit EMG Simulation Laboratory?", True, COLOR_TEXT_PRIMARY)
        t3 = self.font_mono_small.render("Press [Y] to Exit   |   Press [N] / [ESC] to Cancel", True, COLOR_TEXT_SECONDARY)

        self.surface.blit(t1, (dx + (dw - t1.get_width()) // 2, dy + 20))
        self.surface.blit(t2, (dx + (dw - t2.get_width()) // 2, dy + 52))
        self.surface.blit(t3, (dx + (dw - t3.get_width()) // 2, dy + 88))
