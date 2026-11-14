/* SPDX-License-Identifier: Apache-2.0 */
#ifndef AQUATAP_IMU_DEMO_H_
#define AQUATAP_IMU_DEMO_H_
#include <stdbool.h>

#if defined(CONFIG_AQUATAP_IMU_DEMO)
int imu_demo_init(bool safe_mode);
bool imu_demo_ready(void);
void imu_demo_start(void);
#else
static inline int imu_demo_init(bool safe_mode) { (void)safe_mode; return 0; }
static inline bool imu_demo_ready(void) { return true; }
static inline void imu_demo_start(void) { }
#endif

#endif
