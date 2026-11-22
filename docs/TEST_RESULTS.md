# Test results

All results were measured on 2026-11-22 on the development workstation: Windows 11, 12 logical cores, 16 GB RAM, Python 3.11.6, Unity 6000.6.9f1.
The signals are **synthetic**. Nothing here measures human EEG/EMG performance.

## 1. Build and unit tests

| Suite | Result |
|---|---|
| `python -m compileall eeg_simulator emg_simulator tools` | **Pass** |
| EMG unittest (`emg_simulator/tests`) | **40/40 pass**. 30 original tests plus 10 new: the real-chain gesture tests, the worker and sender scheduling tests, the bridge tests and the control-port test. |
| EEG `test_dsp.py`, `test_udp.py`, `test_headless_sim.py`, `test_parameter_independence.py` | **4/4 pass**. `test_udp.py` must run while Unity is not in Play Mode, because it binds UDP 5005. |
| EEG `test_pipeline_worker.py` (new) | **Pass**: 30.25 DSP ticks/s, 20.25 UDP pkt/s, 256.0 samples/s, 0 acquisition gaps |
| Negative controls | Under the old code: the event-bypass test fails, and the double-clench chain test produces **0** DOUBLE_CLENCH events from the old pulse timing. This shows both tests detect the defects they were written for. |
| Unity C# (Unity's own compiler in the editor) | **Pass**: the runtime assembly compiled with no errors after each fix (the last visible editor compile is at 19:27). Every change was also compiled offline with Unity's Roslyn response file, with 0 warnings. |
| Unity standalone build (Windows x64) | **Succeeded**: 0 errors, 0 warnings, 104 MB, built in 4 min 59 s, at `Builds/BCI3DStudio/BCI3DStudio.exe` |

## 2. Python service performance

| Condition | DSP rate | UDP rate | CPU (one core) |
|---|---|---|---|
| Phase 1.5 baseline (rendering and pipeline in one loop) | 19.5–25 Hz | 12.3–14.8 pkt/s | ~100 % each |
| A thread worker inside the dashboard process (an intermediate step) | EMG 9.5–25 Hz | 9.5–18.6 pkt/s | ~100 % |
| **Final, dashboard visible** (pipeline in its own process) | EEG 30.01 Hz, EMG 30.01–30.09 Hz | 19.98–20.31 pkt/s | pipeline 20–24 %, dashboard ~100 % at 60 FPS |
| **Final, headless service** | EEG 30.02 Hz, EMG 30.05 Hz | 19.67–20.34 pkt/s | **14–16 %** |

Ticks take about 5 ms (maximum 7–19 ms). There were no acquisition gaps.

Dashboard draw time, measured under the profiler: EMG fell from 38.7 to 22.0 ms, and EEG from 20.3 to 17.3 ms.

## 3. Hands-free acceptance: closed-loop driver (`tools/acceptance/run_acceptance.py`)

The driver presents every gesture through the real chain: synthetic signal, DSP, classifier, UDP, Unity parser, then the state machine. It checks each outcome against Unity's own session log.

| # | Workflow | Run 3 | Run 6 (clean single pass) | Re-runs | Evidence (from the run 6 / re-run logs) |
|---|---|---|---|---|---|
| — | Startup wizard, including EEG and EMG calibration | ✓ | (already completed) | | Completed hands-free. EEG α 0.546→0.806, β 0.051→0.647. EMG flexor 0.03→0.37, extensor 0.03→0.39, neutral zone 0.07, confirm OK, back OK. |
| 01 | REST produces no commands | ✓ | ✓ | | 15 s of REST: 0 commands, 0 state changes |
| 02 | Create cube, sphere, cylinder | ✓ | ✓ | ✓ on the **standalone build** | Each object auto-selected and framed, then the studio returned to the workspace |
| 03 | Select objects without a mouse | ✓ | ✓ | | Next, next, previous, then confirm |
| 04 | Translate / rotate / scale | ✓ | ✓ | | X: +8.75 / −11.91 units. Y rotation: +353.8° / −32.2°. Uniform scale: +3.15 / −3.95. Each contraction was one undo step. |
| 05 | Camera orbit and zoom | ✓ | ✓ | | Yaw 100°→203°; distance 7.5→2.5 (clamped at the minimum) |
| 06 | Change mesh density | ✗¹ | ✓ | ✓ | Real topology rebuild; undoable |
| 07 | Every deformation mode | ✓ | ✓ | | All 7 modes cycled |
| 08 | EEG α drives deformation | ✓ | ✗² | ✓ | α control mean 0.03→1.00→0.23; deformation 0.10→1.00→0.29 |
| 09 | Material and glow | ✓ | ✓ | | Colour preset stepped; emission 1.00 HDR |
| 10 | EEG β drives **real** lighting | ✓ | ✓ | | β control 0→1.00; point light 2.00→5.99; emission 1.00→4.00 |
| 11/12 | Navigate, confirm, cancel; undo/redo | ✓ | ✓ | | Undo and redo of "Emission" |
| 13 | Save and load | ✓ | ✓ | | 4 objects saved to slot 1 and 4/4 loaded, confirmed with an explicit YES |
| 15 | Export OBJ | ✓ | ✓ | ✓ on the **standalone build** | See §6 |
| 16 | Delete with confirmation | ✓ | ✓ | | The default NO cancelled; an explicit YES deleted |
| 17 | EEG-only / EMG-only signal loss and recovery | ✗³ | ✓ | ✓ | See §5 |

¹ Test 06 in run 3 failed on a synthetic **recognition miss**: one extensor pulse right after a flexor hold produced no classifier event. Offline reproduction gave 39 of 40 pulses recognised. The driver now repeats an unrecognised pulse once, as a user would, and counts each miss. Run 6 had 2 misses, the standalone-build run had 1.
² Test 08 in run 6: the test criterion was wrong, not the studio. The object was already at 0.97 of the intensity cap because of its manual intensity, so a rise was impossible. The criterion was changed to window means with a saturation allowance, and an explicit object-selection step was added.
³ Test 17 in run 3: the test was ordered after delete, so nothing was selected and Transform was (correctly) disabled. Reordered.

**Run 6 summary:** 16/17 on a single pass, with the one failure being the test-criterion flaw (²). After the driver fixes, every workflow passed. No unintended destructive action occurred in any run.

## 4. Session network integrity and latency (session `S20261122-125514-D47A`, 33 minutes)

| | EEG 5005 | EMG 5006 |
|---|---:|---:|
| Received | 39,074 | 39,377 |
| Accepted | 39,068 | 39,372 |
| Rejected | 6 | 5 |
| Dropped (queue overflow) | 0 | 0 |
| Max queue depth | 46 | 46 |
| EMG events queued / overflowed | — | 572 / 0 |
| Commands accepted / rejected | — | **624 / 0** |

All 11 rejections came from a single 2.27 s main-thread stall during Play Mode start-up (t = 0.1 s). Packets queued while the scene loaded and were correctly rejected as older than 2 s. There were no stalls during interaction.

Latency per stage, in milliseconds (n is capped at 10,000 per stage):

| Stage | n | p50 | p95 | p99 | max |
|---|---:|---:|---:|---:|---:|
| EEG source → Unity age (Unix clock, ±1 ms) | 10,000 | 6.00 | 15.00 | 23.00 | 56.00 |
| EEG receive → parse (queue wait) | 10,000 | 6.32 | 14.64 | 23.23 | 55.62 |
| EEG parse → visual controller | 10,000 | 0.07 | 0.19 | 0.46 | 9.19 |
| EMG source → Unity age | 10,000 | 6.30 | 15.00 | 22.70 | 49.40 |
| EMG receive → parse | 10,000 | 6.35 | 14.71 | 22.28 | 48.80 |
| EMG parse → controller | 10,000 | 0.08 | 0.14 | 0.18 | 4.39 |
| EMG event parse → command dispatch | 548 | 0.11 | 0.17 | 0.21 | 0.28 |
| Classifier confirmation (per event) | 572 | 102.25 | 134.10 | 135.66 | 137.30 |
| REST recognised → control neutral | 18 | 0.00 | 0.00 | 0.00 | 0.00 |
| Unity frame time | 10,000 | 11.90 | 18.37 | 26.96 | 67.33 |

**Gesture onset → command, end to end.** This combines measured stages. Synthetic contraction onset to classifier confirmation takes about 0.4–0.75 s for flexor and extensor gestures; that figure is dominated by the synthetic activation ramp and is from Phase 1.5. Confirmation plus transport to the command takes a further p50 of about 6 ms.

In the Immediate profile, **a clench confirms with no added wait**. The Phase 1.5 single clench took 1.13 s, of which 812 ms was a fixed wait; that wait is gone.

**Release (Phase A3), from 10 Hz telemetry, 16 translate releases:**

| Measure | Result |
|---|---|
| Movement after control reaches zero | **0.0000 units** (meets the target) |
| Muscle starts relaxing → motion stops | p50 310 ms, p95 753 ms |
| Residual travel during that relaxation | p50 0.000, p95 1.12, max 2.69 units |

The relaxation figures miss the stricter < 0.05-unit target. Two causes compound: the synthetic activation decays slowly (τ ≈ 125 ms plus a 150 ms envelope), and the FORM speed boost (activity index, up to ×2.5) moves objects at up to about 9 units/s. This is listed in the limitations; the tunable parameter is `releaseFraction`.

## 5. Signal loss (test 17)

| Probe | Result |
|---|---|
| EEG UDP off, EMG on | EEG went **Stale**, α control decayed to **0.0000**, EMG stayed **Connected** |
| EMG UDP off during an active translate while flexing | EMG went **Stale** and the differential was **exactly 0.000** (motion stopped). EEG stayed **Connected**, and no discrete command ran. |
| Both back on | Both **Connected** |

## 6. OBJ export (H3)

Strict structural validation with `tools/validate_obj.py` on an export from the **standalone build**:

- 3 objects, 1,676 vertices (each with a UV and a normal), 2,816 triangles;
- index errors 0, degenerate triangles 0, non-unit normals that faces use 0;
- winding 100.00 % outward;
- every material is defined in the `.mtl`.

**RESULT: VALID.**

The first export had 64 degenerate triangles from UV-sphere pole triangles, which the validator caught. The generator was fixed and the fix confirmed in a re-export. The two remaining unit-length failures belong to normals that no face references (the unused pole-seam vertex); viewers ignore these.

**Not done:** opening the file in a GUI 3D viewer.

## 7. Standalone build (Phase O)

| Resolution requested | Result |
|---|---|
| 1280×720 | Runs. UDP 5005/5006 bound, both streams Connected at about 20.3 pkt/s, about 218 FPS, session recording on. All top-bar controls visible. |
| 1366×768 | Runs. Hands-free create and export passed on the build. |
| 1600×900 | Runs. About 200 FPS. Start-up transient: 49 dropped and 24 rejected per stream while the player loaded (see §8). |
| 1920×1080 | **Not testable on this display.** Windows clamps a window to the 1600×900 desktop, so the capture came out at 1600×900. |

Layout defects seen in the build screenshots at 720p/900p have been fixed in code but **not re-verified** in a rebuilt player:

- the brand subtitle overlapped the status pills;
- the density row collided with the OBJECTS heading;
- the inspector's right edge was clipped by a few pixels;
- the Workspace card was oversized.

## 8. Defects found by live testing (all fixed)

| # | Defect | Evidence | Fix |
|---|---|---|---|
| 1 | Unity called `PythonServiceManager.Start(k, headless)` as its `Start` message | Editor log: "Start() can not take parameters" | Renamed |
| 2 | EMG calibration's confirm step failed | The classifier stayed in EXTENSOR because the simulator went straight from extensor into a clench | Relaxed lead-ins before discrete gestures |
| 3 | UDP ports stayed bound after the editor exited | Python children inherited Unity's sockets | ShellExecute launch, cleanup on reload, bind with retry |
| 4 | The wizard's test stimulus was missed | A 0.1 s time window | Flag-based schedule |
| 5 | Session logs were read stale | Flushed only on `frameCount % 120` coinciding with a telemetry frame | AutoFlush, plus a 0.5 s timer |
| 6 | Every EMG packet was rejected after more than 10 minutes of REST | `duration_ms` cap of 600,000 | Bound removed (schema unchanged) |
| 7 | State changes were invisible to tools | Several transitions bypassed `SetState` | Central state logging |
| 8 | 64 degenerate sphere triangles in exports | OBJ validator | Pole triangles skipped |
| 9 | "Effective intensity" showed a stale value with nothing selected | Acceptance test 08 | Reset to 0 when nothing is selected |
| 10 | EMG dashboard header pills overlapped the tabs; tofu glyph; wrong EEG→Unity mapping text | Dashboard screenshots | Fixed |

**Start-up transient (not fixed, documented):** when a standalone player starts, the receivers buffer up to 64 packets while the scene loads. The oldest are dropped and the rest are rejected as stale. This is correct handling of old data, and it stops after the first frames.
