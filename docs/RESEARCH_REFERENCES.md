# Research references

BCI 3D Studio is a **simulation-first** system. Its EEG and EMG signals are synthetic.
The papers below informed design decisions only. Nothing in this project reproduces, validates or approaches their clinical or experimental results, and no claim is made that it does.

This file keeps three kinds of statement apart:

- **Published:** what the paper reports, taken from its abstract and index records.
- **Applied here:** the design decision in this project that the paper informed.
- **Not claimed:** results this project must not be read as delivering.

---

## 1. Padfield et al. (2022): endogenous EEG BCIs for dynamic device control

Padfield N., Camilleri K., Camilleri T., Fabri S., Bugeja M. *A Comprehensive Review of Endogenous EEG-Based BCIs for Dynamic Device Control.* Sensors 22(15):5802, 2022. DOI: [10.3390/s22155802](https://doi.org/10.3390/s22155802). PMID 35957360.

**Published.** The review covers EEG BCIs that control external devices continuously, in papers up to the end of 2021. It reports two main challenges for endogenous control: strong classification performance is hard to achieve, and decoder outputs are often unstable.

**Applied here.**

- EEG drives only **bounded, slowly varying creative parameters**: deformation intensity, glow and light. It never drives discrete or destructive commands.
- EEG features are normalised to a calibrated REST baseline and active response. A dead zone, exponential smoothing (time constant τ ≈ 0.3–0.35 s) and clamping then stabilise them.
- If the EEG signal is lost, the outputs decay to neutral instead of holding their last value.
  - See `EEGVisualController.cs` and `CalibrationManager.cs`.
- Mesh density is never EEG-controlled, because it is a topology change rather than a continuous parameter.

**Not claimed.** The studio does not decode any intention from real EEG. The synthetic band power in this project is not a measure of real brain activity.

## 2. Jaramillo-Yánez, Benalcázar & Mena-Maldonado (2020): real-time sEMG gesture recognition

Jaramillo-Yánez A., Benalcázar M. E., Mena-Maldonado E. *Real-Time Hand Gesture Recognition Using Surface Electromyography and Machine Learning: A Systematic Literature Review.* Sensors 20(9):2467, 2020. DOI: [10.3390/s20092467](https://doi.org/10.3390/s20092467).

**Published.** The authors review 65 primary studies on real-time recognition of hand gestures from EMG. They note that the field lacks standard concepts for classification, postprocessing, real-time processing and evaluation. They also recommend target-achievement tests of real-world use, rather than classification accuracy alone.

**Applied here.**

- The real-time chain is explicit and has three stages, each measured:
  - windowed features at 30 Hz;
  - a rule-based classifier with a 100 ms confirmation and hysteresis;
  - postprocessing: event confidence and duration gates, a cooldown, and exactly-once delivery of each event.
- Evaluation is **task-based**. The acceptance driver measures complete creation workflows end to end, from synthetic contraction to the Unity command (see `TEST_RESULTS.md`), and does not report classifier accuracy alone.
- The latency of each stage is reported separately, as p50, p95, p99, maximum and sample count.

**Not claimed.** The classifier was not trained or validated on human EMG data, and the gesture-recognition rates in this project come from synthetic scenarios only.

## 3. McMahon & Schukat (2018): low-cost open-source BCI–VR prototype

McMahon M., Schukat M. *A Low-Cost, Open-Source, BCI-VR Game Control Development Environment Prototype for Game Based Neurorehabilitation.* 2018 IEEE Games, Entertainment, Media Conference (GEM), Galway, pp. 114–121. DOI: [10.1109/GEM.2018.8516468](https://doi.org/10.1109/GEM.2018.8516468).

**Published.** The authors built an open-source development environment that uses event-related desynchronisation and synchronisation (ERD/ERS) over the motor cortex to control a 3D object in VR. It was functionally tested on several participants.

**Applied here.**

- The same separated, low-cost architecture is used:
  - each signal source is an independent process;
  - each source streams over UDP on localhost to a Unity 3D front end;
  - the components are open and loosely coupled (ports 5005/5006, plus control ports 5015/5016).
- Each simulator can run headless or with its diagnostic dashboard, so the same studio could later take a real acquisition front end without changes to Unity.

**Not claimed.** The studio contains no ERD/ERS motor-imagery decoding and has no neurorehabilitation use.

## 4. Cioffi et al. (2024): EEG sensorimotor neurofeedback

Cioffi E., Hutber A., Molloy R., et al. *EEG-based sensorimotor neurofeedback for motor neurorehabilitation in children and adults: A scoping review.* Clinical Neurophysiology 167:143–166, 2024. DOI: [10.1016/j.clinph.2024.08.009](https://doi.org/10.1016/j.clinph.2024.08.009). PMID 39321571.

**Published.** The review finds limited evidence for EEG-based sensorimotor neurofeedback in people with movement disorders, especially children. Few studies link functional outcomes specifically to the neurofeedback, and the authors call for clearer neurophysiological parameters.

**Applied here.**

- **Feedback design:** every biosignal-driven effect has continuous, visible feedback.
  - EEG: band-level bars, the normalised α and β control values, and the effective deformation intensity.
  - EMG: flexor and extensor activation shown on the illustrative anatomy, a signed differential gauge, back-hold and pending-confirmation progress, and the event history.
- **Calibration and reporting:**
  - Calibration records baseline variability, and calibration is marked valid only when the active response exceeds that variability.
  - The session recorder saves calibration values and control mappings alongside every interaction, so that any effect can be traced back to its parameters.

**Not claimed.** Nothing here is evidence of neurofeedback efficacy, motor learning or any clinical benefit.

---

### How to cite this project's own results

Results in `TEST_RESULTS.md` come from synthetic signals on a single Windows workstation. Each one is labelled with the stage it measures: Python DSP, the UDP sender, Unity parsing, controller dispatch, or the end-to-end workflow. Photon (display) latency was not measured, because that requires external measurement hardware.
