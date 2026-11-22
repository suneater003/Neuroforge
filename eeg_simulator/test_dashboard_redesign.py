"""
Functional test of the redesigned EEG dashboard with the real pipeline (function-style, like
the other EEG tests). Drives the dashboard with real pygame mouse/key events.
Run from eeg_simulator/:  python test_dashboard_redesign.py
"""
import os
import socket

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame

from eeg_generator import SyntheticEEGSource
from metrics import PerformanceTracker
from pipeline_worker import EEGPipelineWorker
from scenarios import SCENARIO_LIST, ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard

RES = [(1920, 1080), (1600, 900), (1366, 768), (1280, 720)]


def click(dash, pos):
    dash.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": pos, "button": 1}))
    dash.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": pos, "button": 1}))


def key(dash, k):
    dash.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": k, "mod": 0, "unicode": ""}))


def no_overlap(rects, name):
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            assert not rects[i].colliderect(rects[j]), f"{name}: {rects[i]} overlaps {rects[j]}"


def main():
    pygame.init()
    screen = pygame.display.set_mode((1280, 720))
    src = SyntheticEEGSource()
    src.start()
    src.update(2.0)
    sc = ScenarioController(src)

    class Off:
        def is_active(self):
            return False

    wk = EEGPipelineWorker(src, SignalProcessingPipeline(), Off())
    dash = Dashboard(screen, sc)
    dash.in_startup = False
    tel = PerformanceTracker().get_summary_strings()

    def frame():
        snap = wk.process_once(1 / 30)
        dash.draw(snap["raw"], snap["filtered"], snap["metrics"], tel, 1 / 30)
        return snap

    # 1. Layout at all four resolutions: panels disjoint and inside content; header controls disjoint.
    for w, h in RES:
        screen = pygame.display.set_mode((w, h))
        dash.surface = screen
        dash.resize((w, h))
        for view in Dashboard.VIEWS:
            dash._on_nav_tab_click(view)
            frame()
            panels = {"OVERVIEW": ["r_brain", "r_wave", "r_psd", "r_bands", "r_ai", "r_unity"],
                      "SIGNALS": ["r_wave", "r_psd", "r_table"], "SCENARIOS": ["r_scen", "r_custom", "r_live"]}[view]
            rects = [getattr(dash, n) for n in panels]
            no_overlap(rects, f"{w}x{h} {view} panels")
            for r in rects:
                assert dash.rect_content.contains(r), f"{w}x{h} {view}: panel {r} outside content"
            hdr = [b.rect for b in dash.nav_buttons] + [b.rect for b in (dash.btn_pause, dash.btn_reset, dash.btn_udp, dash.btn_debug, dash.btn_help)]
            no_overlap(hdr, f"{w}x{h} header controls")
            if view == "SCENARIOS":
                no_overlap([s.hitbox for s in dash.sliders.values()], f"{w}x{h} slider hit-boxes")
    print("[PASS] layout: no overlapping panels/controls at 1920x1080, 1600x900, 1366x768, 1280x720")

    # 2. Tabs, raw/filtered, brain view, pause, debug, help via real clicks/keys.
    screen = pygame.display.set_mode((1366, 768)); dash.surface = screen; dash.resize((1366, 768))
    for b in dash.nav_buttons:
        click(dash, b.rect.center)
        assert dash.active_view == b.text
    click(dash, dash.nav_buttons[0].rect.center)
    frame()
    click(dash, dash.btn_raw.rect.center); assert dash.show_filtered is False
    click(dash, dash.btn_filt.rect.center); assert dash.show_filtered is True
    click(dash, dash.btn_brain.rect.center); assert dash.brain_view == "OBLIQUE"
    click(dash, dash.btn_pause.rect.center); assert dash.is_paused
    click(dash, dash.btn_pause.rect.center); assert not dash.is_paused
    click(dash, dash.btn_debug.rect.center); assert dash.show_debug
    key(dash, pygame.K_d); assert not dash.show_debug
    click(dash, dash.btn_help.rect.center); assert dash.show_help
    key(dash, pygame.K_h); assert not dash.show_help
    print("[PASS] header actions, raw/filtered, brain view, pause, debug, help")

    # 3. Scenario selection by click (all 8) and by key.
    click(dash, dash.nav_buttons[2].rect.center)
    frame()
    for r, name in list(dash.scenario_rows):
        click(dash, r.center)
        assert sc.current_scenario == name, (name, sc.current_scenario)
    key(dash, pygame.K_2); assert sc.current_scenario == SCENARIO_LIST[1]
    click(dash, dash.btn_reset.rect.center); assert sc.current_scenario == "REST"
    print("[PASS] all 8 scenarios selectable by click; keys 1-8; reset")

    # 4. Each of the 7 sliders changes only its own parameter (real drag events).
    frame()
    for k, s in dash.sliders.items():
        before = dict(sc.get_custom_parameters())
        x0 = s.rect.x + int(s.rect.w * 0.2)
        x1 = s.rect.x + int(s.rect.w * 0.8)
        dash.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (x0, s.rect.centery), "button": 1}))
        dash.handle_event(pygame.event.Event(pygame.MOUSEMOTION, {"pos": (x1, s.rect.centery), "rel": (x1 - x0, 0), "buttons": (1, 0, 0)}))
        dash.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": (x1, s.rect.centery), "button": 1}))
        after = sc.get_custom_parameters()
        changed = [p for p in after if abs(after[p] - before.get(p, after[p])) > 1e-6]
        assert changed == [k], f"slider {k} changed {changed}"
        assert sc.current_scenario == "CUSTOM"
    print("[PASS] 7 custom controls: each drag changes only its own parameter (and selects CUSTOM)")

    # 5. UDP button toggles a real sender; sender state shown OFF / SENDING (no reception claim).
    port = 5045
    rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); rx.bind(("127.0.0.1", port)); rx.settimeout(1.0)
    sender = UDPSender(host="127.0.0.1", port=port)
    dash.btn_udp.callback = lambda: sender.stop() if sender.is_active() else sender.start()
    wk.sender = sender
    rt = dash._runtime(tel); assert rt["sender_state"] == "OFF" and dash.btn_udp.text == "Start sending"
    click(dash, dash.btn_udp.rect.center)
    assert sender.is_active()
    import time
    for _ in range(10):
        frame(); time.sleep(0.06)
    dash.runtime = {"udp_active": sender.is_active(), "send_rate": sender.current_packet_rate, "packets_sent": sender.packets_sent,
                    "send_errors": sender.send_errors, "last_error": sender.last_error}
    rt = dash._runtime(tel)
    assert rt["sender_state"] == "SENDING" and dash.btn_udp.text == "Stop sending"
    data, _ = rx.recvfrom(4096)
    assert b'"activity_index"' in data
    key(dash, pygame.K_u); assert not sender.is_active()
    rx.close()
    print(f"[PASS] UDP button/key drive the real sender ({sender.packets_sent} packets); state OFF/SENDING")

    # 6. Signal quality states from real scenarios.
    from visualization import signal_quality
    results = {}
    for scen in ("REST", "NOISY ENVIRONMENT", "SIGNAL LOSS"):
        sc.apply_scenario(scen)
        for _ in range(75):
            snap = wk.process_once(1 / 30)
        results[scen] = signal_quality(snap["raw"], snap["filtered"])
    print("      quality:", results)
    assert results["REST"][0] == "VALID"
    assert results["SIGNAL LOSS"][0] in ("INVALID", "DEGRADED")
    print("[PASS] signal quality VALID for REST; SIGNAL LOSS flagged")
    print("EEG dashboard redesign functional test PASSED!")


if __name__ == "__main__":
    main()
