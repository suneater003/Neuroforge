"""
Functional tests for the redesigned EMG dashboard with the real pipeline, driven by real
pygame mouse/key events: layout at four resolutions, all 13 scenarios, the 6 custom controls,
UDP sender state, signal quality, and the Unity mapping text.
"""
import os
import socket
import sys
import time
import unittest

os.environ["SDL_VIDEODRIVER"] = "dummy"
pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

import pygame

from data_models import TelemetryState
from emg_generator import SyntheticEMGSource
from gesture_classifier import GestureClassifier
from pipeline_worker import EMGPipelineWorker
from scenarios import SCENARIOS, ScenarioController
from signal_processing import SignalProcessingPipeline
from udp_sender import UDPSender
from visualization import Dashboard, emg_quality, unity_mapping

RES = [(1920, 1080), (1600, 900), (1366, 768), (1280, 720)]


class _Off:
    def is_active(self):
        return False


def click(d, pos):
    d.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": pos, "button": 1}))
    d.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": pos, "button": 1}))


def no_overlap(rects):
    for i in range(len(rects)):
        for j in range(i + 1, len(rects)):
            if rects[i].colliderect(rects[j]):
                return (rects[i], rects[j])
    return None


class TestEMGDashboardRedesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.screen = pygame.display.set_mode((1280, 720))

    def setUp(self):
        self.src = SyntheticEMGSource()
        self.src.start()
        self.sc = ScenarioController(self.src)
        self.wk = EMGPipelineWorker(self.src, SignalProcessingPipeline(), GestureClassifier(), self.sc, _Off())
        self.dash = Dashboard(self.screen, self.sc)
        self.tel = TelemetryState()

    def frame(self, n=1):
        for _ in range(n):
            snap = self.wk.process_once(1 / 30)
        self.tel.signal_valid = snap["signal_valid"]
        self.dash.draw(snap["raw"], snap["filtered"], snap["rectified"], snap["envelope"], snap["features"],
                       snap["spectral"], self.tel, snap["gesture_state"], 1 / 30)
        return snap

    def test_layout_all_resolutions(self):
        d = self.dash
        for w, h in RES:
            d.surface = pygame.display.set_mode((w, h))
            d.resize((w, h))
            for view in Dashboard.VIEWS:
                d._on_nav_tab_click(view)
                self.frame()
                names = {"OVERVIEW": ["rect_osc_panel", "rect_env_panel", "rect_act_panel", "rect_gesture_panel"],
                         "SIGNALS": ["rect_osc_panel", "rect_env_panel", "rect_psd_panel", "rect_feat_panel"],
                         "SCENARIOS": ["rect_scen_panel", "rect_custom_panel", "rect_live_panel"]}[view]
                rects = [getattr(d, n) for n in names]
                self.assertIsNone(no_overlap(rects), f"{w}x{h} {view}")
                for r in rects:
                    self.assertTrue(d.rect_content.contains(r), f"{w}x{h} {view} {r}")
                hdr = [b.rect for b in d.nav_buttons] + [b.rect for b in (d.btn_pause, d.btn_reset, d.btn_udp, d.btn_debug, d.btn_help)]
                self.assertIsNone(no_overlap(hdr), f"{w}x{h} header")
                if view == "SCENARIOS":
                    self.assertIsNone(no_overlap([s.hitbox for s in d.sliders]), f"{w}x{h} sliders")
                    self.assertIsNone(no_overlap([r for r, _ in d.scenario_cards]), f"{w}x{h} cards")
        self.assertEqual(d.rect_footer.y, RES[-1][1] - 32)

    def test_all_13_scenarios_by_click_and_key(self):
        d = self.dash
        d._on_nav_tab_click("SCENARIOS")
        self.frame()
        self.assertEqual(len(d.scenario_cards), 13)
        for r, key in list(d.scenario_cards):
            click(d, r.center)
            self.assertEqual(self.sc.active_scenario, key)
        for k, expect in ((pygame.K_m, "50 Hz MAINS INTERFERENCE"), (pygame.K_0, "SIGNAL LOSS"), (pygame.K_1, "RELAXED")):
            d.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": k, "mod": 0, "unicode": ""}))
            self.assertEqual(self.sc.active_scenario, expect)

    def test_six_custom_controls(self):
        d = self.dash
        d._on_nav_tab_click("SCENARIOS")
        self.frame()
        src = self.src
        getters = {"ch1": lambda: src.target_activation[0], "ch2": lambda: src.target_activation[1],
                   "noise": lambda: src.noise_floor_uv, "mains": lambda: src.mains_50hz_amp_uv,
                   "artifact": lambda: src.artifact_strength, "scale": lambda: d.voltage_scale_uv}
        for s in d.sliders:
            before = {k: g() for k, g in getters.items()}
            x0, x1 = s.rect.x + int(s.rect.w * 0.15), s.rect.x + int(s.rect.w * 0.85)
            d.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"pos": (x0, s.rect.centery), "button": 1}))
            d.handle_event(pygame.event.Event(pygame.MOUSEMOTION, {"pos": (x1, s.rect.centery), "rel": (1, 0), "buttons": (1, 0, 0)}))
            d.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, {"pos": (x1, s.rect.centery), "button": 1}))
            after = {k: g() for k, g in getters.items()}
            changed = [k for k in before if abs(after[k] - before[k]) > 1e-6]
            self.assertEqual(changed, [s.param_id], f"{s.label} changed {changed}")
        self.assertEqual(self.sc.active_scenario, "CUSTOM")

    def test_actions_and_udp_sender_state(self):
        d = self.dash
        self.frame()
        click(d, d.btn_raw.rect.center); self.assertFalse(d.is_filtered_view)
        click(d, d.btn_filt.rect.center); self.assertTrue(d.is_filtered_view)
        click(d, d.btn_pause.rect.center); self.assertTrue(d.is_paused)
        click(d, d.btn_reset.rect.center); self.assertFalse(d.is_paused); self.assertEqual(self.sc.active_scenario, "RELAXED")
        click(d, d.btn_debug.rect.center); self.assertTrue(d.show_debug)
        click(d, d.btn_help.rect.center); self.assertTrue(d.show_help)
        click(d, (5, 5)); self.assertFalse(d.show_help)
        port = 5046
        rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); rx.bind(("127.0.0.1", port)); rx.settimeout(1.0)
        sender = UDPSender(host="127.0.0.1", port=port)
        d.btn_udp.callback = lambda: sender.stop() if sender.is_active() else sender.start()
        self.wk.sender = sender
        self.assertEqual(d._runtime(self.tel)["sender_state"], "OFF")
        click(d, d.btn_udp.rect.center)
        for _ in range(6):
            self.frame(); time.sleep(0.06)
        self.tel.udp_active = sender.is_active(); self.tel.udp_packets_sent = sender.packets_sent
        self.assertEqual(d._runtime(self.tel)["sender_state"], "SENDING")
        self.assertEqual(d.btn_udp.text, "Stop sending")
        data, _ = rx.recvfrom(4096)
        self.assertIn(b'"schema_version": 2', data)
        click(d, d.btn_udp.rect.center)
        self.assertFalse(sender.is_active())
        rx.close()

    def test_signal_quality_states(self):
        res = {}
        for key in ("RELAXED", "STRONG BOTH", "50 Hz MAINS INTERFERENCE", "POOR ELECTRODE CONTACT", "SIGNAL LOSS"):
            self.sc.apply_scenario(key)
            snap = self.frame(60)
            res[key] = emg_quality(snap["raw"], snap["filtered"], snap["signal_valid"])[0]
        self.assertEqual(res["RELAXED"], "VALID")
        self.assertEqual(res["STRONG BOTH"], "VALID")
        self.assertEqual(res["50 Hz MAINS INTERFERENCE"], "DEGRADED")
        self.assertEqual(res["POOR ELECTRODE CONTACT"], "DEGRADED")
        self.assertEqual(res["SIGNAL LOSS"], "INVALID")

    def test_unity_mapping_follows_profile(self):
        self.assertEqual(unity_mapping("HAND_CLENCH", 120, "Immediate")[0], "CONFIRM")
        self.assertEqual(unity_mapping("DOUBLE_CLENCH", 120, "Classic")[0], "BACK")
        self.assertTrue(unity_mapping("DOUBLE_CLENCH", 120, "Immediate")[0].startswith("ignored"))
        self.assertTrue(unity_mapping("FLEXOR_ACTIVATION", 1200, "Immediate")[0].startswith("BACK"))
        self.assertEqual(unity_mapping("FLEXOR_ACTIVATION", 1200, "Classic")[0], "PREVIOUS")
        self.assertEqual(unity_mapping("EXTENSOR_ACTIVATION", 200, "Immediate"), ("NEXT", "move +"))


if __name__ == "__main__":
    unittest.main()
