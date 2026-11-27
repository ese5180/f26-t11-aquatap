/* DRV2605L haptic driver, ERM open-loop RTP (see haptic.h).
 * Register map: TI DRV2605L datasheet (SLOS854), section 8.6.
 * SPDX-License-Identifier: Apache-2.0
 */
#include "haptic.h"

#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/sys/printk.h>

LOG_MODULE_REGISTER(haptic, CONFIG_AQUATAP_LOG_LEVEL);

#define DRV2605_I2C_ADDR 0x5A

#define REG_STATUS 0x00
#define REG_MODE 0x01
#define REG_RTP_INPUT 0x02
#define REG_OD_CLAMP 0x17
#define REG_FEEDBACK 0x1A
#define REG_CONTROL3 0x1D

#define MODE_STANDBY BIT(6)
#define MODE_INTERNAL_TRIGGER 0x00
#define MODE_RTP 0x05
#define FEEDBACK_N_ERM_LRA BIT(7)	  /* 0 = ERM */
#define CONTROL3_ERM_OPEN_LOOP BIT(5)
#define CONTROL3_DATA_FORMAT_RTP BIT(3)	  /* 0 = signed: 0x00 off, 0x7F full */
#define STATUS_DEVICE_ID(status) ((status) >> 5)
#define DEVICE_ID_DRV2605 3U
#define DEVICE_ID_DRV2605L 7U
#define RTP_FULL_SCALE 0x7FU

/* ERM open loop: full scale = OD_CLAMP x 21.59 mV. */
#define OD_CLAMP_VALUE ((CONFIG_AQUATAP_HAPTIC_FULL_SCALE_MV * 100U) / 2159U)
BUILD_ASSERT(OD_CLAMP_VALUE <= 0xFFU, "full-scale voltage out of range");

static const struct i2c_dt_spec drv = {
	.bus = DEVICE_DT_GET(DT_ALIAS(aquatap_haptic_i2c)),
	.addr = DRV2605_I2C_ADDR,
};

static bool ready;
static bool standby;
static uint8_t applied;
static char diag[64] = "not probed";

/* Lists the addresses that acknowledge on the bus. A probe that takes longer
 * than a normal NACK means SDA or SCL is held low: stop rather than stall the
 * swim thread past its watchdog checkpoint.
 */
static void scan_bus(void)
{
	int pos = snprintk(diag, sizeof(diag), "no answer at 0x5A; bus has:");
	bool found = false;

	for (uint16_t addr = 0x08; addr <= 0x77; addr++) {
		int64_t start = k_uptime_get();
		uint8_t value;
		int err = i2c_reg_read_byte(drv.bus, addr, REG_STATUS, &value);

		if (k_uptime_get() - start > 20) {
			snprintk(diag, sizeof(diag), "no answer at 0x5A; bus stuck (SDA/SCL low?)");
			return;
		}
		if (err == 0 && pos < (int)sizeof(diag) - 6) {
			pos += snprintk(&diag[pos], sizeof(diag) - pos, " 0x%02x", addr);
			found = true;
		}
	}
	if (!found) {
		snprintk(&diag[pos], sizeof(diag) - pos, " nothing");
	}
}

int haptic_init(void)
{
	uint8_t status;
	uint8_t feedback;
	uint8_t control3;
	int err;

	ready = false;
	if (!i2c_is_ready_dt(&drv)) {
		snprintk(diag, sizeof(diag), "I2C bus not ready");
		return -ENODEV;
	}
	err = i2c_reg_read_byte_dt(&drv, REG_STATUS, &status);
	if (err) {
		scan_bus(); /* nothing acknowledged address 0x5A */
		return -ENODEV;
	}
	if (STATUS_DEVICE_ID(status) != DEVICE_ID_DRV2605L &&
	    STATUS_DEVICE_ID(status) != DEVICE_ID_DRV2605) {
		snprintk(diag, sizeof(diag), "unexpected chip at 0x5A, STATUS=0x%02x", status);
		LOG_ERR("%s", diag);
		return -ENODEV;
	}

	/* Leave power-on standby before writing the configuration. */
	err = i2c_reg_write_byte_dt(&drv, REG_MODE, MODE_INTERNAL_TRIGGER);
	if (!err) {
		err = i2c_reg_read_byte_dt(&drv, REG_FEEDBACK, &feedback);
	}
	if (!err) {
		err = i2c_reg_write_byte_dt(&drv, REG_FEEDBACK, feedback & ~FEEDBACK_N_ERM_LRA);
	}
	if (!err) {
		err = i2c_reg_read_byte_dt(&drv, REG_CONTROL3, &control3);
	}
	if (!err) {
		control3 |= CONTROL3_ERM_OPEN_LOOP;
		control3 &= ~CONTROL3_DATA_FORMAT_RTP;
		err = i2c_reg_write_byte_dt(&drv, REG_CONTROL3, control3);
	}
	if (!err) {
		err = i2c_reg_write_byte_dt(&drv, REG_OD_CLAMP, OD_CLAMP_VALUE);
	}
	if (!err) {
		err = i2c_reg_write_byte_dt(&drv, REG_RTP_INPUT, 0);
	}
	if (!err) {
		err = i2c_reg_write_byte_dt(&drv, REG_MODE, MODE_STANDBY | MODE_RTP);
	}
	if (err) {
		snprintk(diag, sizeof(diag), "configuration failed (%d)", err);
		LOG_ERR("DRV2605 %s", diag);
		return err;
	}

	standby = true;
	applied = 0;
	ready = true;
	snprintk(diag, sizeof(diag), "ok");
	LOG_INF("DRV2605%s ready: ERM open loop, RTP, full scale %u mV",
		STATUS_DEVICE_ID(status) == DEVICE_ID_DRV2605L ? "L" : "",
		CONFIG_AQUATAP_HAPTIC_FULL_SCALE_MV);
	return 0;
}

int haptic_set(uint8_t percent)
{
	uint8_t rtp;
	int err = 0;

	if (!ready) {
		return -ENODEV;
	}
	if (percent > 100U) {
		percent = 100U;
	}
	if (percent == applied) {
		return 0;
	}

	if (percent == 0U) {
		err = i2c_reg_write_byte_dt(&drv, REG_RTP_INPUT, 0);
		if (!err) {
			err = i2c_reg_write_byte_dt(&drv, REG_MODE, MODE_STANDBY | MODE_RTP);
			standby = (err == 0);
		}
	} else {
		rtp = (uint8_t)((percent * RTP_FULL_SCALE + 50U) / 100U);
		if (standby) {
			err = i2c_reg_write_byte_dt(&drv, REG_MODE, MODE_RTP);
			standby = (err != 0);
		}
		if (!err) {
			err = i2c_reg_write_byte_dt(&drv, REG_RTP_INPUT, rtp);
		}
	}

	if (err) {
		ready = false; /* the caller re-initializes */
		snprintk(diag, sizeof(diag), "write failed (%d), retrying", err);
		return err;
	}
	applied = percent;
	return 0;
}

bool haptic_ready(void)
{
	return ready;
}

const char *haptic_diag(void)
{
	return diag;
}
