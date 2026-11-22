"""
Tests for the dashboard <-> pipeline process bridge: dashboard-style operations made
through MirrorProxy must leave the shadow objects and the real pipeline objects in the
same state, and duplicate service instances must be refused.
"""
import os
import sys
import unittest

pkg_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

import numpy as np

from emg_generator import SyntheticEMGSource
from process_bridge import MirrorProxy, apply_command
from scenarios import ScenarioController
from service_control import ServiceControl, query


class TestMirrorProxy(unittest.TestCase):
    def setUp(self):
        self.real_src = SyntheticEMGSource()
        self.real_scen = ScenarioController(self.real_src)
        self.targets = {"scen": self.real_scen, "src": self.real_src}
        self.sent = []

        def send(cmd):
            self.sent.append(cmd)
            apply_command(cmd, self.targets)  # what the pipeline process does

        self.sh_src = SyntheticEMGSource()
        self.sh_scen = ScenarioController(self.sh_src)
        self.src = MirrorProxy(self.sh_src, "src", send)
        self.scen = MirrorProxy(self.sh_scen, "scen", send, children={"source": self.src})

    def assertSame(self):
        for a in ("noise_floor_uv", "mains_50hz_amp_uv", "artifact_strength", "signal_valid",
                  "active_scenario", "is_double_clench_cycle", "is_intermittent"):
            self.assertEqual(getattr(self.sh_src, a), getattr(self.real_src, a), a)
        np.testing.assert_allclose(self.sh_src.target_activation, self.real_src.target_activation)
        self.assertEqual(self.sh_scen.active_scenario, self.real_scen.active_scenario)

    def test_scenario_switch_and_immediate_readback(self):
        self.scen.apply_scenario("DOUBLE CLENCH")
        # Read-back right after the call must already reflect the change (slider sync).
        self.assertTrue(self.scen.source.is_double_clench_cycle)
        self.assertSame()
        self.scen.apply_scenario("STRONG BOTH")
        self.assertSame()

    def test_custom_slider_operations(self):
        self.scen.active_scenario = "CUSTOM"
        self.scen.source.active_scenario = "CUSTOM"
        self.scen.source.set_activations(0.61, self.scen.source.target_activation[1])
        self.scen.source.set_parameters(noise_floor_uv=7.5)
        self.scen.source.set_parameters(mains_50hz_amp_uv=12.0)
        self.assertSame()
        self.assertTrue(all(c[0] in ("call", "set") for c in self.sent))


class TestServiceControl(unittest.TestCase):
    def test_single_instance_and_status(self):
        port = 5036
        a = ServiceControl(port, status_fn=lambda: {"service": "test"}, commands={"STOP": lambda: None})
        b = ServiceControl(port, status_fn=lambda: {}, commands={})
        try:
            self.assertTrue(a.acquire())
            self.assertFalse(b.acquire(), "a second instance must be refused")
            self.assertIn('"service": "test"', query(port, "STATUS"))
            self.assertIn('"ok": true', query(port, "STOP"))
        finally:
            a.close()
            b.close()


if __name__ == "__main__":
    unittest.main()
