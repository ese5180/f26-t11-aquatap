# AquaTap underwater test pod

A streamlined, sealed pod for pool-testing the AquaTap electronics on a goggle strap, with the SEN0599 / DYP-L08 underwater ultrasonic sensor looking out of the nose. Like Concept A2, it mounts on a pivot that sets the aim from −40° to +40° in 10° clicks. **Every part is printed, and there is no hardware.**

![section](out/pod_section.png)

| Part | Material | STL (already print-oriented) |
|---|---|---|
| Body | PETG | `out/AquaTap_Pod_Body.stl` (tail down) |
| Nose cap | PETG | `out/AquaTap_Pod_NoseCap.stl` (nose down) |
| Neck gasket | TPU 95A | `out/AquaTap_NeckGasket_TPU.stl` (lip up) |
| Sensor washer | TPU 95A | `out/AquaTap_SensorWasher_TPU.stl` (bead up) |
| Pivot puck | PETG | `out/AquaTap_Pivot_Puck.stl` (tongue down) |
| Strap base | PETG | `out/AquaTap_Pivot_StrapBase.stl` (head side down) |

The STEP files are in the installed position. `AquaTap_TestPod_assembly.step` is the fit-check assembly with a dummy sensor.

| | |
|---|---|
| Outside | 95 mm long (+18 mm sensor) × 63 mm wide × 53 mm; 64 mm off the head including the strap base |
| Interior | sized around a **60 × 50 × 40 mm electronics keep-out** (60 along the pod, 50 across the strap, 40 off the head). The cavity is 51 × 41 mm with tight 1 mm inner corners and a 61 mm straight run, giving 0.5 mm clearance on the flats and about 0.25 mm at a sharp box's corners. Another 10 mm in the nose lets the sensor cable bend and plug in. About 166 mL in total. |
| Access | the full 51 × 41 mm cross-section is open at the front when the cap is off |
| Pivot | ±40° in 10° clicks (deeper click at 0°), hard stop at −45°, firm gate at +45°, axis normal to the head |
| Mass / buoyancy | about 164 g printed; about +90 g of lift before electronics |

## Layout
- **Axis:** the long axis is the swim direction. The sensor looks forward out of the nose, the head side carries the pivot and strap base, and the outer side carries the logo.
- **Body:** tapered boat-tail, a straight section flush with the cap, and a neck at the front that the cap snaps over.
- **Nose cap:**
  - It carries the sensor, and both sensor nuts are reachable inside the shallow cap.
  - It sits at the front, so swimming and water pressure push it closed.
  - Seal and snaps: a TPU lip gasket on the neck seals radially against the cap skirt (1.0 mm interference). Four snap tabs click into pockets in the neck (0.8 mm flex, about 20 MPa peak).
- **Pivot:** two parts, both printed flat with no supports.
  - **Puck:** its dovetail tongue slides into a slot in the pod's head side from the tail end. The slot narrows 0.5 mm over its last 12 mm, so the tongue wedge-locks, and forward drag only pushes it in further.
  - **Strap base:** carries the goggle-strap tunnel (22 × 3.2 mm, straps up to about 20 mm wide) under a bayonet socket.
  - **How it turns:** the puck's hub has two lugs that go in through entry notches with the pod turned to +90°. Turning back toward 0° locks the lugs under a 45° ledge.
  - **Detents:** two flexure arms in the base click into notches on the hub every 10° from −40° to +40°, with a deeper notch at 0°.
  - **Limits:** a hard wall stops it at −45°. Past +45° a ridge makes it noticeably stiffer, and from there it only turns on to +90°, the entry position, which is the only angle where the pod can come off.

## Wearing and setting the angle
1. Thread the goggle strap through the base tunnel. The arrow on the base points toward the nose.
2. With the pod turned 90°, drop the puck's hub into the base and turn the pod back. It locks and clicks into place.
3. Slide the pod's slot onto the puck tongue from the tail end until it wedges tight.
4. Set the aim by feel: 0° is the deeper click, and each further click is 10°. Worn on the side strap, 0° points the nose at the crown of the head, which is the swim direction (toward the wall).

To take it off, turn the pod past the firm gate to 90° and lift it off.

![pivot range](out/render_pivot_range.png)

## Printing
- **PETG settings:** 100% infill (or 6+ walls and 5+ top/bottom layers), about 245–250 °C, 30–50% fan, extrusion multiplier about 103%.
- **Body:** print it tail-down with no supports. The tapers are 45° or steeper, the groove and pockets have 45° flanks, and the end of the dovetail slot is a 3.5 mm bridge. It's 69 mm tall, so use a brim.
- **Nose cap:** print it nose-down with no supports.
- **Puck:** print it tongue-down. **Strap base:** print it head-side down; the tunnel roof is a 22 mm bridge.
- **TPU:**
  - Use 100% **concentric** infill and top/bottom, so no extrusion line crosses the seal.
  - Print walls at about 20–30 mm/s with an extrusion multiplier around 105%, and don't run it at HF speeds.

## Assembly
1. **Sensor into the cap:**
   - Thread the outer nut on from the cable end to the nose shoulder, then slide the TPU washer on behind it with the bead toward the cap.
   - Feed the cable and thread through the nose hole from outside.
   - Spin the inner nut on from inside the cap and tighten until the washer is visibly squeezed.
2. **Gasket:** stretch the neck gasket over the neck and seat it in the groove, lip pointing back (away from the opening).
3. **Electronics:** slide them into the body and coil the sensor cable in.
4. **Cap:** press it straight on until all four tabs click. To open, pull it straight off.

## Before it goes in the pool
- **Ballast:** for tests off the head, loop a dive weight (about 150 g) through the strap tunnel. The cavity is now sized to the electronics, so there's little room for ballast inside.
- **Leak test:** close it with a folded paper towel inside and hold it about 1 m deep for 15 minutes.

## Source
- `aquatap_test_enclosure.py` is the parametric CadQuery model; the keep-out box (`KEEP_X/Y/Z`, `KEEP_CLR`), cable gap, seal, pivot, detents and strap are all parameters at the top, and the shell resizes around them. Run `python3 aquatap_test_enclosure.py logo.svg` (or `.png`) to put the real logo on.
- `render.py` and `section.py` regenerate the images.
