# Checkoff 2: automatic idle mode and PPK2 comparison

This implements a proposed low-power feature for the XIAO nRF52840 **Sense**.
The manual requires a requirements-based AI/Hapimatic workflow, generated and
flashed firmware, and **PPK2 metrics before and after optimization**. Code and
synthetic tests do not establish power savings or complete the checkoff.

## Requirements for this implementation

These targets were proposed in the development prompt; the manual does not
specify a percentage reduction or these particular timing values.

| ID | Requirement | Bench evidence |
| --- | --- | --- |
| PWR-01 | Enter idle after 30 s without a threshold-crossing motion sample or BLE connection | D3 mode marker and elapsed time |
| PWR-02 | In idle, use connectable BLE advertising at a nominal 1000 ms interval | BLE scanner/air trace and PPK2 radio burst spacing |
| PWR-03 | Suspend UART0 and stop formatting/streaming sample records in idle | D6 quiet, UART PM return checked, D3 asserted |
| PWR-04 | Keep IMU +/-4 g, 104 Hz sensor ODR, 20 ms acquisition and the same 400 mg motion policy | D0/D1 timing and active-mode configuration report |
| PWR-05 | Motion or a phone connection restores active mode; target D3 low within 100 ms of a qualifying sampled motion | D1/D3 trace, UART resumes; phone reconnect demonstrated |
| PWR-06 | Preserve watchdog, fault behavior, pairing and signed BLE updates | Functional checks and manifest; failures must not masquerade as idle |
| PWR-07 | Show a measured reduction in stationary disconnected mean current versus the baseline | Matched PPK2 captures and numerical report |

No fixed microamp target or savings percentage is claimed before measurement.
The CPU sleeps between work, but this is a connected-capable idle feature,
not System OFF. The IMU still runs, so published board deep-sleep figures are
not an appropriate acceptance target.

## Implementation

`src/power_policy.c` owns the inactivity decision and has eight native C
contracts. The IMU thread owns UART suspension/resumption and the D3 marker.
Any sample-to-sample axis change >= the configured threshold resets the idle
timer, even if the motion output's cooldown rejects a new alert. An active
connection or a sensor/output fault also keeps the device active. After a
disconnect the inactivity delay starts again. Below-threshold movement does
not reset this timer.

BLE advertising commands are serialized through one work item. The firmware
acknowledges slow advertising only after a successful start. **D3 goes high
only after slow advertising is acknowledged and UART suspension succeeds**.
Pending or failed transitions leave D3 low. Motion output is updated before
performing power transitions. UART failures assert the fault marker and stop
valid IMU watchdog checkpoints; existing restart/safe-mode recovery remains.

UART0 has one owner. The profile disables console/UART logging and runtime
device PM to prevent a second owner from writing while it is suspended. The
build and package checks reject incompatible settings. This does not suspend
the QSPI staging flash, change BLE connection parameters, reduce IMU rates,
or disable the watchdog. A connected phone, including an update session,
keeps normal mode active. Connected-idle power optimization is future work.

## Build baseline first, then optimized firmware

From the repository root in PowerShell, using the target board's **existing**
signing key, build the two profiles into separate output directories:

```powershell
# Baseline: same feature, no automatic power optimization.
./aquatap_ble/fota/build.ps1 -Imu -Version 7.0.2 -Pristine -KeyDirectory ./aquatap_ble/keys

# Optimized: implies -Imu and adds power/low-power.conf.
./aquatap_ble/fota/build.ps1 -LowPower -Pristine -KeyDirectory ./aquatap_ble/keys
```

The current default VERSION is **7.0.3**. Baseline output is
`aquatap_ble/build-fota-imu/install/`; optimized output is
`aquatap_ble/build-fota-imu-lowpower/install/`. Optional `-BuildDirectory`
selects a dedicated short output path. `-Fleet` can be added to **both**
profiles if the fleet feature is part of the test workload; use matching
options and keys in the comparison.

Measure the 7.0.2 baseline **before** updating to 7.0.3. Downgrade prevention
can reject installing the baseline afterward. If the board already runs
7.0.3 or newer, choose baseline/optimized versions above the running version,
with the optimized one higher, using `-Version` for both commands. Preserve
each manifest, commit, build log and image hash. Do not create a new signing
key for an installed board's update.

Use the established [signed installation/update procedure](../aquatap_ble/fota/README.md).
Confirm a successful boot and the final Active/Confirmed image state for
each build before its power capture. The normal phone connection needed for
trial-image acceptance must be disconnected before the measurement.

Linux/CI, inside an activated NCS v3.4.0 environment:

```bash
python tools/build_imu.py --sdk /path/to/ncs/v3.4.0 \
  --key /path/to/this-boards/aquatap-signing.pem --low-power --build build/power
```

The package manifest must show `low_power_profile: true` and
`idle_settings: {"timeout_ms": 30000, "adv_interval_ms": 1000}`. The baseline
manifest must show `low_power_profile: false`. Build tools never flash.
CI uses a compile-only signing key, not the key trusted by an installed board.

## PPK2 wiring and capture

Use Nordic's Power Profiler app in nRF Connect for Desktop. This bench recipe
measures the **whole XIAO at its 5 V input**, including board overhead. It is
not an MCU-only or battery-terminal current measurement.

1. Flash/confirm the firmware, then disconnect XIAO USB, battery and any
   debugger or other circuit that could supply power through a pin.
2. With PPK2 output **off**, connect **VOUT to the XIAO 5V pin** and **GND to
   GND**. This is the original XIAO nRF52840 Sense 5V/VBUS input. Do not apply
   5 V to 3V3 or an I/O pin.
3. Connect the PPK2 DATA/POWER USB port to the computer. Select the PPK2 in
   Power Profiler, choose **Source meter**, and set **5.0 V**. Enable output.
   PPK2 must be the board's sole power source during these captures.
4. Keep the board still and phone disconnected. Wait at least **40 s** after
   boot/disconnection, then record **70 s** in Data logger mode. Use the same
   supported sampling rate and export settings for both profiles. PPK2 can
   sample at 100 kS/s; retain sufficient resolution to inspect radio peaks.
5. Save the native `.ppk2`, a CSV export, a screenshot and the instrument
   settings. Repeat under the same conditions with the optimized build. Three
   captures per build help check repeatability; do not select only the best.

For optional digital correlation, PPK2 LOGIC PORT **VCC is a reference input**:
connect it to the board's 3V3, LOGIC GND to GND, and a digital input to XIAO
**D3/P0.29**. Consult the PPK2 logic-port guide before using this connection.
It is separate from PPK2 VOUT, which powers the board through 5V.

D3 stays low in the baseline. In the optimized stationary/disconnected trace,
it should become high after the timeout. D0/D1/D2 retain the checkoff 1
acquisition/motion/fault meanings; D6 is the sample UART, quiet during idle.
The UART emits `POWER,suspending_uart` before suspension and `POWER,active`
plus configuration on resumption. Quiet UART alone is not evidence of a
successful low-power transition; observe D3 and check D2 remains low.

## Analyze actual exports

Place real measurements under `docs/evidence/power/`. Inspect the CSV's first
line and units. Power Profiler export formats/settings can differ. The
following assumes the headers `Timestamp(ms)` and `Current(uA)`:

```text
python tools/compare_power.py docs/evidence/power/baseline.csv docs/evidence/power/optimized.csv --voltage 5.0 --start-s 5 --duration-s 60 --report docs/evidence/power/comparison.json
```

For other headers/units, set `--time-column`, `--current-column`,
`--time-unit s|ms|us|ns` and `--current-unit A|mA|uA|nA` explicitly. Never
interpret amperes as microamperes. Both exports must use matching settings.
The offset is relative to each file's first sample. The entire requested
window must be present; it excludes startup and transition behavior here.

The tool integrates current with trapezoidal time weighting, interpolates
window boundaries, reports mean/peak/min current, charge and energy at the
specified constant voltage, and records CSV hashes. It rejects invalid or
unordered samples, short/incomplete windows, unequal durations and a lack
of measured improvement. An optional `--min-reduction-percent 30` applies a
team-defined target; **30% is not a requirement in the supplied manual**.
Negative measurement noise is retained; both means must remain positive.
Reported peaks depend on the CSV export resolution.

The formula is `100 * (I_baseline - I_optimized) / I_baseline`. The CSV tool
cannot verify which board/firmware was measured, whether D3 was high, or
whether wake/reconnect/DFU works. Keep that evidence separately. A lower
current caused by an unpowered or broken device does not complete checkoff.

## Functional demonstration and Hapimatic session

After recording idle current, gently move/tap the board enough to cross the
400 mg sampled-change threshold. Show D1/green LED activity, D3 going low,
and real UART readings resuming. Check D0 acquisition still has the nominal
20 ms period in both modes. Test phone discovery/connection after idle,
disconnect/re-enter idle, and verify the established signed update path.
Use the [checkoff 1 tools](imu-checkoff-1.md) for D0/D1 timing; add D3 to the
capture for wake latency. Slower advertising can increase discovery time.

Run the course-configured Hapimatic session with this requirements prompt:

> Review and validate PWR-01 through PWR-07 in docs/low-power-checkoff-2.md.
> Inspect AquaTap's idle-mode implementation and improve it where needed.
> Build baseline and optimized firmware with the board's existing key and
> increasing versions; flash and confirm each identified image. Use PPK2
> to collect matched real baseline/idle captures, analyze current/energy,
> and verify motion wake, continuing IMU sampling, BLE reconnection and
> firmware updates. Save raw captures, settings, build/flash logs, manifests,
> observed measurements, failures/fixes and Git commits. Report missing
> instruments instead of substituting simulated current or invented results.

Use the class starter kit for Hapimatic's instrument/build/flash access. The
core alone does not configure those adapters. This chat does not establish
that the required Hapimatic bench session took place.
The [integration guide](../hapimatic/README.md) includes a low-power task prompt
and journaled commands for build, USB application update and power comparison.

## Tests and submission

```text
python tools/check.py
python tools/test_motion.py
python tools/test_power.py
```

The native runners need GCC/Clang; on this computer append
`--cc C:/msys64/ucrt64/bin/gcc.exe`. The Python suite tests packaging and
power-analysis error handling/math using synthetic fixtures. CI compiles
both the IMU and low-power profiles. None of these are physical power data.

Save the requirements/prompt and Hapimatic transcript, board ID, firmware
versions/commits/manifests, successful flash/confirmation logs, wiring,
instrument settings, raw captures/exports, comparison report, screenshots,
and wake/reconnect/update evidence. Put the **observed** before/after table
and limitations in the README, commit/push to GitHub, and submit the current
README as a PDF to Gradescope.

Local software validation passes **81 Python checks, 12 native C motion
contracts and 8 native C idle contracts**. Both the 7.0.2 baseline and 7.0.3
low-power ARM applications and MCUboot compiled/linked, signed and passed
package/signature/version/slot/UF2 checks with a compile-only key. As in
checkoff 1, the vendor DTC executable
could not run in this host: its optional diagnostic pass was disabled only
in the temporary build caches. Devicetree generation and Kconfig still ran;
default scripts and CI keep DTC enabled, so a normal diagnostic build remains
to be recorded. Test-key images have not been flashed or supplied as updates.

## Recorded 2026-11-16 hardware power result

The board ran the operator-reported 7.0.3 baseline (`low_power_profile=false`), then signed 7.0.4 low-power image (`low_power_profile=true`) with the same existing key. The 7.0.4 manifest preserves the 20 ms / 400 mg / 250 ms / 500 ms IMU settings and sets a 30 s idle timeout with 1000 ms advertising. The user reported slot 0 7.0.4 Active, Confirmed and Bootable.

The real baseline and optimized Power Profiler files are saved in [power evidence](evidence/power/). Both CSV exports use 100 kS/s and match their corresponding native PPK2 captures within CSV rounding. The requested CSV comparison used `--start-s 0 --duration-s 10 --min-duration-s 10` at 5.0 V and reported baseline 3373.040 uA versus optimized 3383.844 uA, a 0.3203% increase.

The operator then designated the supplied Power Profiler screenshot as ground truth for the optimized 10 s window. It shows 2.47 mA average, 14.95 mA maximum and 24.69 mC charge. From the displayed charge over 10 s, the optimized mean is 2469 uA; compared with the baseline CSV this implies a 26.80% reduction and 0.034292 mWh at 5.0 V. The screenshot-based result is recorded separately in `screenshot-ground-truth-comparison.json`. The screenshot does not identify firmware, supply voltage, sample rate or time offset.

The CSV/native pair conflicts with the screenshot: the selected CSV window shows a 0.32% increase, while the screenshot ground truth implies a 26.80% decrease. Both results are preserved. Native duration is 15.01695 s for baseline (CSV is a 10 s subset) and 18.44223 s for optimized, shorter than the documented 70 s measurement procedure. The instrument-settings screenshot and independent proof of phone disconnection/stillness are missing. D3 idle entry, motion wake, BLE reconnection and signed-update behavior still need Saleae/phone evidence. Repeat longer matched captures with the screenshot and CSV exports aligned before treating the power-saving result as reproducible.

A separate real Saleae check on 7.0.4 found GPIO sampling intervals passing at a 20.019 ms median in stationary and moving captures. The stationary UART was incomplete (142 sample lines, one framing error, maximum delta 12 mg); the moving capture had no UART bytes or motion pulses. This confirms sample cadence, but does **not** verify changing acceleration data or the 400 mg event threshold. The test is saved at [the 7.0.4 IMU evidence folder](evidence/hapimatic/imu-lowpower-validation-20261116/). Repeat with the phone connected to keep the image active, and capture D3/functional idle behavior separately.
References: [PPK2 Source Meter](https://docs.nordicsemi.com/r/bundle/ug_ppk2/page/ug/ppk/measure_current_source_meter.html),
[PPK2 supply](https://docs.nordicsemi.com/r/bundle/ug_ppk2/page/ug/ppk/ppk_power_supply.html),
[PPK2 logic port](https://docs.nordicsemi.com/r/bundle/ug_ppk2/page/ug/ppk/logic_port.html),
[Power Profiler app](https://docs.nordicsemi.com/r/bundle/nrf-connect-for-desktop/page/app/pc-nrfconnect-ppk/using_ppk_app.html),
[XIAO power pin map](https://wiki.seeedstudio.com/XIAO_BLE/).
