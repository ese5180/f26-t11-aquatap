#include "alert.h"

enum alert_state alert_update(enum alert_state previous, uint16_t distance_mm,
			      bool valid, int64_t sample_age_ms)
{
	if (!valid || sample_age_ms < 0 || sample_age_ms >= ALERT_STALE_MS) {
		return ALERT_SENSOR_FAULT;
	}

	/* Escalate immediately; hysteresis only delays de-escalation. */
	if (distance_mm <= ALERT_NEAR_MM ||
	    (previous == ALERT_NEAR &&
	     distance_mm <= ALERT_NEAR_MM + ALERT_HYSTERESIS_MM)) {
		return ALERT_NEAR;
	}
	if (distance_mm <= ALERT_APPROACH_MM ||
	    ((previous == ALERT_APPROACHING || previous == ALERT_NEAR) &&
	     distance_mm <= ALERT_APPROACH_MM + ALERT_HYSTERESIS_MM)) {
		return ALERT_APPROACHING;
	}
	return ALERT_CLEAR;
}

const char *alert_state_name(enum alert_state state)
{
	switch (state) {
	case ALERT_CLEAR:
		return "CLEAR";
	case ALERT_APPROACHING:
		return "APPROACHING";
	case ALERT_NEAR:
		return "NEAR";
	case ALERT_SENSOR_FAULT:
		return "SENSOR_FAULT";
	default:
		return "UNKNOWN";
	}
}
