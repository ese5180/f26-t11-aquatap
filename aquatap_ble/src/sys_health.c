/*
 * AquaTap system health (see sys_health.h).
 *
 * Retained record
 * ---------------
 * A small CRC-protected record plus a reset breadcrumb live in the top 1 KiB
 * of SRAM, which dts/retained_ram.dtsi removes from the Zephyr image of both
 * the application and MCUboot. SRAM keeps its content through watchdog,
 * lockup and soft resets, so the record lets a boot know how the previous
 * one ended and how many abnormal resets this firmware image has produced
 * in a row. A power cycle invalidates the record (CRC), which is the
 * intended operator-level "clear".
 *
 * Watchdog
 * --------
 * One hardware channel (nRF WDT RR0, CONFIG_AQUATAP_WDT_TIMEOUT_MS). It is
 * fed by the supervisor work item only when every registered checkpoint
 * (main loop, BLE liveness) was reached within its interval, so a stalled
 * thread or a hung controller ends in a watchdog reset even while the rest
 * of the system is alive. The WDT TIMEOUT interrupt (two 32 kHz cycles
 * before the reset) writes a breadcrumb naming the overdue checkpoints.
 *
 * The nRF52 WDT keeps running through a soft reset, so after a reboot
 * MCUboot feeds it during swaps (CONFIG_BOOT_WATCHDOG_FEED) and the next
 * application instance inherits the running configuration. Keep the single
 * channel and the timeout stable across firmware versions.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include "sys_health.h"
#include "imu_demo.h"
#include "swim_imu.h"
#include "swim.h"

#include <stddef.h>
#include <string.h>

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/hwinfo.h>
#include <zephyr/drivers/watchdog.h>
#include <zephyr/fatal.h>
#include <zephyr/init.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/logging/log_ctrl.h>
#include <zephyr/settings/settings.h>
#include <zephyr/storage/flash_map.h>
#include <zephyr/sys/barrier.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/reboot.h>

#if defined(CONFIG_SOC_FAMILY_NORDIC_NRF)
#include <hal/nrf_wdt.h>
#endif

#if defined(CONFIG_MEMFAULT)
#include <memfault/core/reboot_tracking.h>
#endif

LOG_MODULE_REGISTER(sys_health, CONFIG_AQUATAP_LOG_LEVEL);

/* ------------------------------------------------------------------------ */
/* Retained RAM record                                                       */
/* ------------------------------------------------------------------------ */

#define RET_NODE DT_NODELABEL(aquatap_retained)
#define RET_BASE DT_REG_ADDR(RET_NODE)
#define RET_SIZE DT_REG_SIZE(RET_NODE)

#define RET_MAGIC	0x41515448U /* "AQTH" */
#define RET_LAYOUT	1U

struct retained_health {
	uint32_t magic;
	uint32_t layout;
	uint32_t image;			/* fw_version_pack() of the counters' owner */
	uint32_t boot_count;
	uint32_t consecutive_abnormal;
	uint32_t last_reset_kind;
	uint32_t crc;			/* crc32_ieee over the fields above */
};

/* Written on the way down, possibly from an interrupt or fault handler:
 * no CRC, just inverse copies (cheap to write, cheap to check).
 */
struct retained_crumb {
	uint32_t reason;
	uint32_t reason_inv;
	uint32_t detail;
	uint32_t detail_inv;
};

struct retained_area {
	struct retained_health health;
	struct retained_crumb crumb;
};

BUILD_ASSERT(sizeof(struct retained_area) <= RET_SIZE,
	     "retained record does not fit the reserved RAM region");

static struct retained_area *const retained = (struct retained_area *)RET_BASE;

static struct sys_health_status status;

static uint32_t health_crc(const struct retained_health *h)
{
	return crc32_ieee((const uint8_t *)h, offsetof(struct retained_health, crc));
}

static bool health_record_valid(void)
{
	struct retained_health h;

	memcpy(&h, &retained->health, sizeof(h));
	return h.magic == RET_MAGIC && h.layout == RET_LAYOUT && h.crc == health_crc(&h);
}

static void health_record_write(uint32_t image, uint32_t boot_count,
				uint32_t consecutive_abnormal, uint32_t last_kind)
{
	struct retained_health h = {
		.magic = RET_MAGIC,
		.layout = RET_LAYOUT,
		.image = image,
		.boot_count = boot_count,
		.consecutive_abnormal = consecutive_abnormal,
		.last_reset_kind = last_kind,
	};

	h.crc = health_crc(&h);

	unsigned int key = irq_lock();

	memcpy(&retained->health, &h, sizeof(h));
	irq_unlock(key);
	barrier_dsync_fence_full();
}

/* Interrupt and fault safe: four plain word writes. */
static void crumb_write(enum fw_breadcrumb why, uint32_t detail)
{
	retained->crumb.reason = (uint32_t)why;
	retained->crumb.reason_inv = ~(uint32_t)why;
	retained->crumb.detail = detail;
	retained->crumb.detail_inv = ~detail;
	barrier_dsync_fence_full();
}

static enum fw_breadcrumb crumb_take(uint32_t *detail)
{
	struct retained_crumb c;

	memcpy(&c, &retained->crumb, sizeof(c));
	crumb_write(FW_CRUMB_NONE, 0);

	if (c.reason != ~c.reason_inv || c.detail != ~c.detail_inv) {
		*detail = 0;
		return FW_CRUMB_NONE;
	}

	*detail = c.detail;
	return (enum fw_breadcrumb)c.reason;
}

/* ------------------------------------------------------------------------ */
/* Reset cause                                                               */
/* ------------------------------------------------------------------------ */

/* The reset reason register is read as early as possible (PRE_KERNEL_1) so
 * that other users (Memfault's reboot tracking clears it at system init with
 * CONFIG_MEMFAULT_CLEAR_RESET_REG) cannot hide it from the classification.
 */
static uint32_t early_hw_reset_cause;
static bool early_hw_reset_cause_valid;

static int capture_reset_cause(void)
{
	early_hw_reset_cause_valid = (hwinfo_get_reset_cause(&early_hw_reset_cause) == 0);
	return 0;
}
SYS_INIT(capture_reset_cause, PRE_KERNEL_1, 0);

static uint32_t reset_cause_read(void)
{
	uint32_t hw = 0;
	uint32_t flags = 0;

	if (early_hw_reset_cause_valid) {
		hw = early_hw_reset_cause;
	} else if (hwinfo_get_reset_cause(&hw) != 0) {
		return 0;
	}
	/* Clear the sticky reason bits so the next boot sees only its own. */
	(void)hwinfo_clear_reset_cause();

	status.reset_hw_flags = hw;

	if (hw & RESET_PIN) {
		flags |= FW_RST_FLAG_PIN;
	}
	if (hw & RESET_SOFTWARE) {
		flags |= FW_RST_FLAG_SOFTWARE;
	}
	if (hw & RESET_WATCHDOG) {
		flags |= FW_RST_FLAG_WATCHDOG;
	}
	if (hw & RESET_CPU_LOCKUP) {
		flags |= FW_RST_FLAG_LOCKUP;
	}
	if (hw & (RESET_POR | RESET_BROWNOUT)) {
		flags |= FW_RST_FLAG_POR;
	}
	if (hw & RESET_DEBUG) {
		flags |= FW_RST_FLAG_DEBUG;
	}
	if (hw & RESET_LOW_POWER_WAKE) {
		flags |= FW_RST_FLAG_LPWAKE;
	}
	return flags;
}

/* ------------------------------------------------------------------------ */
/* Watchdog and supervision                                                  */
/* ------------------------------------------------------------------------ */

static const struct device *const wdt = DEVICE_DT_GET(DT_ALIAS(watchdog0));
static int wdt_channel = -1;

static int64_t cp_last_seen[SYS_CP_COUNT];
static const uint32_t cp_interval_ms[SYS_CP_COUNT] = {
	[SYS_CP_MAIN] = CONFIG_AQUATAP_CP_MAIN_INTERVAL_MS,
	[SYS_CP_BLE] = CONFIG_AQUATAP_CP_BLE_INTERVAL_MS,
#if defined(CONFIG_AQUATAP_IMU_DEMO)
	[SYS_CP_IMU] = 5U * CONFIG_AQUATAP_IMU_PERIOD_MS + 1000U,
#elif defined(CONFIG_AQUATAP_SWIM_IMU)
	[SYS_CP_IMU] = 5U * CONFIG_AQUATAP_SWIM_IMU_PERIOD_MS + 1000U,
#endif
#if defined(CONFIG_AQUATAP_SWIM)
	[SYS_CP_SWIM] = 10U * CONFIG_AQUATAP_SWIM_TICK_MS + 1000U,
#endif
};
static const char *const cp_name[SYS_CP_COUNT] = {
	[SYS_CP_MAIN] = "main",
	[SYS_CP_BLE] = "ble",
	[SYS_CP_IMU] = "imu",
	[SYS_CP_SWIM] = "swim",
};
static uint32_t cp_required_mask;
static struct k_work_delayable supervisor_work;

static void wdt_pretimeout(const struct device *dev, int channel_id)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(channel_id);

	/* Overdue checkpoints as last seen by the supervisor; bit 31 marks a
	 * supervisor that itself stopped running (nothing recorded as overdue
	 * yet the hardware channel starved).
	 */
	uint32_t detail = status.starved_mask ? status.starved_mask : BIT(31);

	crumb_write(FW_CRUMB_WDT_PRETIMEOUT, detail);
}

static void wdt_start(void)
{
	bool inherited = false;
	int rc;

	status.wdt_timeout_ms = CONFIG_AQUATAP_WDT_TIMEOUT_MS;

	if (!device_is_ready(wdt)) {
		LOG_ERR("watchdog device not ready");
		return;
	}

#if defined(CONFIG_SOC_FAMILY_NORDIC_NRF)
	/* After a soft reset the WDT is already running with the previous
	 * boot's configuration; its registers are locked until the next
	 * hardware reset. The driver still lets us feed it.
	 */
	if (nrf_wdt_started_check(NRF_WDT)) {
		uint64_t crv = nrf_wdt_reload_value_get(NRF_WDT);

		inherited = true;
		status.wdt_timeout_ms = (uint32_t)((crv * 1000U) / 32768U);
	}
#endif

	const struct wdt_timeout_cfg cfg = {
		.window = { .min = 0U, .max = CONFIG_AQUATAP_WDT_TIMEOUT_MS },
		.callback = wdt_pretimeout,
		.flags = WDT_FLAG_RESET_SOC,
	};

	rc = wdt_install_timeout(wdt, &cfg);
	if (rc < 0) {
		LOG_ERR("wdt_install_timeout: %d", rc);
		return;
	}
	wdt_channel = rc;

	/* Keep running while the CPU sleeps; pause only under a debugger. */
	rc = wdt_setup(wdt, WDT_OPT_PAUSE_HALTED_BY_DBG);
	if (rc != 0) {
		LOG_ERR("wdt_setup: %d", rc);
		wdt_channel = -1;
		return;
	}

	status.wdt_inherited = inherited;
#if defined(CONFIG_SOC_FAMILY_NORDIC_NRF)
	status.wdt_running = nrf_wdt_started_check(NRF_WDT);
#else
	status.wdt_running = true;
#endif

	if (inherited && status.wdt_timeout_ms != CONFIG_AQUATAP_WDT_TIMEOUT_MS) {
		LOG_WRN("watchdog inherited from previous boot: %u ms (configured %u ms)",
			status.wdt_timeout_ms, CONFIG_AQUATAP_WDT_TIMEOUT_MS);
	}
}

static void wdt_feed_now(void)
{
	if (wdt_channel >= 0) {
		(void)wdt_feed(wdt, wdt_channel);
	}
}

void sys_health_checkpoint(enum sys_checkpoint cp)
{
	if ((unsigned int)cp < SYS_CP_COUNT) {
		cp_last_seen[cp] = k_uptime_get();
	}
}

static uint32_t checkpoints_overdue(int64_t now)
{
	uint32_t mask = 0;

	for (int i = 0; i < SYS_CP_COUNT; i++) {
		if (!(cp_required_mask & BIT(i))) {
			continue;
		}
		if ((now - cp_last_seen[i]) > (int64_t)cp_interval_ms[i]) {
			mask |= BIT(i);
		}
	}
	return mask;
}

static void supervisor_fn(struct k_work *work)
{
	ARG_UNUSED(work);

	int64_t now = k_uptime_get();
	uint32_t overdue = checkpoints_overdue(now);

	if (overdue == 0) {
		wdt_feed_now();
	} else if (overdue != status.starved_mask) {
		for (int i = 0; i < SYS_CP_COUNT; i++) {
			if (overdue & BIT(i)) {
				LOG_ERR("checkpoint '%s' overdue (%lld ms): watchdog not fed",
					cp_name[i], (long long)(now - cp_last_seen[i]));
			}
		}
	}
	status.starved_mask = overdue;

	/* A long healthy run clears the restart history. */
	if (!status.healthy_noted && overdue == 0 && status.selftest_done &&
	    status.selftest_failed == 0 &&
	    now >= (int64_t)CONFIG_AQUATAP_HEALTHY_UPTIME_S * 1000) {
		status.healthy_noted = true;
		status.consecutive_abnormal = 0;
		health_record_write(retained->health.image, status.boot_count, 0,
				    (uint32_t)status.reset.kind);
		LOG_INF("healthy for %u s: restart counter cleared",
			CONFIG_AQUATAP_HEALTHY_UPTIME_S);
	}

	k_work_reschedule(&supervisor_work, K_MSEC(CONFIG_AQUATAP_SUPERVISOR_PERIOD_MS));
}

void sys_health_supervisor_start(void)
{
	int64_t now = k_uptime_get();

	/* Every checkpoint starts "fresh" so that the first intervals count
	 * from here rather than from boot.
	 */
	for (int i = 0; i < SYS_CP_COUNT; i++) {
		cp_last_seen[i] = now;
	}

	cp_required_mask = BIT(SYS_CP_MAIN);
	if (!status.safe_mode) {
		cp_required_mask |= BIT(SYS_CP_BLE);
		if (IS_ENABLED(CONFIG_AQUATAP_IMU_DEMO)) {
			cp_required_mask |= BIT(SYS_CP_IMU);
		}
		if (IS_ENABLED(CONFIG_AQUATAP_SWIM_IMU) && swim_imu_ready()) {
			cp_required_mask |= BIT(SYS_CP_IMU);
		}
		if (IS_ENABLED(CONFIG_AQUATAP_SWIM)) {
			cp_required_mask |= BIT(SYS_CP_SWIM);
		}
	}

	k_work_init_delayable(&supervisor_work, supervisor_fn);
	k_work_reschedule(&supervisor_work, K_MSEC(CONFIG_AQUATAP_SUPERVISOR_PERIOD_MS));
}

/* ------------------------------------------------------------------------ */
/* Start-up                                                                  */
/* ------------------------------------------------------------------------ */

void sys_health_init(uint32_t running_image)
{
	uint32_t rst_flags;
	uint32_t detail = 0;
	enum fw_breadcrumb crumb;
	bool valid;
	uint32_t consecutive = 0;
	uint32_t boot_count = 0;

	rst_flags = reset_cause_read();
	crumb = crumb_take(&detail);
	status.crumb = crumb;
	status.crumb_detail = detail;
	status.reset = fw_policy_classify_reset(rst_flags, crumb);

#if defined(CONFIG_MEMFAULT)
	/* Memfault's fault handler saves a coredump and resets without passing
	 * through our breadcrumb for MEMFAULT_ASSERT() (the fleet CRASH command);
	 * its own reboot tracking knows that the reset was unexpected.
	 */
	{
		bool unexpected = false;
		sMfltRebootReason mflt = { 0 };

		if (!status.reset.abnormal &&
		    memfault_reboot_tracking_get_unexpected_reboot_occurred(&unexpected) == 0 &&
		    unexpected) {
			(void)memfault_reboot_tracking_get_reboot_reason(&mflt);
			status.reset.kind = FW_RESET_FATAL_ERROR;
			status.reset.abnormal = true;
			status.crumb_detail = (uint32_t)mflt.prior_stored_reason;
			LOG_WRN("Memfault reports an unexpected reboot (reason 0x%04x)",
				(unsigned int)mflt.prior_stored_reason);
		}
	}
#endif

	valid = health_record_valid();
	status.record_was_valid = valid;
	if (valid) {
		consecutive = retained->health.consecutive_abnormal;
		boot_count = retained->health.boot_count;
	}

	status.safe_mode = fw_policy_restart_limit(valid, valid ? retained->health.image : 0,
						   running_image, status.reset.abnormal,
						   CONFIG_AQUATAP_RESTART_LIMIT, &consecutive);
	if (!valid || retained->health.image != running_image) {
		boot_count = 0;
	}
	boot_count++;

	status.boot_count = boot_count;
	status.consecutive_abnormal = consecutive;
	health_record_write(running_image, boot_count, consecutive, (uint32_t)status.reset.kind);

	/* Start supervision as early as possible; feed once now so that the
	 * remaining initialisation has a full period.
	 */
	wdt_start();
	wdt_feed_now();

	LOG_INF("reset: %s%s (hwinfo 0x%08x, breadcrumb %u/0x%08x), boot #%u of image 0x%08x, "
		"abnormal in a row: %u%s",
		fw_reset_kind_str(status.reset.kind), status.reset.abnormal ? " [ABNORMAL]" : "",
		status.reset_hw_flags, (unsigned int)crumb, detail, boot_count, running_image,
		consecutive, status.safe_mode ? " -> SAFE MODE" : "");
}

static const struct gpio_dt_spec alert_out = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);

uint32_t sys_health_selftest(void)
{
	uint32_t failed = 0;
	if (IS_ENABLED(CONFIG_AQUATAP_IMU_DEMO) && !status.safe_mode && !imu_demo_ready()) {
		failed |= SYS_ST_IMU;
	}
	if (IS_ENABLED(CONFIG_AQUATAP_SWIM_IMU) && !status.safe_mode && !swim_imu_ready()) {
		failed |= SYS_ST_IMU;
	}
	if (IS_ENABLED(CONFIG_AQUATAP_SWIM) && !status.safe_mode && !swim_ready()) {
		failed |= SYS_ST_SWIM;
	}

	/* Watchdog running (register read-back, not just the driver's state). */
	if (!status.wdt_running) {
		failed |= SYS_ST_WDT;
	}

	/* Retained RAM usable: the record we just wrote must read back. */
	if (!health_record_valid()) {
		failed |= SYS_ST_RETAINED;
	}

	/* Alert output. */
	if (!gpio_is_ready_dt(&alert_out)) {
		failed |= SYS_ST_ALERT_OUT;
	}

#if defined(CONFIG_SETTINGS)
	if (settings_subsys_init() != 0) {
		failed |= SYS_ST_SETTINGS;
	}
#endif

#if PARTITION_EXISTS(slot0_partition)
	{
		const struct flash_area *fa;
		uint8_t probe[16];

		/* Primary slot (internal flash). */
		if (flash_area_open(PARTITION_ID(slot0_partition), &fa) != 0) {
			failed |= SYS_ST_FLASH_INT;
		} else {
			if (!device_is_ready(fa->fa_dev) ||
			    flash_area_read(fa, 0, probe, sizeof(probe)) != 0) {
				failed |= SYS_ST_FLASH_INT;
			}
			flash_area_close(fa);
		}

		/* Secondary slot and scratch (external QSPI): without them no
		 * update can be staged or swapped.
		 */
		if (flash_area_open(PARTITION_ID(slot1_partition), &fa) != 0) {
			failed |= SYS_ST_FLASH_EXT;
		} else {
			if (!device_is_ready(fa->fa_dev) ||
			    flash_area_read(fa, 0, probe, sizeof(probe)) != 0) {
				failed |= SYS_ST_FLASH_EXT;
			}
			flash_area_close(fa);
		}
		if (flash_area_open(PARTITION_ID(scratch_partition), &fa) != 0) {
			failed |= SYS_ST_FLASH_EXT;
		} else {
			if (flash_area_read(fa, 0, probe, sizeof(probe)) != 0) {
				failed |= SYS_ST_FLASH_EXT;
			}
			flash_area_close(fa);
		}
	}
#endif

#if defined(CONFIG_AQUATAP_FOTA)
	/* The running image must carry a readable MCUboot header. */
	if (retained->health.image == 0) {
		failed |= SYS_ST_IMAGE_HDR;
	}
#endif

	status.selftest_failed = failed;
	status.selftest_done = true;

	if (failed) {
		LOG_ERR("self-test FAILED: %s", sys_health_selftest_str(failed));
	} else {
		LOG_INF("self-test passed (wdt %u ms%s)", status.wdt_timeout_ms,
			status.wdt_inherited ? ", inherited" : "");
	}
	return failed;
}

const char *sys_health_selftest_str(uint32_t mask)
{
	static char buf[96];
	static const struct {
		uint32_t bit;
		const char *name;
	} names[] = {
		{ SYS_ST_WDT, "watchdog" },
		{ SYS_ST_FLASH_INT, "int-flash" },
		{ SYS_ST_FLASH_EXT, "ext-flash" },
		{ SYS_ST_IMAGE_HDR, "image-header" },
		{ SYS_ST_RETAINED, "retained-ram" },
		{ SYS_ST_ALERT_OUT, "alert-output" },
		{ SYS_ST_SETTINGS, "settings" },
		{ SYS_ST_IMU, "imu" },
		{ SYS_ST_SWIM, "swim" },
	};
	size_t pos = 0;

	buf[0] = '\0';
	if (mask == 0) {
		return "none";
	}
	for (size_t i = 0; i < ARRAY_SIZE(names); i++) {
		if (mask & names[i].bit) {
			int n = snprintk(&buf[pos], sizeof(buf) - pos, "%s%s", pos ? "," : "",
					 names[i].name);

			if (n < 0 || (size_t)n >= sizeof(buf) - pos) {
				break;
			}
			pos += (size_t)n;
		}
	}
	return buf;
}

const struct sys_health_status *sys_health_status(void)
{
	return &status;
}

bool sys_health_safe_mode(void)
{
	return status.safe_mode;
}

void sys_health_note_crumb(enum fw_breadcrumb why, uint32_t detail)
{
	crumb_write(why, detail);
}

FUNC_NORETURN void sys_health_reboot(enum fw_breadcrumb why, uint32_t detail)
{
	LOG_WRN("rebooting (reason %u, detail 0x%08x)", (unsigned int)why, detail);
	crumb_write(why, detail);
	LOG_PANIC();
	sys_reboot(SYS_REBOOT_COLD);
	CODE_UNREACHABLE;
}

/* ------------------------------------------------------------------------ */
/* Fatal errors                                                              */
/* ------------------------------------------------------------------------ */

/* Overrides the weak kernel default (which halts the CPU and would only be
 * recovered by the watchdog): record the cause and reset at once. An
 * unconfirmed trial image is reverted by MCUboot on this reset.
 */
void k_sys_fatal_error_handler(unsigned int reason, const struct arch_esf *esf)
{
	ARG_UNUSED(esf);

	crumb_write(FW_CRUMB_FATAL_ERROR, reason);
	LOG_PANIC();
	LOG_ERR("fatal error %u: resetting", reason);
	sys_reboot(SYS_REBOOT_COLD);
	CODE_UNREACHABLE;
}
