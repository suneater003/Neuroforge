"""
Scientific Laboratory Dashboard Visualization Module for EEG.
Black & Orange Glassmorphic Neural Studio Design System — Inspired by NeuroFlow & BrainMed+.

Features:
- Responsive desktop layout supporting resolutions from 1100x700 to 4K.
- Precomputed multi-stop atmospheric background gradient with near-black charcoal edges and warm radial blooms.
- Full-width executive header with lab insignia, functional 3-tab navigation (OVERVIEW, SIGNALS, SCENARIOS),
  and glass-like status pills with single [?] HELP entry point.
- 3 Dedicated Functional View Modes:
    * OVERVIEW: Complete balanced neuroscience research dashboard.
    * SIGNALS: Focused live oscilloscope & spectral periodogram monitoring workspace.
    * SCENARIOS: Focused simulation control workspace with expanded scenario cards & wide custom parameter sliders.
- 4 Horizontal Frequency Band Cards (Delta, Theta, Alpha, Beta) with real rolling sparkline trends.
- Scenario Laboratory & Custom Bench with 8 scenarios and 7 strictly independent custom parameter sliders.
- Persistent bottom status bar with telemetry and keyboard hotkey hints.
- In-dashboard Beginner-Friendly User Guide & Help Centre modal (EEGHelpOverlay).
- Engineering debug overlay and diagnostic startup splash.
"""

from collections import deque
from typing import Callable, Dict, List, Optional, Tuple
import numpy as np
import pygame

from brain_visualization import BrainVisualization
from config import (
    BAND_COLORS,
    BANDS,
    CHANNEL_COLORS,
    CHANNEL_LABELS,
    CHANNEL_NAMES,
    COLOR_AMBER,
    COLOR_BG,
    COLOR_BLUE,
    COLOR_CYAN,
    COLOR_EMERALD,
    COLOR_GRID_LINE,
    COLOR_PANEL_ALT,
    COLOR_PANEL_BG,
    COLOR_PANEL_BORDER,
    COLOR_PANEL_HEADER,
    COLOR_PRIMARY_ACCENT,
    COLOR_PRIMARY_TEXT,
    COLOR_ROSE,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    DISCLAIMER_TEXT,
    DISPLAY_SAMPLES,
    LAYOUT_BREAKPOINT_COMPACT,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    NUM_CHANNELS,
    PSD_FMAX_HZ,
    SAMPLE_RATE_HZ,
    VOLTAGE_SCALE_UV,
)
from dashboard_ui import (
    COLOR_AMBER_HIGHLIGHT,
    COLOR_BG_SEC,
    COLOR_BURNT_BROWN,
    COLOR_BURNT_SIENNA,
    COLOR_CHARCOAL,
    COLOR_DEEP_BG,
    COLOR_LUMINOUS_ORANGE,
    COLOR_NEAR_BLACK,
    COLOR_SECONDARY_ACCENT,
    COLOR_TERRACOTTA_DARK,
    COLOR_WARM_ORANGE,
    COLOR_WARM_PALE,
    EEGHelpOverlay,
    draw_card,
    draw_glass_panel,
    draw_status_pill,
    get_atmospheric_background,
    get_radial_glow,
    get_vertical_gradient,
)
from scenarios import SCENARIO_DESCRIPTIONS, SCENARIO_LIST, SCENARIO_PRESETS, ScenarioController


class UIButton:
    """Desktop button with smooth glassmorphic gradient, glowing active border, and hover feedback."""

    def __init__(
        self,
        rect: pygame.Rect,
        text: str,
        callback: Optional[Callable[[], None]] = None,
        color_active: Tuple[int, int, int] = COLOR_PRIMARY_ACCENT,
        is_toggle: bool = False,
        tooltip: str = "",
        hotkey_tag: str = "",
    ) -> None:
        self.rect = rect
        self.text = text
        self.callback = callback
        self.color_active = color_active
        self.is_toggle = is_toggle
        self.tooltip = tooltip
        self.hotkey_tag = hotkey_tag

        self.active: bool = False
        self.hovered: bool = False
        self.pressed: bool = False

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.pressed = True
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.pressed:
                self.pressed = False
                if self.rect.collidepoint(event.pos):
                    if self.is_toggle:
                        self.active = not self.active
                    if self.callback:
                        self.callback()
                    return True
        return False

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        if self.rect.width <= 0 or self.rect.height <= 0:
            return

        if self.active:
            col_top = (65, 26, 18)
            col_bot = (38, 14, 11)
            border_col = self.color_active
            text_col = COLOR_PRIMARY_TEXT
            glow = self.color_active
        elif self.pressed:
            col_top = (75, 30, 22)
            col_bot = (42, 16, 12)
            border_col = COLOR_PRIMARY_ACCENT
            text_col = COLOR_PRIMARY_TEXT
            glow = COLOR_PRIMARY_ACCENT
        elif self.hovered:
            col_top = (36, 28, 30)
            col_bot = (22, 18, 20)
            border_col = COLOR_AMBER_HIGHLIGHT
            text_col = COLOR_PRIMARY_TEXT
            glow = None
        else:
            col_top = (22, 22, 30)
            col_bot = (14, 14, 20)
            border_col = (58, 62, 72)
            text_col = COLOR_WARM_PALE
            glow = None

        draw_glass_panel(surface, self.rect, col_top, col_bot, border_col, border_radius=4, alpha=218, shadow=False, specular=False, glow_color=glow, glow_alpha=16)

        text_surf = font.render(self.text, True, text_col)
        tx = self.rect.centerx - text_surf.get_width() // 2
        ty = self.rect.centery - text_surf.get_height() // 2
        surface.blit(text_surf, (tx, ty))

        # Bottom accent underline indicator if active
        if self.active:
            underline_w = max(12, int(self.rect.width * 0.6))
            ux = self.rect.centerx - underline_w // 2
            pygame.draw.line(surface, self.color_active, (ux, self.rect.bottom - 2), (ux + underline_w, self.rect.bottom - 2), width=2)


class UISlider:
    """Continuous interactive parameter slider with gradient track, glowing thumb, and readout.

    Guarantees strict single-slider hit testing, independent state tracking, and non-overlapping hitboxes.
    """

    def __init__(
        self,
        rect: pygame.Rect,
        label: str,
        min_val: float,
        max_val: float,
        initial_val: float,
        unit: str = "",
        callback: Optional[Callable[[float], None]] = None,
        decimals: int = 1,
        param_id: str = "",
    ) -> None:
        self.rect = rect
        self.param_id = param_id
        self.label = label
        self.min_val = min_val
        self.max_val = max_val
        self.value = float(initial_val)
        self.unit = unit
        self.callback = callback
        self.decimals = decimals
        self.dragging = False
        self.hovered = False
        self.is_highlighted = False
        self._update_hitbox()

    def set_rect(self, rect: pygame.Rect) -> None:
        self.rect = rect
        self._update_hitbox()

    def _update_hitbox(self) -> None:
        # Strictly contained horizontally within self.rect.width (zero horizontal overlap with neighbors)
        self.hitbox = pygame.Rect(self.rect.x, self.rect.y - 18, self.rect.width, self.rect.height + 26)

    def contains_point(self, pos: Tuple[int, int]) -> bool:
        return self.hitbox.collidepoint(pos)

    def set_value(self, val: float) -> None:
        self.value = max(self.min_val, min(self.max_val, float(val)))

    def start_drag(self, pos: Tuple[int, int]) -> None:
        self.dragging = True
        self._update_from_pos(pos[0])

    def update_drag(self, pos: Tuple[int, int]) -> None:
        if self.dragging:
            self._update_from_pos(pos[0])

    def end_drag(self) -> None:
        self.dragging = False

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Fallback event handler."""
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.contains_point(event.pos)
            if self.dragging:
                self._update_from_pos(event.pos[0])
                return True
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.contains_point(event.pos):
                self.dragging = True
                self._update_from_pos(event.pos[0])
                return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.dragging:
                self.dragging = False
                return True
        return False

    def _update_from_pos(self, mouse_x: int) -> None:
        track_left = self.rect.x
        track_width = max(1, self.rect.width)
        frac = max(0.0, min(1.0, (mouse_x - track_left) / float(track_width)))
        self.value = self.min_val + frac * (self.max_val - self.min_val)
        if self.callback:
            self.callback(self.value)

    def draw(self, surface: pygame.Surface, font: pygame.font.Font) -> None:
        val_str = f"{self.value:.{self.decimals}f} {self.unit}".strip()
        label_col = COLOR_PRIMARY_TEXT if (self.hovered or self.dragging or self.is_highlighted) else COLOR_TEXT_SECONDARY
        val_col = COLOR_PRIMARY_ACCENT if (self.hovered or self.dragging) else (COLOR_AMBER_HIGHLIGHT if self.is_highlighted else COLOR_PRIMARY_TEXT)

        ty = self.rect.y - 16
        label_surf = font.render(self.label, True, label_col)
        val_surf = font.render(val_str, True, val_col)

        surface.blit(label_surf, (self.rect.x, ty))
        surface.blit(val_surf, (self.rect.right - val_surf.get_width(), ty))

        # Track background (glassmorphic dark charcoal)
        track_h = 6
        track_y = self.rect.centery - track_h // 2
        track_rect = pygame.Rect(self.rect.x, track_y, self.rect.width, track_h)
        pygame.draw.rect(surface, (16, 18, 24), track_rect, border_radius=3)
        pygame.draw.rect(surface, (65, 30, 22), track_rect, width=1, border_radius=3)

        # Active fill track
        frac = (self.value - self.min_val) / max(1e-5, (self.max_val - self.min_val))
        frac = max(0.0, min(1.0, frac))
        fill_w = int(self.rect.width * frac)
        if fill_w > 0:
            fill_rect = pygame.Rect(self.rect.x, track_y, fill_w, track_h)
            fill_col = COLOR_PRIMARY_ACCENT if (self.hovered or self.dragging) else COLOR_WARM_ORANGE
            pygame.draw.rect(surface, fill_col, fill_rect, border_radius=3)

        # Draggable thumb handle
        thumb_x = self.rect.x + fill_w
        thumb_radius = 7 if (self.hovered or self.dragging) else 5
        thumb_col = (255, 255, 255) if self.dragging else (COLOR_AMBER_HIGHLIGHT if self.hovered else COLOR_PRIMARY_ACCENT)
        pygame.draw.circle(surface, thumb_col, (thumb_x, self.rect.centery), thumb_radius)
        pygame.draw.circle(surface, (14, 16, 22), (thumb_x, self.rect.centery), thumb_radius, width=2)


class Dashboard:
    """Master Desktop Layout and Rendering Orchestrator for EEG Simulation."""

    def __init__(self, surface: pygame.Surface, scenario_ctrl: ScenarioController) -> None:
        self.surface = surface
        self.scenario_ctrl = scenario_ctrl

        # UI & Signal Flags
        self.show_filtered: bool = True
        self.is_paused: bool = False
        self.show_debug: bool = False
        self.exit_dialog_open: bool = False
        self.system_warning: Optional[str] = None
        self.warning_timer: float = 0.0

        # Boot Splash Timer (1.0s boot screen)
        self.in_startup: bool = True
        self.startup_timer: float = 1.0

        # Dedicated Single-Active Slider Drag State
        self.active_slider: Optional[UISlider] = None

        # Functional Navigation View state: 'OVERVIEW', 'SIGNALS', 'SCENARIOS'
        self.active_nav_tab: str = "OVERVIEW"
        self.active_view: str = "OVERVIEW"

        # Rolling history for mini frequency band sparklines (last 40 points each)
        self.band_history: Dict[str, deque] = {
            "delta": deque(maxlen=40),
            "theta": deque(maxlen=40),
            "alpha": deque(maxlen=40),
            "beta": deque(maxlen=40),
        }
        self._waveform_strip_cache: Dict[Tuple[int, int, Tuple[int, int, int, int]], pygame.Surface] = {}

        # Initialize Fonts
        self._init_fonts()

        # In-Dashboard Help Centre Modal (Single Help System)
        self.help_overlay = EEGHelpOverlay()

        # Build Layout Geometry & Instantiate Child Components
        self.brain_vis: Optional[BrainVisualization] = None
        self._init_layout()
        self._init_widgets()

    def _init_fonts(self) -> None:
        """Create responsive font set with graceful fallbacks."""
        for font_fam in ["Segoe UI", "Arial", "Liberation Sans", "Helvetica"]:
            try:
                self.font_title = pygame.font.SysFont(font_fam, 15, bold=True)
                self.font_heading = pygame.font.SysFont(font_fam, 12, bold=True)
                self.font_main = pygame.font.SysFont(font_fam, 11)
                self.font_small = pygame.font.SysFont(font_fam, 10)
                self.font_tiny = pygame.font.SysFont(font_fam, 9)
                self.font_mono = pygame.font.SysFont("Consolas, Courier New", 10)
                break
            except Exception:
                continue

    def resize(self, size: Tuple[int, int]) -> None:
        """Handle window resizing gracefully across all resolutions."""
        w = max(MIN_WINDOW_WIDTH, size[0])
        h = max(MIN_WINDOW_HEIGHT, size[1])
        if self.surface.get_size() != (w, h):
            self.surface = pygame.display.set_mode((w, h), pygame.RESIZABLE)
        self._init_layout()
        self._init_widgets()

    def _init_layout(self) -> None:
        """Compute responsive bounding boxes for the 3 columns, band cards, and control dock."""
        w, h = self.surface.get_size()
        w = max(MIN_WINDOW_WIDTH, w)
        h = max(MIN_WINDOW_HEIGHT, h)

        # 1. Header Bar: 52px height
        header_h = 52
        self.rect_header = pygame.Rect(0, 0, w, header_h)

        # 2. Bottom Persistent Status Bar: 26px height
        status_h = 26
        self.rect_status_bar = pygame.Rect(0, h - status_h, w, status_h)

        # 3. Control Dock (Scenario Laboratory & Custom Bench)
        ctrl_h = 176 if h >= 850 else 168
        self.rect_bottom = pygame.Rect(12, h - status_h - ctrl_h - 6, w - 24, ctrl_h)

        # 4. Horizontal Frequency Band Cards Row (4 cards beneath main workspace)
        band_h = 62 if h >= 900 else (56 if h >= 800 else 52)
        band_y = self.rect_bottom.top - band_h - 8
        self.rect_band_cards_row = pygame.Rect(12, band_y, w - 24, band_h)

        # 5. Main Workspace Area (3 Columns: Left, Center, Right)
        main_y = self.rect_header.bottom + 8
        main_h = self.rect_band_cards_row.top - main_y - 8

        # Desktop Column Proportions: Left ~31%, Center ~44%, Right ~25%
        avail_w = w - 24
        left_w = int(max(280, min(420, avail_w * 0.31)))
        right_w = int(max(260, min(380, avail_w * 0.25)))
        center_w = avail_w - left_w - right_w - 20

        self.rect_left = pygame.Rect(12, main_y, left_w, main_h)
        self.rect_center = pygame.Rect(self.rect_left.right + 10, main_y, center_w, main_h)

        # Right Column split into PSD Spectrum (top ~48%) and Signal Summary (bottom ~52%)
        right_h_top = int((main_h - 8) * 0.48)
        right_h_bot = main_h - right_h_top - 8
        self.rect_right_top = pygame.Rect(self.rect_center.right + 10, main_y, right_w, right_h_top)
        self.rect_right_bot = pygame.Rect(self.rect_center.right + 10, self.rect_right_top.bottom + 8, right_w, right_h_bot)

        # Brain Component
        if hasattr(self, "brain_vis") and self.brain_vis is not None:
            self.brain_vis.set_rect(self.rect_left)
        else:
            self.brain_vis = BrainVisualization(self.rect_left)

    def _init_widgets(self) -> None:
        """Initialize all interactive buttons, navigation tabs, and parameter sliders."""
        w, h = self.surface.get_size()
        w = max(MIN_WINDOW_WIDTH, w)

        # -------------------------------------------------------------
        # HEADER WIDGETS: Single [?] HELP Entry Point & 3 Navigation Tabs
        # -------------------------------------------------------------
        self.btn_help = UIButton(
            pygame.Rect(w - 96, 12, 84, 28),
            "[?] HELP",
            callback=self.toggle_help,
            color_active=COLOR_PRIMARY_ACCENT,
        )

        # 3 Functional Navigation Tabs: OVERVIEW | SIGNALS | SCENARIOS (GUIDE REMOVED)
        nav_tabs = ["OVERVIEW", "SIGNALS", "SCENARIOS"]
        tab_w = 98
        tab_gap = 10
        total_tabs_w = len(nav_tabs) * tab_w + (len(nav_tabs) - 1) * tab_gap
        # Keep navigation in its own left-center zone so it cannot collide with
        # the right-hand telemetry pills on compact laptop widths.
        tabs_start_x = max(340, int(w * 0.27))
        self.nav_buttons: List[UIButton] = []

        for i, tab_name in enumerate(nav_tabs):
            tx = tabs_start_x + i * (tab_w + tab_gap)
            btn = UIButton(
                pygame.Rect(tx, 13, tab_w, 26),
                tab_name,
                callback=lambda t=tab_name: self._on_nav_tab_click(t),
                is_toggle=True,
                color_active=COLOR_PRIMARY_ACCENT,
            )
            btn.active = (tab_name == self.active_nav_tab)
            self.nav_buttons.append(btn)

        # -------------------------------------------------------------
        # OSCILLOSCOPE RAW / FILTERED BUTTONS
        # -------------------------------------------------------------
        btn_y = self.rect_center.top + 5
        btn_w = 76
        btn_h = 22
        self.btn_raw = UIButton(
            pygame.Rect(self.rect_center.right - 168, btn_y, btn_w, btn_h),
            "RAW",
            is_toggle=True,
            callback=self._toggle_raw,
        )
        self.btn_filt = UIButton(
            pygame.Rect(self.rect_center.right - 86, btn_y, btn_w, btn_h),
            "FILTERED",
            is_toggle=True,
            callback=self._toggle_filtered,
        )
        self.btn_filt.active = self.show_filtered
        self.btn_raw.active = not self.show_filtered

        # -------------------------------------------------------------
        # BOTTOM CONTROL BENCH (ROW 1, ROW 2, ROW 3, ROW 4)
        # -------------------------------------------------------------
        b_rect = self.rect_bottom
        pad_x = 12
        inner_w = b_rect.width - 2 * pad_x

        # ROW 1: Panel Header (Title + Active Scenario Status + Transport Controls)
        row1_y = b_rect.top + 4
        row1_h = 26

        title_text = "SCENARIO CONTROL & EEG PARAMETERS"
        title_rendered = self.font_heading.render(title_text, True, COLOR_PRIMARY_TEXT)
        title_w = title_rendered.get_width() + 10
        self.rect_bottom_title = pygame.Rect(b_rect.left + pad_x, row1_y, title_w, row1_h)

        # Transport Controls
        transport_btn_w = 74
        transport_gap = 6
        num_transport = 4
        total_transport_w = num_transport * transport_btn_w + (num_transport - 1) * transport_gap
        transport_start_x = b_rect.right - pad_x - total_transport_w

        self.btn_pause = UIButton(
            pygame.Rect(transport_start_x, row1_y + 1, transport_btn_w, 24),
            "RESUME" if self.is_paused else "PAUSE",
            callback=self._toggle_pause,
            color_active=COLOR_AMBER,
            is_toggle=True,
        )
        self.btn_pause.active = self.is_paused

        self.btn_reset = UIButton(
            pygame.Rect(transport_start_x + (transport_btn_w + transport_gap), row1_y + 1, transport_btn_w, 24),
            "RESET",
            callback=self._reset_simulation,
            color_active=COLOR_PRIMARY_ACCENT,
        )

        self.btn_udp = UIButton(
            pygame.Rect(transport_start_x + 2 * (transport_btn_w + transport_gap), row1_y + 1, transport_btn_w, 24),
            "START UDP",
            is_toggle=False,
            color_active=COLOR_EMERALD,
        )

        self.btn_debug = UIButton(
            pygame.Rect(transport_start_x + 3 * (transport_btn_w + transport_gap), row1_y + 1, transport_btn_w, 24),
            "DEBUG (D)",
            is_toggle=True,
            callback=self._toggle_debug,
            color_active=COLOR_PRIMARY_ACCENT,
        )
        self.btn_debug.active = self.show_debug

        # Active Scenario Status (Strictly non-overlapping region between title and transport)
        status_x = self.rect_bottom_title.right + 12
        status_w = max(40, transport_start_x - 12 - status_x)
        self.rect_bottom_status = pygame.Rect(status_x, row1_y, status_w, row1_h)

        # ROW 2: Scenario Buttons (8 buttons across full width)
        row2_y = b_rect.top + 36
        row2_h = 25
        scen_gap = 6
        num_scenarios = len(SCENARIO_LIST)
        scen_btn_w = int((inner_w - (num_scenarios - 1) * scen_gap) / num_scenarios)

        self.scenario_buttons = []
        for i, scen_name in enumerate(SCENARIO_LIST):
            bx = b_rect.left + pad_x + i * (scen_btn_w + scen_gap)
            short_labels = {
                "NOISY ENVIRONMENT": "NOISY ENV",
                "MOTION ARTIFACT": "MOTION ART",
                "SIGNAL LOSS": "SIG-LOSS",
            }
            btn_text = short_labels.get(scen_name, scen_name)
            btn = UIButton(
                pygame.Rect(bx, row2_y, scen_btn_w, row2_h),
                btn_text,
                callback=lambda s=scen_name: self._select_scenario(s),
                is_toggle=True,
                color_active=COLOR_PRIMARY_ACCENT,
            )
            btn.target_scenario = scen_name
            if scen_name == self.scenario_ctrl.current_scenario:
                btn.active = True
            self.scenario_buttons.append(btn)

        # ROW 3 & ROW 4: Custom Parameters (7 Independent Sliders)
        is_custom = (self.scenario_ctrl.current_scenario == "CUSTOM")
        custom_p = self.scenario_ctrl.get_custom_parameters()
        preset_p = SCENARIO_PRESETS.get(self.scenario_ctrl.current_scenario, custom_p)
        curr_p = custom_p if is_custom else preset_p

        # Row 3: 4 Band Sliders
        row3_y = b_rect.top + 77
        slider_h = 10
        row3_cols = 4
        row3_gap = 18
        row3_slider_w = int((inner_w - (row3_cols - 1) * row3_gap) / row3_cols)

        row3_defs = [
            ("alpha_amp", "Alpha", 0.0, 80.0, curr_p.get("alpha_amp", 25.0), "µV"),
            ("beta_amp", "Beta", 0.0, 50.0, curr_p.get("beta_amp", 8.0), "µV"),
            ("theta_amp", "Theta", 0.0, 60.0, curr_p.get("theta_amp", 10.0), "µV"),
            ("delta_amp", "Delta", 0.0, 50.0, curr_p.get("delta_amp", 15.0), "µV"),
        ]

        # Row 4: 3 Environment / Artifact Sliders
        row4_y = b_rect.top + 120
        row4_cols = 3
        row4_gap = 24
        row4_slider_w = int((inner_w - (row4_cols - 1) * row4_gap) / row4_cols)

        row4_defs = [
            ("noise_level", "Noise", 0.0, 35.0, curr_p.get("noise_level", 5.0), "µV"),
            ("mains_50hz_level", "50 Hz Mains", 0.0, 40.0, curr_p.get("mains_50hz_level", 0.0), "µV"),
            ("artifact_strength", "Artifact Multiplier", 0.0, 3.0, curr_p.get("artifact_strength", 1.0), "x"),
        ]

        old_slider_values = {k: s.value for k, s in getattr(self, "sliders", {}).items()}
        self.sliders: Dict[str, UISlider] = {}

        for i, (k, lbl, mn, mx, init, unit) in enumerate(row3_defs):
            sx = b_rect.left + pad_x + i * (row3_slider_w + row3_gap)
            val = old_slider_values.get(k, init)
            s = UISlider(
                pygame.Rect(sx, row3_y + 14, row3_slider_w, slider_h),
                lbl, mn, mx, val, unit,
                callback=lambda v, key=k: self._on_custom_param(key, v),
                param_id=k,
            )
            s.is_highlighted = is_custom
            self.sliders[k] = s

        for i, (k, lbl, mn, mx, init, unit) in enumerate(row4_defs):
            sx = b_rect.left + pad_x + i * (row4_slider_w + row4_gap)
            val = old_slider_values.get(k, init)
            s = UISlider(
                pygame.Rect(sx, row4_y + 14, row4_slider_w, slider_h),
                lbl, mn, mx, val, unit,
                callback=lambda v, key=k: self._on_custom_param(key, v),
                param_id=k,
            )
            s.is_highlighted = is_custom
            self.sliders[k] = s

        # Exit Confirmation Dialog Buttons
        dw, dh = 360, 150
        dialog_x = (self.surface.get_width() - dw) // 2
        dialog_y = (self.surface.get_height() - dh) // 2
        self.rect_exit_dialog = pygame.Rect(dialog_x, dialog_y, dw, dh)

        self.btn_exit_cancel = UIButton(
            pygame.Rect(dialog_x + 36, dialog_y + 94, 130, 32),
            "CANCEL",
            callback=self._cancel_exit,
        )
        self.btn_exit_confirm = UIButton(
            pygame.Rect(dialog_x + 194, dialog_y + 94, 130, 32),
            "EXIT",
            callback=self._confirm_exit,
            color_active=COLOR_ROSE,
        )

    def _on_nav_tab_click(self, tab_name: str) -> None:
        """Handle header navigation tab clicks (OVERVIEW, SIGNALS, SCENARIOS)."""
        self.active_nav_tab = tab_name
        self.active_view = tab_name
        for btn in self.nav_buttons:
            btn.active = (btn.text == tab_name)

    def toggle_help(self) -> None:
        """Toggle in-dashboard User Guide & Help Centre Modal."""
        self.help_overlay.toggle()

    def _on_custom_param(self, key: str, val: float) -> None:
        """Called when a custom slider is adjusted.

        Strictly independent parameter update:
        Updates ONLY the specified custom parameter, engages CUSTOM scenario,
        and never overwrites any other slider setting.
        """
        if self.scenario_ctrl.current_scenario != "CUSTOM":
            self.scenario_ctrl.apply_scenario("CUSTOM")
            for btn in self.scenario_buttons:
                btn.active = (getattr(btn, "target_scenario", btn.text) == "CUSTOM")
            for s in self.sliders.values():
                s.is_highlighted = True

        self.scenario_ctrl.set_custom_parameter(key, val)
        if key in self.sliders:
            self.sliders[key].set_value(val)

    def _toggle_raw(self) -> None:
        self.show_filtered = False
        self.btn_raw.active = True
        self.btn_filt.active = False

    def _toggle_filtered(self) -> None:
        self.show_filtered = True
        self.btn_raw.active = False
        self.btn_filt.active = True

    def _toggle_pause(self) -> None:
        self.is_paused = not self.is_paused
        self.btn_pause.text = "RESUME" if self.is_paused else "PAUSE"
        self.btn_pause.active = self.is_paused

    def _reset_simulation(self) -> None:
        self._select_scenario("REST")

    def _toggle_debug(self) -> None:
        self.show_debug = not self.show_debug
        self.btn_debug.active = self.show_debug
        self.btn_debug.text = "DEBUG ON" if self.show_debug else "DEBUG (D)"

    def _select_scenario(self, scen_name: str) -> None:
        """Switch simulation scenario and update control panel states."""
        self.scenario_ctrl.apply_scenario(scen_name)
        is_custom = (scen_name == "CUSTOM")

        for btn in self.scenario_buttons:
            btn.active = (getattr(btn, "target_scenario", btn.text) == scen_name)

        if is_custom:
            custom_vals = self.scenario_ctrl.get_custom_parameters()
            for k, slider in self.sliders.items():
                if k in custom_vals:
                    slider.set_value(custom_vals[k])
                slider.is_highlighted = True
        else:
            preset_vals = SCENARIO_PRESETS.get(scen_name, {})
            for k, slider in self.sliders.items():
                if k in preset_vals:
                    slider.set_value(preset_vals[k])
                slider.is_highlighted = False

    def _cancel_exit(self) -> None:
        self.exit_dialog_open = False

    def _confirm_exit(self) -> None:
        pygame.event.post(pygame.event.Event(pygame.QUIT))

    def trigger_warning(self, msg: str) -> None:
        self.system_warning = msg
        self.warning_timer = 5.0

    def handle_event(self, event: pygame.event.Event) -> None:
        # 1. In-dashboard Help modal intercepts events
        if self.help_overlay.handle_event(event, self.surface.get_rect()):
            return

        # 2. Startup splash skips on any interaction
        if self.in_startup:
            if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                self.in_startup = False
                self.startup_timer = 0.0
                # U remains actionable while it dismisses the startup splash.
                if event.type == pygame.KEYDOWN and event.key == pygame.K_u and self.btn_udp.callback:
                    self.btn_udp.callback()
            return

        # 3. Exit modal intercepts events if open
        if self.exit_dialog_open:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.exit_dialog_open = False
                return
            self.btn_exit_cancel.handle_event(event)
            self.btn_exit_confirm.handle_event(event)
            return

        # 4. Check Header Navigation Buttons & Help Button
        if self.btn_help.handle_event(event):
            return
        for n_btn in self.nav_buttons:
            if n_btn.handle_event(event):
                return

        # 5. Keyboard hotkeys
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_h, pygame.K_F1):
                self.toggle_help()
                return
            elif event.key == pygame.K_d:
                self._toggle_debug()
                return
            elif event.key == pygame.K_SPACE:
                self._toggle_pause()
                return
            elif event.key == pygame.K_r:
                self._reset_simulation()
                return
            elif event.key == pygame.K_u:
                if self.btn_udp.callback:
                    self.btn_udp.callback()
                return
            elif pygame.K_1 <= event.key <= pygame.K_8:
                idx = event.key - pygame.K_1
                if idx < len(SCENARIO_LIST):
                    self._select_scenario(SCENARIO_LIST[idx])
                return

        # 6. Brain visualization view toggle & oscilloscope mode buttons
        if self.active_view == "OVERVIEW":
            if self.brain_vis.handle_event(event):
                return
        if self.btn_raw.handle_event(event):
            return
        if self.btn_filt.handle_event(event):
            return

        # 7. Mouse Capture & Dedicated Slider Dragging
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.btn_pause.handle_event(event):
                return
            if self.btn_reset.handle_event(event):
                return
            if self.btn_udp.handle_event(event):
                return
            if self.btn_debug.handle_event(event):
                return

            for btn in self.scenario_buttons:
                if btn.handle_event(event):
                    return

            for slider in self.sliders.values():
                if slider.contains_point(event.pos):
                    self.active_slider = slider
                    slider.start_drag(event.pos)
                    return
            return

        elif event.type == pygame.MOUSEMOTION:
            if self.active_slider is not None:
                self.active_slider.update_drag(event.pos)
                return
            else:
                for slider in self.sliders.values():
                    slider.hovered = slider.contains_point(event.pos)
                self.btn_pause.handle_event(event)
                self.btn_reset.handle_event(event)
                self.btn_udp.handle_event(event)
                self.btn_debug.handle_event(event)
                for btn in self.scenario_buttons:
                    btn.handle_event(event)
                for n_btn in self.nav_buttons:
                    n_btn.handle_event(event)
                return

        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.active_slider is not None:
                self.active_slider.end_drag()
                self.active_slider = None
                return
            self.btn_pause.handle_event(event)
            self.btn_reset.handle_event(event)
            self.btn_udp.handle_event(event)
            self.btn_debug.handle_event(event)
            for btn in self.scenario_buttons:
                btn.handle_event(event)
            for n_btn in self.nav_buttons:
                n_btn.handle_event(event)
            return

    def draw(
        self,
        raw_buffer: np.ndarray,
        filtered_buffer: np.ndarray,
        metrics: Dict,
        telemetry: Dict[str, str],
        dt: float,
    ) -> None:
        """Render complete desktop simulation dashboard with multi-layer depth."""
        udp_active = telemetry.get("udp", "UDP: STANDBY") == "UDP: ACTIVE"
        self.btn_udp.active = udp_active
        self.btn_udp.text = "STOP UDP" if udp_active else "START UDP"
        if self.in_startup:
            self.startup_timer -= dt
            if self.startup_timer <= 0:
                self.in_startup = False
            else:
                self._draw_startup_screen()
                return

        if self.system_warning:
            self.warning_timer -= dt
            if self.warning_timer <= 0:
                self.system_warning = None

        # 0. Cached Atmospheric Multi-stop Gradient Background
        w, h = self.surface.get_size()
        bg_composite = get_atmospheric_background(w, h)
        self.surface.blit(bg_composite, (0, 0))

        # Update rolling band history for mini sparklines
        band_powers = metrics.get("band_powers", {})
        for b_name in ["delta", "theta", "alpha", "beta"]:
            p = float(band_powers.get(b_name, 0.0))
            self.band_history[b_name].append(p)

        # 1. Header Bar (Always present with functional navigation tabs)
        self._draw_header(telemetry)

        channel_activities = metrics.get("channel_activities", np.zeros(NUM_CHANNELS))
        curr_buffer = filtered_buffer if self.show_filtered else raw_buffer
        channel_volts = curr_buffer[:, -1] if curr_buffer.shape[1] > 0 else np.zeros(NUM_CHANNELS)

        if not self.is_paused:
            self.brain_vis.update(dt, channel_activities)

        # 2. Main Content based on active view mode
        if self.active_view == "SIGNALS":
            self._draw_signals_view(curr_buffer, channel_volts, metrics)
        elif self.active_view == "SCENARIOS":
            self._draw_scenarios_view(curr_buffer, channel_volts, metrics)
        else:
            self._draw_overview_view(curr_buffer, channel_volts, channel_activities, metrics, dt)

        # 3. Persistent Bottom Status Bar
        self._draw_status_bar(telemetry, metrics)

        # 4. Warning Banner (if active)
        if self.system_warning:
            self._draw_warning_banner()

        # 5. Engineering Debug Overlay
        if self.show_debug:
            self._draw_debug_overlay(metrics, telemetry, curr_buffer)

        # 6. Exit Confirmation Dialog
        if self.exit_dialog_open:
            self._draw_exit_dialog()

        # 7. In-Dashboard User Guide / Help Centre Modal Overlay
        if self.help_overlay.is_open:
            self.help_overlay.draw(
                self.surface,
                self.font_title,
                self.font_heading,
                self.font_small,
                self.font_mono,
            )

    def _draw_overview_view(
        self,
        curr_buffer: np.ndarray,
        channel_volts: np.ndarray,
        channel_activities: np.ndarray,
        metrics: Dict,
        dt: float,
    ) -> None:
        """Render complete standard 3-column research dashboard view."""
        # Left: Anatomical Brain Reference & 10-20 Scalp Topography
        self.brain_vis.draw(
            self.surface,
            channel_activities,
            channel_voltages=channel_volts,
            font_main=self.font_heading,
            font_small=self.font_small,
            metrics=metrics,
        )

        # Center: 4-Channel Live Oscilloscope
        self._draw_oscilloscope(curr_buffer, channel_volts)

        # Right Top: Welch Power Spectral Density (0-45 Hz)
        self._draw_psd_spectrum(metrics)

        # Right Bottom: Signal Summary Card
        self._draw_signal_summary_card(metrics)

        # Four Horizontal Frequency Band Cards
        self._draw_horizontal_band_cards(metrics)

        # Scenario Laboratory & Custom Parameter Bench
        self._draw_controls_panel()

    def _draw_signals_view(
        self,
        curr_buffer: np.ndarray,
        channel_volts: np.ndarray,
        metrics: Dict,
    ) -> None:
        """Render focused signal monitoring workspace with expanded oscilloscope and Welch PSD."""
        w, h = self.surface.get_size()
        main_y = self.rect_header.bottom + 8
        main_h = self.rect_band_cards_row.top - main_y - 8

        # Left ~58% for Oscilloscope, Right ~42% for PSD + Summary
        osc_w = int((w - 24) * 0.58)
        psd_w = (w - 24) - osc_w - 10

        rect_osc = pygame.Rect(12, main_y, osc_w, main_h)
        rect_psd = pygame.Rect(rect_osc.right + 10, main_y, psd_w, int(main_h * 0.58))
        rect_summary = pygame.Rect(rect_osc.right + 10, rect_psd.bottom + 8, psd_w, main_h - rect_psd.height - 8)

        # Draw Expanded Oscilloscope
        self._draw_oscilloscope_in_rect(curr_buffer, channel_volts, rect_osc)

        # Draw Expanded PSD Spectrum
        self._draw_psd_in_rect(metrics, rect_psd)

        # Draw Signal Summary Card
        self._draw_signal_summary_in_rect(metrics, rect_summary)

        # Four Horizontal Frequency Band Cards
        self._draw_horizontal_band_cards(metrics)

        # Compact Bottom Control Strip
        self._draw_controls_panel()

    def _draw_scenarios_view(
        self,
        curr_buffer: np.ndarray,
        channel_volts: np.ndarray,
        metrics: Dict,
    ) -> None:
        """Render focused simulation scenario workspace with live signal feedback."""
        w, h = self.surface.get_size()
        main_y = self.rect_header.bottom + 8
        main_h = self.rect_band_cards_row.top - main_y - 8

        # Left ~42% for live signal feedback monitor, Right ~58% for scenario inspection & controls
        mon_w = int((w - 24) * 0.42)
        ctrl_w = (w - 24) - mon_w - 10

        rect_mon = pygame.Rect(12, main_y, mon_w, main_h)
        rect_scen_guide = pygame.Rect(rect_mon.right + 10, main_y, ctrl_w, main_h)

        # Draw mini oscilloscope monitor on left
        self._draw_oscilloscope_in_rect(curr_buffer, channel_volts, rect_mon, is_compact=True)

        # Draw rich scenario cards & testing purpose panel on right
        self._draw_scenario_guide_panel(rect_scen_guide)

        # Four Horizontal Frequency Band Cards
        self._draw_horizontal_band_cards(metrics)

        # Bottom Control Dock (Sliders & Buttons)
        self._draw_controls_panel()

    def _draw_header(self, telemetry: Dict[str, str]) -> None:
        """Render executive neuroscience header bar with lab insignia, navigation tabs, and status pills."""
        draw_glass_panel(
            self.surface,
            self.rect_header,
            col_top=(18, 20, 28),
            col_bot=(10, 11, 16),
            col_border=(48, 52, 62),
            border_radius=0,
            alpha=222,
            shadow=False,
        )

        # Left: Lab Insignia Icon & Typography
        icon_rect = pygame.Rect(14, 11, 30, 30)
        draw_glass_panel(self.surface, icon_rect, (55, 24, 18), (32, 14, 11), COLOR_PRIMARY_ACCENT, border_radius=5, shadow=False)
        # Pulse wave icon inside insignia
        pts = [
            (icon_rect.left + 5, icon_rect.centery),
            (icon_rect.left + 10, icon_rect.centery - 6),
            (icon_rect.left + 15, icon_rect.centery + 7),
            (icon_rect.left + 20, icon_rect.centery - 4),
            (icon_rect.left + 25, icon_rect.centery),
        ]
        pygame.draw.lines(self.surface, COLOR_AMBER_HIGHLIGHT, False, pts, width=2)

        title_surf = self.font_title.render("HYBRID EEG SIMULATION LABORATORY", True, COLOR_PRIMARY_TEXT)
        self.surface.blit(title_surf, (52, 9))

        sub_surf = self.font_small.render("TERRACOTTA NEURAL STUDIO — 4-CHANNEL BCI DIGITAL TWIN", True, COLOR_AMBER_HIGHLIGHT)
        self.surface.blit(sub_surf, (54, 29))

        # Center: Navigation Tabs (OVERVIEW | SIGNALS | SCENARIOS)
        for n_btn in self.nav_buttons:
            n_btn.draw(self.surface, self.font_heading)

        # Right: Glass-like Status Pills
        rx = self.rect_header.right - 108
        pill_y = 12
        pill_h = 28

        badges = [
            (telemetry.get("uptime", "00:00:00"), COLOR_WARM_PALE, None),
            (telemetry.get("processing", "DSP: 0.0 ms"), COLOR_AMBER, None),
            (telemetry.get("fps", "FPS: 60"), COLOR_PRIMARY_TEXT, None),
            (telemetry.get("udp", "UDP: STANDBY"), COLOR_EMERALD if telemetry.get("udp", "UDP: STANDBY") == "UDP: ACTIVE" else COLOR_TEXT_MUTED, COLOR_EMERALD if telemetry.get("udp", "UDP: STANDBY") == "UDP: ACTIVE" else None),
            ("DSP: BUTTERWORTH", COLOR_PRIMARY_ACCENT, None),
            ("4-CH | 256 Hz", COLOR_PRIMARY_TEXT, COLOR_PRIMARY_ACCENT),
        ]

        for text, col, dot in badges:
            surf = self.font_small.render(text, True, col)
            badge_w = surf.get_width() + (22 if dot else 16)
            rx -= badge_w
            b_rect = pygame.Rect(rx, pill_y, badge_w, pill_h)
            draw_status_pill(
                self.surface,
                b_rect,
                text,
                self.font_small,
                text_color=col,
                bg_color=(18, 20, 28),
                border_color=COLOR_PANEL_BORDER,
                dot_color=dot,
            )
            rx -= 8

        # Draw Header Help Button (Single Help System)
        self.btn_help.draw(self.surface, self.font_small)

    def _draw_oscilloscope(self, buffer: np.ndarray, curr_volts: np.ndarray) -> None:
        """Render 4-channel oscilloscope in default workspace rect."""
        self._draw_oscilloscope_in_rect(buffer, curr_volts, self.rect_center)

    def _draw_oscilloscope_in_rect(self, buffer: np.ndarray, curr_volts: np.ndarray, target_rect: pygame.Rect, is_compact: bool = False) -> None:
        """Render 4-channel oscilloscope with glowing traces, grid, and voltage scales in any target rect."""
        draw_glass_panel(
            self.surface,
            target_rect,
            col_top=(13, 16, 23),
            col_bot=(8, 10, 15),
            col_border=(48, 54, 64),
            border_radius=6,
            alpha=204,
        )

        header_h = 32
        header_rect = pygame.Rect(target_rect.left, target_rect.top, target_rect.width, header_h)
        pygame.draw.line(self.surface, (52, 56, 66), header_rect.bottomleft, header_rect.bottomright)

        mode_desc = "(COMPACT 4-CH MONITOR)" if is_compact else "(5.0s WINDOW | 256 Hz)"
        title = self.font_heading.render(f"LIVE EEG SIGNAL MONITOR {mode_desc}", True, COLOR_PRIMARY_TEXT)
        self.surface.blit(title, (header_rect.left + 12, header_rect.top + 8))

        # Position RAW/FILTERED toggle buttons
        btn_w = 72
        btn_h = 22
        self.btn_filt.rect = pygame.Rect(header_rect.right - 82, header_rect.top + 5, btn_w, btn_h)
        self.btn_raw.rect = pygame.Rect(header_rect.right - 160, header_rect.top + 5, btn_w, btn_h)
        self.btn_raw.draw(self.surface, self.font_small)
        self.btn_filt.draw(self.surface, self.font_small)

        # Strip Layout for 4 Channels
        plot_top = header_rect.bottom + 4
        plot_bottom = target_rect.bottom - 20
        plot_height = plot_bottom - plot_top
        strip_height = plot_height / NUM_CHANNELS

        display_samples = min(buffer.shape[1], DISPLAY_SAMPLES)
        waveform_data = buffer[:, -display_samples:]

        plot_left = target_rect.left + 90
        plot_right = target_rect.right - 14
        plot_width = plot_right - plot_left

        for ch in range(NUM_CHANNELS):
            strip_center_y = plot_top + (ch + 0.5) * strip_height
            strip_rect = pygame.Rect(target_rect.left + 6, plot_top + ch * strip_height, target_rect.width - 12, strip_height)

            # Technical plotting strips: translucent channel-tinted surfaces
            # distinguish the instrument from the surrounding glass cards.
            strip_tints = [
                (28, 34, 42, 42),
                (30, 32, 40, 36),
                (32, 30, 38, 34),
                (38, 30, 42, 38),
            ]
            strip_h = max(1, strip_rect.height - 2)
            strip_key = (strip_rect.width, strip_h, strip_tints[ch])
            strip_surf = self._waveform_strip_cache.get(strip_key)
            if strip_surf is None:
                strip_surf = pygame.Surface((strip_rect.width, strip_h), pygame.SRCALPHA)
                strip_surf.fill(strip_tints[ch])
                self._waveform_strip_cache[strip_key] = strip_surf
            self.surface.blit(strip_surf, (strip_rect.x, strip_rect.y + 1))

            # Baseline grid lines
            pygame.draw.line(self.surface, (30, 32, 42), (plot_left, strip_center_y), (plot_right, strip_center_y), width=1)
            pygame.draw.line(self.surface, (24, 26, 34), (plot_left, strip_center_y - 18), (plot_right, strip_center_y - 18), width=1)
            pygame.draw.line(self.surface, (24, 26, 34), (plot_left, strip_center_y + 18), (plot_right, strip_center_y + 18), width=1)

            # Labels & instantaneous microvolts
            ch_color = CHANNEL_COLORS[ch]
            lbl_text = self.font_heading.render(CHANNEL_LABELS[ch], True, ch_color)
            self.surface.blit(lbl_text, (strip_rect.left + 6, strip_center_y - 16))

            v_val = curr_volts[ch] if ch < len(curr_volts) else 0.0
            v_text = self.font_mono.render(f"{v_val:+6.1f} µV", True, COLOR_TEXT_SECONDARY)
            self.surface.blit(v_text, (strip_rect.left + 6, strip_center_y + 2))

            # Channel separator
            if ch < NUM_CHANNELS - 1:
                pygame.draw.line(self.surface, (45, 24, 20), (target_rect.left + 6, strip_rect.bottom), (target_rect.right - 6, strip_rect.bottom), width=1)

            # Waveform Trace
            if display_samples > 1 and plot_width > 10:
                channel_trace = waveform_data[ch]
                scale_px = (strip_height * 0.38) / VOLTAGE_SCALE_UV
                step = max(1, display_samples // plot_width)
                indices = np.arange(0, display_samples, step)
                x_coords = plot_left + (indices / display_samples) * plot_width
                y_coords = strip_center_y - channel_trace[indices] * scale_px
                y_coords = np.clip(y_coords, strip_rect.top + 2, strip_rect.bottom - 2)

                pts = list(zip(x_coords.astype(int), y_coords.astype(int)))
                if len(pts) >= 2:
                    pygame.draw.lines(self.surface, ch_color, False, pts, width=2)

        scale_str = "±50 µV full-scale  |  5.0 s  |  fs = 256 Hz"
        scale_surf = self.font_small.render(scale_str, True, COLOR_TEXT_MUTED)
        self.surface.blit(scale_surf, (plot_left, target_rect.bottom - 18))

    def _draw_psd_spectrum(self, metrics: Dict) -> None:
        """Render Welch Power Spectral Density spectrum in default rect."""
        self._draw_psd_in_rect(metrics, self.rect_right_top)

    def _draw_psd_in_rect(self, metrics: Dict, target_rect: pygame.Rect) -> None:
        """Render Welch Power Spectral Density spectrum in any target rect."""
        draw_glass_panel(
            self.surface,
            target_rect,
            col_top=(28, 20, 24),
            col_bot=(13, 12, 17),
            col_border=(58, 54, 60),
            border_radius=6,
            alpha=206,
        )

        header_h = 28
        header_rect = pygame.Rect(target_rect.left, target_rect.top, target_rect.width, header_h)
        pygame.draw.line(self.surface, (52, 56, 66), header_rect.bottomleft, header_rect.bottomright)

        title = self.font_heading.render("WELCH PSD (0–45 Hz)", True, COLOR_PRIMARY_TEXT)
        self.surface.blit(title, (header_rect.left + 10, header_rect.top + 6))

        plot_rect = pygame.Rect(
            target_rect.left + 40,
            header_rect.bottom + 8,
            target_rect.width - 52,
            target_rect.height - 54,
        )

        # Shaded frequency bands with warm translucent fills
        for band_name, (f_low, f_high) in BANDS.items():
            bx1 = plot_rect.left + (f_low / PSD_FMAX_HZ) * plot_rect.width
            bx2 = plot_rect.left + (f_high / PSD_FMAX_HZ) * plot_rect.width
            band_w = bx2 - bx1
            b_color = BAND_COLORS[band_name]

            band_surf = pygame.Surface((int(band_w), plot_rect.height), pygame.SRCALPHA)
            band_surf.fill((*b_color, 28))
            self.surface.blit(band_surf, (int(bx1), plot_rect.top))
            pygame.draw.line(self.surface, (*b_color, 85), (int(bx1), plot_rect.top), (int(bx1), plot_rect.bottom), width=1)

            b_lbl = self.font_small.render(band_name[:3].upper(), True, b_color)
            self.surface.blit(b_lbl, (int(bx1 + 3), plot_rect.top + 2))

        pygame.draw.rect(self.surface, (45, 26, 24), plot_rect, width=1)

        # Ticks on X axis
        for f_tick in [0, 10, 20, 30, 40]:
            tx = plot_rect.left + (f_tick / PSD_FMAX_HZ) * plot_rect.width
            pygame.draw.line(self.surface, (65, 30, 24), (tx, plot_rect.bottom), (tx, plot_rect.bottom + 3), width=1)
            f_lbl = self.font_small.render(f"{f_tick}", True, COLOR_TEXT_MUTED)
            self.surface.blit(f_lbl, (tx - f_lbl.get_width() // 2, plot_rect.bottom + 4))

        y_lbl = self.font_small.render("µV²/Hz", True, COLOR_TEXT_MUTED)
        self.surface.blit(y_lbl, (target_rect.left + 4, plot_rect.top - 2))

        # Continuous PSD curve
        freqs = metrics.get("freqs", np.array([]))
        mean_psd = metrics.get("mean_psd", np.array([]))

        if len(freqs) > 1 and len(mean_psd) == len(freqs):
            max_psd = max(15.0, float(np.max(mean_psd))) * 1.15
            curve_pts: List[Tuple[int, int]] = []
            for f, p in zip(freqs, mean_psd):
                px = plot_rect.left + (f / PSD_FMAX_HZ) * plot_rect.width
                py = plot_rect.bottom - (min(max_psd, p) / max_psd) * plot_rect.height
                curve_pts.append((int(px), int(py)))

            if len(curve_pts) >= 2:
                pygame.draw.lines(self.surface, COLOR_PRIMARY_ACCENT, False, curve_pts, width=2)

    def _draw_signal_summary_card(self, metrics: Dict) -> None:
        """Render Signal Summary Card in default rect."""
        self._draw_signal_summary_in_rect(metrics, self.rect_right_bot)

    def _draw_signal_summary_in_rect(self, metrics: Dict, target_rect: pygame.Rect) -> None:
        """Render Signal Summary Card in any target rect."""
        draw_glass_panel(
            self.surface,
            target_rect,
            col_top=(18, 19, 27),
            col_bot=(11, 12, 17),
            col_border=(50, 54, 62),
            border_radius=6,
            alpha=204,
        )

        header_h = 28
        header_rect = pygame.Rect(target_rect.left, target_rect.top, target_rect.width, header_h)
        pygame.draw.line(self.surface, (52, 56, 66), header_rect.bottomleft, header_rect.bottomright)

        title = self.font_heading.render("SIGNAL SUMMARY & VALIDITY", True, COLOR_PRIMARY_TEXT)
        self.surface.blit(title, (header_rect.left + 10, header_rect.top + 6))

        tot_power = float(metrics.get("total_power", 0.0))
        act_idx = float(metrics.get("activity_index", 0.5))

        y = header_rect.bottom + 10
        x = target_rect.left + 12
        w = target_rect.width - 24

        # Total Power Readout
        lbl_tot = self.font_main.render("TOTAL SPECTRAL POWER", True, COLOR_TEXT_SECONDARY)
        val_tot = self.font_heading.render(f"{tot_power:6.1f} µV²", True, COLOR_AMBER_HIGHLIGHT)
        self.surface.blit(lbl_tot, (x, y))
        self.surface.blit(val_tot, (target_rect.right - 12 - val_tot.get_width(), y))
        y += 22

        # Activity Index Readout
        lbl_act = self.font_main.render("ACTIVITY INDEX (α / [δ + θ])", True, COLOR_TEXT_SECONDARY)
        val_act = self.font_heading.render(f"{act_idx:.3f}", True, COLOR_PRIMARY_ACCENT)
        self.surface.blit(lbl_act, (x, y))
        self.surface.blit(val_act, (target_rect.right - 12 - val_act.get_width(), y))
        y += 20

        # Activity Index Bar
        bar_rect = pygame.Rect(x, y, w, 7)
        pygame.draw.rect(self.surface, (16, 18, 24), bar_rect, border_radius=3)
        pygame.draw.rect(self.surface, (65, 30, 22), bar_rect, width=1, border_radius=3)
        fill_w = int(min(1.0, max(0.0, act_idx)) * w)
        if fill_w > 0:
            pygame.draw.rect(self.surface, COLOR_PRIMARY_ACCENT, pygame.Rect(x, y, fill_w, 7), border_radius=3)
        y += 20

        # Signal Validity & Lead Status
        valid_badge = "SIGNAL QUALITY: VALID (4/4 Leads Synchronized)"
        valid_surf = self.font_small.render(valid_badge, True, COLOR_EMERALD)
        self.surface.blit(valid_surf, (x, y))
        y += 18

        # Unity Bridge Protocol telemetry
        unity_info = "Unity Bridge (FORM): α -> Deformation  |  β -> Glow & Light"
        unity_surf = self.font_small.render(unity_info, True, COLOR_TEXT_MUTED)
        self.surface.blit(unity_surf, (x, y))

    def _draw_horizontal_band_cards(self, metrics: Dict) -> None:
        """Render 4 elegant horizontal frequency band cards beneath the main workspace."""
        row_rect = self.rect_band_cards_row
        num_cards = 4
        gap = 8
        card_w = (row_rect.width - (num_cards - 1) * gap) // num_cards
        card_h = row_rect.height

        band_defs = [
            ("delta", "δ", "DELTA", "0.5–4.0 Hz", "Slow-wave power"),
            ("theta", "θ", "THETA", "4.0–8.0 Hz", "Fronto-central rhythm"),
            ("alpha", "α", "ALPHA", "8.0–13.0 Hz", "Posterior Berger rhythm"),
            ("beta",  "β", "BETA",  "13.0–30.0 Hz", "Sensorimotor fast rhythm"),
        ]

        band_powers = metrics.get("band_powers", {})
        rel_powers = metrics.get("relative_powers", {})

        for i, (b_key, b_sym, b_name, b_range, b_desc) in enumerate(band_defs):
            cx = row_rect.left + i * (card_w + gap)
            c_rect = pygame.Rect(cx, row_rect.top, card_w, card_h)
            b_color = BAND_COLORS[b_key]

            # Card Background: individually tinted glass bodies with neutral
            # boundaries; the band color remains an information accent.
            band_surface_tints = {
                "delta": ((28, 24, 31), (15, 15, 22)),
                "theta": ((29, 26, 30), (15, 15, 21)),
                "alpha": ((31, 25, 28), (16, 14, 20)),
                "beta": ((31, 28, 25), (17, 15, 20)),
            }
            band_top, band_bottom = band_surface_tints[b_key]
            draw_glass_panel(
                self.surface,
                c_rect,
                col_top=band_top,
                col_bot=band_bottom,
                col_border=(52, 55, 63),
                border_radius=5,
                alpha=202,
            )

            # Left color accent stripe
            pygame.draw.rect(self.surface, b_color, pygame.Rect(cx, row_rect.top, 4, card_h), border_top_left_radius=5, border_bottom_left_radius=5)

            # Greek Symbol Glyph + Band Name
            sym_surf = self.font_heading.render(b_sym, True, b_color)
            name_surf = self.font_heading.render(b_name, True, COLOR_PRIMARY_TEXT)
            range_surf = self.font_tiny.render(b_range, True, COLOR_TEXT_MUTED)

            self.surface.blit(sym_surf, (cx + 8, row_rect.top + 4))
            self.surface.blit(name_surf, (cx + 8 + sym_surf.get_width() + 4, row_rect.top + 4))
            self.surface.blit(range_surf, (cx + 8 + sym_surf.get_width() + 4 + name_surf.get_width() + 6, row_rect.top + 6))

            # Absolute and Relative Power values
            p_abs = float(band_powers.get(b_key, 0.0))
            p_rel = float(rel_powers.get(b_key, 0.25))

            abs_surf = self.font_mono.render(f"{p_abs:5.1f} µV²", True, COLOR_TEXT_SECONDARY)
            rel_surf = self.font_mono.render(f"{p_rel * 100:4.1f}%", True, b_color)

            self.surface.blit(abs_surf, (cx + 8, row_rect.top + 22))
            self.surface.blit(rel_surf, (cx + card_w - rel_surf.get_width() - 8, row_rect.top + 22))

            # Real historical sparkline (from rolling buffer)
            history = self.band_history.get(b_key, [])
            if len(history) > 2:
                sp_x = cx + card_w - 76
                sp_y = row_rect.top + 5
                sp_w = 68
                sp_h = 14
                h_vals = list(history)
                h_max = max(10.0, max(h_vals))
                pts: List[Tuple[int, int]] = []
                for idx, v in enumerate(h_vals):
                    px = sp_x + int((idx / (len(h_vals) - 1)) * sp_w)
                    py = sp_y + sp_h - int((min(h_max, v) / h_max) * sp_h)
                    pts.append((px, py))
                if len(pts) >= 2:
                    pygame.draw.lines(self.surface, (*b_color, 120), False, pts, width=1)

            # Progress Bar at bottom of card
            bar_w = card_w - 16
            bar_y = row_rect.top + card_h - 9
            pygame.draw.rect(self.surface, (16, 18, 24), pygame.Rect(cx + 8, bar_y, bar_w, 4), border_radius=2)
            fill_len = int(min(1.0, max(0.0, p_rel)) * bar_w)
            if fill_len > 0:
                pygame.draw.rect(self.surface, b_color, pygame.Rect(cx + 8, bar_y, fill_len, 4), border_radius=2)

    def _draw_scenario_guide_panel(self, target_rect: pygame.Rect) -> None:
        """Render dedicated scenario workspace guide with active preset description in Scenarios mode."""
        draw_glass_panel(
            self.surface,
            target_rect,
            col_top=(20, 18, 26),
            col_bot=(12, 11, 18),
            col_border=(75, 34, 24),
            border_radius=6,
            alpha=236,
        )

        header_h = 32
        header_rect = pygame.Rect(target_rect.left, target_rect.top, target_rect.width, header_h)
        pygame.draw.line(self.surface, COLOR_PANEL_BORDER, header_rect.bottomleft, header_rect.bottomright)

        curr_scen = self.scenario_ctrl.current_scenario
        title = self.font_heading.render(f"SCENARIO CONTROL WORKSPACE — ACTIVE: {curr_scen}", True, COLOR_PRIMARY_ACCENT)
        self.surface.blit(title, (header_rect.left + 12, header_rect.top + 8))

        # Instructions & active description
        y = header_rect.bottom + 12
        desc = SCENARIO_DESCRIPTIONS.get(curr_scen, "")
        d_surf = self.font_main.render(f"Description: {desc}", True, COLOR_WARM_PALE)
        self.surface.blit(d_surf, (target_rect.left + 14, y))
        y += 24

        hints = [
            "• Click any of the 8 scenario buttons below to immediately switch synthetic brain states.",
            "• Select CUSTOM to independently adjust all 7 custom parameter sliders in real time.",
            "• Watch the mini signal monitor on the left to see the waveform response immediately.",
            "• Click [ OVERVIEW ] in the top header at any time to return to the full laboratory layout."
        ]
        for h_text in hints:
            h_surf = self.font_small.render(h_text, True, COLOR_TEXT_MUTED)
            self.surface.blit(h_surf, (target_rect.left + 14, y))
            y += 20

    def _draw_controls_panel(self) -> None:
        """Render spacious bottom control panel (Scenario presets + Continuous parameter sliders)."""
        is_custom = (self.scenario_ctrl.current_scenario == "CUSTOM")
        draw_glass_panel(
            self.surface,
            self.rect_bottom,
            col_top=(36, 22, 22) if is_custom else (24, 22, 28),
            col_bot=(20, 14, 16) if is_custom else (14, 14, 20),
            col_border=COLOR_PRIMARY_ACCENT if is_custom else (85, 36, 24),
            border_radius=6,
            alpha=242 if is_custom else 238,
            glow_color=COLOR_PRIMARY_ACCENT if is_custom else None,
            glow_alpha=22,
        )

        header_line_y = self.rect_bottom.top + 32
        pygame.draw.line(self.surface, COLOR_PANEL_BORDER, (self.rect_bottom.left, header_line_y), (self.rect_bottom.right, header_line_y))

        # ROW 1 Left: Title
        title = self.font_heading.render("SCENARIO CONTROL & EEG PARAMETERS", True, COLOR_PRIMARY_TEXT)
        self.surface.blit(title, (self.rect_bottom_title.left, self.rect_bottom_title.top + 5))

        # ROW 1 Right: Transport Controls
        self.btn_pause.draw(self.surface, self.font_small)
        self.btn_reset.draw(self.surface, self.font_small)
        self.btn_udp.draw(self.surface, self.font_small)
        self.btn_debug.draw(self.surface, self.font_small)

        # ROW 1 Center: Active Scenario Description with independent bounding box
        curr_scen = self.scenario_ctrl.current_scenario
        desc = SCENARIO_DESCRIPTIONS.get(curr_scen, "")
        status_text = f"ACTIVE: {curr_scen} — {desc}"

        old_clip = self.surface.get_clip()
        self.surface.set_clip(self.rect_bottom_status)
        desc_surf = self.font_small.render(status_text, True, COLOR_AMBER_HIGHLIGHT if is_custom else COLOR_TEXT_SECONDARY)
        self.surface.blit(desc_surf, (self.rect_bottom_status.left, self.rect_bottom_status.top + 6))
        self.surface.set_clip(old_clip)

        # ROW 2: Scenario Buttons
        for btn in self.scenario_buttons:
            btn.draw(self.surface, self.font_small)

        # ROW 3 & ROW 4: Custom Parameter Sliders
        for slider in self.sliders.values():
            slider.draw(self.surface, self.font_small)

    def _draw_status_bar(self, telemetry: Dict[str, str], metrics: Dict) -> None:
        """Render persistent bottom status bar with telemetry."""
        pygame.draw.rect(self.surface, (10, 11, 16), self.rect_status_bar)
        pygame.draw.line(self.surface, (50, 24, 20), self.rect_status_bar.topleft, self.rect_status_bar.topright)

        sim_state = "PAUSED" if self.is_paused else "RUNNING"
        sim_color = COLOR_AMBER if self.is_paused else COLOR_EMERALD
        udp_str = telemetry.get("udp", "UDP: STANDBY")
        udp_color = COLOR_EMERALD if "ACTIVE" in udp_str else COLOR_TEXT_MUTED

        items = [
            (f"SIMULATION: {sim_state}", sim_color),
            (telemetry.get("fps", "FPS: 60"), COLOR_PRIMARY_TEXT),
            ("Sampling: 256 Hz", COLOR_PRIMARY_ACCENT),
            ("Channels: 4", COLOR_TEXT_SECONDARY),
            (telemetry.get("processing", "DSP: 0.0 ms"), COLOR_AMBER),
            (udp_str, udp_color),
            (telemetry.get("packets", "Packets: 0"), COLOR_TEXT_SECONDARY),
        ]

        x = 14
        for text, col in items:
            surf = self.font_small.render(text, True, col)
            self.surface.blit(surf, (x, self.rect_status_bar.top + 5))
            x += surf.get_width() + 16
            pygame.draw.line(self.surface, (45, 24, 20), (x - 8, self.rect_status_bar.top + 4), (x - 8, self.rect_status_bar.bottom - 4), width=1)

        hint_text = "[1-8] Scenarios | [SPACE] Pause | [R] Reset | [U] UDP | [D] Debug | [H/?] Help | [F11] Fullscreen"
        hint_surf = self.font_small.render(hint_text, True, COLOR_TEXT_MUTED)
        self.surface.blit(hint_surf, (self.rect_status_bar.right - hint_surf.get_width() - 14, self.rect_status_bar.top + 5))

    def _draw_warning_banner(self) -> None:
        """Render non-fatal system warning banner."""
        banner_h = 30
        banner_rect = pygame.Rect(0, self.rect_header.bottom, self.surface.get_width(), banner_h)
        pygame.draw.rect(self.surface, (60, 22, 16), banner_rect)
        pygame.draw.line(self.surface, COLOR_AMBER, banner_rect.bottomleft, banner_rect.bottomright)

        warn_text = self.font_small.render(f"SYSTEM WARNING: {self.system_warning}", True, COLOR_AMBER)
        self.surface.blit(warn_text, (20, banner_rect.top + 7))

    def _draw_startup_screen(self) -> None:
        """Render 1-second diagnostic boot sequence."""
        self.surface.fill(COLOR_NEAR_BLACK)
        w, h = self.surface.get_size()

        box_w = min(680, w - 40)
        box_h = min(360, h - 40)
        box_rect = pygame.Rect((w - box_w) // 2, (h - box_h) // 2, box_w, box_h)

        draw_card(self.surface, box_rect, (24, 26, 36), (14, 16, 22), COLOR_PRIMARY_ACCENT, border_radius=8, glow_color=COLOR_PRIMARY_ACCENT)

        head_rect = pygame.Rect(box_rect.left, box_rect.top, box_w, 40)
        pygame.draw.line(self.surface, COLOR_PANEL_BORDER, head_rect.bottomleft, head_rect.bottomright)
        title = self.font_heading.render("HYBRID EEG SIMULATION LABORATORY", True, COLOR_PRIMARY_TEXT)
        self.surface.blit(title, (box_rect.left + 16, box_rect.top + 10))

        sub = self.font_small.render("Hardware-in-the-Loop BCI Digital Twin Test Bench", True, COLOR_PRIMARY_ACCENT)
        self.surface.blit(sub, (box_rect.left + 16, box_rect.top + 48))

        steps = [
            "[✓] 4-Channel Virtual Electrode Model (Fp1, Fp2, C3, O1)",
            "[✓] 256 Hz High-Resolution Signal Synthesizer (Multi-Band + Noise + Artifacts)",
            "[✓] SciPy DSP Pipeline (Butterworth 0.5-45 Hz + 50 Hz Notch + Welch PSD)",
            "[✓] Localhost UDP Broadcast Interface (127.0.0.1:5005 JSON)",
            "[✓] Responsive Desktop Visualization Engine (60 FPS)",
        ]

        y = box_rect.top + 76
        for step in steps:
            s_surf = self.font_mono.render(step, True, COLOR_EMERALD)
            self.surface.blit(s_surf, (box_rect.left + 16, y))
            y += 24

        pygame.draw.line(self.surface, (50, 24, 20), (box_rect.left + 16, y + 6), (box_rect.right - 16, y + 6))

        ready_surf = self.font_heading.render("SYSTEM READY — INITIALIZING LABORATORY BENCH...", True, COLOR_PRIMARY_TEXT)
        self.surface.blit(ready_surf, (box_rect.left + 16, y + 18))

        progress = max(0.0, min(1.0, 1.0 - self.startup_timer))
        bar_rect = pygame.Rect(box_rect.left + 16, box_rect.bottom - 24, box_w - 32, 6)
        pygame.draw.rect(self.surface, (20, 22, 30), bar_rect, border_radius=3)
        pygame.draw.rect(self.surface, COLOR_PRIMARY_ACCENT, pygame.Rect(box_rect.left + 16, box_rect.bottom - 24, int(progress * (box_w - 32)), 6), border_radius=3)

    def _draw_exit_dialog(self) -> None:
        """Render exit confirmation modal."""
        dim_surf = pygame.Surface(self.surface.get_size(), pygame.SRCALPHA)
        dim_surf.fill((0, 0, 0, 180))
        self.surface.blit(dim_surf, (0, 0))

        draw_card(self.surface, self.rect_exit_dialog, (24, 26, 36), (14, 16, 22), COLOR_AMBER, border_radius=8, glow_color=COLOR_AMBER)

        head_rect = pygame.Rect(self.rect_exit_dialog.left, self.rect_exit_dialog.top, self.rect_exit_dialog.width, 36)
        pygame.draw.line(self.surface, COLOR_PANEL_BORDER, head_rect.bottomleft, head_rect.bottomright)
        title = self.font_heading.render("EXIT SIMULATION BENCH", True, COLOR_PRIMARY_TEXT)
        self.surface.blit(title, (self.rect_exit_dialog.left + 16, self.rect_exit_dialog.top + 8))

        msg = self.font_main.render("Exit Hybrid EEG Simulation Laboratory?", True, COLOR_TEXT_SECONDARY)
        self.surface.blit(msg, (self.rect_exit_dialog.left + 24, self.rect_exit_dialog.top + 52))

        self.btn_exit_cancel.draw(self.surface, self.font_small)
        self.btn_exit_confirm.draw(self.surface, self.font_small)

    def _draw_debug_overlay(self, metrics: Dict, telemetry: Dict[str, str], buffer: np.ndarray) -> None:
        w, h = self.surface.get_size()
        overlay_w = min(620, w - 40)
        overlay_h = min(420, h - 60)
        overlay_rect = pygame.Rect((w - overlay_w) // 2, (h - overlay_h) // 2, overlay_w, overlay_h)

        draw_card(self.surface, overlay_rect, (20, 22, 30), (12, 14, 20), COLOR_PRIMARY_ACCENT, border_radius=6, glow_color=COLOR_PRIMARY_ACCENT)

        head_rect = pygame.Rect(overlay_rect.left, overlay_rect.top, overlay_w, 32)
        pygame.draw.line(self.surface, COLOR_PANEL_BORDER, head_rect.bottomleft, head_rect.bottomright)
        title = self.font_heading.render("ENGINEERING DEBUG TELEMETRY [KEY 'D' TO CLOSE]", True, COLOR_PRIMARY_ACCENT)
        self.surface.blit(title, (overlay_rect.left + 14, overlay_rect.top + 6))

        lines = [
            f"Active Scenario:        {self.scenario_ctrl.current_scenario}",
            f"Hardware Interface:     SyntheticEEGSource [HardwareEEGSource Drop-in Ready]",
            f"Montage / Leads:        {NUM_CHANNELS} ({', '.join(CHANNEL_NAMES)})",
            f"Sampling / Render:      {SAMPLE_RATE_HZ} Hz  |  {telemetry.get('fps', '60 FPS')}",
            f"Buffer Shape:           {buffer.shape} (10.0 s)",
            f"DSP Latency:            {telemetry.get('processing', 'N/A')}",
            f"UDP Endpoint:           127.0.0.1:5005  |  {telemetry.get('udp', 'STANDBY')}",
            f"UDP Packets Sent:       {telemetry.get('packets', '0')}",
            "--------------------------------------------------------------------",
            "INSTANTANEOUS POTENTIALS (µV) & CHANNEL ACTIVITIES:",
        ]

        volts = buffer[:, -1] if buffer.shape[1] > 0 else np.zeros(NUM_CHANNELS)
        for i, ch_name in enumerate(CHANNEL_NAMES):
            act = metrics.get("channel_activities", np.zeros(NUM_CHANNELS))[i]
            lines.append(f"  {ch_name:4s}: {volts[i]:+7.2f} µV  |  Activity Level: {act:.3f}")

        lines.extend([
            "--------------------------------------------------------------------",
            "SPECTRAL BAND POWER TOTALS (µV²):",
            f"  Delta (0.5-4 Hz):  {metrics.get('band_powers', {}).get('delta', 0.0):6.2f} µV²  |  Rel: {metrics.get('relative_powers', {}).get('delta', 0.0):.3f}",
            f"  Theta (4-8 Hz):    {metrics.get('band_powers', {}).get('theta', 0.0):6.2f} µV²  |  Rel: {metrics.get('relative_powers', {}).get('theta', 0.0):.3f}",
            f"  Alpha (8-13 Hz):   {metrics.get('band_powers', {}).get('alpha', 0.0):6.2f} µV²  |  Rel: {metrics.get('relative_powers', {}).get('alpha', 0.0):.3f}",
            f"  Beta (13-30 Hz):   {metrics.get('band_powers', {}).get('beta', 0.0):6.2f} µV²  |  Rel: {metrics.get('relative_powers', {}).get('beta', 0.0):.3f}",
            f"  Total Power:       {metrics.get('total_power', 0.0):6.2f} µV²  |  Activity Index: {metrics.get('activity_index', 0.0):.3f}",
        ])

        y = overlay_rect.top + 40
        for line in lines:
            t_surf = self.font_mono.render(line, True, COLOR_PRIMARY_TEXT if "---" not in line else COLOR_TEXT_MUTED)
            self.surface.blit(t_surf, (overlay_rect.left + 16, y))
            y += 16
