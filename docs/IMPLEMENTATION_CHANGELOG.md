# Implementation changelog: BCI 3D Studio master upgrade

The two projects remain separate:

- **Python:** `D:\programs\major`, on git branch `feature/hands-free-studio`.
- **Unity:** `D:\Unity\Projects\My project (1)`. This project is not under version control. A backup was taken before any change: `D:\Unity\Projects\BCI3DStudio_backups\unity_pre_master_20261122_165204.zip`.

Packet schemas and UDP ports 5005/5006 are unchanged. No new Python or Unity packages were added.

---

## Phase 0: audit and protection

Starting points:

- **Python:** started from commit `d5fcf71`. The working branch `feature/hands-free-studio` was created from it, so earlier commits are untouched.
- **Unity:** a zip backup of `Assets`, `ProjectSettings` and `Packages` was taken before any change.

The audit found the following:

| Area | Finding |
|---|---|
| UI | IMGUI (`OnGUI`), and the IMGUI approach was kept. The menu buttons in the old heads-up display were decorative: clicking them did nothing. |
| Deformation | 2 modes and a fixed displacement of 0.35 units. It ran on the stock primitive meshes, so density control was impossible, and deformation was discarded on deselect. |
| Features | Camera control, lighting, save/load, undo, export, service management, calibration storage and session recording were all missing. |
| Back gesture | Depended on double clench. The stock DOUBLE CLENCH scenario never produced that event (see Phase 1.5). |
| Scene | `Assets/_Recovery/*.unity` was left untouched. |

---

## Phase A: reliability and responsiveness

| Change | Files | Why | Verified by |
|---|---|---|---|
| The pipeline runs in its own **process**, on a monotonic 30 Hz deadline scheduler. Acquisition is advanced by real elapsed time. A stall is clipped and counted rather than caught up in a burst. | `*/pipeline_worker.py`, `*/process_bridge.py`, `*/main.py` | Rendering had forced DSP down to 19–25 Hz. A thread was not enough: GIL contention still left EMG at 9.5–25 Hz with the dashboard open. | `test_pipeline_integration`, `test_pipeline_worker.py`, live STATUS checks |
| The UDP sender uses **deadline scheduling** (`perf_counter`) instead of a 50 ms gate checked on each tick. | `*/udp_sender.py` | Checking the gate only on 30 Hz ticks rounded the send rate down to about 15 Hz. | `test_sender_deadline_scheduler_reaches_20hz_from_30hz_calls`; measured 19.7–20.3 pkt/s |
| A confirmed event **bypasses** the scheduler (kept from Phase 1.5). | `emg_simulator/udp_sender.py` | Events exist on only one tick, so a rate-limited tick would lose them. | `test_gesture_event_bypasses_rate_limit` |
| **Process isolation** for the dashboards, using a shadow-object proxy. | `process_bridge.py`, `main.py` | The dashboard must not slow the pipeline. | EMG 30.09 Hz / 20.31 pkt/s with the dashboard visible; `test_process_bridge` |
| Dashboard hotspots: a card-surface cache, vectorised traces, and removal of fonts built eagerly in `getattr` defaults. | `emg_simulator/dashboard_ui.py`, `emg_simulator/visualization.py`, `eeg_simulator/brain_visualization.py` | Profiling found a 39 ms EMG frame and 484 font constructions per 60 frames. | Profiler: 39 → 22 ms (EMG), 20 → 17 ms (EEG) |
| **Headless service mode** (`--headless`, `--udp`, `--render-fps`, `--log`). | `*/main.py` | Run without a window. | 14–16 % of one core per service |
| **Control port** for each service (EEG 5015, EMG 5016), with commands `STATUS`, `UDP_ON`, `UDP_OFF`, `STOP` and `SCENARIO <name>`. The port also guards against a second instance. | `*/service_control.py` | Prevent duplicate instances and give Unity a way to manage the services. | A duplicate exited with code 3; `test_single_instance_and_status` |
| DOUBLE CLENCH scenario timing changed to 450 ms on / 300 ms off / 450 ms on. | `emg_simulator/emg_generator.py` | The old 220 ms pulses never crossed the confirmation threshold. Classifier thresholds were left unchanged. | `test_double_clench_scenario_one_event_per_cycle`, checked against the old timing as a negative control |
| A **reliable event queue**: bounded, and each event is consumed exactly once. Continuous values use the latest sample only. | `UDPManagerReliability.cs` | Events could be lost or duplicated when several arrived in one frame. | Acceptance logs |
| `[DefaultExecutionOrder(-100)]` on `UDPManager`. | same | Packets and events must be consumed in the same frame they are parsed. | parse → control p50 0.07 ms |
| `Application.runInBackground = true`. | same | The studio stalled whenever it lost focus. | Unity kept running unfocused during all runs |
| Receivers stop on `beforeAssemblyReload`, and bind with retry. | same | A script reload leaked the sockets. | Receivers recovered on their own after the leak |
| Services launch through `ShellExecute`. | `PythonServiceManager.cs` | Child processes inherited Unity's UDP sockets and kept ports 5005/5006 open after the editor exited. This was observed. | Root cause confirmed: the ports were freed once the inheriting processes stopped |
| **Interaction profiles** in a new state machine (A1). | `EMGCommandController.cs` | The single-clench wait was 1.13 s, and its 800 ms window was too short. | Wizard gesture test and acceptance |
| **Peak-release detector**, fast-release smoothing and a 250 ms control-freshness cut-off (A3). | same | Motion kept going briefly after the user relaxed. | Acceptance: transform and signal-loss tests |

The interaction profiles work as follows:

- **Immediate:** a clench confirms at once. Holding the flexor for 1 s means back, and that hold reverts the single "previous" step it started with.
- **Classic:** a double clench means back. A single clench waits until it is released, plus 750 ms.

## Phase B: Unity studio UI

`StudioUI.cs` was rewritten, still using IMGUI. It has:

- a top status bar with the EEG and EMG pills, latency, FPS, recording state, mode, Pause, Safe Stop, Help, Menu and the Guided/Advanced switch;
- a left panel for create, density, the object browser and selection information;
- a context-sensitive right inspector;
- a bottom panel for biosignals, network status and event history;
- a floating heads-up display over the viewport for menus, value adjustment, confirmations, calibration, help, Safe Stop and the setup wizard;
- a name tag over the selected object, and a badge showing the active mode.

The palette is graphite with cyan/teal, plus amber for EEG and emerald for EMG. The panel textures are generated in code as rounded 9-slice images. The layout scales to the screen height and always keeps at least 45 % of the width for the viewport.

`SignalMonitor.cs` is now anchored inside the viewport. It is the advanced telemetry drawer, opened with F1.

## Phase C: dashboards

- The visual identity is kept: EEG uses terracotta and amber, EMG uses emerald on charcoal.
- All three panels that described the EEG→Unity mapping were wrong. They now give the real mapping: α → deformation, β → glow and light.
- The ▯ glyph (U+2502) was missing from the font and has been replaced with `|`.
- EMG header pills no longer overlap the tabs at narrow widths.
- The anatomy disclaimer now reads "illustrative simulated activation, not measured muscle force".
- Screenshot tool: `tools/capture_dashboards.py`.

## Phase D: hands-free state machine

`EMGCommandController.cs` was rewritten with a data-driven menu model. Each item is one of: a submenu, an action, a toggle, or a value adjustment. In adjustment mode, flexor decreases, extensor increases, a clench accepts and back cancels the change.

**States:** Direct, Menu, SelectObject, ContinuousTransform, ContinuousCamera, AdjustValue, Confirm, Calibration, Help, Paused and SafeStop.

**Menus:** Create, Select, Transform, Deform & Density, Material & Glow, Lighting, Camera, Edit (undo/redo/duplicate/delete), Project (save/load/export/recording), Calibration, Settings (including Services and the wizard), Help, Pause, Safe Stop and Close.

**Camera:** `StudioCamera.cs` provides orbit, tilt, pan X/Y, zoom, focus and reset, all within clamped limits.

## Phase E: deformation and density

- `ProceduralMeshFactory.cs` builds cube, sphere and cylinder meshes with real topology at Low, Medium and High density.
- `DesignObjectMarker.cs` now stores each object's state and owns its mesh.
- `MeshDeformer.cs` provides 7 deformation modes:
  - displacement is limited to 15 % of the object's radius by default, and 25 % at most in Advanced mode, with a hard clamp on every vertex;
  - deformation persists for each object and uses reused vertex buffers.
- `EEGVisualController.cs` maps EEG through calibration, with a dead zone, smoothing and neutral decay. It has a FORM and a LIGHT profile, and switching between them cross-fades.

## Phase F: material and lighting

- `MaterialEditor.cs`:
  - colour presets, or custom hue, saturation and value;
  - HDR emission from 0 to 4;
  - EEG β drives glow on the selected object;
  - colour changes cross-fade.
- `StudioLighting.cs` creates one controlled point light and uses the scene's existing key light. It has three profiles: emission only, emission plus light, and manual.

## Phase G: EMG visualisation in Unity

- The anatomy images were cropped, rotated and aligned for Unity. All mask pixels fall on the limb, which was checked to 100 %. They are stored in `Assets/Resources/Anatomy/`.
- Overlays are tinted by live activation.
- The view states are REST, co-contraction, unknown/poor contact and signal loss.

## Phase H: persistence

- `ProjectData.cs` defines the versioned save format.
- `ProjectManager.cs`:
  - 5 save slots;
  - each write goes to a temporary file first and keeps a `.bak` copy;
  - a corrupt or newer-version file is rejected and the scene is left unchanged;
  - OBJ and MTL export.
- `UndoHistory.cs` keeps up to 64 steps, recorded automatically for create and delete. A continuous movement is grouped into one step per contraction. Lighting and camera changes are also recorded.

## Phases I–K: services, wizard, calibration, safety, recording

| Area | Implementation |
|---|---|
| Service management | `PythonServiceManager.cs`: start, stop and restart services, adopt one that is already running, and poll its status |
| Setup wizard | `StartupWizard.cs`: 8 guided steps |
| Settings | `StudioSettings.cs`: saved to JSON |
| Calibration | `CalibrationManager.cs` covers both signals. The simulator can provide the stimulus for each step, and each discrete gesture gets a relaxed lead-in. |
| Safety | Safe Stop, Pause, confirmation dialogs that default to "No", and stale-data neutralisation |
| Session recording | `SessionRecorder.cs` writes `events.jsonl`, `telemetry.csv`, `experiment_results.csv`, `errors.log` and `summary.json` (with p50/p95/p99/max/n statistics) |

EEG calibration measures the rest baseline, its variability, and the active α and β responses. EMG calibration measures rest, flexor and extensor levels, and runs a confirm test and a back test.

## Tools

| Tool | Purpose |
|---|---|
| `tools/acceptance/run_acceptance.py` | Closed-loop, hands-free acceptance driver |
| `tools/services/bci_services.py` with `start_services.bat`, `stop_services.bat` and `status_services.bat` | Start, stop and check the services |
| `tools/capture_dashboards.py` | Capture dashboard screenshots |

## Defects found and fixed during live testing

| # | Defect | Fix |
|---|---|---|
| 1 | `PythonServiceManager.Start(k, headless)` collided with Unity's `Start` message ("Start() can not take parameters") | Renamed to `StartService` |
| 2 | EMG calibration's confirm step failed: the simulator went straight from the extensor scenario into a clench, so the classifier correctly stayed in EXTENSOR | Relaxed lead-in schedules |
| 3 | UDP ports were held by sockets inherited by child processes | `ShellExecute` launch, cleanup on reload, bind with retry |
| 4 | The wizard's test stimulus used a 0.1 s timing window, so it could be missed | Flag-based schedule |
| 5 | The session logs only flushed when `frameCount % 120 == 0` happened on a telemetry frame | `AutoFlush`, plus a 0.5 s timer |
| 6 | The diagnostic recorder used `GetInstanceID()`, which is obsolete-as-error in Unity 6.6 | Replaced |
