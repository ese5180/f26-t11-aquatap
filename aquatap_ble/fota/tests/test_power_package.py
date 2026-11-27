"""Reject low-power packages that cannot safely suspend the owned UART."""
import unittest
from package import check_power_config
from test_imu_package import BASE as IMU

BASE = IMU | {"CONFIG_AQUATAP_LOW_POWER=y", "CONFIG_PM_DEVICE=y", "CONFIG_SERIAL=y",
              "CONFIG_AQUATAP_IDLE_TIMEOUT_MS=30000", "CONFIG_AQUATAP_IDLE_ADV_INTERVAL_MS=1000"}


class PowerPackageTests(unittest.TestCase):
    def test_records_idle_settings(self):
        self.assertEqual(check_power_config(BASE), {"timeout_ms": 30000, "adv_interval_ms": 1000})

    def test_rejects_missing_pm_and_profile(self):
        for setting in ("CONFIG_PM_DEVICE=y", "CONFIG_AQUATAP_LOW_POWER=y", "CONFIG_SENSOR=y"):
            with self.subTest(setting=setting), self.assertRaises(SystemExit):
                check_power_config(BASE - {setting})

    def test_rejects_uart_shared_with_console_or_runtime_pm(self):
        for setting in ("CONFIG_UART_CONSOLE=y", "CONFIG_LOG_BACKEND_UART=y", "CONFIG_PM_DEVICE_RUNTIME=y"):
            with self.subTest(setting=setting), self.assertRaises(SystemExit):
                check_power_config(BASE | {setting})

    def test_rejects_invalid_timing(self):
        setting = "CONFIG_AQUATAP_IDLE_ADV_INTERVAL_MS=1000"
        for replacement in (None, "CONFIG_AQUATAP_IDLE_ADV_INTERVAL_MS=10241",
                            "CONFIG_AQUATAP_IDLE_ADV_INTERVAL_MS=oops"):
            changed = BASE - {setting}
            if replacement:
                changed.add(replacement)
            with self.subTest(replacement=replacement), self.assertRaises(SystemExit):
                check_power_config(changed)
