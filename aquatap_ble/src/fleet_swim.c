/*
 * AquaTap product measurements in every Memfault heartbeat (fleet + swim
 * profiles). Values come from the live swim, sonar and IMU snapshots through
 * swim_telemetry_compute(); nothing here is synthesized. Called once a second
 * from fleet_poll(), so each heartbeat carries the latest second's state.
 *
 * SPDX-License-Identifier: Apache-2.0
 */
#include <memfault/metrics/metrics.h>

#include "fleet.h"
#include "sonar.h"
#include "swim.h"
#include "swim_imu.h"
#include "swim_telemetry.h"

void fleet_swim_collect_metrics(void)
{
	struct swim_status swim;
	struct swim_imu_status imu;
	struct sonar_stats sonar;
	struct swim_telemetry t;

	swim_get_status(&swim);
	swim_imu_get_status(&imu);
	sonar_get_stats(&sonar);
	swim_telemetry_compute(&t, &swim, &imu, &sonar);

	MEMFAULT_METRIC_SET_SIGNED(swim_wall_distance_mm, t.wall_distance_mm);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_echo_valid, t.echo_valid);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_sonar_ok, t.sonar_ok);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_sonar_frames, t.sonar_frames);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_sonar_checksum_errors, t.sonar_checksum_errors);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_haptic_ok, t.haptic_ok);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_imu_ok, t.imu_ok);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_alert_stage, t.alert_stage);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_motor_command_pct, t.motor_command_pct);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_lengths, t.lengths);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_session_s, t.session_s);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_imu_samples, t.imu_samples);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_imu_errors, t.imu_errors);
	/* Prototype candidates for pool tuning, not validated stroke/turn counts. */
	MEMFAULT_METRIC_SET_UNSIGNED(swim_proto_stroke_candidates, t.proto_stroke_candidates);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_proto_turn_candidates, t.proto_turn_candidates);
	MEMFAULT_METRIC_SET_UNSIGNED(swim_proto_cycles_per_min_x10, t.proto_cycles_per_min_x10);
}
