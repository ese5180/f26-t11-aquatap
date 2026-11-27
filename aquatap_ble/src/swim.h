/*
 * Swim mode: sonar wall alerts with graded haptics and lap logging.
 *
 * One thread ticks every CONFIG_AQUATAP_SWIM_TICK_MS: it triggers the sonar,
 * runs the wall-alert stages and the lap log (swim_policy.c), and drives the
 * DRV2605L motor and the blue LED with the cue for the current stage. Alerts
 * are computed on the wearable because 2.4 GHz radio does not reach a phone
 * through water; the BLE swim service (swim_gatt.c) reads the results after
 * the swim.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AQUATAP_SWIM_H_
#define AQUATAP_SWIM_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "swim_policy.h"

/* Plain shifts (not BIT()) so the packet and telemetry encoders that use these
 * flags also compile in the native contract tests.
 */
#define SWIM_FLAG_SENSOR_OK (1U << 0)	/* sonar frames are arriving */
#define SWIM_FLAG_HAPTIC_OK (1U << 1)	/* DRV2605L configured and answering */
#define SWIM_FLAG_LOG_FULL (1U << 2)	/* lap log full; laps still counted */
#define SWIM_FLAG_TEST_CUE (1U << 3)	/* a requested test cue is playing */
#define SWIM_FLAG_IMU_OK (1U << 4)	/* latest six-axis sample is fresh and valid */

struct swim_status {
	uint8_t stage;		/* enum swim_stage */
	uint8_t flags;		/* SWIM_FLAG_* */
	uint8_t motor_percent;
	uint16_t distance_mm;	/* filtered; SWIM_DISTANCE_NONE when no echo */
	uint32_t laps;
	uint32_t session_ms;
};

#if defined(CONFIG_AQUATAP_SWIM)

/* Configures the sonar UART and the haptic driver. In safe mode only the
 * outputs are put in a known state; the swim thread is not started.
 */
int swim_init(bool safe_mode);

/* True when the sonar UART and the haptic driver are both ready. */
bool swim_ready(void);

void swim_start(void);

void swim_get_status(struct swim_status *out);

/* Copies up to max lap entries starting at index first. Returns the number
 * copied; *logged receives the number of entries in the log.
 */
size_t swim_copy_laps(uint16_t first, struct swim_lap *out, size_t max, uint16_t *logged);

void swim_request_new_session(void);

/* Plays the cue of a stage for three seconds (bench check without water).
 * Returns -EINVAL for an unknown stage.
 */
int swim_request_test_cue(uint8_t stage);

void swim_get_zones(struct swim_zones *out);

/* Validates, applies and stores the alert distances. Returns -EINVAL when
 * swim_zones_valid() rejects them or they exceed the sensor's range.
 */
int swim_set_zones(const struct swim_zones *zones);

/* Implemented by swim_gatt.c: schedules a status notification. */
void swim_gatt_status_changed(void);

#else

static inline int swim_init(bool safe_mode) { (void)safe_mode; return 0; }
static inline bool swim_ready(void) { return true; }
static inline void swim_start(void) { }

#endif

#endif /* AQUATAP_SWIM_H_ */
