#include "board_io.h"

#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(aquatap, LOG_LEVEL_INF);

int main(void)
{
	int ret = board_io_init();

	if (ret < 0) {
		LOG_ERR("Board initialization failed: %d", ret);
		return ret;
	}
	LOG_INF("AquaTap: nRF52840 DK board bring-up");
	LOG_INF("LED1 heartbeat; BUTTON1 logs a debounced press");

	while (true) {
		bool pressed;

		ret = board_io_poll(k_uptime_get(), &pressed);
		if (ret < 0) {
			LOG_ERR("Board I/O failed: %d", ret);
			return ret;
		}
		if (pressed) {
			LOG_INF("BUTTON1 pressed");
		}
		k_msleep(10);
	}
	return 0;
}
