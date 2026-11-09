# Section 3.6 fleet-management demonstration

## v6 persistent crash storage

Build with `./aquatap_ble/fota/build.ps1 -Version 6`. The v5 test reported
`coredump_saved: true`, but only the assertion reboot event reached the cloud;
retention through the complete boot chain was not verified. v6 uses Nordic's
internal-flash coredump backend instead of retained RAM.

The former settings region at internal `0xec000..0xf4000` is now a 32 KiB
coredump partition. Settings use external QSPI `0xb6000..0xbe000`, after the
OTA scratch partition. Application, secondary image, scratch, MCUboot and stock
UF2 ranges are unchanged. Compile-time assertions check partition boundaries.
Pair the phone again after the upgrade; old internal pairing records are not
migrated and may be erased by a crash. Returning to v5 restores the old settings
layout and can overwrite the dump; complete/upload a crash test on v6 first.

Install `build-cloud/install/02-aquatap-v6-signed.uf2` using the stock USB drive,
or publish `aquatap-v6-dfu.zip` as cloud release 6.0.0. Upload the matching
`aquatap-v6.elf` to Symbol Files. No MCUboot reinstall is needed. Verify v6 is
active and confirmed before sending `CRASH`; reconnect Device Manager to upload
the dump and inspect the decoded cloud issue. On-device crash capture and cloud
decoding for v6 remain pending until demonstrated.

Version 5 adds actual USB VBUS status and alert activity metrics, one-minute
heartbeats, and explicit demo commands for reboot and crash collection. No
external sensor or battery is required. Alert telemetry describes the onboard
LED stand-in, not measured obstacle distance or actual motor operation.

## Build and install

```powershell
./aquatap_ble/fota/build.ps1 -Version 5
```

Files are in `aquatap_ble/build-cloud/install/`:

- `aquatap-v5-dfu.zip`: cloud OTA payload (version `5.0.0`, hardware
  `aquatap-xiao-sense`, software type `main`). Activate on `default` cohort.
- `aquatap-v5.elf`: upload to the cloud's **Symbol Files** before collecting
  metrics/crashes. This must match the installed image, not an older build.
- `02-aquatap-v5-signed.uf2`: optional USB installation; existing MCUboot stays.

Install via Device Manager's Check for Updates -> Download -> Test and Confirm.
Read the image slots after reconnecting; v5 must be active and confirmed before
the crash test. Do not trigger a crash during an update.

## Metrics

Keep Device Manager connected and the phone online, with Observability Streaming.
Wait 60-90 seconds. In the cloud, inspect Processing Log and the device's metrics
or Timeline. Upload the matching ELF if events are waiting for symbols.

| Metric | Meaning |
| --- | --- |
| `usb_power_present` | Actual nRF52840 VBUS detection: 1 = USB voltage present, 0 = absent. Not battery percentage or charging status. |
| `alert_active` | Actual successfully commanded LED alert state: 0 or 1. |
| `alert_count_since_boot` | Number of off-to-on alert transitions since boot; repeated on commands do not increment it. Resets at reboot. |
| `uptime_seconds` | Seconds since this boot. |
| `cpu_usage_pct`, `TimerTaskFreeStack`, thread metrics | Zephyr/Memfault default runtime metrics. |

Disconnect Device Manager. In nRF Connect, use Immediate Alert service `1802`,
Alert Level `2A06`, write hex `01` to turn on the alert. Keep it on while
collecting a heartbeat; `00` or disconnect turns it off. Toggle off/on several
times to increase the count. Device Manager then forwards buffered metrics.
Only connect one phone app at a time.

The reconnect fix restarts advertising from a work item after Zephyr releases
the disconnected connection object (`recycled` callback). Disconnect still
turns off the alert LED; it does not intentionally reboot the board.
After installing a rebuilt v5, upload its matching `aquatap-v5.elf` before
the crash test. Older v5 artifacts are preserved in
`build-cloud/install/v5-before-reconnect-fix/`.

## Demo command characteristic

In nRF Connect, pair with `AquaTap-OTA-v5`. Find service
`12345678-1234-5678-1234-56789abcdf10`, characteristic
`12345678-1234-5678-1234-56789abcdf11`. Choose **Write**, UTF-8/text format,
and send one exact uppercase word, without newline:

- `METRICS`: captures an immediate heartbeat with the current state.
- `REBOOT`: records a user-requested reset and reboots normally.
- `CRASH`: deliberately invokes a Memfault assertion once, saves a coredump,
  and reboots. It does not automatically crash on the next boot.

Writes require an encrypted BLE connection; this is a classroom demo control,
not production authorization. The feature is disabled in v1-v4 builds.

To capture an active alert heartbeat, write `01` in Immediate Alert, write
`METRICS` in the demo service, and wait 2 seconds before disconnecting.
Then connect Device Manager to upload the queued heartbeat.

## Reboot reason demo

Send `REBOOT`, reconnect with Device Manager, and inspect the new reboot event
in Processing Log. Expected reason: User Reset (wording may vary in the UI).
Capture the expanded reason, device serial, and software version as evidence.

## Coredump demo

1. Upload `aquatap-v5.elf` under Symbol Files.
2. Verify v5 is confirmed, then send `CRASH` once using the demo characteristic.
3. Keep USB power connected. Do not reflash, unplug, or double-reset.
4. Reconnect in Device Manager and keep Observability Streaming until upload.
5. Check Processing Log and Issues for the assertion/coredump. Open its decoded
   backtrace and show `fleet_poll` and the assertion in `src/fleet.c`.
6. Show its reboot reason and verify the board reconnects and LED control works.

Coredumps use 16 KiB of no-init RAM and are intended to survive a software reset
of the same build. They do not survive loss of power and are not guaranteed
across a firmware change. End-to-end retention through the stock UF2 loader and
MCUboot still requires this physical demonstration. No claim of successful
coredump collection should be made until the cloud displays it.

## Evidence and submission

Cloud v3-to-v4 OTA and post-update LED control were already observed. For v5,
collect cloud screenshots of default metrics, USB status, changing alert metrics,
a decoded coredump, and expanded reboot reasons. Acceptance of alert telemetry
as critical product information is for the teaching team; real distance telemetry
will follow sensor integration. Update the main README with actual observations,
commit source/configuration (never keys/build folders), export the README PDF,
and submit it to Gradescope. Extra-credit staged rollout is optional.
