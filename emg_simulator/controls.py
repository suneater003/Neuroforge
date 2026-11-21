"""
UI Controls and Interactive Widgets for the EMG Simulation Laboratory.
Emerald Research Studio Design System.
Provides desktop-grade buttons, continuous parameter sliders, and status badges.
"""

from typing import Callable, Optional, Tuple
import pygame

from config import (
    COLOR_CYAN,
    COLOR_EMERALD,
    COLOR_PANEL_ALT,
    COLOR_PANEL_BORDER,
    COLOR_ROSE,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
)
from dashboard_ui import (
    COLOR_PRIMARY_ACCENT,
    COLOR_SECONDARY_ACCENT,
    draw_card,
)


class UIButton:
    """Desktop button with hover, press, active states, gradient card fill, and glowing borders."""

    def __init__(
        self,
        rect: pygame.Rect,
        text: str,
        callback: Optional[Callable[[], None]] = None,
        color_active: Tuple[int, int, int] = COLOR_CYAN,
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
            col_top = (16, 68, 52)
            col_bot = (8, 40, 30)
            border_color = self.color_active
            text_color = COLOR_TEXT_PRIMARY
            glow = self.color_active
        elif self.pressed:
            col_top = (25, 90, 68)
            col_bot = (12, 48, 36)
            border_color = COLOR_PRIMARY_ACCENT
            text_color = COLOR_TEXT_PRIMARY
            glow = COLOR_PRIMARY_ACCENT
        elif self.hovered:
            col_top = (18, 58, 46)
            col_bot = (10, 36, 28)
            border_color = COLOR_SECONDARY_ACCENT
            text_color = COLOR_TEXT_PRIMARY
            glow = None
        else:
            col_top = (11, 42, 36)
            col_bot = (6, 26, 20)
            border_color = COLOR_PANEL_BORDER
            text_color = COLOR_TEXT_SECONDARY
            glow = None

        draw_card(surface, self.rect, col_top, col_bot, border_color, border_radius=4, glow_color=glow)

        text_surf = font.render(self.text, True, text_color)
        tx = self.rect.centerx - text_surf.get_width() // 2
        ty = self.rect.centery - text_surf.get_height() // 2
        surface.blit(text_surf, (tx, ty))


class UISlider:
    """Continuous interactive parameter slider with draggable thumb and live readout."""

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
        pygame.draw.rect(surface, (35, 83, 71), track_rect, width=1, border_radius=3)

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
        thumb_col = (255, 255, 255) if self.dragging else (COLOR_SECONDARY_ACCENT if self.hovered else (180, 230, 200))
        pygame.draw.circle(surface, thumb_col, (thumb_x, self.rect.centery), thumb_radius)
        pygame.draw.circle(surface, (6, 31, 24), (thumb_x, self.rect.centery), thumb_radius, width=2)
