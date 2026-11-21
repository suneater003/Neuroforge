# Anatomical Asset Credits & Licensing Documentation

This project integrates anatomical 3D models to establish high-fidelity biological grounding for the **Hybrid EEG–EMG BCI Framework for Real-Time Procedural 3D Creation**.

---

## 1. Whole Brain Anatomical Model (Allen Institute Human Brain)

- **Asset Identifier:** `3d-vh-m-allen-brain.glb`
- **Source Repository:** NIH 3D Print Exchange (NIH 3DPX)
- **Model ID:** [NIH 3DPX-020960](https://3d.nih.gov/entries/3DPX-020960)
- **Originating Organization:** Allen Institute for Brain Science / National Institutes of Health (NIH)
- **License:** **Creative Commons Attribution 4.0 International (CC BY 4.0)**
  - https://creativecommons.org/licenses/by/4.0/

### Attribution Notice:
> "Allen Human Brain Model (3DPX-020960)" provided by the NIH 3D Print Exchange, based on data and digital reconstructions from the Allen Institute for Brain Science. Licensed under CC BY 4.0.

### Modifications Applied:
- Source glTF/GLB model preserved in its native coordinate space without geometric mesh decimation or lossy topology alterations.
- Structure hierarchy parsed to map 283 anatomical sub-regions (cerebral cortex gyri, thalamic nuclei, basal ganglia, cerebellar vermis and hemispheres) to 10-20 EEG electrode positions (Fp1, Fp2, C3, O1).
- Offline anatomical renders generated for scientific visualization and dashboard integration.

---

## 2. Complete Upper Limb Musculoskeletal Model

- **Asset Identifier:** `upper-limb.glb` / `upper-limb-human-anatomy-3d-model.gltf`
- **Source Repository:** Open3D / NIH 3D Print Exchange / BioDigital Human / Sketchfab
- **Original Creators / Authors:**
  - **Jan Kooloos, Ph.D.** — Radboud University Medical Center (Radboudumc), Department of Anatomy, Nijmegen, Netherlands.
  - **Eungyeol Lee, M.D., Ph.D.** — Leiden University Medical Center (LUMC), Department of Orthopaedic Surgery, Leiden, Netherlands.
  - In collaboration with anatomical visualization teams and the Open3D community.
- **License:** **Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)**
  - https://creativecommons.org/licenses/by-sa/4.0/

### Attribution Notice:
> "Upper Limb Human Anatomy 3D Model" created by Jan Kooloos (Radboudumc), Eungyeol Lee (LUMC), et al. Licensed under CC BY-SA 4.0.

### Share-Alike (SA) & Modification Obligations:
- Under the terms of the CC BY-SA 4.0 license, any derivative works, adaptations, or modified 3D meshes produced from this model must be distributed under the same or compatible CC BY-SA 4.0 license terms.
- The original glTF and GLB asset files are maintained in `assets/anatomy/source/upper_limb/` in pristine, unmodified condition.
- Hierarchical node mapping and compartment groupings are documented in `assets/anatomy/metadata/muscle_mapping.csv`.
- Derivative 2D anatomical projections and activation mask textures generated in `assets/anatomy/previews/` and `assets/anatomy/masks/` are attributed under CC BY-SA 4.0.

---

## 3. Project Usage & Separation of Concerns

- The 3D anatomical models serve as the anatomical ground truth for:
  1. Correlating simulated surface EMG activations (CH1 Forearm Flexors, CH2 Forearm Extensors) with anatomically realistic muscular compartments.
  2. Grounding 4-channel simulated EEG topological maps with structural brain neuroanatomy (Frontal, Central, Occipital lobes).
  3. Generating real-time visual feedback overlays in the Pygame simulation dashboards and Unity 3D creation workspace.
- Neither model contains proprietary commercial restrictions that prevent academic, research, or open scientific usage under the designated Creative Commons licenses.

