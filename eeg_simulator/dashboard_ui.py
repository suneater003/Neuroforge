"""
Futuristic Dashboard UI Styling Kit & Design System for EEG Laboratory.
Black & Orange Glassmorphic Neural Studio Design System — Inspired by NeuroFlow & BrainMed+.

Provides:
- Cached multi-stop atmospheric background gradients with near-black charcoal edges and radial blooms.
- Glassmorphic card rendering with semi-transparent surfaces, fine amber borders, and specular highlights.
- Glass-like telemetry status pills.
- Beginner-friendly, comprehensive in-dashboard User Guide & Help Centre Modal (EEGHelpOverlay).
"""

from typing import Callable, Dict, List, Optional, Tuple
import math
import pygame

# ------------------------------------------------------------------------------
# True Black & Orange Glassmorphic Master Palette
# ------------------------------------------------------------------------------
COLOR_NEAR_BLACK = (8, 9, 13)            # #08090D Near-black base
COLOR_CHARCOAL = (16, 19, 26)            # #10131A Charcoal
COLOR_ESPRESSO = (26, 8, 7)              # #1A0807 Espresso
COLOR_DEEP_BROWN = (50, 17, 11)          # #32110B Deep brown
COLOR_BURNT_BROWN = (85, 32, 20)         # #552014 Burnt brown
COLOR_TERRACOTTA = (135, 52, 24)         # #873418 Terracotta
COLOR_BURNT_ORANGE = (195, 74, 32)       # #C34A20 Burnt orange
COLOR_PRIMARY_ACCENT = (241, 90, 42)     # #F15A2A Primary orange accent
COLOR_LUMINOUS_ORANGE = (255, 128, 61)   # #FF803D Luminous orange
COLOR_AMBER_HIGHLIGHT = (255, 180, 111)  # #FFB46F Warm amber
COLOR_WARM_PALE = (255, 209, 168)        # #FFD1A8 Peach highlight
COLOR_PRIMARY_TEXT = (255, 240, 227)     # #FFF0E3 Primary text

# Backward-compatible palette aliases
COLOR_DEEP_BG = COLOR_NEAR_BLACK
COLOR_TERRACOTTA_DARK = COLOR_BURNT_BROWN
COLOR_BURNT_SIENNA = COLOR_TERRACOTTA
COLOR_WARM_ORANGE = COLOR_BURNT_ORANGE
COLOR_BG_SEC = COLOR_CHARCOAL
COLOR_BG = COLOR_NEAR_BLACK
COLOR_PANEL_BG = (18, 20, 28)
COLOR_PANEL_ALT = (28, 26, 32)
COLOR_PANEL_BORDER = (75, 34, 24)
COLOR_PANEL_BORDER_GLOW = (241, 90, 42)
COLOR_PANEL_HEADER = (14, 15, 22)
COLOR_SECONDARY_ACCENT = COLOR_AMBER_HIGHLIGHT
COLOR_SECONDARY_TEXT = COLOR_WARM_PALE
COLOR_TEXT_PRIMARY = COLOR_PRIMARY_TEXT
COLOR_TEXT_SECONDARY = COLOR_SECONDARY_TEXT
COLOR_TEXT_MUTED = (160, 120, 105)
COLOR_GRID_LINE = (30, 32, 42)

# Distinct Channel Trace Colors
COLOR_CH1 = (255, 180, 111)             # Fp1: Amber Highlight
COLOR_CH2 = (255, 128, 61)              # Fp2: Luminous Orange
COLOR_CH3 = (241, 90, 42)               # C3:  Primary Orange Accent
COLOR_CH4 = (225, 125, 140)             # O1:  Dusty Rose / Coral
CHANNEL_COLORS = [COLOR_CH1, COLOR_CH2, COLOR_CH3, COLOR_CH4]

# Spectral Band Colors
BAND_COLORS = {
    "delta": (205, 95, 115),            # Rose / Deep Amber (0.5–4 Hz)
    "theta": (225, 115, 55),            # Burnt Sienna (4–8 Hz)
    "alpha": (241, 90, 42),             # Terracotta Orange (8–13 Hz)
    "beta":  (255, 180, 80),            # Luminous Golden Amber (13–30 Hz)
}

# Semantic Accents
COLOR_EMERALD = (16, 185, 129)          # Semantic green: Active / Online / UDP
COLOR_AMBER = (245, 158, 11)            # Semantic amber: Warning / Paused
COLOR_ROSE = (244, 63, 94)              # Semantic rose: Alert / Signal Loss

# ------------------------------------------------------------------------------
# High-Performance Surface Caches (Zero-allocation during steady-state 60 FPS)
# ------------------------------------------------------------------------------
_GRADIENT_CACHE: Dict[Tuple[int, int, Tuple[int, int, int], Tuple[int, int, int], int, int], pygame.Surface] = {}
_SHADOW_CACHE: Dict[Tuple[int, int, int], pygame.Surface] = {}
_RADIAL_GLOW_CACHE: Dict[Tuple[int, int, Tuple[int, int, int], int], pygame.Surface] = {}
_BG_COMPOSITE_CACHE: Dict[Tuple[int, int], pygame.Surface] = {}


def get_panel_shadow(width: int, height: int, border_radius: int = 6) -> pygame.Surface:
    """Precompute and cache soft ambient drop-shadow surface for glass panels."""
    width = max(1, width)
    height = max(1, height)
    key = (width, height, border_radius)
    if key in _SHADOW_CACHE:
        return _SHADOW_CACHE[key]

    sh_surf = pygame.Surface((width + 16, height + 16), pygame.SRCALPHA)
    # Broad, low-contrast separation keeps the cards lifted without blackening
    # the already-dark atmospheric background.
    pygame.draw.rect(sh_surf, (0, 0, 0, 24), (0, 6, width + 16, height + 8), border_radius=border_radius + 6)
    pygame.draw.rect(sh_surf, (0, 0, 0, 44), (4, 4, width + 8, height + 6), border_radius=border_radius + 3)

    _SHADOW_CACHE[key] = sh_surf
    return sh_surf


def get_vertical_gradient(
    width: int,
    height: int,
    top_color: Tuple[int, int, int],
    bottom_color: Tuple[int, int, int],
    border_radius: int = 0,
    surface_alpha: int = 210,
) -> pygame.Surface:
    """Return a precomputed vertical linear gradient surface with corner rounding and alpha."""
    width = max(1, width)
    height = max(1, height)
    key = (width, height, top_color, bottom_color, border_radius, surface_alpha)
    if key in _GRADIENT_CACHE:
        return _GRADIENT_CACHE[key]

    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    col_surf = pygame.Surface((1, height), pygame.SRCALPHA)
    r1, g1, b1 = top_color
    r2, g2, b2 = bottom_color
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        # Slightly more transparent at the lower edge so the background remains
        # perceptible through the dark glass surface.
        a = max(0, min(255, int(surface_alpha - 12 * t)))
        col_surf.set_at((0, y), (r, g, b, a))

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
    max_alpha: int = 24,
) -> pygame.Surface:
    """Return a cached atmospheric diffuse radial glow surface with continuous falloff and zero hard edges."""
    width = max(4, width)
    height = max(4, height)
    key = (width, height, color, max_alpha)
    if key in _RADIAL_GLOW_CACHE:
        return _RADIAL_GLOW_CACHE[key]

    gw = min(128, max(32, width // 4))
    gh = min(128, max(32, height // 4))
    small = pygame.Surface((gw, gh), pygame.SRCALPHA)
    cx, cy = gw / 2.0, gh / 2.0
    r, g, b = color

    for y in range(gh):
        dy = (y + 0.5 - cy) / cy
        dy2 = dy * dy
        for x in range(gw):
            dx = (x + 0.5 - cx) / cx
            d2 = dx * dx + dy2
            if d2 >= 1.0:
                continue
            d = math.sqrt(d2)
            # Smooth cosine falloff: first derivative is 0 at both d=0 and d=1 (zero boundary steps)
            factor = (math.cos(d * math.pi) * 0.5 + 0.5) ** 1.75
            a = int(max_alpha * factor)
            if a > 0:
                small.set_at((x, y), (r, g, b, a))

    glow_surf = pygame.transform.smoothscale(small, (width, height))
    _RADIAL_GLOW_CACHE[key] = glow_surf
    return glow_surf


def get_atmospheric_background(width: int, height: int) -> pygame.Surface:
    """Precompute and cache full-screen multi-stop atmospheric background gradient.

    Implements a 4-stop rich diagonal gradient:
    - Top-left: Near-black #08090D (8, 9, 13)
    - Upper-mid: Charcoal #10131A (16, 19, 26)
    - Lower-mid: Subtle espresso #1A0807 (26, 8, 7)
    - Bottom-right: Deep warm brown #32110B (50, 17, 11)

    Combined with smooth diffuse atmospheric illumination:
    - Soft orange bloom (#F15A2A, alpha 18) in the left column
    - Muted burnt-orange ambient glow (#C34A20, alpha 12) across central workspace
    """
    key = (width, height)
    if key in _BG_COMPOSITE_CACHE:
        return _BG_COMPOSITE_CACHE[key]

    bg = pygame.Surface((width, height))

    # Medium-resolution field retains visible tonal transitions after scaling
    # while remaining a one-time cached operation per screen size.
    gw, gh = 128, 80
    g_small = pygame.Surface((gw, gh))
    c1 = COLOR_NEAR_BLACK  # (8, 9, 13)
    c2 = COLOR_CHARCOAL    # (16, 19, 26)
    c3 = COLOR_ESPRESSO    # (26, 8, 7)
    c4 = COLOR_DEEP_BROWN  # (50, 17, 11)

    for y in range(gh):
        ty = y / float(gh - 1)
        for x in range(gw):
            tx = x / float(gw - 1)
            t = (tx * 0.65 + ty * 0.35)
            if t < 0.33:
                sub_t = t / 0.33
                r = int(c1[0] + (c2[0] - c1[0]) * sub_t)
                g = int(c1[1] + (c2[1] - c1[1]) * sub_t)
                b = int(c1[2] + (c2[2] - c1[2]) * sub_t)
            elif t < 0.66:
                sub_t = (t - 0.33) / 0.33
                r = int(c2[0] + (c3[0] - c2[0]) * sub_t)
                g = int(c2[1] + (c3[1] - c2[1]) * sub_t)
                b = int(c2[2] + (c3[2] - c2[2]) * sub_t)
            else:
                sub_t = (t - 0.66) / 0.34
                r = int(c3[0] + (c4[0] - c3[0]) * sub_t)
                g = int(c3[1] + (c4[1] - c3[1]) * sub_t)
                b = int(c4[2] + (c4[2] - c3[2]) * sub_t)
            g_small.set_at((x, y), (r, g, b))

    bg.blit(pygame.transform.smoothscale(g_small, (width, height)), (0, 0))

    # Distinct atmospheric regions. These use normal per-pixel alpha compositing
    # so the warm lighting settles into the base instead of becoming a bright
    # additive wash.
    atmosphere = get_radial_glow(int(width * 0.62), int(height * 0.58), (135, 52, 24), max_alpha=12)
    bg.blit(atmosphere, (int(width * 0.02), int(height * 0.06)))

    brain_light = get_radial_glow(int(width * 0.40), int(height * 0.46), (195, 74, 32), max_alpha=8)
    bg.blit(brain_light, (int(width * 0.01), int(height * 0.16)))

    lower_warmth = get_radial_glow(int(width * 0.58), int(height * 0.30), (85, 32, 20), max_alpha=10)
    bg.blit(lower_warmth, (int(width * 0.27), int(height * 0.67)))

    _BG_COMPOSITE_CACHE[key] = bg
    return bg


def draw_glass_panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    col_top: Tuple[int, int, int] = (18, 20, 28),
    col_bot: Tuple[int, int, int] = (10, 12, 18),
    col_border: Tuple[int, int, int] = (48, 52, 62),
    border_radius: int = 6,
    alpha: int = 210,
    shadow: bool = True,
    specular: bool = True,
    glow_color: Optional[Tuple[int, int, int]] = None,
    glow_alpha: int = 24,
) -> None:
    """Render a reusable Pygame glass-panel with soft shadow, translucent surface, specular highlight and fine border."""
    if rect.width <= 0 or rect.height <= 0:
        return

    # 1. Soft ambient drop shadow
    if shadow:
        sh_surf = get_panel_shadow(rect.width, rect.height, border_radius)
        surface.blit(sh_surf, (rect.x - 8, rect.y - 4))

    # 2. Restrained luminous outer glow (if requested)
    if glow_color is not None:
        glow = get_radial_glow(rect.width + 36, rect.height + 36, glow_color, max_alpha=glow_alpha)
        surface.blit(glow, (rect.x - 18, rect.y - 18))

    # 3. Translucent glass surface gradient
    grad = get_vertical_gradient(rect.width, rect.height, col_top, col_bot, border_radius, surface_alpha=alpha)
    surface.blit(grad, rect.topleft)

    # 4. Fine semi-transparent border
    pygame.draw.rect(surface, col_border, rect, width=1, border_radius=border_radius)

    # 5. Restrained luminous top edge (specular reflection)
    if specular and rect.width > border_radius * 2 and rect.height > 6:
        specular_surf = pygame.Surface((rect.width - border_radius * 2, 1), pygame.SRCALPHA)
        specular_surf.fill((255, 230, 220, 18))
        surface.blit(specular_surf, (rect.x + border_radius, rect.y + 1))
        if rect.height > 24:
            inner_rect = pygame.Rect(rect.x + 1, rect.y + 1, rect.width - 2, rect.height - 2)
            pygame.draw.rect(surface, (255, 209, 168, 10), inner_rect, width=1, border_radius=max(1, border_radius - 1))


# Reusable alias for compatibility
draw_card = draw_glass_panel


def draw_status_pill(
    surface: pygame.Surface,
    rect: pygame.Rect,
    text: str,
    font: pygame.font.Font,
    text_color: Tuple[int, int, int] = COLOR_PRIMARY_TEXT,
    bg_color: Tuple[int, int, int] = (18, 20, 28),
    border_color: Tuple[int, int, int] = (65, 30, 22),
    dot_color: Optional[Tuple[int, int, int]] = None,
) -> None:
    """Draw a clean, glass-like status pill with optional status indicator dot."""
    r = rect.height // 2
    pill = pygame.Surface(rect.size, pygame.SRCALPHA)
    pill.fill((*bg_color, 185))
    pygame.draw.rect(pill, (*border_color, 190), pill.get_rect(), width=1, border_radius=r)
    surface.blit(pill, rect.topleft)

    content_x = rect.x + 8
    if dot_color:
        dot_r = 3
        dot_cy = rect.centery
        pygame.draw.circle(surface, dot_color, (content_x + dot_r, dot_cy), dot_r)
        content_x += dot_r * 2 + 5

    text_surf = font.render(text, True, text_color)
    ty = rect.centery - text_surf.get_height() // 2
    surface.blit(text_surf, (content_x, ty))


# ------------------------------------------------------------------------------
# In-Dashboard Beginner-Friendly User Guide & Help Centre Modal
# ------------------------------------------------------------------------------
class EEGHelpOverlay:
    """In-dashboard beginner-friendly Help Centre for EEG Laboratory.

    Organized into 7 clearly defined sections:
    1. Getting Started
    2. Understanding the Dashboard
    3. EEG Frequency Bands
    4. Simulation Scenarios
    5. Custom Parameters
    6. Connecting Unity
    7. Glossary
    """

    SECTIONS = [
        ("GETTING_STARTED", "1. Getting Started"),
        ("UNDERSTANDING", "2. Understanding the Dashboard"),
        ("FREQUENCY_BANDS", "3. EEG Frequency Bands"),
        ("SCENARIOS", "4. Simulation Scenarios"),
        ("CUSTOM_PARAMS", "5. Custom Parameters"),
        ("CONNECTING_UNITY", "6. Connecting Unity"),
        ("GLOSSARY", "7. Glossary"),
    ]

    def __init__(self) -> None:
        self.is_open: bool = False
        self.active_tab: int = 0
        self.scroll_y: int = 0
        self._max_scroll: int = 0

    def toggle(self) -> None:
        self.is_open = not self.is_open
        self.scroll_y = 0

    def open(self, tab_index: int = 0) -> None:
        self.is_open = True
        self.active_tab = max(0, min(len(self.SECTIONS) - 1, tab_index))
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
                self.scroll_y = max(0, self.scroll_y - 28)
                return True
            elif event.key == pygame.K_DOWN:
                self.scroll_y = min(self._max_scroll, self.scroll_y + 28)
                return True
            elif event.key == pygame.K_TAB:
                self.active_tab = (self.active_tab + 1) % len(self.SECTIONS)
                self.scroll_y = 0
                return True

        elif event.type == pygame.MOUSEBUTTONDOWN:
            if event.button == 4:  # Wheel up
                self.scroll_y = max(0, self.scroll_y - 32)
                return True
            elif event.button == 5:  # Wheel down
                self.scroll_y = min(self._max_scroll, self.scroll_y + 32)
                return True
            elif event.button == 1:
                mw = min(1060, screen_rect.width - 60)
                mh = min(720, screen_rect.height - 60)
                mx = (screen_rect.width - mw) // 2
                my = (screen_rect.height - mh) // 2

                # Close button [X]
                close_rect = pygame.Rect(mx + mw - 36, my + 10, 26, 26)
                if close_rect.collidepoint(event.pos):
                    self.close()
                    return True

                # Sidebar Tab clicks
                sidebar_w = 220
                for i in range(len(self.SECTIONS)):
                    tab_rect = pygame.Rect(mx + 10, my + 52 + i * 38, sidebar_w - 20, 32)
                    if tab_rect.collidepoint(event.pos):
                        self.active_tab = i
                        self.scroll_y = 0
                        return True

        return True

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
        scrim = pygame.Surface((w, h), pygame.SRCALPHA)
        scrim.fill((6, 7, 10, 230))
        surface.blit(scrim, (0, 0))

        mw = min(1060, w - 60)
        mh = min(720, h - 60)
        mx = (w - mw) // 2
        my = (h - mh) // 2
        modal_rect = pygame.Rect(mx, my, mw, mh)

        # Glassmorphic Modal Window
        draw_card(
            surface,
            modal_rect,
            col_top=(24, 26, 36),
            col_bot=(14, 16, 22),
            col_border=COLOR_PRIMARY_ACCENT,
            border_radius=8,
            glow_color=COLOR_PRIMARY_ACCENT,
        )

        # Header Title and Subtitle
        title_surf = font_title.render("EEG LABORATORY — HELP CENTRE", True, COLOR_PRIMARY_TEXT)
        surface.blit(title_surf, (mx + 20, my + 10))

        sub_surf = font_body.render("Learn how to use the simulation and understand what you are seeing.", True, COLOR_AMBER_HIGHLIGHT)
        surface.blit(sub_surf, (mx + 20, my + 30))

        # Close button [X]
        close_rect = pygame.Rect(mx + mw - 36, my + 10, 26, 26)
        pygame.draw.rect(surface, (36, 30, 36), close_rect, border_radius=4)
        pygame.draw.rect(surface, COLOR_PANEL_BORDER, close_rect, width=1, border_radius=4)
        x_surf = font_heading.render("X", True, COLOR_PRIMARY_TEXT)
        surface.blit(x_surf, (close_rect.centerx - x_surf.get_width() // 2, close_rect.centery - x_surf.get_height() // 2))

        pygame.draw.line(surface, (55, 30, 24), (mx, my + 48), (mx + mw, my + 48), 1)

        # Left Navigation Sidebar
        sidebar_w = 220
        sidebar_rect = pygame.Rect(mx, my + 49, sidebar_w, mh - 49)
        pygame.draw.rect(surface, (14, 16, 22), sidebar_rect, border_bottom_left_radius=8)
        pygame.draw.line(surface, (55, 30, 24), (mx + sidebar_w, my + 49), (mx + sidebar_w, my + mh), 1)

        for i, (tab_id, tab_label) in enumerate(self.SECTIONS):
            is_active = (i == self.active_tab)
            tab_rect = pygame.Rect(mx + 10, my + 56 + i * 38, sidebar_w - 20, 32)
            if is_active:
                pygame.draw.rect(surface, (45, 24, 20), tab_rect, border_radius=4)
                pygame.draw.rect(surface, COLOR_PRIMARY_ACCENT, tab_rect, width=1, border_radius=4)
                pygame.draw.rect(surface, COLOR_PRIMARY_ACCENT, pygame.Rect(tab_rect.left, tab_rect.top, 3, tab_rect.height), border_radius=2)
                t_col = COLOR_PRIMARY_TEXT
            else:
                t_col = COLOR_TEXT_MUTED

            lbl_surf = font_body.render(tab_label, True, t_col)
            surface.blit(lbl_surf, (tab_rect.left + 10, tab_rect.centery - lbl_surf.get_height() // 2))

        # Main Content Area with Clipping and Scroll Offset
        content_rect = pygame.Rect(mx + sidebar_w + 24, my + 56, mw - sidebar_w - 48, mh - 68)
        old_clip = surface.get_clip()
        surface.set_clip(content_rect)

        self._draw_section_content(surface, content_rect, font_heading, font_body, font_mono)

        surface.set_clip(old_clip)

    def _draw_section_content(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        font_heading: pygame.font.Font,
        font_body: pygame.font.Font,
        font_mono: pygame.font.Font,
    ) -> None:
        """Render beginner-friendly content with visual cards, bullets, and line wrapping."""
        tab_id = self.SECTIONS[self.active_tab][0]
        y = rect.top - self.scroll_y
        max_y = y

        def draw_card_box(title: str, text_lines: List[str], height: int, tag: Optional[str] = None, accent_color: Tuple[int, int, int] = COLOR_PRIMARY_ACCENT) -> None:
            nonlocal y, max_y
            c_rect = pygame.Rect(rect.left, y, rect.width, height)
            draw_card(surface, c_rect, col_top=(26, 28, 38), col_bot=(16, 18, 24), col_border=(60, 32, 26), border_radius=5)
            # Left vertical stripe
            pygame.draw.rect(surface, accent_color, pygame.Rect(rect.left, y, 3, height), border_top_left_radius=5, border_bottom_left_radius=5)

            # Title
            t_surf = font_heading.render(title, True, COLOR_PRIMARY_TEXT)
            surface.blit(t_surf, (rect.left + 12, y + 8))

            if tag:
                tag_surf = font_body.render(tag, True, accent_color)
                surface.blit(tag_surf, (rect.right - 12 - tag_surf.get_width(), y + 8))

            cur_y = y + 8 + t_surf.get_height() + 6
            for line in text_lines:
                l_surf = font_body.render(line, True, COLOR_WARM_PALE)
                surface.blit(l_surf, (rect.left + 14, cur_y))
                cur_y += l_surf.get_height() + 3

            y += height + 10
            max_y = max(max_y, y)

        def write_heading(text: str) -> None:
            nonlocal y, max_y
            s = font_heading.render(text, True, COLOR_PRIMARY_ACCENT)
            surface.blit(s, (rect.left, y))
            y += s.get_height() + 4
            pygame.draw.line(surface, (60, 32, 26), (rect.left, y), (rect.right, y), 1)
            y += 8
            max_y = max(max_y, y)

        if tab_id == "GETTING_STARTED":
            write_heading("Welcome to the EEG Simulation Laboratory")
            draw_card_box(
                "Important Note on Simulated Signals",
                [
                    "This software generates realistic synthetic EEG signals for research and game development.",
                    "It is designed to simulate a 4-channel BCI without requiring physical hardware electrodes.",
                    "It does NOT measure actual brain activity or read thoughts from the user."
                ],
                76,
                tag="Synthetic BCI",
                accent_color=COLOR_AMBER_HIGHLIGHT,
            )
            draw_card_box(
                "Quick Step-by-Step Walkthrough",
                [
                    "Step 1: Open the EEG Simulation Laboratory and look at the bottom status bar.",
                    "Step 2: Verify that SIMULATION: RUNNING is displayed with a live 60 FPS counter.",
                    "Step 3: Observe the four moving channel waveform lines (CH1: Fp1, CH2: Fp2, CH3: C3, CH4: O1).",
                    "Step 4: Click the HIGH ALPHA button in the Scenario Laboratory panel at the bottom.",
                    "Step 5: Watch the Alpha (α) card and the Welch PSD chart surge as alpha rhythm increases.",
                    "Step 6: Try other scenarios such as HIGH BETA or NOISY ENV to compare frequency differences.",
                    "Step 7: Click START UDP whenever you want to stream real-time features to Unity 3D."
                ],
                156,
                tag="7 Simple Steps",
                accent_color=COLOR_PRIMARY_ACCENT,
            )
            draw_card_box(
                "Essential Keyboard Shortcuts",
                [
                    "[1] - [8] : Instantly switch between the 8 simulation scenarios",
                    "[SPACE]   : Pause or Resume the simulation in real time",
                    "[R]       : Reset the simulation back to the REST scenario baseline",
                    "[U]       : Toggle UDP streaming broadcast to 127.0.0.1:5005",
                    "[D]       : Open or close the Engineering Debug Telemetry overlay",
                    "[V] / [L] : Switch 3D anatomical brain view between Lateral and Oblique",
                    "[H] / [F1]: Open or close this Help Centre modal at any time"
                ],
                154,
                tag="Hotkeys",
                accent_color=COLOR_EMERALD,
            )

        elif tab_id == "UNDERSTANDING":
            write_heading("Understanding Every Panel on Your Screen")
            draw_card_box(
                "3D Anatomical Brain Reference (Top Left)",
                [
                    "This is a realistic 3D anatomical model of the human brain from the Allen Brain Atlas.",
                    "It helps us visualize the gyri and structure of the cerebral cortex.",
                    "It is a structural reference model, not a map of real-time electrical source locations."
                ],
                74,
                tag="Anatomy",
                accent_color=COLOR_AMBER_HIGHLIGHT,
            )
            draw_card_box(
                "10-20 Scalp Electrode Schematic (Bottom Left)",
                [
                    "This diagram shows the 4 simulated electrode positions on the scalp: Fp1, Fp2, C3, and O1.",
                    "Expanding rings pulse in sync with the instantaneous activity of each electrode.",
                    "Fp1 / Fp2: Frontal channels  |  C3: Motor cortex channel  |  O1: Visual cortex channel"
                ],
                74,
                tag="Electrodes",
                accent_color=COLOR_PRIMARY_ACCENT,
            )
            draw_card_box(
                "Live EEG Signal Monitor (Center)",
                [
                    "These 4 moving lines show simulated electrical voltages changing over time at each electrode.",
                    "RAW mode: Shows unconditioned synthetic signals directly from the generator.",
                    "FILTERED mode: Shows signals after 0.5–45 Hz Butterworth filtering and 50 Hz mains removal."
                ],
                74,
                tag="Oscilloscope",
                accent_color=COLOR_LUMINOUS_ORANGE,
            )
            draw_card_box(
                "Welch PSD & Band Spectral Power (Right)",
                [
                    "Welch PSD: A chart showing how signal power is spread across frequencies from 0 to 45 Hz.",
                    "Band Cards: Display power in microvolts squared (µV²) and percentage share for each band.",
                    "Signal Summary: Shows total power and the calculated Fast/Slow Activity Index."
                ],
                74,
                tag="Frequency Domain",
                accent_color=COLOR_WARM_ORANGE,
            )

        elif tab_id == "FREQUENCY_BANDS":
            write_heading("Understanding the Four EEG Frequency Bands")
            draw_card_box(
                "DELTA (δ) — 0.5 to 4.0 Hz",
                [
                    "Very slow electrical rhythms with large wave cycles.",
                    "In physical biology, delta waves are most prominent during deep, dreamless slow-wave sleep.",
                    "In this simulator, high delta can also represent low-frequency motion or artifact disturbances."
                ],
                74,
                tag="0.5–4 Hz",
                accent_color=BAND_COLORS["delta"],
            )
            draw_card_box(
                "THETA (θ) — 4.0 to 8.0 Hz",
                [
                    "Slow electrical rhythms slightly faster than delta.",
                    "Observed during relaxed, meditative, or drowsy transitions in human brainwave studies.",
                    "In this simulator, select the HIGH THETA scenario to observe a prominent theta peak."
                ],
                74,
                tag="4–8 Hz",
                accent_color=BAND_COLORS["theta"],
            )
            draw_card_box(
                "ALPHA (α) — 8.0 to 13.0 Hz",
                [
                    "The classic Berger rhythm; the most famous and distinct oscillation in EEG science.",
                    "Naturally produced over the visual cortex (O1) during relaxed wakefulness with eyes closed.",
                    "Watch the 10 Hz peak surge prominently in the Welch PSD when HIGH ALPHA is selected."
                ],
                74,
                tag="8–13 Hz",
                accent_color=BAND_COLORS["alpha"],
            )
            draw_card_box(
                "BETA (β) — 13.0 to 30.0 Hz",
                [
                    "Faster, low-amplitude electrical oscillations.",
                    "Typically associated with active sensorimotor processing and mental alertness.",
                    "Select HIGH BETA to observe increased fast oscillations over the motor cortex (C3)."
                ],
                74,
                tag="13–30 Hz",
                accent_color=BAND_COLORS["beta"],
            )
            draw_card_box(
                "Absolute Power vs Relative Percentage",
                [
                    "Absolute Power (µV²): The actual measured energy contained inside that frequency range.",
                    "Relative Percentage (%): That band's share of total measured band power.",
                    "Note: These are scientific signal metrics, not direct measures of thought or emotion."
                ],
                74,
                tag="Interpretation",
                accent_color=COLOR_AMBER_HIGHLIGHT,
            )

        elif tab_id == "SCENARIOS":
            write_heading("Simulation Scenario Guide")
            scenarios_data = [
                ("REST", "Creates a calm resting baseline signal with balanced alpha (25 µV) and minimal noise (5 µV).", "Use as baseline before testing other scenarios."),
                ("HIGH ALPHA", "Surges the 10 Hz alpha rhythm to 55 µV, visible as rhythmic waves in O1 and a tall PSD peak.", "Tests alpha-triggered emission shaders in Unity."),
                ("HIGH BETA", "Increases sensorimotor beta oscillations (20 Hz) to 22 µV, producing fast ripple waveforms in C3.", "Tests beta-driven procedural creation speed in Unity."),
                ("HIGH THETA", "Elevates 6 Hz slow waves to 30 µV, particularly in frontal leads Fp1 and Fp2.", "Tests theta-dominated state detection."),
                ("NOISY ENV", "Adds heavy wideband Gaussian noise (20 µV) and strong 50 Hz powerline hum (15 µV).", "Demonstrates the effectiveness of Butterworth and Notch filtering."),
                ("MOTION ART", "Injects sudden high-amplitude ocular blinks and head movement voltage swings.", "Tests artifact rejection and threshold stability in BCI logic."),
                ("SIGNAL LOSS", "Simulates loose lead contact or disconnection, dropping signals below 2 µV.", "Tests system fault detection and flatline handling."),
                ("CUSTOM", "Unlocks all 7 continuous parameter sliders for completely independent manual adjustment.", "Enables custom edge-case testing with precise microvolt control.")
            ]
            for s_name, s_desc, s_use in scenarios_data:
                draw_card_box(
                    s_name,
                    [
                        s_desc,
                        f"Target Testing: {s_use}"
                    ],
                    56,
                    tag="Scenario Preset",
                    accent_color=COLOR_PRIMARY_ACCENT if s_name == "CUSTOM" else COLOR_AMBER_HIGHLIGHT,
                )

        elif tab_id == "CUSTOM_PARAMS":
            write_heading("Independent Custom Parameter Controls")
            draw_card_box(
                "How to Use Custom Parameter Sliders",
                [
                    "1. Click the CUSTOM button in the Scenario Laboratory at the bottom of the screen.",
                    "2. Drag any of the 7 sliders with your mouse to adjust its value in real time.",
                    "3. Notice that each slider operates strictly independently — other stored values never change.",
                    "4. Notice: Relative percentages change naturally because total power changes. That is correct math!"
                ],
                88,
                tag="Instructions",
                accent_color=COLOR_PRIMARY_ACCENT,
            )
            params_data = [
                ("Alpha Amplitude", "0.0 to 80.0 µV", "Controls the strength of the 10 Hz alpha rhythm. Watch the O1 trace and the Alpha card."),
                ("Beta Amplitude", "0.0 to 50.0 µV", "Controls 20 Hz fast sensorimotor activity. Watch the C3 trace and the Beta card."),
                ("Theta Amplitude", "0.0 to 60.0 µV", "Controls 6 Hz slow oscillations across frontal electrodes."),
                ("Delta Amplitude", "0.0 to 50.0 µV", "Controls 2 Hz very slow wave amplitude."),
                ("Noise Floor", "0.0 to 35.0 µV", "Controls random broadband background sensor noise."),
                ("50 Hz Mains", "0.0 to 40.0 µV", "Adds sinusoidal powerline interference. Switch between RAW and FILTERED to see the notch filter."),
                ("Artifact Multiplier", "0.0 to 3.0x", "Scales the amplitude of intermittent ocular blinks and movement artifacts.")
            ]
            for p_name, p_range, p_desc in params_data:
                draw_card_box(
                    p_name,
                    [
                        f"Range: {p_range}",
                        p_desc
                    ],
                    54,
                    tag=p_range,
                    accent_color=COLOR_WARM_PALE,
                )

        elif tab_id == "CONNECTING_UNITY":
            write_heading("Connecting to Unity 3D via Local UDP")
            draw_card_box(
                "How Communication Works",
                [
                    "The EEG simulator streams calculated signal features across your computer over local UDP.",
                    "Network Host: 127.0.0.1 (Localhost)  |  Target Port: 5005  |  Rate: 20 packets per second",
                    "Click START UDP in the control dock to begin streaming; click STOP UDP to pause transmission."
                ],
                74,
                tag="UDP 5005",
                accent_color=COLOR_EMERALD,
            )
            draw_card_box(
                "Signal Flow Architecture",
                [
                    "[ EEG Simulator ]  ───(UDP 127.0.0.1:5005)───>  [ Unity UDP Receiver ]",
                    "                                                            |",
                    "                                                            ▼",
                    "[ 3D Object Spawner ]  <───  [ Procedural Material ]  <───  [ Feature Mapper ]",
                    "• Beta Power  -->  Spawns geometric primitives and scales kinematic rotation rate",
                    "• Alpha Power -->  Modulates procedural glow shaders and emission bloom brightness"
                ],
                126,
                tag="Architecture Flow",
                accent_color=COLOR_PRIMARY_ACCENT,
            )
            draw_card_box(
                "How to Verify Transmission",
                [
                    "1. Click the START UDP button in the EEG simulator bottom panel.",
                    "2. The status pill in the top header will switch to a green indicator: UDP: ACTIVE.",
                    "3. The bottom status bar shows the packet counter incrementing (Packets: 120...).",
                    "4. Open the Unity project and press Play. The Unity console will log connected packets."
                ],
                94,
                tag="Verification",
                accent_color=COLOR_AMBER_HIGHLIGHT,
            )
            draw_card_box(
                "Developer Packet Schema (Formatted JSON)",
                [
                    '{\n  "timestamp": 1795208542.12,  "sampling_rate": 256,\n  "channels": ["Fp1", "Fp2", "C3", "O1"],\n  "channel_activities": {"Fp1": 0.35, "Fp2": 0.34, "C3": 0.28, "O1": 0.72},\n  "band_powers": {"delta": 210.5, "theta": 265.1, "alpha": 1820.4, "beta": 85.2},\n  "relative_powers": {"delta": 0.088, "theta": 0.111, "alpha": 0.765, "beta": 0.036},\n  "activity_index": 0.796,  "scenario": "HIGH ALPHA"\n}'
                ],
                130,
                tag="JSON Schema",
                accent_color=COLOR_WARM_PALE,
            )

        elif tab_id == "GLOSSARY":
            write_heading("Plain English Neuroscience & BCI Glossary")
            terms = [
                ("Hertz (Hz)", "A unit of frequency measuring how many times a cycle repeats per second. In this app, signals are sampled at 256 Hz."),
                ("Microvolt (µV)", "One millionth of a volt (0.000001 V). Human EEG signals are tiny electrical potentials measured in microvolts."),
                ("Microvolt Squared (µV²)", "A standard mathematical unit representing the electrical power or energy contained inside a frequency band."),
                ("Power Spectral Density (PSD)", "A graph showing how much electrical power exists at every frequency between 0 and 45 Hz."),
                ("Welch Periodogram", "A mathematical technique that splits signals into overlapping segments to calculate a clean frequency spectrum."),
                ("Relative Power (%)", "The percentage proportion of total power that belongs to a specific frequency band."),
                ("Activity Index", "A ratio calculated as Fast Power divided by Slow Power: (Alpha + Beta) / (Delta + Theta). Not a cognitive score."),
                ("UDP (User Datagram Protocol)", "A fast, lightweight network protocol used to send data packets between this simulator and Unity."),
                ("10–20 System", "The globally standardized scientific method for placing EEG recording electrodes across the human scalp.")
            ]
            for term, defn in terms:
                draw_card_box(
                    term,
                    [defn],
                    48,
                    tag="Term",
                    accent_color=COLOR_WARM_PALE,
                )

        # Update maximum scroll boundary based on total drawn height
        total_content_height = max_y - (rect.top - self.scroll_y)
        self._max_scroll = max(0, total_content_height - rect.height + 40)
