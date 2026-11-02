#include "alert.h"

#include <zephyr/ztest.h>

ZTEST(alert, test_approach_and_inclusive_thresholds)
{
	zassert_equal(alert_update(ALERT_CLEAR, 2000, true, 0), ALERT_CLEAR);
	zassert_equal(alert_update(ALERT_CLEAR, 1501, true, 0), ALERT_CLEAR);
	zassert_equal(alert_update(ALERT_CLEAR, 1500, true, 0), ALERT_APPROACHING);
	zassert_equal(alert_update(ALERT_APPROACHING, 751, true, 0), ALERT_APPROACHING);
	zassert_equal(alert_update(ALERT_APPROACHING, 750, true, 0), ALERT_NEAR);
}

ZTEST(alert, test_retreat_hysteresis)
{
	zassert_equal(alert_update(ALERT_NEAR, 850, true, 0), ALERT_NEAR);
	zassert_equal(alert_update(ALERT_NEAR, 851, true, 0), ALERT_APPROACHING);
	zassert_equal(alert_update(ALERT_APPROACHING, 1600, true, 0), ALERT_APPROACHING);
	zassert_equal(alert_update(ALERT_APPROACHING, 1601, true, 0), ALERT_CLEAR);
}

ZTEST(alert, test_large_distance_changes)
{
	zassert_equal(alert_update(ALERT_CLEAR, 300, true, 0), ALERT_NEAR);
	zassert_equal(alert_update(ALERT_NEAR, 3000, true, 0), ALERT_CLEAR);
	zassert_equal(alert_update(ALERT_NEAR, 1550, true, 0), ALERT_APPROACHING);
}

ZTEST(alert, test_stale_invalid_and_future_samples)
{
	const uint16_t distances[] = {500, 1000, 2000};

	for (enum alert_state state = ALERT_CLEAR; state <= ALERT_SENSOR_FAULT; state++) {
		for (size_t i = 0; i < ARRAY_SIZE(distances); i++) {
			zassert_equal(alert_update(state, distances[i], false, 0),
				      ALERT_SENSOR_FAULT);
			zassert_equal(alert_update(state, distances[i], true, ALERT_STALE_MS),
				      ALERT_SENSOR_FAULT);
			zassert_equal(alert_update(state, distances[i], true, -1),
				      ALERT_SENSOR_FAULT);
			zassert_equal(alert_update(state, distances[i], true, INT64_MAX),
				      ALERT_SENSOR_FAULT);
		}
	}
	zassert_equal(alert_update(ALERT_CLEAR, 2000, true, ALERT_STALE_MS - 1),
		      ALERT_CLEAR);
	zassert_equal(alert_update(ALERT_NEAR, 500, true, ALERT_STALE_MS - 1), ALERT_NEAR);
}

ZTEST(alert, test_recovery_uses_fresh_measurement)
{
	zassert_equal(alert_update(ALERT_SENSOR_FAULT, 500, true, 0), ALERT_NEAR);
	zassert_equal(alert_update(ALERT_SENSOR_FAULT, 1000, true, 0), ALERT_APPROACHING);
	zassert_equal(alert_update(ALERT_SENSOR_FAULT, 2000, true, 0), ALERT_CLEAR);
}

ZTEST(alert, test_jitter_does_not_clear_warning)
{
	const uint16_t distances[] = {1490, 1510, 1495, 1550, 1500, 1599};
	const uint16_t near_distances[] = {740, 760, 749, 820, 850};
	enum alert_state state = ALERT_CLEAR;

	for (size_t i = 0; i < ARRAY_SIZE(distances); i++) {
		state = alert_update(state, distances[i], true, 0);
		zassert_equal(state, ALERT_APPROACHING);
	}
	state = alert_update(state, 1601, true, 0);
	zassert_equal(state, ALERT_CLEAR);
	for (size_t i = 0; i < ARRAY_SIZE(near_distances); i++) {
		state = alert_update(state, near_distances[i], true, 0);
		zassert_equal(state, ALERT_NEAR);
	}
	zassert_equal(alert_update(state, 851, true, 0), ALERT_APPROACHING);
}

ZTEST_SUITE(alert, NULL, NULL, NULL, NULL, NULL);
