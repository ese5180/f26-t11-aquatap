/*
 * AquaTap firmware update supervision (see fw_update.h).
 *
 * Division of labour:
 *   MCUboot      signature check, swap, revert of an unconfirmed image on
 *                reset, bootloader-side downgrade prevention
 *                (CONFIG_MCUBOOT_DOWNGRADE_PREVENTION).
 *   img_mgmt     SMP image upload / test / confirm / erase commands.
 *   this file    decides when a trial image has earned its confirmation
 *                (or must be reverted) and rejects uploads early: downgrades
 *                (SEC-02, with a clear error for the phone instead of a
 *                silent erase at the next reboot) and uploads that would
 *                overwrite the rollback image while a trial is pending.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include "fw_update.h"

#include <string.h>

#include <zephyr/dfu/mcuboot.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/mgmt/mcumgr/mgmt/callbacks.h>
#include <zephyr/mgmt/mcumgr/mgmt/mgmt_defines.h>
#include <zephyr/mgmt/mcumgr/grp/img_mgmt/img_mgmt.h>
#include <zephyr/mgmt/mcumgr/grp/img_mgmt/img_mgmt_callbacks.h>
#include <zephyr/mgmt/mcumgr/grp/os_mgmt/os_mgmt_callbacks.h>
#include <zephyr/storage/flash_map.h>

#include <bootutil/image.h>

#include "ble_peripheral.h"
#include "sys_health.h"

LOG_MODULE_REGISTER(fw_update, CONFIG_AQUATAP_LOG_LEVEL);

static struct fw_update_state state;
static struct k_work_delayable accept_work;
static bool trial_announced;

static const struct fw_accept_params accept_params = {
	.min_uptime_s = CONFIG_AQUATAP_ACCEPT_MIN_UPTIME_S,
	.deadline_s = CONFIG_AQUATAP_ACCEPT_DEADLINE_S,
	.require_connection = IS_ENABLED(CONFIG_AQUATAP_ACCEPT_REQUIRE_BLE_CONNECTION),
};

static void sem_ver_to_fw(const struct mcuboot_img_sem_ver *s, struct fw_version *v)
{
	v->major = s->major;
	v->minor = s->minor;
	v->revision = s->revision;
	v->build = s->build_num;
}

int fw_update_read_running_version(struct fw_version *v)
{
	struct mcuboot_img_header hdr;
	int rc;

	rc = boot_read_bank_header(PARTITION_ID(slot0_partition), &hdr, sizeof(hdr));
	if (rc != 0) {
		return rc;
	}
	if (hdr.mcuboot_version != 1) {
		return -ENOTSUP;
	}
	sem_ver_to_fw(&hdr.h.v1.sem_ver, v);
	return 0;
}

/* ------------------------------------------------------------------------ */
/* MCUmgr hooks                                                              */
/* ------------------------------------------------------------------------ */

static enum mgmt_cb_return upload_chunk_check(struct img_mgmt_upload_check *chk, int32_t *rc,
					      uint16_t *group)
{
	struct image_header hdr;
	struct fw_version candidate;
	enum fw_upload_verdict verdict;

	if (chk == NULL || chk->req == NULL) {
		return MGMT_CB_OK;
	}

	/* Only the first chunk carries the header; later chunks were admitted. */
	if (chk->req->off != 0) {
		return MGMT_CB_OK;
	}
	if (chk->req->img_data.len < sizeof(hdr)) {
		/* img_mgmt_upload_inspect() rejects this before we are called. */
		return MGMT_CB_OK;
	}

	memcpy(&hdr, chk->req->img_data.value, sizeof(hdr));
	candidate.major = hdr.ih_ver.iv_major;
	candidate.minor = hdr.ih_ver.iv_minor;
	candidate.revision = hdr.ih_ver.iv_revision;
	candidate.build = hdr.ih_ver.iv_build_num;

	const struct fw_upload_ctx ctx = {
		.running = state.running,
		.running_confirmed = boot_is_img_confirmed(),
		.allow_same_version = IS_ENABLED(CONFIG_AQUATAP_DFU_ALLOW_SAME_VERSION),
	};

	verdict = fw_policy_upload_check(&ctx, hdr.ih_magic, &candidate);

	LOG_INF("upload %u.%u.%u+%u (%u bytes) while running %u.%u.%u+%u%s: %s",
		candidate.major, candidate.minor, candidate.revision, candidate.build,
		(unsigned int)chk->req->size, state.running.major, state.running.minor,
		state.running.revision, state.running.build,
		ctx.running_confirmed ? "" : " (unconfirmed)", fw_upload_verdict_str(verdict));

	switch (verdict) {
	case FW_UPLOAD_ACCEPT:
		return MGMT_CB_OK;
	case FW_UPLOAD_REJECT_DOWNGRADE:
		*group = MGMT_GROUP_ID_IMAGE;
		*rc = IMG_MGMT_ERR_CURRENT_VERSION_IS_NEWER;
		break;
	case FW_UPLOAD_REJECT_BAD_HEADER:
		*group = MGMT_GROUP_ID_IMAGE;
		*rc = IMG_MGMT_ERR_INVALID_IMAGE_HEADER_MAGIC;
		break;
	case FW_UPLOAD_REJECT_TRIAL_PENDING:
	default:
		/* SMP-level "busy": confirm (or revert) the trial image first. */
		*rc = MGMT_ERR_EBUSY;
		state.uploads_rejected++;
		return MGMT_CB_ERROR_RC;
	}

	state.uploads_rejected++;
	return MGMT_CB_ERROR_ERR;
}

static enum mgmt_cb_return img_mgmt_hook(uint32_t event, enum mgmt_cb_return prev_status,
					 int32_t *rc, uint16_t *group, bool *abort_more,
					 void *data, size_t data_size)
{
	ARG_UNUSED(prev_status);
	ARG_UNUSED(abort_more);

	switch (event) {
	case MGMT_EVT_OP_IMG_MGMT_DFU_CHUNK:
		if (data_size != sizeof(struct img_mgmt_upload_check)) {
			return MGMT_CB_OK;
		}
		return upload_chunk_check(data, rc, group);
	case MGMT_EVT_OP_IMG_MGMT_DFU_STARTED:
		state.upload_in_progress = true;
		LOG_INF("upload started");
		break;
	case MGMT_EVT_OP_IMG_MGMT_DFU_STOPPED:
		if (state.upload_in_progress) {
			LOG_WRN("upload stopped before completion");
		}
		state.upload_in_progress = false;
		break;
	case MGMT_EVT_OP_IMG_MGMT_DFU_PENDING:
		state.upload_in_progress = false;
		LOG_INF("upload complete: image staged in slot 1, MCUboot validates it at the "
			"next reset");
		break;
	case MGMT_EVT_OP_IMG_MGMT_DFU_CONFIRMED:
		LOG_INF("image confirmed by the client");
		break;
	default:
		break;
	}
	return MGMT_CB_OK;
}

static enum mgmt_cb_return os_mgmt_hook(uint32_t event, enum mgmt_cb_return prev_status,
					int32_t *rc, uint16_t *group, bool *abort_more,
					void *data, size_t data_size)
{
	ARG_UNUSED(prev_status);
	ARG_UNUSED(rc);
	ARG_UNUSED(group);
	ARG_UNUSED(abort_more);
	ARG_UNUSED(data);
	ARG_UNUSED(data_size);

	if (event == MGMT_EVT_OP_OS_MGMT_RESET) {
		/* The reset that follows is deliberate: tell the next boot. */
		LOG_INF("reset requested over SMP (pending swap type %d)", mcuboot_swap_type());
		sys_health_note_crumb(FW_CRUMB_SMP_RESET, 0);
	}
	return MGMT_CB_OK;
}

static struct mgmt_callback img_mgmt_cb = {
	.callback = img_mgmt_hook,
	.event_id = MGMT_EVT_OP_IMG_MGMT_ALL,
};

static struct mgmt_callback os_mgmt_cb = {
	.callback = os_mgmt_hook,
	.event_id = MGMT_EVT_OP_OS_MGMT_RESET,
};

/* ------------------------------------------------------------------------ */
/* Trial acceptance                                                          */
/* ------------------------------------------------------------------------ */

static void accept_fn(struct k_work *work)
{
	ARG_UNUSED(work);

	const struct sys_health_status *h = sys_health_status();
	const struct fw_accept_inputs in = {
		.image_confirmed = boot_is_img_confirmed(),
		.revert_possible = (state.swap_type_at_boot == BOOT_SWAP_TYPE_REVERT),
		.selftest_passed = h->selftest_done && h->selftest_failed == 0,
		.selftest_failed = h->selftest_done && h->selftest_failed != 0,
		.ble_ready = ble_peripheral_is_ready(),
		.ble_connected_once = ble_peripheral_connected_once(),
		.abnormal_reset = h->reset.abnormal,
		.uptime_s = (uint32_t)(k_uptime_get() / 1000),
	};
	enum fw_accept_decision d = fw_policy_acceptance(&accept_params, &in);

	state.last_decision = d;

	switch (d) {
	case FW_ACCEPT_NOTHING:
		if (trial_announced) {
			LOG_INF("running image is confirmed");
		}
		return;
	case FW_ACCEPT_CONFIRM: {
		static uint32_t confirm_failures;
		int rc = boot_write_img_confirmed();

		if (rc != 0) {
			/* Keep trying (the deadline still reverts a trial image);
			 * log the first failure and then one per minute.
			 */
			if ((confirm_failures++ % 60U) == 0U) {
				LOG_ERR("boot_write_img_confirmed: %d (retrying)", rc);
			}
			break;
		}
		state.confirmed_by_us = true;
		LOG_INF("acceptance criteria met after %u s: image %u.%u.%u confirmed",
			in.uptime_s, state.running.major, state.running.minor,
			state.running.revision);
		break;
	}
	case FW_ACCEPT_REVERT: {
		uint32_t cause = fw_policy_revert_cause(&accept_params, &in);

		LOG_ERR("trial image %u.%u.%u rejected (cause %u): resetting so MCUboot reverts",
			state.running.major, state.running.minor, state.running.revision, cause);
		sys_health_reboot(FW_CRUMB_ACCEPT_REVERT, cause);
		CODE_UNREACHABLE;
	}
	case FW_ACCEPT_WAIT:
	default:
		if (!trial_announced) {
			trial_announced = true;
			if (in.revert_possible) {
				LOG_WRN("image %u.%u.%u on trial: confirm after self-test pass, "
					"BLE %s and %u s uptime; revert at %u s",
					state.running.major, state.running.minor,
					state.running.revision,
					accept_params.require_connection ? "connection"
									 : "advertising",
					accept_params.min_uptime_s, accept_params.deadline_s);
			} else {
				LOG_INF("image %u.%u.%u unconfirmed with no rollback image: "
					"confirming after self-test pass and %u s uptime",
					state.running.major, state.running.minor,
					state.running.revision, accept_params.min_uptime_s);
			}
		}
		break;
	}

	k_work_reschedule(&accept_work, K_MSEC(CONFIG_AQUATAP_ACCEPT_PERIOD_MS));
}

/* ------------------------------------------------------------------------ */
/* Init                                                                      */
/* ------------------------------------------------------------------------ */

int fw_update_init(void)
{
	int rc;

	rc = fw_update_read_running_version(&state.running);
	state.version_known = (rc == 0);
	if (rc != 0) {
		LOG_ERR("cannot read the running image header: %d", rc);
	}

	state.confirmed_at_boot = boot_is_img_confirmed();
	state.swap_type_at_boot = mcuboot_swap_type();

	LOG_INF("image %u.%u.%u+%u, %s, next-reset swap type %d%s",
		state.running.major, state.running.minor, state.running.revision,
		state.running.build, state.confirmed_at_boot ? "confirmed" : "NOT confirmed",
		state.swap_type_at_boot,
		(state.swap_type_at_boot == BOOT_SWAP_TYPE_REVERT) ? " (trial boot)" : "");

	mgmt_callback_register(&img_mgmt_cb);
	mgmt_callback_register(&os_mgmt_cb);

	k_work_init_delayable(&accept_work, accept_fn);
	return rc;
}

void fw_update_start(void)
{
	k_work_reschedule(&accept_work, K_MSEC(CONFIG_AQUATAP_ACCEPT_PERIOD_MS));
}

const struct fw_update_state *fw_update_get_state(void)
{
	return &state;
}
