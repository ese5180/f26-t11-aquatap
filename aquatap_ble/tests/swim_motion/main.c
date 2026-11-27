/* Exercise real motion policy, including faults and false-positive boundaries.
 * Synthetic signals verify software contracts, not swimming accuracy.
 * SPDX-License-Identifier: Apache-2.0 */
#include "swim_motion_policy.h"
#include <assert.h>
#include <limits.h>
#include <stdio.h>

static const struct swim_motion_config cfg = {250, 100, 400, 100, 120000};
static const int32_t still[3] = {0, 0, 1000}, zero[3] = {0};

static void sample(struct swim_motion_state *s, int32_t x, int32_t gx,
	bool strokes, bool wall, uint64_t now)
{
	const int32_t a[3] = {x, 0, 1000}, g[3] = {gx, 0, 0};
	swim_motion_update(s, &cfg, a, g, true, strokes, wall, now);
}
static void rest(struct swim_motion_state *s, uint64_t first, uint64_t last)
{
	for (uint64_t t = first; t <= last; t += 20) { sample(s, 0, 0, true, false, t); }
}
static void test_config(void)
{
	struct swim_motion_config bad = cfg;
	assert(swim_motion_config_valid(&cfg));
	assert(!swim_motion_config_valid(NULL));
	bad.stroke_high_mg = 100;
	assert(!swim_motion_config_valid(&bad));
	bad = cfg; bad.gap_ms = 0;
	assert(!swim_motion_config_valid(&bad));
}
static void test_static_gravity_and_noise(void)
{
	struct swim_motion_state s;
	swim_motion_reset(&s);
	for (uint64_t t = 0; t <= 10000; t += 20) {
		sample(&s, (t % 40) ? 20 : -20, 1000, true, false, t);
	}
	assert(s.stroke_candidates == 0 && s.turn_candidates == 0 && s.rate_x10 == 0);
}
static void test_cycles_and_rate(void)
{
	struct swim_motion_state s;
	swim_motion_reset(&s);
	rest(&s, 0, 980);
	sample(&s, 600, 0, true, false, 1000);
	rest(&s, 1020, 1980);
	sample(&s, 600, 0, true, false, 2000);
	assert(s.stroke_candidates == 2 && s.rate_x10 == 600);
	rest(&s, 2020, 6020);
	assert(s.rate_x10 == 0 && s.stroke_candidates == 2);
}
static void test_refractory_and_hysteresis(void)
{
	struct swim_motion_state s;
	swim_motion_reset(&s);
	sample(&s, 0, 0, true, false, 0);
	sample(&s, 600, 0, true, false, 20);
	for (uint64_t t = 40; t <= 200; t += 20) { sample(&s, 600, 0, true, false, t); }
	assert(s.stroke_candidates == 1);
	rest(&s, 220, 260);
	sample(&s, 600, 0, true, false, 280);
	assert(s.stroke_candidates == 1);
}
static void test_motor_wall_gating(void)
{
	struct swim_motion_state s;
	swim_motion_reset(&s);
	for (uint64_t t = 0; t < 3000; t += 20) {
		sample(&s, (t % 200) ? 0 : 1000, 0, false, true, t);
	}
	assert(s.stroke_candidates == 0);
}
static void test_gaps_errors_and_recovery(void)
{
	struct swim_motion_state s;
	swim_motion_reset(&s);
	sample(&s, 0, 0, true, false, 0);
	sample(&s, 600, 0, true, false, 20);
	swim_motion_update(&s, &cfg, still, zero, false, true, true, 40);
	assert(!s.have_sample && s.rate_x10 == 0 && s.stroke_candidates == 1);
	sample(&s, 2000, 0, true, false, 60); /* Recovery establishes a fresh baseline. */
	assert(s.stroke_candidates == 1);
	sample(&s, -2000, 0, true, false, 1000); /* A gap also establishes a baseline. */
	assert(s.stroke_candidates == 1);
	sample(&s, 2000, 0, true, false, 1000); /* Duplicate timestamp must not count. */
	assert(s.stroke_candidates == 1);
	sample(&s, 0, 0, true, false, 900); /* Nor a clock reversal. */
	assert(s.stroke_candidates == 1);
}
static void test_turns_require_wall_and_signed_angle(void)
{
	struct swim_motion_state s;
	swim_motion_reset(&s);
	for (uint64_t t = 0; t <= 2000; t += 20) { sample(&s, 0, 100000, false, false, t); }
	assert(s.turn_candidates == 0);
	for (uint64_t t = 2020; t <= 4020; t += 20) { sample(&s, 0, 100000, false, true, t); }
	assert(s.turn_candidates == 1);
	for (uint64_t t = 4040; t <= 6040; t += 20) { sample(&s, 0, 100000, false, true, t); }
	assert(s.turn_candidates == 1); /* Only one per wall visit. */
	sample(&s, 0, 0, false, false, 6060);
	for (uint64_t t = 6080; t <= 8080; t += 20) { sample(&s, 0, -100000, false, true, t); }
	assert(s.turn_candidates == 2); /* Either rotation direction works. */
}
static void test_oscillation_is_not_a_turn(void)
{
	struct swim_motion_state s;
	swim_motion_reset(&s);
	for (uint64_t t = 0; t <= 10000; t += 20) {
		sample(&s, 0, (t % 400 < 200) ? 100000 : -100000, false, true, t);
	}
	assert(s.turn_candidates == 0);
}
static void test_bad_axes_and_saturation(void)
{
	struct swim_motion_state s;
	const int32_t impossible[3] = {INT32_MIN, 0, 0};
	swim_motion_reset(&s);
	swim_motion_update(&s, &cfg, impossible, zero, true, true, false, 0);
	assert(!s.have_sample);
	sample(&s, 0, 0, true, false, 20);
	s.stroke_candidates = UINT32_MAX;
	sample(&s, 1000, 0, true, false, 40);
	assert(s.stroke_candidates == UINT32_MAX);
	swim_motion_reset(&s);
	assert(s.stroke_candidates == 0 && s.turn_candidates == 0 && !s.have_sample);
}
int main(void)
{
	test_config(); test_static_gravity_and_noise(); test_cycles_and_rate();
	test_refractory_and_hysteresis(); test_motor_wall_gating();
	test_gaps_errors_and_recovery(); test_turns_require_wall_and_signed_angle();
	test_oscillation_is_not_a_turn(); test_bad_axes_and_saturation();
	puts("9 swim motion contract tests passed (synthetic signals, no hardware claim)");
	return 0;
}
