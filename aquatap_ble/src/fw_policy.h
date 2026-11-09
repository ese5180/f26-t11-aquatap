/*
 * AquaTap firmware update and health policy.
 *
 * Pure decision logic with no kernel or driver dependencies, so every rule
 * in here is exercised by the host unit tests in tests/fw_policy before it
 * runs on the wearable. The Zephyr glue (sys_health.c, fw_update.c) only
 * gathers inputs and acts on the decisions returned here.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AQUATAP_FW_POLICY_H_
#define AQUATAP_FW_POLICY_H_

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* MCUboot image header magic (bootutil/image.h IMAGE_MAGIC). */
#define FW_IMAGE_MAGIC 0x96f3b83dU

/* Version as carried in the MCUboot image header. */
struct fw_version {
	uint8_t major;
	uint8_t minor;
	uint16_t revision;
	uint32_t build;
};

/*
 * Compares major.minor.revision. The build number is ignored, mirroring
 * MCUboot's default (CONFIG_BOOT_VERSION_CMP_USE_BUILD_NUMBER=n), so the
 * application and the bootloader always agree on what a downgrade is.
 * Returns <0 if a is older than b, 0 if equal, >0 if newer.
 */
int fw_version_cmp(const struct fw_version *a, const struct fw_version *b);

/* Packs major.minor.revision into one word (build ignored) for records. */
uint32_t fw_version_pack(const struct fw_version *v);

/* ---------------------------------------------------------------------- */
/* Upload admission (SEC-02 at the application layer)                     */
/* ---------------------------------------------------------------------- */

enum fw_upload_verdict {
	FW_UPLOAD_ACCEPT = 0,
	/* Candidate is older than the running image. */
	FW_UPLOAD_REJECT_DOWNGRADE,
	/* Running image is still on trial: the secondary slot holds the only
	 * copy of the previous firmware, which MCUboot needs for a revert.
	 */
	FW_UPLOAD_REJECT_TRIAL_PENDING,
	/* Not an MCUboot image (magic mismatch). */
	FW_UPLOAD_REJECT_BAD_HEADER,
};

struct fw_upload_ctx {
	struct fw_version running;
	bool running_confirmed;
	/* Allow re-installing the exact running version (bench workflow).
	 * MCUboot itself accepts equal versions, so this is the only place
	 * where equal versions could be refused.
	 */
	bool allow_same_version;
};

enum fw_upload_verdict fw_policy_upload_check(const struct fw_upload_ctx *ctx,
					      uint32_t hdr_magic,
					      const struct fw_version *candidate);

const char *fw_upload_verdict_str(enum fw_upload_verdict v);

/* ---------------------------------------------------------------------- */
/* Trial-image acceptance (confirm or revert)                             */
/* ---------------------------------------------------------------------- */

struct fw_accept_params {
	/* Minimum healthy uptime before the image may confirm itself. */
	uint32_t min_uptime_s;
	/* Hard deadline: an unconfirmed image that has not met the
	 * acceptance criteria by then reboots so that MCUboot reverts it.
	 */
	uint32_t deadline_s;
	/* Require at least one BLE connection (proves radio and SMP path). */
	bool require_connection;
};

struct fw_accept_inputs {
	bool image_confirmed;	/* boot_is_img_confirmed() */
	/* MCUboot would revert on the next reset (mcuboot_swap_type() ==
	 * BOOT_SWAP_TYPE_REVERT): the image arrived by a swap and the previous
	 * firmware waits in the secondary slot. A freshly programmed image has
	 * nothing to revert to, so it is only ever confirmed, never rebooted.
	 */
	bool revert_possible;
	bool selftest_passed;	/* start-up self-tests all passed */
	bool selftest_failed;	/* a start-up self-test failed */
	bool ble_ready;		/* advertising has been started */
	bool ble_connected_once; /* a central connected during this boot */
	bool abnormal_reset;	/* this boot follows a watchdog/fault reset */
	uint32_t uptime_s;
};

enum fw_accept_decision {
	/* Image is already confirmed: nothing to do. */
	FW_ACCEPT_NOTHING = 0,
	/* Keep running the trial and evaluate again later. */
	FW_ACCEPT_WAIT,
	/* Criteria met: mark the running image confirmed. */
	FW_ACCEPT_CONFIRM,
	/* Criteria cannot be met: reboot now so MCUboot reverts. */
	FW_ACCEPT_REVERT,
};

/* Why fw_policy_acceptance() returned FW_ACCEPT_REVERT (breadcrumb detail). */
#define FW_REVERT_CAUSE_SELFTEST	1U
#define FW_REVERT_CAUSE_ABNORMAL_RESET	2U
#define FW_REVERT_CAUSE_DEADLINE	3U

uint32_t fw_policy_revert_cause(const struct fw_accept_params *p,
				const struct fw_accept_inputs *in);

enum fw_accept_decision fw_policy_acceptance(const struct fw_accept_params *p,
					     const struct fw_accept_inputs *in);

const char *fw_accept_decision_str(enum fw_accept_decision d);

/* ---------------------------------------------------------------------- */
/* Reset classification and restart limit                                 */
/* ---------------------------------------------------------------------- */

/* Hardware reset reason flags, abstracted from hwinfo so tests stay portable. */
#define FW_RST_FLAG_PIN		(1U << 0)
#define FW_RST_FLAG_SOFTWARE	(1U << 1)
#define FW_RST_FLAG_WATCHDOG	(1U << 2)
#define FW_RST_FLAG_LOCKUP	(1U << 3)
#define FW_RST_FLAG_POR		(1U << 4) /* power-on or brown-out */
#define FW_RST_FLAG_DEBUG	(1U << 5)
#define FW_RST_FLAG_LPWAKE	(1U << 6)

/* Breadcrumb left in retained RAM immediately before a deliberate reset. */
enum fw_breadcrumb {
	FW_CRUMB_NONE = 0,
	FW_CRUMB_SMP_RESET,	/* reset requested by the phone over SMP */
	FW_CRUMB_ACCEPT_REVERT,	/* trial image gave up: detail = decision cause */
	FW_CRUMB_SELF_REBOOT,	/* other deliberate reboot by the firmware */
	FW_CRUMB_FATAL_ERROR,	/* k_sys_fatal_error_handler: detail = reason */
	FW_CRUMB_WDT_PRETIMEOUT, /* watchdog about to fire: detail = starved mask */
	FW_CRUMB_SELFTEST_FAIL,	/* start-up self-test failed: detail = mask */
};

enum fw_reset_kind {
	FW_RESET_UNKNOWN = 0,	/* no reason flag and no breadcrumb */
	FW_RESET_POWER_ON,
	FW_RESET_PIN,
	FW_RESET_DEBUG,
	FW_RESET_LOW_POWER_WAKE,
	FW_RESET_SW_REQUESTED,	/* deliberate reset with a breadcrumb */
	FW_RESET_SW_UNATTRIBUTED, /* soft reset without breadcrumb (loader, debugger) */
	FW_RESET_FATAL_ERROR,	/* CPU fault / kernel panic (breadcrumb) */
	FW_RESET_WATCHDOG,
	FW_RESET_LOCKUP,
	FW_RESET_SELFTEST,	/* previous boot aborted on a self-test failure */
};

struct fw_reset_class {
	enum fw_reset_kind kind;
	bool abnormal;
};

struct fw_reset_class fw_policy_classify_reset(uint32_t hw_flags,
					       enum fw_breadcrumb crumb);

const char *fw_reset_kind_str(enum fw_reset_kind k);

/*
 * Restart limit (consecutive abnormal resets of the same firmware image
 * without a healthy period in between).
 *
 * record_valid:   retained record survived the reset and passed its CRC
 * record_image:   packed version of the image that owns the counters
 * running_image:  packed version of the image booting now
 * consecutive:    in/out counter
 * Returns true when the caller must start in safe mode.
 */
bool fw_policy_restart_limit(bool record_valid, uint32_t record_image,
			     uint32_t running_image, bool abnormal,
			     uint32_t limit, uint32_t *consecutive);

#ifdef __cplusplus
}
#endif

#endif /* AQUATAP_FW_POLICY_H_ */
