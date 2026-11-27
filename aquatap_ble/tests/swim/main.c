/* Contract tests execute the same swim_policy.c linked into the wearable.
 * SPDX-License-Identifier: Apache-2.0
 */
#include "swim_policy.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

#ifdef NDEBUG
#error "Swim tests require assertions"
#endif

/* Pool defaults from Kconfig: 3.0 / 2.0 / 1.2 m, 150 mm hysteresis. */
static const struct swim_alert_config config = {
	.zones = { .range_mm = 3000, .close_mm = 2000, .turn_mm = 1200, .hysteresis_mm = 150 },
	.max_range_mm = 6000,
	.stale_ms = 500,
};
static const struct swim_session_config session_config = { .away_ms = 1000, .min_lap_ms = 5000 };

/* ---- helpers ------------------------------------------------------------ */

static bool feed_all(struct sonar_parser *p, const uint8_t *bytes, size_t n, uint16_t *out,
		     unsigned int *frames)
{
	bool any = false;

	*frames = 0;
	for (size_t i = 0; i < n; i++) {
		if (sonar_parser_feed(p, bytes[i], out)) {
			any = true;
			(*frames)++;
		}
	}
	return any;
}

static enum swim_stage at(struct swim_alert_state *s, uint16_t mm, uint64_t now)
{
	return swim_alert_update(s, &config, true, mm, now);
}

/* Three identical readings fill the median window. */
static enum swim_stage settle(struct swim_alert_state *s, uint16_t mm, uint64_t *now)
{
	enum swim_stage stage = SWIM_STAGE_FAULT;

	for (int i = 0; i < 3; i++) {
		*now += 50;
		stage = at(s, mm, *now);
	}
	return stage;
}

/* ---- sonar frames --------------------------------------------------------- */

static void test_parser_reads_documented_frames(void)
{
	struct sonar_parser p;
	uint16_t mm = 0;
	unsigned int frames;
	const uint8_t dfrobot[] = { 0xFF, 0x07, 0xA1, 0xA7 }; /* 1953 mm */
	const uint8_t dyp[] = { 0xFF, 0x01, 0x10, 0x10 };     /* 272 mm */

	sonar_parser_reset(&p);
	assert(feed_all(&p, dfrobot, sizeof(dfrobot), &mm, &frames) && frames == 1 && mm == 1953);
	assert(feed_all(&p, dyp, sizeof(dyp), &mm, &frames) && frames == 1 && mm == 272);
	assert(p.frames == 2 && p.checksum_errors == 0);
}

static void test_parser_header_byte_inside_payload(void)
{
	struct sonar_parser p;
	uint16_t mm = 0;
	unsigned int frames;
	/* 511 mm: low byte and checksum are both 0xFF. */
	const uint8_t frame[] = { 0xFF, 0x01, 0xFF, 0xFF };

	sonar_parser_reset(&p);
	assert(feed_all(&p, frame, sizeof(frame), &mm, &frames) && mm == 511);
}

static void test_parser_no_echo_is_zero(void)
{
	struct sonar_parser p;
	uint16_t mm = 1234;
	unsigned int frames;
	const uint8_t frame[] = { 0xFF, 0x00, 0x00, 0xFF };

	sonar_parser_reset(&p);
	assert(feed_all(&p, frame, sizeof(frame), &mm, &frames) && mm == 0);
}

static void test_parser_skips_noise_and_bad_checksum(void)
{
	struct sonar_parser p;
	uint16_t mm = 0;
	unsigned int frames;
	const uint8_t noisy[] = { 0x00, 0x12, 0xFF, 0x07, 0xA1, 0x00, /* bad sum */
				  0x55, 0xFF, 0x07, 0xA1, 0xA7 };

	sonar_parser_reset(&p);
	assert(feed_all(&p, noisy, sizeof(noisy), &mm, &frames));
	assert(frames == 1 && mm == 1953 && p.checksum_errors == 1);
}

static void test_parser_resyncs_on_header_inside_bad_frame(void)
{
	struct sonar_parser p;
	uint16_t mm = 0;
	unsigned int frames;
	/* A frame truncated after two bytes, immediately followed by a good one. */
	const uint8_t bytes[] = { 0xFF, 0x03, 0xFF, 0x07, 0xA1, 0xA7 };

	sonar_parser_reset(&p);
	assert(feed_all(&p, bytes, sizeof(bytes), &mm, &frames));
	assert(frames == 1 && mm == 1953 && p.checksum_errors == 1);
}

/* ---- wall-alert stages ---------------------------------------------------- */

static void test_starts_in_fault_until_first_frame(void)
{
	struct swim_alert_state s;

	swim_alert_reset(&s, 0);
	assert(s.stage == SWIM_STAGE_FAULT);
	assert(swim_alert_update(&s, &config, false, 0, 100) == SWIM_STAGE_FAULT);
	assert(at(&s, 5000, 150) == SWIM_STAGE_CLEAR);
}

static void test_thresholds_are_inclusive(void)
{
	const uint16_t mm[] = { 3001, 3000, 2000, 1200 };
	const enum swim_stage want[] = { SWIM_STAGE_CLEAR, SWIM_STAGE_RANGE, SWIM_STAGE_CLOSE,
					 SWIM_STAGE_TURN };

	for (size_t i = 0; i < 4; i++) {
		struct swim_alert_state s;
		uint64_t now = 0;

		swim_alert_reset(&s, 0);
		assert(settle(&s, mm[i], &now) == want[i]);
	}
}

static void test_no_echo_and_out_of_range_are_clear_not_fault(void)
{
	struct swim_alert_state s;
	uint64_t now = 0;

	swim_alert_reset(&s, 0);
	assert(settle(&s, 0, &now) == SWIM_STAGE_CLEAR);
	assert(s.filtered_mm == SWIM_DISTANCE_NONE);
	assert(settle(&s, 6001, &now) == SWIM_STAGE_CLEAR);
	assert(settle(&s, 0xFFFB, &now) == SWIM_STAGE_CLEAR); /* out-of-water code */
}

static void test_single_spike_is_rejected(void)
{
	struct swim_alert_state s;
	uint64_t now = 0;

	swim_alert_reset(&s, 0);
	assert(settle(&s, 5000, &now) == SWIM_STAGE_CLEAR);
	now += 50;
	assert(at(&s, 500, now) == SWIM_STAGE_CLEAR); /* bubble or an arm */
	now += 50;
	assert(at(&s, 5000, now) == SWIM_STAGE_CLEAR);
}

static void test_escalation_is_immediate_once_confirmed(void)
{
	struct swim_alert_state s;
	uint64_t now = 0;

	swim_alert_reset(&s, 0);
	assert(settle(&s, 0, &now) == SWIM_STAGE_CLEAR);
	now += 50;
	assert(at(&s, 1000, now) == SWIM_STAGE_CLEAR);
	now += 50;
	/* Two of three readings at the wall: straight to TURN, skipping stages. */
	assert(at(&s, 1000, now) == SWIM_STAGE_TURN);
	assert(s.stage_since_ms == now);
}

static void test_retreat_needs_hysteresis(void)
{
	struct swim_alert_state s;
	uint64_t now = 0;

	swim_alert_reset(&s, 0);
	assert(settle(&s, 2000, &now) == SWIM_STAGE_CLOSE);
	assert(settle(&s, 2150, &now) == SWIM_STAGE_CLOSE);  /* within hysteresis */
	assert(settle(&s, 2151, &now) == SWIM_STAGE_RANGE);
	assert(settle(&s, 2050, &now) == SWIM_STAGE_RANGE);  /* no flicker back */
	assert(settle(&s, 2000, &now) == SWIM_STAGE_CLOSE);
	assert(settle(&s, 1300, &now) == SWIM_STAGE_CLOSE);
	assert(settle(&s, 1200, &now) == SWIM_STAGE_TURN);
	assert(settle(&s, 1350, &now) == SWIM_STAGE_TURN);
	assert(settle(&s, 2100, &now) == SWIM_STAGE_CLOSE); /* TURN -> CLOSE, held */
}

static void test_turning_away_goes_straight_to_clear(void)
{
	struct swim_alert_state s;
	uint64_t now = 0;

	swim_alert_reset(&s, 0);
	assert(settle(&s, 900, &now) == SWIM_STAGE_TURN);
	now += 50;
	assert(at(&s, 0, now) == SWIM_STAGE_TURN);  /* one no-echo reading: median holds */
	now += 50;
	assert(at(&s, 0, now) == SWIM_STAGE_CLEAR);
}

static void test_stale_sensor_faults_and_recovers(void)
{
	struct swim_alert_state s;
	uint64_t now = 0;

	swim_alert_reset(&s, 0);
	assert(settle(&s, 1500, &now) == SWIM_STAGE_CLOSE);
	assert(swim_alert_update(&s, &config, false, 0, now + 500) == SWIM_STAGE_CLOSE);
	assert(swim_alert_update(&s, &config, false, 0, now + 501) == SWIM_STAGE_FAULT);
	assert(s.count == 0 && !s.have_sample);
	assert(swim_alert_update(&s, &config, false, 0, now + 2000) == SWIM_STAGE_FAULT);
	/* Recovery uses fresh readings only. */
	assert(at(&s, 5000, now + 2050) == SWIM_STAGE_CLEAR);
}

static void test_time_reversal_faults(void)
{
	struct swim_alert_state s;
	uint64_t now = 1000;

	swim_alert_reset(&s, 0);
	assert(settle(&s, 5000, &now) == SWIM_STAGE_CLEAR);
	assert(at(&s, 5000, now - 1) == SWIM_STAGE_FAULT);
}

static void test_invalid_configuration(void)
{
	struct swim_alert_config bad = config;
	struct swim_alert_state s;
	uint64_t now = 0;

	assert(swim_alert_config_valid(&config));
	assert(!swim_alert_config_valid(NULL));
	bad.zones.close_mm = bad.zones.turn_mm;
	assert(!swim_zones_valid(&bad.zones));
	bad = config;
	bad.zones.range_mm = bad.zones.close_mm;
	assert(!swim_zones_valid(&bad.zones));
	bad = config;
	bad.zones.turn_mm = 0;
	assert(!swim_zones_valid(&bad.zones));
	bad = config;
	bad.zones.hysteresis_mm = 800; /* gap TURN..CLOSE is 800 */
	assert(!swim_zones_valid(&bad.zones));
	bad = config;
	bad.max_range_mm = 2999;
	assert(!swim_alert_config_valid(&bad));
	bad = config;
	bad.stale_ms = 0;
	assert(!swim_alert_config_valid(&bad));

	swim_alert_reset(&s, 0);
	assert(settle(&s, 5000, &now) == SWIM_STAGE_CLEAR);
	assert(swim_alert_update(&s, &bad, true, 5000, now + 50) == SWIM_STAGE_FAULT);
}

/* ---- haptic cues ---------------------------------------------------------- */

static void test_cue_patterns(void)
{
	assert(swim_cue_level(SWIM_STAGE_CLEAR, 0, 3000) == 0);
	assert(swim_cue_level(SWIM_STAGE_CLEAR, 123456, 3000) == 0);

	/* Slow pulse: starts immediately, 150 ms of every 1000 ms. */
	assert(swim_cue_level(SWIM_STAGE_RANGE, 0, 3000) == 60);
	assert(swim_cue_level(SWIM_STAGE_RANGE, 149, 3000) == 60);
	assert(swim_cue_level(SWIM_STAGE_RANGE, 150, 3000) == 0);
	assert(swim_cue_level(SWIM_STAGE_RANGE, 999, 3000) == 0);
	assert(swim_cue_level(SWIM_STAGE_RANGE, 1000, 3000) == 60);

	/* Faster and stronger pulse. */
	assert(swim_cue_level(SWIM_STAGE_CLOSE, 0, 3000) == 80);
	assert(swim_cue_level(SWIM_STAGE_CLOSE, 150, 3000) == 0);
	assert(swim_cue_level(SWIM_STAGE_CLOSE, 350, 3000) == 80);

	/* Continuous buzz, capped. */
	assert(swim_cue_level(SWIM_STAGE_TURN, 0, 3000) == 100);
	assert(swim_cue_level(SWIM_STAGE_TURN, 2999, 3000) == 100);
	assert(swim_cue_level(SWIM_STAGE_TURN, 3000, 3000) == 0);
	assert(swim_cue_level(SWIM_STAGE_TURN, 60000, 0) == 100);

	/* Fault: two ticks every two seconds. */
	assert(swim_cue_level(SWIM_STAGE_FAULT, 0, 3000) == 60);
	assert(swim_cue_level(SWIM_STAGE_FAULT, 79, 3000) == 60);
	assert(swim_cue_level(SWIM_STAGE_FAULT, 80, 3000) == 0);
	assert(swim_cue_level(SWIM_STAGE_FAULT, 199, 3000) == 0);
	assert(swim_cue_level(SWIM_STAGE_FAULT, 200, 3000) == 60);
	assert(swim_cue_level(SWIM_STAGE_FAULT, 279, 3000) == 60);
	assert(swim_cue_level(SWIM_STAGE_FAULT, 280, 3000) == 0);
	assert(swim_cue_level(SWIM_STAGE_FAULT, 1999, 3000) == 0);
	assert(swim_cue_level(SWIM_STAGE_FAULT, 2000, 3000) == 60);
	assert(swim_cue_level(SWIM_STAGE_COUNT, 0, 3000) == 0);
}

static void test_milestone_is_three_pulses(void)
{
	unsigned int rising = 0;
	uint8_t previous = 0;

	for (uint32_t t = 0; t < 2000; t++) {
		uint8_t level = swim_milestone_level(t);

		if (level && !previous) {
			rising++;
		}
		previous = level;
	}
	assert(rising == 3);
	assert(swim_milestone_level(0) == 100);
	assert(swim_milestone_level(SWIM_MILESTONE_MS - 1) == 100);
	assert(swim_milestone_level(SWIM_MILESTONE_MS) == 0);
}

/* ---- laps ----------------------------------------------------------------- */

/* Holds a stage from *now for duration_ms in 25 ms ticks; returns laps completed. */
static unsigned int hold(struct swim_session *s, enum swim_stage stage, uint64_t *now,
			 uint32_t duration_ms)
{
	unsigned int laps = 0;

	for (uint32_t t = 0; t < duration_ms; t += 25) {
		*now += 25;
		laps += swim_session_update(s, &session_config, stage, *now) ? 1U : 0U;
	}
	return laps;
}

static void test_lap_is_turn_then_away(void)
{
	struct swim_session s;
	uint64_t now = 10000;

	swim_session_reset(&s, now);
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 20000) == 0);
	assert(hold(&s, SWIM_STAGE_RANGE, &now, 1000) == 0);
	assert(hold(&s, SWIM_STAGE_TURN, &now, 800) == 0);
	assert(s.at_wall && s.wall_ms == 10000 + 21025);
	/* away_ms counts from the first CLEAR tick (31825). */
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 1000) == 0);  /* 975 ms: not away yet */
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 25) == 1);
	assert(s.laps == 1 && s.logged == 1);
	assert(s.log[0].wall_ms == 21025);
	assert(s.log[0].turn_ms == 800);
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 5000) == 0);
}

static void test_facing_wall_again_restarts_away_timer(void)
{
	struct swim_session s;
	uint64_t now = 0;

	swim_session_reset(&s, now);
	assert(hold(&s, SWIM_STAGE_TURN, &now, 500) == 0);
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 500) == 0);
	assert(hold(&s, SWIM_STAGE_CLOSE, &now, 200) == 0);
	assert(hold(&s, SWIM_STAGE_FAULT, &now, 200) == 0);
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 1000) == 0);
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 25) == 1);
	assert(s.log[0].turn_ms == 1400);
}

static void test_second_wall_too_soon_is_ignored(void)
{
	struct swim_session s;
	uint64_t now = 0;

	swim_session_reset(&s, now);
	assert(hold(&s, SWIM_STAGE_TURN, &now, 300) == 0);
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 1025) == 1);
	/* Another swimmer crosses in front 1.3 s after the turn. */
	assert(hold(&s, SWIM_STAGE_TURN, &now, 200) == 0);
	assert(!s.at_wall);
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 2000) == 0);
	/* The next real wall, 20 s later. */
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 20000) == 0);
	assert(hold(&s, SWIM_STAGE_TURN, &now, 300) == 0);
	assert(hold(&s, SWIM_STAGE_CLEAR, &now, 1025) == 1);
	assert(s.laps == 2 && s.logged == 2);
	assert(s.log[1].wall_ms > s.log[0].wall_ms + 20000);
}

static void test_laps_count_past_full_log(void)
{
	struct swim_session s;
	uint64_t now = 0;

	swim_session_reset(&s, now);
	for (unsigned int i = 0; i < SWIM_LAP_LOG_MAX + 5U; i++) {
		assert(hold(&s, SWIM_STAGE_CLEAR, &now, 6000) == 0);
		assert(hold(&s, SWIM_STAGE_TURN, &now, 100) == 0);
		assert(hold(&s, SWIM_STAGE_CLEAR, &now, 1025) == 1);
	}
	assert(s.laps == SWIM_LAP_LOG_MAX + 5U);
	assert(s.logged == SWIM_LAP_LOG_MAX);
}

static void test_session_time_reversal_is_ignored(void)
{
	struct swim_session s;

	swim_session_reset(&s, 1000);
	assert(!swim_session_update(&s, &session_config, SWIM_STAGE_TURN, 999));
	assert(!s.at_wall);
	assert(!swim_session_update(&s, NULL, SWIM_STAGE_TURN, 2000));
}

static void test_stage_names(void)
{
	assert(strcmp(swim_stage_name(SWIM_STAGE_CLEAR), "clear") == 0);
	assert(strcmp(swim_stage_name(SWIM_STAGE_TURN), "turn") == 0);
	assert(strcmp(swim_stage_name(SWIM_STAGE_COUNT), "?") == 0);
}

int main(void)
{
	unsigned int count = 0;
#define RUN(test) do { test(); count++; puts("PASS " #test); } while (0)
	RUN(test_parser_reads_documented_frames);
	RUN(test_parser_header_byte_inside_payload);
	RUN(test_parser_no_echo_is_zero);
	RUN(test_parser_skips_noise_and_bad_checksum);
	RUN(test_parser_resyncs_on_header_inside_bad_frame);
	RUN(test_starts_in_fault_until_first_frame);
	RUN(test_thresholds_are_inclusive);
	RUN(test_no_echo_and_out_of_range_are_clear_not_fault);
	RUN(test_single_spike_is_rejected);
	RUN(test_escalation_is_immediate_once_confirmed);
	RUN(test_retreat_needs_hysteresis);
	RUN(test_turning_away_goes_straight_to_clear);
	RUN(test_stale_sensor_faults_and_recovers);
	RUN(test_time_reversal_faults);
	RUN(test_invalid_configuration);
	RUN(test_cue_patterns);
	RUN(test_milestone_is_three_pulses);
	RUN(test_lap_is_turn_then_away);
	RUN(test_facing_wall_again_restarts_away_timer);
	RUN(test_second_wall_too_soon_is_ignored);
	RUN(test_laps_count_past_full_log);
	RUN(test_session_time_reversal_is_ignored);
	RUN(test_stage_names);
	printf("%u swim policy tests passed\n", count);
	return 0;
}
