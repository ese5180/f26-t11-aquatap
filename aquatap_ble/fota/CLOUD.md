# AquaTap cloud FOTA demo

Cloud integration uses nRF Cloud powered by Memfault, with nRF Connect Device
Manager on the iPhone acting as the Internet-to-BLE gateway. MCUboot, signing,
and external-flash staging use the existing FOTA layout.

## Build

Save the project's cloud key in `aquatap_ble/keys/nrf-cloud-project-key.txt`.
The build reads it into ignored generated configuration. Keep the existing
firmware signing key; never upload the private signing key.

From the repository root:

```powershell
./aquatap_ble/fota/build.ps1 -Version 3
./aquatap_ble/fota/build.ps1 -Version 4
```

Outputs are in `aquatap_ble/build-cloud/install/`. The original v1/v2 output
directory is separate. Both cloud versions retain BLE Immediate Alert LED control.

## Hardware and cloud demonstration (not yet verified)

1. With the existing MCUboot installed, enter USB UF2 mode and copy
   `02-aquatap-v3-signed.uf2` to the XIAO drive. Only v3 is USB-installed.
2. Connect to `AquaTap-OTA-v3` using Device Manager with Internet access.
   Accept Bluetooth pairing. MDS requires encryption (Just Works pairing).
3. Verify cloud OTA support and diagnostic streaming in the app. Allow at least
   one minute for diagnostic data; check the cloud Processing Log and Devices.
4. Upload `aquatap-v3.elf` under Symbol Files. This is a symbol file, not firmware
   to install on the board.
5. Create OTA release `4.0.0`. Add `aquatap-v4-dfu.zip` as its OTA payload:
   hardware version `aquatap-xiao-sense`, software type `main`.
   Upload `aquatap-v4.elf` under Symbol Files as well.
6. Activate the release for the device's cohort (normally `default`).
7. In Device Manager: Image -> Check for Updates -> Download -> Start.
   Use Test and Confirm, then verify v4 is active and confirmed after reboot.
8. Verify BLE LED writes still work and cloud reports firmware `4.0.0`.

The cloud project key is embedded in firmware for the mobile gateway to use;
it is distinct from the private ECDSA signing key, which stays on the build PC.
The cloud-enabled binaries must be verified on the physical XIAO and iPhone
before claiming that cloud delivery has been demonstrated.

Reference: https://academy.nordicsemi.com/courses/nrf-connect-sdk-intermediate/lessons/lesson-9-bootloaders-and-dfu-fota/topic/exercise-6-fota-over-bluetooth-le-via-nrf-cloud/
