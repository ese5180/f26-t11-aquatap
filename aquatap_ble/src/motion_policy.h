/* SPDX-License-Identifier: Apache-2.0 */
#ifndef AQUATAP_MOTION_POLICY_H_
#define AQUATAP_MOTION_POLICY_H_

#include <stdbool.h>
#include <stdint.h>

struct motion_config {
	uint32_t threshold_mg;
	uint32_t hold_ms;
	uint32_t cooldown_ms;
	uint32_t stale_ms;
};

struct motion_state {
	bool have_previous;
	int32_t previous_mg[3];
	uint64_t last_sample_ms;
	uint64_t active_until_ms;
	uint64_t next_event_ms;
	uint32_t event_count;
};

struct motion_result {
	uint32_t delta_mg;
	uint32_t event_count;
	bool triggered;
	bool active;
	bool fault;
};

bool motion_config_valid(const struct motion_config *config);
void motion_reset(struct motion_state *state);
/* Any-axis change between consecutive fresh samples; mg = 1/1000 g.
 * A missing/invalid sample clears the alert and requires a new baseline.
 * State belongs to one caller. now_ms is monotonic time, not wall time.
 */
struct motion_result motion_update(struct motion_state *state,
		const struct motion_config *config, const int32_t xyz_mg[3],
		bool valid, uint64_t now_ms);

#endif
