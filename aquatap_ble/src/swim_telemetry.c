/* AquaTap product measurements for Memfault (see swim_telemetry.h).
 * SPDX-License-Identifier: Apache-2.0
 */
#include "swim_telemetry.h"

#include <string.h>

void swim_telemetry_compute(struct swim_telemetry *out, const struct swim_status *swim,
			    const struct swim_imu_status *imu, const struct sonar_stats *sonar)
{
	uint8_t stage = swim->stage <= SWIM_STAGE_FAULT ? swim->stage : SWIM_STAGE_FAULT;
	bool sonar_ok = (swim->flags & SWIM_FLAG_SENSOR_OK) != 0U && stage != SWIM_STAGE_FAULT;
	bool echo_valid = sonar_ok && swim->distance_mm != SWIM_DISTANCE_NONE &&
			  swim->distance_mm != 0U;
	bool imu_ok = imu->ready && imu->valid;

	memset(out, 0, sizeof(*out));
	out->wall_distance_mm = echo_valid ? (int32_t)swim->distance_mm :
					     SWIM_TELEMETRY_DISTANCE_UNAVAILABLE;
	out->echo_valid = echo_valid;
	out->sonar_ok = sonar_ok;
	out->haptic_ok = (swim->flags & SWIM_FLAG_HAPTIC_OK) != 0U;
	out->imu_ok = imu_ok;
	out->alert_stage = stage;
	out->motor_command_pct = swim->motor_percent <= 100U ? swim->motor_percent : 100U;
	out->lengths = swim->laps;
	out->session_s = swim->session_ms / 1000U;
	if (sonar != NULL) {
		out->sonar_frames = sonar->frames;
		out->sonar_checksum_errors = sonar->checksum_errors;
	}
	out->imu_samples = imu->samples;
	out->imu_errors = imu->errors;
	out->proto_stroke_candidates = imu->stroke_candidates;
	out->proto_turn_candidates = imu->turn_candidates;
	out->proto_cycles_per_min_x10 = imu_ok ? imu->rate_x10 : 0U;
}
