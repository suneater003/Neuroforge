# EEG fix and combined EEG + EMG test: building a tree

**Date:** 2026-11-23 · **Unity:** 6000.6.9f1 · **Result:** 55 / 55 checks passed, 0 runtime errors

## 1. The problem

In the studio, EMG worked but EEG appeared to do nothing. Two causes were found in the saved settings and calibration, both on the Unity side. The Python EEG simulator itself was working: it was sending 20 packets/s on UDP 5005.

| # | Cause | Effect |
|---|-------|--------|
| 1 | The saved EEG profile is **LIGHT**. In that profile the code gave EEG alpha a weight of **0**. | Alpha (HIGH ALPHA) could never deform anything or change the speed. Only beta glow remained, and it shows only on the selected object, so it was easy to miss. |
| 2 | In the saved calibration, the REST alpha noise is large compared with the rest→active range: σ = 0.108 against a range of 0.26. The fixed dead zone was 10 % of that range. | During REST the alpha control spiked to about 0.5–0.6 every few seconds, so the selected object wobbled at random. The response looked like noise, not like the user's state. |

## 2. Fixes (EEG mapping only)

Only the EEG mapping changed: `Assets/Scripts/BCI/EEGVisualController.cs`.

1. **Alpha always has an effect.** Alpha always drives the selected object's deformation: full weight in FORM, half in LIGHT, and full in LIGHT if the *Alpha surface (LIGHT)* option is on. Previously its weight in LIGHT was 0 unless that option was on.
2. **Dead zone that respects noise.** The alpha and beta dead zones are now at least **2σ of the calibrated resting noise**, capped at 85 %, and never smaller than the user's own *EEG dead zone* setting. REST therefore gives exactly zero, while HIGH ALPHA and HIGH BETA still reach full scale.

Two help texts were updated to match: the *Deform & Density* menu description and the help panel line about the profiles.

**Not changed:**
- any EMG code, gesture logic or transform speed;
- the Python simulators;
- UDP ports (5005/5006, 5015/5016) and packet formats;
- the dashboards;
- saved settings and calibration.

## 3. Test: a tree built hands-free with both signals

The new test is `Assets/Editor/TreeBuildDemoTest.cs`, run from the menu **BCI ▸ EEG + EMG Tree Build Test**. It runs inside the real studio scene with the **live Python EEG and EMG simulators**, switching their scenarios through the control ports, the same way the dashboards do.

- Each object is created through the hands-free **Create** menu, using the same actions a clench confirms.
- Each EMG movement uses a *closed loop*, like a user watching the screen: hold the contraction until the target is reached, then switch to RELAXED.

| Step | Signal | What happened | Result |
|------|--------|---------------|--------|
| 1 | both | EEG and EMG streams live; EEG at REST gives alpha 0.00 and beta 0.00 | ✅ |
| 2 Trunk | EMG | Create ▸ Cylinder. Extensor: **Scale Y** 1.00 → 1.51. Extensor: **Translate Y** lifts it onto the floor. | ✅ |
| 3 Crown | EMG | Create ▸ Pyramids & cone ▸ Cone, twice. Extensor: **Scale Uniform** to 2.37 and 1.76. Extensor: **Translate Y** stacks them. Flexor (LIGHT CONTRACTION) moves the top cone down 0.39. | ✅ |
| 4 Alpha | EEG | HIGH ALPHA: alpha control 1.00, lower crown deformation 0.00 → **0.50** (LIGHT profile, half weight, no manual intensity) | ✅ |
| 5 Together | EEG + EMG | Extensor **rotates the crown 83°** while EEG alpha keeps it deformed (minimum 0.47 during the rotation) | ✅ |
| 6 Beta | EEG | HIGH BETA: beta control 1.00, crown **glow 0 → 4.0 HDR** | ✅ |
| 7 REST | both | EEG effects fade to 0. Nothing moves while relaxed. Across all **485 REST samples** of the build, the alpha, beta and deformation maxima were **0.00**. | ✅ |

Full per-check results and 787 signal samples at 10 Hz are in `tree_demo/TreeBuildTest.json`.

### Screenshots

These are 3D views rendered by the studio camera. The on-screen panels are not included because the test runs without a window.

| | |
|---|---|
| ![Trunk](tree_demo/01_trunk_emg.png) **1.** Trunk, scaled and lifted by EMG | ![Shape](tree_demo/02_tree_shape_emg.png) **2.** Two cones scaled and stacked by EMG |
| ![Alpha](tree_demo/03_eeg_alpha_deform.png) **3.** HIGH ALPHA: lower crown deformed (wave) | ![Beta](tree_demo/04_eeg_beta_glow.png) **4.** HIGH BETA: lower crown glowing |
| ![Final](tree_demo/05_final_tree.png) **5.** Finished tree at REST | |

![Timeline](tree_demo/06_signal_timeline.png)

**6.** Signal timeline for the whole run:
- **Grey:** the EMG pulses that built the tree.
- **Blue band:** HIGH ALPHA raises the alpha control, and the green deformation follows it. The EMG rotation happens inside this band.
- **Orange band:** HIGH BETA raises beta and glow.
- **REST:** everything stays flat.

## 4. How to see it yourself

1. Open your project in Unity. The scripts recompile with the fix.
2. Start both services, create an object, and **keep it selected**. EEG acts only on the selected object.
3. On the EEG dashboard, choose **HIGH ALPHA**: the object starts to wave, at half strength in the LIGHT profile. For full strength, switch to **FORM** (`Settings ▸ EEG profile`) or turn on *Alpha surface (LIGHT)*.
4. Choose **HIGH BETA**: the object glows. Choose **REST**: the effects fade and the object stays still.
5. Or run **BCI ▸ EEG + EMG Tree Build Test**. It enters Play Mode, builds the tree, and writes `Logs/TreeBuildTest.json` and `Logs/TreeShots/`.

## 5. Notes and limits

- **EMG coast:** after a contraction is released, a transform keeps moving briefly while the muscle envelope decays. In the run this was 0.06–0.07 for scale and 0.16–0.24 m for translation, after which it stops completely. This is existing EMG behaviour and was not changed. To place something precisely, release slightly early, or use a clench to lock.
- **Not exercised by the test:**
  - gesture recognition itself: the test switches state directly where a clench would lock;
  - colours: set through the material API;
  - X/Z alignment of the cones over the trunk: set directly.
- **How it was run:** batch mode, on a temporary copy of the project, because the editor had the project open. The test's simulator processes were stopped afterwards.
- **Signals are synthetic:** these are simulator scenarios. This shows a mapping from signal levels to creative controls, not decoding of real thoughts or muscle force.
