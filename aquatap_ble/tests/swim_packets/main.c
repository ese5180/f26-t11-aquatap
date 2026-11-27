/* Contract tests for the swim service wire format (src/swim_packets.c).
 *
 *   swim_packets-tests                 byte-exact layout checks
 *   swim_packets-tests --vectors FILE  also writes golden vectors that
 *                                      tools/dashboard_contract.test.mjs decodes
 *                                      with the dashboard's protocol.mjs
 *
 * SPDX-License-Identifier: Apache-2.0
 */
#include "swim_packets.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

#ifdef NDEBUG
#error "Swim packet tests require assertions"
#endif

static void expect_bytes(const uint8_t *got, const char *hex, size_t len)
{
	char buf[2 * 512 + 1] = {0};

	for (size_t i = 0; i < len; i++) {
		snprintf(&buf[2 * i], 3, "%02x", got[i]);
	}
	if (strcmp(buf, hex) != 0) {
		fprintf(stderr, "bytes %s\n  want %s\n", buf, hex);
		assert(0);
	}
}

/* ---- fixtures shared by the checks and the emitted vectors ----------------- */

static const struct swim_status status_fixtures[] = {
	/* Wall close: valid echo, everything healthy. */
	{ .stage = SWIM_STAGE_CLOSE, .flags = SWIM_FLAG_SENSOR_OK | SWIM_FLAG_HAPTIC_OK |
	  SWIM_FLAG_IMU_OK, .motor_percent = 80, .distance_mm = 1716, .laps = 3,
	  .session_ms = 54321 },
	/* Healthy sensor, no echo (open water): sentinel distance, sensor OK. */
	{ .stage = SWIM_STAGE_CLEAR, .flags = SWIM_FLAG_SENSOR_OK | SWIM_FLAG_HAPTIC_OK |
	  SWIM_FLAG_IMU_OK, .motor_percent = 0, .distance_mm = SWIM_DISTANCE_NONE, .laps = 0,
	  .session_ms = 1000 },
	/* Missing / stale sensor: fault stage, sensor flag clear. */
	{ .stage = SWIM_STAGE_FAULT, .flags = SWIM_FLAG_HAPTIC_OK, .motor_percent = 60,
	  .distance_mm = SWIM_DISTANCE_NONE, .laps = 7, .session_ms = 600000 },
	/* Log full, test cue, laps beyond u16. */
	{ .stage = SWIM_STAGE_TURN, .flags = SWIM_FLAG_SENSOR_OK | SWIM_FLAG_LOG_FULL |
	  SWIM_FLAG_TEST_CUE, .motor_percent = 100, .distance_mm = 900, .laps = 70000,
	  .session_ms = 0xFFFFFFFFU },
};

static const struct swim_imu_status motion_fixtures[] = {
	{ .ready = true, .valid = true, .rate_x10 = 245, .samples = 1000, .errors = 2,
	  .stroke_candidates = 12, .turn_candidates = 1, .age_ms = 15,
	  .accel_mg = { 12, -980, 40 }, .gyro_mdps = { -1500, 250000, 0 } },
	/* Not started: no sample yet. */
	{ .ready = false, .valid = false, .age_ms = SWIM_PKT_AGE_UNKNOWN },
	/* Stale and out of i16 range: acceleration saturates. */
	{ .ready = true, .valid = false, .samples = 5, .errors = 9, .age_ms = 250,
	  .accel_mg = { 40000, -40000, 0 }, .gyro_mdps = { -2000000, 2000000, -1 } },
};

static const struct swim_zones zone_fixtures[] = {
	{ .range_mm = 3000, .close_mm = 2000, .turn_mm = 1200, .hysteresis_mm = 150 },
	{ .range_mm = 600, .close_mm = 400, .turn_mm = 200, .hysteresis_mm = 50 },
};

/* Lap log of 85 entries: pages of 80 and 5. */
static struct swim_lap lap_fixture[85];

static void fill_laps(void)
{
	for (unsigned int i = 0; i < 85U; i++) {
		lap_fixture[i].wall_ms = 16900U + i * 17900U;
		lap_fixture[i].turn_ms = (uint16_t)(700U + i);
	}
}

/* Control writes the dashboard sends (protocol.mjs command()). */
static const struct {
	const char *hex;
	enum swim_pkt_parse_result result;
} control_fixtures[] = {
	{ "01", SWIM_PKT_OK },
	{ "0200", SWIM_PKT_OK },
	{ "0201", SWIM_PKT_OK },
	{ "0202", SWIM_PKT_OK },
	{ "0203", SWIM_PKT_OK },
	{ "0204", SWIM_PKT_OK },
	{ "030000", SWIM_PKT_OK },
	{ "035000", SWIM_PKT_OK },
	{ "04b80bd007b0049600", SWIM_PKT_OK },
	{ "04580290 01c8003200", SWIM_PKT_OK },
	/* Rejected */
	{ "", SWIM_PKT_BAD_LENGTH },
	{ "0100", SWIM_PKT_BAD_LENGTH },
	{ "02", SWIM_PKT_BAD_LENGTH },
	{ "0205", SWIM_PKT_BAD_VALUE },
	{ "0350", SWIM_PKT_BAD_LENGTH },
	{ "04b80bd007b004", SWIM_PKT_BAD_LENGTH },
	{ "05", SWIM_PKT_BAD_VALUE },
	{ "ff00", SWIM_PKT_BAD_VALUE },
};

static size_t from_hex(const char *hex, uint8_t *out)
{
	size_t n = 0;
	unsigned int byte;

	while (*hex != '\0') {
		if (*hex == ' ') {
			hex++;
			continue;
		}
		assert(sscanf(hex, "%2x", &byte) == 1);
		out[n++] = (uint8_t)byte;
		hex += 2;
	}
	return n;
}

/* ---- byte-exact checks ------------------------------------------------------- */

static void test_status_layout(void)
{
	uint8_t b[SWIM_PKT_STATUS_LEN];

	swim_pkt_status(b, &status_fixtures[0]);
	expect_bytes(b, "010213"
		     "50" "b406" "0300" "31d40000", sizeof(b));
	swim_pkt_status(b, &status_fixtures[1]);
	expect_bytes(b, "010013" "00" "ffff" "0000" "e8030000", sizeof(b));
	swim_pkt_status(b, &status_fixtures[2]);
	expect_bytes(b, "010402" "3c" "ffff" "0700" "c0270900", sizeof(b));
	/* Laps saturate at 65535 rather than wrapping. */
	swim_pkt_status(b, &status_fixtures[3]);
	expect_bytes(b, "01030d" "64" "8403" "ffff" "ffffffff", sizeof(b));
}

static void test_motion_layout(void)
{
	uint8_t b[SWIM_PKT_MOTION_LEN];

	swim_pkt_motion(b, &motion_fixtures[0]);
	expect_bytes(b, "0107" "f500" "e8030000" "02000000" "0c000000" "01000000"
		     "0f000000" "0c00" "2cfc" "2800" "24faffff" "90d00300" "00000000",
		     sizeof(b));
	/* Prototype flag always set; no-sample age is all ones. */
	swim_pkt_motion(b, &motion_fixtures[1]);
	assert(b[0] == 1 && b[1] == SWIM_PKT_MOTION_PROTOTYPE);
	expect_bytes(&b[20], "ffffffff", 4);
	/* Acceleration saturates at the i16 limits; gyro keeps its i32 range. */
	swim_pkt_motion(b, &motion_fixtures[2]);
	assert(b[1] == (SWIM_PKT_MOTION_READY | SWIM_PKT_MOTION_PROTOTYPE));
	expect_bytes(&b[24], "ff7f" "0080" "0000" "807be1ff" "80841e00" "ffffffff", 18);
}

static void test_zones_layout(void)
{
	uint8_t b[SWIM_PKT_ZONES_LEN];

	swim_pkt_zones(b, &zone_fixtures[0]);
	expect_bytes(b, "b80bd007b0049600", sizeof(b));
}

static void test_lap_pages(void)
{
	uint8_t b[SWIM_PKT_LAP_PAGE_LEN];
	size_t len;

	/* First page is full; the 512-byte attribute limit holds. */
	len = swim_pkt_lap_page(b, 0, 85, lap_fixture, 85);
	assert(len == SWIM_PKT_LAP_HEADER_LEN + 80U * SWIM_PKT_LAP_ENTRY_LEN);
	assert(len <= 512U);
	expect_bytes(b, "0150" "0000" "5500" "04420000" "bc02", 12);
	/* Second page: the remaining five. */
	len = swim_pkt_lap_page(b, 80, 85, &lap_fixture[80], 5);
	assert(len == 6U + 5U * 6U);
	expect_bytes(b, "0105" "5000" "5500", 6);
	/* Empty log. */
	len = swim_pkt_lap_page(b, 0, 0, lap_fixture, 0);
	assert(len == 6U);
	expect_bytes(b, "0100" "0000" "0000", 6);
}

static void test_control_parsing(void)
{
	struct swim_pkt_control c;
	uint8_t b[16];

	for (size_t i = 0; i < sizeof(control_fixtures) / sizeof(control_fixtures[0]); i++) {
		size_t n = from_hex(control_fixtures[i].hex, b);

		assert(swim_pkt_parse_control(b, n, &c) == control_fixtures[i].result);
	}
	assert(swim_pkt_parse_control(NULL, 3, &c) == SWIM_PKT_BAD_LENGTH);

	from_hex("0203", b);
	assert(swim_pkt_parse_control(b, 2, &c) == SWIM_PKT_OK);
	assert(c.op == SWIM_PKT_OP_TEST_CUE && c.stage == 3);
	from_hex("035000", b);
	assert(swim_pkt_parse_control(b, 3, &c) == SWIM_PKT_OK);
	assert(c.op == SWIM_PKT_OP_LAP_PAGE && c.first == 80);
	from_hex("04b80bd007b0049600", b);
	assert(swim_pkt_parse_control(b, 9, &c) == SWIM_PKT_OK);
	assert(c.op == SWIM_PKT_OP_SET_ZONES && c.zones.range_mm == 3000 &&
	       c.zones.close_mm == 2000 && c.zones.turn_mm == 1200 && c.zones.hysteresis_mm == 150);
	/* Syntax only: out-of-order zones parse here and swim_set_zones() rejects them. */
	from_hex("04c800b004b80b9600", b);
	assert(swim_pkt_parse_control(b, 9, &c) == SWIM_PKT_OK);
	assert(!swim_zones_valid(&c.zones));
}

/* ---- golden vectors for the dashboard contract test -------------------------- */

static void hex_out(FILE *f, const uint8_t *b, size_t n)
{
	fputc('"', f);
	for (size_t i = 0; i < n; i++) {
		fprintf(f, "%02x", b[i]);
	}
	fputc('"', f);
}

static void write_vectors(const char *path)
{
	FILE *f = fopen(path, "w");
	uint8_t b[SWIM_PKT_LAP_PAGE_LEN];
	size_t n;

	assert(f != NULL);
	fprintf(f, "{\n \"format\": %u,\n \"status\": [", SWIM_PKT_FORMAT);
	for (size_t i = 0; i < sizeof(status_fixtures) / sizeof(status_fixtures[0]); i++) {
		const struct swim_status *s = &status_fixtures[i];

		swim_pkt_status(b, s);
		fprintf(f, "%s\n  {\"stage\": %u, \"flags\": %u, \"motor\": %u, \"distance_mm\": %u,"
			" \"laps\": %u, \"session_ms\": %u, \"hex\": ", i ? "," : "", s->stage,
			s->flags, s->motor_percent, s->distance_mm, s->laps, s->session_ms);
		hex_out(f, b, SWIM_PKT_STATUS_LEN);
		fputc('}', f);
	}
	fprintf(f, "\n ],\n \"motion\": [");
	for (size_t i = 0; i < sizeof(motion_fixtures) / sizeof(motion_fixtures[0]); i++) {
		const struct swim_imu_status *s = &motion_fixtures[i];
		int32_t a[3];

		for (int k = 0; k < 3; k++) {
			a[k] = s->accel_mg[k] > 32767 ? 32767 : s->accel_mg[k] < -32768 ? -32768 :
			       s->accel_mg[k];
		}
		swim_pkt_motion(b, s);
		fprintf(f, "%s\n  {\"ready\": %s, \"valid\": %s, \"rate_x10\": %u, \"samples\": %u,"
			" \"errors\": %u, \"strokes\": %u, \"turns\": %u, \"age_ms\": %u,"
			" \"accel_mg\": [%d, %d, %d], \"gyro_mdps\": [%d, %d, %d], \"hex\": ",
			i ? "," : "", s->ready ? "true" : "false", s->valid ? "true" : "false",
			s->rate_x10, s->samples, s->errors, s->stroke_candidates, s->turn_candidates,
			s->age_ms, a[0], a[1], a[2], s->gyro_mdps[0], s->gyro_mdps[1],
			s->gyro_mdps[2]);
		hex_out(f, b, SWIM_PKT_MOTION_LEN);
		fputc('}', f);
	}
	fprintf(f, "\n ],\n \"zones\": [");
	for (size_t i = 0; i < sizeof(zone_fixtures) / sizeof(zone_fixtures[0]); i++) {
		const struct swim_zones *z = &zone_fixtures[i];

		swim_pkt_zones(b, z);
		fprintf(f, "%s\n  {\"range_mm\": %u, \"close_mm\": %u, \"turn_mm\": %u,"
			" \"hysteresis_mm\": %u, \"hex\": ", i ? "," : "", z->range_mm,
			z->close_mm, z->turn_mm, z->hysteresis_mm);
		hex_out(f, b, SWIM_PKT_ZONES_LEN);
		fputc('}', f);
	}
	fprintf(f, "\n ],\n \"laps\": [");
	{
		const struct { uint16_t first, logged, count; } pages[] = {
			{ 0, 85, 80 }, { 80, 85, 5 }, { 0, 0, 0 },
		};

		for (size_t i = 0; i < 3; i++) {
			n = swim_pkt_lap_page(b, pages[i].first, pages[i].logged,
					      &lap_fixture[pages[i].first], pages[i].count);
			fprintf(f, "%s\n  {\"first\": %u, \"logged\": %u, \"entries\": [", i ? "," : "",
				pages[i].first, pages[i].logged);
			for (unsigned int k = 0; k < pages[i].count; k++) {
				const struct swim_lap *l = &lap_fixture[pages[i].first + k];

				fprintf(f, "%s[%u, %u]", k ? ", " : "", l->wall_ms, l->turn_ms);
			}
			fprintf(f, "], \"hex\": ");
			hex_out(f, b, n);
			fputc('}', f);
		}
	}
	fprintf(f, "\n ],\n \"control\": [");
	for (size_t i = 0; i < sizeof(control_fixtures) / sizeof(control_fixtures[0]); i++) {
		struct swim_pkt_control c;
		uint8_t raw[16];
		size_t len = from_hex(control_fixtures[i].hex, raw);
		const char *names[] = { "ok", "bad_length", "bad_value" };

		swim_pkt_parse_control(raw, len, &c);
		fprintf(f, "%s\n  {\"hex\": ", i ? "," : "");
		hex_out(f, raw, len);
		fprintf(f, ", \"result\": \"%s\", \"op\": %u, \"stage\": %u, \"first\": %u,"
			" \"zones\": [%u, %u, %u, %u]}", names[control_fixtures[i].result],
			len ? raw[0] : 0U, c.stage, c.first, c.zones.range_mm, c.zones.close_mm,
			c.zones.turn_mm, c.zones.hysteresis_mm);
	}
	fprintf(f, "\n ]\n}\n");
	fclose(f);
}

int main(int argc, char **argv)
{
	unsigned int count = 0;

	fill_laps();
#define RUN(test) do { test(); count++; puts("PASS " #test); } while (0)
	RUN(test_status_layout);
	RUN(test_motion_layout);
	RUN(test_zones_layout);
	RUN(test_lap_pages);
	RUN(test_control_parsing);
	if (argc == 3 && strcmp(argv[1], "--vectors") == 0) {
		write_vectors(argv[2]);
		printf("golden vectors written to %s\n", argv[2]);
	}
	printf("%u swim packet tests passed\n", count);
	return 0;
}
