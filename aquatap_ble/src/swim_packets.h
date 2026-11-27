/*
 * AquaTap swim service wire format (format version 1), independent of Zephyr
 * so the native contract tests and the browser dashboard's protocol.mjs check
 * the exact bytes the wearable sends. Every multibyte field is little endian.
 *
 * Service 41717561-5461-7000-8000-000000000001
 *   ...0002 status   12 bytes  swim_pkt_status()
 *   ...0003 laps     6 + 6n    swim_pkt_lap_page(), n <= 80
 *   ...0004 control  write     swim_pkt_parse_control()
 *   ...0005 zones    8 bytes   swim_pkt_zones()
 *   ...0006 motion   42 bytes  swim_pkt_motion()
 *
 * A layout change must bump SWIM_PKT_FORMAT and update protocol.mjs together.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AQUATAP_SWIM_PACKETS_H_
#define AQUATAP_SWIM_PACKETS_H_

#include <stddef.h>
#include <stdint.h>

#include "swim.h"
#include "swim_imu.h"

#define SWIM_PKT_FORMAT 1U
#define SWIM_PKT_STATUS_LEN 12U
#define SWIM_PKT_ZONES_LEN 8U
#define SWIM_PKT_MOTION_LEN 42U
#define SWIM_PKT_LAP_HEADER_LEN 6U
#define SWIM_PKT_LAP_ENTRY_LEN 6U
#define SWIM_PKT_LAP_PAGE_MAX 80U /* 486 bytes: below the 512-byte attribute limit */
#define SWIM_PKT_LAP_PAGE_LEN \
	(SWIM_PKT_LAP_HEADER_LEN + SWIM_PKT_LAP_PAGE_MAX * SWIM_PKT_LAP_ENTRY_LEN)

/* Motion flags (byte 1). */
#define SWIM_PKT_MOTION_READY (1U << 0)
#define SWIM_PKT_MOTION_VALID (1U << 1)
#define SWIM_PKT_MOTION_PROTOTYPE (1U << 2) /* candidates, not validated counts */

/* Motion age when no sample has been taken yet. */
#define SWIM_PKT_AGE_UNKNOWN 0xFFFFFFFFU

/*
 * Status: u8 format, u8 stage (0 clear .. 4 sensor fault), u8 flags
 * (SWIM_FLAG_*), u8 motor %, u16 distance mm (0xFFFF = unknown: no echo while
 * the sensor answers, or no sensor data), u16 laps (saturating), u32 session ms.
 */
void swim_pkt_status(uint8_t out[SWIM_PKT_STATUS_LEN], const struct swim_status *s);

/* Zones: u16 range, close, turn, hysteresis mm. */
void swim_pkt_zones(uint8_t out[SWIM_PKT_ZONES_LEN], const struct swim_zones *z);

/*
 * Motion: u8 format, u8 flags, u16 cycles/min x10, u32 samples, u32 errors,
 * u32 stroke candidates, u32 turn candidates, u32 sample age ms
 * (0xFFFFFFFF = none yet), i16 accel mg x3, i32 gyro mdps x3. Acceleration
 * saturates at the i16 limits.
 */
void swim_pkt_motion(uint8_t out[SWIM_PKT_MOTION_LEN], const struct swim_imu_status *s);

/*
 * Lap page: u8 format, u8 entries, u16 first index, u16 entries logged, then
 * per entry u32 wall ms since session start and u16 turn ms. n is clamped to
 * SWIM_PKT_LAP_PAGE_MAX. Returns the encoded length.
 */
size_t swim_pkt_lap_page(uint8_t out[SWIM_PKT_LAP_PAGE_LEN], uint16_t first, uint16_t logged,
			 const struct swim_lap *laps, size_t n);

enum swim_pkt_op {
	SWIM_PKT_OP_NEW_SESSION = 0x01,
	SWIM_PKT_OP_TEST_CUE = 0x02,
	SWIM_PKT_OP_LAP_PAGE = 0x03,
	SWIM_PKT_OP_SET_ZONES = 0x04,
};

struct swim_pkt_control {
	enum swim_pkt_op op;
	uint8_t stage;			/* OP_TEST_CUE */
	uint16_t first;			/* OP_LAP_PAGE */
	struct swim_zones zones;	/* OP_SET_ZONES: syntax only; swim_set_zones() validates */
};

enum swim_pkt_parse_result {
	SWIM_PKT_OK = 0,
	SWIM_PKT_BAD_LENGTH,	/* ATT "invalid attribute value length" */
	SWIM_PKT_BAD_VALUE,	/* ATT "value not allowed": unknown opcode or stage */
};

enum swim_pkt_parse_result swim_pkt_parse_control(const uint8_t *buf, size_t len,
						  struct swim_pkt_control *out);

#endif /* AQUATAP_SWIM_PACKETS_H_ */
