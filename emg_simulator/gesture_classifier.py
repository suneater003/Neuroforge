"""
Deterministic Feature-Based Surface EMG Gesture Classifier.
Second-layer processing pipeline extracting discrete motor gestures from continuous sEMG features:
- Continuous EMG Features -> Gesture Classifier -> Discrete Gesture Event
- Hysteresis prevention against threshold chatter
- Temporal debouncing and single-event confirmation
- Finite State Machine (IDLE, FLEXOR, EXTENSOR, CLENCH, WAITING_FOR_SECOND_CLENCH, COOLDOWN)
- Explicit distinction between sustained single clench and temporal double clench
- Rule-based transparent confidence scoring (not machine learning probability)
- Event history logging (last 10 events)
"""

import time
from typing import Dict, List, Optional, Tuple, Any

from config import (
    DOUBLE_CLENCH_MAX_INTERVAL_MS,
    DOUBLE_CLENCH_MIN_GAP_MS,
    FUTURE_UNITY_COMMANDS,
    GESTURE_ACTIVATION_OFF_THRESH,
    GESTURE_ACTIVATION_ON_THRESH,
    GESTURE_COOLDOWN_MS,
    GESTURE_ISOLATION_RATIO,
    GESTURE_REST_THRESH,
    MIN_GESTURE_DURATION_MS,
)
from data_models import ChannelFeatures, ClassifierState, GestureClass, GestureEvent, GestureState


class GestureClassifier:
    """Production-grade deterministic rule-based sEMG gesture state machine."""

    def __init__(
        self,
        on_thresh: float = GESTURE_ACTIVATION_ON_THRESH,
        off_thresh: float = GESTURE_ACTIVATION_OFF_THRESH,
        rest_thresh: float = GESTURE_REST_THRESH,
        min_duration_ms: float = MIN_GESTURE_DURATION_MS,
        cooldown_ms: float = GESTURE_COOLDOWN_MS,
        double_clench_max_interval_ms: float = DOUBLE_CLENCH_MAX_INTERVAL_MS,
        double_clench_min_gap_ms: float = DOUBLE_CLENCH_MIN_GAP_MS,
        isolation_ratio: float = GESTURE_ISOLATION_RATIO,
    ) -> None:
        self.on_thresh = on_thresh
        self.off_thresh = off_thresh
        self.rest_thresh = rest_thresh
        self.min_duration_ms = min_duration_ms
        self.cooldown_ms = cooldown_ms
        self.double_clench_max_interval_ms = double_clench_max_interval_ms
        self.double_clench_min_gap_ms = double_clench_min_gap_ms
        self.isolation_ratio = isolation_ratio

        # State machine tracking
        self.current_state: ClassifierState = ClassifierState.IDLE
        self.current_gesture: GestureClass = GestureClass.REST
        self.confidence: float = 0.0
        self.gesture_duration_ms: float = 0.0

        # Timing states
        self._candidate_gesture: Optional[GestureClass] = None
        self._candidate_start_time: float = 0.0
        self._state_entry_time: float = 0.0
        self._cooldown_start_time: float = 0.0
        self._has_emitted_event: bool = False

        # Double-clench detection state
        self._first_clench_release_time: float = 0.0

        # Event History (Last 10 events)
        self.last_event: Optional[GestureEvent] = None
        self.recent_events: List[GestureEvent] = []
        self.max_history: int = 10

    def reset(self) -> None:
        """Reset state machine to default resting condition."""
        self.current_state = ClassifierState.IDLE
        self.current_gesture = GestureClass.REST
        self.confidence = 0.0
        self.gesture_duration_ms = 0.0
        self._candidate_gesture = None
        self._candidate_start_time = 0.0
        self._state_entry_time = 0.0
        self._cooldown_start_time = 0.0
        self._has_emitted_event = False
        self._first_clench_release_time = 0.0
        self.last_event = None
        self.recent_events.clear()

    def process(
        self,
        features: Dict[str, ChannelFeatures],
        timestamp: Optional[float] = None,
        signal_valid: bool = True,
    ) -> Tuple[GestureState, Optional[GestureEvent]]:
        """Process continuous sEMG features and step the gesture state machine.
        
        Returns:
            state: GestureState snapshot of current classification layer
            new_event: Newly confirmed GestureEvent if one occurred this step, else None
        """
        now = time.time() if timestamp is None else float(timestamp)

        # 1. Handle Signal Loss anomaly immediately
        if not signal_valid:
            self.current_state = ClassifierState.IDLE
            self.current_gesture = GestureClass.UNKNOWN
            self.confidence = 0.0
            self.gesture_duration_ms = 0.0
            self._candidate_gesture = None
            self._has_emitted_event = False
            return self._build_state(), None

        # Extract continuous activation levels
        flexor_act = features.get("forearm_flexor", ChannelFeatures()).activation
        extensor_act = features.get("forearm_extensor", ChannelFeatures()).activation

        new_event: Optional[GestureEvent] = None

        # 2. State Machine Execution
        if self.current_state == ClassifierState.COOLDOWN:
            elapsed_cd_ms = (now - self._cooldown_start_time) * 1000.0
            if elapsed_cd_ms >= self.cooldown_ms:
                # Return to IDLE once cooldown expires and signals are back near baseline
                if flexor_act < self.off_thresh and extensor_act < self.off_thresh:
                    self.current_state = ClassifierState.IDLE
                    self.current_gesture = GestureClass.REST
                    self._has_emitted_event = False
            self.gesture_duration_ms = elapsed_cd_ms

        elif self.current_state == ClassifierState.WAITING_FOR_SECOND_CLENCH:
            elapsed_wait_ms = (now - self._first_clench_release_time) * 1000.0

            # Check if second clench starts
            is_clench_input = (flexor_act >= self.on_thresh and extensor_act >= self.on_thresh)

            if is_clench_input and elapsed_wait_ms >= self.double_clench_min_gap_ms:
                # Potential second clench pulse detected!
                if self._candidate_gesture != GestureClass.DOUBLE_CLENCH:
                    self._candidate_gesture = GestureClass.DOUBLE_CLENCH
                    self._candidate_start_time = now

                cand_dur_ms = (now - self._candidate_start_time) * 1000.0
                if cand_dur_ms >= self.min_duration_ms:
                    # Confirmed DOUBLE_CLENCH!
                    self.current_state = ClassifierState.COOLDOWN
                    self.current_gesture = GestureClass.DOUBLE_CLENCH
                    self._cooldown_start_time = now
                    conf = self._compute_confidence(GestureClass.DOUBLE_CLENCH, flexor_act, extensor_act)
                    self.confidence = conf
                    self.gesture_duration_ms = cand_dur_ms

                    new_event = GestureEvent(
                        gesture=GestureClass.DOUBLE_CLENCH.value,
                        timestamp=now,
                        confidence=conf,
                        duration_ms=cand_dur_ms,
                        future_unity_command=FUTURE_UNITY_COMMANDS.get(GestureClass.DOUBLE_CLENCH.value, "NONE"),
                    )
                    self._record_event(new_event)
            elif elapsed_wait_ms > self.double_clench_max_interval_ms:
                # Timeout waiting for second clench: cycle back to IDLE
                self.current_state = ClassifierState.IDLE
                self.current_gesture = GestureClass.REST
                self._candidate_gesture = None
                self._has_emitted_event = False

        elif self.current_state == ClassifierState.IDLE:
            # Determine potential gesture candidate
            cand = self._evaluate_candidate(flexor_act, extensor_act)

            if cand != self._candidate_gesture:
                self._candidate_gesture = cand
                self._candidate_start_time = now

            cand_dur_ms = (now - self._candidate_start_time) * 1000.0

            if cand == GestureClass.REST:
                self.current_gesture = GestureClass.REST
                self.confidence = self._compute_confidence(GestureClass.REST, flexor_act, extensor_act)
                self.gesture_duration_ms = cand_dur_ms

            elif cand in (GestureClass.FLEXOR_ACTIVATION, GestureClass.EXTENSOR_ACTIVATION, GestureClass.HAND_CLENCH):
                if cand_dur_ms >= self.min_duration_ms:
                    # Confirmed initial gesture
                    if cand == GestureClass.HAND_CLENCH:
                        self.current_state = ClassifierState.CLENCH
                    elif cand == GestureClass.FLEXOR_ACTIVATION:
                        self.current_state = ClassifierState.FLEXOR
                    elif cand == GestureClass.EXTENSOR_ACTIVATION:
                        self.current_state = ClassifierState.EXTENSOR

                    self.current_gesture = cand
                    self._state_entry_time = now
                    conf = self._compute_confidence(cand, flexor_act, extensor_act)
                    self.confidence = conf
                    self.gesture_duration_ms = cand_dur_ms

                    if not self._has_emitted_event:
                        new_event = GestureEvent(
                            gesture=cand.value,
                            timestamp=now,
                            confidence=conf,
                            duration_ms=cand_dur_ms,
                            future_unity_command=FUTURE_UNITY_COMMANDS.get(cand.value, "NONE"),
                        )
                        self._record_event(new_event)
                        self._has_emitted_event = True

        elif self.current_state in (ClassifierState.CLENCH, ClassifierState.FLEXOR, ClassifierState.EXTENSOR):
            # Active ongoing gesture state: evaluate whether contraction is released using OFF_THRESH (hysteresis)
            held_dur_ms = (now - self._state_entry_time) * 1000.0
            self.gesture_duration_ms = held_dur_ms

            if self.current_state == ClassifierState.CLENCH:
                # Check if clench is released (both channels drop below OFF threshold)
                if flexor_act < self.off_thresh or extensor_act < self.off_thresh:
                    # Clench released: enter waiting state for potential second clench pulse
                    self.current_state = ClassifierState.WAITING_FOR_SECOND_CLENCH
                    self._first_clench_release_time = now
                    self._candidate_gesture = None
                    self.current_gesture = GestureClass.REST

            elif self.current_state == ClassifierState.FLEXOR:
                if flexor_act < self.off_thresh:
                    # Flexor contraction released -> enter cooldown
                    self.current_state = ClassifierState.COOLDOWN
                    self._cooldown_start_time = now
                    self.current_gesture = GestureClass.REST
                    self._has_emitted_event = False

            elif self.current_state == ClassifierState.EXTENSOR:
                if extensor_act < self.off_thresh:
                    # Extensor contraction released -> enter cooldown
                    self.current_state = ClassifierState.COOLDOWN
                    self._cooldown_start_time = now
                    self.current_gesture = GestureClass.REST
                    self._has_emitted_event = False

        return self._build_state(), new_event

    def _evaluate_candidate(self, flexor_act: float, extensor_act: float) -> GestureClass:
        """Classify current instantaneous activation state against configurable thresholds."""
        # 1. Rest condition: both channels below rest threshold
        if flexor_act <= self.rest_thresh and extensor_act <= self.rest_thresh:
            return GestureClass.REST

        # 2. Both channels above activation threshold -> Hand Clench
        if flexor_act >= self.on_thresh and extensor_act >= self.on_thresh:
            return GestureClass.HAND_CLENCH

        # 3. Flexor isolated activation (Flexor high, Extensor low)
        if flexor_act >= self.on_thresh and extensor_act < self.off_thresh:
            if flexor_act >= (extensor_act * self.isolation_ratio):
                return GestureClass.FLEXOR_ACTIVATION

        # 4. Extensor isolated activation (Extensor high, Flexor low)
        if extensor_act >= self.on_thresh and flexor_act < self.off_thresh:
            if extensor_act >= (flexor_act * self.isolation_ratio):
                return GestureClass.EXTENSOR_ACTIVATION

        return GestureClass.UNKNOWN

    def _compute_confidence(
        self,
        gesture: GestureClass,
        flexor_act: float,
        extensor_act: float,
    ) -> float:
        """Calculate rule-based confidence score based on threshold margin and channel balance.
        
        NOTE: This is a transparent heuristic engineering score, NOT a machine-learning probability.
        """
        if gesture == GestureClass.REST:
            max_act = max(flexor_act, extensor_act)
            return max(0.5, min(1.0, 1.0 - (max_act / max(0.01, self.rest_thresh)) * 0.4))

        elif gesture in (GestureClass.HAND_CLENCH, GestureClass.DOUBLE_CLENCH):
            # Margin above trigger threshold
            min_act = min(flexor_act, extensor_act)
            margin = (min_act - self.on_thresh) / max(0.01, 1.0 - self.on_thresh)
            # Channel balance: 1.0 when both activations are equal
            max_act = max(flexor_act, extensor_act, 1e-4)
            balance = 1.0 - (abs(flexor_act - extensor_act) / max_act)
            conf = 0.50 + 0.30 * min(1.0, max(0.0, margin)) + 0.20 * max(0.0, balance)
            return round(max(0.50, min(0.99, conf)), 2)

        elif gesture == GestureClass.FLEXOR_ACTIVATION:
            margin = (flexor_act - self.on_thresh) / max(0.01, 1.0 - self.on_thresh)
            contrast = (flexor_act - extensor_act) / max(0.01, flexor_act)
            conf = 0.50 + 0.30 * min(1.0, max(0.0, margin)) + 0.20 * max(0.0, contrast)
            return round(max(0.50, min(0.99, conf)), 2)

        elif gesture == GestureClass.EXTENSOR_ACTIVATION:
            margin = (extensor_act - self.on_thresh) / max(0.01, 1.0 - self.on_thresh)
            contrast = (extensor_act - flexor_act) / max(0.01, extensor_act)
            conf = 0.50 + 0.30 * min(1.0, max(0.0, margin)) + 0.20 * max(0.0, contrast)
            return round(max(0.50, min(0.99, conf)), 2)

        return 0.25

    def _record_event(self, event: GestureEvent) -> None:
        """Append event to history, maintaining bounded length."""
        self.last_event = event
        self.recent_events.insert(0, event)
        if len(self.recent_events) > self.max_history:
            self.recent_events.pop()

    def _build_state(self) -> GestureState:
        return GestureState(
            current_gesture=self.current_gesture.value,
            current_state=self.current_state.value,
            confidence=self.confidence,
            duration_ms=self.gesture_duration_ms,
            last_event=self.last_event,
            recent_events=list(self.recent_events),
        )
