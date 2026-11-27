/* SPDX-License-Identifier: Apache-2.0 */
#ifndef AQUATAP_POWER_POLICY_H_
#define AQUATAP_POWER_POLICY_H_
#include <stdbool.h>
#include <stdint.h>

struct power_state {
	bool initialized;
	bool idle;
	uint64_t last_activity_ms;
	uint64_t last_update_ms;
};

/* Single caller. Motion, a connection or a fault keeps the device active.
 * This decides intent only; hardware must acknowledge before reporting idle.
 */
bool power_update(struct power_state *state, uint64_t now_ms,
		uint32_t timeout_ms, bool motion, bool connected, bool fault);
#endif
