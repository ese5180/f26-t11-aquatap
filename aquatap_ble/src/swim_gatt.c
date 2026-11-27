/*
 * AquaTap swim service: after the swim, the phone reads the lap log, the
 * live status and the alert distances, and can start a new session, set the
 * distances or play a test cue. Every access needs an encrypted (paired)
 * link, like the alert and firmware-update services (SEC-03).
 *
 * Service      41717561-5461-7000-8000-000000000001
 * Status       ...0002  read, notify  12 bytes, little endian:
 *                 u8 format (1), u8 stage (0 clear, 1 range, 2 close, 3 turn,
 *                 4 sensor fault), u8 flags (SWIM_FLAG_*), u8 motor %,
 *                 u16 distance mm (0xFFFF = no echo), u16 laps,
 *                 u32 session time ms
 * Laps         ...0003  read         one page of the lap log (control 0x03
 *                 selects the first entry): u8 format (1), u8 entries,
 *                 u16 first index, u16 entries logged, then per entry
 *                 u32 wall time ms since session start, u16 turn ms
 * Control      ...0004  write        0x01 new session
 *                                    0x02 <stage> play that stage's cue for 3 s
 *                                    0x03 <u16 first> select the lap page
 *                                    0x04 <u16 range, close, turn, hysteresis mm>
 * Zones        ...0005  read         u16 range, close, turn, hysteresis mm
 * Motion       ...0006  read         42 bytes, prototype motion candidates
 *
 * The byte layouts live in swim_packets.c, shared with the native contract
 * tests that decode them with the dashboard's protocol.mjs.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include "swim.h"
#include "swim_imu.h"
#include "swim_packets.h"

#include <errno.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/byteorder.h>

LOG_MODULE_REGISTER(swim_gatt, CONFIG_AQUATAP_LOG_LEVEL);

/* SEC-03: with a fixed pairing passkey (build.ps1 -Passkey) bonds are
 * authenticated, so settings and swim data require that, like the SMP and
 * alert characteristics (fota/security-passkey.conf). Otherwise an encrypted
 * LE Secure Connections link, as before.
 */
#if CONFIG_AQUATAP_PAIRING_PASSKEY > 0
#define SWIM_PERM_READ BT_GATT_PERM_READ_AUTHEN
#define SWIM_PERM_WRITE BT_GATT_PERM_WRITE_AUTHEN
#else
#define SWIM_PERM_READ BT_GATT_PERM_READ_ENCRYPT
#define SWIM_PERM_WRITE BT_GATT_PERM_WRITE_ENCRYPT
#endif

#define SWIM_UUID(n) BT_UUID_128_ENCODE(0x41717561, 0x5461, 0x7000, 0x8000, (n))

static const struct bt_uuid_128 svc_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000001ULL));
static const struct bt_uuid_128 status_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000002ULL));
static const struct bt_uuid_128 laps_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000003ULL));
static const struct bt_uuid_128 control_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000004ULL));
static const struct bt_uuid_128 zones_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000005ULL));
static const struct bt_uuid_128 motion_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000006ULL));

/* Snapshot at offset zero, so a BLE long read cannot mix acquisition times. */
static uint8_t motion_buf[SWIM_PKT_MOTION_LEN];

static ssize_t read_motion(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
			  uint16_t len, uint16_t offset)
{
	if (offset == 0U) {
		struct swim_imu_status s;

		swim_imu_get_status(&s);
		swim_pkt_motion(motion_buf, &s);
	}
	return bt_gatt_attr_read(conn, attr, buf, len, offset, motion_buf, sizeof(motion_buf));
}

static atomic_t notify_enabled;

/* Lap page: built at offset 0 and served unchanged to the following long-read
 * requests, so one read is consistent. Accessed from the BT RX thread only.
 */
static uint16_t page_first;
static struct swim_lap page_laps[SWIM_PKT_LAP_PAGE_MAX];
static uint8_t page_buf[SWIM_PKT_LAP_PAGE_LEN];
static uint16_t page_len;

static void encode_status(uint8_t out[SWIM_PKT_STATUS_LEN])
{
	struct swim_status s;

	swim_get_status(&s);
	swim_pkt_status(out, &s);
}

static ssize_t read_status(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
			   uint16_t len, uint16_t offset)
{
	uint8_t value[SWIM_PKT_STATUS_LEN];

	encode_status(value);
	return bt_gatt_attr_read(conn, attr, buf, len, offset, value, sizeof(value));
}

static ssize_t read_laps(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
			 uint16_t len, uint16_t offset)
{
	if (offset == 0U) {
		uint16_t logged = 0;
		size_t n = swim_copy_laps(page_first, page_laps, SWIM_PKT_LAP_PAGE_MAX, &logged);

		page_len = (uint16_t)swim_pkt_lap_page(page_buf, page_first, logged, page_laps, n);
	}
	return bt_gatt_attr_read(conn, attr, buf, len, offset, page_buf, page_len);
}

static ssize_t read_zones(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
			  uint16_t len, uint16_t offset)
{
	struct swim_zones z;
	uint8_t value[SWIM_PKT_ZONES_LEN];

	swim_get_zones(&z);
	swim_pkt_zones(value, &z);
	return bt_gatt_attr_read(conn, attr, buf, len, offset, value, sizeof(value));
}

static ssize_t write_control(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			     const void *buf, uint16_t len, uint16_t offset, uint8_t flags)
{
	struct swim_pkt_control cmd;
	int err;

	ARG_UNUSED(conn);
	ARG_UNUSED(attr);
	ARG_UNUSED(flags);

	if (offset != 0U) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}

	switch (swim_pkt_parse_control(buf, len, &cmd)) {
	case SWIM_PKT_BAD_LENGTH:
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN);
	case SWIM_PKT_BAD_VALUE:
		return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
	default:
		break;
	}

	switch (cmd.op) {
	case SWIM_PKT_OP_NEW_SESSION:
		swim_request_new_session();
		break;
	case SWIM_PKT_OP_TEST_CUE:
		if (swim_request_test_cue(cmd.stage) != 0) {
			return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
		}
		break;
	case SWIM_PKT_OP_LAP_PAGE:
		page_first = cmd.first;
		break;
	case SWIM_PKT_OP_SET_ZONES:
		err = swim_set_zones(&cmd.zones);
		if (err == -EINVAL) {
			return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
		}
		if (err) {
			return BT_GATT_ERR(BT_ATT_ERR_UNLIKELY);
		}
		break;
	}
	return len;
}

static void status_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	ARG_UNUSED(attr);
	atomic_set(&notify_enabled, value == BT_GATT_CCC_NOTIFY);
}

BT_GATT_SERVICE_DEFINE(swim_svc,
	BT_GATT_PRIMARY_SERVICE(&svc_uuid),
	BT_GATT_CHARACTERISTIC(&status_uuid.uuid, BT_GATT_CHRC_READ | BT_GATT_CHRC_NOTIFY,
			       SWIM_PERM_READ, read_status, NULL, NULL),
	BT_GATT_CCC(status_ccc_changed, BT_GATT_PERM_READ | SWIM_PERM_WRITE),
	BT_GATT_CHARACTERISTIC(&laps_uuid.uuid, BT_GATT_CHRC_READ,
			       SWIM_PERM_READ, read_laps, NULL, NULL),
	BT_GATT_CHARACTERISTIC(&control_uuid.uuid, BT_GATT_CHRC_WRITE,
			       SWIM_PERM_WRITE, NULL, write_control, NULL),
	BT_GATT_CHARACTERISTIC(&zones_uuid.uuid, BT_GATT_CHRC_READ,
			       SWIM_PERM_READ, read_zones, NULL, NULL),
	BT_GATT_CHARACTERISTIC(&motion_uuid.uuid, BT_GATT_CHRC_READ,
			       SWIM_PERM_READ, read_motion, NULL, NULL),
);

/* Notifications are sent from the system work queue so that a busy radio
 * never delays the swim thread's haptic timing.
 */
static void notify_status(struct k_work *work)
{
	uint8_t value[SWIM_PKT_STATUS_LEN];
	int err;

	ARG_UNUSED(work);
	if (!atomic_get(&notify_enabled)) {
		return;
	}
	encode_status(value);
	err = bt_gatt_notify(NULL, &swim_svc.attrs[1], value, sizeof(value));
	if (err && err != -ENOTCONN) {
		LOG_DBG("status notification: %d", err);
	}
}

static K_WORK_DEFINE(notify_work, notify_status);

void swim_gatt_status_changed(void)
{
	if (atomic_get(&notify_enabled)) {
		(void)k_work_submit(&notify_work);
	}
}
