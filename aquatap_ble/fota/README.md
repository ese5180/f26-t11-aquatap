# AquaTap secure firmware update (FOTA) profile

MCUboot + signed application on the Seeed XIAO nRF52840 Sense, with the
stock Adafruit UF2 loader and S140/MBR preserved, updates over BLE
(MCUmgr SMP) staged in the external QSPI flash, and a supervised application
that confirms or reverts an update on its own. The fleet variant adds
Memfault metrics, reboot reasons and flash-backed coredumps
([FLEET.md](FLEET.md)); the cloud variant adds nRF Cloud OTA only
([CLOUD.md](CLOUD.md)). All variants share one flash layout and one
bootloader build.

Everything in this directory was compile-verified for `xiao_ble/nrf52840/sense`
with nRF Connect SDK v3.4.0 (BLE, cloud, fleet and passkey variants, the
plain bench build, and a lower-version test image), the decision logic has
host unit tests (`aquatap_ble/tests/fw_policy`, 31 cases) and the packaging
checks have theirs (`fota/tests`, 22 cases). **The hardware test procedure in
§8 has not been run yet** on this version; what has been observed on the
boards is recorded in the main README and in FLEET.md.

## 1. Boot chain and memory map

```
reset -> MBR/S140 (stock) -> UF2 loader @0xf4000 (stock) -> MCUboot @0x27000 -> AquaTap @0x37000
```

| Region | Start | Size | Device | Role |
|---|---|---|---|---|
| S140 / MBR | `0x00000` | 156 KiB | internal | stock, untouched |
| MCUboot | `0x27000` | 64 KiB | internal | 38.0 KB used |
| Slot 0, primary | `0x37000` | 660 KiB | internal | running application (240 KB BLE / 300 KB fleet signed image + 2 KB swap trailer) |
| Crash storage | `0xdc000` | 64 KiB | internal | Memfault flash coredump (fleet variant); untouched by swaps |
| Settings (NVS) | `0xec000` | 32 KiB | internal | BLE bonds, identity |
| UF2 loader | `0xf4000` | 48 KiB | internal | stock, untouched (physical recovery) |
| Slot 1, secondary | `0x00000` | 660 KiB | QSPI P25Q16H | staged update / rollback image |
| Swap scratch | `0xb5000` | 4 KiB | QSPI P25Q16H | MCUboot scratch sector |
| Retained RAM | `0x2003fc00` | 1 KiB | SRAM | health record, survives warm resets |

Both slots have 165 sectors of 4 KiB; MCUboot sizes its swap status area from
the devicetree (`CONFIG_BOOT_MAX_IMG_SECTORS_AUTO`, log line
"Calculated maximum number of sectors: 165"). `dts/retained_ram.dtsi` takes the
top 1 KiB out of `sram0` for the application *and* MCUboot, so neither image
can clobber the record. Layout: `partitions.overlay`.

This is the layout that was hardware-verified as "v6" on XIAO
`B3E0490E1C63B4D0` (FLEET.md). Boards installed with the earlier 724 KiB
slots (XIAO `76048F1047FD964C`, running 5.0.0) must take MCUboot and the
application together over USB once (`00-aquatap-<ver>-usb-install.uf2`):
the swap trailer sits at the end of the slot, so an application built for
this layout would write its "confirmed" flag where the old bootloader never
looks, and the old bootloader would revert it. After that one USB step,
BLE updates work normally.

## 2. What protects what

| Requirement | Mechanism | Where |
|---|---|---|
| SEC-01 only signed images install or boot | ECDSA P-256 signature checked by MCUboot on every boot (`CONFIG_BOOT_VALIDATE_SLOT0`) and before every swap; CC310 hardware crypto. Each board trusts the key its MCUboot was installed with (`keys/` holds one directory per board). | `sysbuild.conf`, `mcuboot.conf`, `build.ps1 -KeyDirectory` |
| SEC-02 no downgrade | **Bootloader:** `CONFIG_MCUBOOT_DOWNGRADE_PREVENTION` erases a staged image whose `major.minor.revision` is lower than the running one instead of swapping it (TEST and PERM swaps only; a REVERT is never blocked). **Application:** the SMP upload hook rejects a lower version at the first chunk with image-group error `CURRENT_VERSION_IS_NEWER`, so the phone gets an immediate, explicit error. Build numbers do not take part in ordering (MCUboot default); equal versions are accepted (bench re-installs), `CONFIG_AQUATAP_DFU_ALLOW_SAME_VERSION=n` makes the device stricter. | `mcuboot.conf`, `src/fw_update.c`, `src/fw_policy.c` |
| SEC-03 pairing | The SMP characteristic (`CONFIG_MCUMGR_TRANSPORT_BT_PERM_RW_ENCRYPT`), the alert level (`CONFIG_BT_IAS_SEC_ENC`) and the fleet diagnostic characteristic require an encrypted link. Pairing is LE Secure Connections only (`CONFIG_BT_SMP_SC_PAIR_ONLY`), Just Works because the wearable has no display. `build.ps1 -Passkey <code>` switches to Passkey Entry with a fixed code (`security-passkey.conf`): the bond becomes *authenticated* and the characteristics require it. | `app.conf`, `prj.conf`, `src/fleet.c` |
| Rollback target intact | While the running image is unconfirmed, slot 1 holds the only copy of the previous firmware; uploads are refused (SMP `EBUSY`) until the trial is confirmed or reverted. | `src/fw_policy.c` |
| Phone cannot be lied to | `CONFIG_MCUBOOT_BOOTLOADER_NO_DOWNGRADE` reports "no-downgrade" through the SMP bootloader-info command; DIS Firmware Revision and the advertised name `AquaTap-v<ver>` carry the version signed into the header; `package.py` refuses to package an image whose header, DIS string or security configuration do not match. | `app.conf`, `src/ble_peripheral.c`, `package.py` |

Not provided: an immutable root of trust (the UF2 loader can replace MCUboot
over USB; SEC-04 debug lockdown is a production step), encryption of the
image at rest (signed, not encrypted), and MCUboot serial recovery.

## 3. Trial, confirm, revert

MCUboot swaps a staged image in on the next reset and, unless the image is
confirmed before the following reset, swaps the previous one back. The
application does not leave that decision to the phone:

```
boot ──► self-tests ──► BLE up ──► connection ──► 30 s uptime ──► boot_write_img_confirmed()
   │          │                                                 (CONFIG_AQUATAP_ACCEPT_MIN_UPTIME_S)
   │          └── failed ───────────────────────────────────────► reboot now ─► MCUboot reverts
   └── 600 s without meeting the criteria (CONFIG_AQUATAP_ACCEPT_DEADLINE_S) ► reboot ─► MCUboot reverts
```

* A **connection** is required by default (`CONFIG_AQUATAP_ACCEPT_REQUIRE_BLE_CONNECTION`):
  it proves radio, host stack and the SMP path of the new image, i.e. that
  the next update is still possible.
* Any **watchdog, fault or lockup reset** of an unconfirmed image reverts it
  by MCUboot's own rules (the trailer says "test", image_ok is not set).
* A **first installation over USB** has nothing to revert to
  (`mcuboot_swap_type() != REVERT`): it is confirmed after self-tests, BLE
  and 30 s, never rebooted for it.
* The phone may still confirm first (nRF Connect Device Manager "Test and
  Confirm"); the firmware then simply sees a confirmed image. To exercise the
  firmware's own decision, use the "Test" mode without the confirm step.

Decision table: `src/fw_policy.c:fw_policy_acceptance()`, tests
`tests/fw_policy/src/main.c` (suite `fw_policy_accept`).

## 4. Watchdog and supervision (`src/sys_health.c`)

* **Hardware watchdog**, one channel, 10 s (`CONFIG_AQUATAP_WDT_TIMEOUT_MS`),
  runs while the CPU sleeps, pauses under a debugger.
* **Program-flow supervision**: the supervisor (system work queue, 1 s) feeds
  the watchdog only while every checkpoint is fresh: the main loop every
  5 s, and a **BLE controller liveness probe** (HCI `Read BD_ADDR`, every
  10 s, answered by the link layer) every 30 s. A stuck thread, a blocked
  work queue or a hung controller all end in a watchdog reset even while the
  rest of the system is alive. An overdue checkpoint is logged once
  ("checkpoint 'ble' overdue").
* **Breadcrumbs** in retained RAM, written right before any deliberate or
  impending reset: SMP reset request, fleet `REBOOT` command, acceptance
  revert, fatal error (`k_sys_fatal_error_handler` is overridden: record,
  then reset instead of halting), watchdog pre-timeout interrupt (two 32 kHz
  cycles before the reset, with the mask of overdue checkpoints), self-test
  failure.
* **Reset classification** at every boot from `hwinfo` plus the breadcrumb:
  power-on, pin, debugger, software (requested / unattributed), watchdog,
  lockup, fatal error. The reset register is captured at `PRE_KERNEL_1`,
  before Memfault reads and clears it in the fleet variant, and the
  breadcrumb takes precedence, so classification works even if the stock
  loader clears `RESETREAS` (unverified, see §8). In the fleet variant
  Memfault's own verdict is consulted as well: a reboot it records as
  unexpected (its fault handler saves the coredump and resets before our
  breadcrumb could be written, e.g. the fleet `CRASH` assertion) counts as a
  fatal-error reset.
* **Restart limit**: consecutive *abnormal* resets of the same image are
  counted in the CRC-protected retained record. At 3
  (`CONFIG_AQUATAP_RESTART_LIMIT`) the firmware starts in **safe mode**:
  advertises as `AquaTap-v<ver>-SAFE`, keeps BLE + SMP (so a fix can be
  installed) and the alert service, mutes the simulated demo services,
  supervises only the main loop. 10 min of healthy running
  (`CONFIG_AQUATAP_HEALTHY_UPTIME_S`) or a power cycle clears the count. If
  Bluetooth itself cannot start in safe mode, the LED blinks 3× every 2 s
  instead of reset-looping. Note for the fleet check-off: three deliberate
  `CRASH` commands within ten minutes put the device in safe mode by design.
* **Start-up self-tests** (bounded, a few ms): watchdog running (register
  read-back), retained RAM read-back, alert output GPIO, settings backend,
  internal flash (slot 0), external QSPI (slot 1 and scratch readable: no
  QSPI means no update can be staged), running image header readable.
  Failures are logged as a list ("self-test FAILED: ext-flash") and feed the
  acceptance decision.
* **MCUboot feeds the watchdog** during erase and copy loops
  (`CONFIG_BOOT_WATCHDOG_FEED`): the nRF52 WDT keeps running through the soft
  reset that starts a swap. A swap of a 240-300 KB image takes roughly a
  minute; the longest unfed stretch (image validation, about 2 s) is well
  inside 10 s. The next application instance inherits the running WDT
  configuration (registers are locked until a hardware reset); it detects
  that, logs it, and feeds it. Keep one channel and the same timeout across
  releases.

## 5. Versioning

`aquatap_ble/VERSION` is the single source of truth (`7.0.0+0` today, the
successor of the hardware-verified `6.0.0` fleet build). Zephyr derives
`CONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION` (what MCUboot compares),
`CONFIG_BT_DIS_FW_REV_STR` (what the phone reads) from it, `build.ps1` passes
the same `major.minor.revision` to Memfault (`CONFIG_MEMFAULT_NCS_FW_VERSION`,
the cloud release name), and the firmware reads its own header at boot for
the log and the advertised name. Rules:

* every release that must install over the previous one needs a higher
  `major.minor.revision`; `VERSION_TWEAK` (build number) does not order images;
* `build.ps1 -Version x.y.z` overrides for *test* images (for the
  downgrade-rejection test below) without editing the file;
* `package.py` refuses a package whose header or DIS string disagree with
  the requested version.

## 6. Build

Windows PowerShell, nRF Connect SDK v3.4.0 at `C:\ncs\v3.4.0` (override with
`-Sdk`/`-Toolchain`). If the compiler fails on path length, copy the
repository to a short path such as `C:\ncs\tmp` and build from there.

```powershell
./aquatap_ble/fota/build.ps1                          # BLE variant, version from VERSION -> aquatap_ble/build-fota/install
./aquatap_ble/fota/build.ps1 -Fleet                   # fleet variant (FLEET.md)      -> aquatap_ble/build-fleet/install
./aquatap_ble/fota/build.ps1 -Cloud                   # cloud OTA only (CLOUD.md)     -> aquatap_ble/build-cloud/install
./aquatap_ble/fota/build.ps1 -Version 6.9.0           # lower-version test image for the rejection test
./aquatap_ble/fota/build.ps1 -Passkey 482913          # authenticated pairing variant
./aquatap_ble/fota/build.ps1 -KeyDirectory ./aquatap_ble/keys/new-xiao-B3E0490E1C63B4D0   # the second board's key
./aquatap_ble/fota/build.ps1 -Pristine                # clean rebuild
```

Signing keys live under `aquatap_ble/keys/` (ignored by Git): the original
board's `aquatap-signing.pem` and `new-xiao-B3E0490E1C63B4D0/aquatap-signing.pem`
for the second board. The script refuses to build without the selected key
and never generates one for an update; `-NewKey` creates one only for a board
that will get a fresh MCUboot over USB. Back the keys up and share them
privately with whoever signs updates. A board whose MCUboot was installed
with another key can only be recovered over USB.

Outputs (`build-<variant>/install/`):

| File | Use |
|---|---|
| `00-aquatap-<ver>-usb-install.uf2` | MCUboot + application in one UF2: first installation, and the move onto this flash layout |
| `01-mcuboot.uf2` | MCUboot alone (after a `mcuboot.conf` change on a board already on this layout) |
| `02-aquatap-<ver>-signed.uf2` | application alone, USB UF2 |
| `aquatap-<ver>.signed.bin` | application, BLE update with nRF Connect Device Manager |
| `aquatap-<ver>-dfu.zip`, `aquatap-<ver>.elf` | cloud/fleet: OTA payload and symbol file |
| `manifest.json` | versions, SHA-256 of every file, signing-key fingerprint, configuration evidence |

`package.py` validates before copying: imgtool signature, header version, DIS
string, image + trailer fits the slot, every UF2 block inside its partition,
and the security configuration (`MCUBOOT_DOWNGRADE_PREVENTION`,
`BOOT_VALIDATE_SLOT0`, `BOOT_WATCHDOG_FEED`, encrypted/authenticated SMP and
IAS, watchdog, hooks; the unprotected `*_PERM_RW` and `IAS_SEC_NONE` are
refused). For the fleet variant it also runs `diagnostics.py` on the
generated devicetrees and linker maps (coredump partition exact and untouched
by any other partition, Nordic flash backend linked, Memfault reboot-info RAM
above MCUboot's RAM). Keep `manifest.json` with the check-off evidence.

Tests (any host with the NCS workspace):

```
west build -b native_sim/native/64 <repo>/aquatap_ble/tests/fw_policy -d build-tests
./build-tests/fw_policy/zephyr/zephyr.exe                 # 31 policy tests
python -m pytest <repo>/aquatap_ble/fota/tests            # 22 packaging / diagnostics tests
```

## 7. Installation

1. Build for the target board's key. Disconnect the phone. Double-tap the
   XIAO reset button to mount the UF2 drive; copy
   `00-aquatap-<ver>-usb-install.uf2`; wait for the drive to disappear. If
   the copy is interrupted (observed once on the v6 install), repeat it.
2. Open the USB serial console (115200 8N1; the XIAO enumerates a CDC ACM
   port; the fleet variant presents the Memfault shell on it). Expected within
   a second of boot:

   ```
   *** Booting AquaTap wearable v7.0.0 - <commit> ***
   <inf> sys_health: reset: software (unattributed) (hwinfo 0x00000002, breadcrumb 0/0x00000000), boot #1 of image 0x07000000, abnormal in a row: 0
   <inf> aquatap: AquaTap 7.0.0+0 starting (image 7.0.0+0)
   <inf> sys_health: self-test passed (wdt 10000 ms)
   <inf> fw_update: image 7.0.0+0, NOT confirmed, next-reset swap type 1
   <inf> ble: Bluetooth initialized
   <inf> ble: advertising as "AquaTap-v7.0.0"
   <inf> fw_update: image 7.0.0 unconfirmed with no rollback image: confirming after self-test pass and 30 s uptime
   <inf> fw_update: acceptance criteria met after 30 s: image 7.0.0 confirmed
   ```
3. Connect with nRF Connect for Mobile; write `01`/`00` to `1802`/`2A06`
   (Immediate Alert). The first write triggers the pairing prompt: accept.
   The LED follows. Read Device Information → Firmware Revision `7.0.0+0`.
4. nRF Connect Device Manager → Image → read image state: slot 0 `7.0.0`,
   Bootable, Confirmed, Active.

## 8. Hardware acceptance tests (to run and record)

Capture the serial log and Device Manager screenshots for each. Steps marked
*evidence* are what the check-off needs. Build the update images with the
same `-KeyDirectory` as the board under test.

| # | Test | Steps | Expected / evidence |
|---|---|---|---|
| T1 | Clean install | §7 | log lines above; DIS `7.0.0+0`; image state Confirmed |
| T2 | Update, phone confirms | bump `VERSION` to 7.0.1, build; Device Manager: upload `aquatap-7.0.1.signed.bin`, mode **Test and Confirm**; keep power on through upload, reset, reconnect | log: `upload 7.0.1+0 ... accept`, `upload complete`, `reset requested over SMP`; after ~1 min swap: boot log `reset: software (requested)`, `image 7.0.1+0, NOT confirmed, next-reset swap type 4 (trial boot)`, then `image confirmed by the client`; image state 7.0.1 Confirmed Active, slot 1 = 7.0.0; `boot #` keeps counting |
| T3 | Update, firmware confirms itself | as T2 but mode **Test** only; after the reboot reconnect with Device Manager (or nRF Connect) and wait | log `image 7.0.1 on trial: confirm after ... 30 s uptime; revert at 600 s` then `acceptance criteria met after 3x s: image 7.0.1 confirmed`; image state Confirmed without pressing Confirm |
| T4 | Automatic revert | upload the next version in **Test** mode, let it reset, then do **not** connect for 10 min | at 600 s: `trial image ... rejected (cause 3): resetting so MCUboot reverts`; after the swap the previous version boots with `reset: software (requested)`; image state shows the previous version Active and Confirmed |
| T5 | Revert on crash | needs a deliberately faulty test build (e.g. `CONFIG_AQUATAP_CP_MAIN_INTERVAL_MS=1000` plus a `k_sleep(K_SECONDS(3))` added to the main loop); install in Test mode | watchdog reset within 10 s (`reset: watchdog [ABNORMAL]`, breadcrumb detail = overdue mask) followed by MCUboot reverting to the previous image |
| T6 | Downgrade rejected by the application | build `-Version 6.9.0`, upload `aquatap-6.9.0.signed.bin` | Device Manager error on the first chunk; log `upload 6.9.0+0 ... reject: downgrade` |
| T7 | Downgrade rejected by MCUboot | the application hook (T6) must be bypassed: build a one-off firmware with `CONFIG_AQUATAP_FOTA=n` added to `app.conf` (keeps SMP, drops the admission hook), install it, upload `aquatap-6.9.0.signed.bin`, mark it **Test**, reset | MCUboot has no console on the XIAO, so the evidence is behavioural: the device comes back on the same version (`reset: software (unattributed)`, since that build has no reset hook), and Device Manager shows slot 1 empty (erased by downgrade prevention) instead of 6.9.0 |
| T8 | Wrong key | sign a build with a different key (`imgtool.py keygen` elsewhere; `imgtool.py sign --key other.pem ...`), upload, test, reset | MCUboot refuses the image and erases slot 1; device returns on the current version; the staged slot shows empty |
| T9 | Corrupted image | flip a byte in the middle of `aquatap-<ver>.signed.bin` (not the header), upload, test, reset | as T8 |
| T10 | Interrupted transfer | start an upload, walk out of range or kill the app mid-way; reconnect | log `disconnected, reason 0x08 ...` while the main loop and supervisor keep running (no reset); the device stays connectable; a new upload logs `upload started` again and either restarts from offset 0 or resumes when the client sends the same image hash |
| T11 | Power cycle after update | after T2/T3, unplug and replug | same version boots, `reset: power-on`, record reinitialised (`abnormal in a row: 0`), DIS unchanged |
| T12 | Pairing enforcement | from a fresh phone (bond forgotten), write Alert Level or open Device Manager without pairing | the stack demands encryption; iOS shows the pairing prompt; cancelling it leaves the write rejected (insufficient encryption) |
| T13 | Trial blocks new uploads | during T3's trial (before confirmation) start another upload | Device Manager error (busy); log `reject: running image not confirmed` |
| T14 | Safe mode | with the faulty build of T5 **confirmed** (Test and Confirm), let it watchdog-reset 3 times (or, fleet variant, write `CRASH` three times) | third boot logs `-> SAFE MODE`, advertises `AquaTap-v<ver>-SAFE`; upload a good image in Test mode and confirm it is accepted |
| T15 | Retained RAM and RESETREAS through the stock loader | compare `hwinfo 0x...` in the boot log after a watchdog reset (T5) and after an SMP reset; watch `boot #N` across soft resets | `boot #` increments on every soft reset (the UF2 loader leaves the retained record alone; a CRC failure would restart it at 1), and the classification is right whether or not the loader clears the reason register (watchdog / software (requested)) |
| T16 | Fleet crash classification | fleet variant: write `CRASH` once (FLEET.md) | next boot logs `Memfault reports an unexpected reboot (reason 0x8001)` and `reset: fatal error [ABNORMAL]`; `abnormal in a row: 1`; the coredump is pending per FLEET.md |

Known unknowns to settle on hardware: whether the Adafruit loader clears
`RESETREAS` (T15); the exact swap duration with the watchdog running (T2,
expect about 60 s with no reset in between); iOS behaviour when the SMP
characteristic demands encryption before the first pairing (T12).

## 9. Files

| File | Purpose |
|---|---|
| `partitions.overlay` | flash layout (incl. crash storage) + retained RAM, shared by application and MCUboot |
| `app.overlay`, `mcuboot.overlay` | select the code partition for each image |
| `app.conf` | QSPI, SMP over BLE, hooks, security permissions |
| `mcuboot.conf` | QSPI, slot-0 validation, downgrade prevention, watchdog feed |
| `sysbuild.conf` | MCUboot enabled, ECDSA P-256, swap-scratch, key file |
| `security-passkey.conf` | optional authenticated pairing |
| `cloud.conf`, `CLOUD.md` | nRF Cloud / Memfault OTA variant |
| `fleet.conf`, `FLEET.md` | fleet variant: metrics, reboot reasons, flash coredumps, diagnostic service, USB shell |
| `diagnostics.py`, `tests/` | generated-artifact checks for the fleet variant and their unit tests |
| `build.ps1`, `package.py` | build, validate, package |
| `../src/fw_policy.[ch]` | decision logic (host-tested) |
| `../src/fw_update.c` | image identity, acceptance, SMP admission hooks |
| `../src/sys_health.c` | reset cause, retained record, watchdog, self-tests, safe mode |
| `../src/ble_peripheral.c` | advertising (with restart), services, pairing callbacks, liveness probe |
| `../src/fleet.c` | fleet metrics and diagnostic characteristic (METRICS / REBOOT / CRASH) |
| `../tests/fw_policy` | ztest unit tests for the policy |
