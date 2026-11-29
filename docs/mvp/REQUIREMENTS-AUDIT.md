# Firmware requirements audit (7.3.0)

Checked 2026-11-27 against *IoT Venture Manual F26* and the team's own draft
requirements (README, *Security / Hardware / Software Requirements*), for the
MVP firmware on `feature/mvp-swim-fleet`. "Firmware" = implemented in
`aquatap_ble/`; "Evidence" = what still has to be shown. Statuses:
**done** · **partial** · **missing** · **deferred** (your decision) · **n/a**.

## Manual

| Manual item | Status | Where / note |
| --- | --- | --- |
| 3.2.9 Zephyr RTOS | done | NCS 3.4.0 LTS (Zephyr 4.4), the version the manual asks for |
| 3.2.9 At least one wireless protocol | done | BLE 5 peripheral (`ble_peripheral.c`, `swim_gatt.c`) |
| 3.2.9 Device-management platform | done | Memfault / nRF Cloud (`fleet.c`, `fleet_swim.c`, MDS) |
| 3.5.2 Wireless link representing the product | done | Encrypted swim service used by the browser dashboard: live distance, stage, IMU, laps, settings |
| 3.5.2 Every member can build the same project | done (tooling) | `build.ps1`; CI now also builds the MVP image (`tools/build_mvp.py`) |
| 3.5.5 MCUboot bootloader | done | 38,032 B at `0x27000` (64 KiB) |
| 3.5.5 Image staged in external flash | done | QSPI slot 1 + scratch (`fota/partitions.overlay`) |
| 3.5.5 Signed images, team-unique key | done | ECDSA-P256, board key `3ca7f11c3ec1e915`; `package.py` refuses any other key for a release |
| 3.5.5 FOTA over a wireless protocol | done | BLE SMP (Device Manager); Memfault release → phone → BLE |
| 3.5.1 questions (sizes, who downloads, storage, failure handling) | done | README §3.5.1. 7.3.0 sizes: application 325,372 B, signed 325,523 B (48.5 % of the 660 KiB slot) |
| 3.5.5 Extra credit: signed serial recovery through the bootloader | **missing** | Not implemented. Would mean a new MCUboot with USB-CDC recovery, reinstalled over USB. |
| 3.6.1 OTA management with version info | done | Memfault FW version = image version = DIS revision = name `AquaTap-v<ver>` (checked by `package.py`) |
| 3.6.2 Coredump collection | done | Flash-backed (`0xDC000`, 64 KiB); controlled `CRASH` / `mflt test assert` |
| 3.6.3 MCU reboot reasons | done | Hardware reset cause + firmware breadcrumbs (`sys_health.c`, Memfault reboot tracking) |
| 3.6.4a Battery SoC **or power status** | done (power status) | `usb_power_present` (VBUS detect). Battery voltage/SoC is not measured. |
| 3.6.4b Zephyr default metrics | done | CPU usage/temperature, threads, stacks |
| 3.6.4c ≥1 critical device datum to the cloud | done | `swim_*` metrics (docs/mvp/TELEMETRY.md) |
| 3.6 Extra credit: A/B or staged rollout | **missing** | Memfault cohort/staged-rollout setup is cloud-side; the firmware already reports what cohorts need (version, hardware `aquatap-xiao-sense`, type `main`) |
| 3.7.1 All peripheral features from requirements-based AI prompts, validated with Saleae (± PPK2) | partial | Firmware done for sonar, haptics, IMU, BLE (prompts and reviews in `docs/`). Saleae evidence exists for the IMU only (`docs/evidence/imu`). **Sonar and haptic captures are pending**; procedure in DEMO-RUNBOOK.md §1a. |
| 3.7.2 Low-power mode, PPK2 before/after | done in the IMU profile / **deferred** in the MVP image | 7.0.3 → 7.0.4 captures in `docs/evidence/power` (with the recorded window caveat). The swim MVP image has no low-power mode (deferred by you). |
| 3.11.1 At least two devices | **missing (hardware)** | One board set up. See *Second device* below. |
| 3.11.2 Key data to a cloud server | done in firmware / pending in cloud | Placeholder project key in 7.3.0 |
| 3.11.3 OTA with signed images | done in firmware / pending on hardware | Release built and package-validated |
| 3.11.4 Closed-loop AI development | done | Requirements docs, CI, native + Ztest suites, Hapimatic bench records |
| 3.11.5 Memfault for managing devices | done in firmware / pending in cloud | |
| 3.11.6 Peripheral integration | done | Sonar, DRV2605L, IMU, BLE together in one image |
| 3.13.8 All firmware **and software** source in the repository | done | Firmware pushed. The browser dashboard's source and unit tests are in `tools/dashboard/` (added 2026-11-29; before that only a copy of `protocol.mjs` was here). |
| Appendix 7 CI: build in the Zephyr image, run tests, report, keep artifacts | done | `.github/workflows/closed-loop.yml`; now also builds the MVP image and keeps its `.hex` and manifest |
| Appendix 6/7 pre-commit hooks with Ztest, static analysis, clang-format | partial | `.githooks/pre-push` runs `tools/check.py` (Python tests, whitespace) when enabled with `core.hooksPath`; no Ztest, clang-format or static-analysis hook |

## Team requirements (README draft targets)

| Requirement | Status | Note |
| --- | --- | --- |
| SEC-01 Only signed images boot/install | done | MCUboot signature + slot-0 validation every boot |
| SEC-02 Rollback protection | done | MCUboot downgrade prevention + upload admission hook. USB UF2 can still write an older image on purpose (recovery path). |
| SEC-03 LESC pairing; unauthenticated devices cannot change settings | partial | LESC-only, encrypted links everywhere. Default pairing is Just Works (encrypted, not authenticated). **Fixed in this audit:** with `build.ps1 -Passkey`, swim settings/data and the CRASH/REBOOT diagnostic now also require the authenticated link, like SMP and alerts already did. |
| SEC-04 Debug port locked on production units | missing (production) | APPROTECT not enabled; development boards keep SWD. Production would add `CONFIG_NRF_APPROTECT_LOCK=y` after testing. |
| SEC-05 Beacon signal integrity | n/a | No beacon any more. Sonar equivalent: checksummed frames, range check, median filter, stale-data fault |
| SEC-06 Distinct "no signal" pattern | done | Double tick every 2 s, never silent |
| SEC-07 No personally identifying data | done | Device health and session statistics only. The simulated Heart Rate / Battery sample services are BLE demo data; drop them for production. |
| HRS-05 Haptic driver, adjustable intensity | partial | DRV2605L + ERM disc (BOM uses an ERM, not an LRA). Stage strengths are fixed (60/80/100 %); the full scale is a build setting. **No runtime intensity setting.** |
| HRS-06 Six-axis IMU | done | 104 Hz, ±4 g, ±500 dps, 50 Hz acquisition |
| HRS-07 Nordic MCU with BLE | done | |
| HRS-08 Li-Po with charger, ≥ 2 h | partial | Hardware present; runtime not measured; firmware does not read battery voltage |
| SRS-01 Distance update ≥ 10 Hz | done | 20 Hz sonar trigger |
| SRS-02 Cue ≤ 200 ms after entering a zone | done by design / unmeasured | Worst case ≈ 145 ms to the DRV2605L command (≤ 50 ms trigger phase + 18 ms sensor + 50 ms second sample for the spike filter + ≤ 25 ms tick), plus motor spin-up. Measure with the Saleae (runbook §1a). |
| SRS-03 Four graded cues, configurable zones | done | Zones over BLE, stored in flash |
| SRS-04 Phone sets zones, intensity, beacon ID | partial | Zones done; **intensity missing** (would need a protocol format change plus a dashboard update); beacon ID n/a |
| SRS-05 IMU suppresses false alerts | deferred | The firmware deliberately never lets the IMU suppress a wall alert; classifier tuning deferred by you |
| SRS-06 Secure DFU over BLE | done | |
| SRS-07 Report version, battery state, session statistics | partial | Version and session statistics done; battery state = USB power present only |
| SRS-08 Driver unit tests in CI; HIL with simulated echo | partial | Pure logic (sonar parser, filter, stages, cues, laps, IMU candidates, packets, telemetry, release checks) unit-tested in CI; the Zephyr I/O drivers (`sonar.c`, `haptic.c`, `swim_imu.c`) and a HIL echo rig are not |

## Second device

The manual needs two devices. The other XIAO in the records (`76048F1047FD964C`)
is on the pre-6.0.0 flash layout with a different signing key (not on this PC).
Moving it to 7.3.0 needs the combined USB image (`00-…-usb-install.uf2`), which
**replaces its bootloader and its trusted key** with `3ca7f11c3ec1e915`. That is
a deliberate one-time migration for you to decide; alternatively build the same
release with that board's own key and `-ExpectKeyFingerprint <its key>`.

## Changed by this audit

- `src/swim_gatt.c`, `src/fleet.c`: passkey builds require authenticated links (SEC-03).
- `tools/build_mvp.py` + CI step: the MVP image (swim + IMU + fleet) is compiled,
  packaged as compile-only and archived (`.hex`, manifest) on every push.
- `fota/build.ps1`: the west-workspace guard checks only the nearest `.west`, as west does.
- DEMO-RUNBOOK.md §1a: Saleae procedure for the sonar and haptic peripherals.

Everything else above that is *missing* or *partial* needs a decision (protocol
change, bootloader change, production hardening) or hardware time, not just code.
