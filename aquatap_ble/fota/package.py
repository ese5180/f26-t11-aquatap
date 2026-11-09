"""Validate and package USB-installable images; never writes to a device."""
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zipfile

from diagnostics import validate_diagnostics

root = Path(__file__).resolve().parents[1]
sdk = Path(sys.argv[1])
version = int(sys.argv[2]) if len(sys.argv) > 2 else 1
if version not in (1, 2, 3, 4, 5, 6):
    raise ValueError('Expected demo version 1 through 6')
build = root / ('build-coredump' if version >= 6 else 'build-cloud' if version >= 3 else 'build-fota')
app_image_dir = build / root.name / 'zephyr'
dest = build / 'install'
dest.mkdir(exist_ok=True)
signed = app_image_dir / 'zephyr.signed.bin'
config = (app_image_dir / '.config').read_text()
for setting in ('CONFIG_BT_L2CAP_TX_MTU=247', 'CONFIG_BT_BUF_ACL_RX_SIZE=251',
                'CONFIG_BT_BUF_ACL_TX_SIZE=251', 'CONFIG_BT_CTLR_DATA_LENGTH_MAX=251'):
    if setting not in config.splitlines():
        raise ValueError(f'OTA transport setting missing: {setting}')
key = Path(sys.argv[3]) if len(sys.argv) > 3 else root / 'keys/aquatap-signing.pem'
imgtool = sdk / 'bootloader/mcuboot/scripts/imgtool.py'
subprocess.run([sys.executable, str(imgtool), 'verify', '-k', str(key), str(signed)], check=True)
payload = signed.read_bytes()
if struct.unpack_from('<I', payload)[0] != 0x96F3B83D or payload[20] != version:
    raise ValueError('Signed image header has unexpected version')
if f'AquaTap-OTA-v{version}'.encode() not in payload:
    raise ValueError('Expected advertised version missing from application')
if version >= 5:
    for setting in ('CONFIG_AQUATAP_FLEET_DEMO=y',
                    'CONFIG_MEMFAULT_METRICS_HEARTBEAT_INTERVAL_SECS=60',
                    'CONFIG_MEMFAULT_METRICS_DEFAULT_SET_ENABLE=y',
                    'CONFIG_MEMFAULT_REBOOT_REASON_GET_HWINFO=y'):
        if setting not in config.splitlines():
            raise ValueError(f'Fleet configuration missing: {setting}')
    # Check the generated bootloader and application, not just source overlays.
    app_map = (app_image_dir / 'zephyr.map').read_text()
    boot_map = (build / 'mcuboot/zephyr/zephyr.map').read_text()
    boot_config = (build / 'mcuboot/zephyr/.config').read_text()
    validate_diagnostics(config, boot_config, app_map, boot_map,
                         storage='flash' if version >= 6 else 'ram',
                         app_dts=(app_image_dir / 'zephyr.dts').read_text(),
                         boot_dts=(build / 'mcuboot/zephyr/zephyr.dts').read_text())
    print('Fleet configuration, coredump storage, and reboot-info placement verified.')
if version == 2:
    shutil.copy2(signed, dest / 'aquatap-v2.signed.bin')
    shutil.copy2(signed, dest / 'aquatap-v2-mtu247.signed.bin')
    print('Verified v2 signed update ready for BLE transfer; v1 installation files preserved.')
    sys.exit(0)

def check_uf2(path, low, high):
    raw = path.read_bytes()
    if not raw or len(raw) % 512:
        raise ValueError('Invalid UF2 file length')
    addresses = []
    previous_end = low
    for offset in range(0, len(raw), 512):
        magic0, magic1, flags, addr, size, block, count, family = struct.unpack_from('<8I', raw, offset)
        if (magic0, magic1) != (0x0A324655, 0x9E5D5157):
            raise ValueError('Invalid UF2 magic')
        if struct.unpack_from('<I', raw, offset + 508)[0] != 0x0AB16F30:
            raise ValueError('Invalid UF2 end marker')
        if not flags & 0x2000 or family != 0xADA52840 or flags & 1:
            raise ValueError('Unexpected UF2 flags or family')
        if not (0 < size <= 476 and low <= addr and addr + size <= high):
            raise ValueError(f'Out-of-partition write: {addr:#x}, length {size}')
        if block != offset // 512 or count != len(raw) // 512:
            raise ValueError('Invalid block numbering')
        if addr < previous_end:
            raise ValueError('Overlapping or unordered UF2 blocks')
        previous_end = addr + size
        addresses.append(addr)
    if min(addresses) != low:
        raise ValueError('Wrong start address')
    print(f'{path.name}: verified partition {low:#x}..{high:#x}, SHA256 {hashlib.sha256(raw).hexdigest()}')

boot = build / 'mcuboot/zephyr/zephyr.uf2'
check_uf2(boot, 0x27000, 0x37000)
shutil.copy2(boot, dest / '01-mcuboot.uf2')
app = dest / f'02-aquatap-v{version}-signed.uf2'
subprocess.run([sys.executable, str(sdk / 'zephyr/scripts/build/uf2conv.py'),
                str(signed), '--convert', '--base', '0x37000', '--family',
                '0xADA52840', '--output', str(app)], check=True)
check_uf2(app, 0x37000, 0xdc000 if version >= 6 else 0xec000)
if version >= 6:
    # First install changes the slot layout: bootloader + signed app together.
    # Never offer this migration as an OTA application-only update to v1-v5.
    combined = bytearray(boot.read_bytes() + app.read_bytes())
    for index, offset in enumerate(range(0, len(combined), 512)):
        struct.pack_into('<II', combined, offset + 20, index, len(combined) // 512)
    installer = dest / f'00-aquatap-v{version}-USB-MIGRATION.uf2'
    installer.write_bytes(combined)
    check_uf2(installer, 0x27000, 0xdc000)
if version == 1:
    shutil.copy2(app, dest / '02-aquatap-v1-mtu247-signed.uf2')
shutil.copy2(signed, dest / f'aquatap-v{version}.signed.bin')
if version >= 3:
    for setting in ('CONFIG_BT_MDS=y', 'CONFIG_MEMFAULT=y',
                    f'CONFIG_MEMFAULT_NCS_FW_VERSION="{version}.0.0"'):
        if setting not in config.splitlines():
            raise ValueError(f'Cloud configuration missing: {setting}')
    shutil.copy2(app_image_dir / 'zephyr.elf', dest / f'aquatap-v{version}.elf')
    release = build / 'dfu_application.zip'
    with zipfile.ZipFile(release) as archive:
        images = [name for name in archive.namelist() if name.endswith('.bin')]
        if len(images) != 1 or archive.read(images[0]) != payload:
            raise ValueError('Cloud ZIP does not contain the verified signed application')
    shutil.copy2(release, dest / f'aquatap-v{version}-dfu.zip')
if version >= 6:
    files = [installer, dest / f'aquatap-v{version}.elf', dest / f'aquatap-v{version}.signed.bin',
             dest / f'aquatap-v{version}-dfu.zip']
    manifest = {
        'version': f'{version}.0.0',
        'initial_install': 'USB only: install 00-aquatap-v6-USB-MIGRATION.uf2; v1-v5 MCUboot has a different slot layout',
        'coredump_flash': {'address': '0xdc000', 'size': '0x10000'},
        'sha256': {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    }
    (dest / 'installation-manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
print('Packaging passed. Hardware boot and OTA tests remain pending.')
