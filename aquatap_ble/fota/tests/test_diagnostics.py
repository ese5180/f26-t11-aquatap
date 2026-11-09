"""Exercise packaging rejection of diagnostics that would be lost at reboot."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from diagnostics import validate_diagnostics


APP_CONFIG = '''\
CONFIG_MEMFAULT=y
CONFIG_HWINFO=y
CONFIG_MEMFAULT_RAM_BACKED_COREDUMP=y
CONFIG_MEMFAULT_RAM_BACKED_COREDUMP_SIZE=16384
CONFIG_MEMFAULT_RAM_BACKED_COREDUMP_REGION=".noinit.mflt_coredump"
CONFIG_MEMFAULT_COREDUMP_COLLECT_STACK_REGIONS=y
CONFIG_MEMFAULT_CACHE_FAULT_REGS=y
CONFIG_MEMFAULT_CATCH_ZEPHYR_ASSERT=y
CONFIG_MEMFAULT_REBOOT_REASON_GET_HWINFO=y
CONFIG_MEMFAULT_RECORD_REBOOT_ON_SYSTEM_INIT=y
CONFIG_MEMFAULT_CLEAR_RESET_REG=y
CONFIG_MEMFAULT_REBOOT_TRACKING_REGION=".noinit.mflt_reboot_info"
'''
BOOT_CONFIG = '# CONFIG_MCUBOOT_CLEANUP_RAM is not set\n'
BOOT_MAP = '                0x20008000                _image_ram_end = .\n'


def app_map(dump_start=0x20010000, dump_size=0x4000,
            reboot_start=0x20014000, reboot_size=0x40):
    return f'''\
noinit          0x20010000    0x4040
 .noinit.mflt_coredump
                {dump_start:#010x}    {dump_size:#x} modules/memfault/coredump.obj
 .noinit.mflt_reboot_info
                {reboot_start:#010x}    {reboot_size:#x} modules/memfault/core.obj
'''


class DiagnosticsTests(unittest.TestCase):
    def validate(self, *, config=APP_CONFIG, boot_config=BOOT_CONFIG,
                 sections=None, boot_map=BOOT_MAP):
        validate_diagnostics(config, boot_config,
                             app_map() if sections is None else sections, boot_map)

    def test_accepts_gnu_multiline_sections(self):
        self.validate()

    def test_accepts_adjacent_sections_at_sram_end(self):
        self.validate(sections=app_map(dump_start=0x2003BFC0,
                                      reboot_start=0x2003FFC0))

    def test_accepts_section_starting_at_boot_ram_end(self):
        self.validate(sections=app_map(dump_start=0x20008000,
                                      reboot_start=0x2000C000))

    def test_rejects_each_missing_required_setting(self):
        for setting in APP_CONFIG.splitlines():
            with self.subTest(setting=setting):
                with self.assertRaisesRegex(ValueError, setting.split('=')[0]):
                    self.validate(config=APP_CONFIG.replace(setting + '\n', ''))

    def test_rejects_disabled_capture_and_wrong_tracking_region(self):
        changes = [
            ('CONFIG_MEMFAULT_COREDUMP_COLLECT_STACK_REGIONS=y',
             'CONFIG_MEMFAULT_COREDUMP_COLLECT_STACK_REGIONS=n'),
            ('CONFIG_MEMFAULT_RECORD_REBOOT_ON_SYSTEM_INIT=y',
             'CONFIG_MEMFAULT_RECORD_REBOOT_ON_SYSTEM_INIT=n'),
            ('CONFIG_MEMFAULT_REBOOT_TRACKING_REGION=".noinit.mflt_reboot_info"',
             'CONFIG_MEMFAULT_REBOOT_TRACKING_REGION=".bss.reboot_info"'),
        ]
        for before, after in changes:
            with self.subTest(setting=before):
                with self.assertRaisesRegex(ValueError, 'configuration required'):
                    self.validate(config=APP_CONFIG.replace(before, after))

    def test_rejects_bootloader_full_ram_cleanup(self):
        with self.assertRaisesRegex(ValueError, 'RAM cleanup'):
            self.validate(boot_config='CONFIG_MCUBOOT_CLEANUP_RAM=y\n')

    def test_rejects_each_section_inside_bootloader_ram(self):
        cases = [app_map(dump_start=0x20007000),
                 app_map(reboot_start=0x20007FC0)]
        for sections in cases:
            with self.subTest(sections=sections):
                with self.assertRaisesRegex(ValueError, 'overlaps MCUboot RAM'):
                    self.validate(sections=sections)

    def test_rejects_each_section_outside_sram(self):
        cases = [
            app_map(dump_start=0x1FFFF000),
            app_map(dump_start=0x2003F000),
            app_map(reboot_start=0x1FFFFFC0),
            app_map(reboot_start=0x2003FFE0),
        ]
        for sections in cases:
            with self.subTest(sections=sections):
                with self.assertRaisesRegex(ValueError, 'outside nRF52840 SRAM'):
                    self.validate(sections=sections)

    def test_rejects_overlap_in_either_section_order(self):
        cases = [app_map(reboot_start=0x20013FE0),
                 app_map(reboot_start=0x2000FFE0)]
        for sections in cases:
            with self.subTest(sections=sections):
                with self.assertRaisesRegex(ValueError, 'sections overlap'):
                    self.validate(sections=sections)

    def test_rejects_wrong_section_sizes(self):
        for sections in [app_map(dump_size=0x2000), app_map(reboot_size=0x20)]:
            with self.subTest(sections=sections):
                with self.assertRaisesRegex(ValueError, 'must be .* bytes'):
                    self.validate(sections=sections)

    def test_rejects_missing_or_duplicate_retained_sections(self):
        for name in ['.noinit.mflt_coredump', '.noinit.mflt_reboot_info']:
            missing = app_map().replace(name, '.noinit.other')
            duplicate = app_map() + f' {name} 0x20020000 0x40 duplicate.obj\n'
            for sections in [missing, duplicate]:
                with self.subTest(name=name, sections=sections):
                    with self.assertRaisesRegex(ValueError, 'Expected exactly one'):
                        self.validate(sections=sections)

    def test_rejects_missing_duplicate_or_invalid_boot_ram_end(self):
        cases = ['', BOOT_MAP + BOOT_MAP,
                 BOOT_MAP.replace('0x20008000', '0x1FFFFFFF'),
                 BOOT_MAP.replace('0x20008000', '0x20040001')]
        for boot_map in cases:
            with self.subTest(boot_map=boot_map):
                with self.assertRaisesRegex(ValueError, 'MCUboot _image_ram_end'):
                    self.validate(boot_map=boot_map)


if __name__ == '__main__':
    unittest.main()
