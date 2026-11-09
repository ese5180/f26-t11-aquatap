/*
 * AquaTap firmware update and health policy (pure logic).
 *
 * See fw_policy.h. Keep this file free of Zephyr includes so that
 * tests/fw_policy can build it for native_sim unchanged.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include "fw_policy.h"

int fw_version_cmp(const struct fw_version *a, const struct fw_version *b)
{
	if (a->major != b->major) {
		return (a->major > b->major) ? 1 : -1;
	}
	if (a->minor != b->minor) {
		return (a->minor > b->minor) ? 1 : -1;
	}
	if (a->revision != b->revision) {
		return (a->revision > b->revision) ? 1 : -1;
	}
	return 0;
}

uint32_t fw_version_pack(const struct fw_version *v)
{
	return ((uint32_t)v->major << 24) | ((uint32_t)v->minor << 16) |
	       (uint32_t)v->revision;
}

enum fw_upload_verdict fw_policy_upload_check(const struct fw_upload_ctx *ctx,
					      uint32_t hdr_magic,
					      const struct fw_version *candidate)
{
	if (hdr_magic != FW_IMAGE_MAGIC) {
		return FW_UPLOAD_REJECT_BAD_HEADER;
	}

	/* The trial check comes first: while the running image is unconfirmed
	 * the secondary slot is the rollback target and must not be erased,
	 * whatever the candidate's version is.
	 */
	if (!ctx->running_confirmed) {
		return FW_UPLOAD_REJECT_TRIAL_PENDING;
	}

	int cmp = fw_version_cmp(candidate, &ctx->running);

	if (cmp < 0) {
		return FW_UPLOAD_REJECT_DOWNGRADE;
	}
	if (cmp == 0 && !ctx->allow_same_version) {
		return FW_UPLOAD_REJECT_DOWNGRADE;
	}

	return FW_UPLOAD_ACCEPT;
}

const char *fw_upload_verdict_str(enum fw_upload_verdict v)
{
	switch (v) {
	case FW_UPLOAD_ACCEPT:
		return "accept";
	case FW_UPLOAD_REJECT_DOWNGRADE:
		return "reject: downgrade";
	case FW_UPLOAD_REJECT_TRIAL_PENDING:
		return "reject: running image not confirmed";
	case FW_UPLOAD_REJECT_BAD_HEADER:
		return "reject: not an MCUboot image";
	default:
		return "reject: ?";
	}
}

enum fw_accept_decision fw_policy_acceptance(const struct fw_accept_params *p,
					     const struct fw_accept_inputs *in)
{
	if (in->image_confirmed) {
		return FW_ACCEPT_NOTHING;
	}

	if (!in->revert_possible) {
		/* Nothing to fall back to (first installation over USB, or an
		 * erased trailer): a reboot would only restart the same image.
		 * Confirm once the device is demonstrably working, otherwise
		 * leave it unconfirmed; never reboot for it.
		 */
		if (in->selftest_passed && !in->selftest_failed && in->ble_ready &&
		    in->uptime_s >= p->min_uptime_s) {
			return FW_ACCEPT_CONFIRM;
		}
		return FW_ACCEPT_WAIT;
	}

	/* Definitive failures: do not wait for the deadline. */
	if (in->selftest_failed || in->abnormal_reset) {
		return FW_ACCEPT_REVERT;
	}

	if (in->uptime_s >= p->deadline_s) {
		return FW_ACCEPT_REVERT;
	}

	if (in->selftest_passed && in->ble_ready &&
	    (in->ble_connected_once || !p->require_connection) &&
	    in->uptime_s >= p->min_uptime_s) {
		return FW_ACCEPT_CONFIRM;
	}

	return FW_ACCEPT_WAIT;
}

uint32_t fw_policy_revert_cause(const struct fw_accept_params *p,
				const struct fw_accept_inputs *in)
{
	if (in->selftest_failed) {
		return FW_REVERT_CAUSE_SELFTEST;
	}
	if (in->abnormal_reset) {
		return FW_REVERT_CAUSE_ABNORMAL_RESET;
	}
	if (in->uptime_s >= p->deadline_s) {
		return FW_REVERT_CAUSE_DEADLINE;
	}
	return 0;
}

const char *fw_accept_decision_str(enum fw_accept_decision d)
{
	switch (d) {
	case FW_ACCEPT_NOTHING:
		return "confirmed";
	case FW_ACCEPT_WAIT:
		return "on trial";
	case FW_ACCEPT_CONFIRM:
		return "confirm";
	case FW_ACCEPT_REVERT:
		return "revert";
	default:
		return "?";
	}
}

struct fw_reset_class fw_policy_classify_reset(uint32_t hw_flags,
					       enum fw_breadcrumb crumb)
{
	struct fw_reset_class c = { .kind = FW_RESET_UNKNOWN, .abnormal = false };

	/* Breadcrumbs written on the way down are the most specific evidence
	 * and do not depend on the reset reason register surviving the stock
	 * boot chain.
	 */
	switch (crumb) {
	case FW_CRUMB_WDT_PRETIMEOUT:
		c.kind = FW_RESET_WATCHDOG;
		c.abnormal = true;
		return c;
	case FW_CRUMB_FATAL_ERROR:
		c.kind = FW_RESET_FATAL_ERROR;
		c.abnormal = true;
		return c;
	case FW_CRUMB_SELFTEST_FAIL:
		c.kind = FW_RESET_SELFTEST;
		c.abnormal = true;
		return c;
	default:
		break;
	}

	if (hw_flags & FW_RST_FLAG_WATCHDOG) {
		c.kind = FW_RESET_WATCHDOG;
		c.abnormal = true;
	} else if (hw_flags & FW_RST_FLAG_LOCKUP) {
		c.kind = FW_RESET_LOCKUP;
		c.abnormal = true;
	} else if (hw_flags & FW_RST_FLAG_SOFTWARE) {
		c.kind = (crumb != FW_CRUMB_NONE) ? FW_RESET_SW_REQUESTED
						  : FW_RESET_SW_UNATTRIBUTED;
	} else if (hw_flags & FW_RST_FLAG_POR) {
		c.kind = FW_RESET_POWER_ON;
	} else if (hw_flags & FW_RST_FLAG_PIN) {
		c.kind = FW_RESET_PIN;
	} else if (hw_flags & FW_RST_FLAG_DEBUG) {
		c.kind = FW_RESET_DEBUG;
	} else if (hw_flags & FW_RST_FLAG_LPWAKE) {
		c.kind = FW_RESET_LOW_POWER_WAKE;
	} else if (crumb != FW_CRUMB_NONE) {
		/* Reason register cleared by the stock loader, but we know why. */
		c.kind = FW_RESET_SW_REQUESTED;
	}

	return c;
}

const char *fw_reset_kind_str(enum fw_reset_kind k)
{
	switch (k) {
	case FW_RESET_UNKNOWN:
		return "unknown";
	case FW_RESET_POWER_ON:
		return "power-on";
	case FW_RESET_PIN:
		return "pin";
	case FW_RESET_DEBUG:
		return "debugger";
	case FW_RESET_LOW_POWER_WAKE:
		return "low-power wake";
	case FW_RESET_SW_REQUESTED:
		return "software (requested)";
	case FW_RESET_SW_UNATTRIBUTED:
		return "software (unattributed)";
	case FW_RESET_FATAL_ERROR:
		return "fatal error";
	case FW_RESET_WATCHDOG:
		return "watchdog";
	case FW_RESET_LOCKUP:
		return "cpu lockup";
	case FW_RESET_SELFTEST:
		return "self-test failure";
	default:
		return "?";
	}
}

bool fw_policy_restart_limit(bool record_valid, uint32_t record_image,
			     uint32_t running_image, bool abnormal,
			     uint32_t limit, uint32_t *consecutive)
{
	if (!record_valid || record_image != running_image) {
		/* Fresh record, or a different firmware image: counters belong
		 * to the image that produced the resets, so start over.
		 */
		*consecutive = 0;
	}

	if (abnormal) {
		if (*consecutive < UINT32_MAX) {
			(*consecutive)++;
		}
	}
	/* A normal reset neither increments nor clears the count: only a
	 * healthy running period clears it (see sys_health_note_healthy()).
	 */

	return (limit != 0) && (*consecutive >= limit);
}
