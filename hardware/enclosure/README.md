# AquaTap wearable enclosure (concept stage)

CAD, models and renders for the swimmer wearable. **Status: concept CAD (solid STEP). The geometry is credible for layout and fit checks, but it is not yet a DFM-reviewed, production design.**

## Current direction: Concept A2, sonar strap pod on a pivot base

- **No wall beacon.** The pod is its own pulse-echo sonar: it sends a 200 kHz ping and times the echo off the wall. The transducer transmits and receives behind a 12.5 mm acoustic window (about 36° beam; a 10 mm window gives about 45°, a 20 mm window about 22°).
- **Mounting.** The strap passes through a tunnel in a TPE base, so the base stays fixed on the goggle strap at the temple.
- **Pivot.** The pod turns on a hub that snaps into the base, about the axis normal to the head: ±40° in 10° detents, to match how the swimmer carries their head. Raised ticks on the base and a pointer on each side of the pod let a swimmer set the angle by feel.
- **Touch and status features.** A tactile chevron and three dots on top point toward the transducer end. There is a status LED light pipe near the tail and magnetic pogo charging contacts under the tail, so the enclosure has no open port.
- **Envelope.** The pod is 52 × 26 × 18.6 mm and the base 38 × 28 × 8.3 mm (including ticks); the stack sits about 26 mm off the head. Estimated mass is 21.3 g assembled (HRS-01 target is ≤ 40 g); see `cad/report.json`.
- **Assumed internals.** nRF52840 module, IMU, a TUSS4470-class ultrasonic TX/RX front end, a haptic driver, a charger, a ~120 mAh Li-Po (23 × 15.6 × 3.8 mm) and an 8 mm coin LRA. All are placeholder envelopes until parts are selected.

Superseded: concept A v0, a receive-only strap pod built around the purchased wall beacon, which is no longer part of the design. Its renders are kept in `renders/concepts_v0/` for reference.

## CAD (STEP)

`step/AquaTap_A2_assembly.step` is the assembled model and `step/AquaTap_A2_exploded.step` the same parts exploded. Both contain 19 named, coloured solids; `step/parts/` holds one STEP per part. They open in SolidWorks as real solid bodies.

| Part | Notes |
|---|---|
| `pod_top_shell` | PC/ABS cup, 1.4 mm walls; transducer port (Ø12.7), LED hole, tactile chevron and dots |
| `pod_base_plate` | PC/ABS floor plate. Parting plane at z = 2.0 with a 0.7 × 0.6 mm gasket groove. Hub (Ø19.2) with a Ø20.5 snap lip and two detent nubs; index pointers; pogo holes |
| `gasket` | Silicone perimeter gasket, 0.75 mm tall in a 0.6 mm groove (0.15 mm squeeze) |
| `bezel`, `acoustic_window`, `xdcr_oring`, `transducer_200khz` | Front stack: bezel ring, Ø12.5 × 1.4 urethane window, face-seal O-ring, transducer with flange |
| `pcb` + `nrf52840_module`, `ultrasonic_afe`, `haptic_driver`, `imu`, `charger` | 25.5 × 16 × 1.0 mm board with component envelopes |
| `lipo`, `lra`, `pogo_pin_1/2`, `led_light_pipe` | Internal envelopes |
| `strap_base` | TPE 70A. Strap tunnel 11 × 2.2 mm, concave underside (R75), hub recess with an undercut groove, 9 detent notches per side, tactile ticks |

The frame is mm. +X runs from the nose to the tail, +Z points up out of the head, and the pivot axis is vertical at x = 22.

**Interference check (`cad/report.json`):** every part pair was intersected. The only overlap is the intended gasket squeeze (top shell × gasket, 15.3 mm³).

`renders/cad/` holds previews made from the CAD: assembled, exploded and a half-section.

## Layout

| Path | Contents |
|---|---|
| `cad/aquatap_a2_cad.py` | CadQuery model: parameters at the top, writes STEP / STL / `report.json` |
| `cad/section.py`, `cad/preview.py` | Half-section meshes and Blender preview renders from the CAD output |
| `step/` | STEP assembly, exploded assembly, per-part STEP |
| `model/aquatap_a2.py` | Earlier Blender concept model and render views (surface shape only) |
| `model/concepts_v0.py` | Model and render views for the superseded concept A v0 |
| `model/annotate*.py`, `model/callouts.json` | Titles and callouts for the concept renders |
| `exports/` | Mesh exports of the concept model (STL, GLB, OBJ, .blend); use `step/` for CAD |
| `renders/cad/`, `renders/a2/`, `renders/concepts_v0/` | CAD previews, A2 concept renders, v0 renders |

## Regenerate

```bash
pip install cadquery                              # CadQuery 2.8 / OCP 7.9
cd cad
python aquatap_a2_cad.py out                      # STEP + STL + report.json (~10 min, mostly the interference check)
python section.py out/parts out/stl/section       # optional: half-section meshes
pip install bpy                                   # optional, Python 3.13: preview renders
python preview.py out/stl/exploded exploded.png exploded   # views: assembled | exploded | section
```

The main parameters are at the top of `aquatap_a2_cad.py`:

- `profile()`: body shape
- `T`: wall thickness
- `Z_SPLIT`: parting plane
- `WIN_R` and `PORT_R`: window and port radii
- `ZC`: transducer axis height
- `XP`: pivot position
- the hub, recess and detent constants
- `B_*`: strap base

## Known limits / next steps

- **Not DFM-reviewed:** no draft angles, ribs or bosses for fasteners or heat stakes, and no ultrasonic-weld or adhesive joint design between the shell and plate. The gasket gland needs real sizing against a chosen cord.
- **Placeholder parts:** component envelopes are not real parts, and no wiring or flex is modelled. The Li-Po and transducer sizes must be confirmed with vendors.
- **Tight clearances:** the transducer flange (Ø14.4) clears the cavity by only ~0.2 mm near the nose, and the PCB width is limited to 16 mm by the tapering body.
- **Bench validation needed:** window size (beam width against nose size and drag) and range. 5 m of range is likely to need the TUSS4470 pre-driver mode with external FETs.
- **Repo README out of date:** it still describes the purchased wall beacon in HRS-03, HRS-09, SEC-05 and SEC-06; those sections need rewriting for pulse-echo.
