/* Memfault product-metric values and units (src/swim_telemetry.c).
 * SPDX-License-Identifier: Apache-2.0
 */
#include "swim_telemetry.h"

#include <assert.h>
#include <stdio.h>

#ifdef NDEBUG
#error "Swim telemetry tests require assertions"
#endif

static const struct swim_imu_status imu_fresh = {
	.ready = true, .valid = true, .samples = 5000, .errors = 3,
	.stroke_candidates = 42, .turn_candidates = 4, .rate_x10 = 311, .age_ms = 12,
};
static const struct sonar_stats sonar = { .frames = 1200, .checksum_errors = 2 };

static struct swim_status status(uint8_t stage, uint8_t flags, uint16_t mm)
{
	struct swim_status s = {
		.stage = stage, .flags = flags, .motor_percent = 0, .distance_mm = mm,
		.laps = 0, .session_ms = 0,
	};
	return s;
}

static void test_valid_echo_reports_millimetres(void)
{
	struct swim_status s = status(SWIM_STAGE_CLOSE, SWIM_FLAG_SENSOR_OK | SWIM_FLAG_HAPTIC_OK,
				      1716);
	struct swim_telemetry t;

	s.motor_percent = 80;
	s.laps = 9;
	s.session_ms = 61999;
	swim_telemetry_compute(&t, &s, &imu_fresh, &sonar);
	assert(t.wall_distance_mm == 1716 && t.echo_valid == 1 && t.sonar_ok == 1);
	assert(t.haptic_ok == 1 && t.alert_stage == SWIM_STAGE_CLOSE);
	assert(t.motor_command_pct == 80 && t.lengths == 9);
	assert(t.session_s == 61); /* whole seconds, truncated */
	assert(t.sonar_frames == 1200 && t.sonar_checksum_errors == 2);
}

static void test_healthy_sensor_without_echo(void)
{
	struct swim_status s = status(SWIM_STAGE_CLEAR, SWIM_FLAG_SENSOR_OK, SWIM_DISTANCE_NONE);
	struct swim_telemetry t;

	swim_telemetry_compute(&t, &s, &imu_fresh, &sonar);
	/* Unavailable distance is explicit, never the 65535 BLE sentinel. */
	assert(t.wall_distance_mm == SWIM_TELEMETRY_DISTANCE_UNAVAILABLE);
	assert(t.echo_valid == 0 && t.sonar_ok == 1);
	assert(t.alert_stage == SWIM_STAGE_CLEAR);
}

static void test_missing_or_stale_sensor(void)
{
	struct swim_status s = status(SWIM_STAGE_FAULT, SWIM_FLAG_HAPTIC_OK, SWIM_DISTANCE_NONE);
	struct swim_telemetry t;

	s.motor_percent = 60; /* the fault cue still drives the motor */
	swim_telemetry_compute(&t, &s, &imu_fresh, &sonar);
	assert(t.wall_distance_mm == SWIM_TELEMETRY_DISTANCE_UNAVAILABLE);
	assert(t.echo_valid == 0 && t.sonar_ok == 0 && t.haptic_ok == 1);
	assert(t.alert_stage == SWIM_STAGE_FAULT && t.motor_command_pct == 60);
}

static void test_inconsistent_inputs_are_not_reported_as_valid(void)
{
	struct swim_telemetry t;
	/* A stale distance left in the snapshot while the stage says fault. */
	struct swim_status s = status(SWIM_STAGE_FAULT, SWIM_FLAG_SENSOR_OK, 1500);

	swim_telemetry_compute(&t, &s, &imu_fresh, &sonar);
	assert(t.sonar_ok == 0 && t.echo_valid == 0 && t.wall_distance_mm == -1);
	/* Zero is the sensor's no-echo code, not a 0 mm wall. */
	s = status(SWIM_STAGE_CLEAR, SWIM_FLAG_SENSOR_OK, 0);
	swim_telemetry_compute(&t, &s, &imu_fresh, &sonar);
	assert(t.echo_valid == 0 && t.wall_distance_mm == -1);
	/* Out-of-range stage and motor values are clamped. */
	s = status(9, SWIM_FLAG_SENSOR_OK, 1000);
	s.motor_percent = 250;
	swim_telemetry_compute(&t, &s, &imu_fresh, &sonar);
	assert(t.alert_stage == SWIM_STAGE_FAULT && t.motor_command_pct == 100);
	assert(t.sonar_ok == 0);
}

static void test_imu_health_and_prototype_counters(void)
{
	struct swim_status s = status(SWIM_STAGE_CLEAR, SWIM_FLAG_SENSOR_OK, SWIM_DISTANCE_NONE);
	struct swim_imu_status imu = imu_fresh;
	struct swim_telemetry t;

	swim_telemetry_compute(&t, &s, &imu, &sonar);
	assert(t.imu_ok == 1 && t.imu_samples == 5000 && t.imu_errors == 3);
	assert(t.proto_stroke_candidates == 42 && t.proto_turn_candidates == 4);
	assert(t.proto_cycles_per_min_x10 == 311);

	/* Stale sample: health drops and the rate is not reported. */
	imu.valid = false;
	swim_telemetry_compute(&t, &s, &imu, &sonar);
	assert(t.imu_ok == 0 && t.proto_cycles_per_min_x10 == 0);
	assert(t.imu_samples == 5000 && t.proto_stroke_candidates == 42); /* totals kept */

	/* IMU never started (init failed or profile off). */
	imu = (struct swim_imu_status){ .ready = false, .valid = true, .errors = 1 };
	swim_telemetry_compute(&t, &s, &imu, &sonar);
	assert(t.imu_ok == 0 && t.imu_errors == 1);
}

static void test_without_sonar_counters(void)
{
	struct swim_status s = status(SWIM_STAGE_CLEAR, SWIM_FLAG_SENSOR_OK, 800);
	struct swim_telemetry t;

	swim_telemetry_compute(&t, &s, &imu_fresh, NULL);
	assert(t.sonar_frames == 0 && t.sonar_checksum_errors == 0);
	assert(t.wall_distance_mm == 800);
}

static void test_large_session_values(void)
{
	struct swim_status s = status(SWIM_STAGE_CLEAR, SWIM_FLAG_SENSOR_OK, SWIM_DISTANCE_NONE);
	struct swim_telemetry t;

	s.laps = 70000;	/* Memfault keeps the full count; BLE saturates at 65535 */
	s.session_ms = UINT32_MAX;
	swim_telemetry_compute(&t, &s, &imu_fresh, &sonar);
	assert(t.lengths == 70000 && t.session_s == UINT32_MAX / 1000U);
}

int main(void)
{
	unsigned int count = 0;
#define RUN(test) do { test(); count++; puts("PASS " #test); } while (0)
	RUN(test_valid_echo_reports_millimetres);
	RUN(test_healthy_sensor_without_echo);
	RUN(test_missing_or_stale_sensor);
	RUN(test_inconsistent_inputs_are_not_reported_as_valid);
	RUN(test_imu_health_and_prototype_counters);
	RUN(test_without_sonar_counters);
	RUN(test_large_session_values);
	printf("%u swim telemetry tests passed\n", count);
	return 0;
}
