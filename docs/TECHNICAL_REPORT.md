# BCI 3D Studio: technical report

A simulation-first, hybrid EEG–EMG framework for hands-free procedural 3D creation. This report covers the system architecture, the main algorithms and the design decisions behind them. Measured results are in `TEST_RESULTS.md` and the change history is in `IMPLEMENTATION_CHANGELOG.md`.

## 1. Architecture

```
 EEG service (Python, D:\programs\major\eeg_simulator)      EMG service (Python, …\emg_simulator)
 ┌───────────────────────────────────────────┐              ┌──────────────────────────────────────────┐
 │ pipeline process (own interpreter/GIL)     │              │ pipeline process                          │
 │  256 Hz synthetic 4-ch EEG ─► DSP @30 Hz  │              │ 1 kHz synthetic 2-ch sEMG ─► DSP @30 Hz   │
 │  (Butterworth, Welch PSD, band power,     │              │ (filter, rectify, envelope, RMS/MAV, PSD) │
 │   relative power, activity index)         │              │ ─► rule-based classifier FSM @30 Hz       │
 │  ─► UDP sender, deadline-scheduled 20 Hz  │              │ ─► UDP sender 20 Hz + immediate events    │
 │  control port 5015 (STATUS/STOP/SCENARIO) │              │ control port 5016                         │
 └───────────────▲───────────────────────────┘              └───────────────▲──────────────────────────┘
   optional dashboard process (Pygame, renders snapshots,     optional dashboard process (same pattern)
   forwards UI edits through shadow-object proxies)
                 │ UDP 127.0.0.1:5005 (JSON, unchanged schema)              │ UDP :5006 (schema v2, unchanged)
                 ▼                                                            ▼
 Unity 6 studio (D:\Unity\Projects\My project (1), MainStudio.unity)
  UDPManager: 2 receive threads ─► bounded queues ─► main-thread strict JSON validation
              latest value for continuous data + reliable exactly-once EMG event queue
  EMGCommandController (state machine) ─► ObjectInteraction / StudioCamera / menus / project ops
  EEGVisualController (calibrated mapping) ─► MeshDeformer / MaterialEditor / StudioLighting
  ObjectSpawner + ProceduralMeshFactory + DesignObjectMarker (per-object state and mesh)
  UndoHistory · ProjectManager (save/load/OBJ) · CalibrationManager · SessionRecorder
  PythonServiceManager · StartupWizard · StudioUI (IMGUI) · SignalMonitor (F1 drawer)
```

All new Unity components are added at runtime by `UDPManager.EnsureStudioComponents()`, so the scene file did not need editing.

## 2. Real-time scheduling (Python)

**Why a separate process.** When the Pygame dashboard rendered on the same interpreter, the DSP rate fell from 30 Hz to 19–25 Hz. Moving the pipeline to a thread did not help enough: the EMG tick rate was 9.5–25 Hz, because of GIL contention between the render loop and numpy/scipy work. Running the pipeline in its own process fixes this. The measured EMG tick rate is now 30.09 Hz with the dashboard open.

**Acquisition.** Each tick advances the generator by the real `perf_counter` elapsed time, so exactly 256 or 1000 samples are produced per second; the measured EEG rate is 256.0 samples/s. A stall longer than 250 ms is clipped and counted as `acquisition_gaps` rather than generated in a catch-up burst.

**DSP ticks.** Deadlines are spaced at a fixed 1/30 s. If a tick runs more than one period late, the next deadline is re-based on the current time; ticks are never fired back to back. The wait uses `time.sleep`, which has high resolution on Windows in Python 3.11. `Event.wait` would be quantised to the 15.6 ms system tick.

**UDP send scheduling.** Each send advances the next deadline by exactly 50 ms (also re-based if more than one period late). With 30 Hz calls, this gives a true average of 20 Hz, sent with a 33/67 ms gap pattern. The previous scheme effectively sent only every second tick, about 15 Hz. A confirmed EMG event is sent immediately, outside the schedule, because it exists on only one classifier tick.

**Dashboard proxies.** The dashboard keeps *shadow* instances of the real `ScenarioController` and generator classes. `MirrorProxy` applies each call to the shadow first, so the dashboard reads consistent values straight away (for example, slider positions after a scenario change), and then forwards the same call to the pipeline. In the other direction, snapshots are published by a separate thread at up to 30 Hz, so a slow dashboard can never block the pipeline.

## 3. Unity networking

The packet schemas and validation rules are unchanged from Phase 1, with one deliberate exception below.

| Element | Behaviour |
|---|---|
| Receivers | One background thread per stream. Each bounded queue holds 64 packets. |
| Parsing | On the main thread, with `[DefaultExecutionOrder(-100)]` so that controllers consume data in the same frame it is parsed. |
| Continuous data | The latest packet only (`LatestEEG`, `LatestEMG`). |
| Discrete events | Every accepted packet that carries an event is copied into a FIFO of up to 32 entries, which the controller drains each frame. Each event is consumed exactly once, and none can be lost when several packets arrive in one frame. |
| Validator change | The upper bound on `duration_ms` was removed. It had rejected every packet once REST lasted more than 10 minutes (Defect 7 in `TEST_RESULTS.md`). |
| Robustness | Receivers stop on `beforeAssemblyReload`, bind with a 2 s retry, and `runInBackground` is on. Services are launched with `ShellExecute` so they cannot inherit Unity's sockets. |

## 4. EMG control flow

```
classifier event ─► UDP (immediate) ─► Unity event FIFO ─► gates: confidence ≥0.60, duration ≥100 ms,
                 cooldown 0.38 s ─► profile logic ─► state-machine command (PREVIOUS/NEXT/CONFIRM/BACK)
continuous: packet ─► calibrated u = norm(ext) − norm(flex) ─► dead zone ─► |·|^1.4 acceleration
            ─► × gain, clamp ─► peak-release detector ─► attack 80 ms / release 30 ms smoothing ─► transform or camera
```

**Interaction profiles.**

- *Immediate* (default): a clench confirms on dispatch. Back is a flexor contraction held for at least 1000 ms of classifier FLEXOR duration. That same contraction first produced one "previous" pulse; the controller reverts it before going back. Double-clench events are ignored, so a double clench can never confirm twice.
- *Classic*: a single clench is held pending until the classifier reports the clench released **and** 750 ms have passed (the classifier's 700 ms double-clench window plus 50 ms). A double clench cancels the pending clench and goes back.

**Release (Phase A3).** The controller records the peak |u| of the current contraction. When |u| falls below 55 % of that peak, the output is forced to zero: the muscle is relaxing, so motion stops before the classifier's hysteresis would release. Control is also neutralised when:

- the classifier reports REST, UNKNOWN or HAND_CLENCH;
- the newest packet is more than 250 ms old;
- the signal is invalid;
- the stream is stale or lost;
- the studio is in Safe Stop or Pause.

**Gestures by state.** Pulses navigate only in Menu, SelectObject, AdjustValue and Confirm. Sustained activity moves things only in ContinuousTransform and ContinuousCamera. The two modes never mix.

## 5. EEG control flow

```
relative α, β (0..1) ─► calibrated normalisation  u = (x − rest)/(active − rest)
                     ─► dead zone ─► × sensitivity ─► clamp [0,1] ─► exp. smoothing (τα 0.35 s, τβ 0.30 s)
                     ─► profile weights (cross-fade 0.6 s) ─► deformer / material / light
on stale or lost EEG, or Safe Stop ─► exponential decay to 0 (τ 0.5 s)
```

- The rest and active values come from calibration. Until EEG is calibrated, documented defaults are used: α 0.30→0.60, β 0.05→0.20.
- **FORM** profile: α drives deformation, β drives emission and point-light gain, and the activity index drives transform speed (×1 to ×2.5).
- **LIGHT** profile: β drives glow and light. α modulates the surface only if *Alpha surface* is enabled, and then at half weight.
- Mesh density is never driven by EEG.

## 6. Procedural geometry and deformation

**Topology (`ProceduralMeshFactory`).** Each object gets its own mesh, sized like the built-in Unity primitives so that colliders and spawn heights stay valid.

| Primitive | Low | Medium | High |
|---|---|---|---|
| Cube (segments per face) | 2 | 8 | 20 |
| Sphere (UV, lon × lat) | 12 × 6 | 32 × 16 | 64 × 32 |
| Cylinder (sides × rings, + concentric caps) | 12 × 2 | 32 × 12 | 64 × 32 |

- Cubes have hard edges: each face has its own vertices and normals.
- Triangle winding was checked to produce outward normals for every face type.
- Normals, UVs and bounds are generated. When density changes, the old mesh is destroyed; the marker's `OnDestroy` also frees the mesh when its object is deleted.

**Deformation (`MeshDeformer`).** All modes work in normalised coordinates p = v/R, where R is the maximum vertex radius of the mesh. The displacement scale is A = intensity × fraction × R. The default fraction is 0.15; Advanced mode allows up to 0.25.

| Mode | Offset |
|---|---|
| Smooth Wave | n·A·(½+½·sin((pₓ+p_z)·f + 0.7·p_y·f)) |
| Radial Bulge | n·A·exp(−‖p−ŷ‖²·1.5·|scale|) |
| Inflate/Deflate | n·A·sign(scale) |
| Twist | rotation about y by intensity·scale·p_y·π/2 |
| Ripple (animated) | n·A·sin(2f·r_xz − 3t)·(1−½r) |
| Bend | x-offset 2A·p_y²·sign(scale) |
| Turbulence (animated) | n·A·(2·Perlin-mix(p·f, t) − 1) |

- Every vertex offset is clamped: |o| ≤ fraction × R. This is the hard bound that keeps geometry from exploding or collapsing.
- The effective intensity is the manual intensity plus the EEG drive (selected object only), clamped to [0, 1] and temporally smoothed (τ up to 1 s).
- Vertex buffers are cached for each object. A static object is re-evaluated only when its parameter key changes; Ripple and Turbulence update every frame while their intensity is above zero.
- After each update the mesh normals and bounds are recalculated. A mesh collider is never rebuilt each frame.

## 7. Material and lighting

- **Material:** colour cross-fades over about 0.25 s. HDR emission (0–4) is the manual value plus β × 4 for the selected object, smoothed at 6 s⁻¹. Settings are stored on each object, so undo, save and export all see them.
- **Lighting:** exactly one point light is created. It follows the selection at a fixed offset; its intensity is the manual value (0–8) plus the EEG boost (0–4, in the EmissionPlusLight profile only). The scene's existing directional light is the key light (0–3).

## 8. Persistence, undo, export

| Feature | Design |
|---|---|
| Save/load | Version 1 JSON (`ProjectData`): objects with id, type, density, transform, deformation and material; lighting; camera; selection; default density. Saves are atomic (write to a temporary file, then replace) and keep a `.bak` copy. A load is rejected without touching the scene if the file is corrupt, empty or from a newer version. |
| Undo/redo | Snapshot-based, bounded to 64 steps. Create and delete are captured from spawner events. Discrete edits store before/after state. Continuous motion is grouped into one step per contraction. Lighting and camera are stored as whole snapshots. |
| OBJ export | World-space vertices, normals and UVs, converted from Unity's left-handed to OBJ's right-handed coordinates (X mirrored, winding reversed). Each object gets an `o`/`usemtl` group, and the `.mtl` carries Kd from the base colour and Ke from emission. |

## 9. Safety model

- Destructive operations (delete, load, overwrite) go through a confirmation dialog that defaults to **No**.
- Safe Stop does the following:
  - neutralises movement;
  - freezes EEG effects to neutral;
  - closes any open undo group;
  - leaves the scene untouched;
  - requires a clench followed by an explicit YES to resume.
- Stale data always neutralises control. Low-confidence or too-short events are rejected and logged.

## 10. Service management

- **Single instance:** the control ports are bound exclusively, using `SO_EXCLUSIVEADDRUSE`, so a second copy of a service refuses to start (exit code 3).
- **Unity's service manager:**
  - polls STATUS once per second on a background thread;
  - adopts a service that is already running instead of starting another;
  - stops services with STOP and kills only a process handle it created itself.
- **Startup wizard:** eight steps; once EMG is streaming it is fully hands-free.
- **Calibration:** in simulation-first mode the studio presents each calibration stimulus by switching the synthetic scenario, with relaxed lead-ins before discrete gestures.

## 11. Known limitations

- Signals are synthetic: no claims about real users can be made.
- The synthetic flexor scenario reaches only about 0.37 activation against a 0.35 ON threshold, so flexor gestures confirm 0.5–1.2 s after onset.
- IMGUI rounding is limited to the generated panel textures; there is no real-time blur behind panels.
- Status polling opens a new TCP connection each second, leaving about 2 sockets in `TIME_WAIT` at any time; this is bounded and harmless.
- No standalone player build was produced (see `FINAL_IMPLEMENTATION_REPORT.md`). In a build, shaders found only through `Shader.Find` (URP Lit/Unlit) must be added to *Always Included Shaders*.
