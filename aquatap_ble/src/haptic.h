/*
 * DRV2605L haptic driver (Adafruit #2305 breakout) on the XIAO's D4/D5 I2C
 * bus, driving an ERM vibration disc (Adafruit #1201) in open-loop
 * real-time playback (RTP): the firmware sets the motor strength directly,
 * so the swim cue patterns are timed by swim_policy.c, not by the chip's
 * effect library. The chip idles in software standby while the motor is off.
 *
 * One caller (the swim thread).
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AQUATAP_HAPTIC_H_
#define AQUATAP_HAPTIC_H_

#include <stdbool.h>
#include <stdint.h>

/* Probes the device ID and configures ERM open loop, RTP, standby.
 * Returns 0, -ENODEV when no DRV2605/DRV2605L answers, or an I2C error.
 */
int haptic_init(void);

/* Motor strength 0..100 % of the configured full-scale voltage
 * (CONFIG_AQUATAP_HAPTIC_FULL_SCALE_MV). 0 stops the motor and enters
 * standby. Writes only on a change.
 */
int haptic_set(uint8_t percent);

bool haptic_ready(void);

/* One-line state for the status log: "ok", or why not, with a scan of the
 * D4/D5 bus when nothing answers at 0x5A.
 */
const char *haptic_diag(void);

#endif /* AQUATAP_HAPTIC_H_ */
