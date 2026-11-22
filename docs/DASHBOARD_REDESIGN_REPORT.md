# EEG and EMG dashboard redesign and terminology standardisation

**Scope.** The two Python diagnostic dashboards were redesigned:

- `eeg_simulator/visualization.py` and `emg_simulator/visualization.py` were rewritten;
- a shared design system, `ui_kit.py`, was added (an identical copy sits in each project);
- a single runtime-statistics hand-off was added to each `main.py`.

**Unchanged:** signal generation, DSP, the classifier, scenarios, sampling rates, feature windows, thresholds, UDP ports 5005/5006, packet schemas, the control ports 5015/5016, process isolation, and all Unity code.

## 1. Problems in the previous dashboards

| Area | Problem found |
|---|---|
| EEG Activity Index | The dashboard labelled it "α / (δ + θ)". The source computes **R/(1+R), R = (α+β)/(δ+θ)**, so β and the bounded transform were missing. The brain panel called the same value a "Fast/Slow Ratio Index". |
| EEG band cards | Absolute (µV²) and relative (%) power were packed into one line. Nothing distinguished the two displays. |
| EEG → Unity text | Three panels described an obsolete mapping: "β → speed / rate scaling, α → emission". |
| Sender status | "UDP: ACTIVE", "ONLINE" and "4/4 Leads Synchronized" implied link and reception states that a sender cannot know. |
| EMG Unity command | The UI could show the packet's legacy `future_command` field (CREATE_CUBE, DELETE_OBJECT). Unity ignores this field; its real commands are PREVIOUS / NEXT / CONFIRM / BACK, depending on the active gesture profile. |
| Stimulus versus state | Scenario labels mixed stimulus, gesture and command: "4: HAND CLENCH" for the STRONG BOTH stimulus, and descriptions such as "Resting state (REST)". |
| Signal quality | Shown without a defined rule. |
| EMG anatomy | The images were overexposed and poorly cropped (most of the frame was empty), and the flexor and extensor glows were hard to tell apart. |
| Layout | Labels and pills collided at 1280–1366 px. Font sizes were mixed and many axes had no units. A glyph rendered as a box ("tofu"). Parts of the EMG right column overlapped at 1280×720. |
| Rendering cost | About 17 ms (EEG) and 22 ms (EMG) per frame at 1920×1080, using about one CPU core at 60 FPS. |

## 2. Shared glossary, used by EEG, EMG and the Unity studio

### Runtime states

| Concept | Values | Shown by | Meaning |
|---|---|---|---|
| Service | STOPPED / RUNNING / ERROR | dashboards, Unity service manager | Whether the simulator process and pipeline run |
| UDP sender | OFF / SENDING / ERROR | dashboards (Python) | This program's sender only. ERROR means a send error within the last 3 s, or a stored error while the sender is off. **It never implies Unity reception.** |
| Unity receiver | CONNECTED / STALE / DISCONNECTED / INVALID | Unity only | Reception and validation in the studio |
| Signal quality | VALID / DEGRADED / INVALID | dashboards | A display-side check (§4), not transmitted |

### Units

| Quantity | Unit |
|---|---|
| Sample rate | Hz |
| DSP execution time | ms |
| Feature update rate | Hz (measured pipeline tick rate) |
| UDP send rate | packets/s |
| Rendering | FPS |
| Amplitude | µV |
| Absolute band power | µV² |
| Power spectral density (PSD) | µV²/Hz |
| Relative power and activation | % |
| MDF / MNF | Hz |

### EEG terms

| Term | Definition |
|---|---|
| Channels | Fp1, Fp2, C3, O1; 256 Hz |
| Bands | Delta (0.5–4 Hz), Theta (4–8 Hz), Alpha (8–13 Hz), Beta (13–30 Hz) |
| **Activity Index** | Range 0–1, computed as R/(1+R), where R = (α+β)/(δ+θ) of absolute band power. Verified in `signal_processing.py`, step 8. "Fast/Slow Ratio Index" was removed. |
| Unity mapping | α → Deformation · β → Material Glow and Light · Activity Index → Transform Responsiveness. These apply to the FORM profile; LIGHT is shown when the studio uses it. |

### EMG terms

| Term | Definition |
|---|---|
| Channels | **CH1 Flexor** (anterior forearm), **CH2 Extensor** (posterior forearm); 1000 Hz |
| Activation | 0–100 % |
| Current gesture (classifier state) | REST / FLEXOR_ACTIVATION / EXTENSOR_ACTIVATION / HAND_CLENCH / DOUBLE_CLENCH / UNKNOWN |
| Scenario | A **stimulus**, for example RELAXED or STRONG BOTH. It is never named after the gesture it should produce. |
| Unity command | Shown separately from the gesture. It is the studio's mapping for the gesture profile read from the studio settings file (read-only), and is labelled "mapping only – execution is shown in the studio". |

How each recognised gesture maps to a Unity command, per profile:

| Recognised gesture | Immediate profile | Classic profile |
|---|---|---|
| FLEXOR_ACTIVATION pulse | PREVIOUS | PREVIOUS |
| FLEXOR held ≥ 1 s | BACK | PREVIOUS |
| EXTENSOR_ACTIVATION pulse | NEXT | NEXT |
| HAND_CLENCH | CONFIRM | CONFIRM, after the double-clench window |
| DOUBLE_CLENCH | ignored | BACK |
| Continuous modes (transform, camera) | extensor = move +, flexor = move −, REST stops | same |

## 3. Design system and layout

### Shared design system (`ui_kit.py`)

| Element | Design |
|---|---|
| Surfaces | Graphite: background `#090A0C`, surfaces `#111317` and `#181B20`, subdued borders |
| State colours | VALID/SENDING/RUNNING green · DEGRADED/STALE amber · INVALID/ERROR red · OFF grey |
| Accents | EEG terracotta/amber (`#F09248`, `#DE6E54`); EMG emerald/teal (`#20C997`, `#38BDDE`) |
| Typography | Segoe UI. Layout scales by `min(W/1920, H/1080)`, while text scales more gently, so labels stay about 85 % of base size at 720p. A cached renderer truncates any text with "…" to its available width, so text never overlaps a neighbour. |
| Widgets | Panel cards with section headers; status chips; buttons; sliders (hit-boxes grow only vertically, so neighbouring sliders cannot steal a click); meters; a centre-zero gauge; plots with labelled axes and units; toasts; modals |

### Both dashboards

| Element | Design |
|---|---|
| Header, row 1 | Brand, the **Overview / Signals / Scenarios** tabs, and actions: Pause, Reset, Start/Stop sending, Debug, Help |
| Header, row 2 | Status chips (service, UDP sender with live packets/s, signal quality, scenario, gesture or simulation state, pipeline rate). Chips are dropped from the right before they could ever collide. |
| Footer | FPS, DSP execution ms, feature update Hz, sample rate, samples, packets sent, send errors, destination, session time, hotkeys. Fixed height of 32 px. |

### EEG views

| View | Contents |
|---|---|
| **Overview** | Brain reference (lateral/oblique, toned down) with a clean 10–20 electrode map; 4-channel live EEG with labelled time axis, µV scale and labels on backing plates; Welch PSD with shaded bands; band cards with absolute µV², relative % and Unity role; Activity Index with formula and signal quality; Unity mapping plus UDP sender block |
| **Signals** | Large waveforms; per-channel PSD; a per-channel table of band power and RMS |
| **Scenarios** | The 8 scenarios with descriptions; the 7 independent controls in two rows (band amplitudes; environment), each with units, min/max and a one-line description; a live result |

The EEG full-scale range adapts (±50/100/200/400 µV) and is shared by all four channels, so channels stay comparable. HIGH ALPHA previously clipped at the fixed ±60 µV range.

### EMG views

| View | Contents |
|---|---|
| **Overview** | Dual-channel oscilloscope; rectified signal plus 6 Hz envelope. **Continuous muscle activation** panel: illustrative anatomy, CH1 and CH2 meters, and a centre-zero differential gauge (extensor − flexor) with neutral-zone shading. A separate **Discrete gesture recognition** panel: current gesture, confidence, duration, classifier state, the studio command mapping, and confirmed events. |
| **Signals** | Oscilloscope; envelope; Welch PSD with dashed MDF/MNF markers per channel; a per-channel feature table (activation, RMS, MAV, envelope, MDF, MNF) |
| **Scenarios** | The 13 scenarios as cards. Each card shows its hotkey, a stimulus-only description and the **expected classifier output** (§4). The 6 custom controls (with units and min/max) and a live result sit alongside. |

**Anatomy fix.** The views are cropped to the limb (mask bounds are computed by brightness, because the greyscale masks load fully opaque) and rotated horizontal. The base image is desaturated and darkened to 52 %. Flexor overlays are emerald and extensor overlays teal, with opacity from 25 to 255 following live activation. "NO VALID SIGNAL" is shown on signal loss. The disclaimer is kept: *simulated illustrative activation, not measured muscle force*.

## 4. Evidence used for labels

**Expected classifier output per EMG scenario.** Measured by running each scenario for 8 s through the real generator, DSP and classifier chain:

| Expected output | Scenarios |
|---|---|
| REST | RELAXED, MOTION ARTIFACT, 50 Hz MAINS, POOR CONTACT (the classifier correctly ignores the artifacts) |
| One FLEXOR_ACTIVATION event | FLEXOR CONTRACTION |
| One EXTENSOR_ACTIVATION event | EXTENSOR CONTRACTION |
| One HAND_CLENCH event | STRONG BOTH, SUSTAINED, FATIGUE-LIKE |
| Repeated FLEXOR_ACTIVATION events | INTERMITTENT |
| HAND_CLENCH, then DOUBLE_CLENCH, each cycle | DOUBLE CLENCH |
| UNKNOWN (invalid signal) | SIGNAL LOSS |

**EMG signal-quality threshold.** The out-of-band residual ratio (var(raw − filtered) / var(raw), measured over 0.5 s) is at most 0.33 for every normal scenario, and at least 0.57 for motion artifact, mains interference and poor contact. A threshold of 0.50 therefore separates DEGRADED from VALID. INVALID comes from the generator's validity flag.

**EEG signal quality.** INVALID means a flat channel (below 0.5 µV RMS) or non-finite samples. DEGRADED means the residual ratio exceeds 0.50, or a peak exceeds 150 µV. Verified results: REST → VALID; NOISY ENVIRONMENT → DEGRADED; SIGNAL LOSS → INVALID (flat Fp2). *Superseded:* this rule produced false DEGRADED readings in clean scenarios (drift below 0.5 Hz dominates the residual). It was replaced by a high-frequency-share and movement-excursion rule; see `SCENARIO_FEEDBACK_REPORT.md` §3.

## 5. Changed files

| File | Change |
|---|---|
| `eeg_simulator/ui_kit.py`, `emg_simulator/ui_kit.py` | **New**: the shared design system (identical copies) |
| `eeg_simulator/visualization.py` | Rewritten EEG dashboard. Public API kept: `Dashboard`, `btn_udp`, `sliders` (7 keys), `active_slider`, `_select_scenario`, `show_debug`, `in_startup`, `startup_timer`, `exit_dialog_open`, `resize`, `handle_event`, `draw`, `trigger_warning`. |
| `emg_simulator/visualization.py` | Rewritten EMG dashboard. Public API kept: `btn_udp`, `btn_reset`, `select_scenario`, `toggle_pause`, `reset_simulation`, `trigger_toast`, `_update_scenario_button_states`, `voltage_scale_uv`, `is_filtered_view`, `rect_header`, `rect_footer` (H−32), `rect_osc_panel`, `draw` (with `gesture_state` optional, as before). |
| `eeg_simulator/main.py`, `emg_simulator/main.py` | Pass a numeric `dashboard.runtime` dictionary each frame (sender state inputs, measured feature-update Hz, error recency, session time). The EEG snapshot gains `tick_rate_hz`. |
| `eeg_simulator/test_parameter_independence.py` | One line added: the controls now live on the Scenarios view, so the test opens it first. Test logic unchanged. |
| `eeg_simulator/test_dashboard_redesign.py`, `emg_simulator/tests/test_dashboard_redesign.py` | **New** functional tests (§7) |
| `tools/capture_dashboards.py` | Captures every view at four resolutions |

**Legacy, now unused by the dashboards (kept, not deleted):**

- `dashboard_ui.py` and `brain_visualization.py` (EEG); `dashboard_ui.py`, `controls.py` and `muscle_visualization.py` (EMG).
- Six older screenshot scripts (`*/capture_*.py`, from earlier phases) reference internals of the old dashboards and are superseded by `tools/capture_dashboards.py`.

## 6. Features preserved

| Dashboard | Preserved |
|---|---|
| EEG | 4 live waveforms; raw/filtered toggle; brain reference (lateral/oblique, key V); scalp electrode map; Welch PSD; frequency bands; Activity Index; signal quality; all **8 scenarios** (keys 1–8); **7 independent custom controls**; Pause (Space), Reset (R), UDP (U), Debug (D), Help (H/F1), exit dialog (Esc, Y/N), startup splash (U starts UDP); session diagnostics in the footer and debug overlay |
| EMG | Dual-channel oscilloscope; raw/filtered (F); rectified signal and envelope; Welch PSD; MDF/MNF; flexor/extensor activation; gesture classifier with event history; all **13 scenarios** (keys 1–9, 0, M, P, C); **6 custom controls**; UDP, Pause, Reset, Debug, Help, exit dialog; the external-scenario re-sync from the pipeline |
| Both | The Overview / Signals / Scenarios workflow (tabs, or Tab to cycle) |

## 7. Test results

| Suite | Result |
|---|---|
| `compileall` (eeg, emg, tools) | Pass |
| EMG unittest | **46/46 pass**: 40 existing tests plus 6 new dashboard tests |
| EEG `test_dsp`, `test_udp`, `test_headless_sim`, `test_pipeline_worker`, `test_final_polish`, `test_responsive_resolutions` | Pass |
| EEG `test_dashboard_redesign.py` (new) | Pass |
| EEG `test_parameter_independence.py` | Tests 1–10 pass every run. Its "bonus" spectral check is **pre-existing flaky**: it failed 1 of 6 runs with the new dashboard and **1 of 6 runs with the original dashboard from git `HEAD`**, with the same assertion. The cause is unseeded generator noise and artifacts over a short buffer. Recommendation: seed the generator in that test. |

The new functional tests drive the dashboards with real pygame mouse and key events against the real pipeline. They check:

- **Layout, at 1920×1080, 1600×900, 1366×768 and 1280×720 in every view:** no overlapping panels, header controls, slider hit-boxes or scenario cards; every panel inside the content area.
- **Header actions:** every tab and action button works through a real click or key.
- **Scenarios:** all scenarios are selectable by click (EEG 8, EMG 13) and by key.
- **Custom controls:** each control (EEG 7, EMG 6) changes **only** its own parameter and switches to CUSTOM where it should.
- **UDP:** the UDP button and key drive a real `UDPSender`, a socket receives its packets, and the shown state goes OFF → SENDING → OFF.
- **Signal quality and mapping:** quality states as listed in §4; the Unity mapping follows the Immediate and Classic profiles.

## 8. Screenshots (actual renders with live pipeline data)

All 24 are in `docs/screenshots/dashboards/`:

| | 1920×1080 | 1600×900 | 1366×768 | 1280×720 |
|---|---|---|---|---|
| EEG Overview | `eeg_overview_1920x1080.png` | `eeg_overview_1600x900.png` | `eeg_overview_1366x768.png` | `eeg_overview_1280x720.png` |
| EEG Signals | `eeg_signals_1920x1080.png` | `eeg_signals_1600x900.png` | `eeg_signals_1366x768.png` | `eeg_signals_1280x720.png` |
| EEG Scenarios | `eeg_scenarios_1920x1080.png` | `eeg_scenarios_1600x900.png` | `eeg_scenarios_1366x768.png` | `eeg_scenarios_1280x720.png` |
| EMG Overview | `emg_overview_1920x1080.png` | `emg_overview_1600x900.png` | `emg_overview_1366x768.png` | `emg_overview_1280x720.png` |
| EMG Signals | `emg_signals_1920x1080.png` | `emg_signals_1600x900.png` | `emg_signals_1366x768.png` | `emg_signals_1280x720.png` |
| EMG Scenarios | `emg_scenarios_1920x1080.png` | `emg_scenarios_1600x900.png` | `emg_scenarios_1366x768.png` | `emg_scenarios_1280x720.png` |

The previous design's screenshots remain for comparison as `eeg_dashboard_<W>x<H>.png` and `emg_dashboard_<W>x<H>.png` in the same folder.

## 9. Actual performance

Both real applications ran with their visible dashboards, the pipeline process-isolated and UDP on:

| | EEG | EMG |
|---|---|---|
| Feature update (pipeline) | 30.05 Hz (max tick 11.6 ms) | 29.97 Hz (max tick 15.6 ms) |
| UDP sender | **20.0 packets/s**, 0 send errors | **20.32 packets/s**, 0 send errors |
| Acquisition gaps | 0 | 0 |
| After a SCENARIO change via the control port | 29.99 Hz / 19.99 packets/s | 30.02 Hz / 19.95 packets/s |
| Dashboard draw time at 1920×1080 (before → after) | 17 → **6.0–10.2 ms** per view | 22 → **6.1–11.8 ms** per view |
| CPU at 60 FPS: dashboard process / pipeline process | 64–79 % of one core / 14–24 % | same range (was about 100 % / 20–24 %) |

There were no errors in either log, and both shut down cleanly via STOP.

## 10. Remaining limitations

- **Screenshot method.** The four-resolution screenshots were rendered headless with real pipeline snapshots. The visible windows ran live, but their on-screen frames were not captured.
- **Signal-quality checks are heuristics** and are not part of the UDP packet; Unity's own CONNECTED/STALE/INVALID logic is unchanged. The EEG DEGRADED rule (residual ratio > 0.50 or peak > 150 µV) has been verified for REST (VALID), NOISY ENVIRONMENT (DEGRADED) and SIGNAL LOSS (INVALID). It has not been validated against every EEG scenario.
- **Transient DEGRADED readings.** Every EEG scenario contains occasional simulated blink and motion artifacts (`artifact_prob` 0.02). The EEG quality check can therefore read DEGRADED for a moment even in a clean scenario; one HIGH ALPHA capture shows this. This is the check working as designed, but it should not be mistaken for a fault.
- **The Unity command shown is a mapping, not a confirmation.** The dashboards cannot know whether Unity executed a command. The gesture profile is read from the studio settings file and re-checked every 5 s.
- **Legacy scripts.** The old screenshot scripts and old UI modules are left unused, as listed in §5.
- **Flaky test.** The `test_parameter_independence.py` bonus check is pre-existing and flaky (§7).
