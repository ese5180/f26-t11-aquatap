# Known-working baseline: AquaTap 7.2.0 (swim + six-axis IMU)

Recorded 2026-11-27 before the MVP fleet work. The installed board was not
connected during this session, so the installed version below comes from the
team's release record and the 7.2.0 manifest, not from a fresh device read.

| Item | Value |
| --- | --- |
| Git | commit `d005b07` on `feature/swim-sonar-haptics`, tag `aquatap-7.2.0-baseline` |
| Board | Seeed XIAO nRF52840 Sense, USB serial `B3E0490E1C63B4D0` |
| SDK | nRF Connect SDK v3.4.0 (`C:\ncs\v3.4.0`, toolchain `dcbdc366a1`) |
| Image | `7.2.0+0`, variant `ble` (no Memfault/fleet), swim + swim IMU profiles |
| Signing key | fingerprint `3ca7f11c3ec1e915`: the key the board's MCUboot trusts (confirmed from the board's `CURRENT.UF2` on 2026-11-25) |
| Application size | 263,024 B |
| Built by | `work/build_swim_imu.ps1` (Codex session), output `%TEMP%\aq720n` |

## Recovery files

Copied out of `%TEMP%` (which Windows may clean) to
`build/recovery/aquatap-7.2.0-installed/` (ignored by Git):

| File | SHA-256 |
| --- | --- |
| `02-aquatap-7.2.0-signed.uf2` (application only) | `6e628362991e1bf2f2a8ff23b64594f314bf8aaecb45823163b20e8aa1bad9af` |
| `aquatap-7.2.0.signed.bin` (BLE update image) | `cda5b92a2e2844a2f93d3686173757184138cb0fab665ecd8f5ee8c8c25a8c49` |
| `00-aquatap-7.2.0-usb-install.uf2` (MCUboot + app) | `6b043cda4c29dab869765b06b79078663f3a32fed557777dbd58003357a15b8d` |
| `01-mcuboot.uf2` | `79b0dccf1491b5b687ced47851490de8b237b2c1c21edbc52496311fc52865b9` |
| `aquatap-7.2.0.elf` (symbols) | `a6709e84bf8806557983b7733b3461e3a5c2390ebaf885f27a2b72d3b5d5c1aa` |
| `aquatap-7.2.0.config` | `09e416c0e07a6946d5a0f4d2e770235b59048b549085a2e5b498faeb19a00330` |
| `manifest.json` | `66b3fa8ae8e22c739a8ea59ab04d1f397fb407b6b2cafbf9db37d7e3461e863b` |

To return to 7.2.0: double-tap reset, copy `02-aquatap-7.2.0-signed.uf2` to the
`XIAO-SENSE` drive. Over BLE, MCUboot's downgrade prevention refuses 7.2.0 once
7.3.0 is confirmed; USB UF2 writes the primary slot directly and is the
supported way back.

## Hardware assignments (unchanged by the MVP work)

| Function | Pins / bus | Owner |
| --- | --- | --- |
| Sonar (SEN0599 / DYP-L08, UART-controlled) | UART0: D6 TX -> yellow (trigger), D7 RX <- white (frames), 115200 8N1, auto-fallback to 9600 | `src/sonar.c` only |
| Haptic driver DRV2605L (ERM disc) | I2C1: D4 SDA, D5 SCL, address 0x5A, VIN 3V3 | `src/haptic.c` |
| Motor mirror | Blue LED P0.06 | `src/swim.c` |
| IMU LSM6DS3TR-C | internal I2C0 (P0.07/P0.27), 0x6A, 104 Hz, +/-4 g, +/-500 dps, 20 ms acquisition | `src/swim_imu.c` |
| Console, logs, Memfault shell | USB CDC-ACM (not UART0) | Zephyr |

The IMU checkoff profile (`-Imu`, `-LowPower`) uses UART0 and D0-D3 for bench
instrumentation and cannot be combined with `-Swim`; `build.ps1` refuses it.

## Tests at the baseline

`tools/test_swim.py` (23), `tools/test_swim_motion.py` (9), `tools/test_motion.py`
(12), `tools/test_power.py` (8), `tools/check.py` (Python diagnostics/packaging),
dashboard `node --test tests/*.test.mjs` (23).
