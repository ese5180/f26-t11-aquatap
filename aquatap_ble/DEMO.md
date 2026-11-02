# AquaTap BLE bench demo

Based on Zephyr's Bluetooth Peripheral sample, using nRF Connect SDK 3.4.0
and board target `xiao_ble/nrf52840/sense`.

The onboard red LED substitutes for the haptic motor, which is not connected.
The sample's battery and heart-rate values are simulated, not sensor readings.

## Phone test

1. Flash the newly built `build/aquatap_ble/zephyr/zephyr.uf2` using the
   board's existing USB UF2 bootloader.
2. Scan and connect to `AquaTap` in nRF Connect for Mobile.
3. Open the connected services tab, then Immediate Alert (UUID `1802`).
4. Write one hexadecimal byte to Alert Level (UUID `2A06`), using Write
   Without Response: `01` turns the red LED on; `00` turns it off.
   `02` also turns it on. These are raw bytes, not UTF-8 text.
5. Disconnect and verify that the LED turns off.

The BLE Immediate Alert callbacks control Zephyr's `led0` GPIO alias.
The GPIO API handles this board's active-low LED polarity.
This bench control does not require pairing; it is not the final secure
product configuration. MCUboot, custom signing, external-flash image staging,
and BLE FOTA are not implemented by this demo.

Hardware acceptance: verify on/off and disconnect behavior after flashing.
A successful build alone does not establish that the hardware test passed.
