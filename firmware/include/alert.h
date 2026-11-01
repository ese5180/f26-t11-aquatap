#ifndef AQUATAP_ALERT_H
#define AQUATAP_ALERT_H

#include <stdbool.h>
#include <stdint.h>

/* Initial tabletop-demo settings, not validated swimming thresholds. */
#define ALERT_NEAR_MM 750U
#define ALERT_APPROACH_MM 1500U
#define ALERT_HYSTERESIS_MM 100U
#define ALERT_STALE_MS 500

enum alert_state {
	ALERT_CLEAR,
	ALERT_APPROACHING,
	ALERT_NEAR,
	ALERT_SENSOR_FAULT,
};

/*
 * Pure policy: call even when no new sample arrives so stale data faults.
 * The sensor backend must set valid=false for an unusable measurement.
 * Initialize previous to ALERT_SENSOR_FAULT before the first valid sample.
 */
enum alert_state alert_update(enum alert_state previous, uint16_t distance_mm,
			      bool valid, int64_t sample_age_ms);
const char *alert_state_name(enum alert_state state);

#endif
