"""Reject unsafe Memfault storage configurations before packaging firmware."""

import re


_SRAM_START = 0x20000000
_SRAM_END = 0x20040000
_REQUIRED_APP_SETTINGS = {
    'CONFIG_MEMFAULT': 'y',
    'CONFIG_HWINFO': 'y',
    'CONFIG_MEMFAULT_RAM_BACKED_COREDUMP': 'y',
    'CONFIG_MEMFAULT_RAM_BACKED_COREDUMP_SIZE': '16384',
    'CONFIG_MEMFAULT_RAM_BACKED_COREDUMP_REGION': '".noinit.mflt_coredump"',
    'CONFIG_MEMFAULT_COREDUMP_COLLECT_STACK_REGIONS': 'y',
    'CONFIG_MEMFAULT_CACHE_FAULT_REGS': 'y',
    'CONFIG_MEMFAULT_CATCH_ZEPHYR_ASSERT': 'y',
    'CONFIG_MEMFAULT_REBOOT_REASON_GET_HWINFO': 'y',
    'CONFIG_MEMFAULT_RECORD_REBOOT_ON_SYSTEM_INIT': 'y',
    'CONFIG_MEMFAULT_CLEAR_RESET_REG': 'y',
    'CONFIG_MEMFAULT_REBOOT_TRACKING_REGION': '".noinit.mflt_reboot_info"',
}


def _settings(config):
    return dict(re.findall(r'(?m)^(CONFIG_[A-Z0-9_]+)=(.*)$', config))


def _retained_section(app_map, section, expected_size):
    # GNU ld puts long input-section names on a line before their address/size.
    matches = re.findall(
        rf'(?m)^[ \t]*{re.escape(section)}\s+'
        r'0[xX]([0-9a-fA-F]+)\s+0[xX]([0-9a-fA-F]+)', app_map)
    if len(matches) != 1:
        raise ValueError(f'Expected exactly one {section} in the application map')
    start, size = (int(value, 16) for value in matches[0])
    if size != expected_size:
        raise ValueError(
            f'{section} must be {expected_size} bytes; found {size}')
    end = start + size
    if not (_SRAM_START <= start < end <= _SRAM_END):
        raise ValueError(f'{section} lies outside nRF52840 SRAM')
    return start, end


def _node_body(dts, label):
    matches = list(re.finditer(rf'\b{re.escape(label)}:\s*[\w,@-]+\s*\{{', dts))
    if len(matches) != 1:
        raise ValueError(f'Expected exactly one devicetree node: {label}')
    start = matches[0].end()
    depth = 1
    for end in range(start, len(dts)):
        depth += (dts[end] == '{') - (dts[end] == '}')
        if depth == 0:
            return dts[start:end]
    raise ValueError(f'Unterminated devicetree node: {label}')


def _validate_flash_layout(dts):
    dts = re.sub(r'/\*.*?\*/', '', dts, flags=re.S)
    expected = {
        'boot_partition': (0x27000, 0x10000),
        'slot0_partition': (0x37000, 0xa5000),
        'memfault_coredump_partition': (0xdc000, 0x10000),
        'storage_partition': (0xec000, 0x8000),
        'uf2_partition': (0xf4000, 0xc000),
        'slot1_partition': (0, 0xa5000),
        'scratch_partition': (0xb5000, 0x1000),
    }
    internal = _node_body(dts, 'flash0')
    external = _node_body(dts, 'p25q16h')
    for label, region in expected.items():
        body = _node_body(dts, label)
        reg = re.search(r'\breg\s*=\s*<\s*(0x[0-9a-fA-F]+)\s+(0x[0-9a-fA-F]+)\s*>', body)
        if not reg or tuple(int(v, 16) for v in reg.groups()) != region:
            raise ValueError(f'Unsafe flash partition: {label}; expected {region}')
        parent = external if label in ('slot1_partition', 'scratch_partition') else internal
        if not re.search(rf'\b{label}:', parent):
            raise ValueError(f'Wrong flash device for {label}')
    for node in re.finditer(r'(?:(\w+):\s*)?partition@[0-9a-fA-F]+\s*\{([^{}]*)\}', internal):
        if node[1] == 'memfault_coredump_partition':
            continue
        reg = re.search(r'\breg\s*=\s*<\s*(0x[0-9a-fA-F]+)\s+(0x[0-9a-fA-F]+)\s*>', node[2])
        if reg:
            start, size = (int(v, 16) for v in reg.groups())
            if start < 0xec000 and 0xdc000 < start + size:
                raise ValueError('Another internal partition overlaps coredump flash')
    if not re.search(r'nordic,memfault-coredump-partition\s*=\s*&memfault_coredump_partition\s*;', dts):
        raise ValueError('Flash coredump chosen partition is missing or incorrect')
    if not re.search(r'\bread-only\s*;', _node_body(dts, 'uf2_partition')):
        raise ValueError('Stock UF2 partition must remain read-only')


def validate_diagnostics(app_config, boot_config, app_map, boot_map, *,
                         storage='ram', app_dts='', boot_dts=''):
    """Raise ValueError for diagnostics that cannot survive MCUboot startup.

    This validates generated configuration and linker maps, not retention
    through the stock UF2 loader or successful upload to Memfault.
    """
    settings = _settings(app_config)
    required = _REQUIRED_APP_SETTINGS.copy()
    if storage == 'flash':
        required = {k: v for k, v in required.items()
                    if not k.startswith('CONFIG_MEMFAULT_RAM_BACKED_COREDUMP')}
        required.update({
            'CONFIG_FLASH': 'y',
            'CONFIG_FLASH_MAP': 'y',
            'CONFIG_MEMFAULT_NCS_INTERNAL_FLASH_BACKED_COREDUMP': 'y',
            'CONFIG_MEMFAULT_COREDUMP_STORAGE_CUSTOM': 'y',
            'CONFIG_MEMFAULT_COREDUMP_COLLECT_KERNEL_REGION': 'y',
            'CONFIG_MEMFAULT_COREDUMP_COLLECT_TASKS_REGIONS': 'y',
        })
        if settings.get('CONFIG_MEMFAULT_RAM_BACKED_COREDUMP') == 'y':
            raise ValueError('Flash storage cannot use the RAM coredump backend')
        for dts in (app_dts, boot_dts):
            _validate_flash_layout(dts)
        if 'memfault_flash_coredump_storage.c.obj' not in app_map:
            raise ValueError('Nordic flash coredump implementation is not linked')
    elif storage != 'ram':
        raise ValueError(f'Unknown coredump storage: {storage}')
    for name, expected in required.items():
        if settings.get(name) != expected:
            raise ValueError(f'Diagnostic configuration required: {name}={expected}')

    if _settings(boot_config).get('CONFIG_MCUBOOT_CLEANUP_RAM') == 'y':
        raise ValueError('MCUboot RAM cleanup would erase retained diagnostics')

    boot_ends = re.findall(
        r'0[xX]([0-9a-fA-F]+)\s+_image_ram_end\s*=', boot_map)
    if len(boot_ends) != 1:
        raise ValueError('Expected exactly one MCUboot _image_ram_end in the boot map')
    boot_end = int(boot_ends[0], 16)
    if not (_SRAM_START <= boot_end <= _SRAM_END):
        raise ValueError('MCUboot _image_ram_end lies outside nRF52840 SRAM')

    ranges = {
        '.noinit.mflt_reboot_info': _retained_section(
            app_map, '.noinit.mflt_reboot_info', 64),
    }
    if storage == 'ram':
        ranges['.noinit.mflt_coredump'] = _retained_section(
            app_map, '.noinit.mflt_coredump', 16384)
    for section, (start, _) in ranges.items():
        if start < boot_end:
            raise ValueError(f'{section} overlaps MCUboot RAM ending at {boot_end:#x}')

    if storage == 'ram':
        dump_start, dump_end = ranges['.noinit.mflt_coredump']
        reboot_start, reboot_end = ranges['.noinit.mflt_reboot_info']
        if dump_start < reboot_end and reboot_start < dump_end:
            raise ValueError('Retained coredump and reboot-info sections overlap')
