# Experimental XIAO USB installation of MCUboot

The user confirmed `AquaTap-OTA-v1` advertises after USB installation.
The user subsequently demonstrated the BLE transfer and image swap: Device
Manager reported version 2.0.0 in slot 0 with Bootable, Confirmed, Active flags,
and version 1.0.0 in slot 1. Power-cycle persistence and failure/rollback tests
remain unverified.
The user also verified an SMP echo response in Device Manager. The first upload
attempt failed before transfer with an MTU of 62 bytes (minimum 73). The profile
now requests ATT MTU 247 with 251-byte ACL buffers, matching Nordic's OTA sizing.
Install the rebuilt signed v1 UF2 once to update the receiving transport, then
use the rebuilt v2 BIN for the BLE retry. Existing MCUboot does not need reflashing.
The explicitly named corrected files in `build-fota/install/` are
`02-aquatap-v1-mtu247-signed.uf2` (USB) and
`aquatap-v2-mtu247.signed.bin` (phone/BLE). Transfer the new BIN to the phone;
an older saved attachment will still contain the original configuration.
This profile preserves the stock UF2 loader and S140/MBR; it does not replace them.
It is separate from the working `build/` BLE demo.

## Build

Run `./fota/build.ps1` in PowerShell. Defaults target local NCS 3.4.0.
The first run creates `keys/aquatap-signing.pem`; subsequent builds reuse it.
Keep this private key backed up and distribute it privately to teammates who
must sign updates. It is excluded from Git. Do not regenerate it for an update
to a board whose MCUboot already trusts the old key.

## Memory layout

| Region | Start | Size | Location |
|---|---|---|---|
| Existing S140 / MBR | 0x00000 | 0x27000 | Internal, preserved |
| MCUboot | 0x27000 | 0x10000 | Internal |
| Signed primary application | 0x37000 | 0xb5000 | Internal |
| Existing settings | 0xec000 | 0x8000 | Internal |
| Existing UF2 loader | 0xf4000 | 0xc000 | Internal, preserved |
| Downloaded image | 0x00000 | 0xb5000 | External QSPI |
| Swap scratch | 0xb5000 | 0x1000 | External QSPI |

Boot flow: stock bootloader -> MCUboot at 0x27000 -> signature validation ->
AquaTap at primary slot. The running app downloads updates through MCUmgr SMP
over BLE into external flash. MCUboot performs swap using scratch on reboot.
An image marked for test remains unconfirmed until explicitly confirmed from
the phone; rebooting it without confirmation should revert it. This behavior
must be tested. A hung app requires reset; no watchdog is configured here.

The demo permits SMP without BLE pairing. ECDSA signing authenticates firmware,
but this is not a production access-control design. Physical USB recovery can
replace the MCUboot stage, so do not claim an immutable root of trust.

## Acceptance tests still required

- Boot signed v1 after USB installation; connect and exercise the LED.
- Transfer signed v2 with nRF Connect Device Manager over BLE; test, reboot,
  reconnect, check version, then confirm.
- Test an unconfirmed image and reset again to verify reversion.
- Reject an image signed with a different key and a corrupted image.
- Interrupt transfer and verify the existing firmware remains usable.
- Power-cycle after a successful update to check the stock-loader chain.

Initial flash files must be checked for address ranges and valid signatures
before installation. Do not flash a generic MCUboot image linked at address zero.
The ordinary app `zephyr.uf2` is not a substitute for its signed image.

## First installation after package validation

The build script verifies the signed application using imgtool, checks every
UF2 block against its assigned partition, and places the installation files in
`build-fota/install/`. It never flashes a board.

1. Disconnect the phone. Double-tap XIAO reset to enter its existing UF2 drive.
2. Copy only `01-mcuboot.uf2` onto the drive and wait for it to disconnect.
   No BLE advertising is expected yet because the signed app is not installed.
3. Double-tap reset again, then copy `02-aquatap-v1-signed.uf2` onto the drive.
4. Scan for `AquaTap-OTA-v1` and verify the existing LED control.
5. Use nRF Connect Device Manager to read image state/version. The generic
   nRF Connect for Mobile app is still useful for the LED test.

If boot fails, report the LED/USB behavior before trying another image.
The original `build/aquatap_ble/zephyr/zephyr.uf2` remains available to restore
the plain BLE application through the stock loader, replacing the MCUboot stage.

Compatibility evidence: Seeed_XIAO_nRF52840_Sense, UF2 bootloader 0.6.1,
S140 7.3.0 reported by the user's INFO_UF2.TXT. A public independent example
documents this chainloading approach on an older NCS release:
https://github.com/dertobias/matter-contact-sensor-xiao-nrf52840
Our configuration uses device-tree partitions and scratch swap instead.

## BLE update to v2

Build with `./fota/build.ps1 -Version 2`. It reuses the existing private key,
changes the advertised name to `AquaTap-OTA-v2` and the signed image version to
`2.0.0`, and preserves the v1 installation files. Packaging checks the signature,
signed version, and advertised name.

Transfer `build-fota/install/aquatap-v2.signed.bin` to the iPhone's Files app.
Disconnect nRF Connect for Mobile, then connect using nRF Connect Device Manager.
If its scanner filters by advertised SMP service, disable that filter to see
all peripherals: v1 contains the SMP service but does not advertise its UUID.
Read the image state and confirm the current v1 image if it is unconfirmed.
Select the v2 BIN for firmware upgrade. Use test-and-confirm when offered so
the client tests, resets, reconnects, and confirms the new image. Keep the
board powered; USB is power only during this test.

Verify the active image is version `2.0.0`, confirmed, and remains active after
a power cycle. Recheck the LED control. A completed upload alone is not a
completed FOTA demo. Record the update and image-state evidence for checkoff.
