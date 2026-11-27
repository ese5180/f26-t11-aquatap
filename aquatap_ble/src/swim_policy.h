/*
 * Hardware-independent swim logic, shared by the wearable and the native
 * contract tests (aquatap_ble/tests/swim, tools/test_swim.py):
 *
 *   - sonar frame parser for the SEN0599 / DYP-L08 UART-controlled output
 *   - wall-alert stages with a spike filter and retreat hysteresis
 *   - haptic cue patterns (the four stages of the pitch deck plus a
 *     distinct "no sensor" pattern and a lap milestone)
 *   - lap log: one entry per wall turn, with the turn duration
 *
 * Every state object has exactly one caller. Times are monotonic
 * milliseconds (k_uptime_get() on the device), never wall-clock time.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AQUATAP_SWIM_POLICY_H_
#define AQUATAP_SWIM_POLICY_H_

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ------------------------------------------------------------------------ */
/* Sonar frames                                                             */
/* ------------------------------------------------------------------------ */

/* Reply to one trigger byte: 0xFF, distance high, distance low, checksum.
 * Checksum = low byte of (0xFF + high + low). Distance in millimetres.
 * The sensor reports 0 when it has no echo (out of range or out of water).
 */
#define SONAR_FRAME_HEADER 0xFFU
#define SONAR_FRAME_LEN 4U
#define SONAR_TRIGGER_BYTE 0x55U

struct sonar_parser {
	uint8_t buf[SONAR_FRAME_LEN];
	uint8_t len;
	uint32_t frames;
	uint32_t checksum_errors;
};

void sonar_parser_reset(struct sonar_parser *p);

/* Feeds one received byte. Returns true and sets *distance_mm when this byte
 * completes a frame with a valid checksum. Resynchronises on the next header
 * byte after a corrupted frame.
 */
bool sonar_parser_feed(struct sonar_parser *p, uint8_t byte, uint16_t *distance_mm);

/* ------------------------------------------------------------------------ */
/* Wall-alert stages                                                        */
/* ------------------------------------------------------------------------ */

enum swim_stage {
	SWIM_STAGE_CLEAR = 0,	/* 1. normal swim: no cue */
	SWIM_STAGE_RANGE,	/* 2. wall in range: slow pulse */
	SWIM_STAGE_CLOSE,	/* 3. getting close: faster pulse */
	SWIM_STAGE_TURN,	/* 4. turn now: continuous buzz */
	SWIM_STAGE_FAULT,	/* sensor silent: distinct pattern, never silent */
	SWIM_STAGE_COUNT,
};

/* A distance used for "no echo": farther than any threshold. */
#define SWIM_DISTANCE_NONE 0xFFFFU

struct swim_zones {
	uint16_t range_mm;	/* enter RANGE at or below this distance */
	uint16_t close_mm;	/* enter CLOSE at or below */
	uint16_t turn_mm;	/* enter TURN at or below */
	uint16_t hysteresis_mm;	/* leave a stage only above its threshold + this */
};

struct swim_alert_config {
	struct swim_zones zones;
	uint16_t max_range_mm;	/* readings above this count as no echo */
	uint32_t stale_ms;	/* no frame for this long: SWIM_STAGE_FAULT */
};

struct swim_alert_state {
	enum swim_stage stage;
	uint64_t stage_since_ms;
	uint64_t last_sample_ms;
	bool have_sample;
	uint8_t count;		/* samples in the median window (max 3) */
	uint16_t window[3];	/* most recent first */
	uint16_t filtered_mm;	/* median distance, SWIM_DISTANCE_NONE if no echo */
};

/* Thresholds must be strictly ordered (turn < close < range), and the
 * hysteresis smaller than every gap between them.
 */
bool swim_zones_valid(const struct swim_zones *z);
bool swim_alert_config_valid(const struct swim_alert_config *c);

/* Starts in SWIM_STAGE_FAULT until the first frame arrives. */
void swim_alert_reset(struct swim_alert_state *s, uint64_t now_ms);

/*
 * Call on every tick. sample is true when distance_mm is a new reading taken
 * at now_ms (0 = no echo). Returns the stage for this tick.
 *
 * A median of the last three readings rejects single spikes (bubbles, a
 * passing arm). Escalation is immediate; retreat needs the filtered distance
 * to exceed the current stage's threshold plus the hysteresis. No frame for
 * stale_ms, or a configuration error, gives SWIM_STAGE_FAULT and clears the
 * filter so that recovery starts from fresh readings.
 */
enum swim_stage swim_alert_update(struct swim_alert_state *s, const struct swim_alert_config *c,
				  bool sample, uint16_t distance_mm, uint64_t now_ms);

const char *swim_stage_name(enum swim_stage stage);

/* ------------------------------------------------------------------------ */
/* Haptic cues                                                              */
/* ------------------------------------------------------------------------ */

/* Motor strength in percent (0 = off) for a stage, elapsed_ms after the
 * stage began, so that every new stage starts with a pulse immediately.
 *
 *   CLEAR  off
 *   RANGE  150 ms at 60 % every 1000 ms           (slow pulse)
 *   CLOSE  150 ms at 80 % every  350 ms           (faster pulse)
 *   TURN   100 % continuously for turn_max_ms, then off until the stage
 *          changes (a swimmer resting at the wall is not buzzed forever);
 *          turn_max_ms = 0 means no limit
 *   FAULT  two 80 ms ticks at 60 % every 2000 ms  ("no signal", SEC-06)
 */
uint8_t swim_cue_level(enum swim_stage stage, uint32_t elapsed_ms, uint32_t turn_max_ms);

/* Lap milestone, played once: three 250 ms pulses at 100 %, 200 ms apart.
 * Returns 0 once elapsed_ms is past the end (SWIM_MILESTONE_MS).
 */
#define SWIM_MILESTONE_MS 1150U
uint8_t swim_milestone_level(uint32_t elapsed_ms);

/* ------------------------------------------------------------------------ */
/* Laps                                                                     */
/* ------------------------------------------------------------------------ */

/* 200 lengths: 5000 yd in a 25-yard pool. */
#define SWIM_LAP_LOG_MAX 200U

struct swim_lap {
	uint32_t wall_ms;	/* session time when the TURN cue began */
	uint16_t turn_ms;	/* TURN cue start until the swimmer left the wall */
};

struct swim_session_config {
	uint32_t away_ms;	/* CLEAR this long after a wall completes the lap */
	uint32_t min_lap_ms;	/* ignore a wall this soon after the previous one */
};

struct swim_session {
	uint64_t start_ms;
	uint32_t laps;		/* lengths completed, keeps counting past the log */
	bool at_wall;		/* TURN reached, waiting for the swimmer to leave */
	uint64_t wall_ms;	/* when TURN began at this wall */
	uint64_t clear_since_ms;
	bool clear_seen;
	bool have_last_wall;
	uint64_t last_wall_ms;
	uint16_t logged;	/* entries in log[] */
	struct swim_lap log[SWIM_LAP_LOG_MAX];
};

void swim_session_reset(struct swim_session *s, uint64_t now_ms);

/*
 * Call on every tick with the current stage. A lap is a TURN followed by
 * away_ms of CLEAR (the swimmer turned and the sonar faces open water).
 * Returns true on the tick that completes a lap.
 */
bool swim_session_update(struct swim_session *s, const struct swim_session_config *c,
			 enum swim_stage stage, uint64_t now_ms);

#ifdef __cplusplus
}
#endif

#endif /* AQUATAP_SWIM_POLICY_H_ */
