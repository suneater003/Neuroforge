# Experiment protocol: hybrid EEG–EMG creation sessions

This protocol is for **engineering evaluation of a simulation-first system**: timing, reliability and interaction design. It is not a protocol for human-subject or clinical research. Any study with participants would need ethics approval and real acquisition hardware.

## 1. Aims

1. Measure the latency of each stage, from synthetic signal to studio command.
2. Measure how reliably discrete gestures are delivered and dispatched. Target: no event loss and no unintended destructive actions.
3. Measure how quickly control is neutralised after rest or signal loss.
4. Record complete creative workflows so they can be repeated.

## 2. Setup

| Item | Setting |
|---|---|
| Workstation | Windows, 16 GB RAM, Unity 6000.6.9f1 Editor (Play Mode) or a standalone build |
| EEG service | 4 channels at 256 Hz; DSP at 30 Hz; UDP at 20 Hz to 127.0.0.1:5005 |
| EMG service | 2 channels at 1000 Hz; features and classifier at 30 Hz; UDP at 20 Hz to 127.0.0.1:5006, plus event packets that are sent immediately |
| Services | Headless (`start_services.bat`) so that dashboard rendering cannot affect timing |
| Studio | Gesture profile Immediate (or Classic, if that is the condition under test); EEG profile FORM |
| Calibration | Run both calibrations before each session and record their validity |

## 3. Procedure

1. Start the services. Check that `status_services.bat` reports 30 Hz DSP and about 20 pkt/s for each.
2. Press Play. Complete the startup wizard, or skip any step that is already calibrated.
3. Confirm that session recording is on (● REC). The session ID is anonymous, for example `S20261122-121533-2065`.
4. Run the task set: either the four workflows in `USER_GUIDE.md` §17, or the automated driver:
   ```
   python tools\acceptance\run_acceptance.py
   ```
   The driver presents synthetic gestures through the services' `SCENARIO` control command. It reads Unity's session log to decide each next step, so every command passes through the full signal path.
5. Signal-loss probes: send `UDP_OFF` to EEG for 4 s, then `UDP_ON`. Do the same for EMG while an object is being moved.
6. Stop recording (**Project → Session recording**). This writes `summary.json`.

## 4. Recorded data

All files are under `…\BCI3DStudio\Sessions\<session-id>\`.

| File | Content |
|---|---|
| `events.jsonl` | One JSON object per event: `session_start/end`, `state`, `focus` (menu, item, index), `command` / `command_rejected` (gesture, command, reason, state, selected object, parse→dispatch ms), `adjust`, `history_push` (before/after transform, density, deformation and material), `undo` / `redo`, `status`, `wizard_*`, `eeg_profile`, `safe_stop` |
| `telemetry.csv` | Sampled at 10 Hz: EEG state and α/β/activity values (raw and normalised), EMG state, activations, gesture, confidence and duration, signal validity, packet ages, received/accepted/rejected/dropped counts, receive rates, queue and event-queue depth, controller state, differential, FPS, frame time, object count, selection, effective deformation intensity, emission, point-light intensity, camera yaw/pitch/distance and selected position |
| `experiment_results.csv` | One row per discrete command: gesture, command, accepted, reason, state, selection, parse→dispatch ms, classifier confirmation ms |
| `errors.log` | Unity warnings and errors raised during the session |
| `summary.json` | Metadata (versions, profiles, sampling rates, calibration values), network counters, event-queue counters, and `latency_ms` statistics for each stage (n, min, p50, p95, p99, max) |

Full-rate raw EEG and EMG are **not** recorded: the services transmit features only, so the studio never receives raw samples. To capture raw signals, record them on the simulator side.

## 5. Latency stages (`summary.json → latency_ms`)

| Key | Stage measured | Clock |
|---|---|---|
| `eeg_source_to_unity_age_ms` / `emg_source_to_unity_age_ms` | Packet creation (Python) → Unity parse | Unix wall clock on the same machine, ±1 ms resolution |
| `eeg_receive_to_parse_ms` / `emg_receive_to_parse_ms` | UDP socket receive (background thread) → main-thread parse | Monotonic (Stopwatch) |
| `eeg_parse_to_visual_ms` | Parse → EEG controller update | Monotonic |
| `emg_parse_to_control_ms` | Parse → EMG controller | Monotonic |
| `emg_parse_to_command_ms` | Event parse → command dispatch | Monotonic |
| `emg_classifier_confirmation_ms` | The classifier's own confirmation duration for each event | Python |
| `emg_rest_to_neutral_ms` | REST recognised → control neutral | Monotonic |
| `emg_classic_single_clench_wait_ms` | Classic profile: single clench → dispatch | Monotonic |
| `unity_frame_ms` | Unity frame time | Monotonic |

Python-side stages are not in `summary.json`; measure them with the services' STATUS command and the test suites:

- DSP tick duration, from `last_tick_ms` and `max_tick_ms` in STATUS;
- tick rate and send rate, from STATUS;
- sender scheduling, from `test_pipeline_worker.py` and `test_pipeline_integration.py`.

**Not measured:** photon (display) latency, which needs external measurement hardware.

## 6. Analysis

- Report n, p50, p95, p99 and max for each stage, **separately for EEG and EMG**.
- Event integrity: compare the classifier events sent (the service's `packets_sent` for event packets, or the driver log) with Unity's `events_queued` and `command` rows. Count every `command_rejected` and its reason.
- Destructive safety: every `Deleted`, `Loaded` or overwrite status must be preceded by a `Confirm` state and an explicit YES pulse.
- Neutralisation: in `telemetry.csv`, find the first row with `differential = 0` after `emg_state` turns `Stale`, or after the gesture turns `REST`.

## 7. Reporting rules

- Always label results as coming from a **synthetic simulation**.
- Never present the synthetic classifier as a measure of human recognition accuracy.
- Keep published findings (`RESEARCH_REFERENCES.md`), implemented features and measured results apart.
