/*
 * AquaTap product measurements for Memfault heartbeats, computed from the same
 * snapshots the BLE swim service sends. Zephyr-independent so the native tests
 * check every value, unit and "unavailable" case (tests/swim_telemetry).
 *
 * Only real sensor/actuator state goes here: the simulated Battery and Heart
 * Rate sample services in ble_peripheral.c are never forwarded to the cloud.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AQUATAP_SWIM_TELEMETRY_H_
#define AQUATAP_SWIM_TELEMETRY_H_

#include <stdbool.h>
#include <stdint.h>

#include "sonar.h"
#include "swim.h"
#include "swim_imu.h"

/* Wall distance when there is no valid echo, whether the sensor answers with
 * "no echo" (open water) or does not answer at all; swim_echo_valid and
 * swim_sonar_ok tell the two apart. Never the 0xFFFF BLE sentinel.
 */
#define SWIM_TELEMETRY_DISTANCE_UNAVAILABLE (-1)

struct swim_telemetry {
	int32_t wall_distance_mm;	/* mm, or SWIM_TELEMETRY_DISTANCE_UNAVAILABLE */
	uint8_t echo_valid;		/* 1: wall_distance_mm is a measured echo */
	uint8_t sonar_ok;		/* 1: fresh frames are arriving */
	uint8_t haptic_ok;		/* 1: DRV2605L configured and answering */
	uint8_t imu_ok;			/* 1: IMU ready and latest sample fresh */
	uint8_t alert_stage;		/* 0 clear, 1 range, 2 close, 3 turn, 4 sensor fault */
	uint8_t motor_command_pct;	/* commanded motor strength, 0..100 % */
	uint32_t lengths;		/* completed lengths this session */
	uint32_t session_s;		/* session time, s */
	uint32_t sonar_frames;		/* valid frames since boot */
	uint32_t sonar_checksum_errors;	/* corrupted frames since boot */
	uint32_t imu_samples;		/* good six-axis samples since boot */
	uint32_t imu_errors;		/* failed six-axis reads since boot */
	/* Prototype candidates for pool tuning, NOT validated stroke/turn counts. */
	uint32_t proto_stroke_candidates;
	uint32_t proto_turn_candidates;
	uint32_t proto_cycles_per_min_x10;	/* 0 when the IMU sample is not fresh */
};

/* sonar may be NULL (counters reported as 0). */
void swim_telemetry_compute(struct swim_telemetry *out, const struct swim_status *swim,
			    const struct swim_imu_status *imu, const struct sonar_stats *sonar);

#endif /* AQUATAP_SWIM_TELEMETRY_H_ */
