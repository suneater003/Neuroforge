"""
Anatomical Brain Reference and 10-20 Scalp Electrode Visualization Module.
Terracotta Neural Studio Design System — Inspired by NeuroFlow & BrainMed+.

Features two distinct, biologically separated visual components:
1. 3D Anatomical Brain Reference Model:
   - High-resolution real 3D anatomical renders from the Allen Brain Atlas (NIH 3DPX-020960).
   - Natural anatomical shading with visible cortical gyri and sulcal folds.
   - Warm radial ambient glow behind the anatomical brain.
   - Interactive toggle between LATERAL VIEW and OBLIQUE VIEW.
   - Explicit disclaimer: Structural anatomical reference — not cortical source localization.

2. Separate 10-20 Scalp Electrode Schematic:
   - Distinct scalp-position diagram (Fp1, Fp2, C3, O1).
   - Dynamic animated activity pulse rings and live voltage telemetry.
   - Scientifically neutral band-power readouts (Delta, Theta, Alpha, Beta) and Activity Index.
   - Unity 3D parameter modulation mapping explanation.
"""

import math
import os
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import pygame

from config import (
    BAND_COLORS,
    BANDS,
    CHANNEL_COLORS,
    CHANNEL_NAMES,
    COLOR_AMBER,
    COLOR_CYAN,
    COLOR_EMERALD,
    COLOR_GRID_LINE,
    COLOR_PANEL_ALT,
    COLOR_PANEL_BG,
    COLOR_PANEL_BORDER,
    COLOR_PRIMARY_ACCENT,
    COLOR_ROSE,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    DISCLAIMER_TEXT,
    ELECTRODE_POSITIONS,
    NUM_CHANNELS,
    VIS_LEGEND_TEXT,
)
from dashboard_ui import (
    COLOR_AMBER_HIGHLIGHT,
    COLOR_BURNT_ORANGE,
    COLOR_ESPRESSO,
    COLOR_LUMINOUS_ORANGE,
    COLOR_PRIMARY_TEXT,
    COLOR_TERRACOTTA,
    COLOR_WARM_ORANGE,
    COLOR_WARM_PALE,
    draw_glass_panel,
    draw_card,
    get_radial_glow,
)


class PulseRing:
    """Animated concentric expansion ring emitted by active electrodes."""

    def __init__(self, x: float, y: float, color: Tuple[int, int, int], max_radius: float = 28.0) -> None:
        self.x = x
        self.y = y
        self.color = color
        self.radius = 3.0
        self.max_radius = max(8.0, max_radius)
        self.alpha = 220.0
        self.alive = True

    def update(self, dt: float) -> None:
        speed = 32.0  # px/s
        self.radius += speed * dt
        self.alpha -= (220.0 / (self.max_radius / speed)) * dt
        if self.radius >= self.max_radius or self.alpha <= 5.0:
            self.alive = False

    def draw(self, surface: pygame.Surface) -> None:
        if not self.alive or self.alpha <= 0:
            return
        r = int(self.radius)
        if r < 1:
            return
        ring_surf = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
        ring_color = (*self.color, int(max(0, min(255, self.alpha))))
        pygame.draw.circle(ring_surf, ring_color, (r + 2, r + 2), r, width=2)
        surface.blit(ring_surf, (int(self.x - r - 2), int(self.y - r - 2)))


class BrainVisualization:
    """Combines real 3D anatomical brain reference with separate 10-20 scalp topography."""

    def __init__(self, rect: pygame.Rect) -> None:
        self.rect = rect
        self.pulses: List[PulseRing] = []
        self._pulse_timers: List[float] = [0.0] * NUM_CHANNELS
        self._time: float = 0.0

        # View switching state: 'LATERAL' or 'OBLIQUE'
        self.current_view: str = "LATERAL"
        self.btn_toggle_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        # Asset loading state
        self._assets_loaded: bool = False
        self._load_error: bool = False
        self._raw_lateral: Optional[pygame.Surface] = None
        self._raw_oblique: Optional[pygame.Surface] = None

        # Cropped bounding boxes for tighter containment (discard empty lateral/oblique transparent margins)
        self._crop_lateral: pygame.Rect = pygame.Rect(63, 115, 908, 811)
        self._crop_oblique: pygame.Rect = pygame.Rect(68, 112, 863, 745)

        # Rescaling cache
        self._cached_rect_size: Optional[Tuple[int, int]] = None
        self._scaled_lateral: Optional[pygame.Surface] = None
        self._scaled_oblique: Optional[pygame.Surface] = None
        self._brain_blit_pos: Tuple[int, int] = (0, 0)
        self._brain_glow_cache: Dict[Tuple[int, int, Tuple[int, int, int], int], pygame.Surface] = {}

        # Subcard bounding boxes
        self.rect_brain_card: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self.rect_scalp_card: pygame.Rect = pygame.Rect(0, 0, 0, 0)

        # Responsive layout & typography properties
        self.scale_f: float = 1.0
        self._brain_header_h: int = 54
        self._brain_footer_h: int = 24
        self._brain_avail_size: Tuple[int, int] = (260, 160)
        self._init_default_fonts()

        # Scalp schematic normalized positions (10-20 head outline)
        # Scalp leads: Fp1 (left front), Fp2 (right front), C3 (left central), O1 (left occipital)
        self._scalp_leads = {
            "Fp1": (0.34, 0.24),
            "Fp2": (0.66, 0.24),
            "C3": (0.32, 0.50),
            "O1": (0.36, 0.78),
        }

    def _init_default_fonts(self) -> None:
        self.font_title = pygame.font.SysFont("Segoe UI, Arial", 12, bold=True)
        self.font_sub = pygame.font.SysFont("Segoe UI, Arial", 10)
        self.font_tag = pygame.font.SysFont("Segoe UI, Arial", 10)
        self.font_btn = pygame.font.SysFont("Segoe UI, Arial", 10, bold=True)
        self.font_electrode = pygame.font.SysFont("Segoe UI, Arial", 11, bold=True)
        self.font_telemetry = pygame.font.SysFont("Segoe UI, Arial", 10)
        self.font_disclaimer = pygame.font.SysFont("Segoe UI, Arial", 9)

    def set_rect(self, rect: pygame.Rect) -> None:
        self.rect = rect
        self._cached_rect_size = None
        self._brain_glow_cache.clear()
        self._update_cache()

    @staticmethod
    def _get_alpha_bbox(surf: pygame.Surface, pad: int = 12) -> pygame.Rect:
        """Find exact non-transparent bounding box using Pygame's native get_bounding_rect() with safety padding."""
        bbox = surf.get_bounding_rect()
        if bbox.width == 0 or bbox.height == 0:
            return surf.get_rect()
        x = max(0, bbox.x - pad)
        y = max(0, bbox.y - pad)
        w = min(surf.get_width() - x, bbox.width + 2 * pad)
        h = min(surf.get_height() - y, bbox.height + 2 * pad)
        return pygame.Rect(x, y, w, h)

    def _locate_asset(self, relative_path: str) -> Optional[str]:
        current_dir = os.path.dirname(os.path.abspath(__file__))
        root_dir = os.path.dirname(current_dir)
        candidates = [
            os.path.join(root_dir, relative_path),
            os.path.join(current_dir, relative_path),
            os.path.join(os.getcwd(), relative_path),
            relative_path,
        ]
        for c in candidates:
            if os.path.exists(c):
                return c
        return None

    def _load_assets(self) -> None:
        if self._assets_loaded or self._load_error:
            return

        try:
            lat_path = self._locate_asset(os.path.join("assets", "anatomy", "previews", "brain", "brain_lateral.png"))
            obl_path = self._locate_asset(os.path.join("assets", "anatomy", "previews", "brain", "brain_oblique.png"))

            if not (lat_path and obl_path):
                print("[WARN] BrainVisualization: One or more anatomical brain assets missing. Falling back to vector.")
                self._load_error = True
                return

            full_lat = pygame.image.load(lat_path).convert_alpha()
            full_obl = pygame.image.load(obl_path).convert_alpha()

            self._crop_lateral = self._get_alpha_bbox(full_lat, pad=12)
            self._crop_oblique = self._get_alpha_bbox(full_obl, pad=12)

            self._raw_lateral = full_lat.subsurface(self._crop_lateral).copy()
            self._raw_oblique = full_obl.subsurface(self._crop_oblique).copy()

            self._assets_loaded = True
            self._cached_rect_size = None
            print("[INIT] BrainVisualization: 3D anatomical brain assets loaded without clipping.")

        except Exception as e:
            print(f"[ERROR] BrainVisualization: Failed to load anatomical brain assets: {e}")
            self._load_error = True

    def toggle_view(self) -> None:
        """Switch between LATERAL and OBLIQUE anatomical views."""
        self.current_view = "OBLIQUE" if self.current_view == "LATERAL" else "LATERAL"

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Handle mouse clicks on the view toggle button or keyboard shortcuts."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.btn_toggle_rect.collidepoint(event.pos):
                self.toggle_view()
                return True
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_v, pygame.K_l, pygame.K_o):
                self.toggle_view()
                return True
        return False

    def _update_cache(self) -> None:
        """Partition rect into Brain Card (top) and Scalp Card (bottom), compute responsive typography, and smoothscale brain renders."""
        current_size = (self.rect.width, self.rect.height)
        if current_size == self._cached_rect_size:
            return

        gap = 8
        # Partition vertically: ~48% top for Brain Reference, ~52% bottom for 10-20 Scalp Map
        brain_h = int(self.rect.height * 0.48)
        scalp_h = self.rect.height - brain_h - gap

        self.rect_brain_card = pygame.Rect(self.rect.x, self.rect.y, self.rect.width, brain_h)
        self.rect_scalp_card = pygame.Rect(self.rect.x, self.rect_brain_card.bottom + gap, self.rect.width, scalp_h)

        # Responsive scaling factor based on container dimensions
        w_ratio = self.rect.width / 280.0
        h_ratio = self.rect.height / 480.0
        self.scale_f = max(0.95, min(1.65, 0.6 * w_ratio + 0.4 * h_ratio))

        # Dynamic responsive fonts
        pt_title = max(11, min(16, int(11.5 * self.scale_f)))
        pt_sub = max(10, min(13, int(10.0 * self.scale_f)))
        pt_tag = max(10, min(13, int(10.0 * self.scale_f)))
        pt_btn = max(10, min(13, int(9.5 * self.scale_f)))
        pt_lead = max(11, min(15, int(11.0 * self.scale_f)))
        pt_telemetry = max(9, min(13, int(9.5 * self.scale_f)))
        pt_disclaimer = max(9, min(12, int(9.0 * self.scale_f)))

        self.font_title = pygame.font.SysFont("Segoe UI, Arial", pt_title, bold=True)
        self.font_sub = pygame.font.SysFont("Segoe UI, Arial", pt_sub)
        self.font_tag = pygame.font.SysFont("Segoe UI, Arial", pt_tag)
        self.font_btn = pygame.font.SysFont("Segoe UI, Arial", pt_btn, bold=True)
        self.font_electrode = pygame.font.SysFont("Segoe UI, Arial", pt_lead, bold=True)
        self.font_telemetry = pygame.font.SysFont("Segoe UI, Arial", pt_telemetry)
        self.font_disclaimer = pygame.font.SysFont("Segoe UI, Arial", pt_disclaimer)

        # Toggle button inside brain card header
        btn_w = max(86, int(90 * self.scale_f))
        btn_h = max(22, int(24 * self.scale_f))
        self.btn_toggle_rect = pygame.Rect(
            self.rect_brain_card.right - btn_w - 8,
            self.rect_brain_card.y + 7,
            btn_w,
            btn_h,
        )

        # Ensure title font does not collide with toggle button
        max_title_w = self.btn_toggle_rect.left - self.rect_brain_card.x - 14
        while pt_title > 10 and self.font_title.size("ANATOMICAL BRAIN REFERENCE")[0] > max_title_w:
            pt_title -= 1
            self.font_title = pygame.font.SysFont("Segoe UI, Arial", pt_title, bold=True)

        # Dynamic header and footer heights for brain render container
        header_h = 7 + self.font_title.get_height() + 2 + self.font_sub.get_height() + 2 + self.font_tag.get_height() + 6
        footer_h = self.font_disclaimer.get_height() + 10

        self._brain_header_h = header_h
        self._brain_footer_h = footer_h

        pad_x = 10
        avail_w = max(30, self.rect_brain_card.width - 2 * pad_x)
        avail_h = max(30, self.rect_brain_card.height - header_h - footer_h)
        self._brain_avail_size = (avail_w, avail_h)

        if self._assets_loaded and self._raw_lateral is not None and self._raw_oblique is not None:
            # Lateral view scaling (fits tightly without empty transparent borders)
            lat_w, lat_h = self._raw_lateral.get_size()
            scale_lat = min(avail_w / float(lat_w), avail_h / float(lat_h))
            tw_lat = max(10, int(lat_w * scale_lat))
            th_lat = max(10, int(lat_h * scale_lat))
            self._scaled_lateral = pygame.transform.smoothscale(self._raw_lateral, (tw_lat, th_lat))

            # Oblique view scaling
            obl_w, obl_h = self._raw_oblique.get_size()
            scale_obl = min(avail_w / float(obl_w), avail_h / float(obl_h))
            tw_obl = max(10, int(obl_w * scale_obl))
            th_obl = max(10, int(obl_h * scale_obl))
            self._scaled_oblique = pygame.transform.smoothscale(self._raw_oblique, (tw_obl, th_obl))

        self._cached_rect_size = current_size

    def update(self, dt: float, channel_activities: np.ndarray) -> None:
        """Update pulse wave animations on the 10-20 scalp schematic."""
        self._time += dt

        for p in self.pulses:
            p.update(dt)
        self.pulses = [p for p in self.pulses if p.alive]

        # Trigger new pulse waves periodically, proportional to channel activity
        for i, ch_name in enumerate(CHANNEL_NAMES):
            act = float(channel_activities[i])
            self._pulse_timers[i] += dt
            trigger_interval = max(0.25, 1.4 - act * 1.1)
            if self._pulse_timers[i] >= trigger_interval:
                self._pulse_timers[i] = 0.0
                px, py = self._get_scalp_pixel(ch_name)
                color = CHANNEL_COLORS[i]
                max_r = 16.0 + act * 18.0
                self.pulses.append(PulseRing(px, py, color, max_radius=max_r))

    def _get_scalp_pixel(self, ch_name: str) -> Tuple[int, int]:
        """Convert normalized scalp lead position to pixel coordinate inside the scalp card."""
        s_rect = self.rect_scalp_card
        # getattr defaults are evaluated eagerly; build fallback fonts only when missing
        # (previously two SysFont objects were constructed on every call, ~4 ms/frame).
        f_title = getattr(self, "font_title", None) or pygame.font.SysFont("Segoe UI, Arial", 12)
        f_tel = getattr(self, "font_telemetry", None) or pygame.font.SysFont("Segoe UI, Arial", 10)

        header_h = 7 + f_title.get_height() + 8
        line_spacing = max(15, int(f_tel.get_height() + 4))
        footer_h = line_spacing * 3 + 12
        avail_w = max(40, s_rect.width - 24)
        avail_h = max(40, s_rect.height - header_h - footer_h)

        # Preserve circular/oval aspect ratio for head schematic
        aspect = 0.88  # width / height
        if avail_w / max(1, avail_h) > aspect:
            box_h = avail_h
            box_w = box_h * aspect
        else:
            box_w = avail_w
            box_h = box_w / aspect

        box_x = s_rect.left + 12 + (avail_w - box_w) / 2.0
        box_y = s_rect.top + header_h + (avail_h - box_h) / 2.0

        norm_pos = self._scalp_leads.get(ch_name, (0.5, 0.5))
        px = int(box_x + norm_pos[0] * box_w)
        py = int(box_y + norm_pos[1] * box_h)
        return px, py

    def draw(
        self,
        surface: pygame.Surface,
        channel_activities: np.ndarray,
        channel_voltages: np.ndarray,
        font_main: pygame.font.Font,
        font_small: pygame.font.Font,
        metrics: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Master draw tick rendering Brain Reference Card and Scalp Topography Card."""
        if not self._assets_loaded and not self._load_error:
            self._load_assets()

        self._update_cache()

        clip_rect = surface.get_clip()
        surface.set_clip(self.rect)

        # 1. TOP CARD: 3D Anatomical Brain Reference
        self._draw_brain_reference_card(surface, font_main, font_small)

        # 2. BOTTOM CARD: 10-20 Scalp Electrode Topography & Telemetry
        self._draw_scalp_topography_card(
            surface, channel_activities, channel_voltages, font_main, font_small, metrics
        )

        surface.set_clip(clip_rect)

    def _draw_brain_reference_card(
        self,
        surface: pygame.Surface,
        font_main: pygame.font.Font,
        font_small: pygame.font.Font,
    ) -> None:
        b_rect = self.rect_brain_card
        draw_glass_panel(
            surface,
            b_rect,
            col_top=(22, 20, 26),
            col_bot=(12, 12, 17),
            col_border=(52, 56, 66),
            border_radius=6,
            alpha=208,
        )

        y_cursor = b_rect.y + 7

        # 1. Card Header Title
        title_surf = self.font_title.render("ANATOMICAL BRAIN REFERENCE", True, COLOR_PRIMARY_TEXT)
        surface.blit(title_surf, (b_rect.x + 10, y_cursor))
        y_cursor += self.font_title.get_height() + 2

        # 2. Subtitle with enhanced visibility
        sub_surf = self.font_sub.render("Allen Brain Atlas (NIH 3DPX-020960)", True, COLOR_WARM_PALE)
        surface.blit(sub_surf, (b_rect.x + 10, y_cursor))
        y_cursor += self.font_sub.get_height() + 2

        # 3. View Toggle Button (Header Right)
        is_lat = self.current_view == "LATERAL"
        btn_text = "[OBLIQUE (V)]" if is_lat else "[LATERAL (V)]"
        btn_col_top = (48, 22, 18) if is_lat else (68, 28, 22)
        draw_glass_panel(
            surface,
            self.btn_toggle_rect,
            col_top=btn_col_top,
            col_bot=(24, 12, 11),
            col_border=(72, 58, 52),
            border_radius=4,
            alpha=218,
            shadow=False,
        )
        btn_lbl = self.font_btn.render(btn_text, True, COLOR_WARM_PALE)
        surface.blit(
            btn_lbl,
            (
                self.btn_toggle_rect.centerx - btn_lbl.get_width() // 2,
                self.btn_toggle_rect.centery - btn_lbl.get_height() // 2,
            ),
        )

        # 4. View Label Tag (Header Line 3)
        view_tag = "VIEW: LATERAL (Cerebral Cortex & Gyri)" if is_lat else "VIEW: OBLIQUE (Anterolateral 3D Volume)"
        tag_surf = self.font_tag.render(view_tag, True, COLOR_LUMINOUS_ORANGE)
        surface.blit(tag_surf, (b_rect.x + 10, y_cursor))

        # 5. Centered 3D Anatomical Render with subtle, broad diffuse ambient glow (zero hard edge, zero orb)
        header_h = getattr(self, "_brain_header_h", 54)
        avail_w, avail_h = getattr(self, "_brain_avail_size", (b_rect.width - 20, b_rect.height - header_h - 24))

        active_surf = self._scaled_lateral if is_lat else self._scaled_oblique
        if active_surf is not None:
            sw, sh = active_surf.get_size()
            bx = b_rect.x + 10 + (avail_w - sw) // 2
            by = b_rect.y + header_h + (avail_h - sh) // 2

            # Environmental illumination only: two weak, offset cached fields
            # prevent the single centered terracotta orb effect.
            glow_w = max(int(avail_w * 1.72), sw + 128)
            glow_h = max(int(avail_h * 1.58), sh + 96)
            glow_key = (glow_w, glow_h, (85, 32, 20), 5)
            ambient = self._brain_glow_cache.get(glow_key)
            if ambient is None:
                ambient = get_radial_glow(glow_w, glow_h, (85, 32, 20), max_alpha=5)
                self._brain_glow_cache[glow_key] = ambient
            surface.blit(
                ambient,
                (bx + sw // 2 - glow_w // 2 - int(sw * 0.08), by + sh // 2 - glow_h // 2 + int(sh * 0.10)),
            )

            reflection_key = (max(4, glow_w // 2), max(4, glow_h // 2), (195, 74, 32), 3)
            reflection = self._brain_glow_cache.get(reflection_key)
            if reflection is None:
                reflection = get_radial_glow(reflection_key[0], reflection_key[1], reflection_key[2], max_alpha=reflection_key[3])
                self._brain_glow_cache[reflection_key] = reflection
            surface.blit(
                reflection,
                (bx + sw // 2 - reflection.get_width() // 2 - int(sw * 0.16), by + sh // 2 - reflection.get_height() // 2 + int(sh * 0.14)),
            )

            # Blit pristine high-resolution anatomical model (natural white/neutral gyral shading)
            surface.blit(active_surf, (bx, by))

        # 6. Disclaimer Footer inside Brain Card
        full_disc = "Structural Reference Model • Not a Cortical Source Localization Map"
        short_disc = "Structural Reference • Non-localization Model"
        disc_str = full_disc if self.font_disclaimer.size(full_disc)[0] <= b_rect.width - 20 else short_disc
        disc_surf = self.font_disclaimer.render(disc_str, True, COLOR_TEXT_MUTED)
        disc_y = b_rect.bottom - self.font_disclaimer.get_height() - 6
        surface.blit(disc_surf, (b_rect.x + 10, disc_y))

    def _draw_scalp_topography_card(
        self,
        surface: pygame.Surface,
        channel_activities: np.ndarray,
        channel_voltages: np.ndarray,
        font_main: pygame.font.Font,
        font_small: pygame.font.Font,
        metrics: Optional[Dict[str, Any]],
    ) -> None:
        s_rect = self.rect_scalp_card
        draw_glass_panel(
            surface,
            s_rect,
            col_top=(16, 17, 24),
            col_bot=(10, 12, 18),
            col_border=(52, 56, 66),
            border_radius=6,
            alpha=206,
        )

        # 1. Card Header
        title_surf = self.font_title.render("SCALP ELECTRODE SCHEMATIC (10-20)", True, COLOR_PRIMARY_TEXT)
        surface.blit(title_surf, (s_rect.x + 10, s_rect.y + 7))

        mode_badge = self.font_btn.render("4-CHANNEL", True, COLOR_PRIMARY_ACCENT)
        surface.blit(mode_badge, (s_rect.right - mode_badge.get_width() - 10, s_rect.y + 7))

        # 2. Scalp Schematic Geometry
        header_h = 7 + self.font_title.get_height() + 8
        line_spacing = max(15, int(self.font_telemetry.get_height() + 4))
        footer_h = line_spacing * 3 + 12
        avail_w = max(40, s_rect.width - 24)
        avail_h = max(40, s_rect.height - header_h - footer_h)
        aspect = 0.88
        if avail_w / max(1, avail_h) > aspect:
            box_h = avail_h
            box_w = box_h * aspect
        else:
            box_w = avail_w
            box_h = box_w / aspect

        box_x = s_rect.left + 12 + (avail_w - box_w) / 2.0
        box_y = s_rect.top + header_h + (avail_h - box_h) / 2.0

        # Draw Head / Scalp Outline (Oval with Nose/Nasion and Ears)
        head_rect = pygame.Rect(box_x, box_y, box_w, box_h)
        pygame.draw.ellipse(surface, COLOR_ESPRESSO, head_rect)
        pygame.draw.ellipse(surface, COLOR_TERRACOTTA, head_rect, width=2)

        # Nose / Nasion (Top triangle pointing upward)
        nose_w = max(6, int(box_w * 0.08))
        nose_h = max(6, int(box_h * 0.06))
        nose_pts = [
            (head_rect.centerx - nose_w, head_rect.top + 2),
            (head_rect.centerx, head_rect.top - nose_h),
            (head_rect.centerx + nose_w, head_rect.top + 2),
        ]
        pygame.draw.polygon(surface, COLOR_TERRACOTTA, nose_pts, width=2)

        # Left / Right Ears (Lateral arcs)
        ear_w = max(4, int(box_w * 0.05))
        ear_h = max(10, int(box_h * 0.16))
        pygame.draw.arc(surface, COLOR_TERRACOTTA, (head_rect.left - ear_w + 1, head_rect.centery - ear_h // 2, ear_w * 2, ear_h), 1.57, 4.71, width=2)
        pygame.draw.arc(surface, COLOR_TERRACOTTA, (head_rect.right - ear_w - 1, head_rect.centery - ear_h // 2, ear_w * 2, ear_h), -1.57, 1.57, width=2)

        # Subtle 10-20 reference meridians (Sagittal and Coronal axes)
        pygame.draw.line(surface, (60, 22, 16), (head_rect.centerx, head_rect.top + 6), (head_rect.centerx, head_rect.bottom - 6), 1)
        pygame.draw.line(surface, (60, 22, 16), (head_rect.left + 6, head_rect.centery), (head_rect.right - 6, head_rect.centery), 1)

        # Render Pulse Rings on Scalp
        for pulse in self.pulses:
            pulse.draw(surface)

        # Render 4 Lead Electrodes
        for i, ch_name in enumerate(CHANNEL_NAMES):
            px, py = self._get_scalp_pixel(ch_name)
            act = float(channel_activities[i])
            volt = float(channel_voltages[i])
            col = CHANNEL_COLORS[i]

            # Dynamic Outer Glow Halo
            halo_r = int(6 + act * 10)
            halo_surf = pygame.Surface((halo_r * 2 + 4, halo_r * 2 + 4), pygame.SRCALPHA)
            halo_alpha = int(45 + act * 155)
            pygame.draw.circle(halo_surf, (*col, halo_alpha), (halo_r + 2, halo_r + 2), halo_r, width=2)
            surface.blit(halo_surf, (px - halo_r - 2, py - halo_r - 2))

            # Core Electrode Marker
            r_marker = max(4, int(5 * self.scale_f))
            pygame.draw.circle(surface, (20, 8, 7), (px, py), r_marker + 1)
            pygame.draw.circle(surface, col, (px, py), r_marker)

            # Lead Label Tag with Adaptive Offset (Prevents Fp1 / Fp2 collision)
            lbl_surf = self.font_electrode.render(
                f"{ch_name}: {volt:+.1f} µV",
                True,
                col if act > 0.25 else COLOR_WARM_PALE,
            )
            lbl_w = lbl_surf.get_width()
            lbl_h = lbl_surf.get_height()

            # Fp1 placed on outer left; Fp2, C3, O1 placed to the right
            if ch_name == "Fp1":
                offset_x = -lbl_w - 8
            else:
                offset_x = 8

            offset_y = -lbl_h // 2
            surface.blit(lbl_surf, (px + offset_x, py + offset_y))

        # Bottom Telemetry & Frequency Band Interpretation Strip
        self._draw_scalp_footer(surface, s_rect, metrics, line_spacing)

    def _draw_scalp_footer(
        self,
        surface: pygame.Surface,
        s_rect: pygame.Rect,
        metrics: Optional[Dict[str, Any]],
        line_spacing: int,
    ) -> None:
        """Display exact frequency band values, Activity Index, and Unity mapping."""
        rel_powers = metrics.get("relative_powers", {}) if metrics else {}
        act_idx = metrics.get("activity_index", 0.5) if metrics else 0.5

        delta_p = rel_powers.get("delta", 0.25) * 100.0
        theta_p = rel_powers.get("theta", 0.25) * 100.0
        alpha_p = rel_powers.get("alpha", 0.25) * 100.0
        beta_p = rel_powers.get("beta", 0.25) * 100.0

        th = self.font_telemetry.get_height()
        line3_y = s_rect.bottom - 8 - th
        line2_y = line3_y - line_spacing
        line1_y = line2_y - line_spacing

        # Line 1: Relative Band Powers (Warm, crisp contrast)
        band_str = (
            f"δ (0.5-4Hz): {delta_p:.0f}%  |  "
            f"θ (4-8Hz): {theta_p:.0f}%  |  "
            f"α (8-13Hz): {alpha_p:.0f}%  |  "
            f"β (13-30Hz): {beta_p:.0f}%"
        )
        if self.font_telemetry.size(band_str)[0] > s_rect.width - 20:
            band_str = f"δ: {delta_p:.0f}% | θ: {theta_p:.0f}% | α: {alpha_p:.0f}% | β: {beta_p:.0f}%"

        surface.blit(self.font_telemetry.render(band_str, True, COLOR_WARM_PALE), (s_rect.x + 10, line1_y))

        # Line 2: Activity Index & Status (Luminous accent)
        act_state = "FOCUSED / ACTIVE" if act_idx > 0.6 else ("RELAXED BASELINE" if act_idx < 0.4 else "NEUTRAL")
        idx_str = f"Fast/Slow Ratio Index: {act_idx:.2f} ({act_state})"
        surface.blit(self.font_telemetry.render(idx_str, True, COLOR_LUMINOUS_ORANGE), (s_rect.x + 10, line2_y))

        # Line 3: Unity Mapping Explanation (Legible terracotta secondary)
        unity_str = "Unity: α -> Deformation  |  β -> Glow & Light  |  Activity -> Speed"
        if self.font_telemetry.size(unity_str)[0] > s_rect.width - 20:
            unity_str = "Unity: α -> Deform  |  β -> Glow/Light"
        surface.blit(self.font_telemetry.render(unity_str, True, COLOR_TEXT_MUTED), (s_rect.x + 10, line3_y))
