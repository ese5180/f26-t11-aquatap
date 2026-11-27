# AquaTap cloud FOTA variant (Memfault / nRF Cloud)

Cloud integration uses nRF Cloud powered by Memfault, with nRF Connect Device
Manager on the iPhone acting as the Internet-to-BLE gateway. MCUboot, signing,
external-flash staging, the acceptance policy and the watchdog are exactly the
ones of the BLE profile (README.md); this variant only adds the Memfault SDK
and the Memfault Diagnostic Service (MDS) to the application. The fleet
variant (`-Fleet`, FLEET.md) is this plus metrics, reboot reasons, flash
coredumps and the diagnostic GATT service; use it for the fleet check-off.

## Build

Save the project's cloud key in `aquatap_ble/keys/nrf-cloud-project-key.txt`
(32 alphanumeric characters; ignored by Git; format in
`cloud-key.example.txt`). Keep the existing firmware signing key; never upload
the private signing key anywhere.

Without the key, `-AllowPlaceholderCloudKey` builds with the placeholder
`AQUATAP_PLACEHOLDER_PROJECT_KEY`. The manifest and the release folder name
say so; Memfault rejects its uploads, so it **cannot verify live cloud data**.

From the repository root:

```powershell
./aquatap_ble/fota/build.ps1 -Cloud                  # version from aquatap_ble/VERSION (7.0.0)
./aquatap_ble/fota/build.ps1 -Cloud -Version 7.1.0   # explicit version for an OTA release
./aquatap_ble/fota/build.ps1 -Cloud -KeyDirectory ./aquatap_ble/keys/new-xiao-B3E0490E1C63B4D0
```

Outputs are in `aquatap_ble/build-cloud/install/` (the BLE profile uses
`build-fota/`, the fleet variant `build-fleet/`): `00-aquatap-<ver>-usb-install.uf2`,
`01-mcuboot.uf2`, `02-aquatap-<ver>-signed.uf2`, `aquatap-<ver>.signed.bin`,
`aquatap-<ver>.elf` (symbol file), `aquatap-<ver>-dfu.zip` (OTA payload) and
`manifest.json`.
`package.py` checks that the ZIP contains the verified signed image and that
`CONFIG_MEMFAULT_NCS_FW_VERSION` equals the image version, so the cloud
release name and the MCUboot header version cannot drift apart.

The cloud project key is embedded in the firmware for the mobile gateway to
use; it is distinct from the private ECDSA signing key, which stays on the
build PC.

## Hardware and cloud demonstration (not yet verified)

1. Enter USB UF2 mode and copy the cloud build's
   `00-aquatap-<ver>-usb-install.uf2` to the XIAO drive (MCUboot and
   application; required once for a board still on the pre-6.0.0 layout).
2. Connect to `AquaTap-v<ver>` using Device Manager with Internet access. Accept
   Bluetooth pairing; MDS, SMP and the alert level all require the encrypted
   link.
3. Verify cloud OTA support and diagnostic streaming in the app. Allow at least
   one minute for diagnostic data; check the cloud Processing Log and Devices.
4. Upload `aquatap-<ver>.elf` under Symbol Files. This is a symbol file, not
   firmware to install on the board.
5. Build the next version (`-Cloud -Version <next>`), create OTA release
   `<next>` with `aquatap-<next>-dfu.zip` as its payload: hardware version
   `aquatap-xiao-sense`, software type `main`. Upload its `.elf` under Symbol
   Files as well.
6. Activate the release for the device's cohort (normally `default`).
7. In Device Manager: Image -> Check for Updates -> Download -> Start. Use
   **Test and Confirm** (or **Test** to let the firmware confirm itself after
   30 s with a connection), then verify `<next>` is active and confirmed after
   the reboot.
8. Verify BLE LED writes still work and the cloud reports firmware `<next>`.

The cloud-enabled binaries must be verified on the physical XIAO and iPhone
before claiming that cloud delivery has been demonstrated.

Reference: https://academy.nordicsemi.com/courses/nrf-connect-sdk-intermediate/lessons/lesson-9-bootloaders-and-dfu-fota/topic/exercise-6-fota-over-bluetooth-le-via-nrf-cloud/
