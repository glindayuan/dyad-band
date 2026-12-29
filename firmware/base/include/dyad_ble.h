/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Dual-link BLE peripheral stack (CONFIG_BT_MAX_CONN=2):
 *   - Standard SIG HRS (0x180D / 0x2A37 + 0x2A38) with Sensor Contact + RR-Intervals
 *   - Standard SIG BAS (0x180F / 0x2A19)
 *   - Standard SIG DIS (0x180A)
 *   - Custom Dyad Service (7A42xxxx-8F1C-4B6E-9D2A-31E509C8B401):
 *       0x0001 Live Telemetry (24B Notify + Read)
 *       0x0002 Control Point  (Write + Indicate)
 *       0x0003 History Stream (Notify, 16B records + CRC16)
 *       0x0004 Raw PPG Stream (Notify, 25Hz PPG + 3-axis accel)
 *       0x0005 POST Summary   (28B Read for zero-friction nRF Connect bring-up)
 */

#ifndef DYAD_BLE_H_
#define DYAD_BLE_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "dyad_proto.h"

typedef struct {
	void (*on_conn_count_changed)(uint8_t active_conns);
	dyad_ctrl_status_t (*on_ctrl_cmd)(const dyad_ctrl_cmd_t *cmd, uint32_t *detail_out);
} dyad_ble_callbacks_t;

int dyad_ble_init(const dyad_ble_callbacks_t *cbs);
int dyad_ble_set_advertising(bool enable);
int dyad_ble_disconnect_all(void);
uint8_t dyad_ble_conn_count(void);

/* Update & notify characteristics */
int dyad_ble_notify_telemetry(const dyad_telemetry_t *tel);
int dyad_ble_notify_hrs(uint16_t hr_bpm, bool sensor_contact,
			const uint16_t *rr_ms_list, uint8_t rr_count);
int dyad_ble_update_battery(uint8_t battery_pct);
int dyad_ble_notify_history_batch(const uint8_t *pkt, size_t len);
int dyad_ble_notify_raw_ppg(const uint8_t *pkt, size_t len);
void dyad_ble_set_post_diag(const dyad_post_wire_t *post_wire);

bool dyad_ble_raw_ppg_subscribed(void);
bool dyad_ble_history_subscribed(void);
uint16_t dyad_ble_min_payload_mtu(void);
uint16_t dyad_ble_history_payload_mtu(void);
uint16_t dyad_ble_raw_ppg_payload_mtu(void);

#endif /* DYAD_BLE_H_ */
