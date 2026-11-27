# Checkoff 1: onboard IMU motion feature

This bench feature uses the XIAO nRF52840 **Sense** onboard LSM6DS3TR-C.
It implements the manual's peripheral feature. The operator has provided
stationary and moving Saleae recordings, and their GPIO timing and UART
checks pass; see [the evidence](evidence/imu/README.md). The confirmed firmware
image state and the required Hapimatic session still need to be recorded.

## Requirements defined before implementation

| ID | Proposed bench requirement | Verification |
| --- | --- | --- |
| IMU-01 | Configure the real accelerometer for +/-4 g and 104 Hz; gyro off; read configuration back | Startup register report and real sample values |
| IMU-02 | Acquire at a nominal 20 ms software interval | Saleae D0 rising-edge intervals: median 18-22 ms, p95 <=30 ms |
| IMU-03 | Trigger when the absolute change between consecutive fresh samples is >=400 mg on any axis; first sample only establishes a baseline | Motion policy tests, raw sample report and D1 output |
| IMU-04 | Hold the motion output for 250 ms; at least 500 ms between accepted events | Saleae D1 pulse lengths 250-280 ms and rising-edge separation >=500 ms |
| IMU-05 | Set the event output within 2 ms after finishing the triggering sample read; keep acquisition under 10 ms | D0 falling edge to D1 rising edge; D0 high pulse width |
| IMU-06 | Sensor/read/output failures clear motion and assert a separate fault indication; invalid/stale input requires a fresh baseline | Error handling and policy tests; physical fault evidence remains pending |

mg means one thousandth of g. This is a change-in-acceleration detector, not a
total-acceleration threshold or a validated swimming/turn classifier. A static
1 g gravitational reading must not trigger an event. The 104 Hz sensor output
rate and 50 Hz software acquisition rate are different measurements.

These are proposed tabletop acceptance targets, not thresholds supplied by
the manual. Check that they suit the demonstration before hardware checkoff.

## Code and build

The feature is opt-in (`CONFIG_AQUATAP_IMU_DEMO`). It uses Zephyr's existing
LSM6DSL-compatible driver for the onboard LSM6DS3TR-C, a separate sampling
thread, and `motion_policy.c` for the hardware-independent decision. It drives
the **green** LED; BLE Immediate Alert retains the red LED. A failed IMU
initialization fails the application self-test. The watchdog supervises valid
IMU samples when this profile is enabled; safe mode leaves BLE recovery active.

The software timer runs at 50 Hz; the accelerometer itself is set to 104 Hz
with a +/-4 g range. `IMUCFG` reports WHO_AM_I, CTRL1_XL and CTRL2_G read back
from the real device. CTRL1_XL bits 7:2 must equal `0x48`, and CTRL2_G's output
rate bits must be zero. The firmware refuses readiness if the readback fails.

In **PowerShell**, from the repository root, using the existing target board's
signing key:

```powershell
./aquatap_ble/fota/build.ps1 -Imu -Pristine -KeyDirectory ./aquatap_ble/keys
# Add -Fleet to retain the Memfault fleet demonstration as well.
```

The version file is now **7.0.3**. If the target board runs a newer version,
bump VERSION above it before building. The signing key is not in Git: restore
the key already trusted by that board, or select its existing key directory.
Do not use `-NewKey` for an update. The default SDK/toolchain paths are the
same as the existing FOTA build; override `-Sdk` and `-Toolchain` when needed.
For Windows path-length issues, select a dedicated short output directory
with `-BuildDirectory C:/path/to/build-imu` or use a short checkout path.

For **Linux**, in an activated NCS v3.4.0 environment:

```bash
python tools/build_imu.py --sdk /path/to/ncs/v3.4.0 \
  --key /path/to/this-boards/aquatap-signing.pem --build build/imu
```

Both commands build and package; neither flashes. The default Windows output
is `aquatap_ble/build-fota-imu/install/` (`build-fleet-imu` with `-Fleet`). The
Linux output is `build/imu/install/`. Preserve `manifest.json` and confirm it
reports `imu_checkoff_profile: true` and the expected `imu_settings`.

For a board already using AquaTap's current 660 KiB slot layout (6.0.0 or
later), upload `aquatap-7.0.3.signed.bin` through Device Manager in **Test** mode,
reconnect and wait for self-confirmation. For first installation or an old
layout, use the matching combined `00-aquatap-7.0.3-usb-install.uf2` via the
stock UF2 loader, following [FOTA installation](../aquatap_ble/fota/README.md).
The profile preserves the existing layout and signed update/recovery path.
Record the final Active/Confirmed image state and check that motion starts.

## Saleae wiring

Use the original XIAO nRF52840 **Sense**. Disconnect other circuits from these
debug pins. The analyzer observes the board's 3.3 V logic; power the board
through its normal USB connection.

| Saleae connection | XIAO header | Nordic pin | Signal |
| --- | --- | --- | --- |
| Ground | GND | GND | Common reference |
| Digital channel 0 | D0 | P0.02 | High during sensor acquisition/conversion |
| Digital channel 1 | D1 | P0.03 | Motion output, high while green LED is on |
| Digital channel 2 | D2 | P0.28 | Fault indication; low after healthy startup |
| Digital channel 3 | D6 / TX | P1.11 | Sample/configuration UART at 115200, 8N1 |

D3/P0.29 is also reserved as the checkoff 2 idle marker; it remains low in
this `-Imu` profile. Use `-LowPower` only for the separate idle-mode experiment.

No external IMU or I2C wiring is required. The onboard IMU's I2C0 uses
**P0.07 SDA and P0.27 SCL**, not the exposed D4/D5 I2C1 bus. Direct I2C waveform
capture would require access to those internal signals. This procedure uses
GPIO timing plus UART values/readback; it does not claim to capture the
internal I2C waveforms or calibrate absolute acceleration accuracy.

In Logic 2, enable channels 0-3, choose a supported digital rate of **at least
2 MS/s** (for example 4 MS/s when offered), and capture
**10 seconds after startup has settled**. Add an Async Serial analyzer on
channel 3: 115200 baud, 8 data bits, no parity, 1 stop bit, non-inverted.
Configuration is repeated every 100 software samples, so it appears without
resetting the board during a capture. Keep DFU inactive during timing captures
and record whether the phone is connected.

UART sample schema:

```text
IMU,time_ms,x_mg,y_mg,z_mg,delta_mg,triggered,active,event_count,read_us,error
```

The schema line above explains the fields; the wire contains `IMU,...` data
rows. `delta_mg` is the maximum absolute axis change from the preceding valid
sample. `triggered=1` identifies an accepted threshold crossing; `active=1`
marks the held output. `error=0` indicates a successful sample. Save decoded
UART data alongside the digital trace to relate actual readings to events.

## Run the checkoff in Hapimatic

Use the course starter kit to configure Hapimatic, build/flash access and
Saleae access. The public core's installation guide currently documents Linux
with systemd; a Windows host or split Windows/Linux bench needs the classroom
setup/bridge. Installing the core alone does not configure instrument access.
The [repo's integration guide](../hapimatic/README.md) provides the setup and
launch scripts, journaled bench commands, and a task for the agent to follow.

Start a session in this repository using the course's configured agent. Give
it these requirements **before** the bench work:

> Implement and validate AquaTap's onboard IMU feature against IMU-01 through
> IMU-06 in docs/imu-checkoff-1.md. Inspect the board and toolchain first.
> Use the actual LSM6DS3TR-C, not simulated samples. Review and improve the
> existing implementation as needed, run the motion tests, build the signed
> -Imu profile with the target board's existing key, and flash the identified
> board through the established recovery/update workflow. Configure Saleae
> channels from the wiring table, capture stationary and moving behavior,
> decode the UART, and measure sampling, read duration, response and pulse
> timing. Save raw captures, exports, measurements, failures, fixes and Git
> commits. If a device/tool is unavailable, identify it; do not substitute
> synthetic data or mark unperformed hardware steps as passing.

The generated implementation is a starting point for that Hapimatic session.
Preserve the session transcript showing its build, flash, capture and measured
validation. This chat and the unit tests do not establish use of Hapimatic or
successful hardware measurements.

1. **Stationary capture:** leave the board still on a table for 10 seconds.
   After startup, D2 should stay low and D1 should remain low. Approximately
   1 g on one axis is normal; constant gravity should not trigger the delta
   detector. Export the digital data as `docs/evidence/imu/stationary.csv`.
2. **Motion capture:** start another 10-second capture, gently tap or move the
   board, and let it settle. Expect green LED/D1 pulses and changing raw
   accelerometer values. Export `docs/evidence/imu/motion.csv`. Do not require every movement
   to trigger; the actual sampled change must cross the configured threshold.
3. **Measure:** compare UART deltas and accepted events; inspect the actual
   GPIO waveforms against the timing requirements. Export complete digital
   CSV (seconds and channel states), not an analyzer-only UART CSV.
4. **Validate the CSV:** use the commands below. If channels were renamed,
   pass the actual names using `--sample-column`, `--event-column` and
   `--fault-column`. If timing settings were changed, pass `--sample-ms`,
   `--hold-ms` and `--cooldown-ms` to match the manifest.

```text
python tools/verify_imu_capture.py docs/evidence/imu/stationary.csv --expect-events none --report docs/evidence/imu/stationary.json
python tools/verify_imu_capture.py docs/evidence/imu/motion.csv --expect-events some --report docs/evidence/imu/motion.json
```

The checker requires sample pulses, rejects any fault indication, checks the
sampling interval and acquisition width, and for motion captures requires a
complete event pulse with the expected duration and response latency. Event
hold/cooldown comparisons allow 1 ms for firmware timestamp quantization.
GPIO-only success does not verify threshold correctness: retain the decoded
real UART values/configuration too. Synthetic fixtures under `tools/tests`
test this analyzer and are not physical evidence.

## Tests and evidence to submit

```text
python tools/check.py
python tools/test_motion.py
```

The second command needs native GCC/Clang; on this Windows machine:

```text
python tools/test_motion.py --cc C:/msys64/ucrt64/bin/gcc.exe
```

The first test-first commit is `eb483b7`: its deliberate scaffold fails the
baseline contract. The implementation then passes the 12 C contracts. These
tests compile the same `motion_policy.c` linked into the wearable. CI also
builds/packages the XIAO profile with a compile-only signing key; those CI
images are not signed for an installed board.

Keep the requirements/prompt and Hapimatic transcript, board ID, commit,
firmware version, packaging manifest, flash/boot log, image state, raw Saleae
captures, UART export, measurement reports and screenshots. Update the README
with **observed** values and limitations, commit the code/evidence to GitHub,
and submit a PDF of that current README to Gradescope as the manual requests.

| Readiness item | Current status |
| --- | --- |
| IMU feature, build profile and analysis tools | Implemented |
| Native C motion contracts | 12 passing locally |
| Current Python diagnostics/package/capture/power/bench-automation tests | 81 passing locally |
| ARM application and MCUboot build, signing and packaging | Passed locally with a compile-only key; optional DTC diagnostic pass skipped after a local tool failure |
| Standard DTC diagnostic pass | Still needs a normal CI/bench build; default build scripts keep this check enabled |
| Board flash, physical IMU output and Saleae captures | Operator reported LED response after the fresh baseline installation; saved stationary/moving GPIO and UART checks pass; phone image confirmation still pending |
| Hapimatic-driven hardware workflow | Not performed in this session |
| Checkoff 2 low-power feature and PPK2 comparison | Code now implemented separately; real PPK2 measurements remain pending; see [guide](low-power-checkoff-2.md) |

Local validation used NCS v3.4.0. The generated devicetree bindings and Kconfig,
ARM compilation/linking, signature/version checks, slot bounds and UF2 address
checks passed. The vendor DTC process could not run in this session; its
optional warning/diagnostic pass was disabled only in the temporary validation
build's CMake caches. That exception is not in the build scripts or CI.
After that development work, a fresh 7.0.2 baseline USB installer was built
with a new board key; its generated, linked and UF2 bootloader public keys
were checked against that key. The operator then reported the green LED
responding to motion and supplied the recordings now in the evidence folder.
This is separate from a verified Active/Confirmed image screenshot or a
Hapimatic-driven hardware session, both of which remain pending.

References: [Seeed Zephyr IMU guide](https://wiki.seeedstudio.com/XIAO-nRF52840-Zephyr-RTOS/),
[XIAO pin map](https://wiki.seeedstudio.com/XIAO-BLE-Sense-Pin-Multiplexing/),
[Hapimatic installation](https://hapimatic.com/docs/guide/installation),
[Saleae MCP setup](https://docs.saleae.com/mcp/).
