/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Stage 1 system state machine: clock/workout timer, gym HR recovery alert,
 * undocked anti-loss alert, skin-temp anomaly detection, and minute-history
 * accumulator. Pure portable C11.
 */

#ifndef DYAD_STATE_H_
#define DYAD_STATE_H_

#include <stdbool.h>
#include <stdint.h>

#include "dyad_proto.h"
#include "haptics_guard.h"

typedef struct {
	/* Clock & workout */
	uint32_t unix_ts;
	int16_t  tz_offset_min;
	bool     workout_running;
	bool     workout_paused;
	uint32_t workout_sec;

	/* Configurable thresholds (Opcode 0x04) */
	uint8_t  max_hr_bpm;
	uint8_t  recovery_hr_bpm;  /* 0 = disabled */
	uint8_t  lost_alert_sec;   /* Default 5s; 0 = disabled */

	/* Gym inter-set recovery edge tracker & high-HR buzz cooldown */
	bool     recovery_armed;          /* Armed once HR exceeds recovery_hr_bpm + 5 */
	uint8_t  high_hr_buzz_cooldown_s; /* Prevents spamming motor every 1s at high HR */

	/* Hall dock & BLE anti-loss state */
	bool     hall_docked;
	uint8_t  ble_conn_count;
	bool     ble_was_connected_undocked;
	uint16_t undocked_disconn_sec;
	bool     lost_alert_fired;
	uint8_t  last_screen_batt;
	uint8_t  last_screen_hall;

	/* Skin temperature baseline for anomaly check */
	int16_t  skin_temp_baseline_x100;
	bool     skin_temp_baseline_valid;
	uint16_t skin_temp_worn_sec;
	uint16_t skin_temp_off_sec;

	/* HW P0-5: TMP117 thermal-rise guard after sustained motor buzz (> 1.0 s) */
	uint16_t motor_heat_accum_ms;
	uint8_t  tmp117_motor_mask_sec;

	/* Active alert latch (cleared automatically or after hold) */
	dyad_alert_code_t active_alert;
	uint8_t           alert_hold_sec;

	/* Debug streaming toggle (Opcode 0x07) */
	bool     raw_ppg_stream_en;

	/* Minute-level history aggregator */
	uint8_t  min_sec_counter;
	uint32_t min_hr_sum;
	uint8_t  min_hr_valid_sec;
	uint8_t  min_hr_min;
	uint8_t  min_hr_max;
	uint32_t min_rmssd_sum;
	uint8_t  min_rmssd_cnt;
	int32_t  min_temp_sum;
	uint8_t  min_temp_cnt;
} dyad_state_t;

typedef struct {
	bool     worn;
	uint8_t  hr_bpm;
	uint8_t  hr_conf;
	uint8_t  hr_zone;
	uint16_t hrv_rmssd_x10;
	uint8_t  base_batt;
	bool     charging;
	uint32_t steps_today;
	int16_t  skin_temp_x100;
	uint16_t elev_gain_dm;
	bool     vbus_present; /* Arch 1 bottom direct charging dock VBUS_DET (C11 zero-init compat) */
} dyad_tick_input_t;

typedef struct {
	dyad_telemetry_t telemetry;
	haptic_pattern_t trigger_haptic; /* HAPTIC_PAT_NONE if no vibration needed */
	bool             history_ready;  /* True once per 60s when minute record closes */
	dyad_history_record_t history_rec;
} dyad_tick_output_t;

void dyad_state_init(dyad_state_t *st, uint32_t initial_unix_ts);

/**
 * Notify state machine of debounced Hall sensor change.
 * Returns haptic pattern to play (short confirm on dock).
 */
haptic_pattern_t dyad_state_on_hall_change(dyad_state_t *st, bool docked);

/**
 * Notify state machine of active BLE connection count change (0..2).
 */
void dyad_state_on_ble_conn_change(dyad_state_t *st, uint8_t active_conns);

/**
 * Record active vibration motor ON duration (ms) for HW P0-5 thermal guard.
 * When single or cumulative back-to-back motor ON time exceeds 1000 ms (> 1.0 s),
 * arms a 60 s TMP117 thermal-rise masking window suppressing false skin-temp
 * anomaly alerts and heated temperature samples from minute history.
 */
void dyad_state_on_motor_run(dyad_state_t *st, uint16_t active_ms);

/**
 * Apply a parsed Control Point (0x0002) command to state machine.
 * Sets *out_haptic if command requests immediate vibration.
 * Sets *out_hist_from / *out_hist_req if Opcode 0x05 requested history sync.
 * Sets *out_hist_ack_id / *out_hist_ack if Opcode 0x06 ACKed history.
 */
dyad_ctrl_status_t dyad_state_apply_cmd(dyad_state_t *st, const dyad_ctrl_cmd_t *cmd,
					haptic_pattern_t *out_haptic,
					bool *out_hist_req, uint32_t *out_hist_from,
					bool *out_hist_ack, uint32_t *out_hist_ack_id);

/**
 * Advance 1 Hz state tick: updates unix_ts, workout_sec, alerts (high HR,
 * low battery, skin temp anomaly, gym HR recovery, undocked anti-loss),
 * builds 24B telemetry struct, and emits 16B minute history every 60 ticks.
 */
void dyad_state_tick_1hz(dyad_state_t *st, const dyad_tick_input_t *in,
			 uint16_t steps_in_min, int16_t elev_delta_dm,
			 dyad_tick_output_t *out);

#endif /* DYAD_STATE_H_ */
