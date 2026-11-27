"""MVP build composition (swim + IMU + fleet) without running a cross compiler."""
import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import build_mvp


class BuildMvpTests(unittest.TestCase):
    def fixture(self, root):
        sdk = root / 'sdk'
        (sdk / '.west').mkdir(parents=True)
        (sdk / '.west/config').write_text('fixture')
        (sdk / 'zephyr').mkdir()
        (sdk / 'zephyr/CMakeLists.txt').write_text('fixture')
        key = root / 'board.pem'
        key.write_text('fixture key, not a real private key')
        return sdk, key

    def run_main(self, argv):
        with patch('sys.argv', argv), patch('build_mvp.run_command') as run, \
                patch('build_mvp.enclosing_west_workspace', return_value=None), \
                contextlib.redirect_stderr(io.StringIO()):
            code = build_mvp.main()
        return code, run

    def test_configuration_is_swim_imu_fleet_with_placeholder_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sdk, key = self.fixture(root)
            code, run = self.run_main(['build_mvp.py', '--sdk', str(sdk), '--key', str(key),
                                       '--build', str(root / 'out'), '--version', '7.3.1'])
            self.assertEqual(code, 0)
            config = (root / 'build-config-out/app.conf').read_text()
            for setting in ('CONFIG_AQUATAP_SWIM=y', 'CONFIG_AQUATAP_SWIM_IMU=y',
                            'CONFIG_AQUATAP_FLEET_DEMO=y', 'CONFIG_MEMFAULT=y', 'CONFIG_BT_MDS=y',
                            f'CONFIG_MEMFAULT_NCS_PROJECT_KEY="{build_mvp.PLACEHOLDER_CLOUD_KEY}"',
                            'CONFIG_MEMFAULT_NCS_FW_VERSION="7.3.1"',
                            'CONFIG_MCUBOOT_IMGTOOL_SIGN_VERSION="7.3.1+0"',
                            'CONFIG_BT_DIS_FW_REV_STR="7.3.1+0"'):
                self.assertIn(setting, config)
            west = run.call_args_list[0].args[0]
            overlays = next(a for a in west if a.startswith('-DDTC_OVERLAY_FILE='))
            self.assertIn('swim/swim.overlay', overlays)
            self.assertIn('fota/app.overlay', overlays)
            package = run.call_args_list[1].args[0]
            for flag in ('--cloud', '--fleet', '--swim', '--cloud-key-placeholder'):
                self.assertIn(flag, package)
            self.assertNotIn('--expect-key-fingerprint', package)  # compile-only

    def test_placeholder_matches_package_py(self):
        package = (Path(build_mvp.REPO) / 'aquatap_ble/fota/package.py').read_text()
        self.assertIn(f'PLACEHOLDER_CLOUD_KEY = "{build_mvp.PLACEHOLDER_CLOUD_KEY}"', package)

    def test_fingerprint_needs_a_real_key(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sdk, _ = self.fixture(root)
            code, run = self.run_main(['build_mvp.py', '--sdk', str(sdk), '--test-key',
                                       '--build', str(root / 'out'),
                                       '--expect-key-fingerprint', '3ca7f11c3ec1e915'])
            self.assertEqual(code, 1)
            run.assert_not_called()

    def test_invalid_version_never_starts_west(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sdk, key = self.fixture(root)
            code, run = self.run_main(['build_mvp.py', '--sdk', str(sdk), '--key', str(key),
                                       '--build', str(root / 'out'), '--version', '7.3;bad'])
            self.assertEqual(code, 1)
            run.assert_not_called()

    def test_nearest_foreign_west_workspace_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sdk, _ = self.fixture(root)
            (root / 'home/.west').mkdir(parents=True)
            self.assertEqual(build_mvp.enclosing_west_workspace(root / 'home/b/out', sdk),
                             root / 'home')
            # Inside the SDK workspace west resolves the SDK itself: fine.
            self.assertIsNone(build_mvp.enclosing_west_workspace(sdk / 'build/out', sdk))


if __name__ == '__main__':
    unittest.main()
