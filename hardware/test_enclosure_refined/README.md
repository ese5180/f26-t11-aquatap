# AquaTap test pod, refined

Reider's pod in [`../test_enclosure`](../test_enclosure) (`da86b38`), refined around a fixed **50 × 40 × 32 mm** electronics envelope that already includes the Adafruit #1407 inductive receiver. An intermediate version for a 60 × 50 × 40 mm board is the "Compact" column in the size table. It adds holders for the receiver coil and board and a 3 mm LED, centres the pivot, shrinks the strap base and gives it a 5 mm strap tunnel. It is shaped for the water: a tapered tail fairing, a nose that flows out of the body without a crease, and an elliptical strap base. **Every part is still printed, and there is no hardware or switch.** Operating and standby are to be set over Bluetooth. Reider's folder is unchanged.

![side](out/render_pod_side.png)

![dimensioned views](out/dimensioned_views.png)

## Size
| | Reider's pod (`da86b38`) | Compact (60 × 50 × 40) | Refined, blunt tail | **Refined, streamlined** |
|---|---|---|---|---|
| Pod, width × height | 63.2 × 53.2 mm | 57.0 × 48.0 mm | 47.0 × 40.0 mm | **47.0 × 40.0 mm** |
| Frontal area, pod only | about 3300 mm² | about 2715 mm² | about 1860 mm² | **about 1860 mm²** (−32 % vs compact, −44 % vs Reider's) |
| Tail end (wake) | full section | full section | full section (3 mm chamfer) | **1089 mm², 59 % of the section** |
| Length, tail to front plastic face | 94.8 mm | 85.8 mm | 80.8 mm | **91.8 mm** (the 14 mm tail fairing) |
| Length with the sensor | 113.0 mm | 104.0 mm | 99.0 mm | **110.0 mm** |
| Height off the head, with the strap base | 64.1 mm | 57.4 mm | 51.8 mm | **51.8 mm** |
| Strap base | 50 × 40 × 10.4 mm | 50 × 40 × 9.0 mm | 31 × 31 × 11.4 mm | **31 × 40 × 11.4 mm ellipse**, tunnel 22 × 5 mm clear |
| Printed plastic | about 164 g | about 105 g | about 69 g | **about 74 g**; floats with +87 g of lift before the sensor and electronics |

## Shape and hydrodynamics
- **Tail fairing (the main drag reduction).** A blunt back end leaves a wake as big as the pod. The tail now tapers over 14 mm to a 34 × 33 mm end, so the wake area drops to 59 % of the cross-section (a Kamm tail). It leaves the body tangentially, so the flow has no edge to trip on, and only reaches about 45° at the truncated end. The bottom stays nearly flat against the head (1 mm taper), so the dovetail slot still runs out of the tail.
- **Nose.** The nose now leaves the body tangentially at the cap joint, so there is no crease at the joint, and curves into the flat 34 × 34 mm sensor face (7 mm corners) at up to 45°.
- **Strap base.** It's an ellipse in plan, 31 mm across by 40 mm along the flow, instead of a 31 × 31 mm rounded square. It has a fillet toward the pod and a chamfer on the head side.
- **Unchanged:** the 47 × 40 mm cross-section, so the frontal area is the same. It's set by the electronics, the 3 mm walls and the coil recess. Larger corner radii would thin the corner walls or the charging skin below 1.2 mm.
- **Cost:** 11 mm of length. `TAIL_L` sets the fairing length. Shorter is possible, but the end then has to be blunter or steeper than about 45°, which no longer prints without support.
- No flow simulation was run. The drag gain is expected mainly from the smaller wake at the same frontal area.

## Chest-strap mount
This is a second base for wearing the pod on an elastic chest strap instead of the goggle strap. The pod and puck are the same, and the hub clicks into either base.

![chest mount](out/chest_mount_views.png)

- **Tilt:** a wedge under the base leans the pod **10° away from the chest**. When you swim face-down, the sonar looks slightly toward the pool floor, under your chin and arms.
  - With your chest about 0.3 m deep, the beam meets the floor 5.2 m ahead in a 1.2 m-deep pool and 9.8 m ahead in a 2 m pool. Both are beyond the 3 m outer alert zone.
  - It still hits the wall, about 53 cm deeper at 3 m.
  - More tilt brings the floor into range in shallow pools. `CHEST_TILT` sets the angle.
- **Base:** a 52 × 48 mm ellipse, about 26 g of PETG.
  - It has a 36 × 3.5 mm tunnel for elastic straps up to about 35 mm wide.
  - It's 10.2 mm thick at its tail end and 18.7 mm at its nose end.
  - It prints pod side down. The hub chamber (about 25 mm) and the strap tunnel (36 mm) are bridged.
- **Height off the chest:** 54 mm to the pod's outer face at the pivot, 46 mm at the tail end and 46 mm to the middle of the sensor face.
- **Caveats:**
  - In backstroke the same tilt points up toward the water surface, which also reflects.
  - Whether your arms still cross the beam has to be found in the pool. Swim a few counted lengths, then read the lap log over Bluetooth afterwards. Extra laps or buzzing mid-pool mean the sonar is seeing your arms.

![chest](out/render_chest.png)

## Layout
- **Electronics:** a 51 × 41 × 51 mm cavity holds the 50 × 40 × 32 envelope with 0.5 mm all round. The block slides in from the front through the 43 × 35 mm seal bore and rests against two stop pads at the start of the tail. Behind them, the hollow tail fairing is open to the cavity: room for wiring or a ballast weight.
- **Receiver coil** (Ø38.7 × 1.75 mm, from Adafruit's diagram for the set): it lies flat in a recess in the inside of the outer face, centred over the electronics, with **1.5 mm of wall** between it and the charging pad. Adafruit quotes about 500 mA with the coils 2–3 mm apart and 100–200 mA up to 7 mm. Six crush ribs grip it, and a notch toward the nose lets its leads out. A shallow Ø36 ring on the outside shows where to centre the charging pad. The coil now sits outside the 32 mm envelope, 0.25 mm above it.
- **Receiver board** (24.2 × 9.8 mm, 3 mm tall): it slides from the front into two card-guide rails directly under the coil, with its back toward the coil, until it hits a stop. The rails hang through the coil's hole, and a small bump in each groove holds the board.
- **3 mm LED:** it sits behind a corner of the nose face (12, 12 mm from the sensor axis), shining forward through a **0.8 mm skin**, so the outer wall stays unbroken. Its leads come out into the inner-nut chamber, and its wires follow the sensor cable back to the electronics. Print the nose cap in **natural (translucent) PETG** so the light shows.
- **Sensor:** the interface is unchanged: Ø19.6 bulkhead hole, 6.0 mm bulkhead, flat 33 × 33 mm washer seat, flat inner-nut seat. With the 40 × 32 cross-section, the plug's seal ring is only 28 mm tall, too small for the Ø28 inner nut. So the nut has its own chamber just in front of the plug, which is what makes the nose 11.5 mm long.
- **Seal and snaps:** as in the compact pod. A TPU lip gasket on the plug squeezes 1.0 mm against the bore, and four snap tabs on the dry side of the seal click into blind pockets.
- **Pivot:** the axis is at **45.9 mm, exactly half of the 91.8 mm housing**, and centred across. The puck's tongue is 22 mm (was 30), so its slot ends 7.3 mm before the seal bore. Clicks run every 10° from −40° to +40°, with a deeper click at 0° and a stop at 45°. The bayonet, detents and gate are unchanged.
- **Strap base:** a 31 × 40 × 11.4 mm ellipse, down from a 50 × 40 block. Across, it's as narrow as the bayonet and the detent arms allow (they reach r 13.45 mm). It has a **22 × 5 mm clear** strap tunnel.
- **Logo:** on the side, because the outer face is now the charging face.

## The electronics block
- Keep a **12.4 mm-wide, 3.35 mm-deep channel** free along the top centre of the block (the side toward the outer face), for the first 39.4 mm from its tail end. The receiver board and its rails sit there, and the block slides past them. In the confirmed layout this is where the coil and board were. The coil itself is now outside the envelope, so the rest of the block is untouched.
- Put the **sensor and LED connectors on the block's front face**. There is 11.5 mm between the sensor and the block. Leave about 20 mm of service loop so the cap can come out before you unplug.
- There's no switch. Operating and standby have to come from the firmware over BLE. The swim profile's Control characteristic in firmware 7.3.0 doesn't have that command yet.

## Checks
`verify.py` builds every part and writes [`out/verification.md`](out/verification.md). All checks pass:

| Check | Result |
|---|---|
| Parts and meshes | 7 valid single solids (with the chest base); all 7 STLs watertight |
| Electronics fit | block in the cavity: no clash, 0.29 mm at its sharp corners, 0.5 mm on every face. It slides in through the bore past the coil and rails with no clash. The body enters the envelope only in the receiver channel |
| Receiver | coil: only the crush ribs touch it, 0.25 mm above the envelope, 1.5 mm skin. Board: in its rails (only the friction bumps), 0.3 mm under the coil, slides in from the front |
| LED | no clash; 0.8 mm skin in front; 1.4 mm clear of the washer; ≥ 1.1 mm from a worst-case inner nut |
| Sensor geometry | Ø19.6 hole (0.35 mm round the thread), 6.00 mm bulkhead measured, flange, washer, nut and cable clear. The nut chamber gives 1.75 mm round the nut |
| Installation access | block through the bore; board along its rails; cap free after 15.8 mm of travel; inner nut through the plug ring when tilted 30° |
| Pivot and cap | pivot at mid-length. The cap's opening path (0–20 mm) never touches the base, puck or strap from −45° to +45° (105 cases). The base ends 14.4 mm behind the joint, so you can grip the cap |
| Pivot movement | no clash at any click; the nub rides the hub between clicks; the pod clears the base by 0.4 mm over ±45° |
| Strap | a 20 × 2 mm strap has 1.0 mm each side and 1.5 mm above and below. A 4.8 mm strap still passes |
| Seal and snaps | lip squeezes 1.0 mm on the straight bore; plug wall ≥ 1.2 mm round the groove; snap tabs about 1.1 % strain |
| Walls | ≥ 1.5 mm everywhere except the charging skin (1.5, and 1.2 under the target ring) |
| Printing | nose cap prints nose-down (steepest 47°); body prints tail-down, tail fairing ≤ 46°, only short bridges |
| Shape | nose leaves the body at 5° at the cap joint (no crease), tail at 7° where it starts; neither is steeper than 46° anywhere. Tail end is 59 % of the cross-section; L/D 1.89 |
| Chest mount | tilt measured at 9.99°. The same puck clicks at every detent with no clash. The pod clears the base by 0.4 mm over ±45°, and a 35 × 2 mm strap has 0.5 mm clearance. The cap opens with no clash and 10.3 mm of it stays clear of the base to grip. The chest base prints pod side down (steepest 45° apart from two bridges) |

**Not tested:** nothing has been printed and no flow simulation was run. The real fits and snap feel, the seal at depth, charging through 1.5 mm of PETG, how well the LED shows through the nose skin, the drag in the water, and buoyancy with the electronics in are all still open.

## Parts
| Part | Material | STL (print-oriented) |
|---|---|---|
| Body | PETG | `out/AquaTap_Pod_Body.stl` (tail down) |
| Nose cap | PETG, **natural** | `out/AquaTap_Pod_NoseCap.stl` (nose down) |
| Plug gasket | TPU 95A | `out/AquaTap_PlugGasket_TPU.stl` (lip up) |
| Sensor washer | TPU 95A | `out/AquaTap_SensorWasher_TPU.stl` (bead up) |
| Pivot puck | PETG | `out/AquaTap_Pivot_Puck.stl` (tongue down) |
| Strap base (goggle strap) | PETG | `out/AquaTap_Pivot_StrapBase.stl` (head side down) |
| Chest-strap base (alternative) | PETG | `out/AquaTap_Pivot_ChestBase.stl` (pod side down) |

The STEP files are in the installed position. `AquaTap_TestPod_assembly.step` is the full fit-check assembly: printed parts, sensor, coil, board, LED and the electronics envelope. `AquaTap_TestPod_chest_assembly.step` is the same with the chest-strap base. The `Purchased_*.step` and `Electronics_envelope_50x40x32.step` files are the reference bodies on their own.

## Printing
- **PETG settings:** 100 % infill (or 6+ walls and 5+ top/bottom layers), about 245–250 °C, 30–50 % fan.
- **Body:** print it tail-down with no supports. The tail fairing flares out from the bed at about 45° or less, inside and out. The coil recess, its lead notch and the end of the dovetail slot bridge 1.5–2.5 mm across the top. The rails, their stop and the block stops have 45° undersides.
- **Nose cap:** print it nose-down with no supports, in natural PETG. The LED window is the first 0.8 mm of the print.
- **Puck:** print it tongue-down. **Strap base:** print it head-side down; the tunnel roof bridges 22 mm.
- **TPU:** use 100 % concentric infill so no line crosses the seal.

## Assembly
1. **Receiver:** press the coil into its recess with its leads in the notch toward the nose. Slide the board into the rails from the front, back toward the coil, until it stops. Add a dab of silicone if either rattles.
2. **LED:** push it into its pocket from inside the cap until the dome touches the window. Its leads go into the nut chamber; bend them at least 2 mm below the base and sleeve the joints in heat-shrink.
3. **Sensor:** pass the cable through the TPU washer (bead toward the cap) and the bulkhead hole. Tilt the inner nut through the plug ring and start it on the thread with the sensor pulled about 6 mm forward. Then screw the sensor in from the front by its knurled flange while holding the nut, until the washer is squeezed.
4. **Electronics:** slide the block in until it rests on the two stop pads, and plug the sensor and LED into its front face.
5. **Gasket and cap:** seat the gasket in the plug groove, lip toward the nose. Press the cap in until all four tabs click and the shoulder meets the rim. **When you pull it off again, hold the body, not the strap**: pulling forward is the direction that slides the pod off its puck.
6. **Pivot:** as before. Thread the strap through the base (arrow to the nose), drop the hub in with the pod at 90° and turn back, then slide the pod onto the tongue from the tail end.

## Source
- `aquatap_test_enclosure.py` is the parametric CadQuery model. Every dimension above is a parameter at the top: envelope, walls, coil, board, LED, nose, pivot and base. Run `python aquatap_test_enclosure.py logo.svg` to put the real logo on.
- `verify.py` runs the checks, `drawing.py` makes the dimensioned views, and `render.py` and `section.py` regenerate the images. They need `cadquery`, `opencv-python-headless`, `pyvista`, `trimesh`, `scipy`, `shapely` and `matplotlib`.
- **Assumed, please confirm:** the receiver coil's 29.9 mm inner diameter (Adafruit dimensions it on the transmitter coil), the board's 1.6 mm PCB thickness, and components kept 0.8 mm in from the board's long edges (the rail lips run under them).

![receiver](out/render_receiver.png)
