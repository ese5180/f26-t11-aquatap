/* Onboard accelerometer and externally observable bench instrumentation.
 * SPDX-License-Identifier: Apache-2.0
 */
#include "imu_demo.h"
#include "motion_policy.h"
#include "sys_health.h"
#include "ble_peripheral.h"
#include "power_policy.h"

#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/pm/device.h>
#include <zephyr/sys/printk.h>

LOG_MODULE_REGISTER(imu_demo, CONFIG_AQUATAP_LOG_LEVEL);

#define IMU_NODE DT_NODELABEL(lsm6ds3tr_c)
static const struct device *const imu = DEVICE_DT_GET(IMU_NODE);
static const struct i2c_dt_spec imu_bus = I2C_DT_SPEC_GET(IMU_NODE);
static const struct device *const trace_uart = DEVICE_DT_GET(DT_NODELABEL(uart0));
static const struct gpio_dt_spec sample_pin =
	GPIO_DT_SPEC_GET(DT_ALIAS(aquatap_imu_sample), gpios);
static const struct gpio_dt_spec event_pin =
	GPIO_DT_SPEC_GET(DT_ALIAS(aquatap_imu_alert), gpios);
static const struct gpio_dt_spec fault_pin =
	GPIO_DT_SPEC_GET(DT_ALIAS(aquatap_imu_fault), gpios);
static const struct gpio_dt_spec motion_led = GPIO_DT_SPEC_GET(DT_ALIAS(led1), gpios);
static const struct gpio_dt_spec idle_pin =
	GPIO_DT_SPEC_GET(DT_ALIAS(aquatap_low_power), gpios);

static const struct motion_config policy_config = {
	.threshold_mg = CONFIG_AQUATAP_IMU_THRESHOLD_MG,
	.hold_ms = CONFIG_AQUATAP_IMU_HOLD_MS,
	.cooldown_ms = CONFIG_AQUATAP_IMU_COOLDOWN_MS,
	.stale_ms = 5U * CONFIG_AQUATAP_IMU_PERIOD_MS,
};
static struct motion_state policy;
static bool ready;
static bool started;
static uint8_t register_report[3];
static bool trace_suspended;
#if defined(CONFIG_AQUATAP_LOW_POWER)
/* UART0 must have exactly one owner while we suspend it explicitly. */
BUILD_ASSERT(!IS_ENABLED(CONFIG_UART_CONSOLE) && !IS_ENABLED(CONFIG_LOG_BACKEND_UART));
BUILD_ASSERT(!IS_ENABLED(CONFIG_PM_DEVICE_RUNTIME));
static struct power_state power;
static bool power_failed;
#endif

K_SEM_DEFINE(sample_due, 0, 1);

static void sample_tick(struct k_timer *timer)
{
	ARG_UNUSED(timer);
	k_sem_give(&sample_due);
}
K_TIMER_DEFINE(sample_timer, sample_tick, NULL);

static void trace_line(const char *text)
{
	if (trace_suspended) {
		return;
	}
	while (*text != '\0') {
		uart_poll_out(trace_uart, (unsigned char)*text++);
	}
}

static void report_configuration(void)
{
	char line[192];
	snprintk(line, sizeof(line),
		 "IMUCFG,whoami=0x%02x,ctrl1=0x%02x,ctrl2=0x%02x,period_ms=%u,"
		 "threshold_mg=%u,hold_ms=%u,cooldown_ms=%u\r\n",
		 register_report[0], register_report[1], register_report[2],
		 CONFIG_AQUATAP_IMU_PERIOD_MS, policy_config.threshold_mg,
		 policy_config.hold_ms, policy_config.cooldown_ms);
	trace_line(line);
#if defined(CONFIG_AQUATAP_LOW_POWER)
	snprintk(line, sizeof(line), "POWERCFG,idle_ms=%u,adv_ms=%u\r\n",
		 CONFIG_AQUATAP_IDLE_TIMEOUT_MS, CONFIG_AQUATAP_IDLE_ADV_INTERVAL_MS);
	trace_line(line);
#endif
}

/* Called only by the sampling thread, after the motion output is updated.
 * A high D3 acknowledges both slow advertising and a suspended UART. IMU
 * acquisition remains unchanged. Connected BLE, including DFU, stays active.
 */
static int power_step(uint64_t now, bool motion, bool fault)
{
#if defined(CONFIG_AQUATAP_LOW_POWER)
	bool idle = power_update(&power, now, CONFIG_AQUATAP_IDLE_TIMEOUT_MS,
		motion, ble_peripheral_is_connected(), fault || power_failed);
	int error = 0;

	ble_peripheral_set_idle(idle);
	if (!idle || !ble_peripheral_idle_ready()) {
		error = gpio_pin_set_dt(&idle_pin, 0);
		if (trace_suspended) {
			int rc = pm_device_action_run(trace_uart, PM_DEVICE_ACTION_RESUME);
			if (rc == 0 || rc == -EALREADY) {
				trace_suspended = false;
				trace_line("POWER,active\r\n");
				report_configuration();
			} else {
				error = rc;
			}
		}
	} else {
		if (!trace_suspended) {
			trace_line("POWER,suspending_uart\r\n");
			error = pm_device_action_run(trace_uart, PM_DEVICE_ACTION_SUSPEND);
			/* Avoid polling a potentially partially suspended device even
			 * on failure. Recovery resumes it or the watchdog restarts us.
			 */
			trace_suspended = true;
			if (error == -EALREADY) {
				error = 0;
			}
		}
		if (!error) {
			error = gpio_pin_set_dt(&idle_pin, 1);
		}
	}
	if (error) {
		power_failed = true;
		ble_peripheral_set_idle(false);
		(void)gpio_pin_set_dt(&idle_pin, 0);
		LOG_ERR("low-power transition failed: %d", error);
	}
	return power_failed ? -EIO : 0;
#else
	ARG_UNUSED(now);
	ARG_UNUSED(motion);
	ARG_UNUSED(fault);
	return 0;
#endif
}

/* Green LED belongs to this module; the red IAS LED stays under BLE control. */
static int set_outputs(bool active, bool fault)
{
	int error = gpio_pin_set_dt(&event_pin, active);
	int led_error = gpio_pin_set_dt(&motion_led, active);
	int fault_error = gpio_pin_set_dt(&fault_pin, fault);
	return error ? error : (led_error ? led_error : fault_error);
}

static void sample_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a);
	ARG_UNUSED(b);
	ARG_UNUSED(c);
	uint32_t sequence = 0;

	while (1) {
		struct sensor_value acceleration[3];
		int32_t mg[3] = {0};
		char line[160];
		int error;
		uint32_t begin;
		uint32_t read_us;
		uint64_t now;
		struct motion_result result;

		k_sem_take(&sample_due, K_FOREVER);
		begin = k_cycle_get_32();
		error = gpio_pin_set_dt(&sample_pin, 1);
		if (error == 0) {
			error = sensor_sample_fetch_chan(imu, SENSOR_CHAN_ACCEL_XYZ);
		}
		if (error == 0) {
			error = sensor_channel_get(imu, SENSOR_CHAN_ACCEL_XYZ, acceleration);
		}
		if (error == 0) {
			for (int i = 0; i < 3; i++) {
				mg[i] = (int32_t)(sensor_value_to_micro(&acceleration[i]) * 1000 / SENSOR_G);
			}
		}
		if (gpio_pin_set_dt(&sample_pin, 0) != 0) {
			error = -EIO;
		}
		read_us = k_cyc_to_us_floor32((uint32_t)(k_cycle_get_32() - begin));
		now = (uint64_t)k_uptime_get();
		result = motion_update(&policy, &policy_config, mg, error == 0, now);
		if (set_outputs(result.active, result.fault) != 0) {
			error = -EIO;
			(void)set_outputs(false, true);
		}
		if (power_step(now, result.delta_mg >= policy_config.threshold_mg,
			       error != 0 || result.fault) != 0) {
			error = -EIO;
			(void)set_outputs(false, true);
		}
		if (error == 0 && !result.fault) {
			sys_health_checkpoint(SYS_CP_IMU);
		} else {
			LOG_ERR("IMU sample/output failure: %d, policy fault=%u", error, result.fault);
		}
		/* D6 UART, 115200 8N1. Output follows the measured GPIO transitions. */
		if (!trace_suspended) {
			snprintk(line, sizeof(line), "IMU,%llu,%d,%d,%d,%u,%u,%u,%u,%u,%d\r\n",
				 (unsigned long long)now, mg[0], mg[1], mg[2], result.delta_mg,
				 result.triggered, result.active, result.event_count, read_us,
				 error ? error : (result.fault ? -ESTALE : 0));
			trace_line(line);
			if ((++sequence % 100U) == 0U) {
				report_configuration();
			}
		}
	}
}

K_THREAD_DEFINE(imu_thread_id, 2048, sample_thread, NULL, NULL, NULL, 5, 0, SYS_FOREVER_MS);

int imu_demo_init(bool safe_mode)
{
	const struct gpio_dt_spec *const pins[] = {
		&sample_pin, &event_pin, &fault_pin, &motion_led, &idle_pin,
	};
	struct sensor_value odr = { .val1 = 104 };
	struct sensor_value gyro_off = {0};
	struct sensor_value range;
	struct sensor_value acceleration[3];
	int error;

	ready = false;
	for (size_t i = 0; i < ARRAY_SIZE(pins); i++) {
		if (!gpio_is_ready_dt(pins[i])) {
			return -ENODEV;
		}
		error = gpio_pin_configure_dt(pins[i], GPIO_OUTPUT_INACTIVE);
		if (error) {
			return error;
		}
	}
	(void)set_outputs(false, true);
	if (safe_mode) {
		return 0; /* Remain recoverable over BLE; no sensor worker in safe mode. */
	}
	if (!motion_config_valid(&policy_config) || !device_is_ready(imu) ||
	    !device_is_ready(trace_uart) || !i2c_is_ready_dt(&imu_bus)) {
		return -ENODEV;
	}
	sensor_g_to_ms2(4, &range);
	error = sensor_attr_set(imu, SENSOR_CHAN_ACCEL_XYZ, SENSOR_ATTR_FULL_SCALE, &range);
	if (!error) {
		error = sensor_attr_set(imu, SENSOR_CHAN_ACCEL_XYZ, SENSOR_ATTR_SAMPLING_FREQUENCY, &odr);
	}
	if (!error) {
		error = sensor_attr_set(imu, SENSOR_CHAN_GYRO_XYZ, SENSOR_ATTR_SAMPLING_FREQUENCY, &gyro_off);
	}
	if (!error) {
		error = i2c_reg_read_byte_dt(&imu_bus, 0x0f, &register_report[0]);
	}
	if (!error) {
		error = i2c_reg_read_byte_dt(&imu_bus, 0x10, &register_report[1]);
	}
	if (!error) {
		error = i2c_reg_read_byte_dt(&imu_bus, 0x11, &register_report[2]);
	}
	if (error) {
		return error;
	}
	if ((register_report[1] & 0xfcU) != 0x48U || (register_report[2] & 0xf0U) != 0U) {
		return -EIO;
	}
	k_msleep(20);
	error = sensor_sample_fetch_chan(imu, SENSOR_CHAN_ACCEL_XYZ);
	if (!error) {
		error = sensor_channel_get(imu, SENSOR_CHAN_ACCEL_XYZ, acceleration);
	}
	if (error) {
		return error;
	}
	motion_reset(&policy);
	error = set_outputs(false, false);
	if (error) {
		return error;
	}
	ready = true;
	LOG_INF("IMU configured: WHO_AM_I=0x%02x, CTRL1_XL=0x%02x, CTRL2_G=0x%02x",
		register_report[0], register_report[1], register_report[2]);
	return 0;
}

bool imu_demo_ready(void)
{
	return ready;
}

void imu_demo_start(void)
{
	if (ready && !started) {
		started = true;
		report_configuration();
		k_thread_start(imu_thread_id);
		k_timer_start(&sample_timer, K_MSEC(CONFIG_AQUATAP_IMU_PERIOD_MS),
			      K_MSEC(CONFIG_AQUATAP_IMU_PERIOD_MS));
	}
}
