"""
Forearm Muscle Activity Visualization Module — 3D Anatomical Ground Truth.
Emerald Research Studio Design System.

Integrates real high-resolution 3D anatomical musculoskeletal renders:
- LEFT: Anterior view (Volar / Flexor compartment — CH1)
- RIGHT: Posterior view (Dorsal / Extensor compartment — CH2)

Features:
- Dual side-by-side subcards preserving true anatomical proportions (contain fitting).
- Pre-colorized, pixel-aligned dynamic activation masks illuminating with contraction.
- High-performance asset caching: zero per-frame smoothscale or surface allocations.
- Compact factual scientific telemetry readouts (activations, envelopes, classifier state).
- Explicit scientific disclaimer: grouped anatomical illustration, not individual motor unit force.
"""

import math
import os
from typing import Dict, Optional, Tuple, Any
import numpy as np
import pygame

from config import (
    COLOR_CH1,
    COLOR_CH2,
    COLOR_PANEL_ALT,
    COLOR_PANEL_BORDER,
    COLOR_TEXT_MUTED,
    COLOR_TEXT_PRIMARY,
    COLOR_TEXT_SECONDARY,
    VIS_LEGEND_TEXT,
)
from dashboard_ui import draw_card, get_radial_glow


class MuscleVisualization:
    """Renders dual-view real 3D anatomical forearm models with live activation overlays."""

    def __init__(self) -> None:
        self.time_counter: float = 0.0

        # Asset state
        self._assets_loaded: bool = False
        self._load_error: bool = False

        # Raw loaded assets (unscaled, cropped to common arm bounding box)
        self._raw_ant_base: Optional[pygame.Surface] = None
        self._raw_ant_glow: Optional[pygame.Surface] = None
        self._raw_post_base: Optional[pygame.Surface] = None
        self._raw_post_glow: Optional[pygame.Surface] = None

        # Cropping box for 1024x1024 source renders: [X_min, Y_min, Width, Height]
        # Eliminates empty lateral air while preserving 100% of elbow, forearm, wrist, and hand
        self._crop_rect = pygame.Rect(0, 0, 1024, 1024)  # Use full image to include hand and wrist

        # Resized surfaces cache
        self._cached_panel_rect: Optional[Tuple[int, int, int, int]] = None
        self._cached_panel_size: Optional[Tuple[int, int]] = None
        self._scaled_ant_base: Optional[pygame.Surface] = None
        self._scaled_ant_glow: Optional[pygame.Surface] = None
        self._scaled_post_base: Optional[pygame.Surface] = None
        self._scaled_post_glow: Optional[pygame.Surface] = None

        # Cached blit layout coordinates
        self._left_subcard_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._right_subcard_rect: pygame.Rect = pygame.Rect(0, 0, 0, 0)
        self._ant_blit_pos: Tuple[int, int] = (0, 0)
        self._post_blit_pos: Tuple[int, int] = (0, 0)

    def _locate_asset(self, relative_path: str) -> Optional[str]:
        """Locate an asset file across common development and deployment working directories."""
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
        """Load and pre-process high-resolution base renders and activation masks once."""
        if self._assets_loaded or self._load_error:
            return

        try:
            ant_base_path = self._locate_asset(os.path.join("assets", "anatomy", "previews", "upper_limb", "forearm_anterior_base.png"))
            post_base_path = self._locate_asset(os.path.join("assets", "anatomy", "previews", "upper_limb", "forearm_posterior_base.png"))
            flex_mask_path = self._locate_asset(os.path.join("assets", "anatomy", "masks", "flexor_mask_anterior.png"))
            ext_mask_path = self._locate_asset(os.path.join("assets", "anatomy", "masks", "extensor_mask_posterior.png"))

            if not (ant_base_path and post_base_path and flex_mask_path and ext_mask_path):
                print("[WARN] MuscleVisualization: One or more anatomical assets missing. Falling back to vector.")
                self._load_error = True
                return

            # 1. Load full 1024x1024 RGBA images
            surf_ant_base = pygame.image.load(ant_base_path).convert_alpha()
            surf_post_base = pygame.image.load(post_base_path).convert_alpha()
            surf_flex_mask = pygame.image.load(flex_mask_path).convert_alpha()
            surf_ext_mask = pygame.image.load(ext_mask_path).convert_alpha()

            # 2. Build colorized glow surfaces from binary masks
            # Flexor Glow: Vibrant emerald / mint (41, 168, 122)
            surf_ant_glow = self._create_colorized_glow_surface(surf_flex_mask, (41, 205, 145))

            # Extensor Glow: Vibrant cyan-mint / spring green (65, 230, 175)
            surf_post_glow = self._create_colorized_glow_surface(surf_ext_mask, (70, 235, 180))

            # 3. Rotate 90 degrees counterclockwise to horizontal orientation (elbow left, hand/fingers right)
            # Perfectly aligns long anatomical forearm axis with wide horizontal subcard aspect ratio
            rot_ant_base = pygame.transform.rotate(surf_ant_base, 90)
            rot_ant_glow = pygame.transform.rotate(surf_ant_glow, 90)
            rot_post_base = pygame.transform.rotate(surf_post_base, 90)
            rot_post_glow = pygame.transform.rotate(surf_post_glow, 90)

            # 4. Crop tightly to horizontal arm bounding box with safety padding
            pad = 8
            bbox_ant = rot_ant_base.get_bounding_rect()
            crop_ant = pygame.Rect(
                max(0, bbox_ant.x - pad),
                max(0, bbox_ant.y - pad),
                min(rot_ant_base.get_width() - max(0, bbox_ant.x - pad), bbox_ant.w + 2 * pad),
                min(rot_ant_base.get_height() - max(0, bbox_ant.y - pad), bbox_ant.h + 2 * pad),
            )

            bbox_post = rot_post_base.get_bounding_rect()
            crop_post = pygame.Rect(
                max(0, bbox_post.x - pad),
                max(0, bbox_post.y - pad),
                min(rot_post_base.get_width() - max(0, bbox_post.x - pad), bbox_post.w + 2 * pad),
                min(rot_post_base.get_height() - max(0, bbox_post.y - pad), bbox_post.h + 2 * pad),
            )

            self._raw_ant_base = rot_ant_base.subsurface(crop_ant).copy()
            self._raw_ant_glow = rot_ant_glow.subsurface(crop_ant).copy()
            self._raw_post_base = rot_post_base.subsurface(crop_post).copy()
            self._raw_post_glow = rot_post_glow.subsurface(crop_post).copy()

            self._assets_loaded = True
            print("[INIT] MuscleVisualization: 3D anatomical forearm assets rotated 90° and cropped to horizontal format.")

        except Exception as e:
            print(f"[ERROR] MuscleVisualization: Failed to load anatomical assets: {e}")
            self._load_error = True

    def _create_colorized_glow_surface(self, mask_surf: pygame.Surface, tint_rgb: Tuple[int, int, int]) -> pygame.Surface:
        """Create a transparent RGBA surface where non-zero mask pixels receive vibrant bioluminescent tint."""
        w, h = mask_surf.get_size()
        # Use surfarray for fast C-speed pixel processing
        mask_3d = pygame.surfarray.array3d(mask_surf)
        mask_lum = mask_3d[:, :, 0]  # Red channel luminance

        rgba = np.zeros((w, h, 4), dtype=np.uint8)
        rgba[:, :, 0] = tint_rgb[0]
        rgba[:, :, 1] = tint_rgb[1]
        rgba[:, :, 2] = tint_rgb[2]
        # Binary mask: pure white regions receive solid 240 alpha
        # Keep the real anatomical render dominant.  This is a restrained
        # activation tint, not a replacement surface.
        rgba[:, :, 3] = np.where(mask_lum > 64, 92, 0).astype(np.uint8)

        return pygame.image.frombuffer(rgba.tobytes(), (w, h), "RGBA")

    def _update_cache(self, rect: pygame.Rect) -> None:
        """Rescale assets to fit current panel bounds maintaining exact anatomical proportions."""
        if not self._assets_loaded:
            return

        current_rect = (rect.x, rect.y, rect.width, rect.height)
        if current_rect == self._cached_panel_rect:
            return

        current_size = (rect.width, rect.height)
        need_rescale = current_size != self._cached_panel_size

        pad_x = 10
        pad_top = 44
        pad_bot = 28
        inner_w = rect.width - 2 * pad_x
        inner_h = max(30, rect.height - pad_top - pad_bot)

        # Divide into two distinct subcard columns (Left: Anterior, Right: Posterior)
        gap = 8
        sub_w = (inner_w - gap) // 2

        self._left_subcard_rect = pygame.Rect(rect.x + pad_x, rect.y + pad_top, sub_w, inner_h)
        self._right_subcard_rect = pygame.Rect(self._left_subcard_rect.right + gap, rect.y + pad_top, sub_w, inner_h)

        # Available viewport inside each subcard for the anatomical arm render
        # Reserve 22px for header title, 18px for muscle group tag
        avail_w = max(20, sub_w - 14)
        avail_h = max(20, inner_h - 22 - 18)

        # Contain-style scaling factor based on 90° horizontal aspect ratios
        ant_w, ant_h = self._raw_ant_base.get_size()
        scale_ant = min(avail_w / float(ant_w), avail_h / float(ant_h))
        tw_ant = max(10, int(ant_w * scale_ant))
        th_ant = max(10, int(ant_h * scale_ant))

        post_w, post_h = self._raw_post_base.get_size()
        scale_post = min(avail_w / float(post_w), avail_h / float(post_h))
        tw_post = max(10, int(post_w * scale_post))
        th_post = max(10, int(post_h * scale_post))

        # Smoothscale only when size changes (zero redundant per-frame allocations)
        if need_rescale or self._scaled_ant_base is None:
            self._scaled_ant_base = pygame.transform.smoothscale(self._raw_ant_base, (tw_ant, th_ant))
            self._scaled_ant_glow = pygame.transform.smoothscale(self._raw_ant_glow, (tw_ant, th_ant))
            self._scaled_post_base = pygame.transform.smoothscale(self._raw_post_base, (tw_post, th_post))
            self._scaled_post_glow = pygame.transform.smoothscale(self._raw_post_glow, (tw_post, th_post))
            self._cached_panel_size = current_size

        # Always calculate centered positioning relative to current rect.x and rect.y
        arm_top_y_ant = self._left_subcard_rect.y + 20 + (avail_h - th_ant) // 2
        arm_top_y_post = self._right_subcard_rect.y + 20 + (avail_h - th_post) // 2

        self._ant_blit_pos = (self._left_subcard_rect.centerx - tw_ant // 2, arm_top_y_ant)
        self._post_blit_pos = (self._right_subcard_rect.centerx - tw_post // 2, arm_top_y_post)

        self._cached_panel_rect = current_rect

    def draw(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        ch1_activation: float,
        ch2_activation: float,
        font_header: pygame.font.Font,
        font_sub: pygame.font.Font,
        dt: float,
        ch1_envelope: float = 0.0,
        ch2_envelope: float = 0.0,
        current_gesture: str = "REST",
        gesture_confidence: float = 0.0,
        last_event_str: str = "None",
    ) -> None:
        """Master draw tick rendering 3D anatomical dual-view panels and telemetry."""
        self.time_counter += dt

        # Lazy load assets on first draw
        if not self._assets_loaded and not self._load_error:
            self._load_assets()

        # Update cached scaling if panel size changed
        if self._assets_loaded:
            self._update_cache(rect)

        # Clip rendering strictly within allocated panel bounds
        clip_rect = surface.get_clip()
        surface.set_clip(rect)

        flex_act = max(0.0, min(1.0, ch1_activation))
        ext_act = max(0.0, min(1.0, ch2_activation))
        max_act = max(flex_act, ext_act)

        # 1. Main Background Card
        glow_col = (41, 168, 122) if max_act > 0.55 else None
        draw_card(
            surface,
            rect,
            col_top=(14, 48, 40),
            col_bot=(8, 30, 24),
            col_border=COLOR_PANEL_BORDER if max_act <= 0.55 else (41, 168, 122),
            border_radius=6,
            glow_color=glow_col,
        )

        # 2. Header Title with Live Status Badge
        title_surf = font_header.render("FOREARM ANATOMICAL MUSCLE ACTIVITY", True, COLOR_TEXT_PRIMARY)
        surface.blit(title_surf, (rect.x + 12, rect.y + 7))

        sub_surf = font_sub.render("High-Resolution 3D Musculoskeletal Ground Truth (Open3D / Radboudumc / LUMC)", True, (136, 178, 150))
        surface.blit(sub_surf, (rect.x + 12, rect.y + 24))

        # Overall Status Badge
        act_status = "ACTIVE CONTRACTION" if max_act > 0.3 else ("SUSTAINED" if max_act > 0.15 else "REST BASELINE")
        badge_col = COLOR_CH1 if flex_act > 0.25 else (COLOR_CH2 if ext_act > 0.25 else COLOR_TEXT_MUTED)
        badge_surf = font_sub.render(f"● {act_status}", True, badge_col)
        surface.blit(badge_surf, (rect.right - badge_surf.get_width() - 14, rect.y + 8))

        # 3. Render Dual Anatomical Views
        if self._assets_loaded and self._scaled_ant_base is not None:
            self._draw_anatomical_views(surface, flex_act, ext_act, font_sub)
        else:
            # Graceful vector fallback if assets failed to load
            self._draw_vector_fallback(surface, rect, flex_act, ext_act, font_sub)

        # 4. Compact Factual Readout & Interpretation Strip
        self._draw_interpretation_strip(
            surface, rect, flex_act, ext_act, ch1_envelope, ch2_envelope,
            current_gesture, gesture_confidence, font_sub
        )

        # Restore clipping
        surface.set_clip(clip_rect)

    def _draw_anatomical_views(
        self,
        surface: pygame.Surface,
        flex_act: float,
        ext_act: float,
        font_sub: pygame.font.Font,
    ) -> None:
        """Render Left (Anterior Flexor) and Right (Posterior Extensor) subcards."""
        # ----------------------------------------------------------------------
        # LEFT SUBCARD: Anterior Forearm — Flexor Compartment (CH1)
        # ----------------------------------------------------------------------
        l_rect = self._left_subcard_rect
        l_active = flex_act > 0.15
        draw_card(
            surface,
            l_rect,
            col_top=(18, 52, 42) if l_active else (12, 38, 30),
            col_bot=(10, 32, 26),
            col_border=(41, 168, 122) if l_active else (25, 75, 58),
            border_radius=4,
        )

        # Label: ANTERIOR — FLEXOR (CH1)
        lbl_ant = font_sub.render("ANTERIOR — FLEXOR (CH1)", True, COLOR_CH1 if l_active else COLOR_TEXT_PRIMARY)
        surface.blit(lbl_ant, (l_rect.x + 8, l_rect.y + 5))

        # Percentage readout badge
        pct_flex = font_sub.render(f"{int(flex_act * 100)}%", True, COLOR_CH1 if l_active else (140, 175, 155))
        surface.blit(pct_flex, (l_rect.right - pct_flex.get_width() - 8, l_rect.y + 5))

        # Blit base anatomical render
        surface.blit(self._scaled_ant_base, self._ant_blit_pos)

        # Dynamic activation overlay (proportional illumination of flexor muscle bellies)
        if flex_act > 0.03:
            # Modulate alpha based on activation with subtle breathing dynamics
            pulse = 0.5 + 0.5 * math.sin(self.time_counter * 5.0) if flex_act > 0.4 else 0.0
            alpha = int(min(125, 18 + flex_act * 82 + pulse * 8))
            self._scaled_ant_glow.set_alpha(alpha)
            surface.blit(self._scaled_ant_glow, self._ant_blit_pos, special_flags=pygame.BLEND_ADD)

        # Subtle muscle group tag inside subcard
        tag_f = font_sub.render("FCR • FCU • PL • FDS • FDP • FPL", True, (80, 140, 110))
        surface.blit(tag_f, (l_rect.x + 8, l_rect.bottom - 16))

        # ----------------------------------------------------------------------
        # RIGHT SUBCARD: Posterior Forearm — Extensor Compartment (CH2)
        # ----------------------------------------------------------------------
        r_rect = self._right_subcard_rect
        r_active = ext_act > 0.15
        draw_card(
            surface,
            r_rect,
            col_top=(20, 56, 44) if r_active else (12, 38, 30),
            col_bot=(10, 32, 26),
            col_border=(65, 230, 175) if r_active else (25, 75, 58),
            border_radius=4,
        )

        # Label: POSTERIOR — EXTENSOR (CH2)
        lbl_post = font_sub.render("POSTERIOR — EXTENSOR (CH2)", True, COLOR_CH2 if r_active else COLOR_TEXT_PRIMARY)
        surface.blit(lbl_post, (r_rect.x + 8, r_rect.y + 5))

        # Percentage readout badge
        pct_ext = font_sub.render(f"{int(ext_act * 100)}%", True, COLOR_CH2 if r_active else (140, 175, 155))
        surface.blit(pct_ext, (r_rect.right - pct_ext.get_width() - 8, r_rect.y + 5))

        # Blit base anatomical render
        surface.blit(self._scaled_post_base, self._post_blit_pos)

        # Dynamic activation overlay (proportional illumination of extensor muscle bellies)
        if ext_act > 0.03:
            pulse = 0.5 + 0.5 * math.sin(self.time_counter * 5.0) if ext_act > 0.4 else 0.0
            alpha = int(min(125, 18 + ext_act * 82 + pulse * 8))
            self._scaled_post_glow.set_alpha(alpha)
            surface.blit(self._scaled_post_glow, self._post_blit_pos, special_flags=pygame.BLEND_ADD)

        # Subtle muscle group tag inside subcard
        tag_e = font_sub.render("ECRL • ECRB • ED • EDM • ECU • EPL", True, (80, 140, 110))
        surface.blit(tag_e, (r_rect.x + 8, r_rect.bottom - 16))

    def _draw_interpretation_strip(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        flex_act: float,
        ext_act: float,
        ch1_env: float,
        ch2_env: float,
        current_gesture: str,
        confidence: float,
        font_sub: pygame.font.Font,
    ) -> None:
        """Render factual telemetry and neutral scientific disclaimer."""
        bottom_y = rect.bottom - 22

        # Telemetry metrics string
        telemetry_str = (
            f"CH1 Act: {int(flex_act * 100)}% ({ch1_env:.1f}µV)  |  "
            f"CH2 Act: {int(ext_act * 100)}% ({ch2_env:.1f}µV)  |  "
            f"State: {current_gesture} ({int(confidence * 100)}%)"
        )
        t_surf = font_sub.render(telemetry_str, True, (160, 210, 180))
        surface.blit(t_surf, (rect.x + 12, bottom_y - 2))

        # Position disclaimer on right without overlapping telemetry
        avail_disc_w = rect.right - 12 - (rect.x + 12 + t_surf.get_width() + 14)
        if avail_disc_w > 120:
            disc_text = "Illustrative, not muscle force" if avail_disc_w < 260 else "Illustrative simulated activation • not measured muscle force"
            disc_surf = font_sub.render(disc_text, True, (85, 135, 110))
            surface.blit(disc_surf, (rect.right - disc_surf.get_width() - 12, bottom_y - 2))

    def _draw_vector_fallback(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        flex_act: float,
        ext_act: float,
        font_sub: pygame.font.Font,
    ) -> None:
        """Fallback 2D vector graphic if PNG renders are not located."""
        center_x = rect.centerx
        center_y = rect.centery + 10
        pygame.draw.line(surface, (41, 168, 122), (center_x - 120, center_y), (center_x + 120, center_y), 3)

        lbl = font_sub.render("2D VECTOR FALLBACK MODE (Anatomical assets loading)", True, COLOR_TEXT_MUTED)
        surface.blit(lbl, (center_x - lbl.get_width() // 2, center_y - 20))
