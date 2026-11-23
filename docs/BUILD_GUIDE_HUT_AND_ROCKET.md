# Hands-Free Build Guide — Hut and Rocket (BCI 3D Studio)

Two worked examples built entirely with the EMG/EEG controls of BCI 3D Studio. They use the
shapes from the *3D Geometric Shapes* sheet that the studio can make.

---

## 1. Shapes: what the studio can make

The studio creates three primitives: **Cube**, **Sphere** and **Cylinder**. The other shapes on the sheet are built from them by scaling and rotating:

| Shape on the sheet | How to make it in the studio |
|---|---|
| Cube | Cube, uniform scale |
| Cuboid | Cube, scale X / Y / Z separately |
| Sphere | Sphere, uniform scale |
| Ellipsoid | Sphere, scale one axis more than the others |
| Semisphere | Sphere moved down so half of it is under the floor or inside another object |
| Cylinder | Cylinder (height 2 at scale Y = 1) |
| Triangular prism (roof) | Cube rotated 45° about Z, with its lower half hidden inside the walls (§3, step 2) |
| Disc / porthole | Cylinder with scale Y ≈ 0.03, rotated 90° about X |

**Update: shape library added.** The studio now creates all 18 shapes on the sheet directly:
- `Create` → Cuboid;
- `Create → Round shapes / Prisms / Pyramids & cone / Platonic solids` for the rest.

See `docs/SHAPE_LIBRARY_REPORT.md` in the Unity project. The builds below still work as written, and you can swap in the real shapes:
- a **Triangular Prism** turned on its side for the hut roof;
- a **Cone** (default Ø 1 × 1 tall) for the rocket nose;
- a **Hemisphere** for the bushes.

**Size reference:**

| Primitive | Size at scale 1 |
|---|---|
| Cube | 1 × 1 × 1 |
| Sphere | diameter 1 |
| Cylinder | diameter 1, height 2 |

Positions are the **centre** of the object; the floor is at y = 0.

**Studio limits:**

| Property | Range |
|---|---|
| Scale (each axis) | 0.2 – 5 |
| Position x | −10 … 10 |
| Position y | 0.1 … 10 |
| Position z | −8 … 15 |
| Objects | 64 at most |

## 2. Controls you will use (Immediate gesture profile)

| Action | Gesture |
|---|---|
| Move the menu focus | Short **flexor** pulse = previous, short **extensor** pulse = next |
| Confirm / select | **Clench** (co-contraction) |
| Back | Hold the **flexor** for ≥ 1 s (Classic profile: double clench) |
| Continuous transform | In Translate / Rotate / Scale on an axis: **extensor = +**, **flexor = −**. Contract harder to go faster. Relax to stop. **Clench** locks the value. |

**Menu paths:**

| Task | Menu path |
|---|---|
| Create a shape | `Main Menu → Create → Cube / Sphere / Cylinder`. The new object is selected and framed. |
| Move / rotate / resize | `Transform → Translate / Rotate / Scale → Axis X / Y / Z` (Scale also has `Uniform`) |
| Copy | `Edit (Undo / Delete) → Duplicate`. The copy is selected; then only translate it. |
| Colour | `Material & Glow → Colour preset` or `Custom hue`. `Emission (manual)` makes a part glow. |
| Pick another part | `Select Object` (browse with flexor/extensor, clench to pick) |
| Look around | `Camera → Orbit / Tilt / Zoom / Focus selected` |
| Save your work | `Project (Save / Export) → Save to slot`, `Export OBJ (all)` |

**Reading your values.** The selection panel shows `Pos x y z`, `Rot x° y° z°` and `Scale x y z` live. Contract gently until the number reaches the target, relax, then clench to lock. If you overshoot, use the other muscle to come back.

**Speed.** Continuous EMG transforms now run at **40 % speed** by default. That is about 1.4 units/s and 43°/s at full contraction with neutral EEG. A high EEG Activity Index can still speed this up. Change it under:
- `Transform → Transform speed`, or
- `Settings → EMG transform speed`.

The range is 10–100 %, it is saved in the studio settings, and the clench confirms the value. For fine placement (doors, windows) **25 %** works well.

**Tips.**
- Run EMG calibration first (`Calibration → EMG calibration`).
- Use `Camera → Focus selected` before each part.
- Every transform is one undo step (`Edit → Undo`).

---

## 3. Example case 1 — a hut

**Goal:** a small hut with cuboid walls, a triangular-prism roof, a door, a glowing window, a cylinder chimney and ellipsoid/semisphere bushes. It takes 7 objects.

```
            ___        ← chimney (cylinder)
       /\  |   |
      /  \ |___|
     /    \            ← roof (cube rotated 45° = triangular prism)
    /______\
    |  ▭   |           ← window (thin cuboid, glowing)
    |  ▯   |           ← door (thin cuboid)
    |______|    ()     ← walls (cuboid)   bush (ellipsoid / semisphere)
```

The house is centred on **x = 0, z = 4**. The front wall faces the default camera (the low-z side, z = 2.5). If you see the back, use `Camera → Orbit`.

| # | Part (sheet shape) | Create | Scale (X, Y, Z) | Rotation | Position (x, y, z) | Colour |
|---|---|---|---|---|---|---|
| 1 | Walls (cuboid) | Cube | 3, 2, 3 | — | 0, 1.0, 4 | warm brown / wood |
| 2 | Roof (triangular prism) | Cube | 2.2, 2.2, 3.4 | Z = 45° | 0, 2.0, 4 | dark red |
| 3 | Door (thin cuboid) | Cube | 0.8, 1.4, 0.1 | — | 0, 0.7, 2.45 | dark brown |
| 4 | Window (thin cuboid) | Cube | 0.6, 0.6, 0.1 | — | 0.95, 1.3, 2.45 | yellow, Emission ≈ 1.5 |
| 5 | Chimney (cylinder) | Cylinder | 0.35, 0.5, 0.35 | — | 0.8, 3.0, 4.6 | grey |
| 6 | Bush (ellipsoid) | Sphere | 0.9, 0.6, 0.9 | — | 2.3, 0.3, 2.8 | green |
| 7 | Bush (semisphere) | Sphere | 1.0, 1.0, 1.0 | — | −2.3, 0.1, 2.8 | green (Duplicate of 6, then re-scale) |

### Step by step

1. **Walls.**
   1. `Create → Cube`.
   2. `Transform → Scale → Axis X`: extensor until Scale x = **3.00**, then clench. Hold the flexor 1 s to go back.
   3. Repeat on **Axis Y** to 2.00 and **Axis Z** to 3.00.
   4. `Translate → Axis X` to 0.00, then **Axis Y** to 1.00 so the walls stand on the floor, then **Axis Z** to 4.00.
   5. `Material & Glow → Colour preset` → a brown/wood tone.
2. **Roof (prism).**
   1. `Create → Cube` and scale it to **2.2 / 2.2 / 3.4**.
   2. `Rotate → Axis Z`: extensor until Rot z = **45°**.
   3. Translate to **(0, 2.0, 4)**. The lower half of the rotated cube sits inside the walls, so you see a triangular prism. The ridge is at y ≈ 3.56, and the eaves overhang the walls slightly at y = 2.
   4. Colour it dark red.
3. **Door.** Create a Cube, scale it to **0.8 / 1.4 / 0.1**, translate to **(0, 0.7, 2.45)** so it sits on the front wall, and colour it dark brown.
4. **Window.**
   1. With the door selected, `Edit → Duplicate`.
   2. Scale the copy to **0.6 / 0.6 / 0.1** and translate to **(0.95, 1.3, 2.45)**.
   3. Colour it yellow and raise `Emission (manual)` to about **1.5** so it looks lit from inside.
   4. Optional: `EEG beta glow` lets your EEG beta level brighten it.
5. **Chimney.**
   1. `Create → Cylinder`, scale it to **0.35 / 0.5 / 0.35** (1.0 tall).
   2. Translate to **(0.8, 3.0, 4.6)**. Its base is buried in the roof slope (roof surface ≈ y 2.76 at x = 0.8).
   3. Colour it grey.
6. **Bushes.**
   1. `Create → Sphere`, scale it to **0.9 / 0.6 / 0.9** (an ellipsoid) and translate to **(2.3, 0.3, 2.8)**. Colour it green.
   2. Duplicate it, scale the copy to **1 / 1 / 1** and move it to **(−2.3, 0.1, 2.8)**. Half of it is below the floor, which makes a **semisphere**.
7. **Look and save.**
   1. `Camera → Orbit` to walk round the hut.
   2. Select the window, then turn `Lighting → Point light` on. The light follows the selected object (just above and in front of it), giving a lamp-lit evening scene.
   3. `Project → Save to slot 1`, then `Export OBJ (all)`.

**Optional EEG touch.** `Deform & Density → Mode: Smooth Wave` on the bushes, with low intensity and `EEG alpha drive` on. The bushes then sway with your simulated alpha level.

---

## 4. Guide 2 — a rocket at lift-off

**Goal:** a vertical rocket with a cylinder body, an ellipsoid nose, four cuboid fins, a nozzle, a glowing ellipsoid flame, a porthole and a stripe. It takes 11 objects.

```
        /\        ← nose (sphere stretched in Y = ellipsoid)
       |  |
       | ◯|       ← porthole (flat cylinder)
       |==|       ← stripe (thin cylinder ring)
       |  |       ← body (cylinder, 4 tall)
      /|  |\      ← 4 fins (thin cuboids)
       [__]       ← nozzle (short cylinder)
        ()        ← flame (glowing ellipsoid)
```

The rocket stands on the axis **x = 0, z = 4**, lifted 1.5 units so the flame is visible under it.

| # | Part (sheet shape) | Create | Scale (X, Y, Z) | Rotation | Position (x, y, z) | Colour |
|---|---|---|---|---|---|---|
| 1 | Body (cylinder) | Cylinder | 1, 2, 1 | — | 0, 3.5, 4 | white / light grey |
| 2 | Nose (ellipsoid) | Sphere | 1, 1.8, 1 | — | 0, 5.5, 4 | red |
| 3 | Fin right (cuboid) | Cube | 0.9, 1.0, 0.08 | — | 0.75, 2.0, 4 | red |
| 4 | Fin left | Duplicate 3 | — | — | −0.75, 2.0, 4 | red |
| 5 | Fin front | Cube | 0.08, 1.0, 0.9 | — | 0, 2.0, 3.25 | red |
| 6 | Fin back | Duplicate 5 | — | — | 0, 2.0, 4.75 | red |
| 7 | Nozzle (cylinder) | Cylinder | 0.6, 0.25, 0.6 | — | 0, 1.35, 4 | dark grey |
| 8 | Flame (ellipsoid) | Sphere | 0.45, 0.9, 0.45 | — | 0, 0.75, 4 | orange, Emission ≈ 2–3 |
| 9 | Porthole (disc) | Cylinder | 0.35, 0.03, 0.35 | X = 90° | 0, 4.4, 3.48 | light blue, slight emission |
| 10 | Stripe (ring) | Cylinder | 1.06, 0.06, 1.06 | — | 0, 2.9, 4 | red |
| 11 | Launch pad (optional cuboid) | Cube | 3, 0.2, 3 | — | 0, 0.1, 4 | concrete grey |

### Step by step

1. **Body.**
   1. `Create → Cylinder`, then `Scale → Axis Y` to **2.00**. The body is now 4 tall and 1 wide.
   2. Translate to **(0, 3.5, 4)**. The body now spans y 1.5 – 5.5.
   3. Colour it white.
2. **Nose.**
   1. `Create → Sphere`, `Scale → Axis Y` to **1.80** (an ellipsoid).
   2. Translate to **(0, 5.5, 4)**. Its lower half sits inside the body top and the tip is at y ≈ 6.4.
   3. Colour it red.
3. **Fins.**
   1. `Create → Cube`, scale it to **0.9 / 1.0 / 0.08** and move it to **(0.75, 2.0, 4)**. The inner part is hidden in the body.
   2. `Duplicate`, then translate the copy along X to **−0.75**.
   3. For the front and back fins, create a new Cube scaled **0.08 / 1.0 / 0.9** at **(0, 2.0, 3.25)**, duplicate it and move the copy to z = **4.75**.
   4. Colour all four red.
   5. Optional swept look: `Rotate → Axis Z` ±15° on the left and right fins.
4. **Nozzle.** `Create → Cylinder`, scale it to **0.6 / 0.25 / 0.6** (0.5 tall), move it to **(0, 1.35, 4)** and colour it dark grey.
5. **Flame.**
   1. `Create → Sphere`, scale it to **0.45 / 0.9 / 0.45** and move it to **(0, 0.75, 4)**.
   2. Colour it orange and set `Emission (manual)` to **2–3**.
   3. Turn on `EEG beta glow` so the engine burns brighter with higher simulated beta. In the EEG simulator, select **HIGH BETA** to see the effect.
6. **Porthole.**
   1. `Create → Cylinder`, scale it to **0.35 / 0.03 / 0.35** (a disc).
   2. `Rotate → Axis X` to **90°** so it faces the front.
   3. Move it to **(0, 4.4, 3.48)**, on the body surface at z = 3.5.
   4. Light blue, with a little emission.
7. **Stripe.** `Create → Cylinder`, scale it to **1.06 / 0.06 / 1.06** (a thin ring slightly wider than the body), move it to **(0, 2.9, 4)** and colour it red.
8. **Launch pad (optional).** `Create → Cube`, scale it to **3 / 0.2 / 3**, move it to **(0, 0.1, 4)** and colour it grey. The flame then touches the pad, as at ignition.
9. **Finish.**
   1. Select the flame, then turn `Lighting → Point light` on and set `Point colour` to orange. The light follows the selected flame, so it lights the lower body and pad.
   2. `Camera → Tilt` / `Orbit` for a low hero angle.
   3. `Project → Save to slot 2` and `Export OBJ (all)`.

**Optional EEG touch.** Select the flame and set `Deform & Density → Mode: Turbulence`, intensity about 0.3, with `EEG alpha drive` on. The flame then flickers with your simulated alpha.

---

## 5. Practising with the simulators

- Start both services, run EMG calibration, then keep the EMG simulator on **RELAXED** between moves.
- **Moving with the simulator:**
  - *LIGHT CONTRACTION* (flexor) moves the selection in the − direction;
  - *EXTENSOR CONTRACTION* moves it in the + direction;
  - *STRONG BOTH* (clench) confirms.
- **Using the custom controls:** in the EMG dashboard's Scenarios tab, set CH1 or CH2 activation to about 30–40 %. This gives slow, steady motion for precise placement, and the dashboard confirms each change.
- If a part drifts past its target, relax first, then apply the opposite muscle gently.

Signals in this studio are synthetic. These builds demonstrate hands-free control of a 3D studio; they are not measurements of real muscle force or decoded thought.
