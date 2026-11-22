"""
BCI 3D Studio diagnostic dashboard design system (shared by the EEG and EMG dashboards).

The same file is kept in eeg_simulator/ and emg_simulator/ so the two projects stay
independent. It provides:
  * Theme tokens: graphite neutrals, semantic status colours and per-application accents.
  * UI: resolution-scaled fonts and a cached text renderer that ellipsis-truncates to a
    maximum width (text can never run into neighbouring elements).
  * Widgets: Button, Slider (hit-box isolated), status chips, panels, meters,
    centre-zero gauge, trace/axes plotting with labelled units, toast and modal helpers.

Terminology used by every status element (shared with the Unity studio):
  Service:          STOPPED / RUNNING / ERROR
  UDP sender:       OFF / SENDING / ERROR      (a sender never claims Unity reception)
  Unity receiver:   CONNECTED / STALE / DISCONNECTED / INVALID  (shown only by Unity)
  Signal quality:   VALID / DEGRADED / INVALID
"""

import time
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pygame

Color = Tuple[int, int, int]

# ---------------------------------------------------------------------------- tokens
BG = (9, 10, 12)
SURFACE = (17, 19, 23)
SURFACE_2 = (24, 27, 32)
SURFACE_3 = (31, 35, 42)
EDGE = (44, 49, 58)
EDGE_SOFT = (32, 36, 43)
GRID = (34, 38, 45)
TEXT = (232, 235, 240)
TEXT_2 = (176, 183, 194)
MUTED = (122, 130, 143)
GOOD = (52, 211, 153)
WARN = (251, 191, 36)
BAD = (248, 113, 113)
INFO = (96, 180, 240)

STATE_COLORS = {
    "RUNNING": GOOD, "SENDING": GOOD, "VALID": GOOD, "CONNECTED": GOOD,
    "DEGRADED": WARN, "STALE": WARN, "PAUSED": WARN,
    "ERROR": BAD, "INVALID": BAD, "DISCONNECTED": BAD,
    "OFF": MUTED, "STOPPED": MUTED,
}


class Theme:
    """Per-application accent set on top of the shared neutrals."""

    def __init__(self, name: str, accent: Color, accent_2: Color, accent_dim: Color):
        self.name = name
        self.accent = accent
        self.accent_2 = accent_2
        self.accent_dim = accent_dim


EEG_THEME = Theme("EEG", accent=(240, 146, 72), accent_2=(222, 110, 84), accent_dim=(84, 52, 34))
EMG_THEME = Theme("EMG", accent=(32, 201, 151), accent_2=(56, 189, 222), accent_dim=(22, 70, 58))


def lerp_color(a: Color, b: Color, t: float) -> Color:
    t = max(0.0, min(1.0, t))
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t), int(a[2] + (b[2] - a[2]) * t))


# ---------------------------------------------------------------------------- UI / fonts
class UI:
    """Scale-aware font cache and text renderer."""

    ROLES = {  # role: (base px, bold, mono)
        "brand": (19, True, False), "title": (15, True, False), "section": (12, True, False),
        "body": (14, False, False), "body_b": (14, True, False), "small": (12, False, False),
        "tiny": (11, False, False), "mono": (13, False, True), "big": (30, True, False),
        "metric": (21, True, False), "tab": (13, True, False), "button": (13, True, False),
    }

    def __init__(self, theme: Theme):
        self.theme = theme
        self.s = 1.0
        self._fonts: Dict[Tuple[str, int], pygame.font.Font] = {}
        self._cache: Dict[Tuple, pygame.Surface] = {}

    def set_size(self, w: int, h: int) -> None:
        s = max(0.62, min(1.2, min(w / 1920.0, h / 1080.0)))
        if abs(s - self.s) > 1e-3:
            self.s = s
            self._fonts.clear()
            self._cache.clear()

    def px(self, v: float) -> int:
        return max(1, int(round(v * self.s)))

    def font(self, role: str) -> pygame.font.Font:
        size, bold, mono = self.ROLES[role]
        px = max(10, int(round(size * (0.55 + 0.45 * self.s / 1.0) if self.s < 1 else size * self.s)))
        key = (role, px)
        f = self._fonts.get(key)
        if f is None:
            fam = "Consolas,Cascadia Mono,Courier New" if mono else "Segoe UI,Arial"
            f = pygame.font.SysFont(fam, px, bold=bold)
            self._fonts[key] = f
        return f

    def render(self, text: str, role: str, color: Color, max_w: Optional[int] = None) -> pygame.Surface:
        key = (text, role, color, max_w)
        surf = self._cache.get(key)
        if surf is not None:
            return surf
        f = self.font(role)
        t = text
        if max_w is not None and max_w > 0 and f.size(t)[0] > max_w:
            while t and f.size(t + "…")[0] > max_w:
                t = t[:-1]
            t = (t + "…") if t else ""
        surf = f.render(t, True, color)
        if len(self._cache) > 1500:
            self._cache.clear()
        self._cache[key] = surf
        return surf

    def text(self, surf: pygame.Surface, text: str, pos: Tuple[int, int], role: str = "body",
             color: Color = TEXT, anchor: str = "topleft", max_w: Optional[int] = None) -> pygame.Rect:
        img = self.render(text, role, color, max_w)
        r = img.get_rect(**{anchor: pos})
        surf.blit(img, r)
        return r

    def width(self, text: str, role: str) -> int:
        return self.font(role).size(text)[0]

    def line_h(self, role: str) -> int:
        return self.font(role).get_linesize()


# ---------------------------------------------------------------------------- primitives
def panel(ui: UI, surf: pygame.Surface, rect: pygame.Rect, title: Optional[str] = None,
          right: Optional[str] = None, accent: Optional[Color] = None, right_color: Color = MUTED) -> pygame.Rect:
    """Draw a surface card; returns the content rect below the header."""
    pygame.draw.rect(surf, SURFACE, rect, border_radius=ui.px(8))
    pygame.draw.rect(surf, EDGE_SOFT, rect, width=1, border_radius=ui.px(8))
    pad = ui.px(14)
    if not title:
        return rect.inflate(-2 * pad, -2 * pad)
    hy = rect.y + ui.px(10)
    x = rect.x + pad
    if accent:
        pygame.draw.rect(surf, accent, (x, hy + ui.px(3), ui.px(3), ui.line_h("section") - ui.px(6)), border_radius=2)
        x += ui.px(9)
    rw = 0
    if right:
        rimg = ui.render(right, "small", right_color, max_w=int(rect.w * 0.5))
        rw = rimg.get_width()
        surf.blit(rimg, (rect.right - pad - rw, hy + ui.px(1)))
    ui.text(surf, title.upper(), (x, hy), "section", TEXT_2, max_w=rect.right - pad - x - rw - ui.px(10))
    top = hy + ui.line_h("section") + ui.px(8)
    return pygame.Rect(rect.x + pad, top, rect.w - 2 * pad, rect.bottom - pad - top)


def chip(ui: UI, surf: pygame.Surface, x: int, y: int, label: str, value: str,
         state: Optional[str] = None, h: Optional[int] = None, max_w: Optional[int] = None) -> pygame.Rect:
    """Status chip 'LABEL  ● VALUE'. Colour follows the shared state vocabulary."""
    h = h or ui.px(28)
    col = STATE_COLORS.get(state or value, TEXT_2)
    lw = ui.width(label, "tiny")
    vw = ui.width(value, "small")
    w = ui.px(12) + lw + ui.px(8) + ui.px(10) + vw + ui.px(12)
    if max_w:
        w = min(w, max_w)
    r = pygame.Rect(x, y, w, h)
    pygame.draw.rect(surf, SURFACE_2, r, border_radius=h // 2)
    pygame.draw.rect(surf, EDGE_SOFT, r, width=1, border_radius=h // 2)
    cx = x + ui.px(12)
    ui.text(surf, label, (cx, r.centery), "tiny", MUTED, anchor="midleft")
    cx += lw + ui.px(8)
    pygame.draw.circle(surf, col, (cx + ui.px(3), r.centery), ui.px(4))
    ui.text(surf, value, (cx + ui.px(12), r.centery), "small", TEXT, anchor="midleft", max_w=r.right - cx - ui.px(20))
    return r


def chip_width(ui: UI, label: str, value: str) -> int:
    return ui.px(12) + ui.width(label, "tiny") + ui.px(8) + ui.px(10) + ui.width(value, "small") + ui.px(12)


class Button:
    """Flat button. kind: default | primary | danger | tab | ghost. Clicks fire on release inside."""

    def __init__(self, text: str, callback: Optional[Callable[[], None]] = None, kind: str = "default",
                 toggle: bool = False, hint: str = ""):
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.text = text
        self.callback = callback
        self.kind = kind
        self.is_toggle = toggle
        self.active = False
        self.enabled = True
        self.hint = hint
        self.hover = False
        self._pressed = False
        self.target_scenario = None

    def handle_event(self, event: pygame.event.Event) -> bool:
        if not self.enabled or self.rect.w <= 0:
            return False
        if event.type == pygame.MOUSEMOTION:
            self.hover = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            self._pressed = True
            return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            was = self._pressed
            self._pressed = False
            if was and self.rect.collidepoint(event.pos):
                if self.callback:
                    self.callback()
                return True
        return False

    def draw(self, ui: UI, surf: pygame.Surface, accent: Color) -> None:
        if self.rect.w <= 0:
            return
        r = self.rect
        rad = ui.px(6)
        if self.kind == "tab":
            if self.active:
                pygame.draw.rect(surf, SURFACE_3, r, border_radius=rad)
                pygame.draw.rect(surf, accent, (r.x + ui.px(10), r.bottom - ui.px(3), r.w - ui.px(20), ui.px(3)), border_radius=2)
            elif self.hover:
                pygame.draw.rect(surf, SURFACE_2, r, border_radius=rad)
            ui.text(surf, self.text, r.center, "tab", TEXT if self.active else TEXT_2, anchor="center", max_w=r.w - ui.px(8))
            return
        if self.kind == "primary" or (self.active and self.kind != "danger"):
            fill, edge, tc = lerp_color(SURFACE_2, accent, 0.28), accent, TEXT
        elif self.kind == "danger":
            fill, edge, tc = ((70, 24, 28) if self.active else SURFACE_2), (BAD if self.active else EDGE), TEXT
        else:
            fill, edge, tc = (SURFACE_3 if self.hover else SURFACE_2), EDGE, TEXT_2 if self.enabled else MUTED
        pygame.draw.rect(surf, fill, r, border_radius=rad)
        pygame.draw.rect(surf, edge, r, width=1, border_radius=rad)
        ui.text(surf, self.text, r.center, "button", tc, anchor="center", max_w=r.w - ui.px(10))


class Slider:
    """Horizontal parameter slider. `rect` is the track; `hitbox` grows only vertically so
    adjacent sliders can never capture each other's clicks."""

    def __init__(self, label: str, min_val: float, max_val: float, value: float, unit: str = "",
                 callback: Optional[Callable[[float], None]] = None, param_id: str = "", fmt: str = "{:.1f}",
                 help_text: str = ""):
        self.label = label
        self.min_val = float(min_val)
        self.max_val = float(max_val)
        self.value = float(value)
        self.unit = unit
        self.callback = callback
        self.param_id = param_id
        self.fmt = fmt
        self.help_text = help_text
        self.dragging = False
        self.is_highlighted = False
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.hitbox = pygame.Rect(0, 0, 0, 0)

    def set_rect(self, rect: pygame.Rect, grab: int = 12) -> None:
        self.rect = rect
        self.hitbox = pygame.Rect(rect.x, rect.centery - grab, rect.w, grab * 2)

    def set_value(self, val: float) -> None:
        self.value = max(self.min_val, min(self.max_val, float(val)))

    def contains_point(self, pos: Tuple[int, int]) -> bool:
        return self.hitbox.collidepoint(pos)

    def start_drag(self, pos: Tuple[int, int]) -> None:
        self.dragging = True
        self._update_from_pos(pos[0])

    def update_drag(self, pos: Tuple[int, int]) -> None:
        if self.dragging:
            self._update_from_pos(pos[0])

    def end_drag(self) -> None:
        self.dragging = False

    def _update_from_pos(self, x: int) -> None:
        if self.rect.w <= 0:
            return
        t = max(0.0, min(1.0, (x - self.rect.x) / self.rect.w))
        self.value = self.min_val + t * (self.max_val - self.min_val)
        if self.callback:
            self.callback(self.value)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.contains_point(event.pos):
            self.start_drag(event.pos)
            return True
        if event.type == pygame.MOUSEMOTION and self.dragging:
            self.update_drag(event.pos)
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.dragging:
            self.end_drag()
            return True
        return False

    def draw(self, ui: UI, surf: pygame.Surface, accent: Color, label_w: Optional[int] = None) -> None:
        r = self.rect
        if r.w <= 0:
            return
        val_txt = self.fmt.format(self.value) + (f" {self.unit}" if self.unit else "")
        ui.text(surf, self.label, (r.x, r.y - ui.px(6)), "small", TEXT if self.is_highlighted else TEXT_2,
                anchor="bottomleft", max_w=r.w - ui.width(val_txt, "small") - ui.px(8))
        ui.text(surf, val_txt, (r.right, r.y - ui.px(6)), "small", TEXT, anchor="bottomright")
        th = ui.px(5)
        tr = pygame.Rect(r.x, r.centery - th // 2, r.w, th)
        pygame.draw.rect(surf, SURFACE_3, tr, border_radius=th)
        t = (self.value - self.min_val) / max(1e-9, self.max_val - self.min_val)
        fill_col = accent if self.is_highlighted else lerp_color(accent, MUTED, 0.45)
        pygame.draw.rect(surf, fill_col, (tr.x, tr.y, int(tr.w * t), th), border_radius=th)
        kx = r.x + int(r.w * t)
        pygame.draw.circle(surf, TEXT if self.dragging else fill_col, (kx, r.centery), ui.px(8))
        pygame.draw.circle(surf, SURFACE, (kx, r.centery), ui.px(4))
        f = self.fmt.format
        ui.text(surf, f(self.min_val), (r.x, r.bottom + ui.px(4)), "tiny", MUTED)
        ui.text(surf, f(self.max_val), (r.right, r.bottom + ui.px(4)), "tiny", MUTED, anchor="topright")
        if self.help_text:
            ui.text(surf, self.help_text, (r.x, r.bottom + ui.px(6) + ui.line_h("tiny")), "tiny", TEXT_2, max_w=r.w)


def meter(ui: UI, surf: pygame.Surface, rect: pygame.Rect, frac: float, color: Color,
          label: str = "", value_text: str = "", ticks: int = 4) -> None:
    """Horizontal meter with label above and value at right."""
    if label or value_text:
        ui.text(surf, label, (rect.x, rect.y - ui.px(4)), "small", TEXT_2, anchor="bottomleft",
                max_w=rect.w - ui.width(value_text, "body_b") - ui.px(8))
        ui.text(surf, value_text, (rect.right, rect.y - ui.px(2)), "body_b", TEXT, anchor="bottomright")
    pygame.draw.rect(surf, SURFACE_3, rect, border_radius=ui.px(4))
    fw = int(rect.w * max(0.0, min(1.0, frac)))
    if fw > 0:
        pygame.draw.rect(surf, color, (rect.x, rect.y, fw, rect.h), border_radius=ui.px(4))
    for i in range(1, ticks):
        x = rect.x + rect.w * i // ticks
        pygame.draw.line(surf, BG, (x, rect.y), (x, rect.bottom - 1), 1)


def center_gauge(ui: UI, surf: pygame.Surface, rect: pygame.Rect, value: float, neg_color: Color,
                 pos_color: Color, neg_label: str, pos_label: str, dead_zone: float = 0.0) -> None:
    """Centre-zero bar, value in [-1, 1]. Optional shaded dead zone around zero."""
    pygame.draw.rect(surf, SURFACE_3, rect, border_radius=ui.px(4))
    cx = rect.centerx
    if dead_zone > 0:
        dz = int(rect.w * 0.5 * dead_zone)
        pygame.draw.rect(surf, SURFACE_2, (cx - dz, rect.y, 2 * dz, rect.h))
    v = max(-1.0, min(1.0, value))
    w = int(rect.w * 0.5 * abs(v))
    if v > 0:
        pygame.draw.rect(surf, pos_color, (cx, rect.y + ui.px(2), w, rect.h - ui.px(4)), border_radius=ui.px(3))
    elif v < 0:
        pygame.draw.rect(surf, neg_color, (cx - w, rect.y + ui.px(2), w, rect.h - ui.px(4)), border_radius=ui.px(3))
    pygame.draw.line(surf, TEXT_2, (cx, rect.y - ui.px(3)), (cx, rect.bottom + ui.px(3)), 2)
    ui.text(surf, neg_label, (rect.x, rect.bottom + ui.px(4)), "tiny", MUTED)
    ui.text(surf, pos_label, (rect.right, rect.bottom + ui.px(4)), "tiny", MUTED, anchor="topright")
    ui.text(surf, "0", (cx, rect.bottom + ui.px(4)), "tiny", MUTED, anchor="midtop")


# ---------------------------------------------------------------------------- plotting
def plot_area(ui: UI, rect: pygame.Rect, left: int = 46, bottom: int = 20, x_label: bool = False) -> pygame.Rect:
    """Inner plotting rect leaving room for y tick labels (left), x tick labels and an
    optional x-axis caption line (bottom). Bottom space uses real font line heights."""
    b = ui.px(bottom) if not x_label else ui.line_h("tiny") * 2 + ui.px(6)
    if bottom <= 4 and not x_label:
        b = ui.px(bottom)
    return pygame.Rect(rect.x + ui.px(left), rect.y + ui.px(4), rect.w - ui.px(left) - ui.px(6), rect.h - b - ui.px(4))


def axes(ui: UI, surf: pygame.Surface, area: pygame.Rect, x_range: Tuple[float, float], y_range: Tuple[float, float],
         x_ticks: Sequence[float], y_ticks: Sequence[float], x_label: str = "", y_label: str = "",
         x_fmt: str = "{:g}", y_fmt: str = "{:g}", show_x: bool = True) -> None:
    pygame.draw.rect(surf, BG, area)
    x0, x1 = x_range
    y0, y1 = y_range
    for xv in x_ticks:
        x = area.x + int((xv - x0) / (x1 - x0) * area.w)
        pygame.draw.line(surf, GRID, (x, area.y), (x, area.bottom), 1)
        if show_x:
            ui.text(surf, x_fmt.format(xv), (x, area.bottom + ui.px(3)), "tiny", MUTED, anchor="midtop")
    for yv in y_ticks:
        y = area.bottom - int((yv - y0) / (y1 - y0) * area.h)
        pygame.draw.line(surf, GRID if yv != 0 else EDGE, (area.x, y), (area.right, y), 1)
        ui.text(surf, y_fmt.format(yv), (area.x - ui.px(5), y), "tiny", MUTED, anchor="midright")
    pygame.draw.rect(surf, EDGE_SOFT, area, width=1)
    if x_label and show_x:   # own line below the tick labels (never collides with a tick)
        ui.text(surf, x_label, (area.centerx, area.bottom + ui.px(3) + ui.line_h("tiny")), "tiny", TEXT_2, anchor="midtop")
    if y_label:              # backed label inside the top-left corner
        img = ui.render(y_label, "tiny", TEXT_2)
        bg = pygame.Rect(area.x + 1, area.y + 1, img.get_width() + ui.px(8), img.get_height() + ui.px(2))
        pygame.draw.rect(surf, BG, bg)
        surf.blit(img, (bg.x + ui.px(4), bg.y + ui.px(1)))


def trace(surf: pygame.Surface, area: pygame.Rect, ys: np.ndarray, y_range: Tuple[float, float],
          color: Color, width: int = 1, xs: Optional[np.ndarray] = None, x_range: Optional[Tuple[float, float]] = None) -> None:
    """Vectorised polyline; samples are min/max decimated to the pixel width (no aliasing)."""
    ys = np.asarray(ys, dtype=np.float64)
    n = ys.size
    if n < 2 or area.w < 2:
        return
    y0, y1 = y_range
    if xs is None:
        w = area.w
        if n > 2 * w:
            k = n // w
            m = ys[: k * w].reshape(w, k)
            hi, lo = m.max(axis=1), m.min(axis=1)
            pxs = np.repeat(np.arange(w), 2)
            vals = np.empty(2 * w)
            vals[0::2] = lo
            vals[1::2] = hi
        else:
            pxs = np.linspace(0, w - 1, n)
            vals = ys
        px = area.x + pxs
    else:
        x0, x1 = x_range
        px = area.x + (np.asarray(xs) - x0) / (x1 - x0) * area.w
        vals = ys
    py = area.bottom - (vals - y0) / (y1 - y0) * area.h
    py = np.clip(py, area.y, area.bottom)
    pts = np.column_stack((px, py)).astype(np.int32).tolist()
    if len(pts) > 1:
        pygame.draw.lines(surf, color, False, pts, width)


def nice_ticks(lo: float, hi: float, n: int = 4) -> List[float]:
    span = hi - lo
    if span <= 0:
        return [lo]
    raw = span / n
    mag = 10 ** np.floor(np.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=raw)
    start = np.ceil(lo / step) * step
    return [round(float(v), 6) for v in np.arange(start, hi + step * 0.001, step)]


# ---------------------------------------------------------------------------- layout helpers
def split_h(rect: pygame.Rect, fracs: Sequence[float], gap: int) -> List[pygame.Rect]:
    total = rect.w - gap * (len(fracs) - 1)
    out, x = [], rect.x
    s = sum(fracs)
    for i, f in enumerate(fracs):
        w = int(total * f / s) if i < len(fracs) - 1 else rect.right - x
        out.append(pygame.Rect(x, rect.y, w, rect.h))
        x += w + gap
    return out


def split_v(rect: pygame.Rect, fracs: Sequence[float], gap: int) -> List[pygame.Rect]:
    total = rect.h - gap * (len(fracs) - 1)
    out, y = [], rect.y
    s = sum(fracs)
    for i, f in enumerate(fracs):
        h = int(total * f / s) if i < len(fracs) - 1 else rect.bottom - y
        out.append(pygame.Rect(rect.x, y, rect.w, h))
        y += h + gap
    return out


def grid(rect: pygame.Rect, cols: int, rows: int, gap_x: int, gap_y: int) -> List[pygame.Rect]:
    cw = (rect.w - gap_x * (cols - 1)) / cols
    rh = (rect.h - gap_y * (rows - 1)) / rows
    return [pygame.Rect(int(rect.x + c * (cw + gap_x)), int(rect.y + r * (rh + gap_y)), int(cw), int(rh))
            for r in range(rows) for c in range(cols)]


def wrap(ui: UI, text: str, role: str, max_w: int) -> List[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if ui.width(t, role) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_wrapped(ui: UI, surf: pygame.Surface, text: str, rect: pygame.Rect, role: str = "small",
                 color: Color = TEXT_2, max_lines: Optional[int] = None) -> int:
    y = rect.y
    lh = ui.line_h(role)
    lines = wrap(ui, text, role, rect.w)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".") + "…"
    for ln in lines:
        if y + lh > rect.bottom + 2:
            break
        ui.text(surf, ln, (rect.x, y), role, color, max_w=rect.w)
        y += lh
    return y


class Toast:
    def __init__(self):
        self.msg = ""
        self.t = 0.0

        self.kind = "info"

    def show(self, msg: str, duration: float = 2.2, kind: str = "info") -> None:
        """kind: 'info' | 'success' (drawn check, green frame) | 'error' (red frame, '!')."""
        self.msg, self.t, self.kind = msg, duration, kind

    def draw(self, ui: UI, surf: pygame.Surface, dt: float, accent: Color, bottom_y: int) -> None:
        if self.t <= 0:
            return
        self.t -= dt
        col = {"success": GOOD, "error": BAD}.get(self.kind, accent)
        msg = ("! " + self.msg) if self.kind == "error" else self.msg
        img = ui.render(msg, "body_b", TEXT)
        icon_w = ui.px(26) if self.kind == "success" else 0
        w, h = img.get_width() + ui.px(36) + icon_w, ui.px(40)
        r = pygame.Rect((surf.get_width() - w) // 2, bottom_y - h - ui.px(12), w, h)
        pygame.draw.rect(surf, lerp_color(SURFACE_3, col, 0.12) if self.kind != "info" else SURFACE_3, r, border_radius=ui.px(8))
        pygame.draw.rect(surf, col, r, width=2 if self.kind != "info" else 1, border_radius=ui.px(8))
        if icon_w:
            draw_check(surf, r.x + ui.px(16), r.centery, ui.px(16), col, max(2, ui.px(3)))
        surf.blit(img, img.get_rect(midleft=(r.x + ui.px(18) + icon_w, r.centery)))


def modal_frame(ui: UI, surf: pygame.Surface, w_frac: float, h_frac: float, title: str, accent: Color) -> pygame.Rect:
    sw, sh = surf.get_size()
    shade = pygame.Surface((sw, sh), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 170))
    surf.blit(shade, (0, 0))
    r = pygame.Rect(0, 0, int(sw * w_frac), int(sh * h_frac))
    r.center = (sw // 2, sh // 2)
    return panel(ui, surf, r, title, accent=accent)


# ---------------------------------------------------------------------------- Unity profile (read-only)
_UNITY_CACHE = {"t": -1e9, "data": {}}


def unity_settings(max_age: float = 5.0) -> Dict[str, str]:
    """Read the studio's settings.json (gesture and EEG profile) - read-only, cached.
    The dashboard uses it only to *describe* Unity's mapping; it never claims reception."""
    import json
    import os
    import time
    now = time.monotonic()
    if now - _UNITY_CACHE["t"] < max_age:
        return _UNITY_CACHE["data"]
    path = os.path.join(os.environ.get("USERPROFILE", ""), "AppData", "LocalLow", "DefaultCompany",
                        "My project (1)", "BCI3DStudio", "Settings", "settings.json")
    data: Dict[str, str] = {}
    try:
        with open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
        data = {"interactionProfile": str(raw.get("interactionProfile", "Immediate")),
                "eegProfile": str(raw.get("eegProfile", "FORM")),
                "lightProfileAlphaSurface": str(raw.get("lightProfileAlphaSurface", False))}
    except Exception:
        data = {}
    _UNITY_CACHE["t"], _UNITY_CACHE["data"] = now, data
    return data


# ---------------------------------------------------------------------------- scenario feedback
STATE_COLORS.update({
    "SELECTED": INFO, "APPLYING": WARN, "APPLIED": GOOD, "TIMEOUT": BAD,
    "PASS": GOOD, "SETTLING": WARN, "WAITING": WARN, "MISMATCH": BAD,
    "OBSERVED": INFO, "BASELINE": INFO, "LOCAL": INFO,
})
# Text markers (Segoe UI has no check/cross glyphs: APPLIED/PASS get a drawn check via draw_check).
STATE_ICONS = {"SELECTED": "›", "APPLYING": "…", "APPLIED": "", "TIMEOUT": "!", "PASS": "",
               "SETTLING": "…", "WAITING": "…", "MISMATCH": "×", "INVALID": "!", "OBSERVED": "•", "BASELINE": "•"}


def draw_check(surf: pygame.Surface, x: int, cy: int, size: int, color: Color, width: int = 3) -> int:
    """Vector check mark with its left edge at x, vertically centred on cy. Returns its width."""
    pts = [(x, cy), (x + size * 0.38, cy + size * 0.38), (x + size, cy - size * 0.45)]
    pygame.draw.lines(surf, color, False, [(int(a), int(b)) for a, b in pts], width)
    return size


class ScenarioTracker:
    """SELECTED -> APPLYING -> APPLIED | TIMEOUT, acknowledged only by the pipeline.

    APPLIED requires a pipeline snapshot that reports the requested scenario AND a command
    sequence number >= the one recorded when the request was forwarded, so it can never be
    shown from a button click or from the dashboard's shadow objects alone. Scenario changes
    that originate outside the dashboard (control-port SCENARIO command) are detected from
    the snapshot and reported as external."""

    TIMEOUT_S = 2.0

    def __init__(self, initial: str):
        import time as _t
        self._t = _t.monotonic
        self.requested = initial
        self.applied: Optional[str] = None
        self.state = "APPLYING"
        self.source = "startup"
        self.t_request = self._t()
        self.t_applied: Optional[float] = None
        self.wall_applied: float = 0.0
        self.need_seq = 0
        self.notices: List[Tuple[str, bool]] = []   # (message, is_error) for toasts

    def request(self, name: str, seq: int, source: str = "dashboard") -> None:
        self.requested, self.need_seq, self.source = name, int(seq), source
        self.state = "SELECTED"
        self.t_request = self._t()

    def feedback(self, pipe_scenario: Optional[str], pipe_seq: Optional[int]) -> None:
        import time as _wt
        if pipe_scenario is None:
            if self.state in ("SELECTED", "APPLYING") and self._t() - self.t_request > self.TIMEOUT_S:
                self.state = "TIMEOUT"
                self.notices.append((f"SCENARIO NOT ACKNOWLEDGED: {self.requested}", True))
            elif self.state == "SELECTED":
                self.state = "APPLYING"
            return
        seq = int(pipe_seq or 0)
        if self.state in ("SELECTED", "APPLYING", "TIMEOUT"):
            if pipe_scenario == self.requested and seq >= self.need_seq:
                late = self.state == "TIMEOUT"
                self.state, self.applied = "APPLIED", self.requested
                self.t_applied, self.wall_applied = self._t(), _wt.time()
                self.notices.append((f"SCENARIO APPLIED: {self.requested}" + (" (late)" if late else ""), False))
            elif self.state != "TIMEOUT" and self._t() - self.t_request > self.TIMEOUT_S:
                self.state = "TIMEOUT"
                self.notices.append((f"SCENARIO NOT ACKNOWLEDGED: {self.requested}", True))
            elif self.state == "SELECTED":
                self.state = "APPLYING"
        elif self.state == "APPLIED" and pipe_scenario != self.applied and seq >= self.need_seq:
            # Changed outside the dashboard (e.g. Unity calibration / control port).
            self.requested = self.applied = pipe_scenario
            self.source = "external"
            self.t_applied, self.wall_applied = self._t(), _wt.time()
            self.notices.append((f"SCENARIO APPLIED (external): {pipe_scenario}", False))

    def since_applied(self) -> float:
        return (self._t() - self.t_applied) if (self.state == "APPLIED" and self.t_applied) else 0.0

    def badge(self) -> str:
        icon = STATE_ICONS.get(self.state, "")
        return f"{icon + ' ' if icon else ''}{self.requested} · {self.state}"


def status_chip(ui: UI, surf: pygame.Surface, rect: pygame.Rect, status: str, text: str) -> None:
    """Large status block: icon + word + explanation (meaning never conveyed by colour alone)."""
    col = STATE_COLORS.get(status, TEXT_2)
    pygame.draw.rect(surf, lerp_color(SURFACE_2, col, 0.18), rect, border_radius=ui.px(6))
    pygame.draw.rect(surf, col, rect, 2, border_radius=ui.px(6))
    x = rect.x + ui.px(12)
    icon = STATE_ICONS.get(status, "")
    if status in ("APPLIED", "PASS"):
        x += draw_check(surf, x, rect.y + ui.px(6) + ui.line_h("metric") // 2, ui.px(16), col, max(2, ui.px(3))) + ui.px(8)
    ui.text(surf, f"{icon + ' ' if icon else ''}{status}", (x, rect.y + ui.px(6)), "metric", col, max_w=rect.right - x - ui.px(8))
    draw_wrapped(ui, surf, text, pygame.Rect(rect.x + ui.px(12), rect.y + ui.px(10) + ui.line_h("metric"), rect.w - ui.px(20),
                                            rect.h - ui.line_h("metric") - ui.px(14)), "small", TEXT_2, max_lines=3)


def transition_banner(ui: UI, surf: pygame.Surface, area: pygame.Rect, text: str, frac: float, accent: Color) -> None:
    """Brief top-of-content indicator while a change is applied / signals settle."""
    img = ui.render(text, "small", TEXT)
    w = img.get_width() + ui.px(30)
    r = pygame.Rect(area.centerx - w // 2, area.y - ui.px(17), w, ui.px(30))   # straddles header/content edge
    pygame.draw.rect(surf, SURFACE_3, r, border_radius=ui.px(15))
    pygame.draw.rect(surf, accent, r, 1, border_radius=ui.px(15))
    surf.blit(img, img.get_rect(center=(r.centerx, r.centery - ui.px(2))))
    pr = pygame.Rect(r.x + ui.px(14), r.bottom - ui.px(6), int((r.w - ui.px(28)) * max(0.0, min(1.0, frac))), ui.px(3))
    pygame.draw.rect(surf, accent, pr, border_radius=2)


def card_state_tag(ui: UI, surf: pygame.Surface, r: pygame.Rect, state: str, col: Color) -> int:
    """State tag in the top-right of the highlighted scenario card (drawn check when APPLIED).
    Returns the horizontal space it uses so the card title can be truncated before it."""
    tag = {"APPLIED": "ACTIVE", "TIMEOUT": "! NOT ACKNOWLEDGED"}.get(state, f"{STATE_ICONS.get(state, '')} {state}".strip())
    img = ui.render(tag, "section", col)
    tx = r.right - ui.px(10) - img.get_width()
    surf.blit(img, (tx, r.y + ui.px(8)))
    used = img.get_width() + ui.px(16)
    if state == "APPLIED":
        draw_check(surf, tx - ui.px(22), r.y + ui.px(8) + img.get_height() // 2, ui.px(14), col, max(2, ui.px(3)))
        used += ui.px(22)
    return used


def changed_param_frame(ui: UI, surf: pygame.Surface, sl: "Slider", state: str) -> None:
    """Outline + caption around the slider whose parameter was just changed."""
    col = STATE_COLORS.get(state, WARN)
    top = sl.rect.y - ui.line_h("small") - ui.px(12)
    bottom = sl.rect.bottom + ui.px(10) + ui.line_h("tiny") * (2 if sl.help_text else 1) + ui.px(8)
    box = pygame.Rect(sl.rect.x - ui.px(8), top, sl.rect.w + ui.px(16), bottom - top)
    pygame.draw.rect(surf, col, box, 2, border_radius=ui.px(6))
    word = {"APPLIED": "CHANGED · confirmed by pipeline", "APPLYING": "CHANGED · applying…",
            "LOCAL": "CHANGED · display only", "TIMEOUT": "! not acknowledged"}.get(state, state)
    img = ui.render(word, "tiny", col)
    pill = pygame.Rect(0, 0, min(box.w - ui.px(8), img.get_width() + ui.px(14)), img.get_height() + ui.px(4))
    pill.center = (box.centerx, box.bottom)
    pygame.draw.rect(surf, SURFACE_3, pill, border_radius=pill.h // 2)
    pygame.draw.rect(surf, col, pill, 1, border_radius=pill.h // 2)
    surf.blit(img, img.get_rect(center=pill.center), area=pygame.Rect(0, 0, pill.w - ui.px(8), img.get_height()))


def param_feedback_text(pf: Dict) -> str:
    if pf["state"] == "APPLIED":
        changed = pf.get("changed") or []
        only = changed == [pf["key"]]
        return (f"CUSTOM — PARAMETERS UPDATED · {pf['text']} · confirmed by pipeline · "
                + ("only this parameter changed" if only else "also changed: " + (", ".join(k for k in changed if k != pf["key"]) or "none detected")))
    if pf["state"] == "APPLYING":
        return f"CUSTOM — PARAMETERS UPDATED · {pf['text']} · waiting for pipeline confirmation…"
    if pf["state"] == "LOCAL":
        return f"{pf['text']} · display setting (applied in the dashboard only)"
    return f"! {pf['text']} not acknowledged by the pipeline"


def expected_observed(ui: UI, surf: pygame.Surface, rect: pygame.Rect, expected: str, observed: str,
                      extra: Sequence[Tuple[str, str]] = ()) -> None:
    """EXPECTED / OBSERVED (+ optional extra labelled rows) text block, clipped to rect."""
    y = rect.y
    rows = [("EXPECTED", expected, TEXT_2, 2), ("OBSERVED (live)", observed, TEXT, 2)] + [(l, t, TEXT, 1) for l, t in extra]
    for lbl, txt, col, lines in rows:
        if y + ui.line_h("section") + ui.line_h("small") > rect.bottom:
            break
        ui.text(surf, lbl, (rect.x, y), "section", MUTED)
        y += ui.line_h("section")
        n = max(1, min(lines, (rect.bottom - y) // max(1, ui.line_h("small"))))
        draw_wrapped(ui, surf, txt, pygame.Rect(rect.x, y, rect.w, ui.line_h("small") * n), "small", col, max_lines=n)
        y += ui.line_h("small") * n + ui.px(4)


def local_view(obj):
    """Read-only access to a MirrorProxy's shadow object without forwarding a command to the
    pipeline (pure reads must not travel to the pipeline or advance the command sequence)."""
    try:
        return object.__getattribute__(obj, "_shadow")
    except AttributeError:
        return obj
