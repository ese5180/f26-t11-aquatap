# AquaTap MVP demo runbook (manual §3.11)

One board, one laptop (Chrome or Edge), one phone with nRF Connect Device
Manager. Status words used below:
**built** · **automatically tested** · **verified on hardware** · **verified in the cloud**.
Anything not yet observed is marked **PENDING**.

## Before the demo

| Check | How | Status |
| --- | --- | --- |
| Board runs the release image | Dashboard device name / DIS shows `7.3.0+0`; or USB log line `AquaTap 7.3.0+0 starting (image 7.3.0+0)` | PENDING (7.3.0 built, not installed) |
| Board trusts key `3ca7f11c3ec1e915` | Recorded from the board's `CURRENT.UF2` (2026-11-25) | verified on hardware |
| Memfault project key in the image | Release folder name has no `-placeholder-cloud-key` | PENDING (key not supplied) |
| `aquatap-<ver>.elf` uploaded to Memfault Symbol Files | Memfault UI | PENDING |
| Bucket ≥ 30 cm deep, flat plate | Sonar only ranges under water | — |
| Second device | Manual requires **two devices**; only one board is set up | **OUTSTANDING** |

Open a USB serial log for evidence: `python -m serial.tools.miniterm COM13 115200`
(save the session with a tee, or use PuTTY logging).

## 1. Live sonar-to-haptic behaviour

1. Sensor in the bucket, pod on USB. Start the dashboard
   (`tools/dashboard/Start-AquaTap.cmd`, or `node tools/dashboard/server.mjs --open`;
   see [tools/dashboard/README.md](../../tools/dashboard/README.md)) → **Connect AquaTap** (pair).
2. Use bucket-sized zones: *Alert zones* → **Bucket test** preset (0.60 / 0.40 /
   0.20 m, hysteresis 0.05 m) → *Save to AquaTap*, and wait for *Saved and
   confirmed* (the dashboard reads the distances back from the pod). Move the
   plate from 1 m toward the sensor; the marker on the zone diagram follows it.
   Expect stages *Wall in range* → *Close to wall* → *Turn cue* with slow pulse →
   faster pulse → continuous buzz. Restore the **Pool** preset (3.00 / 2.00 /
   1.20 m, 0.15 m) afterwards.
3. Lift the sensor out of the water: *No echo: the sensor works but sees no
   wall* (healthy, no echo). Unplug the sonar's white wire: stage
   *Sonar unavailable*, double-tick fault cue every 2 s.

Retain: phone video of buzz + dashboard; USB log lines
`SWIM dist=… stage=… motor=…%`; dashboard JSON/CSV export.
Status: logic **automatically tested** (23 policy + 7 telemetry + 5 packet tests);
behaviour **verified on hardware** for 7.2.0 by the team; 7.3.0 **PENDING**.

### 1a. Saleae capture of the sonar and haptic peripherals (manual §3.7.1)

No extra firmware markers are needed: the sonar UART and the DRV2605L I2C
writes carry the timing. Ground clip to XIAO GND.

| Channel | Pin | Analyzer | Expect |
| --- | --- | --- | --- |
| 0 | D6 (sonar trigger, UART TX) | Async serial 115200 8N1 | `0x55` every 50 ms (SRS-01: 20 Hz ≥ 10 Hz) |
| 1 | D7 (sonar reply, UART RX) | Async serial 115200 8N1 | `FF H L SUM` 14–18 ms after each trigger; `FF 00 00 FF` in air |
| 2 / 3 | D4 SDA / D5 SCL | I2C | Writes to `0x5A`: reg `0x01` = `0x05` (run) / `0x45` (standby); reg `0x02` = `0x4C` 60 %, `0x66` 80 %, `0x7F` 100 %, `0x00` off |
| 4 (optional, analog) | DRV2605L motor + | Analog | Actual motor drive |

Measure and keep (screenshots + `.sal` file in `docs/evidence/swim/`):
- **Latency (SRS-02 ≤ 200 ms):** from the first in-zone reply on D7 to the first
  non-zero `0x02` write (expect ≤ ~80 ms; ≈ 145 ms worst case from the wall
  physically crossing the threshold).
- **Patterns:** range 150 ms on / 1000 ms, close 150 ms / 350 ms, turn continuous
  (≤ 3 s), fault 80 ms + 80 ms ticks every 2 s (unplug the white wire).
Status: **PENDING** (hardware).

## 2. Live IMU data in the dashboard

Dashboard motion panel: accelerometer/gyro update, sample age stays < 100 ms,
`errors` stays 0; tilt the pod and see gravity move between axes. Stroke/turn
numbers are **prototype candidates** — say so; calibration is deferred.

Retain: screen recording; motion CSV export; USB `IMU valid=1 samples=…` lines.
Status: 7.2.0 **verified on hardware** (team); 7.3.0 **PENDING**.

## 3. Lap sync and settings

1. Dashboard → *Session* → *New session* (starts a fresh pod session). Simulate two lengths in the bucket: plate to the
   turn zone, then out of the water for > 1 s (= swimmer turned away), wait
   > 5 s, repeat.
2. Dashboard → *Sync laps*: two rows with wall time, split and turn time.
3. Change alert distances (*Alert zones* → *Save to AquaTap*, confirmed by
   read-back), disconnect, power-cycle, reconnect, then *Re-read*: the new
   distances persist (stored in flash).

Retain: lap table screenshot + CSV; settings before/after.
Status: lap/pagination logic **automatically tested** (incl. 80-entry paging,
200-entry log limit); on hardware **PENDING** for 7.3.0.

## 4. Product telemetry in Memfault

Needs the real project key (see TELEMETRY.md). Hand the BLE link from the
dashboard to Device Manager, enable *Observability streaming*, keep the phone
online ≥ 2 minutes (heartbeat every 60 s).

Show in Memfault → Device → Timeline/Metrics: `swim_wall_distance_mm`,
`swim_echo_valid`, `swim_sonar_ok`, `swim_haptic_ok`, `swim_imu_ok`,
`swim_alert_stage`, `swim_motor_command_pct`, `swim_lengths`, `swim_session_s`,
`swim_imu_samples/errors`, `swim_proto_*` (prototype), `usb_power_present`,
`cpu_usage_pct`, software version `7.3.x`.

Retain: Memfault timeline + metric screenshots with device ID and version; the
Processing Log entry. Status: metric values **automatically tested**;
**cloud verification PENDING** (placeholder key in the current image).

## 5. Signed OTA with before/after evidence

1. Before: Device Manager → Image: slot 0 `7.2.0` (or current) *Active,
   Confirmed*. Screenshot.
2. Upload `aquatap-7.3.0.signed.bin` (local file, *Test and Confirm*), or —
   with the real key — publish `aquatap-<ver>-dfu.zip` as a Memfault release
   (hardware `aquatap-xiao-sense`, type `main`) and *Check for updates*.
3. After reboot: slot 0 `7.3.0` *Active, Confirmed*, slot 1 the old version;
   advertised name `AquaTap-v7.3.0`; dashboard reconnects.
4. Optional negative checks (FOTA README T-tests): an image signed with another
   key or a lower version is refused.

Retain: before/after Device Manager screenshots, release `manifest.json`, USB
log of the trial confirmation (`fw_update: … confirmed`), Memfault release page.
Status: release **built** and package-validated (signature, version, size,
trusted key); install **PENDING**.

## 6. Reboot reasons and decoded coredump

Follow *Controlled coredump procedure* in TELEMETRY.md (write `CRASH`, upload,
decode to `fleet_poll`). Also write `REBOOT` for a *User Reset* reason.

Retain: Memfault issue page with decoded frames; reboot-reason timeline; the
`storage=flash coredump_pending=1` read; USB log. Status: path **verified on
hardware and in the cloud** for fleet build v6 (FLEET.md, 2026-11-08); for
7.3.0 **PENDING** (needs the real key).

## 7. Requirements-based AI development and tests

Show: the requirement prompts/docs (`docs/pitch-implementation.md`,
`docs/closed-loop-development.md`, this folder), CI workflow
`.github/workflows/closed-loop.yml`, and a local run:

```powershell
python tools/check.py
```

```powershell
wsl -e sh -c "for t in swim swim_motion swim_packets swim_telemetry motion power; do python3 tools/test_$t.py | tail -1; done"
```

```powershell
python tools/test_dashboard_contract.py --skip-c
```

(firmware-to-dashboard contract plus the dashboard's own unit tests; the
dashboard source is `tools/dashboard/`)

Retain: test console output, CI run page, Saleae/PPK2 captures already in
`docs/evidence/` (IMU, power). Clearly separate *automatically tested*
(policies, packets, telemetry, packaging) from *verified on hardware*.

## Evidence checklist

| Evidence | File / capture | Status |
| --- | --- | --- |
| Release manifest + SHA256SUMS | `build/releases/aquatap-7.3.0-fleet-swim*/` → copy summary into `docs/mvp/RELEASE.md` | built |
| Test logs | `build/*-tests/result.log`, `build/checks/*/summary.json`, contract test output | automatically tested |
| USB serial log of boot + 60 s of swim/IMU lines | `build/evidence/7.3.0-boot.log` | PENDING |
| Sonar → haptic video | phone | PENDING (7.3.0) |
| Dashboard IMU + lap + settings screenshots/CSV | dashboard exports | PENDING (7.3.0) |
| OTA before/after screenshots | Device Manager | PENDING |
| Memfault metrics, reboot reasons, decoded coredump | Memfault UI | PENDING (key) |
| Saleae / PPK2 captures | `docs/evidence/imu`, `docs/evidence/power` | existing (7.0.x) |
| Saleae sonar + haptic capture (§1a) | `docs/evidence/swim/` | PENDING |
| Second device running the same release | — | OUTSTANDING |
