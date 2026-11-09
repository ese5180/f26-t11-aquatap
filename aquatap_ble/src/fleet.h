#pragma once
#include <stdbool.h>

#if defined(CONFIG_AQUATAP_FLEET_DEMO)
void fleet_alert_changed(bool enabled);
void fleet_poll(void);
#else
static inline void fleet_alert_changed(bool enabled) { (void)enabled; }
static inline void fleet_poll(void) {}
#endif
