/*
 * Host unit tests for fw_policy.c (ztest, native_sim).
 *
 * Every rule that decides whether an update is admitted, whether a trial
 * image confirms or reverts, and how resets are counted is pinned here.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/ztest.h>

#include "fw_policy.h"

#define V(ma, mi, re, bu) ((struct fw_version){ .major = (ma), .minor = (mi), \
					       .revision = (re), .build = (bu) })

/* ------------------------------------------------------------------------ */
/* Version comparison                                                        */
/* ------------------------------------------------------------------------ */

ZTEST(fw_policy_version, test_cmp_orders_major_minor_revision)
{
	struct fw_version a = V(1, 0, 0, 0);

	zassert_equal(fw_version_cmp(&a, &V(1, 0, 0, 0)), 0, "equal");
	zassert_true(fw_version_cmp(&V(2, 0, 0, 0), &a) > 0, "major newer");
	zassert_true(fw_version_cmp(&V(0, 9, 9, 0), &a) < 0, "major older");
	zassert_true(fw_version_cmp(&V(1, 1, 0, 0), &a) > 0, "minor newer");
	zassert_true(fw_version_cmp(&V(1, 0, 1, 0), &a) > 0, "revision newer");
	zassert_true(fw_version_cmp(&V(1, 0, 0, 0), &V(1, 0, 1, 0)) < 0, "revision older");
}

ZTEST(fw_policy_version, test_cmp_ignores_build_number_like_mcuboot)
{
	/* MCUboot default: build number does not take part in ordering. */
	zassert_equal(fw_version_cmp(&V(2, 1, 0, 7), &V(2, 1, 0, 3)), 0, NULL);
	zassert_equal(fw_version_cmp(&V(2, 1, 0, 0), &V(2, 1, 0, 99)), 0, NULL);
}

ZTEST(fw_policy_version, test_cmp_wide_revision)
{
	/* revision is 16-bit: make sure no 8-bit truncation sneaks in. */
	zassert_true(fw_version_cmp(&V(1, 0, 300, 0), &V(1, 0, 44, 0)) > 0, NULL);
}

ZTEST(fw_policy_version, test_pack)
{
	zassert_equal(fw_version_pack(&V(2, 1, 0, 5)), 0x02010000U, NULL);
	zassert_equal(fw_version_pack(&V(1, 2, 0x1234, 0)), 0x01021234U, NULL);
	zassert_not_equal(fw_version_pack(&V(2, 1, 0, 0)), fw_version_pack(&V(2, 1, 1, 0)), NULL);
}

ZTEST_SUITE(fw_policy_version, NULL, NULL, NULL, NULL, NULL);

/* ------------------------------------------------------------------------ */
/* Upload admission                                                          */
/* ------------------------------------------------------------------------ */

static const struct fw_upload_ctx confirmed_210 = {
	.running = { .major = 2, .minor = 1, .revision = 0, .build = 0 },
	.running_confirmed = true,
	.allow_same_version = true,
};

ZTEST(fw_policy_upload, test_accepts_newer)
{
	zassert_equal(fw_policy_upload_check(&confirmed_210, FW_IMAGE_MAGIC, &V(2, 1, 1, 0)),
		      FW_UPLOAD_ACCEPT, NULL);
	zassert_equal(fw_policy_upload_check(&confirmed_210, FW_IMAGE_MAGIC, &V(3, 0, 0, 0)),
		      FW_UPLOAD_ACCEPT, NULL);
}

ZTEST(fw_policy_upload, test_rejects_downgrade)
{
	zassert_equal(fw_policy_upload_check(&confirmed_210, FW_IMAGE_MAGIC, &V(2, 0, 0, 0)),
		      FW_UPLOAD_REJECT_DOWNGRADE, "minor downgrade");
	zassert_equal(fw_policy_upload_check(&confirmed_210, FW_IMAGE_MAGIC, &V(1, 9, 9, 0)),
		      FW_UPLOAD_REJECT_DOWNGRADE, "major downgrade");
}

ZTEST(fw_policy_upload, test_same_version_follows_switch)
{
	struct fw_upload_ctx strict = confirmed_210;

	zassert_equal(fw_policy_upload_check(&confirmed_210, FW_IMAGE_MAGIC, &V(2, 1, 0, 0)),
		      FW_UPLOAD_ACCEPT, "same version allowed by default");

	/* A higher build number alone is still "the same version". */
	zassert_equal(fw_policy_upload_check(&confirmed_210, FW_IMAGE_MAGIC, &V(2, 1, 0, 9)),
		      FW_UPLOAD_ACCEPT, NULL);

	strict.allow_same_version = false;
	zassert_equal(fw_policy_upload_check(&strict, FW_IMAGE_MAGIC, &V(2, 1, 0, 0)),
		      FW_UPLOAD_REJECT_DOWNGRADE, "same version refused when strict");
	zassert_equal(fw_policy_upload_check(&strict, FW_IMAGE_MAGIC, &V(2, 1, 1, 0)),
		      FW_UPLOAD_ACCEPT, NULL);
}

ZTEST(fw_policy_upload, test_rejects_while_trial_pending)
{
	struct fw_upload_ctx trial = confirmed_210;

	trial.running_confirmed = false;

	/* Even a newer image is refused: slot 1 holds the rollback image. */
	zassert_equal(fw_policy_upload_check(&trial, FW_IMAGE_MAGIC, &V(9, 9, 9, 0)),
		      FW_UPLOAD_REJECT_TRIAL_PENDING, NULL);
	zassert_equal(fw_policy_upload_check(&trial, FW_IMAGE_MAGIC, &V(1, 0, 0, 0)),
		      FW_UPLOAD_REJECT_TRIAL_PENDING, "trial check precedes downgrade check");
}

ZTEST(fw_policy_upload, test_rejects_bad_magic)
{
	zassert_equal(fw_policy_upload_check(&confirmed_210, 0xffffffffU, &V(9, 0, 0, 0)),
		      FW_UPLOAD_REJECT_BAD_HEADER, NULL);
	zassert_equal(fw_policy_upload_check(&confirmed_210, 0x96f3b83cU, &V(9, 0, 0, 0)),
		      FW_UPLOAD_REJECT_BAD_HEADER, "v1 magic is not accepted");
}

ZTEST(fw_policy_upload, test_verdict_strings)
{
	zassert_not_null(fw_upload_verdict_str(FW_UPLOAD_ACCEPT), NULL);
	zassert_not_null(fw_upload_verdict_str(FW_UPLOAD_REJECT_DOWNGRADE), NULL);
	zassert_not_null(fw_upload_verdict_str(FW_UPLOAD_REJECT_TRIAL_PENDING), NULL);
	zassert_not_null(fw_upload_verdict_str(FW_UPLOAD_REJECT_BAD_HEADER), NULL);
	zassert_not_null(fw_upload_verdict_str((enum fw_upload_verdict)99), NULL);
}

ZTEST_SUITE(fw_policy_upload, NULL, NULL, NULL, NULL, NULL);

/* ------------------------------------------------------------------------ */
/* Trial acceptance                                                          */
/* ------------------------------------------------------------------------ */

static const struct fw_accept_params params = {
	.min_uptime_s = 30,
	.deadline_s = 600,
	.require_connection = true,
};

static struct fw_accept_inputs healthy_trial(uint32_t uptime)
{
	return (struct fw_accept_inputs){
		.image_confirmed = false,
		.revert_possible = true,
		.selftest_passed = true,
		.selftest_failed = false,
		.ble_ready = true,
		.ble_connected_once = true,
		.abnormal_reset = false,
		.uptime_s = uptime,
	};
}

ZTEST(fw_policy_accept, test_confirmed_image_needs_nothing)
{
	struct fw_accept_inputs in = healthy_trial(0);

	in.image_confirmed = true;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_NOTHING, NULL);

	/* Even with every other input looking bad. */
	in.selftest_failed = true;
	in.abnormal_reset = true;
	in.uptime_s = 100000;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_NOTHING, NULL);
}

ZTEST(fw_policy_accept, test_waits_for_min_uptime)
{
	struct fw_accept_inputs in = healthy_trial(0);

	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_WAIT, "t=0");
	in.uptime_s = 29;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_WAIT, "t=29");
	in.uptime_s = 30;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_CONFIRM, "t=30");
}

ZTEST(fw_policy_accept, test_waits_for_connection_when_required)
{
	struct fw_accept_inputs in = healthy_trial(120);
	struct fw_accept_params no_conn = params;

	in.ble_connected_once = false;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_WAIT, NULL);

	no_conn.require_connection = false;
	zassert_equal(fw_policy_acceptance(&no_conn, &in), FW_ACCEPT_CONFIRM, NULL);
}

ZTEST(fw_policy_accept, test_waits_for_self_tests_and_ble)
{
	struct fw_accept_inputs in = healthy_trial(120);

	in.selftest_passed = false;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_WAIT, "self-test pending");

	in = healthy_trial(120);
	in.ble_ready = false;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_WAIT, "no advertising");
}

ZTEST(fw_policy_accept, test_reverts_on_self_test_failure_immediately)
{
	struct fw_accept_inputs in = healthy_trial(0);

	in.selftest_passed = false;
	in.selftest_failed = true;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_REVERT, NULL);
}

ZTEST(fw_policy_accept, test_reverts_after_abnormal_reset)
{
	struct fw_accept_inputs in = healthy_trial(300);

	in.abnormal_reset = true;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_REVERT, NULL);
}

ZTEST(fw_policy_accept, test_reverts_at_deadline)
{
	struct fw_accept_inputs in = healthy_trial(599);

	in.ble_connected_once = false;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_WAIT, "t=599");
	in.uptime_s = 600;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_REVERT, "t=600");
}

ZTEST(fw_policy_accept, test_deadline_beats_confirm_when_both_true)
{
	/* A degenerate configuration (deadline <= min uptime) must still be
	 * fail-safe: the image is reverted rather than confirmed.
	 */
	struct fw_accept_params tight = { .min_uptime_s = 60, .deadline_s = 60,
					  .require_connection = false };
	struct fw_accept_inputs in = healthy_trial(60);

	zassert_equal(fw_policy_acceptance(&tight, &in), FW_ACCEPT_REVERT, NULL);
}

ZTEST(fw_policy_accept, test_fresh_install_is_only_ever_confirmed)
{
	/* No image in the secondary slot: a reboot would change nothing. */
	struct fw_accept_inputs in = healthy_trial(5);

	in.revert_possible = false;
	in.ble_connected_once = false;

	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_WAIT, "min uptime applies");
	in.uptime_s = 30;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_CONFIRM,
		      "no connection needed when there is nothing to revert to");

	in.uptime_s = 100000;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_CONFIRM, "no deadline");

	in.abnormal_reset = true;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_CONFIRM,
		      "abnormal history does not reboot a sole image");

	in.abnormal_reset = false;
	in.selftest_passed = false;
	in.selftest_failed = true;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_WAIT,
		      "failed self-test: stay unconfirmed, never reboot");

	in.selftest_failed = false;
	in.ble_ready = false;
	zassert_equal(fw_policy_acceptance(&params, &in), FW_ACCEPT_WAIT, NULL);
}

ZTEST(fw_policy_accept, test_revert_cause)
{
	struct fw_accept_inputs in = healthy_trial(600);

	zassert_equal(fw_policy_revert_cause(&params, &in), FW_REVERT_CAUSE_DEADLINE, NULL);
	in.abnormal_reset = true;
	zassert_equal(fw_policy_revert_cause(&params, &in), FW_REVERT_CAUSE_ABNORMAL_RESET, NULL);
	in.selftest_failed = true;
	zassert_equal(fw_policy_revert_cause(&params, &in), FW_REVERT_CAUSE_SELFTEST, NULL);

	in = healthy_trial(10);
	zassert_equal(fw_policy_revert_cause(&params, &in), 0, "no cause while waiting");
}

ZTEST(fw_policy_accept, test_decision_strings)
{
	zassert_not_null(fw_accept_decision_str(FW_ACCEPT_NOTHING), NULL);
	zassert_not_null(fw_accept_decision_str(FW_ACCEPT_WAIT), NULL);
	zassert_not_null(fw_accept_decision_str(FW_ACCEPT_CONFIRM), NULL);
	zassert_not_null(fw_accept_decision_str(FW_ACCEPT_REVERT), NULL);
	zassert_not_null(fw_accept_decision_str((enum fw_accept_decision)99), NULL);
}

ZTEST_SUITE(fw_policy_accept, NULL, NULL, NULL, NULL, NULL);

/* ------------------------------------------------------------------------ */
/* Reset classification                                                      */
/* ------------------------------------------------------------------------ */

ZTEST(fw_policy_reset, test_hardware_flags_without_breadcrumb)
{
	struct fw_reset_class c;

	c = fw_policy_classify_reset(FW_RST_FLAG_WATCHDOG, FW_CRUMB_NONE);
	zassert_equal(c.kind, FW_RESET_WATCHDOG, NULL);
	zassert_true(c.abnormal, NULL);

	c = fw_policy_classify_reset(FW_RST_FLAG_LOCKUP, FW_CRUMB_NONE);
	zassert_equal(c.kind, FW_RESET_LOCKUP, NULL);
	zassert_true(c.abnormal, NULL);

	c = fw_policy_classify_reset(FW_RST_FLAG_SOFTWARE, FW_CRUMB_NONE);
	zassert_equal(c.kind, FW_RESET_SW_UNATTRIBUTED, NULL);
	zassert_false(c.abnormal, "loader / debugger resets must not count");

	c = fw_policy_classify_reset(FW_RST_FLAG_POR, FW_CRUMB_NONE);
	zassert_equal(c.kind, FW_RESET_POWER_ON, NULL);
	zassert_false(c.abnormal, NULL);

	c = fw_policy_classify_reset(FW_RST_FLAG_PIN, FW_CRUMB_NONE);
	zassert_equal(c.kind, FW_RESET_PIN, NULL);
	zassert_false(c.abnormal, NULL);

	c = fw_policy_classify_reset(FW_RST_FLAG_DEBUG, FW_CRUMB_NONE);
	zassert_equal(c.kind, FW_RESET_DEBUG, NULL);
	zassert_false(c.abnormal, NULL);

	c = fw_policy_classify_reset(FW_RST_FLAG_LPWAKE, FW_CRUMB_NONE);
	zassert_equal(c.kind, FW_RESET_LOW_POWER_WAKE, NULL);
	zassert_false(c.abnormal, NULL);

	c = fw_policy_classify_reset(0, FW_CRUMB_NONE);
	zassert_equal(c.kind, FW_RESET_UNKNOWN, NULL);
	zassert_false(c.abnormal, NULL);
}

ZTEST(fw_policy_reset, test_breadcrumbs_override_flags)
{
	struct fw_reset_class c;

	/* The stock UF2 loader may clear RESETREAS: breadcrumbs alone must do. */
	c = fw_policy_classify_reset(0, FW_CRUMB_WDT_PRETIMEOUT);
	zassert_equal(c.kind, FW_RESET_WATCHDOG, NULL);
	zassert_true(c.abnormal, NULL);

	c = fw_policy_classify_reset(FW_RST_FLAG_SOFTWARE, FW_CRUMB_FATAL_ERROR);
	zassert_equal(c.kind, FW_RESET_FATAL_ERROR, NULL);
	zassert_true(c.abnormal, NULL);

	c = fw_policy_classify_reset(FW_RST_FLAG_SOFTWARE, FW_CRUMB_SELFTEST_FAIL);
	zassert_equal(c.kind, FW_RESET_SELFTEST, NULL);
	zassert_true(c.abnormal, NULL);
}

ZTEST(fw_policy_reset, test_requested_software_resets_are_normal)
{
	struct fw_reset_class c;

	c = fw_policy_classify_reset(FW_RST_FLAG_SOFTWARE, FW_CRUMB_SMP_RESET);
	zassert_equal(c.kind, FW_RESET_SW_REQUESTED, NULL);
	zassert_false(c.abnormal, NULL);

	c = fw_policy_classify_reset(FW_RST_FLAG_SOFTWARE, FW_CRUMB_ACCEPT_REVERT);
	zassert_equal(c.kind, FW_RESET_SW_REQUESTED, NULL);
	zassert_false(c.abnormal, "a deliberate revert is not a crash");

	c = fw_policy_classify_reset(FW_RST_FLAG_SOFTWARE, FW_CRUMB_SELF_REBOOT);
	zassert_false(c.abnormal, NULL);

	/* Flags lost, breadcrumb kept. */
	c = fw_policy_classify_reset(0, FW_CRUMB_SMP_RESET);
	zassert_equal(c.kind, FW_RESET_SW_REQUESTED, NULL);
	zassert_false(c.abnormal, NULL);
}

ZTEST(fw_policy_reset, test_watchdog_flag_beats_stale_request_breadcrumb)
{
	/* Reset requested, but the watchdog fired first: that is abnormal. */
	struct fw_reset_class c =
		fw_policy_classify_reset(FW_RST_FLAG_WATCHDOG, FW_CRUMB_SMP_RESET);

	zassert_equal(c.kind, FW_RESET_WATCHDOG, NULL);
	zassert_true(c.abnormal, NULL);
}

ZTEST(fw_policy_reset, test_kind_strings)
{
	for (int k = FW_RESET_UNKNOWN; k <= FW_RESET_SELFTEST; k++) {
		zassert_not_null(fw_reset_kind_str((enum fw_reset_kind)k), NULL);
	}
	zassert_not_null(fw_reset_kind_str((enum fw_reset_kind)99), NULL);
}

ZTEST_SUITE(fw_policy_reset, NULL, NULL, NULL, NULL, NULL);

/* ------------------------------------------------------------------------ */
/* Restart limit                                                             */
/* ------------------------------------------------------------------------ */

#define IMG_A 0x02010000U
#define IMG_B 0x02010001U

ZTEST(fw_policy_restart, test_counts_consecutive_abnormal_resets)
{
	uint32_t n = 0;

	zassert_false(fw_policy_restart_limit(false, 0, IMG_A, true, 3, &n), NULL);
	zassert_equal(n, 1, NULL);
	zassert_false(fw_policy_restart_limit(true, IMG_A, IMG_A, true, 3, &n), NULL);
	zassert_equal(n, 2, NULL);
	zassert_true(fw_policy_restart_limit(true, IMG_A, IMG_A, true, 3, &n), "third strike");
	zassert_equal(n, 3, NULL);
	zassert_true(fw_policy_restart_limit(true, IMG_A, IMG_A, true, 3, &n), "stays exceeded");
}

ZTEST(fw_policy_restart, test_normal_reset_keeps_count)
{
	uint32_t n = 2;

	zassert_false(fw_policy_restart_limit(true, IMG_A, IMG_A, false, 3, &n), NULL);
	zassert_equal(n, 2, "a normal reset does not clear the history");
	zassert_true(fw_policy_restart_limit(true, IMG_A, IMG_A, true, 3, &n), NULL);
}

ZTEST(fw_policy_restart, test_new_image_or_lost_record_starts_over)
{
	uint32_t n = 2;

	zassert_false(fw_policy_restart_limit(true, IMG_A, IMG_B, true, 3, &n),
		      "another image inherits nothing");
	zassert_equal(n, 1, NULL);

	n = 2;
	zassert_false(fw_policy_restart_limit(false, IMG_A, IMG_A, true, 3, &n),
		      "invalid record (power cycle) starts over");
	zassert_equal(n, 1, NULL);

	n = 7;
	zassert_false(fw_policy_restart_limit(false, IMG_A, IMG_A, false, 3, &n), NULL);
	zassert_equal(n, 0, NULL);
}

ZTEST(fw_policy_restart, test_limit_zero_disables)
{
	uint32_t n = 100;

	zassert_false(fw_policy_restart_limit(true, IMG_A, IMG_A, true, 0, &n), NULL);
	zassert_equal(n, 101, NULL);
}

ZTEST(fw_policy_restart, test_counter_saturates)
{
	uint32_t n = UINT32_MAX;

	zassert_true(fw_policy_restart_limit(true, IMG_A, IMG_A, true, 3, &n), NULL);
	zassert_equal(n, UINT32_MAX, NULL);
}

ZTEST_SUITE(fw_policy_restart, NULL, NULL, NULL, NULL, NULL);
