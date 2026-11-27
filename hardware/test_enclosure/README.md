# AquaTap underwater test enclosure (snap-on, no screws)

A sealed box for pool-testing the AquaTap electronics, with the SEN0599 / DYP-L08 underwater ultrasonic sensor mounted through one wall. **Every part is printed, and there is no hardware.** The cap pushes on and clicks shut.

| Part | Material | STL (already print-oriented) |
|---|---|---|
| Box | PETG or ASA | `out/AquaTap_TestBox.stl` |
| Cap (debossed logo) | PETG or ASA | `out/AquaTap_TestCap.stl` (top face down) |
| Neck gasket | TPU | `out/AquaTap_NeckGasket_TPU.stl` (lip up) |
| Sensor washer | TPU | `out/AquaTap_SensorWasher_TPU.stl` (bead up) |

The STEP files are in the installed position. `AquaTap_TestEnclosure_assembly.step` is the fit-check assembly with a dummy sensor.

## How it seals
- **Radial lip seal:** the TPU gasket sits in a groove around the top of the box walls (the "neck"). Its lip overlaps the inside of the cap skirt by 1.0 mm. The squeeze comes from geometry, not clamp force, so the snaps only have to keep the cap on. Water pressure pushes the lip harder onto the skirt and pushes the cap closed.
- **Snap tabs:** there are four, one per side. A bump on each tab rides down the wall and clicks into a 1 mm pocket. The tabs flex 0.8 mm going on, about 20 MPa peak stress in PETG, under half of yield.
- **Seal path:** the slits that free the tabs stop below the seal, so the lip always seals against solid skirt.

| | |
|---|---|
| Internal cavity | 60 × 60 × 60 mm, fully open (about 215 mL) |
| Outside | 68 mm box, 72 mm cap, 73 mm tall overall |
| Strap mount | 22 × 3.2 mm channel through the base, for goggle straps up to about 20 mm wide |
| Buoyancy | about +135 g of lift in PETG before electronics |

## Goggle strap
Thread the goggle strap straight through the channel in the base. The base goes against the head, the cap faces out (so it opens while worn), and the strap runs perpendicular to the sensor.

Worn on the side strap, rotate the box along the strap until the sensor points toward the crown of the head. That's the swimming direction, toward the wall.

The silicone strap's friction holds the box in place. If your strap is narrower than about 15 mm and the box slides, wrap a turn of tape around the strap at each side of the box.

## Printing

### Box and cap (PETG or ASA)
- Use 100% infill, or 6+ walls with 5+ top and bottom layers. Raise the extrusion multiplier about 3%.
- **Box:** print it opening-up with no supports. The groove and pockets have 45° top faces, and the strap channel's roof is a 22 mm bridge.
- **Cap:** print it top-face-down, as exported. The skirt, slits and bumps need no supports.
- **Optional two-tone logo:** pause at 0.6 mm and swap filament. The recessed logo then shows in the second color.

### Gaskets (TPU, 95A or 85A)
- Print them as exported, lip/bead up, with 100% **concentric** infill and top/bottom. That way every extrusion line runs around the loop and none crosses from wet side to dry side.
- **Settings:** 0.2 mm layers, about 20 mm/s, extrusion multiplier about 105%.

## Assembly
1. **Sensor:** push the TPU washer over the M19 thread with the bead facing the box. Thread the outer nut to the nose shoulder, pass the sensor through from outside, and spin the inner nut on from inside. Tighten until the washer is visibly squeezed.
2. **Neck gasket:** stretch it over the top of the box (about 4% stretch) and seat it in the groove, lip pointing **down**. Wipe on a little silicone grease if you have it.
3. **Cap:** line it up square and press straight down until all four tabs click and the cap sits on the neck top.
4. **To open:** pull the cap straight up. The tabs ramp out of their pockets, and the 2 mm cap overhang is your finger grip.

## Before it goes in the pool
- **Ballast:** for tests off the head, add 150–200 g of steel washers or sinkers inside, or loop a dive weight through the strap channel.
- **Leak test:** close it with a folded paper towel inside and hold it about 1 m deep for 15 minutes. If it weeps, check the gasket first: a gap between extrusion lines, or a non-concentric layer, is the usual culprit.

## Source
- `aquatap_test_enclosure.py` is the parametric CadQuery model. Run `python3 aquatap_test_enclosure.py logo.svg` (or `.png`) to put the real logo on the cap.
- `render.py` and `section.py` regenerate the preview images.
