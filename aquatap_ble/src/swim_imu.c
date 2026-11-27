/* Six-axis acquisition on the Sense internal I2C bus; no UART0/debug-pin ownership.
 * SPDX-License-Identifier: Apache-2.0 */
#include "swim_imu.h"
#include "swim_motion_policy.h"
#include "swim.h"
#include "sys_health.h"
#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/atomic.h>

LOG_MODULE_REGISTER(swim_imu, CONFIG_AQUATAP_LOG_LEVEL);
#define IMU_NODE DT_NODELABEL(lsm6ds3tr_c)
static const struct device *const imu = DEVICE_DT_GET(IMU_NODE);
static const struct i2c_dt_spec bus = I2C_DT_SPEC_GET(IMU_NODE);
static K_MUTEX_DEFINE(imu_lock);
static struct swim_imu_status snapshot;
static struct swim_motion_state motion;
static atomic_t reset_requested;
static bool ready, started;
static int64_t last_good_ms;
static const struct swim_motion_config config = {
	.stroke_high_mg = CONFIG_AQUATAP_SWIM_STROKE_THRESHOLD_MG,
	.stroke_release_mg = 100,
	.stroke_cooldown_ms = 400,
	.gap_ms = 100,
	.turn_angle_mdeg = 120000,
};
K_SEM_DEFINE(imu_tick_due, 0, 1);
static void imu_tick(struct k_timer *timer) { ARG_UNUSED(timer); k_sem_give(&imu_tick_due); }
K_TIMER_DEFINE(imu_timer, imu_tick, NULL);

static int read_axes(int32_t accel_mg[3], int32_t gyro_mdps[3])
{
	struct sensor_value a[3], g[3];
	int err = sensor_sample_fetch(imu);
	if (!err) { err = sensor_channel_get(imu, SENSOR_CHAN_ACCEL_XYZ, a); }
	if (!err) { err = sensor_channel_get(imu, SENSOR_CHAN_GYRO_XYZ, g); }
	if (!err) {
		for (int i = 0; i < 3; i++) {
			accel_mg[i] = (int32_t)(sensor_value_to_micro(&a[i]) * 1000 / SENSOR_G);
			gyro_mdps[i] = (int32_t)(sensor_value_to_micro(&g[i]) * 180000 / 3141593);
		}
	}
	return err;
}

static void imu_thread(void *a, void *b, void *c)
{
	ARG_UNUSED(a); ARG_UNUSED(b); ARG_UNUSED(c);
	int64_t last_trace = k_uptime_get();
	while (1) {
		int32_t accel[3] = {0}, gyro[3] = {0};
		struct swim_status swim;
		struct swim_imu_status s;
		int err;
		int64_t now;
		k_sem_take(&imu_tick_due, K_FOREVER);
		err = read_axes(accel, gyro);
		now = k_uptime_get();
		swim_get_status(&swim);
		if (atomic_cas(&reset_requested, 1, 0)) { swim_motion_reset(&motion); }
		swim_motion_update(&motion, &config, accel, gyro, err == 0,
			swim.stage == SWIM_STAGE_CLEAR && swim.motor_percent == 0,
			swim.stage == SWIM_STAGE_CLOSE || swim.stage == SWIM_STAGE_TURN,
			(uint64_t)now);
		k_mutex_lock(&imu_lock, K_FOREVER);
		snapshot.valid = err == 0;
		snapshot.error = err;
		if (!err) {
			for (int i = 0; i < 3; i++) {
				snapshot.accel_mg[i] = accel[i]; snapshot.gyro_mdps[i] = gyro[i];
			}
			if (snapshot.samples < UINT32_MAX) { snapshot.samples++; }
			last_good_ms = now;
		} else if (snapshot.errors < UINT32_MAX) { snapshot.errors++; }
		snapshot.stroke_candidates = motion.stroke_candidates;
		snapshot.turn_candidates = motion.turn_candidates;
		snapshot.rate_x10 = motion.rate_x10;
		k_mutex_unlock(&imu_lock);
		/* Supervise worker liveness. A sensor read failure is reported without
		 * resetting working sonar/haptics or suppressing their alerts. */
		sys_health_checkpoint(SYS_CP_IMU);
		if (now - last_trace >= 1000) {
			swim_imu_get_status(&s);
			LOG_INF("IMU valid=%u samples=%u err=%d errors=%u age=%u ms "
				"accel_mg=%d,%d,%d gyro_mdps=%d,%d,%d "
				"stroke_candidates=%u rate_x10=%u turn_candidates=%u",
				s.valid, s.samples, s.error, s.errors, s.age_ms,
				s.accel_mg[0], s.accel_mg[1], s.accel_mg[2],
				s.gyro_mdps[0], s.gyro_mdps[1], s.gyro_mdps[2],
				s.stroke_candidates, s.rate_x10, s.turn_candidates);
			last_trace = now;
		}
	}
}
K_THREAD_DEFINE(swim_imu_thread_id, 2048, imu_thread, NULL, NULL, NULL, 6, 0, SYS_FOREVER_MS);

int swim_imu_init(bool safe_mode)
{
	struct sensor_value range, odr = { .val1 = 104 };
	int32_t a[3], g[3];
	uint8_t who, accel_ctrl, gyro_ctrl;
	int err;
	if (safe_mode) { return 0; }
	if (!device_is_ready(imu) || !i2c_is_ready_dt(&bus) || !swim_motion_config_valid(&config)) {
		err = -ENODEV; goto failed;
	}
	sensor_g_to_ms2(4, &range);
	err = sensor_attr_set(imu, SENSOR_CHAN_ACCEL_XYZ, SENSOR_ATTR_FULL_SCALE, &range);
	if (!err) { err = sensor_attr_set(imu, SENSOR_CHAN_ACCEL_XYZ, SENSOR_ATTR_SAMPLING_FREQUENCY, &odr); }
	sensor_degrees_to_rad(500, &range);
	if (!err) { err = sensor_attr_set(imu, SENSOR_CHAN_GYRO_XYZ, SENSOR_ATTR_FULL_SCALE, &range); }
	if (!err) { err = sensor_attr_set(imu, SENSOR_CHAN_GYRO_XYZ, SENSOR_ATTR_SAMPLING_FREQUENCY, &odr); }
	if (!err) { err = i2c_reg_read_byte_dt(&bus, 0x0f, &who); }
	if (!err) { err = i2c_reg_read_byte_dt(&bus, 0x10, &accel_ctrl); }
	if (!err) { err = i2c_reg_read_byte_dt(&bus, 0x11, &gyro_ctrl); }
	/* Read back identity, 104 Hz +/-4 g, and 104 Hz +/-500 degrees/s. */
	if (!err && (who != 0x6a || (accel_ctrl & 0xfc) != 0x48 || (gyro_ctrl & 0xfe) != 0x44)) {
		err = -EIO;
	}
	if (err) { goto failed; }
	k_msleep(20);
	err = read_axes(a, g);
	if (err) { goto failed; }
	ready = true;
	snapshot.ready = true;
	swim_motion_reset(&motion);
	LOG_INF("IMU ready: who=0x%02x accel=0x%02x gyro=0x%02x; "
		"104 Hz, +/-4 g, +/-500 dps, acquisition=%u ms; prototype motion metrics",
		who, accel_ctrl, gyro_ctrl, CONFIG_AQUATAP_SWIM_IMU_PERIOD_MS);
	return 0;
failed:
	snapshot.error = err;
	return err;
}

bool swim_imu_ready(void) { return ready; }
void swim_imu_start(void)
{
	if (ready && !started) {
		started = true;
		k_thread_start(swim_imu_thread_id);
		k_timer_start(&imu_timer, K_MSEC(CONFIG_AQUATAP_SWIM_IMU_PERIOD_MS),
			K_MSEC(CONFIG_AQUATAP_SWIM_IMU_PERIOD_MS));
	}
}
void swim_imu_get_status(struct swim_imu_status *out)
{
	k_mutex_lock(&imu_lock, K_FOREVER);
	*out = snapshot;
	out->age_ms = snapshot.samples ? (uint32_t)MIN((uint64_t)(k_uptime_get() - last_good_ms), UINT32_MAX) : UINT32_MAX;
	out->valid = snapshot.valid && out->age_ms <= config.gap_ms;
	if (!out->valid) { out->rate_x10 = 0; }
	k_mutex_unlock(&imu_lock);
}
void swim_imu_new_session(void) { atomic_set(&reset_requested, 1); }
