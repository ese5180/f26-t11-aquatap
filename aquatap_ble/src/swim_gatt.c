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
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include "swim.h"
#include "swim_imu.h"

#include <errno.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/atomic.h>
#include <zephyr/sys/byteorder.h>

LOG_MODULE_REGISTER(swim_gatt, CONFIG_AQUATAP_LOG_LEVEL);

#define SWIM_UUID(n) BT_UUID_128_ENCODE(0x41717561, 0x5461, 0x7000, 0x8000, (n))

static const struct bt_uuid_128 svc_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000001ULL));
static const struct bt_uuid_128 status_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000002ULL));
static const struct bt_uuid_128 laps_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000003ULL));
static const struct bt_uuid_128 control_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000004ULL));
static const struct bt_uuid_128 zones_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000005ULL));
static const struct bt_uuid_128 motion_uuid = BT_UUID_INIT_128(SWIM_UUID(0x000000000006ULL));

#define FORMAT_VERSION 1U
#define STATUS_LEN 12U
#define ZONES_LEN 8U
#define LAP_HEADER_LEN 6U
#define LAP_ENTRY_LEN 6U
#define LAP_PAGE_MAX 80U /* 486 bytes: below the 512-byte attribute limit */
#define MOTION_LEN 42U

/* Snapshot at offset zero, so a BLE long read cannot mix acquisition times. */
static uint8_t motion_buf[MOTION_LEN];

static ssize_t read_motion(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
			  uint16_t len, uint16_t offset)
{
	if (offset == 0U) {
		struct swim_imu_status s;
		swim_imu_get_status(&s);
		motion_buf[0] = FORMAT_VERSION;
		motion_buf[1] = (s.ready ? BIT(0) : 0U) | (s.valid ? BIT(1) : 0U) | BIT(2);
		sys_put_le16(s.rate_x10, &motion_buf[2]);
		sys_put_le32(s.samples, &motion_buf[4]);
		sys_put_le32(s.errors, &motion_buf[8]);
		sys_put_le32(s.stroke_candidates, &motion_buf[12]);
		sys_put_le32(s.turn_candidates, &motion_buf[16]);
		sys_put_le32(s.age_ms, &motion_buf[20]);
		for (int i = 0; i < 3; i++) {
			sys_put_le16((uint16_t)(int16_t)s.accel_mg[i], &motion_buf[24 + i * 2]);
			sys_put_le32((uint32_t)s.gyro_mdps[i], &motion_buf[30 + i * 4]);
		}
	}
	return bt_gatt_attr_read(conn, attr, buf, len, offset, motion_buf, sizeof(motion_buf));
}

enum {
	OP_NEW_SESSION = 0x01,
	OP_TEST_CUE = 0x02,
	OP_LAP_PAGE = 0x03,
	OP_SET_ZONES = 0x04,
};

static atomic_t notify_enabled;

/* Lap page: built at offset 0 and served unchanged to the following long-read
 * requests, so one read is consistent. Accessed from the BT RX thread only.
 */
static uint16_t page_first;
static struct swim_lap page_laps[LAP_PAGE_MAX];
static uint8_t page_buf[LAP_HEADER_LEN + LAP_PAGE_MAX * LAP_ENTRY_LEN];
static uint16_t page_len;

static void encode_status(uint8_t out[STATUS_LEN])
{
	struct swim_status s;

	swim_get_status(&s);
	out[0] = FORMAT_VERSION;
	out[1] = s.stage;
	out[2] = s.flags;
	out[3] = s.motor_percent;
	sys_put_le16(s.distance_mm, &out[4]);
	sys_put_le16((uint16_t)MIN(s.laps, UINT16_MAX), &out[6]);
	sys_put_le32(s.session_ms, &out[8]);
}

static ssize_t read_status(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
			   uint16_t len, uint16_t offset)
{
	uint8_t value[STATUS_LEN];

	encode_status(value);
	return bt_gatt_attr_read(conn, attr, buf, len, offset, value, sizeof(value));
}

static void build_lap_page(void)
{
	uint16_t logged = 0;
	size_t n = swim_copy_laps(page_first, page_laps, LAP_PAGE_MAX, &logged);
	uint8_t *p = &page_buf[LAP_HEADER_LEN];

	page_buf[0] = FORMAT_VERSION;
	page_buf[1] = (uint8_t)n;
	sys_put_le16(page_first, &page_buf[2]);
	sys_put_le16(logged, &page_buf[4]);
	for (size_t i = 0; i < n; i++) {
		sys_put_le32(page_laps[i].wall_ms, p);
		sys_put_le16(page_laps[i].turn_ms, p + 4);
		p += LAP_ENTRY_LEN;
	}
	page_len = (uint16_t)(p - page_buf);
}

static ssize_t read_laps(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
			 uint16_t len, uint16_t offset)
{
	if (offset == 0U) {
		build_lap_page();
	}
	return bt_gatt_attr_read(conn, attr, buf, len, offset, page_buf, page_len);
}

static ssize_t read_zones(struct bt_conn *conn, const struct bt_gatt_attr *attr, void *buf,
			  uint16_t len, uint16_t offset)
{
	struct swim_zones z;
	uint8_t value[ZONES_LEN];

	swim_get_zones(&z);
	sys_put_le16(z.range_mm, &value[0]);
	sys_put_le16(z.close_mm, &value[2]);
	sys_put_le16(z.turn_mm, &value[4]);
	sys_put_le16(z.hysteresis_mm, &value[6]);
	return bt_gatt_attr_read(conn, attr, buf, len, offset, value, sizeof(value));
}

static ssize_t write_control(struct bt_conn *conn, const struct bt_gatt_attr *attr,
			     const void *buf, uint16_t len, uint16_t offset, uint8_t flags)
{
	const uint8_t *p = buf;
	struct swim_zones z;
	int err;

	ARG_UNUSED(conn);
	ARG_UNUSED(attr);
	ARG_UNUSED(flags);

	if (offset != 0U) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}
	if (len == 0U) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN);
	}

	switch (p[0]) {
	case OP_NEW_SESSION:
		if (len != 1U) {
			return BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN);
		}
		swim_request_new_session();
		break;
	case OP_TEST_CUE:
		if (len != 2U) {
			return BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN);
		}
		if (swim_request_test_cue(p[1]) != 0) {
			return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
		}
		break;
	case OP_LAP_PAGE:
		if (len != 3U) {
			return BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN);
		}
		page_first = sys_get_le16(&p[1]);
		break;
	case OP_SET_ZONES:
		if (len != 1U + ZONES_LEN) {
			return BT_GATT_ERR(BT_ATT_ERR_INVALID_ATTRIBUTE_LEN);
		}
		z.range_mm = sys_get_le16(&p[1]);
		z.close_mm = sys_get_le16(&p[3]);
		z.turn_mm = sys_get_le16(&p[5]);
		z.hysteresis_mm = sys_get_le16(&p[7]);
		err = swim_set_zones(&z);
		if (err == -EINVAL) {
			return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
		}
		if (err) {
			return BT_GATT_ERR(BT_ATT_ERR_UNLIKELY);
		}
		break;
	default:
		return BT_GATT_ERR(BT_ATT_ERR_VALUE_NOT_ALLOWED);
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
			       BT_GATT_PERM_READ_ENCRYPT, read_status, NULL, NULL),
	BT_GATT_CCC(status_ccc_changed, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE_ENCRYPT),
	BT_GATT_CHARACTERISTIC(&laps_uuid.uuid, BT_GATT_CHRC_READ,
			       BT_GATT_PERM_READ_ENCRYPT, read_laps, NULL, NULL),
	BT_GATT_CHARACTERISTIC(&control_uuid.uuid, BT_GATT_CHRC_WRITE,
			       BT_GATT_PERM_WRITE_ENCRYPT, NULL, write_control, NULL),
	BT_GATT_CHARACTERISTIC(&zones_uuid.uuid, BT_GATT_CHRC_READ,
			       BT_GATT_PERM_READ_ENCRYPT, read_zones, NULL, NULL),
	BT_GATT_CHARACTERISTIC(&motion_uuid.uuid, BT_GATT_CHRC_READ,
			       BT_GATT_PERM_READ_ENCRYPT, read_motion, NULL, NULL),
);

/* Notifications are sent from the system work queue so that a busy radio
 * never delays the swim thread's haptic timing.
 */
static void notify_status(struct k_work *work)
{
	uint8_t value[STATUS_LEN];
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
