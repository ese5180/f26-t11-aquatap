#include "board_io.h"

#include <errno.h>
#include <zephyr/drivers/gpio.h>

#define HEARTBEAT_INTERVAL_MS 500
#define BUTTON_DEBOUNCE_MS 30

static const struct gpio_dt_spec heartbeat = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct gpio_dt_spec button = GPIO_DT_SPEC_GET(DT_ALIAS(sw0), gpios);
static int64_t next_heartbeat_ms;
static int64_t button_changed_ms;
static bool button_candidate;
static bool button_stable;

int board_io_init(void)
{
	int ret;

	if (!gpio_is_ready_dt(&heartbeat) || !gpio_is_ready_dt(&button)) {
		return -ENODEV;
	}
	ret = gpio_pin_configure_dt(&heartbeat, GPIO_OUTPUT_INACTIVE);
	if (ret < 0) {
		return ret;
	}
	ret = gpio_pin_configure_dt(&button, GPIO_INPUT);
	if (ret < 0) {
		return ret;
	}
	next_heartbeat_ms = 0;
	button_changed_ms = 0;
	button_candidate = false;
	button_stable = false;
	return 0;
}

int board_io_poll(int64_t now_ms, bool *button_pressed)
{
	int ret;

	*button_pressed = false;
	if (now_ms >= next_heartbeat_ms) {
		ret = gpio_pin_toggle_dt(&heartbeat);
		if (ret < 0) {
			return ret;
		}
		next_heartbeat_ms = now_ms + HEARTBEAT_INTERVAL_MS;
	}

	ret = gpio_pin_get_dt(&button);
	if (ret < 0) {
		return ret;
	}
	if ((ret != 0) != button_candidate) {
		button_candidate = ret != 0;
		button_changed_ms = now_ms;
	}
	if (now_ms - button_changed_ms >= BUTTON_DEBOUNCE_MS &&
	    button_candidate != button_stable) {
		button_stable = button_candidate;
		*button_pressed = button_stable;
	}
	return 0;
}
