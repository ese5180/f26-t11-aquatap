"""Check bench version/key overrides without running a cross compiler."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_imu


class BuildImuTests(unittest.TestCase):
    def fixture(self, root):
        sdk = root / 'sdk'
        (sdk / '.west').mkdir(parents=True)
        (sdk / '.west/config').write_text('fixture')
        (sdk / 'zephyr').mkdir()
        (sdk / 'zephyr/CMakeLists.txt').write_text('fixture')
        key = root / 'board.pem'
        key.write_text('fixture key, not a real private key')
        return sdk, key

    def test_version_override_updates_header_dis_and_packaging_together(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sdk, key = self.fixture(root)
            argv = ['build_imu.py', '--sdk', str(sdk), '--key', str(key),
                    '--build', str(root / 'out'), '--version', '7.0.2']
            with patch('sys.argv', argv), patch('build_imu.run_command') as run:
                self.assertEqual(build_imu.main(), 0)
            configuration = (root / 'build-config-out/app.conf').read_text()
            self.assertIn('CONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION="7.0.2+0"', configuration)
            self.assertIn('CONFIG_BT_DIS_FW_REV_STR="7.0.2+0"', configuration)
            self.assertIn('-USB_CONFIG_BOOT_SIGNATURE_KEY_FILE', run.call_args_list[0].args[0])
            package = run.call_args_list[1].args[0]
            self.assertEqual(package[package.index('--version') + 1], '7.0.2')
            self.assertIn(key.resolve().as_posix(), (root / 'build-config-out/sysbuild.conf').read_text())

    def test_invalid_version_never_starts_west(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sdk, key = self.fixture(root)
            argv = ['build_imu.py', '--sdk', str(sdk), '--key', str(key),
                    '--build', str(root / 'out'), '--version', '7.0.2;bad']
            with patch('sys.argv', argv), patch('build_imu.run_command') as run, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(build_imu.main(), 1)
            run.assert_not_called()
