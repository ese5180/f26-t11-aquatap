/* Native contracts for the real wearable idle policy. SPDX-License-Identifier: Apache-2.0 */
#include "power_policy.h"
#include <assert.h>
#include <stdio.h>

static void timeout_boundary(void)
{
	struct power_state s = {0};
	assert(!power_update(&s, 1000, 30000, false, false, false));
	assert(!power_update(&s, 30999, 30000, false, false, false));
	assert(power_update(&s, 31000, 30000, false, false, false));
	assert(power_update(&s, 32000, 30000, false, false, false));
}

static void motion_restarts_deadline(void)
{
	struct power_state s = {0};
	power_update(&s, 0, 30000, false, false, false);
	assert(!power_update(&s, 29000, 30000, true, false, false));
	assert(!power_update(&s, 58999, 30000, false, false, false));
	assert(power_update(&s, 59000, 30000, false, false, false));
	assert(!power_update(&s, 59020, 30000, true, false, false));
}

static void connection_blocks_idle(void)
{
	struct power_state s = {0};
	power_update(&s, 0, 30000, false, false, false);
	assert(!power_update(&s, 90000, 30000, false, true, false));
	assert(!power_update(&s, 90001, 30000, false, false, false));
	assert(power_update(&s, 120000, 30000, false, false, false));
}

static void connection_wakes_idle(void)
{
	struct power_state s = {0};
	power_update(&s, 0, 30000, false, false, false);
	assert(power_update(&s, 30000, 30000, false, false, false));
	assert(!power_update(&s, 30020, 30000, false, true, false));
}

static void fault_wakes_and_blocks_idle(void)
{
	struct power_state s = {0};
	power_update(&s, 0, 30000, false, false, false);
	assert(power_update(&s, 30000, 30000, false, false, false));
	assert(!power_update(&s, 30020, 30000, false, false, true));
	assert(!power_update(&s, 60020, 30000, false, false, true));
	assert(!power_update(&s, 60040, 30000, false, false, false));
}

static void reversed_clock_restarts_active(void)
{
	struct power_state s = {0};
	power_update(&s, 1000, 10, false, false, false);
	assert(power_update(&s, 1010, 10, false, false, false));
	assert(!power_update(&s, 0, 10, false, false, false));
	assert(power_update(&s, 10, 10, false, false, false));
}

static void deadlines_do_not_overflow(void)
{
	struct power_state s = {0};
	assert(!power_update(&s, UINT64_MAX - 30000, 30000, false, false, false));
	assert(!power_update(&s, UINT64_MAX - 1, 30000, false, false, false));
	assert(power_update(&s, UINT64_MAX, 30000, false, false, false));
}

static void invalid_timeout_stays_active(void)
{
	struct power_state s = {0};
	power_update(&s, 0, 1, false, false, false);
	assert(power_update(&s, 1, 1, false, false, false));
	assert(!power_update(&s, 2, 0, false, false, false));
}

int main(void)
{
	timeout_boundary();
	motion_restarts_deadline();
	connection_blocks_idle();
	connection_wakes_idle();
	fault_wakes_and_blocks_idle();
	reversed_clock_restarts_active();
	deadlines_do_not_overflow();
	invalid_timeout_stays_active();
	puts("8 power policy contracts passed");
	return 0;
}
