/* SPDX-License-Identifier: Apache-2.0 */
#include "power_policy.h"

bool power_update(struct power_state *state, uint64_t now_ms,
		uint32_t timeout_ms, bool motion, bool connected, bool fault)
{
	if (!state->initialized || now_ms < state->last_update_ms ||
	    motion || connected || fault || timeout_ms == 0) {
		state->initialized = true;
		state->last_activity_ms = now_ms;
		state->idle = false;
	} else {
		state->idle = now_ms - state->last_activity_ms >= timeout_ms;
	}
	state->last_update_ms = now_ms;
	return state->idle;
}
