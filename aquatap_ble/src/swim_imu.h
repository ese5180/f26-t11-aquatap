/* SPDX-License-Identifier: Apache-2.0 */
#ifndef AQUATAP_SWIM_IMU_H_
#define AQUATAP_SWIM_IMU_H_
#include <stdbool.h>
#include <stdint.h>

struct swim_imu_status {
	bool ready;
	bool valid;
	int error;
	int32_t accel_mg[3];
	int32_t gyro_mdps[3];
	uint32_t samples;
	uint32_t errors;
	uint32_t stroke_candidates;
	uint32_t turn_candidates;
	uint16_t rate_x10;
	uint32_t age_ms;
};

#if defined(CONFIG_AQUATAP_SWIM_IMU)
int swim_imu_init(bool safe_mode);
bool swim_imu_ready(void);
void swim_imu_start(void);
void swim_imu_get_status(struct swim_imu_status *out);
void swim_imu_new_session(void);
#else
static inline int swim_imu_init(bool safe_mode) { (void)safe_mode; return 0; }
static inline bool swim_imu_ready(void) { return true; }
static inline void swim_imu_start(void) { }
static inline void swim_imu_get_status(struct swim_imu_status *out) { *out = (struct swim_imu_status){0}; }
static inline void swim_imu_new_session(void) { }
#endif
#endif
