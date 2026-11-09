/*
 * AquaTap firmware update supervision: running-image identity, trial image
 * acceptance (confirm or revert) and admission control for uploads over
 * MCUmgr SMP (downgrade and rollback-target protection).
 *
 * Only built with CONFIG_AQUATAP_FOTA (MCUboot + MCUmgr image management);
 * the inline stubs keep the plain bench build compiling.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AQUATAP_FW_UPDATE_H_
#define AQUATAP_FW_UPDATE_H_

#include <stdbool.h>
#include <stdint.h>

#include "fw_policy.h"

#ifdef __cplusplus
extern "C" {
#endif

struct fw_update_state {
	bool version_known;
	struct fw_version running;
	bool confirmed_at_boot;
	int swap_type_at_boot;		/* BOOT_SWAP_TYPE_* or negative errno */
	enum fw_accept_decision last_decision;
	bool confirmed_by_us;		/* this boot confirmed the image */
	bool upload_in_progress;
	uint32_t uploads_rejected;
};

#if defined(CONFIG_AQUATAP_FOTA)

/* Reads the running image header into *v. Returns 0 on success. */
int fw_update_read_running_version(struct fw_version *v);

/* Registers the MCUmgr hooks and records the boot-time image state. */
int fw_update_init(void);

/* Starts the periodic trial-image acceptance evaluation. */
void fw_update_start(void);

const struct fw_update_state *fw_update_get_state(void);

#else /* !CONFIG_AQUATAP_FOTA */

static inline int fw_update_read_running_version(struct fw_version *v)
{
	(void)v;
	return -1;
}

static inline int fw_update_init(void)
{
	return 0;
}

static inline void fw_update_start(void)
{
}

#endif /* CONFIG_AQUATAP_FOTA */

#ifdef __cplusplus
}
#endif

#endif /* AQUATAP_FW_UPDATE_H_ */
