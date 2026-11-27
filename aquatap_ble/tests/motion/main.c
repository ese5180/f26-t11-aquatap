/* Contract tests execute the same motion_policy.c linked into the wearable.
 * SPDX-License-Identifier: Apache-2.0
 */
#include "motion_policy.h"
#include <assert.h>
#include <limits.h>
#include <stdio.h>

#ifdef NDEBUG
#error "Motion tests require assertions"
#endif

static const struct motion_config config = {400, 250, 500, 100};

static struct motion_result sample(struct motion_state *s, int32_t x, int32_t y,
		int32_t z, uint64_t now)
{
	const int32_t xyz[] = {x, y, z};
	return motion_update(s, &config, xyz, true, now);
}

static void seed(struct motion_state *s)
{
	motion_reset(s);
	struct motion_result r = sample(s, 0, 0, 1000, 0);
	assert(!r.fault && !r.triggered && !r.active && r.event_count == 0);
}

static void test_stationary_gravity_is_not_an_impulse(void)
{
	struct motion_state s;
	seed(&s);
	for (uint64_t t = 20; t <= 2000; t += 20) {
		struct motion_result r = sample(&s, 0, 0, 1000, t);
		assert(!r.active && !r.triggered && r.delta_mg == 0 && !r.fault);
	}
}

static void test_threshold_is_inclusive(void)
{
	struct motion_state s;
	seed(&s);
	struct motion_result r = sample(&s, 400, 0, 1000, 20);
	assert(r.triggered && r.active && r.delta_mg == 400 && r.event_count == 1);
}

static void test_negative_change_on_each_axis(void)
{
	for (int axis = 0; axis < 3; axis++) {
		struct motion_state s;
		seed(&s);
		int32_t xyz[] = {0, 0, 1000};
		xyz[axis] -= 400;
		struct motion_result r = motion_update(&s, &config, xyz, true, 20);
		assert(r.triggered && r.delta_mg == 400);
	}
}

static void test_subthreshold_axes_are_not_summed(void)
{
	struct motion_state s;
	seed(&s);
	struct motion_result r = sample(&s, 399, -399, 1399, 20);
	assert(!r.triggered && !r.active && r.delta_mg == 399);
}

static void test_hold_expires_at_deadline(void)
{
	struct motion_state s;
	seed(&s);
	assert(sample(&s, 400, 0, 1000, 20).active);
	for (uint64_t t = 40; t <= 260; t += 20) {
		assert(sample(&s, 400, 0, 1000, t).active);
	}
	assert(!sample(&s, 400, 0, 1000, 270).active);
}

static void test_cooldown_includes_release_edge(void)
{
	struct motion_state s;
	seed(&s);
	assert(sample(&s, 400, 0, 1000, 20).triggered);
	for (uint64_t t = 40; t < 520; t += 20) {
		assert(!sample(&s, ((t / 20) % 2) ? 400 : 0, 0, 1000, t).triggered);
	}
	struct motion_result r = sample(&s, 0, 0, 1000, 520);
	assert(r.triggered && r.event_count == 2);
}

static void test_invalid_sample_clears_alert_and_rebaselines(void)
{
	struct motion_state s;
	seed(&s);
	assert(sample(&s, 800, 0, 1000, 20).triggered);
	struct motion_result r = motion_update(&s, &config, NULL, false, 40);
	assert(r.fault && !r.active && r.event_count == 1);
	r = sample(&s, -800, 0, 1000, 60);
	assert(!r.fault && !r.triggered && !r.active && r.delta_mg == 0);
}

static void test_stale_gap_does_not_create_false_impulse(void)
{
	struct motion_state s;
	seed(&s);
	struct motion_result r = sample(&s, 2000, 0, 1000, 101);
	assert(r.fault && !r.triggered && !r.active);
	r = sample(&s, 2000, 0, 1000, 121);
	assert(!r.fault && !r.triggered);
}

static void test_time_reversal_faults(void)
{
	struct motion_state s;
	seed(&s);
	(void)sample(&s, 0, 0, 1000, 20);
	assert(sample(&s, 1000, 0, 1000, 19).fault);
}

static void test_event_count_saturates(void)
{
	struct motion_state s;
	seed(&s);
	s.event_count = UINT32_MAX;
	struct motion_result r = sample(&s, 400, 0, 1000, 20);
	assert(r.triggered && r.event_count == UINT32_MAX);
}

static void test_wide_delta_does_not_overflow(void)
{
	struct motion_state s;
	motion_reset(&s);
	(void)sample(&s, INT32_MIN, 0, 0, 0);
	struct motion_result r = sample(&s, INT32_MAX, 0, 0, 20);
	assert(r.triggered && r.delta_mg == UINT32_MAX);
}

static void test_invalid_configuration_faults(void)
{
	struct motion_state s;
	motion_reset(&s);
	struct motion_config bad = config;
	bad.threshold_mg = 0;
	assert(!motion_config_valid(&bad));
	assert(motion_update(&s, &bad, NULL, true, 0).fault);
	bad = config;
	bad.cooldown_ms = bad.hold_ms - 1;
	assert(!motion_config_valid(&bad));
	assert(!motion_config_valid(NULL));
}

int main(void)
{
	unsigned int count = 0;
#define RUN(test) do { test(); count++; puts("PASS " #test); } while (0)
	RUN(test_stationary_gravity_is_not_an_impulse);
	RUN(test_threshold_is_inclusive);
	RUN(test_negative_change_on_each_axis);
	RUN(test_subthreshold_axes_are_not_summed);
	RUN(test_hold_expires_at_deadline);
	RUN(test_cooldown_includes_release_edge);
	RUN(test_invalid_sample_clears_alert_and_rebaselines);
	RUN(test_stale_gap_does_not_create_false_impulse);
	RUN(test_time_reversal_faults);
	RUN(test_event_count_saturates);
	RUN(test_wide_delta_does_not_overflow);
	RUN(test_invalid_configuration_faults);
	printf("%u motion policy tests passed\n", count);
	return 0;
}
