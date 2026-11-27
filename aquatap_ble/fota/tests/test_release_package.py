"""Release checks for the MVP image: swim + IMU profile, Memfault key, trusted signing key."""
import unittest

from package import (PLACEHOLDER_CLOUD_KEY, check_cloud_key, check_release_key,
                     check_swim_config)


SWIM = {
    "CONFIG_AQUATAP_SWIM=y", "CONFIG_SERIAL=y", "CONFIG_UART_INTERRUPT_DRIVEN=y",
    "CONFIG_I2C=y", "CONFIG_AQUATAP_SWIM_RANGE_MM=3000", "CONFIG_AQUATAP_SWIM_CLOSE_MM=2000",
    "CONFIG_AQUATAP_SWIM_TURN_MM=1200", "CONFIG_AQUATAP_SWIM_HYSTERESIS_MM=150",
    "CONFIG_AQUATAP_SWIM_IMU=y", "CONFIG_SENSOR=y", "CONFIG_LSM6DSL=y",
    "CONFIG_LSM6DSL_ACCEL_FS=0", "CONFIG_LSM6DSL_ACCEL_ODR=0", "CONFIG_LSM6DSL_GYRO_FS=0",
    "CONFIG_LSM6DSL_GYRO_ODR=0", "CONFIG_LSM6DSL_TRIGGER_NONE=y",
    "CONFIG_AQUATAP_SWIM_IMU_PERIOD_MS=20",
}
REAL_KEY = "CONFIG_MEMFAULT_NCS_PROJECT_KEY=\"" + "a1B2c3D4e5F6" * 2 + "a1B2c3D4\""
PLACEHOLDER = f'CONFIG_MEMFAULT_NCS_PROJECT_KEY="{PLACEHOLDER_CLOUD_KEY}"'


class SwimProfileTests(unittest.TestCase):
    def test_records_distances_and_prototype_label(self):
        settings = check_swim_config(SWIM)
        self.assertEqual((settings["range_mm"], settings["close_mm"], settings["turn_mm"]),
                         (3000, 2000, 1200))
        self.assertEqual(settings["imu_period_ms"], 20)
        self.assertIn("prototype", settings["motion_metrics"])

    def test_imu_checkoff_profile_cannot_share_uart0(self):
        with self.assertRaises(SystemExit):
            check_swim_config(SWIM | {"CONFIG_AQUATAP_IMU_DEMO=y"})

    def test_unordered_distances_rejected(self):
        bad = (SWIM - {"CONFIG_AQUATAP_SWIM_CLOSE_MM=2000"}) | {"CONFIG_AQUATAP_SWIM_CLOSE_MM=3500"}
        with self.assertRaises(SystemExit):
            check_swim_config(bad)

    def test_imu_needs_six_axis_runtime_configuration(self):
        for setting in ("CONFIG_LSM6DSL_GYRO_FS=0", "CONFIG_LSM6DSL_TRIGGER_NONE=y"):
            with self.subTest(setting=setting), self.assertRaises(SystemExit):
                check_swim_config(SWIM - {setting})


class CloudKeyTests(unittest.TestCase):
    def test_real_key_is_accepted_but_never_echoed(self):
        state = check_cloud_key({REAL_KEY}, placeholder=False)
        self.assertIn("configured", state)
        self.assertNotIn("a1B2c3D4", state)

    def test_placeholder_is_labelled(self):
        state = check_cloud_key({PLACEHOLDER}, placeholder=True)
        self.assertIn("PLACEHOLDER", state)
        self.assertIn("cannot be verified", state)

    def test_placeholder_cannot_pass_as_a_real_key(self):
        with self.assertRaises(SystemExit):
            check_cloud_key({PLACEHOLDER}, placeholder=False)

    def test_placeholder_flag_with_real_key_is_rejected(self):
        with self.assertRaises(SystemExit):
            check_cloud_key({REAL_KEY}, placeholder=True)

    def test_missing_or_malformed_key_is_rejected(self):
        for config in (set(), {'CONFIG_MEMFAULT_NCS_PROJECT_KEY=""'},
                       {'CONFIG_MEMFAULT_NCS_PROJECT_KEY="short"'}):
            with self.subTest(config=config), self.assertRaises(SystemExit):
                check_cloud_key(config, placeholder=False)


class ReleaseKeyTests(unittest.TestCase):
    def test_trusted_key_makes_an_installable_release(self):
        self.assertEqual(check_release_key("3ca7f11c3ec1e915", "3ca7f11c3ec1e915"), "installable")

    def test_without_expectation_output_is_compile_only(self):
        self.assertEqual(check_release_key("0123456789abcdef", None), "compile-only")
        self.assertEqual(check_release_key("0123456789abcdef", ""), "compile-only")

    def test_other_key_is_refused(self):
        with self.assertRaises(SystemExit):
            check_release_key("73282fa0a929003b", "3ca7f11c3ec1e915")


if __name__ == "__main__":
    unittest.main()
