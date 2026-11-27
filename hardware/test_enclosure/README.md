# AquaTap underwater test pod

A streamlined, sealed pod for pool-testing the AquaTap electronics on a goggle strap, with the SEN0599 / DYP-L08 underwater ultrasonic sensor looking out of the nose. **Every part is printed, and there is no hardware.**

![section](out/pod_section.png)

| Part | Material | STL (already print-oriented) |
|---|---|---|
| Body | PETG | `out/AquaTap_Pod_Body.stl` (tail down) |
| Nose cap | PETG | `out/AquaTap_Pod_NoseCap.stl` (nose down) |
| Neck gasket | TPU 95A | `out/AquaTap_NeckGasket_TPU.stl` (lip up) |
| Sensor washer | TPU 95A | `out/AquaTap_SensorWasher_TPU.stl` (bead up) |

The STEP files are in the installed position. `AquaTap_TestPod_assembly.step` is the fit-check assembly with a dummy sensor.

| | |
|---|---|
| Outside | 104 mm long (+18 mm sensor) × 68 mm wide × 59 mm off the head |
| Interior | about 200 mL: a 56 × 44 mm section, 68 mm straight run, plus the tapered tail and nose |
| Access | full 56 × 44 mm opening at the front when the cap is off |
| Buoyancy | about +120 g of lift in PETG before electronics |

## Layout
- **Axis:** the long axis is the swim direction. The sensor looks forward out of the nose, the head side has the strap channel, and the outer side carries the logo.
- **Body:** tapered boat-tail, a straight section flush with the cap, and a neck at the front that the cap snaps over.
- **Nose cap:**
  - It carries the sensor, and both sensor nuts are reachable inside the shallow cap.
  - It sits at the front, so swimming and water pressure push it closed.
  - Seal and snaps: a TPU lip gasket on the neck seals radially against the cap skirt (1.0 mm interference). Four snap tabs click into pockets in the neck (0.8 mm flex, about 20 MPa peak).
- **Strap:** a 22 × 3.2 mm channel through the head-side wall, crosswise to the swim direction. It takes goggle straps up to about 20 mm wide.

## Wearing
Thread the strap through the channel. Worn on the side strap, the nose should point toward the crown of the head, which is the swim direction (toward the wall). If a narrow strap lets it slide, wrap tape around the strap at each side of the pod.

## Printing
- **PETG settings:** 100% infill (or 6+ walls and 5+ top/bottom layers), about 245–250 °C, 30–50% fan, extrusion multiplier about 103%.
- **Body:** print it tail-down with no supports. The tapers are 45° or steeper, the groove and pockets have 45° flanks, and the strap-channel roof is a 3.2 mm bridge. It's 84 mm tall, so use a brim.
- **Nose cap:** print it nose-down with no supports.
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
- **Ballast:** for tests off the head, add 150–200 g of steel washers or sinkers inside, or loop a dive weight through the strap channel.
- **Leak test:** close it with a folded paper towel inside and hold it about 1 m deep for 15 minutes.

## Source
- `aquatap_test_enclosure.py` is the parametric CadQuery model; the cavity, lengths, strap and seal are all parameters at the top. Run `python3 aquatap_test_enclosure.py logo.svg` (or `.png`) to put the real logo on.
- `render.py` and `section.py` regenerate the images.
