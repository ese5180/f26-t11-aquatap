/* Swim mode thread: sonar -> wall-alert stage -> haptic cue, plus laps.
 * See swim.h. SPDX-License-Identifier: Apache-2.0
 */
#include "swim.h"
#include "swim_imu.h"
#include "haptic.h"
#include "sonar.h"
#include "sys_health.h"

#include <errno.h>
#include <string.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/settings/settings.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/util.h>

LOG_MODULE_REGISTER(swim, CONFIG_AQUATAP_LOG_LEVEL);

BUILD_ASSERT(CONFIG_AQUATAP_SWIM_TURN_MM < CONFIG_AQUATAP_SWIM_CLOSE_MM &&
	     CONFIG_AQUATAP_SWIM_CLOSE_MM < CONFIG_AQUATAP_SWIM_RANGE_MM,
	     "alert distances must be ordered TURN < CLOSE < RANGE");
BUILD_ASSERT(CONFIG_AQUATAP_SWIM_HYSTERESIS_MM <
	     CONFIG_AQUATAP_SWIM_CLOSE_MM - CONFIG_AQUATAP_SWIM_TURN_MM &&
	     CONFIG_AQUATAP_SWIM_HYSTERESIS_MM <
	     CONFIG_AQUATAP_SWIM_RANGE_MM - CONFIG_AQUATAP_SWIM_CLOSE_MM,
	     "hysteresis must be smaller than the gaps between alert distances");

#define SONAR_MAX_RANGE_MM 6000U	/* SEN0599 rated range under water */
#define HAPTIC_RETRY_MS 5000
#define TEST_CUE_MS 3000
#define STATUS_NOTIFY_MS 1000
#define TRACE_MS 1000
#define LEVEL_UNKNOWN 0xFFU
/* Until the first frame, alternate between the documented SEN0599 rate and
 * the 9600 baud of other DYP UART sensors.
 */
#define AUTOBAUD_MS 2000
static const uint32_t sonar_bauds[] = { 115200, 9600 };

static const struct gpio_dt_spec cue_led = GPIO_DT_SPEC_GET(DT_ALIAS(aquatap_cue_led), gpios);

/* Shared with BLE callbacks; protected by lock. */
static K_MUTEX_DEFINE(lock);
static struct swim_zones zones = {
	.range_mm = CONFIG_AQUATAP_SWIM_RANGE_MM,
	.close_mm = CONFIG_AQUATAP_SWIM_CLOSE_MM,
	.turn_mm = CONFIG_AQUATAP_SWIM_TURN_MM,
	.hysteresis_mm = CONFIG_AQUATAP_SWIM_HYSTERESIS_MM,
};
static struct swim_session session;
static struct swim_status status = { .stage = SWIM_STAGE_FAULT, .distance_mm = SWIM_DISTANCE_NONE };

static atomic_t new_session_requested;
static atomic_t test_cue_requested; /* stage + 1; 0 = none */

static bool sonar_ok;
static bool ready;
static bool started;

/* Owned by the swim thread. */
static struct swim_alert_state alert;

K_SEM_DEFINE(tick_due, 0, 1);

static void tick(struct k_timer *timer)
{
	ARG_UNUSED(timer);
	k_sem_give(&tick_due);
}
K_TIMER_DEFINE(tick_timer, tick, NULL);

static bool zones_acceptable(const struct swim_zones *z)
{
	return swim_zones_valid(z) && z->range_mm <= SONAR_MAX_RANGE_MM;
}

static uint32_t elapsed(int64_t now, int64_t since)
{
	int64_t d = now - since;

	return d <= 0 ? 0U : (d > UINT32_MAX ? UINT32_MAX : (uint32_t)d);
}

/* Motor level for this tick. A requested test cue wins; then the wall
 * stages; a lap milestone plays only while the lane ahead is clear.
 */
static uint8_t cue_for(enum swim_stage stage, int64_t now, bool testing, uint8_t test_stage,
		       int64_t test_start, bool milestone, int64_t milestone_start)
{
	if (testing) {
		return swim_cue_level((enum swim_stage)test_stage, elapsed(now, test_start), 0);
	}
	if (stage == SWIM_STAGE_CLEAR && milestone) {
		return swim_milestone_level(elapsed(now, milestone_start));
	}
	return swim_cue_level(stage, elapsed(now, (int64_t)alert.stage_since_ms),
			      CONFIG_AQUATAP_SWIM_TURN_BUZZ_MAX_MS);
}

static void swim_thread(void *p1, void *p2, void *p3)
{
	ARG_UNUSED(p1);
	ARG_UNUSED(p2);
	ARG_UNUSED(p3);

	struct swim_alert_config alert_cfg = {
		.max_range_mm = SONAR_MAX_RANGE_MM,
		.stale_ms = CONFIG_AQUATAP_SONAR_STALE_MS,
	};
	const struct swim_session_config session_cfg = {
		.away_ms = CONFIG_AQUATAP_SWIM_AWAY_MS,
		.min_lap_ms = CONFIG_AQUATAP_SWIM_MIN_LAP_MS,
	};
	int64_t now = k_uptime_get();
	int64_t last_trigger = now - CONFIG_AQUATAP_SONAR_PERIOD_MS;
	int64_t last_notify = now;
	int64_t last_trace = now;
	int64_t haptic_retry = now + HAPTIC_RETRY_MS;
	int64_t baud_since = now;
	size_t baud_index = 0;
	bool baud_locked = false;
	int64_t milestone_start = 0;
	int64_t test_start = 0;
	bool milestone = false;
	bool testing = false;
	uint8_t test_stage = SWIM_STAGE_CLEAR;
	uint8_t applied = LEVEL_UNKNOWN;
	enum swim_stage previous = SWIM_STAGE_COUNT;

	swim_alert_reset(&alert, (uint64_t)now);
	k_mutex_lock(&lock, K_FOREVER);
	swim_session_reset(&session, (uint64_t)now);
	k_mutex_unlock(&lock);

	while (1) {
		enum swim_stage stage = alert.stage;
		bool sampled = false;
		bool lap;
		bool notify = false;
		struct swim_imu_status imu_status;
		uint16_t distance_mm;
		uint32_t laps;
		uint8_t level;
		int requested;

		k_sem_take(&tick_due, K_FOREVER);
		now = k_uptime_get();

		if (now - last_trigger >= CONFIG_AQUATAP_SONAR_PERIOD_MS) {
			sonar_trigger();
			last_trigger = now;
		}

		k_mutex_lock(&lock, K_FOREVER);
		alert_cfg.zones = zones;
		if (atomic_cas(&new_session_requested, 1, 0)) {
			swim_session_reset(&session, (uint64_t)now);
			milestone = false;
			notify = true;
			LOG_INF("new swim session");
			swim_imu_new_session();
		}
		k_mutex_unlock(&lock);

		/* Wall-alert stage from every frame received since the last tick. */
		while (sonar_read(&distance_mm)) {
			stage = swim_alert_update(&alert, &alert_cfg, true, distance_mm,
						  (uint64_t)now);
			sampled = true;
		}
		if (!sampled) {
			stage = swim_alert_update(&alert, &alert_cfg, false, 0, (uint64_t)now);
		}

		if (!baud_locked) {
			struct sonar_stats st;

			sonar_get_stats(&st);
			if (st.frames > 0U) {
				baud_locked = true;
				LOG_INF("sonar answering at %u baud", st.baud);
			} else if (now - baud_since >= AUTOBAUD_MS) {
				baud_index = (baud_index + 1U) % ARRAY_SIZE(sonar_bauds);
				baud_since = now;
				if (sonar_set_baud(sonar_bauds[baud_index]) != 0) {
					baud_locked = true; /* runtime configuration unsupported */
				}
			}
		}

		k_mutex_lock(&lock, K_FOREVER);
		lap = swim_session_update(&session, &session_cfg, stage, (uint64_t)now);
		laps = session.laps;
		k_mutex_unlock(&lock);
		if (lap) {
			notify = true;
			LOG_INF("lap %u", laps);
			if (CONFIG_AQUATAP_SWIM_LAP_CUE_EVERY > 0 &&
			    (laps % CONFIG_AQUATAP_SWIM_LAP_CUE_EVERY) == 0U) {
				milestone = true;
				milestone_start = now;
			}
		}
		if (milestone && elapsed(now, milestone_start) >= SWIM_MILESTONE_MS) {
			milestone = false;
		}

		requested = (int)atomic_set(&test_cue_requested, 0);
		if (requested > 0) {
			testing = true;
			test_stage = (uint8_t)(requested - 1);
			test_start = now;
			LOG_INF("test cue: %s", swim_stage_name((enum swim_stage)test_stage));
		}
		if (testing && elapsed(now, test_start) >= TEST_CUE_MS) {
			testing = false;
		}

		/* Haptic output; the blue LED mirrors the motor. */
		level = cue_for(stage, now, testing, test_stage, test_start, milestone,
				milestone_start);
		if (level != applied) {
			if (haptic_ready() && haptic_set(level) != 0) {
				LOG_ERR("haptic write failed; retrying in %d ms", HAPTIC_RETRY_MS);
				haptic_retry = now + HAPTIC_RETRY_MS;
			}
			(void)gpio_pin_set_dt(&cue_led, level > 0U);
			applied = level;
		}
		if (!haptic_ready() && now >= haptic_retry) {
			haptic_retry = now + HAPTIC_RETRY_MS;
			if (haptic_init() == 0) {
				applied = LEVEL_UNKNOWN; /* re-apply on the next tick */
				LOG_INF("haptic driver recovered");
			}
		}

		swim_imu_get_status(&imu_status);
		k_mutex_lock(&lock, K_FOREVER);
		status.stage = (uint8_t)stage;
		status.distance_mm = alert.filtered_mm;
		status.motor_percent = level;
		status.laps = session.laps;
		status.session_ms = elapsed(now, (int64_t)session.start_ms);
		status.flags = (stage != SWIM_STAGE_FAULT ? SWIM_FLAG_SENSOR_OK : 0U) |
			       (haptic_ready() ? SWIM_FLAG_HAPTIC_OK : 0U) |
			       (session.logged >= SWIM_LAP_LOG_MAX ? SWIM_FLAG_LOG_FULL : 0U) |
			       (testing ? SWIM_FLAG_TEST_CUE : 0U) |
			       (imu_status.valid ? SWIM_FLAG_IMU_OK : 0U);
		k_mutex_unlock(&lock);

		if (stage != previous) {
			LOG_INF("stage %s (%u mm)", swim_stage_name(stage), alert.filtered_mm);
			previous = stage;
			notify = true;
		}
		if (notify || now - last_notify >= STATUS_NOTIFY_MS) {
			swim_gatt_status_changed();
			last_notify = now;
		}

		if (IS_ENABLED(CONFIG_AQUATAP_SWIM_TRACE) && now - last_trace >= TRACE_MS) {
			struct sonar_stats st;

			sonar_get_stats(&st);
			LOG_INF("SWIM dist=%u stage=%s motor=%u%% laps=%u | sonar frames=%u/%u "
				"rx=%uB last=%08x baud=%u csum=%u | haptic %s",
				alert.filtered_mm, swim_stage_name(stage), level, laps, st.frames,
				st.triggers, st.rx_bytes, st.last_bytes, st.baud,
				st.checksum_errors, haptic_diag());
			last_trace = now;
		}

		sys_health_checkpoint(SYS_CP_SWIM);
	}
}

K_THREAD_DEFINE(swim_thread_id, 2048, swim_thread, NULL, NULL, NULL, 5, 0, SYS_FOREVER_MS);

int swim_init(bool safe_mode)
{
	int err;

	ready = false;
	if (!gpio_is_ready_dt(&cue_led)) {
		return -ENODEV;
	}
	err = gpio_pin_configure_dt(&cue_led, GPIO_OUTPUT_INACTIVE);
	if (err) {
		return err;
	}
	if (safe_mode) {
		return 0; /* Stay recoverable over BLE; no swim worker in safe mode. */
	}

	err = sonar_init();
	if (err) {
		LOG_ERR("sonar UART not ready: %d", err);
		return err;
	}
	sonar_ok = true;

	err = haptic_init();
	if (err) {
		LOG_ERR("no DRV2605 on the D4/D5 I2C bus (%d): LED cue only, retrying", err);
		return err;
	}
	ready = true;
	return 0;
}

bool swim_ready(void)
{
	return ready;
}

void swim_start(void)
{
	if (sonar_ok && !started) {
		started = true;
		LOG_INF("swim mode: RANGE %u mm, CLOSE %u mm, TURN %u mm, sonar every %u ms",
			zones.range_mm, zones.close_mm, zones.turn_mm,
			CONFIG_AQUATAP_SONAR_PERIOD_MS);
		k_thread_start(swim_thread_id);
		k_timer_start(&tick_timer, K_MSEC(CONFIG_AQUATAP_SWIM_TICK_MS),
			      K_MSEC(CONFIG_AQUATAP_SWIM_TICK_MS));
	}
}

void swim_get_status(struct swim_status *out)
{
	k_mutex_lock(&lock, K_FOREVER);
	*out = status;
	k_mutex_unlock(&lock);
}

size_t swim_copy_laps(uint16_t first, struct swim_lap *out, size_t max, uint16_t *logged)
{
	size_t n = 0;

	k_mutex_lock(&lock, K_FOREVER);
	*logged = session.logged;
	if (first < session.logged) {
		n = MIN(max, (size_t)(session.logged - first));
		memcpy(out, &session.log[first], n * sizeof(*out));
	}
	k_mutex_unlock(&lock);
	return n;
}

void swim_request_new_session(void)
{
	atomic_set(&new_session_requested, 1);
}

int swim_request_test_cue(uint8_t stage)
{
	if (stage >= SWIM_STAGE_COUNT) {
		return -EINVAL;
	}
	atomic_set(&test_cue_requested, (atomic_val_t)stage + 1);
	return 0;
}

void swim_get_zones(struct swim_zones *out)
{
	k_mutex_lock(&lock, K_FOREVER);
	*out = zones;
	k_mutex_unlock(&lock);
}

int swim_set_zones(const struct swim_zones *z)
{
	int err = 0;

	if (z == NULL || !zones_acceptable(z)) {
		return -EINVAL;
	}
	k_mutex_lock(&lock, K_FOREVER);
	zones = *z;
	k_mutex_unlock(&lock);
	LOG_INF("alert distances set: RANGE %u, CLOSE %u, TURN %u, hysteresis %u mm",
		z->range_mm, z->close_mm, z->turn_mm, z->hysteresis_mm);
#if defined(CONFIG_SETTINGS)
	err = settings_save_one("swim/zones", z, sizeof(*z));
	if (err) {
		LOG_ERR("alert distances not saved: %d", err);
	}
#endif
	return err;
}

#if defined(CONFIG_SETTINGS)
static int swim_settings_set(const char *name, size_t len, settings_read_cb read_cb, void *cb_arg)
{
	struct swim_zones loaded;
	const char *next;

	if (!settings_name_steq(name, "zones", &next) || next != NULL) {
		return -ENOENT;
	}
	if (len != sizeof(loaded) || read_cb(cb_arg, &loaded, sizeof(loaded)) != sizeof(loaded)) {
		return -EINVAL;
	}
	if (!zones_acceptable(&loaded)) {
		LOG_WRN("stored alert distances rejected; keeping defaults");
		return 0;
	}
	k_mutex_lock(&lock, K_FOREVER);
	zones = loaded;
	k_mutex_unlock(&lock);
	LOG_INF("alert distances from settings: RANGE %u, CLOSE %u, TURN %u mm",
		loaded.range_mm, loaded.close_mm, loaded.turn_mm);
	return 0;
}

SETTINGS_STATIC_HANDLER_DEFINE(swim, "swim", NULL, swim_settings_set, NULL, NULL);
#endif
