#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/reboot.h>
#include <zephyr/bluetooth/gatt.h>
#include <hal/nrf_power.h>
#include <memfault/metrics/metrics.h>
#include <memfault/panics/assert.h>
#include <memfault/core/reboot_tracking.h>
#include "fleet.h"

#if defined(CONFIG_MEMFAULT_NCS_INTERNAL_FLASH_BACKED_COREDUMP)
/* Refuse layouts that could overwrite firmware, UF2, or external OTA storage. */
#define DUMP_NODE DT_CHOSEN(nordic_memfault_coredump_partition)
#define SETTINGS_NODE DT_CHOSEN(zephyr_settings_partition)
BUILD_ASSERT(DT_SAME_NODE(DT_GPARENT(DUMP_NODE), DT_NODELABEL(flash0)));
BUILD_ASSERT(DT_REG_ADDR(DUMP_NODE) == 0xec000);
BUILD_ASSERT(DT_REG_SIZE(DUMP_NODE) == 0x8000);
BUILD_ASSERT(DT_REG_ADDR(DT_NODELABEL(slot0_partition)) +
	     DT_REG_SIZE(DT_NODELABEL(slot0_partition)) == DT_REG_ADDR(DUMP_NODE));
BUILD_ASSERT(DT_REG_ADDR(DUMP_NODE) + DT_REG_SIZE(DUMP_NODE) ==
	     DT_REG_ADDR(DT_NODELABEL(uf2_partition)));
BUILD_ASSERT(DT_SAME_NODE(DT_GPARENT(SETTINGS_NODE), DT_NODELABEL(p25q16h)));
BUILD_ASSERT(DT_REG_ADDR(SETTINGS_NODE) == 0xb6000);
BUILD_ASSERT(DT_REG_SIZE(SETTINGS_NODE) == 0x8000);
BUILD_ASSERT(DT_REG_ADDR(DT_NODELABEL(slot1_partition)) +
	     DT_REG_SIZE(DT_NODELABEL(slot1_partition)) ==
	     DT_REG_ADDR(DT_NODELABEL(scratch_partition)));
BUILD_ASSERT(DT_REG_ADDR(DT_NODELABEL(scratch_partition)) +
	     DT_REG_SIZE(DT_NODELABEL(scratch_partition)) == DT_REG_ADDR(SETTINGS_NODE));
#endif

enum fleet_command { NONE, METRICS, REBOOT, CRASH };
static atomic_t pending_command;
static atomic_t alert_active;
static atomic_t alert_count;

void fleet_alert_changed(bool enabled)
{
	atomic_val_t previous = atomic_set(&alert_active, enabled);
	if (enabled && !previous) {
		atomic_inc(&alert_count);
	}
}

/* Queue commands so reboot/crash never runs inside the BLE receive callback. */
static ssize_t fleet_write(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			   const void *buf, uint16_t len, uint16_t offset, uint8_t flags)
{
	ARG_UNUSED(conn);
	ARG_UNUSED(attr);
	if (offset || (flags & BT_GATT_WRITE_FLAG_PREPARE)) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}
	enum fleet_command cmd;
	if (len == 7 && !memcmp(buf, "METRICS", 7)) {
		cmd = METRICS;
	} else if (len == 6 && !memcmp(buf, "REBOOT", 6)) {
		cmd = REBOOT;
	} else if (len == 5 && !memcmp(buf, "CRASH", 5)) {
		cmd = CRASH;
	} else {
		return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
	}
	if (!atomic_cas(&pending_command, NONE, cmd)) {
		return BT_GATT_ERR(BT_ATT_ERR_INSUFFICIENT_RESOURCES);
	}
	return len;
}

BT_GATT_SERVICE_DEFINE(fleet_service,
	BT_GATT_PRIMARY_SERVICE(BT_UUID_DECLARE_128(
		BT_UUID_128_ENCODE(0x12345678, 0x1234, 0x5678, 0x1234, 0x56789abcdf10))),
	BT_GATT_CHARACTERISTIC(BT_UUID_DECLARE_128(
		BT_UUID_128_ENCODE(0x12345678, 0x1234, 0x5678, 0x1234, 0x56789abcdf11)),
		BT_GATT_CHRC_WRITE, BT_GATT_PERM_WRITE_ENCRYPT, NULL, fleet_write, NULL)
);

void fleet_poll(void)
{
	MEMFAULT_METRIC_SET_UNSIGNED(usb_power_present,
		nrf_power_usbregstatus_vbusdet_get(NRF_POWER) ? 1 : 0);
	MEMFAULT_METRIC_SET_UNSIGNED(alert_active, atomic_get(&alert_active));
	MEMFAULT_METRIC_SET_UNSIGNED(alert_count_since_boot, atomic_get(&alert_count));
	MEMFAULT_METRIC_SET_UNSIGNED(uptime_seconds, k_uptime_get() / 1000);

	switch (atomic_set(&pending_command, NONE)) {
	case METRICS:
		memfault_metrics_heartbeat_debug_trigger();
		break;
	case REBOOT:
		MEMFAULT_REBOOT_MARK_RESET_IMMINENT(kMfltRebootReason_UserReset);
		sys_reboot(SYS_REBOOT_COLD);
		break;
	case CRASH:
		/* Checkoff-only assertion, never triggered automatically after reboot. */
		MEMFAULT_ASSERT(0);
		break;
	default:
		break;
	}
}
