"""Offline tests for the bench runner; fake devices are never hardware evidence."""
import contextlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import struct
import unittest
from unittest.mock import MagicMock, patch

import bench


class BenchTests(unittest.TestCase):
    def test_run_names_cannot_traverse_folders(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('../outside', '/outside', '', 'a/b', 'x' * 81):
                with self.subTest(name=name), self.assertRaises(ValueError):
                    bench.run_directory(name, root)
            # run_directory returns a resolved path. Compare against the resolved
            # root: the Windows runner's TEMP is an 8.3 short name (RUNNER~1).
            self.assertEqual(bench.run_directory('imu-01', root), root.resolve() / 'imu-01')

    def test_copy_preserves_bytes_and_refuses_different_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, destination = root / 'source.csv', root / 'saved.csv'
            source.write_bytes(b'Time [s],Channel 0\r\n0,1\r\n')
            bench.copy_new(source, destination)
            bench.copy_new(source, destination)
            self.assertEqual(destination.read_bytes(), source.read_bytes())
            source.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'overwrite'):
                bench.copy_new(source, destination)

    def test_build_uses_existing_key_and_versions_without_new_key_option(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            key = root / 'aquatap-signing.pem'
            key.write_text('fixture; no real private key')
            args = SimpleNamespace(version='7.0.2', key=key, sdk=root, toolchain=root, profile='baseline')
            windows = [str(value) for value in bench.build_command(args, root / 'build', windows=True)]
            self.assertIn('-Imu', windows)
            self.assertNotIn('-NewKey', windows)
            linux = [str(value) for value in bench.build_command(args, root / 'build', windows=False)]
            self.assertIn('--version', linux)
            self.assertNotIn('--test-key', linux)
            args.profile = 'low-power'
            self.assertIn('--low-power', bench.build_command(args, root / 'build', windows=False))

    def test_build_rejects_invalid_version_and_missing_key(self):
        args = SimpleNamespace(version='7.0.2; bad', key=Path('missing-key'))
        with self.assertRaisesRegex(ValueError, 'Version'):
            bench.build_command(args, Path('unused'))
        args.version = '7.0.2'
        with self.assertRaisesRegex(ValueError, 'Restore'):
            bench.build_command(args, Path('unused'))

    def test_board_identification_must_match_before_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            mount = Path(directory)
            with self.assertRaisesRegex(ValueError, 'UF2'):
                bench.read_board(mount, 'XIAO-ID')
            (mount / 'INFO_UF2.TXT').write_text('Model: Seeed XIAO nRF52840 Sense\nBoard-ID: XIAO-ID\n')
            self.assertEqual(bench.read_board(mount, 'XIAO-ID')[1]['Board-ID'], 'XIAO-ID')
            with self.assertRaisesRegex(ValueError, 'Board-ID'):
                bench.read_board(mount, 'OTHER')
            (mount / 'INFO_UF2.TXT').write_text('Model: Different MCU\nBoard-ID: XIAO-ID\n')
            with self.assertRaisesRegex(ValueError, 'XIAO'):
                bench.read_board(mount, 'XIAO-ID')

    def fake_api(self, devices):
        api = MagicMock()
        manager = api.Manager.connect.return_value.__enter__.return_value
        manager.get_devices.return_value = [SimpleNamespace(device_id=name) for name in devices]
        recording = manager.start_capture.return_value.__enter__.return_value
        recording.save_capture.side_effect = lambda *, filepath: Path(filepath).write_bytes(b'FAKE UNIT TEST CAPTURE')
        def export(*, directory, **kwargs):
            Path(directory, 'digital.csv').write_bytes(b'Time [s],Channel 0,Channel 1,Channel 2,Channel 3\r\n0,0,0,0,1\r\n')
        recording.export_raw_data_csv.side_effect = export
        return api, manager

    def capture_args(self, **changes):
        return SimpleNamespace(**dict({'label': 'stationary', 'seconds': 10,
                                      'sample_rate': 4000000, 'device': None,
                                      'idle_marker': False}, **changes))

    def test_capture_requires_a_real_device_and_never_enables_demo_devices(self):
        with tempfile.TemporaryDirectory() as directory:
            api, manager = self.fake_api([])
            with self.assertRaisesRegex(ValueError, 'connected real device'):
                bench.capture(self.capture_args(), Path(directory), api=api)
            manager.get_devices.assert_called_once_with(include_simulation_devices=False)
            manager.start_capture.assert_not_called()

    def test_capture_requires_selection_when_multiple_devices_are_connected(self):
        with tempfile.TemporaryDirectory() as directory:
            api, manager = self.fake_api(['A', 'B'])
            with self.assertRaises(ValueError):
                bench.capture(self.capture_args(), Path(directory), api=api)
            manager.start_capture.assert_not_called()

    def test_capture_saves_native_and_csv_with_device_and_hashes(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            root = Path(directory)
            api, manager = self.fake_api(['REAL-DEVICE-FIXTURE'])
            result = bench.capture(self.capture_args(), root, api=api)
            self.assertEqual(result['device_id'], 'REAL-DEVICE-FIXTURE')
            self.assertEqual(result['files']['stationary.csv'], bench.sha256(root / 'stationary.csv'))
            self.assertEqual(result['digital_channels'], [0, 1, 2, 3])
            manager.start_capture.assert_called_once()
            with self.assertRaisesRegex(ValueError, 'already exists'):
                bench.capture(self.capture_args(), root, api=api)

    def test_invalid_capture_settings_do_not_open_a_device(self):
        with tempfile.TemporaryDirectory() as directory:
            api, manager = self.fake_api(['A'])
            with self.assertRaisesRegex(ValueError, 'supported rate'):
                bench.capture(self.capture_args(sample_rate=1000000), Path(directory), api=api)
            manager.start_capture.assert_not_called()

    def test_imports_are_labeled_as_existing_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'source.csv'
            source.write_text('existing exported fixture')
            destination = root / 'run'
            destination.mkdir()
            result = bench.import_imu(SimpleNamespace(stationary=source, motion=source), destination)
            self.assertIn('not a new live capture', result['acquisition'])
            self.assertEqual(len(result['files']), 2)

    def test_archive_rejects_wrong_profile_before_key_or_copy(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'manifest.json').write_text(json.dumps({'imu_checkoff_profile': True, 'low_power_profile': True}))
            with self.assertRaisesRegex(ValueError, 'profile'):
                bench.archive_install(root, root / 'archive', 'baseline', root / 'key.pem')

    def archive_fixture(self, root, *, address=0x37000):
        artifacts = root / 'firmware-baseline'
        artifacts.mkdir()
        key = root / 'aquatap-signing.pem'
        key.write_bytes(b'UNIT TEST PLACEHOLDER, NOT A PRIVATE KEY')
        block = bytearray(512)
        struct.pack_into('<8I', block, 0, 0x0a324655, 0x9e5d5157, 0x2000,
                         address, 256, 0, 1, 0xada52840)
        struct.pack_into('<I', block, 508, 0x0ab16f30)
        filename = '02-aquatap-7.0.2-signed.uf2'
        (artifacts / filename).write_bytes(block)
        manifest = {'version': '7.0.2', 'image_version': '7.0.2+0',
                    'imu_checkoff_profile': True, 'low_power_profile': False,
                    'signing_key_fingerprint': '0123456789abcdef',
                    'files': {filename: bench.sha256(artifacts / filename)}}
        (artifacts / 'manifest.json').write_text(json.dumps(manifest))
        mount = root / 'FAKE-UF2-DRIVE'
        mount.mkdir()
        (mount / 'INFO_UF2.TXT').write_text('Model: Seeed XIAO nRF52840 Sense\nBoard-ID: TEST-XIAO\n')
        return artifacts, mount, key, filename

    def test_application_copy_does_not_claim_boot_confirmation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifacts, mount, key, filename = self.archive_fixture(root)
            args = SimpleNamespace(profile='baseline', key=key, mount=mount, board_id='TEST-XIAO')
            with patch('package.key_fingerprint', return_value='0123456789abcdef'), contextlib.redirect_stdout(io.StringIO()):
                result = bench.flash(args, root)
            self.assertTrue(result['copy_completed'])
            self.assertFalse(result['boot_and_image_confirmation_verified'])
            self.assertEqual((mount / filename).read_bytes(), (artifacts / filename).read_bytes())

    def test_modified_image_is_not_copied(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifacts, mount, key, filename = self.archive_fixture(root)
            (artifacts / filename).write_bytes(b'tampered')
            args = SimpleNamespace(profile='baseline', key=key, mount=mount, board_id='TEST-XIAO')
            with patch('package.key_fingerprint', return_value='0123456789abcdef'), self.assertRaisesRegex(ValueError, 'manifest'):
                bench.flash(args, root)
            self.assertFalse((mount / filename).exists())

    def test_flash_cannot_write_the_bootloader_partition(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, mount, key, filename = self.archive_fixture(root, address=0x27000)
            args = SimpleNamespace(profile='baseline', key=key, mount=mount, board_id='TEST-XIAO')
            with patch('package.key_fingerprint', return_value='0123456789abcdef'), self.assertRaises(SystemExit):
                bench.flash(args, root)
            self.assertFalse((mount / filename).exists())

    def test_flash_requires_the_selected_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, mount, key, filename = self.archive_fixture(root)
            args = SimpleNamespace(profile='baseline', key=key, mount=mount, board_id='TEST-XIAO')
            with patch('package.key_fingerprint', return_value='different-key'), self.assertRaisesRegex(ValueError, 'different key'):
                bench.flash(args, root)
            self.assertFalse((mount / filename).exists())

    def test_archive_checks_hash_before_saving(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifacts, _, key, filename = self.archive_fixture(root)
            (artifacts / filename).write_bytes(b'tampered')
            with patch('package.key_fingerprint', return_value='0123456789abcdef'), self.assertRaisesRegex(ValueError, 'hash mismatch'):
                bench.archive_install(artifacts, root / 'saved', 'baseline', key)
            self.assertFalse((root / 'saved').exists())

    def test_missing_crypto_is_not_treated_as_a_matching_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            artifacts, _, key, _ = self.archive_fixture(root)
            with patch('package.key_fingerprint', return_value='unavailable'), self.assertRaisesRegex(RuntimeError, 'cryptography'):
                bench.archive_install(artifacts, root / 'saved', 'baseline', key)

    def test_failed_cli_step_records_failure_and_does_not_claim_hapimatic(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stderr(io.StringIO()):
            root = Path(directory)
            with patch('bench.run_directory', return_value=root):
                code = bench.main(['--run', 'fixture', 'import-imu', '--stationary', str(root / 'missing.csv'),
                                   '--motion', str(root / 'missing.csv')])
            self.assertEqual(code, 1)
            event = json.loads((root / 'events.jsonl').read_text())
            self.assertEqual(event['status'], 'failed')
            self.assertIn('attach the actual Hapimatic transcript', event['provenance'])
