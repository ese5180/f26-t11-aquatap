# AquaTap product telemetry, cloud path and diagnostics

Applies to the swim + fleet image (`build.ps1 -Swim -Fleet`, 7.3.0 and later).

## Where the data goes

```
 pod (XIAO nRF52840)                     phone                          cloud
 ┌──────────────────────────┐   BLE    ┌───────────────────────┐ HTTPS ┌──────────────────────┐
 │ swim thread (25 ms)      │◄────────►│ nRF Connect Device    │──────►│ Memfault / nRF Cloud │
 │  sonar ► stage ► motor   │ encrypted│ Manager               │       │  heartbeats, reboots │
 │ IMU thread (20 ms)       │  (paired)│  · Observability      │       │  coredumps, OTA      │
 │ fleet_poll (1 s) ───────►│ MDS      │    streaming (MDS)    │◄──────│  releases            │
 │  Memfault heartbeat 60 s │ SMP      │  · Image upload (SMP) │       └──────────────────────┘
 └──────────────────────────┘          └───────────────────────┘
          ▲ BLE (encrypted) ── browser dashboard (live status, IMU, laps, settings) — no cloud
```

- **Alerts never depend on a connection.** Sonar, wall stages and haptics run
  on the pod; radio does not reach a phone through water.
- **Memfault Diagnostic Service (MDS)** on the pod buffers heartbeats, reboot
  events and coredumps. With *Observability streaming* enabled, Device
  Manager reads those chunks and posts them to Memfault, using the project
  key and device ID that MDS provides.
- **OTA**: Device Manager downloads the release payload
  (`aquatap-<ver>-dfu.zip`) from Memfault and uploads it over SMP into the
  QSPI secondary slot; MCUboot verifies the signature and swaps (README §3.5).

### One connection at a time: dashboard ↔ Device Manager handoff

The firmware accepts **one** BLE connection (`CONFIG_BT_MAX_CONN=1`).

1. Browser dashboard → **Disconnect** (or close its tab). Wait until the pod
   advertises again (`AquaTap-v<ver>` visible in a scan, about 1 s).
2. Device Manager → connect, accept pairing if asked, enable
   *Observability streaming* (cloud data) or open *Image* (OTA).
3. When done: Device Manager → disconnect **and turn off its auto-reconnect**,
   otherwise it grabs the pod again before the browser can.
4. Dashboard → **Connect AquaTap**. Laps, settings and live data resume; the
   pod kept running throughout.

Each central (PC, phone) keeps its own bond (up to 4). After reinstalling
firmware with a different identity, remove the old pairing on that central.

## Memfault metrics (every heartbeat, 60 s)

Values are the latest one-second snapshot before the heartbeat closes. All come
from live firmware state (`src/fleet_swim.c` → `src/swim_telemetry.c`); the
simulated Battery and Heart Rate sample services in `ble_peripheral.c` are BLE
demo data only and are **not** sent to the cloud.

| Metric | Unit / values | Meaning |
| --- | --- | --- |
| `swim_wall_distance_mm` | mm, **-1 = unavailable** | Filtered sonar distance to the surface ahead. -1 whenever there is no valid echo (open water, out of range, or no sensor data). Never the BLE 65535 sentinel. |
| `swim_echo_valid` | 0/1 | 1 when `swim_wall_distance_mm` is a measured echo. |
| `swim_sonar_ok` | 0/1 | Sonar frames are arriving. `sonar_ok=1, echo_valid=0` = healthy sensor, no echo; `sonar_ok=0` = missing or stale sensor (fault cue playing). |
| `swim_sonar_frames` | count since boot | Valid sonar frames received. |
| `swim_sonar_checksum_errors` | count since boot | Corrupted frames (wiring, level, baud). |
| `swim_haptic_ok` | 0/1 | DRV2605L configured and answering on I2C. |
| `swim_alert_stage` | 0..4 | 0 clear, 1 wall in range, 2 close, 3 turn, 4 sensor fault. |
| `swim_motor_command_pct` | % | Motor strength the firmware commanded (not a measured vibration). |
| `swim_lengths` | count | Completed lengths this session (not capped at the 200-entry lap log). |
| `swim_session_s` | s | Time since the session started (boot or *new session*). |
| `swim_imu_ok` | 0/1 | IMU ready and the latest six-axis sample fresh (≤ 100 ms). |
| `swim_imu_samples` | count since boot | Good six-axis reads. |
| `swim_imu_errors` | count since boot | Failed six-axis reads. |
| `swim_proto_stroke_candidates` | count | **Prototype** stroke candidates — not a validated stroke count. |
| `swim_proto_turn_candidates` | count | **Prototype** turn candidates — not a validated turn count. |
| `swim_proto_cycles_per_min_x10` | cycles/min × 10 | **Prototype** motion-cycle rate; 0 when the IMU sample is not fresh. |
| `usb_power_present` | 0/1 | Power status: nRF52840 USB VBUS detect. Battery state of charge is not measured on this prototype. |
| `alert_active`, `alert_count_since_boot` | 0/1, count | Phone-triggered Immediate Alert (LED) state — existing checkoff metric. |
| `uptime_seconds` | s | Since this boot. |
| Zephyr / Memfault defaults | various | CPU usage and temperature, thread and stack usage (`CONFIG_MEMFAULT_METRICS_DEFAULT_SET_ENABLE`, `_CPU_TEMP`, `_THREADS`, `CONFIG_MEMFAULT_NCS_STACK_METRICS`). |

Firmware version is reported by Memfault from `CONFIG_MEMFAULT_NCS_FW_VERSION`
(equal to the MCUboot image version, checked by `package.py`); hardware version
`aquatap-xiao-sense`, software type `main`. Reboot reasons come from the
hardware reset register plus the firmware's own markers (FLEET.md).

## Memfault project key

The key is **not** in source control. Put it in
`aquatap_ble/keys/nrf-cloud-project-key.txt` (ignored), or pass
`-CloudKeyFile`. `aquatap_ble/fota/cloud-key.example.txt` shows the expected
form. Without a key, `build.ps1 -AllowPlaceholderCloudKey` builds an image
whose project key is `AQUATAP_PLACEHOLDER_PROJECT_KEY`; its manifest says so,
and the release folder name ends in `-placeholder-cloud-key`.

> **A placeholder-key image cannot verify live cloud data.** It installs,
> runs, alerts, syncs with the dashboard, records metrics and coredumps, and
> accepts signed OTA — but Memfault rejects its uploads. Rebuild with the real
> key (and a higher version) before the cloud part of the demo.

## Controlled coredump procedure (manual only)

Ordinary startup never crashes: the deliberate assertion exists only behind an
explicit, encrypted write, and a second request is refused while a dump is
waiting. Full steps and the USB fallback are in `aquatap_ble/fota/FLEET.md`.

1. Upload this build's `aquatap-<ver>.elf` to Memfault *Symbol Files*.
2. nRF Connect (or Device Manager's GATT view): pair, then write the ASCII text
   `CRASH` to characteristic `12345678-1234-5678-1234-56789abcdf11`.
   USB alternative: `mflt test assert` in the serial shell.
3. After the reboot, read the same characteristic: expect
   `storage=flash coredump_pending=1 bytes=<n>`.
4. Hand over to Device Manager with *Observability streaming* on. In Memfault,
   confirm a coredump trace whose frames resolve to `fleet_poll` in
   `src/fleet.c`, and the reboot reason *Assert*.
5. Three deliberate crashes within ten minutes put the pod in safe mode
   (`AquaTap-v<ver>-SAFE`); power-cycle or run healthy for ten minutes.
