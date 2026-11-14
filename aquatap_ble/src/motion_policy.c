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
	/* Test-first scaffold; the contract tests must fail before implementation. */
	(void)state;
	(void)config;
	(void)xyz_mg;
	(void)valid;
	(void)now_ms;
	return (struct motion_result){ .fault = true };
}
