/* Prototype motion metrics, independent of Zephyr. SPDX-License-Identifier: Apache-2.0 */
#ifndef AQUATAP_SWIM_MOTION_POLICY_H_
#define AQUATAP_SWIM_MOTION_POLICY_H_
#include <stdbool.h>
#include <stdint.h>

/* These are motion candidates for pool tuning, not validated stroke/turn classifications. */
struct swim_motion_config {
	uint32_t stroke_high_mg;
	uint32_t stroke_release_mg;
	uint32_t stroke_cooldown_ms;
	uint32_t gap_ms;
	uint32_t turn_angle_mdeg;
};

struct swim_motion_state {
	uint32_t stroke_candidates;
	uint32_t turn_candidates;
	uint16_t rate_x10;
	bool have_sample;
	bool stroke_armed;
	bool have_stroke;
	bool turn_active;
	bool turn_counted;
	uint64_t sample_ms;
	uint64_t stroke_ms;
	uint64_t turn_start_ms;
	int32_t baseline_q10[3];
	int64_t turn_angle[3];
};

bool swim_motion_config_valid(const struct swim_motion_config *c);
void swim_motion_reset(struct swim_motion_state *s);
/* Fresh samples only. Invalid input/gaps reset transient state, retaining totals.
 * Stroke candidates are allowed only away from wall cues/motor activity.
 * A turn candidate needs >=120 degrees (default) of signed rotation near a wall;
 * at most one is accepted per near-wall visit. No IMU result suppresses a wall alert.
 */
void swim_motion_update(struct swim_motion_state *s, const struct swim_motion_config *c,
	const int32_t accel_mg[3], const int32_t gyro_mdps[3], bool valid,
	bool allow_strokes, bool near_wall, uint64_t now_ms);
#endif
