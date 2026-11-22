"""
Futuristic Dashboard UI Styling Kit & Design System for EMG Laboratory.
Emerald Research Studio Design System.
Provides:
- Cached multi-stop vertical and horizontal linear gradients.
- Cached radial atmospheric glow surfaces.
- Luminous accent lines and glows.
- Rounded gradient cards with subtle borders.
- Styled interactive controls (UIButton, UISlider).
- Modern status pills and progress meters.
- In-dashboard comprehensive User Guide & Scientific Reference Modal (HelpOverlay).
"""

from typing import Callable, Dict, List, Optional, Tuple
import math
import pygame
import numpy as np

# ------------------------------------------------------------------------------
# Emerald Research Studio Palette
# ------------------------------------------------------------------------------
COLOR_BG = (7, 9, 10)              # Near-black canvas
COLOR_BG_SEC = (24, 17, 13)        # Espresso atmospheric secondary
COLOR_PANEL_BG = (16, 20, 20)      # Charcoal glass surface
COLOR_PANEL_ALT = (30, 25, 21)     # Warm charcoal / espresso card
COLOR_PANEL_BORDER = (48, 70, 61)  # Restrained green-grey edge
COLOR_PRIMARY_ACCENT = (41, 168, 122) # Primary emerald accent
COLOR_SECONDARY_ACCENT = (145, 221, 181) # #91DDB5 Secondary mint accent
COLOR_FLEXOR_HIGHLIGHT = (145, 221, 181) # #91DDB5 Flexor trace / glow
COLOR_EXTENSOR_HIGHLIGHT = (218, 241, 165) # #DAF1A5 Extensor trace / glow
COLOR_SUPPORTING_GREEN = (142, 182, 155) # #8EB69B Supporting sage green
COLOR_TEXT_PRIMARY = (231, 247, 212) # #E7F7D4 Primary crisp text
COLOR_TEXT_SECONDARY = (142, 182, 155) # #8EB69B Subtitle / secondary text
COLOR_TEXT_MUTED = (55, 100, 80)   # Dark muted text
COLOR_GRID_LINE = (31, 42, 38)     # Subtle oscilloscope grid
COLOR_GRID_SUBTLE = (17, 24, 23)   # Micro subdivision grid

# Semantic Accents
COLOR_EMERALD = (41, 168, 122)     # Online / Normal
COLOR_AMBER = (245, 158, 11)       # Warning / Caution
COLOR_ROSE = (244, 63, 94)         # Alert / Error / Signal Loss
COLOR_PURPLE = (168, 85, 247)      # Discrete Classifier Accent

# ------------------------------------------------------------------------------
# High-Performance Surface Caches (Zero-allocation during steady-state 60 FPS)
# ------------------------------------------------------------------------------
_GRADIENT_CACHE: Dict[Tuple[int, int, Tuple[int, int, int], Tuple[int, int, int], int], pygame.Surface] = {}
_RADIAL_GLOW_CACHE: Dict[Tuple[int, int, Tuple[int, int, int], int], pygame.Surface] = {}


def get_vertical_gradient(
    width: int,
    height: int,
    top_color: Tuple[int, int, int],
    bottom_color: Tuple[int, int, int],
    border_radius: int = 0,
) -> pygame.Surface:
    """Return a precomputed vertical linear gradient surface with optional corner rounding."""
    width = max(1, width)
    height = max(1, height)
    key = (width, height, top_color, bottom_color, border_radius)
    if key in _GRADIENT_CACHE:
        return _GRADIENT_CACHE[key]

    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    # Generate 1D column and scale
    col_surf = pygame.Surface((1, height), pygame.SRCALPHA)
    r1, g1, b1 = top_color
    r2, g2, b2 = bottom_color
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        col_surf.set_at((0, y), (r, g, b, 255))

    surf.blit(pygame.transform.scale(col_surf, (width, height)), (0, 0))

    if border_radius > 0:
        mask_surf = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.rect(mask_surf, (255, 255, 255, 255), (0, 0, width, height), border_radius=border_radius)
        surf.blit(mask_surf, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)

    _GRADIENT_CACHE[key] = surf
    return surf


def get_radial_glow(
    width: int,
    height: int,
    color: Tuple[int, int, int],
    max_alpha: int = 80,
) -> pygame.Surface:
    """Return a cached atmospheric radial glow surface."""
    width = max(2, width)
    height = max(2, height)
    key = (width, height, color, max_alpha)
    if key in _RADIAL_GLOW_CACHE:
        return _RADIAL_GLOW_CACHE[key]

    glow_surf = pygame.Surface((width, height), pygame.SRCALPHA)
    cx, cy = width / 2.0, height / 2.0
    max_r = max(cx, cy)
    r, g, b = color

    # Build a smooth elliptical field once.  The former concentric-ellipse
    # stack made the glow read as a hard orange/green orb at panel edges.
    xs = np.arange(width, dtype=np.float32)[:, None]
    ys = np.arange(height, dtype=np.float32)[None, :]
    nx = (xs - cx) / max(1.0, cx)
    ny = (ys - cy) / max(1.0, cy)
    distance = np.sqrt(nx * nx + ny * ny)
    alpha = np.clip(1.0 - distance, 0.0, 1.0) ** 2.6
    alpha = (alpha * float(max_alpha)).astype(np.uint8)
    rgba = np.empty((width, height, 4), dtype=np.uint8)
    rgba[:, :, 0] = r
    rgba[:, :, 1] = g
    rgba[:, :, 2] = b
    rgba[:, :, 3] = alpha
    glow_surf = pygame.image.frombuffer(rgba.tobytes(), (width, height), "RGBA").convert_alpha()

    _RADIAL_GLOW_CACHE[key] = glow_surf
    return glow_surf


_CARD_SURFACE_CACHE = {}
_SPECULAR_CACHE = {}


def draw_card(
    surface: pygame.Surface,
    rect: pygame.Rect,
    col_top: Tuple[int, int, int] = COLOR_PANEL_BG,
    col_bot: Tuple[int, int, int] = (8, 32, 28),
    col_border: Tuple[int, int, int] = COLOR_PANEL_BORDER,
    border_radius: int = 6,
    glow_color: Optional[Tuple[int, int, int]] = None,
    surface_alpha: int = 218,
) -> None:
    """Render a card with subtle vertical gradient, fine border, and optional soft glow."""
    if rect.width <= 0 or rect.height <= 0:
        return

    # Soft luminous background glow if active
    if glow_color is not None:
        glow = get_radial_glow(rect.width + 24, rect.height + 24, glow_color, max_alpha=55)
        surface.blit(glow, (rect.x - 12, rect.y - 12))

    # A lightly translucent surface lets the atmospheric background remain
    # visible through the card instead of producing a wall of identical green.
    # Performance: the alpha-applied gradient and the specular strip are cached per
    # geometry/colour instead of being copied/allocated for every card every frame
    # (profiling showed ~12 ms/frame spent here). Output pixels are identical.
    alpha = max(0, min(255, surface_alpha))
    ckey = (rect.width, rect.height, tuple(col_top), tuple(col_bot), border_radius, alpha)
    grad = _CARD_SURFACE_CACHE.get(ckey)
    if grad is None:
        if len(_CARD_SURFACE_CACHE) > 256:
            _CARD_SURFACE_CACHE.clear()
        grad = get_vertical_gradient(rect.width, rect.height, col_top, col_bot, border_radius).copy()
        grad.set_alpha(alpha)
        _CARD_SURFACE_CACHE[ckey] = grad
    surface.blit(grad, rect.topleft)
    # Borders are structural, not the primary source of illumination.
    border_rgba = (*col_border, 150)
    pygame.draw.rect(surface, border_rgba, rect, width=1, border_radius=border_radius)

    # Top specular subtle highlight
    if rect.width > border_radius * 2 and rect.height > 6:
        sw = rect.width - border_radius * 2
        specular = _SPECULAR_CACHE.get(sw)
        if specular is None:
            specular = pygame.Surface((sw, 1), pygame.SRCALPHA)
            specular.fill((255, 236, 208, 24))
            _SPECULAR_CACHE[sw] = specular
        surface.blit(specular, (rect.x + border_radius, rect.y + 1))


def draw_status_pill(
    surface: pygame.Surface,
    rect: pygame.Rect,
    text: str,
    font: pygame.font.Font,
    text_color: Tuple[int, int, int] = COLOR_TEXT_PRIMARY,
    bg_color: Tuple[int, int, int] = (8, 38, 30),
    border_color: Tuple[int, int, int] = COLOR_PANEL_BORDER,
    dot_color: Optional[Tuple[int, int, int]] = None,
) -> None:
    """Draw a clean, compact status pill with optional status dot."""
    pygame.draw.rect(surface, bg_color, rect, border_radius=rect.height // 2)
    pygame.draw.rect(surface, border_color, rect, width=1, border_radius=rect.height // 2)

    content_x = rect.x + 8
    if dot_color:
        dot_r = 3
        dot_cy = rect.centery
        pygame.draw.circle(surface, dot_color, (content_x + dot_r, dot_cy), dot_r)
        content_x += dot_r * 2 + 5

    text_surf = font.render(text, True, text_color)
    ty = rect.centery - text_surf.get_height() // 2
    surface.blit(text_surf, (content_x, ty))


def draw_luminous_line(
    surface: pygame.Surface,
    start: Tuple[int, int],
    end: Tuple[int, int],
    color: Tuple[int, int, int],
    glow_color: Tuple[int, int, int],
) -> None:
    """Draw a glowing accent line."""
    pygame.draw.line(surface, glow_color, start, end, 3)
    pygame.draw.line(surface, color, start, end, 1)


# ------------------------------------------------------------------------------
# Interactive UI Widgets (Enhanced for Futuristic Studio)
# ------------------------------------------------------------------------------
class UIButton:
    """Futuristic desktop button with smooth gradient, glowing active border, and hover feedback."""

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
            col_top = (16, 70, 52)
            col_bot = (8, 42, 32)
            border_col = self.color_active
            text_col = COLOR_TEXT_PRIMARY
            glow = self.color_active
        elif self.pressed:
            col_top = (25, 95, 70)
            col_bot = (12, 50, 38)
            border_col = COLOR_PRIMARY_ACCENT
            text_col = COLOR_TEXT_PRIMARY
            glow = COLOR_PRIMARY_ACCENT
        elif self.hovered:
            col_top = (18, 60, 48)
            col_bot = (10, 38, 30)
            border_col = COLOR_SECONDARY_ACCENT
            text_col = COLOR_TEXT_PRIMARY
            glow = None
        else:
            col_top = (11, 43, 38)
            col_bot = (6, 28, 22)
            border_col = COLOR_PANEL_BORDER
            text_col = COLOR_TEXT_SECONDARY
            glow = None

        draw_card(surface, self.rect, col_top, col_bot, border_col, border_radius=4, glow_color=glow)

        text_surf = font.render(self.text, True, text_col)
        tx = self.rect.centerx - text_surf.get_width() // 2
        ty = self.rect.centery - text_surf.get_height() // 2
        surface.blit(text_surf, (tx, ty))


class UISlider:
    """Continuous interactive parameter slider with gradient track, glowing thumb, and numeric display."""

    def __init__(
        self,
        rect: pygame.Rect,
        label: str,
        min_val: float,
        max_val: float,
        initial_val: float,
        unit: str = "",
        callback: Optional[Callable[[float], None]] = None,
        decimals: int = 2,
    ) -> None:
        self.rect = rect
        self.label = label
        self.min_val = min_val
        self.max_val = max_val
        self.value = initial_val
        self.unit = unit
        self.callback = callback
        self.decimals = decimals
        self.dragging = False
        self.hovered = False
        self.is_highlighted = False

    def set_value(self, val: float) -> None:
        self.value = max(self.min_val, min(self.max_val, float(val)))

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEMOTION:
            # Expand hitbox slightly for comfortable grabbing
            hitbox = self.rect.inflate(8, 14)
            self.hovered = hitbox.collidepoint(event.pos)
            if self.dragging:
                self._update_from_pos(event.pos[0])
                return True
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            hitbox = self.rect.inflate(8, 14)
            if hitbox.collidepoint(event.pos):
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

    def draw(
        self,
        surface: pygame.Surface,
        font_label: pygame.font.Font,
        font_val: pygame.font.Font,
    ) -> None:
        val_str = f"{self.value:.{self.decimals}f} {self.unit}".strip()
        label_col = COLOR_TEXT_PRIMARY if (self.hovered or self.dragging or self.is_highlighted) else COLOR_TEXT_SECONDARY
        val_col = COLOR_PRIMARY_ACCENT if (self.hovered or self.dragging) else (COLOR_SECONDARY_ACCENT if self.is_highlighted else COLOR_TEXT_PRIMARY)

        ty = self.rect.y - 18
        label_surf = font_label.render(self.label, True, label_col)
        val_surf = font_val.render(val_str, True, val_col)

        surface.blit(label_surf, (self.rect.x, ty))
        surface.blit(val_surf, (self.rect.right - val_surf.get_width(), ty))

        # Track background
        track_h = 6
        track_y = self.rect.centery - track_h // 2
        track_rect = pygame.Rect(self.rect.x, track_y, self.rect.width, track_h)
        pygame.draw.rect(surface, (8, 28, 22), track_rect, border_radius=3)
        pygame.draw.rect(surface, COLOR_PANEL_BORDER, track_rect, width=1, border_radius=3)

        # Active fill track
        frac = (self.value - self.min_val) / max(1e-5, (self.max_val - self.min_val))
        frac = max(0.0, min(1.0, frac))
        fill_w = int(self.rect.width * frac)
        if fill_w > 0:
            fill_rect = pygame.Rect(self.rect.x, track_y, fill_w, track_h)
            fill_col = COLOR_PRIMARY_ACCENT if (self.hovered or self.dragging) else (41, 168, 122)
            pygame.draw.rect(surface, fill_col, fill_rect, border_radius=3)

        # Draggable thumb handle
        thumb_x = self.rect.x + fill_w
        thumb_radius = 8 if (self.hovered or self.dragging) else 6
        thumb_col = (255, 255, 255) if self.dragging else (COLOR_SECONDARY_ACCENT if self.hovered else COLOR_PRIMARY_ACCENT)
        pygame.draw.circle(surface, thumb_col, (thumb_x, self.rect.centery), thumb_radius)
        pygame.draw.circle(surface, (6, 31, 24), (thumb_x, self.rect.centery), thumb_radius, width=2)


# ------------------------------------------------------------------------------
# In-Dashboard User Guide & Help Modal Overlay
# ------------------------------------------------------------------------------
class EMGHelpOverlay:
    """In-dashboard scientific reference and user guide modal overlay for EMG Laboratory."""

    SECTIONS = [
        ("GETTING STARTED", "Getting Started"),
        ("SCENARIOS", "Simulation Scenarios Guide"),
        ("CONTROLS", "Custom Controls Guide"),
        ("DSP PIPELINE", "Signal Processing & DSP"),
        ("GESTURES", "Gesture Guide"),
        ("CONNECTING UNITY", "Connecting Unity"),
        ("SIGNALS", "Understanding Muscle Signals"),
        ("FREQUENCY BANDS", "Frequency Bands"),
        ("TROUBLESHOOTING", "Troubleshooting"),
        ("ABOUT EMG", "About This Laboratory"),
    ]

    def __init__(self) -> None:
        self.is_open: bool = False
        self.active_tab: int = 0
        self.scroll_y: int = 0

    def toggle(self) -> None:
        self.is_open = not self.is_open
        self.scroll_y = 0

    def open(self) -> None:
        self.is_open = True
        self.scroll_y = 0

    def close(self) -> None:
        self.is_open = False

    def handle_event(self, event: pygame.event.Event, screen_rect: pygame.Rect) -> bool:
        if not self.is_open:
            if event.type == pygame.KEYDOWN and (event.key == pygame.K_h or event.key == pygame.K_F1):
                self.open()
                return True
            return False

        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, pygame.K_h, pygame.K_F1):
                self.close()
                return True
            elif event.key == pygame.K_UP:
                self.active_tab = (self.active_tab - 1) % len(self.SECTIONS)
                self.scroll_y = 0
                return True
            elif event.key == pygame.K_DOWN:
                self.active_tab = (self.active_tab + 1) % len(self.SECTIONS)
                self.scroll_y = 0
                return True

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mw = min(1000, screen_rect.width - 60)
            mh = min(680, screen_rect.height - 60)
            mx = (screen_rect.width - mw) // 2
            my = (screen_rect.height - mh) // 2

            # Close button [X]
            close_rect = pygame.Rect(mx + mw - 36, my + 10, 26, 26)
            if close_rect.collidepoint(event.pos):
                self.close()
                return True

            # Tab clicks
            sidebar_w = 200
            for i in range(len(self.SECTIONS)):
                tab_rect = pygame.Rect(mx + 12, my + 50 + i * 38, sidebar_w - 24, 32)
                if tab_rect.collidepoint(event.pos):
                    self.active_tab = i
                    self.scroll_y = 0
                    return True

        return True  # Modal intercepts events

    def draw(
        self,
        surface: pygame.Surface,
        font_title: pygame.font.Font,
        font_heading: pygame.font.Font,
        font_body: pygame.font.Font,
        font_mono: pygame.font.Font,
    ) -> None:
        if not self.is_open:
            return

        w, h = surface.get_size()
        # Semi-transparent dark scrim
        scrim = pygame.Surface((w, h), pygame.SRCALPHA)
        scrim.fill((3, 14, 11, 220))
        surface.blit(scrim, (0, 0))

        # Modal bounds
        mw = min(1000, w - 60)
        mh = min(680, h - 60)
        mx = (w - mw) // 2
        my = (h - mh) // 2
        modal_rect = pygame.Rect(mx, my, mw, mh)

        # Modal card with soft emerald atmospheric glow
        draw_card(surface, modal_rect, (9, 36, 30), (5, 22, 17), COLOR_PRIMARY_ACCENT, border_radius=8, glow_color=COLOR_PRIMARY_ACCENT)

        # Header Title
        title_surf = font_title.render("EMG LABORATORY — USER GUIDE & SCIENTIFIC REFERENCE", True, COLOR_TEXT_PRIMARY)
        surface.blit(title_surf, (mx + 20, my + 14))

        # Close button [X]
        close_rect = pygame.Rect(mx + mw - 36, my + 10, 26, 26)
        pygame.draw.rect(surface, (14, 48, 38), close_rect, border_radius=4)
        pygame.draw.rect(surface, COLOR_PANEL_BORDER, close_rect, width=1, border_radius=4)
        x_surf = font_heading.render("X", True, COLOR_TEXT_PRIMARY)
        surface.blit(x_surf, (close_rect.centerx - x_surf.get_width() // 2, close_rect.centery - x_surf.get_height() // 2))

        # Horizontal accent rule
        pygame.draw.line(surface, COLOR_PANEL_BORDER, (mx, my + 44), (mx + mw, my + 44), 1)

        # Left Sidebar (Tabs)
        sidebar_w = 200
        sidebar_rect = pygame.Rect(mx, my + 45, sidebar_w, mh - 45)
        pygame.draw.rect(surface, (6, 26, 20), sidebar_rect, border_bottom_left_radius=8)
        pygame.draw.line(surface, COLOR_PANEL_BORDER, (mx + sidebar_w, my + 45), (mx + sidebar_w, my + mh), 1)

        for i, (tab_id, tab_label) in enumerate(self.SECTIONS):
            tab_rect = pygame.Rect(mx + 12, my + 54 + i * 40, sidebar_w - 24, 34)
            is_active = (i == self.active_tab)
            if is_active:
                pygame.draw.rect(surface, (16, 68, 50), tab_rect, border_radius=4)
                pygame.draw.rect(surface, COLOR_PRIMARY_ACCENT, tab_rect, width=1, border_radius=4)
                col = COLOR_TEXT_PRIMARY
            else:
                pygame.draw.rect(surface, (8, 32, 25), tab_rect, border_radius=4)
                col = COLOR_TEXT_SECONDARY

            txt = font_heading.render(tab_id, True, col)
            surface.blit(txt, (tab_rect.x + 10, tab_rect.centery - txt.get_height() // 2))

        # Bottom help shortcut indicator in sidebar
        hint_surf = font_mono.render("[H/ESC] Close", True, COLOR_TEXT_MUTED)
        surface.blit(hint_surf, (mx + 20, my + mh - 26))

        # Right Content Area
        content_x = mx + sidebar_w + 24
        content_y = my + 56
        content_w = mw - sidebar_w - 48
        content_h = mh - 76

        clip_rect = surface.get_clip()
        surface.set_clip(pygame.Rect(content_x, content_y, content_w, content_h))

        self._render_active_section(surface, content_x, content_y, content_w, font_heading, font_body, font_mono)

        surface.set_clip(clip_rect)

    def _render_active_section(
        self,
        surface: pygame.Surface,
        x: int,
        y: int,
        w: int,
        font_head: pygame.font.Font,
        font_body: pygame.font.Font,
        font_mono: pygame.font.Font,
    ) -> None:
        tab_idx = self.active_tab

        if tab_idx == 0:  # Quick Start
            lines = [
                ("QUICK START GUIDE (STEP-BY-STEP OPERATION)", True, COLOR_PRIMARY_ACCENT),
                ("1. Start the EMG simulator and verify 60 FPS in header status bar.", False, COLOR_TEXT_PRIMARY),
                ("2. Confirm ONLINE status: both channels operational with valid signal flag.", False, COLOR_TEXT_PRIMARY),
                ("3. Select RELAXED to establish baseline quiet resting muscle potentials (~0.04 activation).", False, COLOR_TEXT_PRIMARY),
                ("4. Select FLEXOR ACT (Preset 2) to trigger isolated flexor muscle contraction.", False, COLOR_TEXT_PRIMARY),
                ("5. Observe CH1 (cyan/mint) waveform and dynamic flexor belly expansion on arm model.", False, COLOR_TEXT_PRIMARY),
                ("6. Select EXTENSOR ACT (Preset 3) to trigger isolated extensor contraction.", False, COLOR_TEXT_PRIMARY),
                ("7. Observe CH2 (yellow-green) waveform and dynamic extensor belly expansion.", False, COLOR_TEXT_PRIMARY),
                ("8. Select HAND CLENCH (Preset 4) to trigger bilateral co-contraction.", False, COLOR_TEXT_PRIMARY),
                ("9. Observe both channels and check Layer 2 Gesture Classifier confirms HAND_CLENCH.", False, COLOR_TEXT_PRIMARY),
                ("10. Select DOUBLE CLENCH (Preset 7) to simulate two pulses separated by release.", False, COLOR_TEXT_PRIMARY),
                ("11. Observe the confirmed DOUBLE_CLENCH discrete event in history log.", False, COLOR_TEXT_PRIMARY),
                ("12. Click [START UDP] or press [U] to stream live JSON packets on port 5006 to Unity 3D.", False, COLOR_PRIMARY_ACCENT),
            ]
        elif tab_idx == 1:  # Scenarios
            lines = [
                ("SIMULATION SCENARIOS REFERENCE (12 PRESETS + CUSTOM)", True, COLOR_PRIMARY_ACCENT),
                ("• 1: RELAXED — Resting state (REST): Minimal baseline activity, low noise floor (3.5 µV).", False, COLOR_TEXT_PRIMARY),
                ("• 2: FLEXOR ACT — Isolated wrist flexion: High CH1, low CH2. Triggers FLEXOR_ACTIVATION.", False, COLOR_TEXT_PRIMARY),
                ("• 3: EXTENSOR ACT — Isolated wrist extension: High CH2, low CH1. Triggers EXTENSOR_ACTIVATION.", False, COLOR_TEXT_PRIMARY),
                ("• 4: HAND CLENCH — Bilateral co-contraction: Simultaneous high CH1 & CH2. Triggers HAND_CLENCH.", False, COLOR_TEXT_PRIMARY),
                ("• 5: SUSTAINED — Prolonged continuous clench. Tests debounce; confirms single event without re-triggering.", False, COLOR_TEXT_PRIMARY),
                ("• 6: INTERMITTENT — Alternating cyclic contraction and release pattern at 1.5 Hz.", False, COLOR_TEXT_PRIMARY),
                ("• 7: DOUBLE CLENCH — Two clenches within 700 ms window separated by >60 ms rest. Triggers DOUBLE_CLENCH.", False, COLOR_TEXT_PRIMARY),
                ("• 8: FATIGUE-LIKE — Conduction velocity slowing shifts median frequency (MDF/MNF) downward.", False, COLOR_TEXT_PRIMARY),
                ("• 9: MOTION ARTIFACT — Low-frequency cable movement (<20 Hz); filtered out by bandpass pipeline.", False, COLOR_TEXT_PRIMARY),
                ("• M: 50Hz MAINS — Power-line electromagnetic pickup. Visible in raw view; attenuated by notch filter.", False, COLOR_TEXT_PRIMARY),
                ("• P: POOR CONTACT — High skin-electrode impedance: elevated baseline noise and harmonic instability.", False, COLOR_TEXT_PRIMARY),
                ("• 0: SIGNAL LOSS — Detached electrode: flat-line signal, valid=False, classifier returns UNKNOWN (not REST).", False, COLOR_TEXT_PRIMARY),
                ("• C: CUSTOM — Unlocks manual continuous controls bench for arbitrary user-defined conditions.", False, COLOR_PRIMARY_ACCENT),
            ]
        elif tab_idx == 2:  # Controls
            lines = [
                ("CONTINUOUS CONTROL & SIGNAL PARAMETERS BENCH", True, COLOR_PRIMARY_ACCENT),
                ("• CH1 Flexor Activation (0.0 to 1.0): Scales motor unit recruitment and firing rates on flexor compartment.", False, COLOR_TEXT_PRIMARY),
                ("• CH2 Extensor Activation (0.0 to 1.0): Scales recruitment on posterior extensor compartment.", False, COLOR_TEXT_PRIMARY),
                ("• Baseline Noise Floor (0.5 to 20.0 µV): Simulates thermal noise and amplifier instrumentation noise.", False, COLOR_TEXT_PRIMARY),
                ("• 50 Hz Mains Interference (0.0 to 80.0 µV): Adds sinusoidal power-line pickup to evaluate notch filtering.", False, COLOR_TEXT_PRIMARY),
                ("• Motion Artifact Strength (0.0 to 2.0x): Introduces baseline drift and mechanical transient disturbance.", False, COLOR_TEXT_PRIMARY),
                ("• Oscilloscope Range (100 to 600 µV): Adjusts Y-axis voltage scale for visual waveform amplitude inspection.", False, COLOR_TEXT_PRIMARY),
                ("Note: Adjusting any activation slider automatically engages the CUSTOM scenario mode.", False, COLOR_SECONDARY_ACCENT),
            ]
        elif tab_idx == 3:  # DSP Pipeline
            lines = [
                ("DIGITAL SIGNAL PROCESSING (DSP) PIPELINE SPECIFICATION", True, COLOR_PRIMARY_ACCENT),
                ("• Acquisition: 1000 Hz sampling rate (1.0 ms period) across 2 surface EMG channels.", False, COLOR_TEXT_PRIMARY),
                ("• Bandpass Filter: 4th-order Butterworth bandpass (20 - 450 Hz) rejects motion artifacts and high-frequency noise.", False, COLOR_TEXT_PRIMARY),
                ("• 50 Hz Notch Filter: Optional 2nd-order IIR notch (Q=30) attenuates power-line hum with minimal signal loss.", False, COLOR_TEXT_PRIMARY),
                ("• Full-Wave Rectification: Absolute value |x[n]| converts biphasic motor potentials to monopolar energy.", False, COLOR_TEXT_PRIMARY),
                ("• Linear Envelope: 2nd-order Butterworth low-pass filter (6.0 Hz cutoff) extracts muscle activation envelope.", False, COLOR_TEXT_PRIMARY),
                ("• RMS & MAV: Computed over a sliding 150 ms analysis window (150 samples) for amplitude estimation.", False, COLOR_TEXT_PRIMARY),
                ("• Welch PSD: Fast Fourier Transform spectral estimator (500 samples/seg) yields Median (MDF) and Mean (MNF) frequencies.", False, COLOR_TEXT_PRIMARY),
            ]
        elif tab_idx == 4:  # Gestures
            lines = [
                ("GESTURE CLASSIFIER REFERENCE (LAYER 2 DISCRETE CONTROL)", True, COLOR_PRIMARY_ACCENT),
                ("The rule-based Finite State Machine (FSM) classifies 6 discrete gesture states from RMS features:", False, COLOR_TEXT_PRIMARY),
                ("• REST: Both channels below resting threshold (0.15). Idle muscle state.", False, COLOR_TEXT_PRIMARY),
                ("• FLEXOR_ACTIVATION: CH1 exceeds threshold (0.35) and CH2 by isolation ratio (1.6x). Triggers MOVE_POS.", False, COLOR_TEXT_PRIMARY),
                ("• EXTENSOR_ACTIVATION: CH2 exceeds threshold (0.35) and CH1 by isolation ratio (1.6x). Triggers MOVE_NEG.", False, COLOR_TEXT_PRIMARY),
                ("• HAND_CLENCH: Both CH1 and CH2 simultaneously exceed contraction threshold (0.35). Triggers CREATE_CUBE.", False, COLOR_TEXT_PRIMARY),
                ("• DOUBLE_CLENCH: Two distinct clench events within 700 ms separated by relaxation. Triggers DELETE_OBJECT.", False, COLOR_TEXT_PRIMARY),
                ("• UNKNOWN: Signal loss or invalid leads. Suspends command generation to prevent erroneous actions.", False, COLOR_ROSE),
                ("Temporal Debounce: Sustained 100 ms duration required to confirm; 300 ms refractory cooldown.", False, COLOR_SECONDARY_ACCENT),
            ]
        elif tab_idx == 5:  # UDP Streaming
            lines = [
                ("UDP STREAMING & UNITY 3D DIGITAL TWIN INTEGRATION", True, COLOR_PRIMARY_ACCENT),
                ("• Network Address: 127.0.0.1 (Localhost) | Port: 5006 (UDP Broadcast).", False, COLOR_TEXT_PRIMARY),
                ("• Transmission Rate: 20 packets/sec for smooth non-blocking consumption in Unity 3D.", False, COLOR_TEXT_PRIMARY),
                ("• JSON Contract: Schema includes channels, rms_uv, mav_uv, envelope, current_gesture, confirmed_event.", False, COLOR_TEXT_PRIMARY),
                ("• Unity Mapping:", False, COLOR_SECONDARY_ACCENT),
                ("    - Continuous: Flexor & Extensor envelope values drive procedural object deformation / scaling.", False, COLOR_TEXT_PRIMARY),
                ("    - Discrete: HAND_CLENCH creates 3D primitives; DOUBLE_CLENCH triggers object deletion.", False, COLOR_TEXT_PRIMARY),
                ("• Diagnostics: Status bar indicates UDP ACTIVE and displays sent packet count and rate.", False, COLOR_TEXT_PRIMARY),
            ]
        elif tab_idx == 6:
            lines = [
                ("UNDERSTANDING THE LIVE MUSCLE SIGNALS", True, COLOR_PRIMARY_ACCENT),
                ("CH1 is the anterior forearm flexor compartment; CH2 is the posterior extensor compartment.", False, COLOR_TEXT_PRIMARY),
                ("The waveform is a simulated surface EMG voltage trace in microvolts, not a clinical measurement.", False, COLOR_TEXT_PRIMARY),
                ("The envelope is the smoothed positive signal used to show changing muscle activation over time.", False, COLOR_TEXT_PRIMARY),
                ("The anatomical view uses the same scenario activation values to illuminate the corresponding masks.", False, COLOR_SECONDARY_ACCENT),
            ]
        elif tab_idx == 7:
            lines = [
                ("FREQUENCY BANDS & SPECTRAL VIEW", True, COLOR_PRIMARY_ACCENT),
                ("The PSD panel shows Welch power density from 5 to 500 Hz for both channels.", False, COLOR_TEXT_PRIMARY),
                ("MDF is the frequency dividing total power into two equal halves; MNF is the power-weighted mean frequency.", False, COLOR_TEXT_PRIMARY),
                ("The displayed curves are calculated from the filtered signal buffer and are not invented dashboard values.", False, COLOR_TEXT_PRIMARY),
                ("Use FATIGUE-LIKE to observe the simulator's configured spectral shift behavior.", False, COLOR_SECONDARY_ACCENT),
            ]
        elif tab_idx == 8:
            lines = [
                ("TROUBLESHOOTING & SAFE OPERATION", True, COLOR_PRIMARY_ACCENT),
                ("If the view is crowded, enlarge the window or use the SIGNALS and SCENARIOS tabs to focus the workspace.", False, COLOR_TEXT_PRIMARY),
                ("If the signal is flat, check that SIGNAL LOSS is not selected and that the header reports ONLINE.", False, COLOR_TEXT_PRIMARY),
                ("If Unity is not receiving packets, start UDP and confirm localhost port 5006 is available.", False, COLOR_TEXT_PRIMARY),
                ("The footer disclaimer is intentional: this is a synthetic research and teaching instrument.", False, COLOR_SECONDARY_ACCENT),
            ]
        else:
            lines = [
                ("ABOUT THIS EMG LABORATORY", True, COLOR_PRIMARY_ACCENT),
                ("This dashboard is a two-channel synthetic surface EMG laboratory for signal-processing education.", False, COLOR_TEXT_PRIMARY),
                ("It preserves a 1000 Hz acquisition model, configurable scenarios, DSP processing, gesture classification, and UDP output.", False, COLOR_TEXT_PRIMARY),
                ("Anatomical images are visual context for the simulated flexor and extensor compartments.", False, COLOR_TEXT_PRIMARY),
                ("No result should be interpreted as a diagnosis, clinical measurement, or medical recommendation.", False, COLOR_ROSE),
            ]

        cur_y = y
        for text, is_header, col in lines:
            if is_header:
                surf = font_head.render(text, True, col)
                surface.blit(surf, (x, cur_y))
                cur_y += surf.get_height() + 8
                pygame.draw.line(surface, COLOR_PANEL_BORDER, (x, cur_y), (x + w, cur_y), 1)
                cur_y += 10
            else:
                surf = font_body.render(text, True, col)
                surface.blit(surf, (x + 6, cur_y))
                cur_y += surf.get_height() + 7

