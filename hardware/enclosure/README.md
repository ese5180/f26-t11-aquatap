# AquaTap wearable enclosure (concept stage)

Concept models and renders for the swimmer wearable. **Status: concept v0. These are mesh models for review and fit checks, not manufacturable CAD.**

## Current direction: Concept A2, sonar strap pod on a pivot base

- **No wall beacon.** The pod is its own pulse-echo sonar: it sends a 200 kHz ping and times the echo off the wall. The transducer transmits and receives behind a 12.5 mm acoustic window (about 36° beam; a 10 mm window gives about 45°, a 20 mm window about 22°).
- **Mounting.** The strap passes through a tunnel in a TPE base, so the base stays fixed on the goggle strap at the temple.
- **Pivot.** The pod turns on a hub in the base, about the axis normal to the head: ±40° in 10° detents, to match how the swimmer carries their head. Raised ticks on the base and a pointer on each side of the pod let a swimmer set the angle by feel.
- **Touch and status features.** A tactile chevron and three dots on top point toward the transducer end. There is a status LED near the tail and magnetic pogo charging contacts under the tail, so the enclosure has no open port.
- **Envelope.** The pod is about 52 × 26 × 18 mm and the base about 38 × 28 × 7 mm; the stack sits about 25 mm off the head. Estimated about 25 g assembled (HRS-01 target is ≤ 40 g).
- **Assumed internals.** nRF52840 module, IMU, a TUSS4470-class ultrasonic TX/RX front end, a haptic driver, a charger, a ~150 mAh Li-Po and a coin LRA. All are placeholders until parts are selected.

Superseded: concept A v0, a receive-only strap pod built around the purchased wall beacon, which is no longer part of the design. Its renders are kept in `renders/concepts_v0/` for reference.

## Layout

| Path | Contents |
|---|---|
| `model/aquatap_a2.py` | Parametric Blender model, render views and exporter for A2 (units: mm) |
| `model/concepts_v0.py` | Model and render views for the superseded concept A v0 |
| `model/annotate*.py`, `model/callouts.json` | Add titles and callouts to the renders |
| `exports/` | `AquaTap_A2_*.stl` per part (mm, watertight, decimated for printing); `AquaTap_A2.glb` (colored assembly, metres); `.obj` and `.mtl`; `.blend` |
| `renders/a2/` | A2 renders: hero, pivot range, as worn, underside, exploded |
| `renders/concepts_v0/` | Concept A v0 renders |

## Regenerate

Needs Python 3.13 and `pip install bpy` (Blender 5.3 as a module). Run from `model/`:

```bash
python aquatap_a2.py export ../exports                     # STL / GLB / OBJ / .blend
python aquatap_a2.py p_hero p_hero.png 48 1280 960         # views: p_hero p_under p_worn p_exploded p_top_<deg>
```

Main parameters are at the top of the A2 section in `aquatap_a2.py`: `a2_profile()` sets the body shape, `WIN_R` the window radius, `XP` the pivot position, `B_LEN`/`B_HW` the base size, and `TICK_R` the radius of the detent ticks.

## Known limits / next steps

- The pod and base are solid: no wall thickness, internal cavity, O-ring groove, snap fits or detent mechanism yet.
- The meshes import into SolidWorks only as graphics bodies. Next step is a CadQuery rebuild with a STEP export: about 1.2 mm walls, a split line with a gasket groove, a transducer pocket, the hub and detent ring, and component keep-outs.
- Window size (beam width against nose size and drag) and range need bench validation. 5 m of range is likely to need the TUSS4470 pre-driver mode with external FETs.
- The README still describes the purchased wall beacon in HRS-03, HRS-09, SEC-05 and SEC-06; those sections need rewriting for pulse-echo.
