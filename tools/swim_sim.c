/*
 * Host simulation of the swim firmware: runs the wearable's own
 * aquatap_ble/src/swim_policy.c against a modelled swimmer and prints the
 * log lines the XIAO prints over USB when the sonar and DRV2605L answer.
 * It is a model, not a measurement: the sonar distances are generated here.
 *
 *   gcc -std=c11 -O2 -I aquatap_ble/src aquatap_ble/src/swim_policy.c tools/swim_sim.c -lm -o swim_sim
 *   ./swim_sim [lengths]
 *
 * Model: 25-yard pool, 1.2 m/s, the sonar sees the wall from 6.0 m (the
 * SEN0599 rating; pool reports suggest less), +/-25 mm noise, an occasional
 * bubble echo, a 350 ms reaction to the turn buzz and a 0.9 s flip turn.
 * Settings are the firmware defaults (swim/swim.conf, Kconfig).
 *
 * SPDX-License-Identifier: Apache-2.0
 */
#include "swim_policy.h"

#include <stdio.h>
#include <stdlib.h>

#define TICK_MS 25
#define SONAR_PERIOD_MS 50
#define TURN_BUZZ_MAX_MS 3000
#define LAP_CUE_EVERY 10
#define POOL_MM 22860.0
#define SPEED_MM_PER_MS 1.2
#define SONAR_RANGE_MM 6000.0
#define REACTION_MS 350
#define FLIP_MS 900

static uint32_t rng = 12345;

static int noise(int span)
{
	rng = rng * 1103515245U + 12345U;
	return (int)((rng >> 16) % (2U * (uint32_t)span + 1U)) - span;
}

static void stamp(uint64_t ms)
{
	printf("[%02u:%02u:%02u.%03u] <inf> swim: ", (unsigned)(ms / 3600000U),
	       (unsigned)(ms / 60000U % 60U), (unsigned)(ms / 1000U % 60U), (unsigned)(ms % 1000U));
}

int main(int argc, char **argv)
{
	const int lengths = argc > 1 ? atoi(argv[1]) : 10;
	const struct swim_alert_config acfg = {
		.zones = { .range_mm = 3000, .close_mm = 2000, .turn_mm = 1200, .hysteresis_mm = 150 },
		.max_range_mm = 6000,
		.stale_ms = 500,
	};
	const struct swim_session_config scfg = { .away_ms = 1000, .min_lap_ms = 5000 };
	struct swim_alert_state alert;
	struct swim_session session;
	enum { SWIMMING, REACTING, FLIPPING } phase = SWIMMING;
	double wall_mm = POOL_MM - 1500.0; /* pushed off the start wall */
	uint64_t phase_since = 0;
	uint64_t milestone_start = 0;
	uint64_t last_print = 0;
	uint64_t last_event = 0;
	bool milestone = false;
	uint32_t triggers = 0;
	uint32_t frames = 0;
	uint32_t last_bytes = 0;
	enum swim_stage previous = SWIM_STAGE_COUNT;

	swim_alert_reset(&alert, 0);
	swim_session_reset(&session, 0);
	printf("=== SIMULATION: swim_policy.c with a modelled swimmer (not hardware data) ===\n");
	stamp(0);
	printf("swim mode: RANGE 3000 mm, CLOSE 2000 mm, TURN 1200 mm, sonar every 50 ms\n");

	uint64_t end_ms = 0; /* run on briefly after the last lap to show its cue */

	for (uint64_t now = TICK_MS; end_ms == 0U || now < end_ms; now += TICK_MS) {
		enum swim_stage stage;
		uint8_t level;
		bool lap;
		bool verbose;

		/* Swimmer */
		if (phase == SWIMMING) {
			wall_mm -= SPEED_MM_PER_MS * TICK_MS;
			if (alert.stage == SWIM_STAGE_TURN) {
				phase = REACTING;
				phase_since = now;
			}
		} else if (phase == REACTING) {
			wall_mm -= SPEED_MM_PER_MS * TICK_MS;
			if (now - phase_since >= REACTION_MS) {
				phase = FLIPPING;
				phase_since = now;
			}
		} else if (now - phase_since >= FLIP_MS) {
			phase = SWIMMING; /* pushed off: the next wall is a pool length away */
			wall_mm = POOL_MM - wall_mm - 1500.0;
		} else {
			wall_mm -= 0.3 * TICK_MS;
		}
		if (wall_mm < 300.0) {
			wall_mm = 300.0;
		}

		/* Sonar: a frame every other tick; 0 = no echo. */
		stage = alert.stage;
		if (now % SONAR_PERIOD_MS == 0) {
			bool facing_wall = phase != FLIPPING || now - phase_since < 300;
			uint16_t mm = 0;

			if (facing_wall && wall_mm <= SONAR_RANGE_MM) {
				mm = (uint16_t)(wall_mm + noise(25));
			}
			if (wall_mm > 8000.0 && noise(70) == 0) {
				mm = (uint16_t)(600 + noise(200)); /* bubble or a passing arm */
			}
			triggers++;
			frames++;
			last_bytes = 0xFF000000U | ((uint32_t)mm << 8) | (uint8_t)(0xFF + (mm >> 8) + (mm & 0xFF));
			stage = swim_alert_update(&alert, &acfg, true, mm, now);
		} else {
			stage = swim_alert_update(&alert, &acfg, false, 0, now);
		}

		lap = swim_session_update(&session, &scfg, stage, now);
		if (milestone && now - milestone_start >= SWIM_MILESTONE_MS) {
			milestone = false;
		}
		if (stage == SWIM_STAGE_CLEAR && milestone) {
			level = swim_milestone_level((uint32_t)(now - milestone_start));
		} else {
			level = swim_cue_level(stage, (uint32_t)(now - alert.stage_since_ms),
					       TURN_BUZZ_MAX_MS);
		}

		verbose = session.laps < 1U || session.laps + 1U >= (uint32_t)lengths;
		if (stage != previous) {
			last_event = now;
			if (verbose) {
				stamp(now);
				printf("stage %s (%u mm)\n", swim_stage_name(stage), alert.filtered_mm);
			}
			previous = stage;
		}
		if (lap) {
			last_event = now;
			stamp(now);
			printf("lap %u\n", session.laps);
			if (session.laps % LAP_CUE_EVERY == 0U) {
				milestone = true;
				milestone_start = now;
			}
			if (session.laps >= (uint32_t)lengths) {
				end_ms = now + 2500U;
			}
		}
		if (verbose && (stage != SWIM_STAGE_CLEAR || now - last_event <= 2000) &&
		    now - last_print >= 1000) {
			stamp(now);
			printf("SWIM dist=%u stage=%s motor=%u%% laps=%u | sonar frames=%u/%u "
			       "rx=%uB last=%08x baud=115200 csum=0 | haptic ok\n",
			       alert.filtered_mm, swim_stage_name(stage), level, session.laps, frames,
			       triggers, frames * 4U, last_bytes);
			last_print = now;
		}
		if (session.laps == 1U && lengths > 2 && phase == SWIMMING && now - last_event == 3000) {
			printf("   ... lengths 2-%d: same pattern, stage and lap lines only shown for the last ...\n",
			       lengths - 1);
		}
	}

	printf("\n=== Phone sync after the swim (Laps characteristic, decoded) ===\n");
	printf("length  wall time   split    turn\n");
	for (uint16_t i = 0; i < session.logged; i++) {
		uint32_t split = session.log[i].wall_ms - (i ? session.log[i - 1].wall_ms : 0U);

		printf("%6u  %7.1f s  %5.1f s  %4u ms\n", i + 1U, session.log[i].wall_ms / 1000.0,
		       split / 1000.0, session.log[i].turn_ms);
	}
	printf("total %u lengths = %.0f yd\n", session.laps, session.laps * 25.0);
	return 0;
}
