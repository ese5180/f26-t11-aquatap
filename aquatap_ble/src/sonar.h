/*
 * SEN0599 / DYP-L08 underwater ultrasonic sensor, UART-controlled version,
 * on UART0 (D6 = XIAO TX to the sensor's yellow RX wire, D7 = XIAO RX from
 * the sensor's white TX wire), 115200 8N1.
 *
 * Each trigger byte (0x55) makes the sensor answer with one 4-byte frame
 * about 14-18 ms later; trigger no faster than every 40 ms. The receive
 * interrupt parses frames (swim_policy.c) and queues distances for the
 * swim thread. The sensor only ranges under water: in air it reports 0.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AQUATAP_SONAR_H_
#define AQUATAP_SONAR_H_

#include <stdbool.h>
#include <stdint.h>

struct sonar_stats {
	uint32_t triggers;
	uint32_t frames;
	uint32_t checksum_errors;
	uint32_t dropped;	/* frames lost because the queue was full */
	uint32_t rx_bytes;	/* every byte received, framed or not */
	uint32_t last_bytes;	/* the last four bytes received, newest lowest */
	uint32_t baud;
};

/* Enables the receive interrupt. Returns 0 or -ENODEV. */
int sonar_init(void);

/* Changes the UART baud rate (wiring/variant diagnosis). */
int sonar_set_baud(uint32_t baud);

/* Sends one trigger byte. */
void sonar_trigger(void);

/* Non-blocking: next received distance in mm (0 = no echo). */
bool sonar_read(uint16_t *distance_mm);

void sonar_get_stats(struct sonar_stats *out);

#endif /* AQUATAP_SONAR_H_ */
