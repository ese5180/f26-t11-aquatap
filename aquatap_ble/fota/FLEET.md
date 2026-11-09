# Section 3.6 fleet-management demonstration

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
