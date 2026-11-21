"""
Simulation Scenarios Module.
Defines predefined synthetic EEG test scenarios and manages smooth transitions
between signal states with neutral, non-medical labeling.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional
from eeg_generator import SyntheticEEGSource


@dataclass
class CustomEEGParameters:
    """Explicitly named, independently stored custom generator parameters.
    
    Guarantees strict parameter independence: modifying any single parameter
    does not affect any other parameter setting.
    """
    alpha_amp: float = 25.0        # µV (0.0 to 80.0)
    beta_amp: float = 8.0          # µV (0.0 to 50.0)
    theta_amp: float = 10.0        # µV (0.0 to 60.0)
    delta_amp: float = 15.0        # µV (0.0 to 50.0)
    noise_level: float = 5.0       # µV (0.0 to 35.0)
    mains_50hz_level: float = 0.0  # µV (0.0 to 40.0)
    artifact_strength: float = 1.0 # Multiplier (0.0 to 3.0)

    def to_dict(self) -> Dict[str, float]:
        return {
            "alpha_amp": float(self.alpha_amp),
            "beta_amp": float(self.beta_amp),
            "theta_amp": float(self.theta_amp),
            "delta_amp": float(self.delta_amp),
            "noise_level": float(self.noise_level),
            "mains_50hz_level": float(self.mains_50hz_level),
            "artifact_strength": float(self.artifact_strength),
            "artifact_prob": 0.02,
        }

    def copy(self) -> "CustomEEGParameters":
        return CustomEEGParameters(
            alpha_amp=float(self.alpha_amp),
            beta_amp=float(self.beta_amp),
            theta_amp=float(self.theta_amp),
            delta_amp=float(self.delta_amp),
            noise_level=float(self.noise_level),
            mains_50hz_level=float(self.mains_50hz_level),
            artifact_strength=float(self.artifact_strength),
        )

    def get(self, key: str, default: float = 0.0) -> float:
        return float(getattr(self, key, default))

    def set(self, key: str, value: float) -> None:
        if hasattr(self, key):
            setattr(self, key, float(value))


# Predefined baseline scenario parameter dictionaries
SCENARIO_PRESETS: Dict[str, Dict[str, float]] = {
    "REST": {
        "delta_amp": 15.0,
        "theta_amp": 10.0,
        "alpha_amp": 28.0,        # Simulated resting posterior alpha
        "beta_amp": 8.0,
        "noise_level": 4.0,
        "mains_50hz_level": 0.0,
        "artifact_prob": 0.03,
        "artifact_strength": 1.0,
    },
    "HIGH ALPHA": {
        "delta_amp": 12.0,
        "theta_amp": 8.0,
        "alpha_amp": 60.0,        # Simulated synchronized posterior alpha rhythms
        "beta_amp": 5.0,
        "noise_level": 3.0,
        "mains_50hz_level": 0.0,
        "artifact_prob": 0.01,
        "artifact_strength": 0.8,
    },
    "HIGH BETA": {
        "delta_amp": 10.0,
        "theta_amp": 8.0,
        "alpha_amp": 12.0,
        "beta_amp": 36.0,         # Simulated elevated beta band
        "noise_level": 5.0,
        "mains_50hz_level": 0.0,
        "artifact_prob": 0.02,
        "artifact_strength": 1.0,
    },
    "HIGH THETA": {
        "delta_amp": 18.0,
        "theta_amp": 45.0,        # Simulated frontal-central theta activity
        "alpha_amp": 14.0,
        "beta_amp": 6.0,
        "noise_level": 4.0,
        "mains_50hz_level": 0.0,
        "artifact_prob": 0.02,
        "artifact_strength": 1.0,
    },
    "NOISY ENVIRONMENT": {
        "delta_amp": 15.0,
        "theta_amp": 10.0,
        "alpha_amp": 20.0,
        "beta_amp": 10.0,
        "noise_level": 25.0,      # Simulated broadband noise
        "mains_50hz_level": 35.0, # Simulated 50 Hz mains interference
        "artifact_prob": 0.05,
        "artifact_strength": 1.2,
    },
    "MOTION ARTIFACT": {
        "delta_amp": 15.0,
        "theta_amp": 10.0,
        "alpha_amp": 22.0,
        "beta_amp": 8.0,
        "noise_level": 6.0,
        "mains_50hz_level": 0.0,
        "artifact_prob": 0.40,    # Simulated ocular blinks and baseline transients
        "artifact_strength": 2.2,
    },
    "SIGNAL LOSS": {
        "delta_amp": 15.0,
        "theta_amp": 10.0,
        "alpha_amp": 25.0,
        "beta_amp": 8.0,
        "noise_level": 4.0,
        "mains_50hz_level": 0.0,
        "artifact_prob": 0.02,
        "artifact_strength": 1.0,
    },
    "CUSTOM": {
        "delta_amp": 15.0,
        "theta_amp": 10.0,
        "alpha_amp": 25.0,
        "beta_amp": 8.0,
        "noise_level": 5.0,
        "mains_50hz_level": 0.0,
        "artifact_prob": 0.02,
        "artifact_strength": 1.0,
    },
}

SCENARIO_DESCRIPTIONS: Dict[str, str] = {
    "REST": "Synthetic resting-state scenario. Simulated moderate occipital alpha, low beta.",
    "HIGH ALPHA": "Synthetic high-alpha scenario. Simulated synchronized posterior alpha rhythms.",
    "HIGH BETA": "Synthetic high-beta scenario. Simulated elevated beta band.",
    "HIGH THETA": "Synthetic high-theta scenario. Simulated frontal-central theta activity.",
    "NOISY ENVIRONMENT": "Synthetic noisy environment. Simulated broadband noise + 50 Hz mains interference.",
    "MOTION ARTIFACT": "Synthetic motion artifact scenario. Simulated ocular blinks and baseline transients.",
    "SIGNAL LOSS": "Synthetic signal loss scenario. Simulated lead attenuation on CH2 (Fp2).",
    "CUSTOM": "Synthetic custom scenario. User-defined generator parameters.",
}

SCENARIO_LIST: List[str] = list(SCENARIO_PRESETS.keys())


class ScenarioController:
    """Manages active simulation scenario, parameter smoothing, and custom tuning.
    
    Guarantees strict parameter independence for custom EEG parameters, ensuring
    modifying any single setting preserves all other settings.
    """

    def __init__(self, generator: SyntheticEEGSource) -> None:
        self.generator = generator
        self.current_scenario: str = "REST"
        self.custom_params: CustomEEGParameters = CustomEEGParameters()
        SCENARIO_PRESETS["CUSTOM"] = self.custom_params.to_dict()
        self.apply_scenario("REST")

    def apply_scenario(self, scenario_name: str) -> None:
        """Switch active scenario with smooth transition."""
        if scenario_name not in SCENARIO_PRESETS:
            return

        self.current_scenario = scenario_name

        if scenario_name == "CUSTOM":
            preset = self.custom_params.to_dict()
            SCENARIO_PRESETS["CUSTOM"] = dict(preset)
        else:
            preset = SCENARIO_PRESETS[scenario_name]

        # Handle channel loss scenario
        if scenario_name == "SIGNAL LOSS":
            # Simulate electrode detachment / high impedance drop on CH2 (Fp2)
            self.generator.set_channel_loss([1], is_lost=True)
            self.generator.set_channel_loss([0, 2, 3], is_lost=False)
        else:
            # Restore all channels
            self.generator.set_channel_loss([0, 1, 2, 3], is_lost=False)

        # In motion artifact scenario, trigger a pulse immediately for visual confirmation
        if scenario_name == "MOTION ARTIFACT":
            self.generator.trigger_motion_artifact(strength=2.2)

        # Apply target parameters to generator for smooth interpolation
        self.generator.set_target_parameters(preset)

    def select_scenario(self, scenario_name: str) -> None:
        """Alias for apply_scenario for API consistency across simulation suites."""
        self.apply_scenario(scenario_name)

    def set_custom_parameter(self, param_key: str, value: float) -> None:
        """Set a single parameter when in CUSTOM scenario.
        
        Strictly preserves independent parameter storage:
        Updating param_key updates only that parameter in custom_params,
        leaving all other custom parameters unchanged.
        """
        self.custom_params.set(param_key, value)
        SCENARIO_PRESETS["CUSTOM"][param_key] = float(value)

        if self.current_scenario == "CUSTOM":
            if param_key in self.generator.params:
                self.generator.set_target_parameters({param_key: float(value)})
        else:
            # Switch to CUSTOM and load full custom baseline
            self.current_scenario = "CUSTOM"
            self.generator.set_target_parameters(self.custom_params.to_dict())

    def get_custom_parameters(self) -> Dict[str, float]:
        """Return the saved independent custom parameters."""
        return self.custom_params.to_dict()

    def get_current_parameters(self) -> Dict[str, float]:
        """Return currently active smoothed generator parameters."""
        return dict(self.generator.params)

    def get_target_parameters(self) -> Dict[str, float]:
        """Return generator's target parameters without smoothing lag."""
        return dict(self.generator.target_params)
