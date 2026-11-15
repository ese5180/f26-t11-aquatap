/*
 * AquaTap BLE peripheral: advertising, GATT services (IAS alert output,
 * BAS, HRS, CTS, DIS, vendor service, Memfault MDS when enabled), pairing
 * callbacks and the controller liveness probe.
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef AQUATAP_BLE_PERIPHERAL_H_
#define AQUATAP_BLE_PERIPHERAL_H_

#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Enables Bluetooth, loads settings (bonds, identity) and starts connectable
 * advertising. In safe mode the advertised name is suffixed so the operator
 * can tell, and the simulated demo services stay quiet.
 * Returns 0 on success.
 */
int ble_peripheral_init(bool safe_mode);

/* True once advertising has been started successfully at least once. */
bool ble_peripheral_is_ready(void);

/* True once a central has connected during this boot. */
bool ble_peripheral_connected_once(void);

/* True while a central is connected. */
bool ble_peripheral_is_connected(void);

/* Requests a serialized advertising change. Idle is acknowledged only after
 * slow connectable advertising starts successfully. A connection clears it.
 */
void ble_peripheral_set_idle(bool idle);
bool ble_peripheral_idle_ready(void);

/*
 * One pass of the demo's periodic work (simulated battery / heart rate /
 * time notifications). Call about once per second from the main loop.
 */
void ble_peripheral_periodic(void);

/*
 * Controller liveness probe: a synchronous HCI command that must be answered
 * by the link layer. Returns 0 when the controller answered.
 */
int ble_peripheral_probe(void);

#ifdef __cplusplus
}
#endif

#endif /* AQUATAP_BLE_PERIPHERAL_H_ */
