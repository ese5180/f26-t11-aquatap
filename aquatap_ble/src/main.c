/*
 * AquaTap wearable firmware: application entry point.
 *
 * Boot sequence
 *   1. sys_health_init     reset cause, retained record, restart limit,
 *                          safe-mode decision, hardware watchdog started
 *   2. sys_health_selftest bounded start-up checks (watchdog, flash areas,
 *                          image header, retained RAM, alert output, settings)
 *   3. fw_update_init      running image identity, MCUmgr admission hooks
 *   4. ble_peripheral_init Bluetooth, bonds, advertising
 *   5. fw_update_start     trial-image acceptance (confirm or revert)
 *   6. supervisor          watchdog fed only while every checkpoint is alive
 *   7. swim_start          swim profile: sonar wall alerts and haptics
 *
 * The main loop then runs once a second: it reports its own checkpoint, runs
 * the fleet telemetry poll and the demo services, and probes the BLE
 * controller every CONFIG_AQUATAP_BLE_PROBE_PERIOD_S seconds for the BLE
 * checkpoint.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include "ble_peripheral.h"
#include "fleet.h"
#include "fw_policy.h"
#include "fw_update.h"
#include "imu_demo.h"
#include "swim.h"
#include "swim_imu.h"
#include "sys_health.h"

#if __has_include(<zephyr/app_version.h>)
#include <zephyr/app_version.h> /* generated from aquatap_ble/VERSION */
#define AQUATAP_BUILD_VERSION APP_VERSION_EXTENDED_STRING
#else
#define AQUATAP_BUILD_VERSION "unversioned"
#endif

LOG_MODULE_REGISTER(aquatap, CONFIG_AQUATAP_LOG_LEVEL);

static const struct gpio_dt_spec status_led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);

/* Fault indication when Bluetooth could not be brought up in safe mode:
 * three short blinks every two seconds (SEC-06: never fail silently).
 */
static void fault_blink(uint32_t pass)
{
	uint32_t phase = pass % 4U;

	if (!gpio_is_ready_dt(&status_led)) {
		return;
	}
	for (uint32_t i = 0; (phase == 0U) && (i < 3U); i++) {
		(void)gpio_pin_set_dt(&status_led, 1);
		k_msleep(80);
		(void)gpio_pin_set_dt(&status_led, 0);
		k_msleep(120);
	}
}

int main(void)
{
	struct fw_version running = { 0 };
	uint32_t running_packed = 0;
	uint32_t selftest;
	int ble_err;
	int imu_error;
	int swim_error;
	uint32_t pass = 0;

	if (fw_update_read_running_version(&running) == 0) {
		running_packed = fw_version_pack(&running);
	}

	sys_health_init(running_packed);
	imu_error = imu_demo_init(sys_health_safe_mode());
	if (imu_error) {
		LOG_ERR("IMU initialization failed (%d)", imu_error);
	}
	swim_error = swim_init(sys_health_safe_mode());
	if (swim_error) {
		LOG_ERR("swim mode initialization failed (%d)", swim_error);
	}
	imu_error = swim_imu_init(sys_health_safe_mode());
	if (imu_error) {
		LOG_ERR("swim IMU initialization failed (%d)", imu_error);
	}

	LOG_INF("AquaTap %s starting (image %u.%u.%u+%u)%s", AQUATAP_BUILD_VERSION,
		running.major, running.minor, running.revision, running.build,
		sys_health_safe_mode() ? " in SAFE MODE" : "");

	selftest = sys_health_selftest();

	(void)fw_update_init();

	ble_err = ble_peripheral_init(sys_health_safe_mode());
	if (ble_err) {
		LOG_ERR("BLE unavailable (%d)", ble_err);
	}

	fw_update_start();
	sys_health_supervisor_start();
	imu_demo_start();
	swim_start();
	swim_imu_start();

	if (selftest != 0) {
		LOG_ERR("running with failed self-tests: %s", sys_health_selftest_str(selftest));
	}

	while (1) {
		k_sleep(K_SECONDS(1));
		pass++;

		sys_health_checkpoint(SYS_CP_MAIN);
		fleet_poll();

		if (ble_err == 0) {
			ble_peripheral_periodic();

			if ((pass % CONFIG_AQUATAP_BLE_PROBE_PERIOD_S) == 0U) {
				int rc = ble_peripheral_probe();

				if (rc == 0) {
					sys_health_checkpoint(SYS_CP_BLE);
				} else {
					LOG_ERR("BLE controller probe failed: %d", rc);
				}
			}
		} else if (sys_health_safe_mode()) {
			fault_blink(pass);
		}
	}
	return 0;
}
