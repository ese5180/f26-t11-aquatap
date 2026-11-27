/* Hardware-independent swim logic (see swim_policy.h).
 * SPDX-License-Identifier: Apache-2.0
 */
#include "swim_policy.h"

#include <stddef.h>
#include <string.h>

/* ------------------------------------------------------------------------ */
/* Sonar frames                                                             */
/* ------------------------------------------------------------------------ */

void sonar_parser_reset(struct sonar_parser *p)
{
	memset(p, 0, sizeof(*p));
}

bool sonar_parser_feed(struct sonar_parser *p, uint8_t byte, uint16_t *distance_mm)
{
	uint8_t sum;
	uint8_t start;

	if (p->len == 0U && byte != SONAR_FRAME_HEADER) {
		return false;
	}
	p->buf[p->len++] = byte;
	if (p->len < SONAR_FRAME_LEN) {
		return false;
	}

	sum = (uint8_t)(p->buf[0] + p->buf[1] + p->buf[2]);
	if (sum == p->buf[3]) {
		if (distance_mm != NULL) {
			*distance_mm = (uint16_t)(((uint16_t)p->buf[1] << 8) | p->buf[2]);
		}
		p->len = 0;
		p->frames++;
		return true;
	}

	/* Corrupted or misaligned: keep the bytes from the next header on. */
	p->checksum_errors++;
	for (start = 1; start < SONAR_FRAME_LEN; start++) {
		if (p->buf[start] == SONAR_FRAME_HEADER) {
			break;
		}
	}
	p->len = (uint8_t)(SONAR_FRAME_LEN - start);
	memmove(p->buf, &p->buf[start], p->len);
	return false;
}

/* ------------------------------------------------------------------------ */
/* Wall-alert stages                                                        */
/* ------------------------------------------------------------------------ */

bool swim_zones_valid(const struct swim_zones *z)
{
	return z != NULL && z->turn_mm > 0U && z->turn_mm < z->close_mm &&
	       z->close_mm < z->range_mm &&
	       z->hysteresis_mm < (uint16_t)(z->close_mm - z->turn_mm) &&
	       z->hysteresis_mm < (uint16_t)(z->range_mm - z->close_mm) &&
	       (uint32_t)z->range_mm + z->hysteresis_mm < SWIM_DISTANCE_NONE;
}

bool swim_alert_config_valid(const struct swim_alert_config *c)
{
	return c != NULL && swim_zones_valid(&c->zones) &&
	       c->max_range_mm >= c->zones.range_mm && c->stale_ms > 0U;
}

void swim_alert_reset(struct swim_alert_state *s, uint64_t now_ms)
{
	memset(s, 0, sizeof(*s));
	s->stage = SWIM_STAGE_FAULT;
	s->stage_since_ms = now_ms;
	s->filtered_mm = SWIM_DISTANCE_NONE;
}

static enum swim_stage stage_for(const struct swim_zones *z, uint32_t distance_mm)
{
	if (distance_mm <= z->turn_mm) {
		return SWIM_STAGE_TURN;
	}
	if (distance_mm <= z->close_mm) {
		return SWIM_STAGE_CLOSE;
	}
	if (distance_mm <= z->range_mm) {
		return SWIM_STAGE_RANGE;
	}
	return SWIM_STAGE_CLEAR;
}

static uint16_t max_u16(uint16_t a, uint16_t b)
{
	return a > b ? a : b;
}

static uint16_t median3(uint16_t a, uint16_t b, uint16_t c)
{
	if ((a <= b && b <= c) || (c <= b && b <= a)) {
		return b;
	}
	if ((b <= a && a <= c) || (c <= a && a <= b)) {
		return a;
	}
	return c;
}

static void push_sample(struct swim_alert_state *s, uint16_t distance_mm)
{
	s->window[2] = s->window[1];
	s->window[1] = s->window[0];
	s->window[0] = distance_mm;
	if (s->count < 3U) {
		s->count++;
	}
	if (s->count == 1U) {
		s->filtered_mm = s->window[0];
	} else if (s->count == 2U) {
		/* Two readings: trust the farther one until a third confirms. */
		s->filtered_mm = max_u16(s->window[0], s->window[1]);
	} else {
		s->filtered_mm = median3(s->window[0], s->window[1], s->window[2]);
	}
}

static void set_stage(struct swim_alert_state *s, enum swim_stage stage, uint64_t now_ms)
{
	if (stage != s->stage) {
		s->stage = stage;
		s->stage_since_ms = now_ms;
	}
}

enum swim_stage swim_alert_update(struct swim_alert_state *s, const struct swim_alert_config *c,
				  bool sample, uint16_t distance_mm, uint64_t now_ms)
{
	enum swim_stage enter;
	enum swim_stage hold;
	uint32_t relaxed;

	if (!swim_alert_config_valid(c) ||
	    (s->have_sample && now_ms < s->last_sample_ms)) {
		goto fault;
	}

	if (sample) {
		if (distance_mm == 0U || distance_mm > c->max_range_mm) {
			distance_mm = SWIM_DISTANCE_NONE;
		}
		push_sample(s, distance_mm);
		s->have_sample = true;
		s->last_sample_ms = now_ms;
	} else if (!s->have_sample || now_ms - s->last_sample_ms > c->stale_ms) {
		goto fault;
	}

	enter = stage_for(&c->zones, s->filtered_mm);
	if (s->stage == SWIM_STAGE_FAULT || enter >= s->stage) {
		set_stage(s, enter, now_ms);
	} else {
		/* Retreat: the stage we would be in with thresholds raised by the
		 * hysteresis. Never above the current stage, never below enter.
		 */
		relaxed = s->filtered_mm > c->zones.hysteresis_mm ?
			  (uint32_t)s->filtered_mm - c->zones.hysteresis_mm : 0U;
		hold = stage_for(&c->zones, relaxed);
		set_stage(s, hold < s->stage ? hold : s->stage, now_ms);
	}
	return s->stage;

fault:
	s->have_sample = false;
	s->count = 0;
	s->filtered_mm = SWIM_DISTANCE_NONE;
	set_stage(s, SWIM_STAGE_FAULT, now_ms);
	return s->stage;
}

const char *swim_stage_name(enum swim_stage stage)
{
	static const char *const names[SWIM_STAGE_COUNT] = {
		[SWIM_STAGE_CLEAR] = "clear",
		[SWIM_STAGE_RANGE] = "range",
		[SWIM_STAGE_CLOSE] = "close",
		[SWIM_STAGE_TURN] = "turn",
		[SWIM_STAGE_FAULT] = "fault",
	};

	return ((unsigned int)stage < SWIM_STAGE_COUNT) ? names[stage] : "?";
}

/* ------------------------------------------------------------------------ */
/* Haptic cues                                                              */
/* ------------------------------------------------------------------------ */

#define CUE_RANGE_PERIOD_MS 1000U
#define CUE_RANGE_ON_MS 150U
#define CUE_RANGE_LEVEL 60U
#define CUE_CLOSE_PERIOD_MS 350U
#define CUE_CLOSE_ON_MS 150U
#define CUE_CLOSE_LEVEL 80U
#define CUE_TURN_LEVEL 100U
#define CUE_FAULT_PERIOD_MS 2000U
#define CUE_FAULT_TICK_MS 80U
#define CUE_FAULT_GAP_MS 120U
#define CUE_FAULT_LEVEL 60U
#define CUE_MILESTONE_ON_MS 250U
#define CUE_MILESTONE_GAP_MS 200U
#define CUE_MILESTONE_LEVEL 100U

uint8_t swim_cue_level(enum swim_stage stage, uint32_t elapsed_ms, uint32_t turn_max_ms)
{
	uint32_t t;

	switch (stage) {
	case SWIM_STAGE_RANGE:
		return (elapsed_ms % CUE_RANGE_PERIOD_MS) < CUE_RANGE_ON_MS ? CUE_RANGE_LEVEL : 0U;
	case SWIM_STAGE_CLOSE:
		return (elapsed_ms % CUE_CLOSE_PERIOD_MS) < CUE_CLOSE_ON_MS ? CUE_CLOSE_LEVEL : 0U;
	case SWIM_STAGE_TURN:
		return (turn_max_ms == 0U || elapsed_ms < turn_max_ms) ? CUE_TURN_LEVEL : 0U;
	case SWIM_STAGE_FAULT:
		t = elapsed_ms % CUE_FAULT_PERIOD_MS;
		if (t < CUE_FAULT_TICK_MS) {
			return CUE_FAULT_LEVEL;
		}
		t -= CUE_FAULT_TICK_MS + CUE_FAULT_GAP_MS;
		return (t < CUE_FAULT_TICK_MS) ? CUE_FAULT_LEVEL : 0U;
	default:
		return 0U;
	}
}

uint8_t swim_milestone_level(uint32_t elapsed_ms)
{
	if (elapsed_ms >= SWIM_MILESTONE_MS) {
		return 0U;
	}
	return (elapsed_ms % (CUE_MILESTONE_ON_MS + CUE_MILESTONE_GAP_MS)) < CUE_MILESTONE_ON_MS ?
	       CUE_MILESTONE_LEVEL : 0U;
}

/* ------------------------------------------------------------------------ */
/* Laps                                                                     */
/* ------------------------------------------------------------------------ */

void swim_session_reset(struct swim_session *s, uint64_t now_ms)
{
	memset(s, 0, sizeof(*s));
	s->start_ms = now_ms;
}

static uint32_t clamp_u32(uint64_t value)
{
	return value > UINT32_MAX ? UINT32_MAX : (uint32_t)value;
}

bool swim_session_update(struct swim_session *s, const struct swim_session_config *c,
			 enum swim_stage stage, uint64_t now_ms)
{
	uint64_t turn_ms;

	if (c == NULL || now_ms < s->start_ms) {
		return false;
	}

	if (stage == SWIM_STAGE_TURN) {
		if (!s->at_wall &&
		    !(s->have_last_wall && now_ms - s->last_wall_ms < c->min_lap_ms)) {
			s->at_wall = true;
			s->wall_ms = now_ms;
		}
		s->clear_seen = false;
		return false;
	}

	if (!s->at_wall) {
		return false;
	}
	if (stage != SWIM_STAGE_CLEAR) {
		/* Still facing the wall, or the sensor glitched: not away yet. */
		s->clear_seen = false;
		return false;
	}
	if (!s->clear_seen) {
		s->clear_seen = true;
		s->clear_since_ms = now_ms;
	}
	if (now_ms - s->clear_since_ms < c->away_ms) {
		return false;
	}

	s->laps++;
	if (s->logged < SWIM_LAP_LOG_MAX) {
		turn_ms = s->clear_since_ms - s->wall_ms;
		s->log[s->logged].wall_ms = clamp_u32(s->wall_ms - s->start_ms);
		s->log[s->logged].turn_ms = (uint16_t)(turn_ms > UINT16_MAX ? UINT16_MAX : turn_ms);
		s->logged++;
	}
	s->have_last_wall = true;
	s->last_wall_ms = s->wall_ms;
	s->at_wall = false;
	s->clear_seen = false;
	return true;
}
