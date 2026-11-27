#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/bluetooth/gatt.h>
#include <hal/nrf_power.h>
#include <memfault/metrics/metrics.h>
#include <memfault/panics/assert.h>
#include <memfault/panics/coredump.h>
#include <memfault/core/reboot_tracking.h>
#include "fleet.h"
#include "sys_health.h"

/* SEC-03: REBOOT/CRASH need an authenticated link in passkey builds
 * (build.ps1 -Passkey), an encrypted one otherwise.
 */
#if CONFIG_AQUATAP_PAIRING_PASSKEY > 0
#define FLEET_PERM (BT_GATT_PERM_READ_AUTHEN | BT_GATT_PERM_WRITE_AUTHEN)
#else
#define FLEET_PERM (BT_GATT_PERM_READ_ENCRYPT | BT_GATT_PERM_WRITE_ENCRYPT)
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
		/* Preserve the first failure until the collector has drained it. */
		size_t stored_size;
		if (memfault_coredump_has_valid_coredump(&stored_size)) {
			return BT_GATT_ERR(BT_ATT_ERR_INSUFFICIENT_RESOURCES);
		}
		cmd = CRASH;
	} else {
		return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
	}
	if (!atomic_cas(&pending_command, NONE, cmd)) {
		return BT_GATT_ERR(BT_ATT_ERR_INSUFFICIENT_RESOURCES);
	}
	return len;
}

static ssize_t fleet_read(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			 void *buf, uint16_t len, uint16_t offset)
{
	size_t stored_size = 0;
	bool saved = memfault_coredump_has_valid_coredump(&stored_size);
	char status[80];
	const char *storage = IS_ENABLED(CONFIG_MEMFAULT_NCS_INTERNAL_FLASH_BACKED_COREDUMP)
		? "flash" : "ram";
	int size = snprintk(status, sizeof(status),
		"storage=%s coredump_pending=%u bytes=%u", storage, (unsigned int)saved,
		saved ? (unsigned int)stored_size : 0);
	return bt_gatt_attr_read(conn, attr, buf, len, offset, status, size);
}

BT_GATT_SERVICE_DEFINE(fleet_service,
	BT_GATT_PRIMARY_SERVICE(BT_UUID_DECLARE_128(
		BT_UUID_128_ENCODE(0x12345678, 0x1234, 0x5678, 0x1234, 0x56789abcdf10))),
	BT_GATT_CHARACTERISTIC(BT_UUID_DECLARE_128(
		BT_UUID_128_ENCODE(0x12345678, 0x1234, 0x5678, 0x1234, 0x56789abcdf11)),
		BT_GATT_CHRC_READ | BT_GATT_CHRC_WRITE, FLEET_PERM,
		fleet_read, fleet_write, NULL)
);

void fleet_poll(void)
{
	fleet_swim_collect_metrics();
	/* Power status: USB VBUS detected by the nRF52840 (battery SoC is not
	 * measured on this prototype).
	 */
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
		/* Breadcrumb so the next boot classifies this as a requested reset. */
		sys_health_reboot(FW_CRUMB_SELF_REBOOT, 0x464c4554 /* "FLET" */);
		break;
	case CRASH:
		/* Checkoff-only assertion, never triggered automatically after reboot. */
		MEMFAULT_ASSERT(0);
		break;
	default:
		break;
	}
}
