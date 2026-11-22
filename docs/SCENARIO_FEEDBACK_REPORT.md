# Scenario Switching — Live Feedback Report (EEG + EMG dashboards)

Branch `feature/hands-free-studio`. This change adds pipeline-acknowledged scenario feedback to the
EEG and EMG diagnostic dashboards. It builds on the redesign in `DASHBOARD_REDESIGN_REPORT.md`,
which is otherwise unchanged.

All signals are synthetic. "PASS" means the synthetic pipeline produced the response the scenario is designed to produce. It is not evidence of thought decoding, measured muscle force or clinical validity.

---

## 1. What changed for the user

| Need | What the dashboard now shows |
|---|---|
| Know the selection was *applied*, not just clicked | **SELECTED → APPLYING → APPLIED**, or **TIMEOUT** if the pipeline does not confirm within 2 s. APPLIED appears only when a pipeline snapshot confirms it (§2). |
| Which scenario is active, on any tab | The header strip starts with a **SCENARIO badge**, e.g. `HIGH ALPHA · APPLIED` (`› X · SELECTED`, `… X · APPLYING`, `! X · TIMEOUT`). The next chip is **RESPONSE** (PASS / SETTLING / WAITING / MISMATCH / INVALID / OBSERVED). Both are visible on Overview, Signals and Scenarios. |
| The selected card | A 3 px border in the state colour, a drawn **check mark + ACTIVE** when applied, otherwise the state word (`… APPLYING`, `! NOT ACKNOWLEDGED`). |
| A clear confirmation | Toasts: `SCENARIO SELECTED: X — applying…`, then a green toast with a check mark, `SCENARIO APPLIED: HIGH ALPHA`. External changes show `SCENARIO APPLIED (external): X`. Failures show a red `! SCENARIO NOT ACKNOWLEDGED: X`. |
| A transition indicator | A banner with a progress bar on the header/content edge: `APPLYING X … waiting for pipeline acknowledgement` → EEG `X APPLIED · signals settling 1.2 / 2.5 s`, EMG `X APPLIED · waiting for the classifier response 1.0 / 3.5 s`. On failure: `! X NOT ACKNOWLEDGED by the pipeline (2 s timeout)`. |
| Expected vs actual | Live panels show EXPECTED and OBSERVED (live) text and a large status block (§4, §5). |
| Custom controls | Immediately: `CUSTOM — PARAMETERS UPDATED: Alpha amplitude 56.0 µV (applying…)`. The changed slider is outlined with a `CHANGED · applying…` pill. After acknowledgement the outline turns green, `CHANGED · confirmed by pipeline`, and a line reads `… confirmed by pipeline · only this parameter changed`. |
| Not colour alone | Every state is spelled out in words, plus a text marker (`›`, `…`, `!`, `×`, `•`) or a drawn check mark. The UI font (Segoe UI) has no ✓/✗ glyphs, so the check mark is drawn as vector lines. |

Mouse, keyboard and external (control-port `SCENARIO <name>`) changes all go through the same tracker and produce the same feedback. External changes are labelled "external".

## 2. Acknowledgement mechanism (no UDP schema change)

The existing process bridge was extended. UDP ports 5005/5006, the packet schemas and the control ports 5015/5016 are untouched.

```
Dashboard process                                     Pipeline process (run_service)
  MirrorProxy.call/set ──("call"|"set", …)──► Pipe ──► apply_command(...) under worker.lock
  send(): sent_seq += 1                                    cmd_seq += 1   (after applying)
                                                         SnapshotPublisher (≤ 30 Hz):
  pipeline_feedback(scenario, cmd_seq, params) ◄── Pipe ◄── {"cmd_seq", "scenario"/"scenario_ack",
     every frame                                              "custom_params" | "source_params", …}
```

- **Pipeline (`eeg_simulator/main.py`, `emg_simulator/main.py`)**:
  - counts every forwarded `call`/`set` command *after* applying it (`cmd_seq`);
  - publishes `cmd_seq` in the snapshot. It is read *before* the scenario and parameters, so a snapshot with `cmd_seq ≥ N` reflects at least the first N commands;
  - EMG also publishes `scenario_ack`, read at publish time. The worker's own `scenario` field is captured at the last tick and may be older;
  - parameters published: EEG `custom_params`; EMG `source_params` (`ch1`, `ch2`, `noise`, `mains`, `artifact`).
- **Dashboard process**:
  - `send()` counts forwarded commands (`sent_seq`);
  - a selection records `need_seq = sent_seq` after the command is forwarded;
  - `ScenarioTracker.feedback()` (in `ui_kit.py`) marks **APPLIED** only if the snapshot's scenario equals the request **and** `cmd_seq ≥ need_seq`. A click, a key press or the shadow object can never produce APPLIED;
  - no confirmation after 2 s → **TIMEOUT** with an error toast. A later confirmation turns it into `APPLIED (late)`;
  - a snapshot scenario change while no request is pending → **APPLIED (external)**.
- **Custom parameters** are confirmed the same way:
  - all published parameters must equal the dashboard's requested values, with `cmd_seq` covering the change;
  - "only this parameter changed" is computed by diffing the pipeline's parameters before and after the change. It is not taken from the slider;
  - the EMG oscilloscope range is display-only, so it is reported as `display only`.
- **Fixes found while doing this**:
  - *Shadow re-sync could revert an in-flight selection.* `main.py` re-syncs the shadow scenario from the snapshot, and a stale snapshot used to flip the shadow back for a frame. Re-sync now happens only when `cmd_seq ≥ sent_seq`.
  - *Per-frame reads were being forwarded.* `MirrorProxy` forwards every method call, including reads such as `get_custom_parameters()`. Reads now go through `ui_kit.local_view()` (the shadow), so they no longer travel to the pipeline or advance the sequence.
  - *EMG control-port `SCENARIO` could not select `50 Hz MAINS INTERFERENCE`.* The argument was upper-cased (`50 HZ …`) and failed to match. It now matches case-insensitively. This was a pre-existing bug, found by the external-switch test.

## 3. EEG signal-quality rule (replaced)

The previous rule (residual var(raw − filtered)/var(raw) over 0.5 s > 0.5, or peak > 150 µV) gave **false DEGRADED readings in clean scenarios**: REST 25 %, HIGH THETA 59 %, HIGH BETA 36 % of frames. Sub-0.5 Hz drift dominates that residual. The new rule was derived from measurements of all 8 scenarios through the real generator:

| State | Condition | Measured separation |
|---|---|---|
| INVALID | non-finite samples, or a channel below 0.5 µV RMS (filtered, last 0.5 s) | SIGNAL LOSS: Fp2 flat |
| DEGRADED (noise) | high-frequency share > 0.20: power at ≥ 45 Hz / power at ≥ 0.5 Hz, raw, last 1.5 s (Welch) | clean scenarios ≤ 0.04; NOISY ENVIRONMENT 0.45–0.63 |
| DEGRADED (movement) | slow excursion > 60 µV: max abs of the 0.25 s moving average of the mean-removed raw signal | clean scenarios ≤ 26 µV; MOTION ARTIFACT transients 100–320 µV |

Fraction of frames by state, 2.5–12 s after switching, with the new rule (in-process run):

| Scenario | Result |
|---|---|
| REST, HIGH ALPHA, CUSTOM | VALID 100 % |
| HIGH BETA, HIGH THETA | VALID 78–100 % · DEGRADED 0–22 % |
| NOISY ENVIRONMENT | DEGRADED 100 % |
| MOTION ARTIFACT | DEGRADED 36 % (intermittent by design) |
| SIGNAL LOSS | INVALID 100 % |

The HIGH BETA / HIGH THETA DEGRADED readings come from the generator's own simulated blink/transient artifacts (`artifact_prob` 0.02–0.03 in those presets). Three runs per scenario with the cause recorded showed only the movement rule firing, 0–6 %. The check is detecting real injected transients, not a false positive. The evaluation handles them as described in §4.

The EMG rule (`emg_quality`, residual ratio limit 0.50) is unchanged. It was already verified (normal ≤ 0.33, mains/contact/artifact ≥ 0.57).

## 4. EEG live response

The **Live response · <scenario>** panel shows:
- the status block;
- EXPECTED (fixed text per scenario) and OBSERVED (live);
- δ/θ/α/β % with the REST baseline value beside each band;
- the Activity Index and signal quality.

**How the response is judged:**
- **SETTLING.** For 2.5 s after APPLIED the result is SETTLING, not a failure, because the 1.5 s Welch window plus smoothing still contains the previous scenario.
- **Smoothing.** Decisions use band shares smoothed over about 0.75 s. Artifact windows (quality not VALID) are excluded from the smoothing.
- **Artifacts.** While a transient artifact is present, band judgements hold the last clean decision ("band shares paused").
- **MISMATCH.** A result becomes MISMATCH only if the expectation is still unmet 3 s after settling; until then it reads WAITING.

| Scenario | Expected (shown verbatim in the dashboard) | PASS rule |
|---|---|---|
| REST | Alpha dominant; recorded as the REST baseline | α is the largest band (the baseline averages the clean PASS frames) |
| HIGH ALPHA / BETA / THETA | That band becomes dominant and rises ≥ 5 percentage points above the REST baseline | band dominant **and** share − baseline ≥ 5 pp. Without a baseline yet: dominance only, and the panel says to select REST |
| NOISY ENVIRONMENT | Quality DEGRADED (high-frequency share > 20 %) | quality DEGRADED |
| MOTION ARTIFACT | Quality DEGRADED (movement) while excursions occur | DEGRADED seen since acknowledgement (latched, because the artifact is intermittent) |
| SIGNAL LOSS | Quality INVALID | quality INVALID |
| CUSTOM | No fixed expectation | OBSERVED (live response shown) |

## 5. EMG live result

The **Live result · <scenario>** panel separates the three things that must not be mixed:
- **Scenario (stimulus):** EXPECTED line, `expected classifier output · stimulus: …`;
- **Observed gesture:** the classifier state with confidence, plus the last confirmed event since the change;
- **Unity command:** the studio mapping for the current gesture profile (Immediate/Classic, read from the studio settings). This is a mapping only, not proof of execution.

It also shows CH1 flexor % and CH2 extensor % meters and a PASS / WAITING / MISMATCH / INVALID (or OBSERVED) status.

Rules (`EMG_RULES`). Nothing is judged for 0.6 s after acknowledgement, because quality uses a 0.5 s window. Missing responses are WAITING until the window ends (3.5 s; INTERMITTENT 9 s; DOUBLE CLENCH 7.5 s), then MISMATCH.

| Scenario | Expected classifier output | PASS rule |
|---|---|---|
| RELAXED | REST | current state REST and quality VALID |
| LIGHT CONTRACTION (flexor) | FLEXOR_ACTIVATION | confirmed event, or current state, after the change |
| EXTENSOR CONTRACTION | EXTENSOR_ACTIVATION | same |
| STRONG BOTH · SUSTAINED · FATIGUE-LIKE | HAND_CLENCH | same |
| INTERMITTENT CONTRACTION | repeated FLEXOR_ACTIVATION | ≥ 2 confirmed FLEXOR_ACTIVATION events after the change |
| DOUBLE CLENCH | HAND_CLENCH then DOUBLE_CLENCH | confirmed DOUBLE_CLENCH event after the change |
| MOTION ARTIFACT · 50 Hz MAINS · POOR CONTACT | REST · quality DEGRADED | DEGRADED seen, and no gesture event later than 1 s after the change |
| SIGNAL LOSS | UNKNOWN · quality INVALID | quality INVALID |
| CUSTOM | depends on levels | OBSERVED |

These expectations are the outputs measured through the real generator → DSP → classifier chain in the redesign task. They were re-validated here through the real background pipeline (§6).

## 6. Verification through the real background pipeline

`tools/verify_scenario_feedback.py` spawns the **real pipeline process** (`main._service_entry`, the same child the visible dashboard uses). It wires the dashboard exactly as `main.py` does: shadow objects, `MirrorProxy`, counted sends, snapshot draining, shadow re-sync and `pipeline_feedback` every frame, at 1366×768 headless. It then drives the dashboard with real pygame clicks and key presses, and with the control port's `SCENARIO` command.

Each scenario is entered from rest, then rest is re-entered. Inputs rotate mouse → keyboard → external. Keyboard switches happen on the Overview/Signals tabs, to show the badge works across tabs. On every frame the harness asserts that APPLIED occurs only with a snapshot whose scenario matches the request and whose `cmd_seq ≥ need_seq`.

**Final run:** EEG 0 failures, EMG 0 failures, 0 invariant violations. Results: `tools/acceptance/results/scenario_feedback_{eeg,emg}.json`.

### EEG — all 8 scenarios (real pipeline)

| Scenario | Input | Ack | Status sequence | Final | Decided after | Bands δ/θ/α/β % | Quality | Observed (dashboard text) |
|---|---|---|---|---|---|---|---|---|
| REST | mouse | 110 ms | APPLYING → SETTLING → PASS | **PASS** | 2.58 s | 26.5 / 10.4 / 58.9 / 4.2 | VALID | α dominant |
| HIGH ALPHA | mouse | 171 ms | (SELECTED) → SETTLING → PASS | **PASS** | 2.67 s | 5.4 / 2.2 / 91.8 / 0.7 | VALID | α 87.0 % vs REST 50.7 % (+36.2 pp) |
| HIGH BETA | keyboard | 125 ms | APPLYING → SETTLING → PASS | **PASS** | 2.61 s | 11.6 / 10.0 / 15.5 / 62.9 | VALID | β 65.2 % vs REST 5.3 % (+59.9 pp) |
| HIGH THETA | external | 94 ms | SETTLING → PASS | **PASS** | 2.59 s | 21.2 / 69.0 / 8.8 / 1.0 | VALID | θ 73.9 % vs REST 13.1 % (+60.8 pp) |
| NOISY ENVIRONMENT | mouse | 140 ms | APPLYING → SETTLING → PASS | **PASS** | 2.66 s | 30.9 / 19.4 / 32.0 / 17.7 | DEGRADED | high-frequency share 0.52 |
| MOTION ARTIFACT | keyboard | 78 ms | APPLYING → SETTLING → PASS | **PASS** | 2.58 s | 81.0 / 3.4 / 13.7 / 1.9 | DEGRADED | movement excursion 132 µV |
| SIGNAL LOSS | external | 94 ms | SETTLING → PASS | **PASS** | 2.61 s | — | INVALID | flat channel Fp2 |
| CUSTOM | mouse | 93 ms | APPLYING → SETTLING → OBSERVED | **OBSERVED** | 2.59 s | 27.4 / 16.9 / 49.8 / 5.9 | VALID | observed response only |

- **Returns to REST:** 7 of 7 PASS (2.59–2.62 s).
- **Acknowledgement latency:** 78–171 ms (median 109 ms, n = 15).
- **External rows:** these start with the previous scenario's status, because no SELECTED/APPLYING phase exists for a change made outside the dashboard.

### EMG — all 13 scenarios (real pipeline)

| Scenario | Input | Ack | Status sequence | Final | Decided after | Gesture | Last event | Flexor / Extensor % | Conf. % | Quality |
|---|---|---|---|---|---|---|---|---|---|---|
| RELAXED | mouse | 141 ms | APPLYING → WAITING → PASS | **PASS** | 0.77 s | REST | — | 3 / 3 | 92 | VALID |
| LIGHT CONTRACTION | mouse | 188 ms | WAITING → PASS | **PASS** | 2.05 s | FLEXOR_ACTIVATION | FLEXOR_ACTIVATION | 45 / 4 | 73 | VALID |
| EXTENSOR CONTRACTION | keyboard | 109 ms | APPLYING → WAITING → PASS | **PASS** | 1.55 s | EXTENSOR_ACTIVATION | EXTENSOR_ACTIVATION | 4 / 46 | 72 | VALID |
| STRONG BOTH | external | 78 ms | WAITING → PASS | **PASS** | 0.69 s | HAND_CLENCH | HAND_CLENCH | 60 / 67 | 73 | VALID |
| SUSTAINED CONTRACTION | mouse | 140 ms | APPLYING → WAITING → PASS | **PASS** | 0.75 s | HAND_CLENCH | HAND_CLENCH | 57 / 52 | 81 | VALID |
| INTERMITTENT CONTRACTION | keyboard | 63 ms | APPLYING → WAITING → PASS | **PASS** | 3.02 s | FLEXOR_ACTIVATION | FLEXOR_ACTIVATION (×2) | 61 / 6 | 71 | VALID |
| DOUBLE CLENCH | external | 78 ms | WAITING → PASS | **PASS** | 4.24 s | REST | DOUBLE_CLENCH | 4 / 3 | 90 | VALID |
| FATIGUE-LIKE SIMULATION | mouse | 94 ms | APPLYING → WAITING → PASS | **PASS** | 0.86 s | HAND_CLENCH | HAND_CLENCH | 50 / 38 | 68 | VALID |
| MOTION ARTIFACT | keyboard | 63 ms | APPLYING → WAITING → PASS | **PASS** | 0.66 s | REST | — | 8 / 6 | 79 | DEGRADED |
| 50 Hz MAINS INTERFERENCE | external | 109 ms | WAITING → PASS | **PASS** | 0.72 s | REST | — | 7 / 7 | 81 | DEGRADED |
| POOR ELECTRODE CONTACT | mouse | 125 ms | APPLYING → WAITING → PASS | **PASS** | 0.83 s | REST | — | 11 / 13 | 66 | DEGRADED |
| SIGNAL LOSS | keyboard | 109 ms | APPLYING → WAITING → PASS | **PASS** | 0.72 s | UNKNOWN | — | 0 / 0 | 0 | INVALID |
| CUSTOM | external | 62 ms | OBSERVED | **OBSERVED** | 0.06 s | REST | — | 3 / 3 | 91 | VALID |

- **Returns to RELAXED:** 12 of 12 PASS (0.67–0.77 s).
- **Acknowledgement latency:** 62–188 ms (median 94 ms, n = 25).
- **Mapping:** the stimulus → classifier output mapping in `EXPECTED` was re-confirmed for every scenario through the real chain.

### Special checks (both simulators, real pipeline)

| Check | EEG | EMG |
|---|---|---|
| SIGNAL LOSS → rest recovery | SIGNAL LOSS PASS (INVALID) → REST PASS (VALID) | SIGNAL LOSS PASS (INVALID) → RELAXED PASS (VALID) |
| Snapshot stream stalled (dashboard stops receiving snapshots) | No APPLIED while stalled; TIMEOUT at 2 s; red `! SCENARIO NOT ACKNOWLEDGED` toast; `APPLIED (late)` after resuming | same |
| Click/key → state immediately afterwards | SELECTED (never APPLIED) in every case | same |
| External control-port change | `APPLIED (external)` with toast, card and badge updated | same (incl. `50 Hz MAINS INTERFERENCE` after the fix) |
| Custom controls: only the intended parameter changed (pipeline diff) | 7/7: each of `alpha_amp … artifact_strength` changed only itself, confirmed by the pipeline | ch1, ch2, noise, mains, artifact: 5/5 only itself; oscilloscope range = display only |

### Other suites (all run on the final code)

- EMG `unittest`: **51 tests OK**. That is the existing 46 plus 5 new `tests/test_scenario_tracker.py`: a click alone never applies; a stale sequence is rejected; timeout and late ack; no-snapshot timeout; external detection; text badge.
- EEG scripts, all PASSED: `test_dashboard_redesign`, `test_dsp`, `test_final_polish`, `test_headless_sim`, `test_parameter_independence`, `test_pipeline_worker` (30.25 ticks/s, 0 acquisition gaps), `test_responsive_resolutions`, `test_udp`.
- `python -m compileall eeg_simulator emg_simulator tools`: OK.
- `tools/capture_dashboards.py`: all 3 views × 4 resolutions for both dashboards re-rendered (`docs/screenshots/dashboards/`).

## 7. Screenshots (`docs/screenshots/scenario_feedback/`, real pipeline, 1366×768)

| File | Shows |
|---|---|
| `eeg_high_alpha_applying.png` | Frame right after the click: card and badge SELECTED/APPLYING, transition banner |
| `eeg_high_alpha_settling.png` | APPLIED + SETTLING 0.4 / 2.5 s, check-mark toast `SCENARIO APPLIED: HIGH ALPHA` |
| `eeg_high_alpha_mouse.png`, `eeg_high_beta_keyboard.png`, `eeg_high_theta_external.png` | PASS with band % vs REST baseline (keyboard: Signals/Overview tab with badge) |
| `eeg_noisy_environment_mouse.png`, `eeg_motion_artifact_keyboard.png`, `eeg_signal_loss_external.png` | Quality-based PASS |
| `eeg_timeout.png` | Stalled snapshots: `! HIGH ALPHA · TIMEOUT`, red card `! NOT ACKNOWLEDGED`, error toast |
| `eeg_custom_alpha_amp_confirmed.png`, `eeg_custom_live.png` | Changed-slider outline `CHANGED · confirmed by pipeline`, `only this parameter changed`; OBSERVED |
| `eeg_overview_badge.png`, `emg_overview_badge.png` | Badge and RESPONSE chip on the Overview tab |
| `emg_light_contraction_applying.png`, `emg_light_contraction_waiting.png`, `emg_light_contraction_mouse.png` | EMG transition → WAITING (classifier window) → PASS |
| `emg_*_{mouse,keyboard,external}.png` | Live result for each of the 13 scenarios |
| `emg_timeout.png`, `emg_custom_ch1_confirmed.png`, `emg_custom_live.png` | Timeout, custom confirmation, OBSERVED |

## 8. Files

| File | Change |
|---|---|
| `eeg_simulator/ui_kit.py` = `emg_simulator/ui_kit.py` (identical) | `ScenarioTracker`, `STATE_ICONS`, `draw_check`, `status_chip`, `transition_banner`, `card_state_tag`, `changed_param_frame`, `param_feedback_text`, `expected_observed`, `local_view`; `Toast.show(kind="info"\|"success"\|"error")`; new state colours |
| `eeg_simulator/visualization.py` | New `signal_quality`; tracker; `pipeline_feedback`; `_evaluate` (SETTLING, baseline, artifact hold); badge/RESPONSE chips; transition banner; card states; custom-parameter feedback; Live response panel (Scenarios split 50/50) |
| `emg_simulator/visualization.py` | Tracker; `pipeline_feedback`; `_evaluate` (`EMG_RULES`, windows); badge/RESPONSE chips; banner; card states; slider feedback for all 6 controls; Live result panel (Scenarios split 50/50) |
| `eeg_simulator/main.py`, `emg_simulator/main.py` | `cmd_seq` + parameters in the snapshot; counted `send()`; `dashboard.sent_seq`; guarded shadow re-sync; `pipeline_feedback` per frame; EMG `SCENARIO` case-insensitive match |
| `tools/verify_scenario_feedback.py` (new) | Real-pipeline verification and screenshots |
| `emg_simulator/tests/test_scenario_tracker.py` (new) | Tracker unit tests |
| `tools/capture_dashboards.py` | Feeds the in-process acknowledgement |
| `docs/DASHBOARD_REDESIGN_REPORT.md` | Notes that the old EEG quality rule is superseded |

Not changed: DSP, generators, sampling rates, feature windows, classifier thresholds, UDP ports/schemas, control ports, process isolation, Unity code.

## 9. Remaining limitations

- **Thresholds are design choices.** SETTLING 2.5 s, the +5 pp baseline margin and the EMG windows (3.5 s / 7.5 s / 9 s) come from measured behaviour of the synthetic generator. They would need revisiting for a different generator or real hardware.
- **The REST baseline lives in the dashboard only** (the average of clean REST PASS frames). Until REST has been applied once, band scenarios are judged on dominance alone, and the panel says so.
- **EEG presets contain simulated artifacts**, so quality can read DEGRADED for moments in clean scenarios (§3). Band decisions are held during those moments rather than re-judged.
- **The verification harness mirrors `main.py`'s loop** (snapshot drain, re-sync, `pipeline_feedback`, draw) rather than running `main._run_dashboard` itself, because that function owns a real window and event loop. The pipeline process, bridge and dashboard code under test are the real ones.
- **The Unity command shown on the EMG panel is the documented studio mapping** for the configured profile. It does not confirm that Unity received or executed anything.
- **Toasts sit above the footer** and can briefly cover the lowest row of a live panel (about 2.4 s).
- **Pre-existing, unchanged:** the intermittent bonus check in `test_parameter_independence.py` (about 1 in 6 runs; see the redesign report). It passed in this session's run.
