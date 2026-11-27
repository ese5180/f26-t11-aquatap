# AquaTap 7.3.0 release record (swim + IMU + signed OTA + Memfault)

| | |
| --- | --- |
| Release class | **installable** (signed with the key the target board trusts) |
| Cloud project key | **PLACEHOLDER** (`AQUATAP_PLACEHOLDER_PROJECT_KEY`): Memfault rejects uploads from this image, so it **cannot verify live cloud data**. Rebuild with the real key before the cloud demo. |
| Image version | `7.3.0+0` (above the installed `7.2.0+0`; MCUboot downgrade prevention allows it) |
| Variant | `fleet` + `swim` + swim IMU (`build.ps1 -Swim -Fleet`) |
| Target board | XIAO nRF52840 Sense `B3E0490E1C63B4D0` |
| Signing key | fingerprint `3ca7f11c3ec1e915` = the key in the board's MCUboot (read from the board's `CURRENT.UF2`, 2026-11-25; also the key of the 7.0.x and 7.2.0 release records). The build used the key file from the 2026-11-14 closed-loop workspace. **No key was generated or replaced.** |
| SDK | nRF Connect SDK 3.4.0 (lts), toolchain `dcbdc366a1` |
| Source | base commit `d005b07` (tag `aquatap-7.2.0-baseline`) + uncommitted MVP changes on `feature/mvp-swim-fleet`; `aquatap_ble/` tree `34210c5e85a26031a5a91f3c6dfada744e90534f` (`src/` tree `621c50b2af5e93578ffda2c555a379843edc0178`). Commit this state and `git rev-parse HEAD:aquatap_ble` reproduces the tree hash. No firmware input changed after the build started. |
| Built | 2026-11-27, `C:\ncs\tmp\aq730-fleet-swim` (outside `%USERPROFILE%`, see below) |
| Size | application 325,372 B; signed image 325,523 B + 2,028 B trailer = 48.5 % of the 660 KiB slot; RAM 83,152 B (31.8 %) |

Staged files: `build/releases/aquatap-7.3.0-fleet-swim-placeholder-cloud-key/`
(ignored by Git; keep a copy with the demo evidence).

| File | Use | SHA-256 |
| --- | --- | --- |
| `aquatap-7.3.0.signed.bin` | BLE update with nRF Connect Device Manager (*Test and Confirm*) | `ef33c133111a2f8b7a76361f70535bf234fb3890fd672176edfe13f9b149d24a` |
| `aquatap-7.3.0-dfu.zip` | Memfault OTA release payload (needs the real project key to be useful) | `af694b276354fa7a2d37b355829b7edebb4d66b01e3241a76538335778a039a9` |
| `aquatap-7.3.0.elf` | Memfault *Symbol Files* (coredump decoding); not firmware | `92647a03cd79ffe27071f3f2696748221cd1b91cfe16c24c5f52546ec60270ce` |
| `02-aquatap-7.3.0-signed.uf2` | USB install of the application only (double-tap reset) | `4c2fb2df89c101dc9521ad535b4ab64b30eb11732402c14f1964f828f14f8e60` |
| `usb-recovery-only/00-aquatap-7.3.0-usb-install.uf2` | Recovery: MCUboot + application | `75ebf33137f7b7ab7fb6e4bb8ff939bca6844d7edb3441c77fff6f689313f0fe` |
| `usb-recovery-only/01-mcuboot.uf2` | Recovery: MCUboot only | `41bf3aff43121e8a618514383c6f2ef997db2fcc1f1a90cf1fadd2d71614b8d9` |
| `manifest.json` | versions, hashes, build configuration, prerequisites | (see `SHA256SUMS` for the files it lists) |

Verify on any machine: `sha256sum -c SHA256SUMS` in the release folder.

## What `package.py` checked (automatically, at packaging)

- `imgtool verify` with the signing key: signature valid; header version `7.3.0+0`.
- `CONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION`, DIS firmware revision and
  `CONFIG_MEMFAULT_NCS_FW_VERSION` all equal the image version.
- Signed image + swap trailer fit the 660 KiB primary slot.
- UF2 blocks stay inside the MCUboot / slot-0 address ranges.
- Security configuration: SMP and Immediate Alert over encrypted links only,
  LE Secure Connections only, MCUboot swap-with-scratch, slot-0 validation,
  downgrade prevention, watchdog feed in MCUboot.
- Fleet: coredump flash partition untouched by swaps, reboot-info placement.
- Swim: distances ordered and in range, IMU six-axis runtime configuration,
  IMU checkoff profile absent (UART0 belongs to the sonar).
- Cloud key: placeholder detected and labelled; a real key is never written to
  the manifest.
- Signing-key fingerprint equals the expected board key (`--expect-key-fingerprint`).

The release's recovery bootloader is a fresh build of the same configuration and
trusts the same key; it is **not byte-identical** to the bootloader on the board
(an earlier build). An OTA update never rewrites the bootloader.

## Installation prerequisites

1. Board on the 165-sector MCUboot layout, trusting key `3ca7f11c3ec1e915`
   (true for `B3E0490E1C63B4D0`). For any other board, check its key first:
   double-tap reset, copy `CURRENT.UF2`, compare the embedded key.
2. Installed version below 7.3.0 (it is 7.2.0).
3. One BLE connection at a time: disconnect the browser dashboard before
   Device Manager connects (docs/mvp/TELEMETRY.md).

### Over BLE (the OTA demonstration)

1. Device Manager → connect `AquaTap-v7.2.0` → pair → *Image*: screenshot slot 0
   `7.2.0` *Active, Confirmed*.
2. *Upload* `aquatap-7.3.0.signed.bin`, mode **Test and Confirm** (or *Test*;
   the firmware then confirms itself after ≥ 30 s of healthy running with a BLE
   connection, otherwise reverts by itself within 10 min).
3. After the swap: slot 0 `7.3.0` *Active, Confirmed*, slot 1 `7.2.0`; name
   `AquaTap-v7.3.0`. Screenshot. Reconnect the dashboard.

### Over USB (fallback)

Double-tap reset → copy `02-aquatap-7.3.0-signed.uf2` to `XIAO-SENSE`.
Back to 7.2.0: copy `build/recovery/aquatap-7.2.0-installed/02-aquatap-7.2.0-signed.uf2`
the same way (BLE refuses the downgrade by design).

## Building it again

```powershell
./aquatap_ble/fota/build.ps1 -Swim -Fleet `
    -KeyDirectory C:\Users\jimde\Documents\Codex\2026-11-14\new-chat\work\aquatap-closed-loop\aquatap_ble\keys `
    -ExpectKeyFingerprint 3ca7f11c3ec1e915 -Release -AllowPlaceholderCloudKey `
    -BuildDirectory C:\ncs\tmp\aq730-fleet-swim
```

With the real Memfault key: save it as `nrf-cloud-project-key.txt` in the key
directory (or `-CloudKeyFile <path>`), drop `-AllowPlaceholderCloudKey`, and
use a higher version (`-Version 7.3.1`, or bump `aquatap_ble/VERSION`) so the
board accepts it as an update over 7.3.0.

**Fleet/cloud builds must not live under `C:\Users\jimde`.** A stray west
workspace at `C:\Users\jimde\.west` (manifest `zephyr/west.yml`) encloses that
folder; Memfault's build-metadata step then asks *that* workspace for its
projects and fails with `WinError 267`. `build.ps1` now stops early with this
explanation. Deleting or moving `C:\Users\jimde\.west` also fixes it, but it may
belong to another project, so it was left alone.

## Compile-only versus installable

- **Installable**: `build.ps1 … -ExpectKeyFingerprint <board key> -Release`;
  `manifest.json` says `"release_class": "installable"`; staged under
  `build/releases/`.
- **Compile-only**: anything built without `-ExpectKeyFingerprint` (CI uses
  `tools/build_imu.py --test-key`; local test builds used `build/compile-only-key`).
  Their manifests say `"release_class": "compile-only"`, `-Release` refuses
  them, and they stay in their build directories. Never install them: the board
  would refuse an image signed with another key.

## Missing credentials and material

| Item | State | Effect |
| --- | --- | --- |
| Memfault project key | **not supplied** (placeholder in this release) | No live cloud metrics, coredump upload or cloud OTA until rebuilt with the key |
| Signing key `3ca7f11c3ec1e915` | present locally (not in Git) | Releases can be signed |
| Second board's key / install record | not available in this session | Second device outstanding |
