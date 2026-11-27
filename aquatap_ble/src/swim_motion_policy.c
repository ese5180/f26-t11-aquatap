/* SPDX-License-Identifier: Apache-2.0 */
#include "swim_motion_policy.h"
#include <limits.h>
#include <stddef.h>
#include <string.h>

static uint64_t magnitude(int64_t x) { return x < 0 ? (uint64_t)(-x) : (uint64_t)x; }
static void increment(uint32_t *n) { if (*n < UINT32_MAX) { ++*n; } }

bool swim_motion_config_valid(const struct swim_motion_config *c)
{
	return c != NULL && c->stroke_high_mg > c->stroke_release_mg &&
		c->stroke_high_mg <= 8000 && c->stroke_cooldown_ms >= 200 &&
		c->gap_ms > 0 && c->gap_ms <= 1000 &&
		c->turn_angle_mdeg >= 45000 && c->turn_angle_mdeg <= 360000;
}

void swim_motion_reset(struct swim_motion_state *s) { memset(s, 0, sizeof(*s)); }

static void clear_transients(struct swim_motion_state *s)
{
	s->have_sample = false;
	s->have_stroke = false;
	s->rate_x10 = 0;
	s->turn_active = false;
	memset(s->turn_angle, 0, sizeof(s->turn_angle));
	/* Keep turn_counted across data loss: a gap cannot manufacture another wall visit. */
}

void swim_motion_update(struct swim_motion_state *s, const struct swim_motion_config *c,
	const int32_t a[3], const int32_t g[3], bool valid,
	bool allow_strokes, bool near_wall, uint64_t now)
{
	uint32_t dt;
	uint64_t dynamic = 0, speed = 0, angle = 0;
	if (!valid || a == NULL || g == NULL || !swim_motion_config_valid(c)) {
		clear_transients(s);
		return;
	}
	for (int i = 0; i < 3; i++) {
		if (magnitude(a[i]) > 8000 || magnitude(g[i]) > 2000000) {
			clear_transients(s);
			return;
		}
	}
	if (!near_wall) {
		s->turn_counted = false;
		s->turn_active = false;
	}
	if (s->have_sample && (now <= s->sample_ms || now - s->sample_ms > c->gap_ms)) {
		clear_transients(s);
	}
	if (!s->have_sample) {
		for (int i = 0; i < 3; i++) { s->baseline_q10[i] = a[i] * 1024; }
		s->have_sample = true;
		s->stroke_armed = true;
		s->sample_ms = now;
		return;
	}
	dt = (uint32_t)(now - s->sample_ms);
	s->sample_ms = now;
	for (int i = 0; i < 3; i++) {
		int64_t diff = (int64_t)a[i] * 1024 - s->baseline_q10[i];
		uint64_t d = magnitude(diff) / 1024;
		if (d > dynamic) { dynamic = d; }
		if (magnitude(g[i]) > speed) { speed = magnitude(g[i]); }
		s->baseline_q10[i] += (int32_t)(diff * dt / (500U + dt));
	}
	if (!allow_strokes) {
		s->stroke_armed = false;
		s->have_stroke = false;
		s->rate_x10 = 0;
	} else {
		if (dynamic <= c->stroke_release_mg) { s->stroke_armed = true; }
		if (s->have_stroke && now - s->stroke_ms > 4000U) {
			s->have_stroke = false;
			s->rate_x10 = 0;
		}
		if (s->stroke_armed && dynamic >= c->stroke_high_mg &&
			(!s->have_stroke || now - s->stroke_ms >= c->stroke_cooldown_ms)) {
			if (s->have_stroke) { s->rate_x10 = (uint16_t)(600000U / (now - s->stroke_ms)); }
			increment(&s->stroke_candidates);
			s->stroke_ms = now;
			s->have_stroke = true;
			s->stroke_armed = false;
		}
	}
	if (!near_wall || s->turn_counted) { return; }
	if (!s->turn_active && speed >= 60000U) {
		s->turn_active = true;
		s->turn_start_ms = now;
		memset(s->turn_angle, 0, sizeof(s->turn_angle));
	}
	if (!s->turn_active) { return; }
	if (now - s->turn_start_ms > 3000U) {
		s->turn_active = false;
		return;
	}
	for (int i = 0; i < 3; i++) {
		s->turn_angle[i] += (int64_t)g[i] * dt; /* mdps * ms; divide by 1000 for mdeg */
		if (magnitude(s->turn_angle[i]) > angle) { angle = magnitude(s->turn_angle[i]); }
	}
	if (angle >= (uint64_t)c->turn_angle_mdeg * 1000U) {
		increment(&s->turn_candidates);
		s->turn_counted = true;
		s->turn_active = false;
	}
}
