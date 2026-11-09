"""Validate and package USB-installable images; never writes to a device."""
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zipfile
import re

root = Path(__file__).resolve().parents[1]
sdk = Path(sys.argv[1])
version = int(sys.argv[2]) if len(sys.argv) > 2 else 1
if version not in (1, 2, 3, 4, 5, 6):
    raise ValueError('Expected demo version 1 through 6')
build = root / ('build-cloud' if version >= 3 else 'build-fota')
dest = build / 'install'
dest.mkdir(exist_ok=True)
signed = build / 'aquatap_ble/zephyr/zephyr.signed.bin'
config = (build / 'aquatap_ble/zephyr/.config').read_text()
for setting in ('CONFIG_BT_L2CAP_TX_MTU=247', 'CONFIG_BT_BUF_ACL_RX_SIZE=251',
                'CONFIG_BT_BUF_ACL_TX_SIZE=251', 'CONFIG_BT_CTLR_DATA_LENGTH_MAX=251'):
    if setting not in config.splitlines():
        raise ValueError(f'OTA transport setting missing: {setting}')
key = root / 'keys/aquatap-signing.pem'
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
if version == 6:
    if 'CONFIG_MEMFAULT_NCS_INTERNAL_FLASH_BACKED_COREDUMP=y' not in config.splitlines():
        raise ValueError('Persistent coredump backend missing')
    if 'CONFIG_MEMFAULT_RAM_BACKED_COREDUMP=y' in config.splitlines():
        raise ValueError('RAM coredump backend unexpectedly enabled')
    print('Persistent flash coredump backend verified.')
if version == 5:
    # MCUboot must not overwrite the application's retained crash buffer.
    app_map = (build / 'aquatap_ble/zephyr/zephyr.map').read_text()
    boot_map = (build / 'mcuboot/zephyr/zephyr.map').read_text()
    dump = re.search(r'\.noinit\.mflt_coredump\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)', app_map)
    boot_end = re.search(r'0x([0-9a-f]+)\s+_image_ram_end\s*=', boot_map)
    if not dump or not boot_end or int(dump[1], 16) < int(boot_end[1], 16):
        raise ValueError('Unable to verify crash-buffer separation from MCUboot RAM')
    print('Fleet configuration and retained crash-buffer placement verified.')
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
check_uf2(app, 0x37000, 0xec000)
if version == 1:
    shutil.copy2(app, dest / '02-aquatap-v1-mtu247-signed.uf2')
shutil.copy2(signed, dest / f'aquatap-v{version}.signed.bin')
if version >= 3:
    for setting in ('CONFIG_BT_MDS=y', 'CONFIG_MEMFAULT=y',
                    f'CONFIG_MEMFAULT_NCS_FW_VERSION="{version}.0.0"'):
        if setting not in config.splitlines():
            raise ValueError(f'Cloud configuration missing: {setting}')
    shutil.copy2(build / 'aquatap_ble/zephyr/zephyr.elf', dest / f'aquatap-v{version}.elf')
    release = build / 'dfu_application.zip'
    with zipfile.ZipFile(release) as archive:
        images = [name for name in archive.namelist() if name.endswith('.bin')]
        if len(images) != 1 or archive.read(images[0]) != payload:
            raise ValueError('Cloud ZIP does not contain the verified signed application')
    shutil.copy2(release, dest / f'aquatap-v{version}-dfu.zip')
print('Packaging passed. Hardware boot and OTA tests remain pending.')
