/* AquaTap swim service wire format (see swim_packets.h).
 * SPDX-License-Identifier: Apache-2.0
 */
#include "swim_packets.h"

#include <string.h>

static void put_le16(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)v;
	p[1] = (uint8_t)(v >> 8);
}

static void put_le32(uint8_t *p, uint32_t v)
{
	p[0] = (uint8_t)v;
	p[1] = (uint8_t)(v >> 8);
	p[2] = (uint8_t)(v >> 16);
	p[3] = (uint8_t)(v >> 24);
}

static uint16_t get_le16(const uint8_t *p)
{
	return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}

void swim_pkt_status(uint8_t out[SWIM_PKT_STATUS_LEN], const struct swim_status *s)
{
	out[0] = SWIM_PKT_FORMAT;
	out[1] = s->stage;
	out[2] = s->flags;
	out[3] = s->motor_percent;
	put_le16(&out[4], s->distance_mm);
	put_le16(&out[6], s->laps > UINT16_MAX ? UINT16_MAX : (uint16_t)s->laps);
	put_le32(&out[8], s->session_ms);
}

void swim_pkt_zones(uint8_t out[SWIM_PKT_ZONES_LEN], const struct swim_zones *z)
{
	put_le16(&out[0], z->range_mm);
	put_le16(&out[2], z->close_mm);
	put_le16(&out[4], z->turn_mm);
	put_le16(&out[6], z->hysteresis_mm);
}

static uint16_t clamp_i16(int32_t v)
{
	if (v > INT16_MAX) {
		v = INT16_MAX;
	} else if (v < INT16_MIN) {
		v = INT16_MIN;
	}
	return (uint16_t)(int16_t)v;
}

void swim_pkt_motion(uint8_t out[SWIM_PKT_MOTION_LEN], const struct swim_imu_status *s)
{
	out[0] = SWIM_PKT_FORMAT;
	out[1] = (uint8_t)((s->ready ? SWIM_PKT_MOTION_READY : 0U) |
			   (s->valid ? SWIM_PKT_MOTION_VALID : 0U) | SWIM_PKT_MOTION_PROTOTYPE);
	put_le16(&out[2], s->rate_x10);
	put_le32(&out[4], s->samples);
	put_le32(&out[8], s->errors);
	put_le32(&out[12], s->stroke_candidates);
	put_le32(&out[16], s->turn_candidates);
	put_le32(&out[20], s->age_ms);
	for (int i = 0; i < 3; i++) {
		put_le16(&out[24 + i * 2], clamp_i16(s->accel_mg[i]));
		put_le32(&out[30 + i * 4], (uint32_t)s->gyro_mdps[i]);
	}
}

size_t swim_pkt_lap_page(uint8_t out[SWIM_PKT_LAP_PAGE_LEN], uint16_t first, uint16_t logged,
			 const struct swim_lap *laps, size_t n)
{
	uint8_t *p = &out[SWIM_PKT_LAP_HEADER_LEN];

	if (n > SWIM_PKT_LAP_PAGE_MAX) {
		n = SWIM_PKT_LAP_PAGE_MAX;
	}
	out[0] = SWIM_PKT_FORMAT;
	out[1] = (uint8_t)n;
	put_le16(&out[2], first);
	put_le16(&out[4], logged);
	for (size_t i = 0; i < n; i++) {
		put_le32(p, laps[i].wall_ms);
		put_le16(p + 4, laps[i].turn_ms);
		p += SWIM_PKT_LAP_ENTRY_LEN;
	}
	return (size_t)(p - out);
}

enum swim_pkt_parse_result swim_pkt_parse_control(const uint8_t *buf, size_t len,
						  struct swim_pkt_control *out)
{
	if (buf == NULL || len == 0U) {
		return SWIM_PKT_BAD_LENGTH;
	}
	memset(out, 0, sizeof(*out));
	out->op = (enum swim_pkt_op)buf[0];

	switch (buf[0]) {
	case SWIM_PKT_OP_NEW_SESSION:
		return len == 1U ? SWIM_PKT_OK : SWIM_PKT_BAD_LENGTH;
	case SWIM_PKT_OP_TEST_CUE:
		if (len != 2U) {
			return SWIM_PKT_BAD_LENGTH;
		}
		out->stage = buf[1];
		return buf[1] < SWIM_STAGE_COUNT ? SWIM_PKT_OK : SWIM_PKT_BAD_VALUE;
	case SWIM_PKT_OP_LAP_PAGE:
		if (len != 3U) {
			return SWIM_PKT_BAD_LENGTH;
		}
		out->first = get_le16(&buf[1]);
		return SWIM_PKT_OK;
	case SWIM_PKT_OP_SET_ZONES:
		if (len != 1U + SWIM_PKT_ZONES_LEN) {
			return SWIM_PKT_BAD_LENGTH;
		}
		out->zones.range_mm = get_le16(&buf[1]);
		out->zones.close_mm = get_le16(&buf[3]);
		out->zones.turn_mm = get_le16(&buf[5]);
		out->zones.hysteresis_mm = get_le16(&buf[7]);
		return SWIM_PKT_OK;
	default:
		return SWIM_PKT_BAD_VALUE;
	}
}
