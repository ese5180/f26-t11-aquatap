/*
 * AquaTap BLE peripheral (see ble_peripheral.h).
 *
 * Based on Zephyr's Bluetooth Peripheral sample (Copyright (c) 2015-2016
 * Intel Corporation). The onboard red LED stands in for the haptic motor:
 * Immediate Alert Service writes drive it.
 *
 * Robustness notes:
 *  - BT_LE_ADV_OPT_CONN advertising stops on connection and does not resume
 *    by itself: advertising is restarted from the recycled() callback and,
 *    as a backstop, from the periodic pass.
 *  - Pairing defaults to LE Secure Connections "Just Works" (no local I/O);
 *    the SMP (firmware update) and alert characteristics require an
 *    encrypted link (fota/app.conf). With CONFIG_AQUATAP_PAIRING_PASSKEY
 *    the device presents a fixed passkey instead and the link becomes
 *    authenticated.
 *  - ble_peripheral_probe() asks the controller for its address over HCI;
 *    the system health supervisor uses it as the BLE liveness checkpoint.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ble_peripheral.h"

#include <errno.h>
#include <stddef.h>
#include <string.h>

#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/hci.h>
#include <zephyr/bluetooth/hci_types.h>
#include <zephyr/bluetooth/services/bas.h>
#include <zephyr/bluetooth/services/cts.h>
#include <zephyr/bluetooth/services/hrs.h>
#include <zephyr/bluetooth/services/ias.h>
#include <zephyr/bluetooth/uuid.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/net_buf.h>
#include <zephyr/settings/settings.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/printk.h>
#include <zephyr/types.h>

#if defined(CONFIG_BT_MDS)
#include <bluetooth/services/mds.h>
#endif

#if __has_include(<zephyr/app_version.h>)
#include <zephyr/app_version.h>
#endif

#include "fleet.h"
#include "fw_update.h"

LOG_MODULE_REGISTER(ble, CONFIG_AQUATAP_LOG_LEVEL);

/* Scan response payload: 31 bytes minus the 2-byte AD header. */
#define ADV_NAME_MAX 29

static char adv_name[ADV_NAME_MAX + 1];
static struct bt_data sd[1];

static bool safe_mode;
static atomic_t adv_ready;	/* advertising started at least once */
static atomic_t advertising;	/* advertising believed active now */
static atomic_t connected_now;
static atomic_t connected_once;
static atomic_t idle_requested;
static atomic_t idle_applied;
static bool advertising_slow; /* Owned by advertise_work only. */

/* ------------------------------------------------------------------------ */
/* Alert output                                                              */
/* ------------------------------------------------------------------------ */

/* Onboard LED stands in for the pending haptic motor during the BLE demo. */
static const struct gpio_dt_spec alert_led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);

static void set_alert_led(bool enabled)
{
	int err = gpio_pin_set_dt(&alert_led, enabled);

	if (err) {
		LOG_ERR("alert LED update failed: %d", err);
	} else {
		fleet_alert_changed(enabled);
	}
}

/* ------------------------------------------------------------------------ */
/* Vendor service (from the sample)                                          */
/* ------------------------------------------------------------------------ */

#define BT_UUID_CUSTOM_SERVICE_VAL \
	BT_UUID_128_ENCODE(0x12345678, 0x1234, 0x5678, 0x1234, 0x56789abcdef0)

static const struct bt_uuid_128 vnd_uuid = BT_UUID_INIT_128(BT_UUID_CUSTOM_SERVICE_VAL);

static const struct bt_uuid_128 vnd_enc_uuid = BT_UUID_INIT_128(
	BT_UUID_128_ENCODE(0x12345678, 0x1234, 0x5678, 0x1234, 0x56789abcdef1));

static const struct bt_uuid_128 vnd_auth_uuid = BT_UUID_INIT_128(
	BT_UUID_128_ENCODE(0x12345678, 0x1234, 0x5678, 0x1234, 0x56789abcdef2));

#define VND_MAX_LEN 20
#define BT_HR_HEARTRATE_DEFAULT_MIN 90U
#define BT_HR_HEARTRATE_DEFAULT_MAX 160U

static uint8_t vnd_value[VND_MAX_LEN + 1] = { 'V', 'e', 'n', 'd', 'o', 'r' };
static uint8_t vnd_auth_value[VND_MAX_LEN + 1] = { 'V', 'e', 'n', 'd', 'o', 'r' };
static uint8_t vnd_wwr_value[VND_MAX_LEN + 1] = { 'V', 'e', 'n', 'd', 'o', 'r' };

static ssize_t read_vnd(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
			uint16_t len, uint16_t offset)
{
	const char *value = attr->user_data;

	return bt_gatt_attr_read(conn, attr, buf, len, offset, value, strlen(value));
}

static ssize_t write_vnd(struct bt_conn *conn, const struct bt_gatt_attr *attr, const void *buf,
			 uint16_t len, uint16_t offset, uint8_t flags)
{
	uint8_t *value = attr->user_data;

	if (offset + len > VND_MAX_LEN) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}

	memcpy(value + offset, buf, len);
	value[offset + len] = 0;

	return len;
}

static uint8_t simulate_vnd;
static uint8_t indicating;
static struct bt_gatt_indicate_params ind_params;

static void vnd_ccc_cfg_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	simulate_vnd = (value == BT_GATT_CCC_INDICATE) ? 1 : 0;
}

static void indicate_cb(struct bt_conn *conn, struct bt_gatt_indicate_params *params,
			uint8_t err)
{
	LOG_DBG("indication %s", err != 0U ? "fail" : "success");
}

static void indicate_destroy(struct bt_gatt_indicate_params *params)
{
	indicating = 0U;
}

#define VND_LONG_MAX_LEN 74
static uint8_t vnd_long_value[VND_LONG_MAX_LEN + 1] = {
	'V', 'e', 'n', 'd', 'o', 'r', ' ', 'd', 'a', 't', 'a', '1',
	'V', 'e', 'n', 'd', 'o', 'r', ' ', 'd', 'a', 't', 'a', '2',
	'V', 'e', 'n', 'd', 'o', 'r', ' ', 'd', 'a', 't', 'a', '3',
	'V', 'e', 'n', 'd', 'o', 'r', ' ', 'd', 'a', 't', 'a', '4',
	'V', 'e', 'n', 'd', 'o', 'r', ' ', 'd', 'a', 't', 'a', '5',
	'V', 'e', 'n', 'd', 'o', 'r', ' ', 'd', 'a', 't', 'a', '6',
	'.', ' ' };

static ssize_t write_long_vnd(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			      const void *buf, uint16_t len, uint16_t offset, uint8_t flags)
{
	uint8_t *value = attr->user_data;

	if (flags & BT_GATT_WRITE_FLAG_PREPARE) {
		return 0;
	}

	if (offset + len > VND_LONG_MAX_LEN) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}

	memcpy(value + offset, buf, len);
	value[offset + len] = 0;

	return len;
}

static const struct bt_uuid_128 vnd_long_uuid = BT_UUID_INIT_128(
	BT_UUID_128_ENCODE(0x12345678, 0x1234, 0x5678, 0x1234, 0x56789abcdef3));

static struct bt_gatt_cep vnd_long_cep = {
	.properties = BT_GATT_CEP_RELIABLE_WRITE,
};

static const struct bt_uuid_128 vnd_write_cmd_uuid = BT_UUID_INIT_128(
	BT_UUID_128_ENCODE(0x12345678, 0x1234, 0x5678, 0x1234, 0x56789abcdef4));

static ssize_t write_without_rsp_vnd(struct bt_conn *conn, const struct bt_gatt_attr *attr,
				     const void *buf, uint16_t len, uint16_t offset,
				     uint8_t flags)
{
	uint8_t *value = attr->user_data;

	if (!(flags & BT_GATT_WRITE_FLAG_CMD)) {
		/* Write Request received. Reject it since this Characteristic
		 * only accepts Write Without Response.
		 */
		return BT_GATT_ERR(BT_ATT_ERR_WRITE_REQ_REJECTED);
	}

	if (offset + len > VND_MAX_LEN) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}

	memcpy(value + offset, buf, len);
	value[offset + len] = 0;

	return len;
}

/* Vendor Primary Service Declaration */
BT_GATT_SERVICE_DEFINE(vnd_svc,
	BT_GATT_PRIMARY_SERVICE(&vnd_uuid),
	BT_GATT_CHARACTERISTIC(&vnd_enc_uuid.uuid,
			       BT_GATT_CHRC_READ | BT_GATT_CHRC_WRITE |
			       BT_GATT_CHRC_INDICATE,
			       BT_GATT_PERM_READ_ENCRYPT |
			       BT_GATT_PERM_WRITE_ENCRYPT,
			       read_vnd, write_vnd, vnd_value),
	BT_GATT_CCC(vnd_ccc_cfg_changed,
		    BT_GATT_PERM_READ | BT_GATT_PERM_WRITE_ENCRYPT),
	BT_GATT_CHARACTERISTIC(&vnd_auth_uuid.uuid,
			       BT_GATT_CHRC_READ | BT_GATT_CHRC_WRITE,
			       BT_GATT_PERM_READ_AUTHEN |
			       BT_GATT_PERM_WRITE_AUTHEN,
			       read_vnd, write_vnd, vnd_auth_value),
	BT_GATT_CHARACTERISTIC(&vnd_long_uuid.uuid, BT_GATT_CHRC_READ |
			       BT_GATT_CHRC_WRITE | BT_GATT_CHRC_EXT_PROP,
			       BT_GATT_PERM_READ | BT_GATT_PERM_WRITE |
			       BT_GATT_PERM_PREPARE_WRITE,
			       read_vnd, write_long_vnd, &vnd_long_value),
	BT_GATT_CEP(&vnd_long_cep),
	BT_GATT_CHARACTERISTIC(&vnd_write_cmd_uuid.uuid,
			       BT_GATT_CHRC_WRITE_WITHOUT_RESP,
			       BT_GATT_PERM_WRITE, NULL,
			       write_without_rsp_vnd, &vnd_wwr_value),
);

#if defined(CONFIG_BT_MDS)
/* Cloud metadata is available only over an encrypted BLE connection. */
static bool mds_access_enable(struct bt_conn *conn)
{
	return bt_conn_get_security(conn) >= BT_SECURITY_L2;
}

static const struct bt_mds_cb mds_cb = {
	.access_enable = mds_access_enable,
};
#endif

/* ------------------------------------------------------------------------ */
/* Advertising                                                               */
/* ------------------------------------------------------------------------ */

static const struct bt_data ad[] = {
	BT_DATA_BYTES(BT_DATA_FLAGS, (BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR)),
	BT_DATA_BYTES(BT_DATA_UUID16_ALL,
		      BT_UUID_16_ENCODE(BT_UUID_HRS_VAL),
		      BT_UUID_16_ENCODE(BT_UUID_BAS_VAL),
		      BT_UUID_16_ENCODE(BT_UUID_CTS_VAL)),
#if defined(CONFIG_BT_MDS)
	BT_DATA_BYTES(BT_DATA_UUID128_ALL, BT_UUID_MDS_VAL),
#else
	BT_DATA_BYTES(BT_DATA_UUID128_ALL, BT_UUID_CUSTOM_SERVICE_VAL),
#endif
};

static int start_adv(bool slow)
{
	int err;
	const struct bt_le_adv_param *parameters = BT_LE_ADV_CONN_FAST_1;
#if defined(CONFIG_AQUATAP_LOW_POWER)
	const struct bt_le_adv_param idle_parameters = {
		.options = BT_LE_ADV_OPT_CONN,
		.interval_min = CONFIG_AQUATAP_IDLE_ADV_INTERVAL_MS * 8U / 5U,
		.interval_max = CONFIG_AQUATAP_IDLE_ADV_INTERVAL_MS * 8U / 5U,
	};
	if (slow) {
		parameters = &idle_parameters;
	}
#endif

	sd[0].type = BT_DATA_NAME_COMPLETE;
	sd[0].data = (const uint8_t *)adv_name;
	sd[0].data_len = strlen(adv_name);

	err = bt_le_adv_start(parameters, ad, ARRAY_SIZE(ad), sd, ARRAY_SIZE(sd));
	if (err == -EALREADY) {
		/* Recover an out-of-date local flag without claiming the current
		 * advertiser already has the requested interval.
		 */
		err = bt_le_adv_stop();
		if (!err && !atomic_get(&connected_now)) {
			err = bt_le_adv_start(parameters, ad, ARRAY_SIZE(ad), sd, ARRAY_SIZE(sd));
		}
	}
	if (err) {
		atomic_clear(&advertising);
		atomic_clear(&idle_applied);
		if (err == -ENOMEM) {
			/* Connection object not released yet: recycled() will retry. */
			LOG_DBG("advertising deferred until the connection object is recycled");
		} else {
			LOG_ERR("advertising failed to start (err %d)", err);
		}
		return err;
	}

	/* A connection can arrive while the start command is completing. */
	atomic_set(&advertising, !atomic_get(&connected_now));
	atomic_set(&idle_applied, slow && !atomic_get(&connected_now));
	if (atomic_get(&connected_now)) {
		atomic_clear(&advertising);
		atomic_clear(&idle_applied);
	}
	atomic_set(&adv_ready, 1);
	advertising_slow = slow;
	LOG_INF("advertising as \"%s\" (%s)", adv_name, slow ? "idle" : "active");
	return 0;
}

/* All advertising start/stop commands run in one work item. Callbacks only
 * update atomics and schedule work; no mutex is held across an HCI command.
 */
static void advertise_worker(struct k_work *work)
{
	bool slow = atomic_get(&idle_requested) && !safe_mode;
	ARG_UNUSED(work);
	if (atomic_get(&connected_now) || !bt_is_ready()) {
		atomic_clear(&idle_applied);
		return;
	}
	if (atomic_get(&advertising)) {
		if (advertising_slow == slow) {
			return;
		}
		int err = bt_le_adv_stop();
		if (err) {
			atomic_clear(&idle_applied);
			LOG_ERR("advertising mode change failed: %d", err);
			return; /* Periodic pass retries; idle is not acknowledged. */
		}
		atomic_clear(&advertising);
		atomic_clear(&idle_applied);
	}
	if (!atomic_get(&connected_now)) {
		(void)start_adv(slow);
	}
}
K_WORK_DEFINE(advertise_work, advertise_worker);

void ble_peripheral_set_idle(bool idle)
{
	bool requested = IS_ENABLED(CONFIG_AQUATAP_LOW_POWER) && idle;
	if (atomic_set(&idle_requested, requested) != requested) {
		(void)k_work_submit(&advertise_work);
	}
}

bool ble_peripheral_idle_ready(void)
{
	return atomic_get(&idle_applied) && !atomic_get(&connected_now);
}

/* ------------------------------------------------------------------------ */
/* Connection and pairing callbacks                                          */
/* ------------------------------------------------------------------------ */

static void mtu_updated(struct bt_conn *conn, uint16_t tx, uint16_t rx)
{
	LOG_INF("ATT MTU updated: TX %u RX %u", tx, rx);
}

static struct bt_gatt_cb gatt_callbacks = {
	.att_mtu_updated = mtu_updated,
};

static void connected(struct bt_conn *conn, uint8_t err)
{
	if (err) {
		LOG_WRN("connection failed, err 0x%02x %s", err, bt_hci_err_to_str(err));
		return;
	}

	/* The controller stopped advertising when it accepted the connection. */
	atomic_set(&connected_now, 1);
	atomic_clear(&advertising);
	atomic_clear(&idle_applied);
	atomic_set(&connected_once, 1);
	LOG_INF("connected: %s", bt_conn_dst_str(conn));

#if defined(CONFIG_BT_MDS)
	int security_err = bt_conn_set_security(conn, BT_SECURITY_L2);

	if (security_err) {
		LOG_WRN("encryption request failed: %d", security_err);
	}
#endif
}

static void disconnected(struct bt_conn *conn, uint8_t reason)
{
	atomic_clear(&connected_now);
	atomic_clear(&idle_requested);
	set_alert_led(false);
	LOG_INF("disconnected, reason 0x%02x %s", reason, bt_hci_err_to_str(reason));
}

static void recycled(void)
{
	/* The connection object is free again: become connectable. */
	(void)k_work_submit(&advertise_work);
}

static void security_changed(struct bt_conn *conn, bt_security_t level, enum bt_security_err err)
{
	if (err) {
		LOG_WRN("security change failed: %s level %u err %d", bt_conn_dst_str(conn),
			level, err);
	} else {
		LOG_INF("security level %u: %s", level, bt_conn_dst_str(conn));
	}
}

BT_CONN_CB_DEFINE(conn_callbacks) = {
	.connected = connected,
	.disconnected = disconnected,
	.recycled = recycled,
	.security_changed = security_changed,
};

static void alert_stop(void)
{
	set_alert_led(false);
	LOG_INF("alert stopped");
}

static void alert_start(void)
{
	set_alert_led(true);
	LOG_INF("mild alert started");
}

static void alert_high_start(void)
{
	set_alert_led(true);
	LOG_INF("high alert started");
}

BT_IAS_CB_DEFINE(ias_callbacks) = {
	.no_alert = alert_stop,
	.mild_alert = alert_start,
	.high_alert = alert_high_start,
};

static void auth_cancel(struct bt_conn *conn)
{
	LOG_WRN("pairing cancelled: %s", bt_conn_dst_str(conn));
}

#if defined(CONFIG_BT_APP_PASSKEY) && (CONFIG_AQUATAP_PAIRING_PASSKEY > 0)
/* Fixed passkey: the device is "display only" (the code is on the unit's
 * label), the phone enters it, the resulting bond is authenticated.
 */
static void auth_passkey_display(struct bt_conn *conn, unsigned int passkey)
{
	LOG_INF("passkey for %s: %06u", bt_conn_dst_str(conn), passkey);
}

static uint32_t auth_app_passkey(struct bt_conn *conn)
{
	ARG_UNUSED(conn);
	return CONFIG_AQUATAP_PAIRING_PASSKEY;
}
#endif

static struct bt_conn_auth_cb auth_callbacks = {
#if defined(CONFIG_BT_APP_PASSKEY) && (CONFIG_AQUATAP_PAIRING_PASSKEY > 0)
	.passkey_display = auth_passkey_display,
	.app_passkey = auth_app_passkey,
#endif
	.passkey_entry = NULL,
	.cancel = auth_cancel,
};

static void pairing_complete(struct bt_conn *conn, bool bonded)
{
	LOG_INF("pairing complete: %s%s", bt_conn_dst_str(conn), bonded ? " (bonded)" : "");
}

static void pairing_failed(struct bt_conn *conn, enum bt_security_err reason)
{
	LOG_WRN("pairing failed: %s reason %d", bt_conn_dst_str(conn), reason);
}

static struct bt_conn_auth_info_cb auth_info_callbacks = {
	.pairing_complete = pairing_complete,
	.pairing_failed = pairing_failed,
};

/* ------------------------------------------------------------------------ */
/* Demo services (simulated values)                                          */
/* ------------------------------------------------------------------------ */

static void bas_notify(void)
{
	uint8_t battery_level = bt_bas_get_battery_level();

	battery_level--;

	if (!battery_level) {
		battery_level = 100U;
	}

	bt_bas_set_battery_level(battery_level);
}

static uint8_t bt_heartrate = BT_HR_HEARTRATE_DEFAULT_MIN;

static void hrs_notify(void)
{
	/* Heartrate measurements simulation */
	bt_heartrate++;
	if (bt_heartrate == BT_HR_HEARTRATE_DEFAULT_MAX) {
		bt_heartrate = BT_HR_HEARTRATE_DEFAULT_MIN;
	}

	bt_hrs_notify(bt_heartrate);
}

static struct bt_cts_local_time local_time = {
	.timezone_offset = BT_CTS_TIMEZONE_DEFAULT_VALUE,
	.dst_offset = BT_CTS_DST_OFFSET_UNKNOWN,
};
static bool cts_notification_enabled;
static int64_t unix_ms_ref;

static void cts_notification_changed_cb(bool enabled)
{
	cts_notification_enabled = enabled;
}

static int cts_time_write_cb(struct bt_cts_time_format *cts_time)
{
	int err;
	int64_t unix_ms;

	if (IS_ENABLED(CONFIG_BT_CTS_HELPER_API)) {
		err = bt_cts_time_to_unix_ms(cts_time, &unix_ms);
		if (err != 0) {
			return err;
		}
	} else {
		return -ENOTSUP;
	}

	/* recalculate reference value */
	unix_ms_ref = unix_ms - k_uptime_get();
	return 0;
}

static int cts_fill_current_cts_time_cb(struct bt_cts_time_format *cts_time)
{
	int64_t unix_ms = unix_ms_ref + k_uptime_get();

	if (IS_ENABLED(CONFIG_BT_CTS_HELPER_API)) {
		return bt_cts_time_from_unix_ms(cts_time, unix_ms);
	} else {
		return -ENOTSUP;
	}
}

static int cts_local_time_write_cb(const struct bt_cts_local_time *cts_local_time)
{
	memcpy(&local_time, cts_local_time, sizeof(local_time));
	return 0;
}

static int cts_fill_local_time_cb(struct bt_cts_local_time *cts_local_time)
{
	memcpy(cts_local_time, &local_time, sizeof(local_time));
	return 0;
}

static const struct bt_cts_cb cts_cb = {
	.notification_changed = cts_notification_changed_cb,
	.cts_time_write = cts_time_write_cb,
	.fill_current_cts_time = cts_fill_current_cts_time_cb,
	.cts_local_time_write = cts_local_time_write_cb,
	.fill_current_cts_local_time = cts_fill_local_time_cb,
};

static int bt_hrs_ctrl_point_write(uint8_t request)
{
	LOG_INF("HRS control point request: %d", request);
	if (request != BT_HRS_CONTROL_POINT_RESET_ENERGY_EXPANDED_REQ) {
		return -ENOTSUP;
	}

	bt_heartrate = BT_HR_HEARTRATE_DEFAULT_MIN;
	return 0;
}

static struct bt_hrs_cb hrs_cb = {
	.ctrl_point_write = bt_hrs_ctrl_point_write,
};

static struct bt_gatt_attr *vnd_ind_attr;

/* ------------------------------------------------------------------------ */
/* Public API                                                                */
/* ------------------------------------------------------------------------ */

int ble_peripheral_init(bool in_safe_mode)
{
	int err;

	safe_mode = in_safe_mode;

	if (!gpio_is_ready_dt(&alert_led)) {
		LOG_ERR("alert LED GPIO is not ready");
		return -ENODEV;
	}
	err = gpio_pin_configure_dt(&alert_led, GPIO_OUTPUT_INACTIVE);
	if (err) {
		LOG_ERR("alert LED initialisation failed: %d", err);
		return err;
	}

	/* Advertised name: "AquaTap-v<version>" so any scanner shows which
	 * firmware runs (the version signed into the running image header, or
	 * the build version when there is no bootloader), with a SAFE suffix
	 * in safe mode so the operator can see the degraded state.
	 */
	{
		struct fw_version v;

		if (fw_update_read_running_version(&v) == 0) {
			(void)snprintk(adv_name, sizeof(adv_name), "%s-v%u.%u.%u%s",
				       CONFIG_BT_DEVICE_NAME, v.major, v.minor, v.revision,
				       safe_mode ? "-SAFE" : "");
		} else {
#if defined(APP_VERSION_STRING)
			(void)snprintk(adv_name, sizeof(adv_name), "%s-v%s%s", CONFIG_BT_DEVICE_NAME,
				       APP_VERSION_STRING, safe_mode ? "-SAFE" : "");
#else
			(void)snprintk(adv_name, sizeof(adv_name), "%s%s", CONFIG_BT_DEVICE_NAME,
				       safe_mode ? "-SAFE" : "");
#endif
		}
	}

#if defined(CONFIG_BT_MDS)
	err = bt_mds_cb_register(&mds_cb);
	if (err) {
		LOG_ERR("cloud service registration failed: %d", err);
		return err;
	}
#endif

	err = bt_enable(NULL);
	if (err != 0) {
		LOG_ERR("Bluetooth init failed (err %d)", err);
		return err;
	}
	LOG_INF("Bluetooth initialized");

	if (IS_ENABLED(CONFIG_SETTINGS)) {
		err = settings_load();
		if (err) {
			LOG_WRN("settings_load: %d", err);
		}
	}

	bt_cts_init(&cts_cb);
	bt_hrs_cb_register(&hrs_cb);
	bt_gatt_cb_register(&gatt_callbacks);
	(void)bt_conn_auth_cb_register(&auth_callbacks);
	(void)bt_conn_auth_info_cb_register(&auth_info_callbacks);

	vnd_ind_attr = bt_gatt_find_by_uuid(vnd_svc.attrs, vnd_svc.attr_count, &vnd_enc_uuid.uuid);

	/* A failed first start is retried from ble_peripheral_periodic(). */
	(void)k_work_submit(&advertise_work);
	return 0;
}

bool ble_peripheral_is_ready(void)
{
	return atomic_get(&adv_ready);
}

bool ble_peripheral_connected_once(void)
{
	return atomic_get(&connected_once);
}

bool ble_peripheral_is_connected(void)
{
	return atomic_get(&connected_now);
}

void ble_peripheral_periodic(void)
{
	if (!bt_is_ready()) {
		return;
	}

	/* Backstop for a failed restart from recycled(). */
	if (!atomic_get(&connected_now)) {
		/* Also retry a failed transition or an idle request changed while
		 * the worker was running. Same-mode work performs no HCI calls.
		 */
		(void)k_work_submit(&advertise_work);
	}

	if (safe_mode || ble_peripheral_idle_ready()) {
		return;
	}

	/* Current time update notification example (manual update each pass,
	 * for testing). In production bt_cts_send_notification should only be
	 * used when the time changes.
	 */
	if (cts_notification_enabled) {
		bt_cts_send_notification(BT_CTS_UPDATE_REASON_MANUAL);
	}

	hrs_notify();
	bas_notify();

	/* Vendor indication simulation */
	if (simulate_vnd && vnd_ind_attr && !indicating) {
		ind_params.attr = vnd_ind_attr;
		ind_params.func = indicate_cb;
		ind_params.destroy = indicate_destroy;
		ind_params.data = &indicating;
		ind_params.len = sizeof(indicating);

		if (bt_gatt_indicate(NULL, &ind_params) == 0) {
			indicating = 1U;
		}
	}
}

int ble_peripheral_probe(void)
{
	struct net_buf *rsp = NULL;
	int err;

	if (!bt_is_ready()) {
		return -EAGAIN;
	}

	err = bt_hci_cmd_send_sync(BT_HCI_OP_READ_BD_ADDR, NULL, &rsp);
	if (err == 0 && rsp != NULL) {
		net_buf_unref(rsp);
	}
	return err;
}
