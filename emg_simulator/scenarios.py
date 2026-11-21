"""
Simulation Scenarios and State Controller for the EMG Simulation Laboratory.
Provides 12 distinct educational sEMG physiological and artifact scenarios,
specifically calibrated to drive both continuous activation meters and the
discrete gesture classification layer (REST, FLEXOR, EXTENSOR, CLENCH, DOUBLE CLENCH, UNKNOWN).
"""

from dataclasses import dataclass
from typing import Dict, List, Optional
from emg_generator import SyntheticEMGSource


@dataclass
class ScenarioInfo:
    """Metadata and descriptions for an EMG simulation scenario."""
    key: str
    label: str
    description: str
    category: str


SCENARIOS: List[ScenarioInfo] = [
    ScenarioInfo(
        key="RELAXED",
        label="1: RELAXED",
        description="Resting state (REST): Minimal baseline activity and low noise floor.",
        category="PHYSIOLOGICAL",
    ),
    ScenarioInfo(
        key="LIGHT CONTRACTION",
        label="2: FLEXOR ACT",
        description="Isolated flexor contraction (FLEXOR_ACTIVATION): High flexor, low extensor.",
        category="PHYSIOLOGICAL",
    ),
    ScenarioInfo(
        key="EXTENSOR CONTRACTION",
        label="3: EXTENSOR ACT",
        description="Isolated extensor contraction (EXTENSOR_ACTIVATION): High extensor, low flexor.",
        category="PHYSIOLOGICAL",
    ),
    ScenarioInfo(
        key="STRONG BOTH",
        label="4: HAND CLENCH",
        description="Bilateral co-contraction (HAND_CLENCH): Both flexor and extensor simultaneously high.",
        category="PHYSIOLOGICAL",
    ),
    ScenarioInfo(
        key="SUSTAINED CONTRACTION",
        label="5: SUSTAINED",
        description="Prolonged continuous clench held over time (single event, no duplicate firing).",
        category="CONTRACTION_PATTERN",
    ),
    ScenarioInfo(
        key="INTERMITTENT CONTRACTION",
        label="6: INTERMITTENT",
        description="Alternating cyclic contraction and relaxation rhythm.",
        category="CONTRACTION_PATTERN",
    ),
    ScenarioInfo(
        key="DOUBLE CLENCH",
        label="7: DOUBLE CLENCH",
        description="Two discrete clench pulses separated by relaxation (DOUBLE_CLENCH event).",
        category="CONTRACTION_PATTERN",
    ),
    ScenarioInfo(
        key="FATIGUE-LIKE SIMULATION",
        label="8: FATIGUE-LIKE",
        description="Illustrative demo: Conduction velocity slowing shifts median frequency downward.",
        category="CONTRACTION_PATTERN",
    ),
    ScenarioInfo(
        key="MOTION ARTIFACT",
        label="9: MOTION ARTIFACT",
        description="Electrode cable movement: Low-frequency sway without triggering valid gestures.",
        category="ARTIFACT",
    ),
    ScenarioInfo(
        key="50 Hz MAINS INTERFERENCE",
        label="M: 50Hz MAINS",
        description="Power-line electromagnetic pickup: Visible 50 Hz sinusoidal leakage in raw trace.",
        category="ARTIFACT",
    ),
    ScenarioInfo(
        key="POOR ELECTRODE CONTACT",
        label="P: POOR CONTACT",
        description="High electrode-skin impedance: Elevated baseline noise, instability, and hum.",
        category="ARTIFACT",
    ),
    ScenarioInfo(
        key="SIGNAL LOSS",
        label="0: SIGNAL LOSS",
        description="Detached lead: Signal unavailable, marked INVALID, classifier returns UNKNOWN (not REST).",
        category="ANOMALY",
    ),
    ScenarioInfo(
        key="CUSTOM",
        label="C: CUSTOM",
        description="Manual continuous parameter bench: Direct manipulation of continuous activations.",
        category="MANUAL",
    ),
]


class ScenarioController:
    """Manages switching and parameter configuration across all simulation scenarios."""

    def __init__(self, emg_source: SyntheticEMGSource) -> None:
        self.source = emg_source
        self.active_scenario = "RELAXED"
        self.apply_scenario("RELAXED")

    def select_scenario(self, scenario_key: str) -> None:
        """Alias for apply_scenario for cross-laboratory API consistency."""
        self.apply_scenario(scenario_key)

    def apply_scenario(self, scenario_key: str) -> None:
        """Apply physiological, continuous activation, and artifact parameters."""
        self.active_scenario = scenario_key
        self.source.active_scenario = scenario_key

        if scenario_key == "RELAXED":
            self.source.set_activations(0.04, 0.04)
            self.source.set_parameters(
                noise_floor_uv=3.5,
                mains_50hz_amp_uv=0.0,
                artifact_strength=0.0,
                poor_contact_strength=0.0,
                signal_valid=True,
            )
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False

        elif scenario_key in ("LIGHT CONTRACTION", "FLEXOR_ACTIVATION"):
            # Isolated Flexor Activation: Flexor clearly high, Extensor quiet
            self.source.set_activations(0.60, 0.05)
            self.source.set_parameters(
                noise_floor_uv=3.5,
                mains_50hz_amp_uv=0.0,
                artifact_strength=0.0,
                poor_contact_strength=0.0,
                signal_valid=True,
            )
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False

        elif scenario_key in ("EXTENSOR CONTRACTION", "EXTENSOR_ACTIVATION"):
            # Isolated Extensor Activation: Extensor clearly high, Flexor quiet
            self.source.set_activations(0.05, 0.60)
            self.source.set_parameters(
                noise_floor_uv=3.5,
                mains_50hz_amp_uv=0.0,
                artifact_strength=0.0,
                poor_contact_strength=0.0,
                signal_valid=True,
            )
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False

        elif scenario_key in ("STRONG BOTH", "STRONG CONTRACTION", "HAND_CLENCH"):
            # Bilateral Co-Contraction / Hand Clench: both channels high simultaneously
            self.source.set_activations(0.85, 0.82)
            self.source.set_parameters(
                noise_floor_uv=3.5,
                mains_50hz_amp_uv=0.0,
                artifact_strength=0.0,
                poor_contact_strength=0.0,
                signal_valid=True,
            )
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False

        elif scenario_key == "SUSTAINED CONTRACTION":
            # Sustained hand clench held continuously
            self.source.set_activations(0.72, 0.70)
            self.source.set_parameters(
                noise_floor_uv=3.5,
                mains_50hz_amp_uv=0.0,
                artifact_strength=0.0,
                poor_contact_strength=0.0,
                signal_valid=True,
            )
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False

        elif scenario_key == "INTERMITTENT CONTRACTION":
            self.source.is_intermittent = True
            self.source.is_double_clench_cycle = False
            self.source.set_parameters(
                noise_floor_uv=3.5,
                mains_50hz_amp_uv=0.0,
                artifact_strength=0.0,
                poor_contact_strength=0.0,
                signal_valid=True,
            )

        elif scenario_key in ("DOUBLE CLENCH", "DOUBLE_CLENCH"):
            # Two distinct clench pulses separated by relaxation
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = True
            self.source.set_parameters(
                noise_floor_uv=3.5,
                mains_50hz_amp_uv=0.0,
                artifact_strength=0.0,
                poor_contact_strength=0.0,
                signal_valid=True,
            )

        elif scenario_key == "FATIGUE-LIKE SIMULATION":
            self.source.set_activations(0.70, 0.68)
            self.source.set_parameters(
                noise_floor_uv=3.5,
                mains_50hz_amp_uv=0.0,
                artifact_strength=0.0,
                poor_contact_strength=0.0,
                signal_valid=True,
            )
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False

        elif scenario_key == "MOTION ARTIFACT":
            # Baseline sway without meeting gesture threshold
            self.source.set_activations(0.12, 0.08)
            self.source.set_parameters(
                noise_floor_uv=4.0,
                mains_50hz_amp_uv=0.0,
                artifact_strength=1.3,
                poor_contact_strength=0.0,
                signal_valid=True,
            )
            self.source.trigger_transient_artifact(amplitude_uv=140.0, duration_sec=0.5)
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False

        elif scenario_key == "50 Hz MAINS INTERFERENCE":
            self.source.set_activations(0.12, 0.08)
            self.source.set_parameters(
                noise_floor_uv=3.5,
                mains_50hz_amp_uv=45.0,
                artifact_strength=0.0,
                poor_contact_strength=0.0,
                signal_valid=True,
            )
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False

        elif scenario_key == "POOR ELECTRODE CONTACT":
            self.source.set_activations(0.12, 0.08)
            self.source.set_parameters(
                noise_floor_uv=6.0,
                mains_50hz_amp_uv=15.0,
                artifact_strength=0.4,
                poor_contact_strength=1.0,
                signal_valid=True,
            )
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False

        elif scenario_key == "SIGNAL LOSS":
            self.source.set_activations(0.0, 0.0)
            self.source.set_parameters(
                noise_floor_uv=0.0,
                mains_50hz_amp_uv=0.0,
                artifact_strength=0.0,
                poor_contact_strength=0.0,
                signal_valid=False,
            )
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False

        elif scenario_key == "CUSTOM":
            self.source.is_intermittent = False
            self.source.is_double_clench_cycle = False
            self.source.set_parameters(signal_valid=True)

    def get_active_description(self) -> str:
        for s in SCENARIOS:
            if s.key == self.active_scenario:
                return s.description
        return ""
