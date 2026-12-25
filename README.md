<h1 align="center">
<picture>
  <source media="(max-width: 640px)" srcset="docs/assets/hero-mobile.svg">
  <img src="docs/assets/hero.svg" width="100%" alt="NeuroForge. EEG and EMG traces from the simulators flow into a 3D object.">
</picture>
</h1>

<p align="center"><b>A hybrid EEG + EMG digital twin laboratory. My final-year B.Tech CSE major project.</b></p>

<p align="center">
  <img src="docs/assets/badges/1-python.svg" height="26" alt="Python: 3.11">
  <img src="docs/assets/badges/2-unity.svg" height="26" alt="Unity: 6">
  <img src="docs/assets/badges/3-numpy.svg" height="26" alt="NumPy: SciPy">
  <img src="docs/assets/badges/4-transport.svg" height="26" alt="Transport: UDP">
  <img src="docs/assets/badges/5-signals.svg" height="26" alt="Signals: synthetic">
  <img src="docs/assets/badges/6-status.svg" height="26" alt="Status: working prototype">
</p>

<p align="center">
  <a href="#see-it-build-a-tree"><img src="docs/assets/nav/demo.svg" height="42" alt="Demo"></a>
  <a href="#what-it-can-do"><img src="docs/assets/nav/features.svg" height="42" alt="Features"></a>
  <a href="#how-it-works"><img src="docs/assets/nav/architecture.svg" height="42" alt="Architecture"></a>
  <a href="#quick-start"><img src="docs/assets/nav/setup.svg" height="42" alt="Setup"></a>
  <a href="#roadmap"><img src="docs/assets/nav/roadmap.svg" height="42" alt="Roadmap"></a>
</p>

NeuroForge explores a simple question: could someone create in 3D without using their hands? Simulated muscle signals choose menus and move objects. Simulated brain rhythms change how those objects look.

> [!IMPORTANT]
> **All signals are synthetic.** No EEG or EMG hardware is connected and no human data was recorded. NeuroForge doesn’t read thoughts, and it is not a medical device. The results test the software, not how well real people could use it.

<p align="center"><a href="docs/README.md">All documentation</a> · <a href="docs/USER_GUIDE.md">User guide</a> · <a href="docs/TEST_RESULTS.md">Test evidence</a></p>

## See it build a tree

<p align="center">
  <a href="docs/assets/tree-build.gif"><img src="docs/assets/tree-build.gif" width="92%" alt="A trunk appears, a tree takes shape, alpha changes its form and beta makes it glow"></a><br>
  <sub>Five real stills from an automated studio test, joined with short fades. <a href="docs/EEG_EMG_TREE_REPORT.md">Read the full report</a>.</sub>
</p>

Live simulated EMG scaled and moved the parts. Alpha changed the shape and beta added the glow. Colours and some alignment were set directly by the test.

**Try the interactive version:** choose gestures and move the alpha and beta sliders. Clone or download the repository, then open [`showcase/index.html`](showcase/index.html) in a browser. GitHub shows that file as code and doesn’t run it.

## Why it matters

Most 3D tools assume two working hands. Brain and muscle signals could give some people another way to create, but developing that kind of interface is slow. Each test normally needs sensors, a volunteer and a careful setup, and signals change from one session to the next.

NeuroForge starts at the other end. It provides a **repeatable signal source**, so the processing, controls and safety behaviour can be built and tested first. If something breaks, the same situation can be played again.

It is useful for:

- **Students and researchers** testing hybrid control ideas without lab equipment
- **Assistive-technology developers** working on what happens *after* a signal is measured
- **Teachers** showing how filtering, features and gesture detection connect

### What "digital twin" and "hardware-in-the-loop" mean here

The simulators stand in for the person and the sensors, and Unity shows the live result. The project uses the structure of a hardware-in-the-loop bench, where a real device could later replace a simulator. **That hardware step hasn't been done yet.**

## What it can do

<table>
<tr>
<td width="50%" valign="top">

**Repeatable signal labs**

8 EEG and 13 EMG scenarios, including fatigue, noise and signal loss.

</td>
<td width="50%" valign="top">

**Hands-free studio**

Create, move, shape and light objects through a gesture menu, with undo, save slots and OBJ export.

</td>
</tr>
<tr>
<td width="50%" valign="top">

**Two signals, two jobs**

EMG makes decisions. EEG only changes appearance, because it moves too slowly to press a button.

</td>
<td width="50%" valign="top">

**Safe signal loss**

If EMG goes quiet, movement stops. If EEG goes quiet, its effects fade.

</td>
</tr>
</table>

<details>
<summary><b>Look inside the studio and both laboratories</b></summary>

<table>
<tr>
<td width="50%" valign="top"><a href="docs/screenshots/studio/build_menu_1366x768.png"><img src="docs/screenshots/studio/build_menu_1366x768.png" width="100%" alt="Studio main menu with Lighting selected"></a><br><sub>Unity studio menu, operated by gestures</sub></td>
<td width="50%" valign="top"><a href="docs/screenshots/studio/studio_annotated.png"><img src="docs/screenshots/studio/studio_annotated.png" width="100%" alt="Studio with its main areas numbered"></a><br><sub>Studio layout</sub></td>
</tr>
<tr>
<td width="50%" valign="top"><a href="docs/screenshots/dashboards/eeg_overview_1366x768.png"><img src="docs/screenshots/dashboards/eeg_overview_1366x768.png" width="100%" alt="EEG dashboard"></a><br><sub>EEG laboratory</sub></td>
<td width="50%" valign="top"><a href="docs/screenshots/dashboards/emg_overview_1366x768.png"><img src="docs/screenshots/dashboards/emg_overview_1366x768.png" width="100%" alt="EMG dashboard"></a><br><sub>EMG laboratory</sub></td>
</tr>
</table>

</details>

## How it works

<picture>
  <source media="(max-width: 640px)" srcset="docs/assets/flow-mobile.svg">
  <img src="docs/assets/flow.svg" width="100%" alt="Workflow. Generate: Synthetic EEG at 256 Hz, EMG at 1000 Hz. Clean: Bandpass and 50 Hz notch filters. Understand: Band power for EEG, gesture rules for EMG. Send: JSON over local UDP, 20 times a second. Act: Unity moves, shapes or lights the object.">
</picture>

```mermaid
flowchart LR
    subgraph EEG[EEG service, Python]
        A1[4 synthetic channels<br/>256 Hz] --> A2[Filter and Welch PSD] --> A3[Alpha and beta levels]
    end
    subgraph EMG[EMG service, Python]
        B1[2 synthetic channels<br/>1000 Hz] --> B2[Filter, rectify, envelope] --> B3[Rule-based<br/>gesture classifier]
    end
    subgraph U[Unity studio, C#]
        C1[Check and queue packets] --> C2[Menus and movement]
        C1 --> C3[Shape, glow and light]
        C2 & C3 --> C4[3D scene]
    end
    A3 -->|UDP 5005| C1
    B3 -->|UDP 5006| C1
```

**The two signals have different jobs on purpose.** EMG makes the decisions, because a muscle contraction has a clear start and end. EEG changes slowly, so it only shapes appearance and never presses a button.

| Stage | EEG | EMG |
|---|---|---|
| Channels | Fp1, Fp2, C3, O1 | Forearm flexor and extensor |
| Filtering | 0.5–45 Hz bandpass, 50 Hz notch | 20–450 Hz bandpass, 50 Hz notch |
| Features | Delta, theta, alpha and beta power | Envelope, amplitude and spectrum |
| Practice scenarios | 8 | 13, including fatigue, noise and signal loss |
| Output rate | 20 packets a second | 20 packets a second, plus instant gesture events |

### Design decisions

- **Signal processing runs in its own process.** Drawing the dashboard in the same process slowed processing from 30 Hz to as low as 9.5 Hz. Separating them fixed it.
- **Gestures are rules, not machine learning.** Every decision can be explained and repeated.
- **Losing a signal means stopping.** If EMG goes quiet, movement stops. If EEG goes quiet, its effects fade away.

<details>
<summary><b>From a muscle contraction to an action</b></summary>

```mermaid
sequenceDiagram
    participant G as EMG generator
    participant D as Signal processing
    participant C as Gesture classifier
    participant U as Unity studio
    G->>D: Raw samples
    D->>C: Flexor and extensor levels
    C->>C: Hold for at least 100 ms
    C->>U: Gesture event over UDP
    U->>U: Check confidence, duration and cooldown
    U->>U: Menu action or movement
```
</details>

## Controls

| Simulated gesture | In a menu | While moving an object |
|---|---|---|
| Flexor pulse | Previous | Move in the negative direction |
| Extensor pulse | Next | Move in the positive direction |
| Hand clench | Confirm | Lock and finish |
| Hold flexor for about 1 second | Back | Not used |
| Rest | Nothing | Stop |

In the default **FORM** profile, alpha changes the object's shape, and beta controls glow and light.

## Quick start

You need **Python 3.11**. This runs the two signal laboratories, which work without Unity:

```bash
git clone https://github.com/suneater003/neuroforge.git
cd neuroforge
pip install -r eeg_simulator/requirements.txt
python run_simulator.py        # EEG laboratory
python run_emg_simulator.py    # EMG laboratory, in a second terminal
```

Press `1` to `8` in the EEG window to switch scenario, and `U` to turn streaming on or off.

### The Unity studio

> **The Unity project isn't in this repository yet.** It is a separate Unity 6 project (6000.6.9f1). The [user guide](docs/USER_GUIDE.md) covers setup, calibration and use for anyone who has it.

On Windows, the background services can be managed without the dashboards:

```bat
tools\services\start_services.bat
tools\services\status_services.bat
tools\services\stop_services.bat
```

## Results

### Checked again on 25 December 2026

| Check | Result |
|---|---|
| EMG unit tests | 51 of 51 passed |
| EEG scripts: signal processing, headless run, parameter independence, UDP, pipeline timing | 5 of 5 passed |
| EEG pipeline timing | 30.25 updates and 20 packets a second, no gaps |

### Recorded on 22 November 2026, with Unity

| Measure | Result |
|---|---|
| Hands-free workflows, clean single run | 16 of 17; the last passed after a fault in its test was fixed |
| 33-minute session | About 39,000 packets per stream, none dropped, 11 stale ones rejected at start-up |
| Signal source to Unity | Typically 6 ms, and 15 ms or less for 95% of packets |
| Gesture message to command | Typically 0.11 ms |

These are software delays on one computer. They don't include sensors or the screen. Recognising a synthetic contraction takes longer, about 0.4 to 0.75 seconds. Full method: [test results](docs/TEST_RESULTS.md).

<details>
<summary><b>Tree test, step by step</b></summary>

| Shape built with EMG | Changed by alpha | Lit by beta |
|---|---|---|
| ![Tree shape](docs/tree_demo/02_tree_shape_emg.png) | ![Alpha effect](docs/tree_demo/03_eeg_alpha_deform.png) | ![Beta glow](docs/tree_demo/04_eeg_beta_glow.png) |

</details>

<details>
<summary><b>Run the tests</b></summary>

```bash
# EMG
python -m unittest discover -s emg_simulator/tests -p "test_*.py" -v

# EEG
cd eeg_simulator
python test_dsp.py
python test_headless_sim.py
python test_parameter_independence.py
python test_pipeline_worker.py
python test_udp.py             # close Unity first: both use port 5005
```

`test_final_polish.py` and `test_responsive_resolutions.py` also save new images in `eeg_simulator/snapshots/`.
</details>

## Limits

- Real EEG and EMG are noisier and differ between people. Performance with real users is unknown.
- After a muscle relaxes, an object can drift briefly: up to 0.75 seconds in 95% of measured cases.
- About 1 to 2.5% of simulated pulses near the threshold were missed.
- The Classic gesture profile hasn't had a full acceptance run.
- The complete studio has only been tested on Windows.

## Roadmap

- [x] Build repeatable EEG and EMG signal laboratories
- [x] Control the Unity studio with both signals
- [x] Complete a 33-minute session without dropped packets
- [ ] Put the Unity project under version control
- [ ] Reduce drift after a contraction ends
- [ ] Set gesture thresholds for each user during calibration
- [ ] Test the processing code with public EEG and EMG recordings
- [ ] Connect real acquisition hardware
- [ ] Run a user study, with ethics approval and informed consent

## Repository structure

| Path | Contents |
|---|---|
| [`eeg_simulator/`](eeg_simulator/README.md) | EEG generator, processing, dashboard and tests |
| [`emg_simulator/`](emg_simulator/README.md) | EMG generator, classifier, dashboard and tests |
| `tools/` | Services, acceptance driver and verification tools |
| `assets/anatomy/` | Brain and arm models with credits |
| [`docs/`](docs/README.md) | Guides, technical report and test evidence |

## Credits

- **Brain model:** Allen Human Brain Model (3DPX-020960), NIH 3D Print Exchange, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)
- **Arm model:** Upper Limb Human Anatomy 3D Model by Jan Kooloos, Eungyeol Lee and others, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Images made from it use the same licence.

Claude (Anthropic) assisted with development and documentation.

Full notices: [asset credits](assets/anatomy/metadata/ASSET_CREDITS.md). Papers behind the design: [research references](docs/RESEARCH_REFERENCES.md).

## Licence

The code and documentation are free to use, study, change and build on under the [Apache License 2.0](LICENSE). Research use and contributions are welcome.

The brain and arm models, and images made from them, keep their own Creative Commons licences. See [NOTICE](NOTICE).
