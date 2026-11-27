# AquaTap swim profile: sonar wall alerts, graded haptics, lap log

This profile does what pitch-deck slides 9 and 11 describe. A SEN0599 / DYP-L08 underwater
sonar measures the distance to the wall, and the pod buzzes faster as the wall gets closer.
Alerts are computed on the wearable because radio does not get through water. Laps are
counted at each wall turn, and the phone reads them over BLE after the swim.

| Stage | Situation | Cue (default distance) |
| --- | --- | --- |
| 1 | Normal swim | None (wall farther than 3.0 m, or no echo) |
| 2 | Wall in range | Slow pulse: 150 ms every 1 s at 60 % (≤ 3.0 m) |
| 3 | Getting close | Faster pulse: 150 ms every 350 ms at 80 % (≤ 2.0 m) |
| 4 | Turn now | Continuous buzz at 100 %, capped at 3 s (≤ 1.2 m) |
| – | Sensor silent | Two short ticks every 2 s (SEC-06: never silent) |
| – | Every 10 laps | Three long pulses |

The distances are starting points, not validated pool values. You can change them over
BLE without rebuilding.

## Wiring

XIAO nRF52840 Sense pins: D4 = P0.04, D5 = P0.05, D6 = P1.11, D7 = P1.12. The battery pads
BAT+ and BAT− are on the underside of the board.

| From | To | Notes |
| --- | --- | --- |
| LiPo red (+) | XIAO **BAT+** pad | Adafruit #1317, 150 mAh. The XIAO's charger charges it from USB-C or the 5V pin |
| LiPo black (−) | XIAO **BAT−** pad | |
| XIAO BAT+ | 5 V boost **VIN** | **Not in the BOM.** The sensor needs 5–24 V. Any small 5 V boost works, for example Adafruit MiniBoost #4654 or Pololu U1V10F5 |
| XIAO GND | boost GND | |
| boost **5 V out** | sensor **red** (VCC) and level shifter **HV** | Bench test on USB with no battery: you can take 5 V from the XIAO 5V pin instead. That pin is dead on battery |
| GND | sensor **black** (GND) | |
| sensor **white** (TX, sensor output) | shifter HV1 → LV1 → XIAO **D7** (RX) | |
| sensor **yellow** (RX, trigger input) | shifter HV2 ← LV2 ← XIAO **D6** (TX) | |
| XIAO 3V3 | level shifter **LV** | 4-channel BSS138 shifter, for example Adafruit #757 (**not in the BOM**) |
| XIAO 3V3 | DRV2605L **VIN** | Adafruit #2305. Use 3.3 V, not 5 V: the breakout pulls SDA/SCL up to VIN |
| GND | DRV2605L **GND** | |
| XIAO **D4** (SDA) | DRV2605L **SDA** | |
| XIAO **D5** (SCL) | DRV2605L **SCL** | |
| DRV2605L motor **+ / −** | vibration disc red / blue | Adafruit #1201 (ERM). Polarity only changes the spin direction |
| DRV2605L IN/TRIG | not connected | The firmware drives the chip over I2C |
| inductive receiver **+** | XIAO **5V** pin | Adafruit #1407 set. It charges the LiPo through the XIAO's charger |
| inductive receiver **−** | GND | |
| 9 V adapter (#63) | barrel-jack terminal (#368) → transmitter +/− | Stays at the charging dock |

Connect all grounds together.

**Check the sensor's logic level first.** DFRobot does not document it, and the DYP
datasheet says TX swings to VCC (5 V). The nRF52840 is not 5 V tolerant. Power the sensor
at 5 V and measure the white wire against GND while nothing else is connected to it. If it
idles at 3.3 V or less, you can wire white and yellow straight to D7 and D6. If it idles at
about 5 V, use the level shifter.

**Don't feed the 5V pin from USB-C and the inductive receiver at the same time.** Both
drive the same VBUS net. If the pod might be on USB while sitting on the charger, put a
Schottky diode (for example 1N5817) in series with the receiver's + wire.

## Build and flash

FOTA layout (boards that already run the MCUboot image), using the board's signing key:

```powershell
./aquatap_ble/fota/build.ps1 -Swim
```

`-Swim` now includes six-axis onboard IMU acquisition. Do not add `-Imu` or `-LowPower`:
those select the separate Saleae checkoff profile, which owns UART0 and D0-D3.
The swim IMU uses the internal I2C bus and USB logs. Install `02-aquatap-<ver>-signed.uf2` over USB, or send
`aquatap-<ver>.signed.bin` through nRF Connect Device Manager.

For a quick bench build without MCUboot, run this from an activated NCS v3.4.0 shell:

```powershell
west build -b xiao_ble/nrf52840/sense -d build/swim-plain aquatap_ble -- -DEXTRA_CONF_FILE=swim/swim.conf -DEXTRA_DTC_OVERLAY_FILE=swim/swim.overlay
```

Copy `build/swim-plain/aquatap_ble/zephyr/zephyr.uf2` to the XIAO drive (double-tap reset to get
the drive). This takes the board off the FOTA layout. To go back, reinstall
`00-aquatap-<ver>-usb-install.uf2`.

## Bench check

The logs go to the USB serial port. Once a second the firmware prints a line like:

```text
SWIM dist=65535 stage=clear motor=0% laps=0 | sonar frames=212/215 rx=848B last=ff0000ff baud=115200 csum=0 | haptic ok
```

How to read the sonar part of the line:

- `frames=0` with `rx=0B`: the sensor sends nothing. Check its 5 V supply, the yellow wire to D6, and that white and yellow aren't swapped.
- `rx` climbing but `frames=0`: bytes arrive but don't form frames, which means a wrong baud rate or logic level.
- Until the first frame arrives, the firmware alternates between 115200 and 9600 baud every 2 s, the documented SEN0599 rate and the rate other DYP UART sensors use.

When the motor driver isn't found, `haptic` lists every address that answers on D4/D5.

1. **In air:** at power-up you feel one double tick (no sensor frames yet), then nothing. In
   air the sensor answers 0 ("no echo"), so the stage is `clear` and `dist=65535`.
   - `frames` should climb with `triggers` (about 20 a second).
   - If `frames` stays at 0, the double tick repeats every 2 s and the log shows
     `stage=fault`. Check the 5 V supply, then check whether white and yellow are swapped.
2. **Motor without water:** pair with the nRF Connect app and write `02 03` to the
   Control characteristic for 3 s of turn buzz. `02 01` plays the slow pulse,
   `02 02` the fast pulse and `02 04` the fault pattern. The blue LED mirrors the motor.
   - If the log says `no DRV2605 on the D4/D5 I2C bus`, check VIN, SDA and SCL.
   - In that case the self-test also reports `swim`, and a FOTA trial image will not
     confirm itself.
3. **In water:** the sensor only ranges under water. Use a bucket or tub at least 30 cm
   deep, and set bucket-sized zones (600 / 400 / 200 mm, 50 mm hysteresis) by writing
   `04 58 02 90 01 C8 00 32 00` to Control. Move a flat plate toward the sensor: you
   should feel slow pulses, then fast pulses, then a continuous buzz. Restore the pool
   values with `04 B8 0B D0 07 B0 04 96 00` (3000 / 2000 / 1200 / 150 mm).

## BLE swim service

Every characteristic needs a paired (encrypted) link. All values are little endian.

| Characteristic | UUID | Access | Content |
| --- | --- | --- | --- |
| Service | `41717561-5461-7000-8000-000000000001` | | |
| Status | `…0002` | read, notify | `u8 format=1, u8 stage, u8 flags, u8 motor %, u16 distance mm (0xFFFF = unknown: no echo with flag bit 0 set, or no sensor data in stage 4), u16 laps (saturates at 65535), u32 session ms` |
| Laps | `…0003` | read | `u8 format=1, u8 n, u16 first, u16 logged`, then `n` × `u32 wall time ms, u16 turn ms` (up to 80 per page) |
| Control | `…0004` | write | `01` new session · `02 <stage>` test cue · `03 <u16 first>` select lap page · `04 <u16 range, close, turn, hysteresis>` set zones (saved in flash) |
| Zones | `…0005` | read | `u16 range, close, turn, hysteresis` (mm) |
| Motion | `…0006` | read | 42 bytes: `u8 format=1, u8 flags (ready, valid, prototype), u16 cycles/min ×10, u32 samples, u32 errors, u32 stroke candidates, u32 turn candidates, u32 sample age ms (0xFFFFFFFF = none), i16 accel mg ×3, i32 gyro mdps ×3` |

All layouts live in `src/swim_packets.c` (format version 1). `python tools/test_dashboard_contract.py`
checks them byte for byte against the browser dashboard's `protocol.mjs`; change both ends
together and bump the format version if a layout ever changes.

Stage: 0 clear, 1 range, 2 close, 3 turn, 4 sensor fault. Flags: bit 0 sensor OK, bit 1 haptic
OK, bit 2 lap log full (200 entries; laps keep counting), bit 3 test cue playing,
bit 4 the latest six-axis IMU sample is valid and no older than 100 ms.

A lap is a TURN stage followed by 1 s of clear lane: the swimmer turned and the sonar
now faces open water. Each lap logs when the turn cue started, measured from the start of
the session, and how long the swimmer took to leave the wall. Split times are the
differences between consecutive wall times, so the phone can compute pace. The first
length runs from the session start (boot or `01`) to the first wall.

## Code

| File | Role |
| --- | --- |
| `src/swim_policy.c` | Hardware-independent logic: frame parser, median filter, stages with hysteresis, cue patterns, lap log. Tested natively with `python tools/test_swim.py` |
| `src/sonar.c` | UART0 driver: sends a `0x55` trigger every 50 ms and parses `FF H L SUM` replies in the RX interrupt |
| `src/haptic.c` | DRV2605L: ERM open loop, real-time playback, standby while off |
| `src/swim.c` | 25 ms swim thread: sonar → stage → laps → motor and LED. Supervised by the watchdog (checkpoint `swim`) |
| `src/swim_gatt.c` | BLE swim service |
| `src/swim_packets.c` | Wire format of the swim service (Zephyr-independent; `tools/test_swim_packets.py`) |
| `src/swim_telemetry.c`, `src/fleet_swim.c` | Memfault product metrics for the fleet build (`tools/test_swim_telemetry.py`, `docs/mvp/TELEMETRY.md`) |

## Six-axis IMU (7.2.0)

No extra IMU wiring is needed on the original XIAO nRF52840 Sense. The onboard
LSM6DS3TR-C is on I2C0 at 0x6a, separate from the DRV2605L on the D4/D5 I2C1 bus.
The normal XIAO without Sense has no onboard IMU.

Both sensor output rates are 104 Hz; software acquires every 20 ms (50 Hz),
with +/-4 g acceleration and +/-500 degrees/s gyro ranges. Startup reads back
WHO_AM_I (0x6a), CTRL1_XL (0x48) and CTRL2_G (0x44), then checks a real sample.
Acquisition runs in its own lower-priority thread, leaving sonar timing and
wall-alert decisions independent of the motion metrics. No power-saving behavior
was added. New sources: `swim_imu.c` and `swim_motion_policy.c`.

The USB console at 115200 prints `IMU valid=1 samples=... err=0 errors=0 age=...`
once a second, followed by `accel_mg=x,y,z`, `gyro_mdps=x,y,z`, stroke candidates,
candidate rate times ten, and turn candidates. One g is 1000 mg; 1000 mdps is
one degree per second. The axes are real sensor readings, not simulated data.

Bench check after installing the signed 7.2.0 application:

1. Open the USB COM port at 115200 and confirm the `IMU ready` startup line,
   `valid=1`, increasing samples, and `err=0`.
2. Hold the board still. Acceleration magnitude should be approximately 1000 mg
   from gravity, with gyro values near zero (some bias is normal).
3. Tilt slowly: gravity shifts between axes. Rotate faster: the appropriate
   signed gyro axis changes, then returns toward zero when stopped.
4. Confirm the existing `SWIM` lines, sonar frames, and haptic tests still work.
5. Pair in nRF Connect and read Motion, UUID
   `41717561-5461-7000-8000-000000000006` (encrypted read, 42 bytes).

Motion characteristic layout (little endian, signed axes):

| Offset | Type | Meaning |
| --- | --- | --- |
| 0 | u8 | Format 1 |
| 1 | u8 | bit 0 initialized, bit 1 fresh/valid, bit 2 prototype metrics |
| 2 | u16 | Candidate motion cycles/min times 10; zero until two candidates |
| 4 | u32 | Successful acquisitions since boot |
| 8 | u32 | Failed acquisitions since boot |
| 12 | u32 | Stroke candidates since session start |
| 16 | u32 | Turn candidates since session start |
| 20 | u32 | Age of last good acquisition in ms; 0xffffffff if absent |
| 24 | 3 x i16 | Accelerometer x/y/z in mg |
| 30 | 3 x i32 | Gyroscope x/y/z in mdps |

Control `01` resets motion candidate totals with the lap session. Sample/error
counts remain diagnostic totals since boot. Flags and age distinguish retained
last-good axis values from a current valid measurement. BLE long reads use a
cached snapshot so their offsets do not mix sample times.

The candidate algorithm is a starting point for recordings, not validated stroke
recognition. Acceleration deviations from an adaptive baseline trigger candidates
with 250 mg entry, 100 mg rearm, and 400 ms minimum spacing. Counting is allowed
only in the clear stage with the motor off. The reported rate describes these
events and may differ from true stroke rate, particularly with a head-mounted IMU.
Near a sonar wall (CLOSE/TURN), >=120 degrees of signed rotation within a 3 s
window can mark one turn candidate per wall visit. Clock gaps and invalid samples
reset transient filters. Neither candidate count changes sonar laps or haptic alerts.

Run `python tools/test_swim_motion.py` (use `--cc C:/msys64/ucrt64/bin/gcc.exe`
on this Windows machine). Synthetic contract tests do not establish pool accuracy.

## Not done yet

- Validated stroke rate and IMU-confirmed turns/laps. Six-axis acquisition and candidate
  counters are implemented; the head-mounted classifier still needs pool recordings.
- The lap log is kept in RAM, so a reboot loses an unsynced swim.
- Battery level: the Battery Service still sends simulated values. The XIAO can measure
  VBAT on P0.31.
- The sensor's 5 V boost runs all the time. Gating its EN pin from a GPIO when the pod is
  idle would save power.
- None of this has been checked in water yet. Waterproofing, alert distances and whether
  the sonar picks up the wall from a swimmer's head all need pool trials.
