# v7.0.0 OTA demo

V7 adds three 200 ms LED pulses at startup, before Bluetooth starts advertising.
The indicator writes the GPIO directly, so it does not increment product-alert
metrics. The advertised name and reported software version become
`AquaTap-OTA-v7` and `7.0.0`. Fleet metrics, diagnostic commands, and the current
v6 flash-coredump layout are retained. Hardware verification remains pending.

Build using the same signing key trusted by the demo board's MCUboot:

```powershell
./aquatap_ble/fota/build.ps1 -Version 7
```

If the board uses a different key directory, pass `-KeyDirectory` with that
directory. Version alone does not establish key or flash-layout compatibility.

Outputs are in `aquatap_ble/build-coredump/install/`:

- `aquatap-v7-dfu.zip`: cloud OTA payload for a board already using the current
  v6 layout and matching signing key.
- `aquatap-v7.elf`: matching cloud symbol file.
- `aquatap-v7.signed.bin`: signed application for Device Manager.
- `00-aquatap-v7-USB-MIGRATION.uf2`: combined USB installation for provisioning;
  using this installs v7 directly and does not demonstrate a v6-to-v7 OTA.

For the cloud demo, upload the ZIP as release `7.0.0`, hardware
`aquatap-xiao-sense`, software `main`, and activate for the demo cohort. Upload
the ELF under Symbol Files. Start with confirmed v6 on the board, use Device
Manager's cloud update check, and select Test and Confirm. Observe the three
startup pulses, reconnect to v7, and read image slots to verify version 7.0.0
is active and confirmed. Check fresh metrics and LED alert control afterward.
