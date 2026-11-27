/* SEN0599 / DYP-L08 UART-controlled sonar driver (see sonar.h).
 * SPDX-License-Identifier: Apache-2.0
 */
#include "sonar.h"
#include "swim_policy.h"

#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/atomic.h>

LOG_MODULE_REGISTER(sonar, CONFIG_AQUATAP_LOG_LEVEL);

static const struct device *const uart = DEVICE_DT_GET(DT_ALIAS(aquatap_sonar_uart));

K_MSGQ_DEFINE(distance_q, sizeof(uint16_t), 8, 2);

/* Owned by the UART interrupt. */
static struct sonar_parser parser;
static uint32_t last_bytes;
static atomic_t dropped;
static atomic_t triggers;
static atomic_t rx_bytes;
static uint32_t baud;

static void uart_isr(const struct device *dev, void *user_data)
{
	uint8_t buf[16];
	uint16_t distance_mm;
	int n;

	ARG_UNUSED(user_data);

	while (uart_irq_update(dev) > 0 && uart_irq_rx_ready(dev) > 0) {
		n = uart_fifo_read(dev, buf, sizeof(buf));
		if (n <= 0) {
			break;
		}
		atomic_add(&rx_bytes, n);
		for (int i = 0; i < n; i++) {
			last_bytes = (last_bytes << 8) | buf[i];
			if (sonar_parser_feed(&parser, buf[i], &distance_mm) &&
			    k_msgq_put(&distance_q, &distance_mm, K_NO_WAIT) != 0) {
				atomic_inc(&dropped);
			}
		}
	}
}

int sonar_init(void)
{
	struct uart_config cfg;
	int err;

	if (!device_is_ready(uart)) {
		return -ENODEV;
	}
	sonar_parser_reset(&parser);
	k_msgq_purge(&distance_q);
	if (uart_config_get(uart, &cfg) == 0) {
		baud = cfg.baudrate;
	}

	err = uart_irq_callback_user_data_set(uart, uart_isr, NULL);
	if (err) {
		LOG_ERR("UART interrupt API unavailable: %d", err);
		return err;
	}
	uart_irq_rx_enable(uart);
	return 0;
}

void sonar_trigger(void)
{
	uart_poll_out(uart, SONAR_TRIGGER_BYTE);
	atomic_inc(&triggers);
}

bool sonar_read(uint16_t *distance_mm)
{
	return k_msgq_get(&distance_q, distance_mm, K_NO_WAIT) == 0;
}

int sonar_set_baud(uint32_t rate)
{
	struct uart_config cfg;
	unsigned int key;
	int err = uart_config_get(uart, &cfg);

	if (err) {
		return err;
	}
	cfg.baudrate = rate;
	err = uart_configure(uart, &cfg);
	if (err) {
		return err;
	}
	uart_irq_rx_enable(uart);
	key = irq_lock();
	parser.len = 0; /* drop a partial frame from the old rate */
	baud = rate;
	irq_unlock(key);
	return 0;
}

void sonar_get_stats(struct sonar_stats *out)
{
	unsigned int key = irq_lock(); /* parser counters are written by the ISR */

	out->frames = parser.frames;
	out->checksum_errors = parser.checksum_errors;
	out->last_bytes = last_bytes;
	out->baud = baud;
	irq_unlock(key);
	out->triggers = (uint32_t)atomic_get(&triggers);
	out->dropped = (uint32_t)atomic_get(&dropped);
	out->rx_bytes = (uint32_t)atomic_get(&rx_bytes);
}
