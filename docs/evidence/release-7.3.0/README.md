# AquaTap 7.3.0 release files

Installable release for XIAO `B3E0490E1C63B4D0` (signing key `3ca7f11c3ec1e915`),
built from commit `b0f0cff`. **Placeholder Memfault project key**: cloud uploads
are rejected, so this image cannot demonstrate live cloud data.

- `aquatap-7.3.0.signed.bin`: BLE update (nRF Connect Device Manager)
- `02-aquatap-7.3.0-signed.uf2`: USB install, application only
- `aquatap-7.3.0.elf`: Memfault symbol file
- `aquatap-7.3.0-dfu.zip`: Memfault OTA payload
- `usb-recovery-only/`: bootloader images, recovery only

Verify with `sha256sum -c SHA256SUMS`. Details: `docs/mvp/RELEASE.md`.
