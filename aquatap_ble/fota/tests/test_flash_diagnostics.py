"""Reject builds whose crash flash could be erased by updates or settings."""

import unittest

from test_diagnostics import APP_CONFIG, BOOT_CONFIG, BOOT_MAP, app_map
from diagnostics import validate_diagnostics


FLASH_CONFIG = '\n'.join(line for line in APP_CONFIG.splitlines()
                         if not line.startswith('CONFIG_MEMFAULT_RAM_BACKED_COREDUMP')) + '''
CONFIG_FLASH=y
CONFIG_FLASH_MAP=y
CONFIG_MEMFAULT_NCS_INTERNAL_FLASH_BACKED_COREDUMP=y
CONFIG_MEMFAULT_COREDUMP_STORAGE_CUSTOM=y
CONFIG_MEMFAULT_COREDUMP_COLLECT_KERNEL_REGION=y
CONFIG_MEMFAULT_COREDUMP_COLLECT_TASKS_REGIONS=y
'''
FLASH_MAP = app_map().replace('.noinit.mflt_coredump', '.noinit.other') + '''
 .text.memfault_coredump_read 0x40000 0x20 lib.a(memfault_flash_coredump_storage.c.obj)
'''
DTS = '''
/ {
    chosen { nordic,memfault-coredump-partition = &memfault_coredump_partition; };
    flash0: flash@0 {
        partitions {
            boot_partition: partition@27000 { reg = <0x27000 0x10000>; };
            slot0_partition: partition@37000 { reg = <0x37000 0xa5000>; };
            memfault_coredump_partition: partition@dc000 { reg = <0xdc000 0x10000>; };
            storage_partition: partition@ec000 { reg = <0xec000 0x8000>; };
            uf2_partition: partition@f4000 { reg = <0xf4000 0xc000>; read-only; };
        };
    };
    p25q16h: p25q16h@0 {
        partitions {
            slot1_partition: partition@0 { reg = <0x0 0xa5000>; };
            scratch_partition: partition@b5000 { reg = <0xb5000 0x1000>; };
        };
    };
};
'''


class FlashDiagnosticsTests(unittest.TestCase):
    def validate(self, *, config=FLASH_CONFIG, sections=FLASH_MAP,
                 app_dts=DTS, boot_dts=DTS):
        validate_diagnostics(config, BOOT_CONFIG, sections, BOOT_MAP,
                             storage='flash', app_dts=app_dts, boot_dts=boot_dts)

    def test_accepts_flash_backend_without_ram_dump_allocation(self):
        self.validate()

    def test_rejects_legacy_slot_size_in_either_image(self):
        legacy = DTS.replace('0x37000 0xa5000', '0x37000 0xb5000')
        for keyword in ('app_dts', 'boot_dts'):
            with self.subTest(image=keyword):
                with self.assertRaisesRegex(ValueError, 'Unsafe flash partition: slot0'):
                    self.validate(**{keyword: legacy})

    def test_rejects_each_changed_partition_boundary(self):
        for old in ('0x27000 0x10000', '0x37000 0xa5000', '0xdc000 0x10000',
                    '0xec000 0x8000', '0xf4000 0xc000', '0x0 0xa5000',
                    '0xb5000 0x1000'):
            with self.subTest(region=old):
                with self.assertRaisesRegex(ValueError, 'Unsafe flash partition'):
                    self.validate(app_dts=DTS.replace(old, '0x0 0x1000'))

    def test_rejects_missing_nordic_backend(self):
        for line in ('CONFIG_MEMFAULT_NCS_INTERNAL_FLASH_BACKED_COREDUMP=y',
                     'CONFIG_MEMFAULT_COREDUMP_STORAGE_CUSTOM=y', 'CONFIG_FLASH=y'):
            with self.subTest(config=line):
                with self.assertRaisesRegex(ValueError, 'configuration required'):
                    self.validate(config=FLASH_CONFIG.replace(line, ''))
        with self.assertRaisesRegex(ValueError, 'not linked'):
            self.validate(sections=FLASH_MAP.replace('memfault_flash_coredump_storage.c.obj', 'other.obj'))

    def test_rejects_ram_backend_enabled_with_flash(self):
        with self.assertRaisesRegex(ValueError, 'RAM coredump backend'):
            self.validate(config=FLASH_CONFIG + 'CONFIG_MEMFAULT_RAM_BACKED_COREDUMP=y\n')

    def test_rejects_wrong_flash_device(self):
        dump = 'memfault_coredump_partition: partition@dc000 { reg = <0xdc000 0x10000>; };'
        moved = DTS.replace(dump, '').replace('slot1_partition:', dump + '\nslot1_partition:')
        with self.assertRaisesRegex(ValueError, 'Wrong flash device'):
            self.validate(app_dts=moved)

    def test_rejects_extra_overlapping_partition(self):
        overlapping = DTS.replace('storage_partition:',
            'unexpected: partition@dd000 { reg = <0xdd000 0x1000>; };\n storage_partition:')
        with self.assertRaisesRegex(ValueError, 'overlaps coredump flash'):
            self.validate(app_dts=overlapping)

    def test_rejects_missing_or_wrong_chosen_partition(self):
        for chosen in ('', 'nordic,memfault-coredump-partition = &slot0_partition;'):
            with self.subTest(chosen=chosen):
                with self.assertRaisesRegex(ValueError, 'chosen partition'):
                    self.validate(app_dts=DTS.replace(
                        'nordic,memfault-coredump-partition = &memfault_coredump_partition;', chosen))

    def test_rejects_writable_stock_loader(self):
        with self.assertRaisesRegex(ValueError, 'read-only'):
            self.validate(app_dts=DTS.replace('read-only;', ''))

    def test_still_checks_reboot_info_retention(self):
        with self.assertRaisesRegex(ValueError, 'overlaps MCUboot RAM'):
            self.validate(sections=FLASH_MAP.replace('0x20014000', '0x20007000'))


if __name__ == '__main__':
    unittest.main()
