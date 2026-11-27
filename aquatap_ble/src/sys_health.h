/*
 * AquaTap system health: reset-cause classification, retained restart
 * counter, hardware watchdog with program-flow supervision, start-up
 * self-tests and the safe-mode decision.
 *
 * Modelled on the Class B measures of the Vero BMS firmware (reset-cause
 * record in retained RAM, restart limit, watchdog fed only when every
 * supervised checkpoint was reached, breadcrumbs before deliberate resets),
 * scaled to a BLE wearable.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AQUATAP_SYS_HEALTH_H_
#define AQUATAP_SYS_HEALTH_H_

#include <stdbool.h>
#include <stdint.h>

#include <zephyr/toolchain.h>

#include "fw_policy.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Supervised program-flow checkpoints. Each one must be reported within its
 * configured interval or the watchdog stops being fed.
 */
enum sys_checkpoint {
	SYS_CP_MAIN = 0,	/* main thread loop pass */
	SYS_CP_BLE,		/* BLE controller answered a liveness probe */
	SYS_CP_IMU,		/* optional IMU worker completed a healthy sample */
	SYS_CP_SWIM,		/* optional swim worker completed a tick */
	SYS_CP_COUNT,
};

/* Start-up self-test failure bits (0 means every test passed). */
#define SYS_ST_WDT	BIT(0)	/* watchdog not running after setup */
#define SYS_ST_FLASH_INT BIT(1)	/* internal flash / primary slot unreachable */
#define SYS_ST_FLASH_EXT BIT(2)	/* external QSPI (slot 1, scratch) unreachable */
#define SYS_ST_IMAGE_HDR BIT(3)	/* running image header unreadable */
#define SYS_ST_RETAINED	BIT(4)	/* retained RAM read-back failed */
#define SYS_ST_ALERT_OUT BIT(5)	/* alert output (LED / haptic) GPIO not ready */
#define SYS_ST_SETTINGS	BIT(6)	/* settings subsystem failed to initialise */
#define SYS_ST_IMU	BIT(7)	/* enabled IMU profile could not initialize */
#define SYS_ST_SWIM	BIT(8)	/* swim profile: sonar UART or haptic driver missing */

struct sys_health_status {
	/* This boot */
	struct fw_reset_class reset;
	uint32_t reset_hw_flags;	/* raw hwinfo flags */
	enum fw_breadcrumb crumb;	/* breadcrumb left by the previous boot */
	uint32_t crumb_detail;
	/* Retained record */
	bool record_was_valid;
	uint32_t boot_count;
	uint32_t consecutive_abnormal;
	bool safe_mode;
	/* Self-tests */
	bool selftest_done;
	uint32_t selftest_failed;	/* SYS_ST_* mask */
	/* Watchdog */
	bool wdt_running;
	uint32_t wdt_timeout_ms;	/* effective hardware timeout */
	bool wdt_inherited;		/* configured by a previous boot (soft reset) */
	/* Supervision */
	uint32_t starved_mask;		/* checkpoints currently overdue */
	bool healthy_noted;		/* restart counter cleared this boot */
};

/*
 * First call in main(): reads and clears the reset cause and breadcrumb,
 * validates the retained record, applies the restart limit and starts the
 * hardware watchdog. running_image is fw_version_pack() of the running
 * firmware (0 when unknown).
 */
void sys_health_init(uint32_t running_image);

/* Runs the bounded start-up self-tests; returns the SYS_ST_* failure mask. */
uint32_t sys_health_selftest(void);

/* Starts the periodic supervisor that feeds the watchdog. */
void sys_health_supervisor_start(void);

/* Report that a supervised checkpoint was reached. ISR safe. */
void sys_health_checkpoint(enum sys_checkpoint cp);

const struct sys_health_status *sys_health_status(void);
bool sys_health_safe_mode(void);

/* Leave a breadcrumb for the next boot without resetting (used when another
 * component performs the reset, e.g. the SMP "reset" command).
 */
void sys_health_note_crumb(enum fw_breadcrumb why, uint32_t detail);

/* Leave a breadcrumb and reset the SoC. */
FUNC_NORETURN void sys_health_reboot(enum fw_breadcrumb why, uint32_t detail);

/* Text helper for the self-test mask (static buffer). */
const char *sys_health_selftest_str(uint32_t mask);

#ifdef __cplusplus
}
#endif

#endif /* AQUATAP_SYS_HEALTH_H_ */
