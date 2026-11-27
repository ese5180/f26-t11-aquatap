#pragma once
#include <stdbool.h>

#if defined(CONFIG_AQUATAP_FLEET_DEMO)
void fleet_alert_changed(bool enabled);
void fleet_poll(void);
#else
static inline void fleet_alert_changed(bool enabled) { (void)enabled; }
static inline void fleet_poll(void) {}
#endif

#if defined(CONFIG_AQUATAP_FLEET_DEMO) && defined(CONFIG_AQUATAP_SWIM)
/* fleet_swim.c: AquaTap product metrics for the next heartbeat. */
void fleet_swim_collect_metrics(void);
#else
static inline void fleet_swim_collect_metrics(void) {}
#endif
