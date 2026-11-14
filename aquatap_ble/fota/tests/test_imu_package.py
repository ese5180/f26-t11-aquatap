"""Validate IMU build settings before emitting a signed installation package."""
import unittest
from package import check_imu_config


BASE = {
    "CONFIG_AQUATAP_IMU_DEMO=y", "CONFIG_SENSOR=y", "CONFIG_LSM6DSL=y",
    "CONFIG_I2C=y", "CONFIG_LSM6DSL_ACCEL_FS=0", "CONFIG_LSM6DSL_ACCEL_ODR=0",
    "CONFIG_LSM6DSL_GYRO_ODR=0", "CONFIG_AQUATAP_IMU_PERIOD_MS=20",
    "CONFIG_AQUATAP_IMU_THRESHOLD_MG=400", "CONFIG_AQUATAP_IMU_HOLD_MS=250",
    "CONFIG_AQUATAP_IMU_COOLDOWN_MS=500",
}


class ImuPackageTests(unittest.TestCase):
    def test_accepts_defaults_and_records_configuration(self):
        self.assertEqual(check_imu_config(BASE)["threshold_mg"], 400)

    def test_threshold_is_configurable(self):
        changed = BASE - {"CONFIG_AQUATAP_IMU_THRESHOLD_MG=400"}
        changed.add("CONFIG_AQUATAP_IMU_THRESHOLD_MG=250")
        self.assertEqual(check_imu_config(changed)["threshold_mg"], 250)

    def test_missing_driver_and_nonruntime_attributes_are_rejected(self):
        for setting in ("CONFIG_SENSOR=y", "CONFIG_LSM6DSL=y", "CONFIG_LSM6DSL_ACCEL_FS=0"):
            with self.subTest(setting=setting), self.assertRaises(SystemExit):
                check_imu_config(BASE - {setting})

    def test_cooldown_must_cover_hold(self):
        changed = BASE - {"CONFIG_AQUATAP_IMU_COOLDOWN_MS=500"}
        changed.add("CONFIG_AQUATAP_IMU_COOLDOWN_MS=100")
        with self.assertRaises(SystemExit):
            check_imu_config(changed)

    def test_missing_or_out_of_range_configuration_is_rejected(self):
        setting = "CONFIG_AQUATAP_IMU_PERIOD_MS=20"
        for replacement in (None, "CONFIG_AQUATAP_IMU_PERIOD_MS=0", "CONFIG_AQUATAP_IMU_PERIOD_MS=bad"):
            changed = BASE - {setting}
            if replacement:
                changed.add(replacement)
            with self.subTest(replacement=replacement), self.assertRaises(SystemExit):
                check_imu_config(changed)
