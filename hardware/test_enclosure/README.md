# AquaTap underwater test pod

A streamlined, sealed pod for pool-testing the AquaTap electronics on a goggle strap, with the SEN0599 / DYP-L08 underwater ultrasonic sensor looking out of the nose. Like Concept A2, it mounts on a pivot that sets the aim from −40° to +40° in 10° clicks. **Every part is printed, and there is no hardware.**

![section](out/pod_section.png)

## Two sensor variants (same pod, swappable nose caps)
The body, neck gasket, pivot puck and strap base are shared. They're sized around the electronics keep-out, not the sensor. Only the nose cap and its seal change:

| | **A: SEN0599 / DYP-L08** (`out/`) | **B: DFRobot SEN0311 / A02YYUW** (`out_sen0311/`) |
|---|---|---|
| Sensor | Underwater sonar module, UART | Waterproof (IP67) ultrasonic module, 63.6 × 29.6 × 12.5 mm, two transducers 34 mm apart, cable out of one long side; 3.3–5 V, UART 9600, 3–450 cm in air, 60° beam |
| Mounting | M19 bulkhead through a 6 mm nose wall, two nuts | Snaps into a cradle on the nose face (four flexing tabs with 0.9 mm lips over the face edge, corner walls locate it, the ears sit in end gaps) |
| Seal | TPU washer under the outer nut | The sensor seals itself. Its cable bends over the nose edge into a flush groove in the outer face, then enters through a TPU grommet (8.2 OD × 3.2 ID × 8 mm) in a 45° bore: 0.25 mm squeeze on the cable, 0.2 mm in the bore |
| Pod length | 95 mm + 18 mm sensor | 95 mm + 16.5 mm sensor; the nose face is 68 mm wide (84.6 mm over the sensor's ears) |
| Parts unique to it | `AquaTap_Pod_NoseCap`, `AquaTap_SensorWasher_TPU` | `AquaTap_Pod_NoseCap_SEN0311`, `AquaTap_CableGrommet_TPU` |

Build either with `python3 aquatap_test_enclosure.py --sensor sen0599|sen0311`; `render.py` and `section.py` follow `AQUATAP_SENSOR=sen0311`.

**About variant B:**
- **It's an air sensor.** The A02YYUW is built for tanks and bins in air. IP67 means it survives 1 m for 30 minutes, not that it ranges underwater. Its transducers are matched to air, and its firmware assumes sound at about 343 m/s. In water (about 1480 m/s), any reading it gives will be about 4.3× too short, if it echoes at all. Bench-test it in a tub before the pool.
- **Firmware:** it's a different protocol from the SEN0599. It sends a 4-byte frame (`0xFF`, distance high, distance low, checksum) in mm at 9600 baud.
- **Cable diameter:** the 3.7 mm cable size was scaled off DFRobot's drawing. Measure your cable and rebuild with `--cable-d <mm>`, which resizes the grommet and groove.

![variant B nose](out_sen0311/render_pod_front.png)

![variant B section](out_sen0311/pod_section.png)

| Part | Material | STL (already print-oriented) |
|---|---|---|
| Body | PETG | `out/AquaTap_Pod_Body.stl` (tail down) |
| Nose cap | PETG | `out/AquaTap_Pod_NoseCap.stl` (nose down) |
| Neck gasket | TPU 95A | `out/AquaTap_NeckGasket_TPU.stl` (lip up) |
| Sensor washer (variant A) | TPU 95A | `out/AquaTap_SensorWasher_TPU.stl` (bead up) |
| Nose cap (variant B) | PETG | `out_sen0311/AquaTap_Pod_NoseCap_SEN0311.stl` (**face up**, skirt on the bed) |
| Cable grommet (variant B) | TPU 95A | `out_sen0311/AquaTap_CableGrommet_TPU.stl` (end on the bed) |
| Pivot puck | PETG | `out/AquaTap_Pivot_Puck.stl` (tongue down) |
| Strap base | PETG | `out/AquaTap_Pivot_StrapBase.stl` (head side down) |

The STEP files are in the installed position. `AquaTap_TestPod_assembly.step` is the fit-check assembly with a dummy sensor.

| | |
|---|---|
| Outside | 95 mm long (+18 mm sensor) × 63 mm wide × 53 mm; 64 mm off the head including the strap base |
| Interior | sized around a **60 × 50 × 40 mm electronics keep-out** (60 along the pod, 50 across the strap, 40 off the head). The cavity is 51 × 41 mm with tight 1 mm inner corners and a 61 mm straight run, giving 0.5 mm clearance on the flats and about 0.25 mm at a sharp box's corners. Another 10 mm in the nose lets the sensor cable bend and plug in. About 166 mL in total. |
| Access | the full 51 × 41 mm cross-section is open at the front when the cap is off |
| Pivot | ±40° in 10° clicks (deeper click at 0°), hard stop at −45°, firm gate at +45°, axis normal to the head |
| Mass / buoyancy | about 164 g printed; about +90 g of lift before electronics. Variant B's solid nose adds about 45 g and also displaces more: about +75 g of lift before the sensor and electronics. |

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
- **Nose cap, variant B:** print it face up, skirt rim on the bed, with no supports. The nose hollow is a 45° pyramid, so it closes without a bridge (the last 13 × 3 mm is). The grommet bore is at 45°, and the cradle lips are 0.9 mm overhangs. The nose is mostly solid, so 4 walls and 25% infill are enough outside the skirt. At 100% infill it's about 97 g.
- **Puck:** print it tongue-down. **Strap base:** print it head-side down; the tunnel roof is a 22 mm bridge.
- **TPU:**
  - Use 100% **concentric** infill and top/bottom, so no extrusion line crosses the seal.
  - Print walls at about 20–30 mm/s with an extrusion multiplier around 105%, and don't run it at HF speeds.

## Assembly
**Variant B (SEN0311):** do this instead of step 1 below:
1. Release the four crimp pins from the white PH2.0 plug: lift each latch with a needle and pull the wire out. Note the colour order.
2. Slide the grommet onto the cable, with soapy water if needed.
3. Feed the cable end into the 45° bore at the bottom of the groove until it comes out inside the nose. Then pull it through and out of the skirt.
4. Press the grommet into the bore until it bottoms on the shoulder. Lay the cable in the groove and over the nose edge.
5. Push the sensor into the cradle, transducers out and cable side toward the groove, until all four tabs click over its face. To remove it, spread the tabs.
6. Re-pin the plug inside. The 300 mm cable leaves a lot of slack, so coil it or shorten and re-crimp it.

**Both variants** (step 1 is variant A only):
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
