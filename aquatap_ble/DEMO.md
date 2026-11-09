# AquaTap BLE bench demo (plain build, no bootloader)

Based on Zephyr's Bluetooth Peripheral sample, using nRF Connect SDK 3.4.0
and board target `xiao_ble/nrf52840/sense`. This is the quick bench build
without MCUboot; the deliverable firmware is the FOTA profile described in
[fota/README.md](fota/README.md), which adds the bootloader, signing, the
update supervision and the encrypted-link requirement on top of the same
sources.

The onboard red LED substitutes for the haptic motor, which is not connected.
The sample's battery and heart-rate values are simulated, not sensor readings.

## Build and flash

```powershell
west build -p always -b xiao_ble/nrf52840/sense aquatap_ble -d aquatap_ble/build
```

Double-tap the XIAO reset button and copy `aquatap_ble/build/aquatap_ble/zephyr/zephyr.uf2`
to the UF2 drive. This replaces whatever is at `0x27000` (including MCUboot if
the FOTA profile was installed before); to go back, reinstall MCUboot and the
signed application as described in `fota/README.md`.

## Phone test

1. Scan and connect to `AquaTap-v7.0.0` (the name carries the version from
   `VERSION`) in nRF Connect for Mobile.
2. Open the connected services tab, then Immediate Alert (UUID `1802`).
3. Write one hexadecimal byte to Alert Level (UUID `2A06`), using Write
   Without Response: `01` turns the red LED on; `00` turns it off.
   `02` also turns it on. These are raw bytes, not UTF-8 text.
4. Disconnect and verify that the LED turns off, then reconnect: the device
   restarts advertising after every disconnect.
5. Device Information → Firmware Revision shows the version from `VERSION`
   (`7.0.0+0`).

In this plain build the alert characteristic does not require pairing
(`CONFIG_BT_IAS_SEC_ENC` is set only in the FOTA profile). The watchdog,
reset-cause record and self-tests from `src/sys_health.c` are active in both
builds; the USB serial console (115200 8N1) shows their boot log.

Hardware acceptance: verify on/off and disconnect behaviour after flashing.
A successful build alone does not establish that the hardware test passed.
