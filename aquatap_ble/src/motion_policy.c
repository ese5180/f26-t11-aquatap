/* SPDX-License-Identifier: Apache-2.0 */
#include "motion_policy.h"
#include <string.h>

bool motion_config_valid(const struct motion_config *config)
{
	return config && config->threshold_mg > 0 && config->hold_ms > 0 &&
		config->cooldown_ms >= config->hold_ms && config->stale_ms > 0;
}

void motion_reset(struct motion_state *state)
{
	memset(state, 0, sizeof(*state));
}

struct motion_result motion_update(struct motion_state *state,
		const struct motion_config *config, const int32_t xyz_mg[3],
		bool valid, uint64_t now_ms)
{
	struct motion_result result = { .event_count = state->event_count };

	if (!motion_config_valid(config) || !valid || xyz_mg == NULL ||
	    (state->have_previous && (now_ms < state->last_sample_ms ||
	     now_ms - state->last_sample_ms > config->stale_ms))) {
		state->have_previous = false;
		state->active_until_ms = 0;
		result.fault = true;
		return result;
	}

	if (state->have_previous) {
		for (int axis = 0; axis < 3; axis++) {
			int64_t change = (int64_t)xyz_mg[axis] - state->previous_mg[axis];
			uint32_t magnitude = (uint32_t)(change < 0 ? -change : change);

			if (magnitude > result.delta_mg) {
				result.delta_mg = magnitude;
			}
		}
		if (result.delta_mg >= config->threshold_mg && now_ms >= state->next_event_ms) {
			result.triggered = true;
			state->active_until_ms = now_ms > UINT64_MAX - config->hold_ms ?
				UINT64_MAX : now_ms + config->hold_ms;
			state->next_event_ms = now_ms > UINT64_MAX - config->cooldown_ms ?
				UINT64_MAX : now_ms + config->cooldown_ms;
			if (state->event_count != UINT32_MAX) {
				state->event_count++;
			}
		}
	}

	memcpy(state->previous_mg, xyz_mg, sizeof(state->previous_mg));
	state->have_previous = true;
	state->last_sample_ms = now_ms;
	result.active = now_ms < state->active_until_ms;
	result.event_count = state->event_count;
	return result;
}
