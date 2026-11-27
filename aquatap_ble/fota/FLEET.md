# AquaTap fleet diagnostics

The fleet variant (`build.ps1 -Fleet`) stores crash dumps in **64 KiB of
internal flash** (`memfault_coredump_partition`, `0xdc000`) using Nordic's
NVMC coredump backend, which writes from the fault handler without using RTOS
flash locks. Assertions and supported CPU faults save CPU registers, the
active stack, and configured Zephyr kernel/thread state before rebooting. The
saved dump can survive a power cycle before collection. This is the flash
layout of every AquaTap build since 6.0.0 (see README.md §1); the earlier
RAM-backed buffer ("v5") is gone.

## Build and first installation

```powershell
./aquatap_ble/fota/build.ps1 -Fleet -KeyDirectory ./aquatap_ble/keys/new-xiao-B3E0490E1C63B4D0
```

Use the existing signing and project keys for the target board (the original
XIAO uses the default `aquatap_ble/keys/`). Never commit keys or build outputs.
On Windows, use a short source path under `C:/ncs/tmp` if compiler paths
exceed the toolchain limit.

Outputs are in `aquatap_ble/build-fleet/install/`:

- `00-aquatap-<ver>-usb-install.uf2`: matching MCUboot plus signed application.
- `aquatap-<ver>.elf`: exact symbols to upload under **Symbol Files**.
- `aquatap-<ver>.signed.bin` and `aquatap-<ver>-dfu.zip`: application updates
  for devices **already on this flash layout** (6.0.0 or later).
- `manifest.json`: SHA-256 hashes, configuration evidence and installation
  constraints.

**A board still on the 724 KiB slot layout (anything before 6.0.0) must take
the combined USB install file.** An old MCUboot has different trailer
addresses; do not distribute this firmware as an application-only OTA update
to such a device. Close both phone apps, double-tap reset to expose
`XIAO-SENSE`, and copy the combined UF2 to that drive. Reconnect to
`AquaTap-v<ver>` and check that the running image is active and confirmed
before crash testing (the firmware confirms a USB-installed image itself after
its self-tests, advertising and 30 s; see README.md §3).

| Region | Device | Start | Size |
| --- | --- | --- | --- |
| MCUboot | Internal flash | `0x27000` | `0x10000` |
| Primary application | Internal flash | `0x37000` | `0xa5000` |
| Memfault coredump | Internal flash | `0xdc000` | `0x10000` |
| Settings/bonds | Internal flash | `0xec000` | `0x8000` |
| Stock UF2 loader | Internal flash | `0xf4000` | `0xc000` |
| Secondary application | External QSPI | `0` | `0xa5000` |
| MCUboot scratch | External QSPI | `0xb5000` | `0x1000` |

The installer writes only MCUboot and the signed application. The stock
S140/MBR, settings partition, and stock UF2 loader are preserved. Packaging
checks both generated devicetrees, the linked flash backend, signed-image
bounds, and retained reboot-info RAM placement (`diagnostics.py`, run by
`package.py --fleet`). These checks do not replace a physical crash/collection
test.

Interaction with the health supervision (README.md §4): `REBOOT` leaves a
breadcrumb and is classified as a requested reset; `CRASH` is a real assertion,
classified as a fatal-error reset from Memfault's reboot record, and counts
toward the restart limit: three `CRASH` commands within ten minutes put the
device in safe mode (`AquaTap-v<ver>-SAFE`, BLE and SMP still available). A
power cycle or ten minutes of healthy running clears the count.

## Phone commands and coredump collection

In nRF Connect, connect and pair with `AquaTap-v<ver>`. Find service
`12345678-1234-5678-1234-56789abcdf10`, characteristic
`12345678-1234-5678-1234-56789abcdf11`. Both reading and writing require an
encrypted connection. Write exact uppercase UTF-8 text, without a newline:

- `METRICS`: capture an immediate heartbeat.
- `REBOOT`: mark **User Reset**, then reboot normally.
- `CRASH`: deliberately assert once and reboot after saving crash state.

Reading the same characteristic returns, for example,
`storage=flash coredump_pending=1 bytes=12345`. This is a non-consuming check
of the stored dump. A new `CRASH` write is rejected while a dump remains, so
collect the first failure before requesting another. This classroom demo
control exists only in the fleet variant (`CONFIG_AQUATAP_FLEET_DEMO`).

1. Upload this exact build's `aquatap-<ver>.elf` to Memfault **Symbol Files**.
2. In nRF Connect, write `CRASH` once. After the reboot, reconnect and read
   the diagnostic characteristic to verify a pending flash dump.
3. Disconnect nRF Connect and disable its automatic reconnect. Connect Device
   Manager and enable **Observability Streaming**, with the phone online.
4. In Memfault, verify a **coredump trace with decoded frames** under Issues
   for the same device/build. The deliberate assertion should resolve to
   `fleet_poll` in `src/fleet.c`. Save that page and the assertion reboot
   event as evidence.

A reboot event with `coredump_saved=true` reports capture at crash time. It
does not prove that the dump was subsequently uploaded or decoded. Heartbeats
and symbol-file uploads alone do not complete the coredump demonstration.
After collection, the SDK clears the stored dump so the next crash can be saved.

## USB verification and recovery

The firmware also provides the Memfault USB CDC shell at 115200 baud:

```text
mflt get_device_info
mflt coredump_size
mflt get_core
mflt test assert
```

Check `coredump_size` before testing; the computed capture should fit the
65536-byte capacity. After the deliberate assertion, reopen the USB serial
port and run `mflt get_core` to confirm storage. With the phone disconnected,
reset or power-cycle once and check again to test persistence independently
of the phone transport. Do not install a different firmware build between
capture and collection.

`mflt export` prints `MC:<base64>:` chunk lines for manual upload and consumes
the pending diagnostics. Save the complete output when using this fallback.
Do not run `mflt clear_core` on an uncollected failure.

## Reboot reasons and metrics

The Zephyr/Memfault integration reads and clears hardware reset causes and
records reboot events at startup. `REBOOT` marks the reset as User Reset;
`CRASH` records an unexpected assertion reboot. Software reboot markers use
retained RAM, so upload each reboot event before another reset. Flash coredump
persistence does not make the ordinary heartbeat/event RAM buffer persistent.

Heartbeats run every 60 seconds. Device Manager forwards buffered data while
Observability Streaming is enabled. Only connect one phone app at a time;
the application restarts advertising when the prior connection is recycled.

| Metric | Meaning |
| --- | --- |
| `usb_power_present` | Actual nRF52840 USB VBUS detection; not battery percentage. |
| `alert_active` | Onboard LED alert state. |
| `alert_count_since_boot` | Off-to-on alert transitions; resets at boot. |
| `uptime_seconds` | Seconds since this boot. |
| Default Zephyr metrics | CPU usage and thread/stack runtime metrics. |
| `swim_*` (with `-Swim`) | Sonar distance/echo/health, haptic and IMU health, alert stage, commanded motor %, lengths, session time, IMU counters and prototype motion candidates. Definitions and units: `docs/mvp/TELEMETRY.md`. |

Use Immediate Alert `1802`, Alert Level `2A06`, hex `01` / `00` to toggle the
LED, then `METRICS` to capture its state. This is an LED stand-in, not distance
or motor telemetry. For the course checkoff, save the decoded coredump,
expanded reboot reasons, and required default/product metric screenshots.
Do not describe an unobserved cloud trace as completed.

References: [Memfault coredumps](https://docs.memfault.com/docs/mcu/coredumps)
and [MCU reboot reasons](https://docs.memfault.com/docs/mcu/reboot-reason-tracking).

## Observed v6 verification, 2026-11-08 (layout and coredump path unchanged since)

Installed on XIAO serial `B3E0490E1C63B4D0`, GNU build ID
`7d19caa0cc5b7235d39711cff7b681c430a016c7`. Application and MCUboot compiled,
image signatures and package bounds passed, and 22 diagnostic validation tests
passed. The USB transfer initially stopped before the application was complete;
flash readback identified the missing tail, and transferring the matching
application UF2 completed installation. Runtime USB reads verified the version
and exact GNU build ID before the fault test.

The USB `mflt test assert` command triggered a real assertion. After the board
rebooted through the installed loaders, `mflt get_core` found a 9608-byte dump.
A direct read at internal flash address `0xdc000` verified its `CORE` header,
format version 2, and length. Reboot tracking reported assertion `0x8001` and
software reset. Export reconstructed a CRC-valid, untruncated 9608-byte dump
with the exact installed build ID, CPU registers, and 37 memory regions.

All 85 exported chunks, including the coredump and assertion reboot event,
were accepted by `chunks-nrf.memfault.com` with HTTP 202. The matching ELF is
`build-coredump/install/aquatap-v6.elf`. Browser access was unavailable, so
uploading these new symbols and viewing the decoded cloud issue remain
unverified. This test exercised the USB-triggered assertion, not the phone
`CRASH` write. Power-loss retention and v6-layout OTA have not been physically
tested. No commit was created.
