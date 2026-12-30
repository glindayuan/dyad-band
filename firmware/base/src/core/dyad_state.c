/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "dyad_state.h"
#include "dyad_config.h"
#include "tmp117_core.h"

#include <stdlib.h>
#include <string.h>

#define ALERT_HOLD_SECONDS         5U
#define HIGH_HR_BUZZ_COOLDOWN_SEC  15U
#define RECOVERY_ARM_HYST_BPM      5U
#define SKIN_TEMP_WARMUP_SEC       60U   /* Allow TMP117 thermal equilibration on donning */
#define SKIN_TEMP_RESET_OFF_SEC    300U  /* Clear baseline after 5 min off-wrist */
#define SKIN_TEMP_ANOMALY_DELTA    150   /* +/- 1.50 C deviation from settled baseline */
#define SKIN_TEMP_WORN_MIN_X100    2600  /* 26.00 C */
#define SKIN_TEMP_WORN_MAX_X100    3950  /* 39.50 C */
#define MOTOR_HEAT_DECAY_MS_PER_S  200U  /* Sub-second buzzes decay within 2 s */

void dyad_state_init(dyad_state_t *st, uint32_t initial_unix_ts)
{
	if (st == NULL) {
		return;
	}
	memset(st, 0, sizeof(*st));
	st->unix_ts         = initial_unix_ts;
	st->max_hr_bpm      = DYAD_DEFAULT_MAX_HR_BPM;
	st->recovery_hr_bpm = DYAD_DEFAULT_RECOVERY_HR_BPM;
	st->lost_alert_sec  = DYAD_DEFAULT_LOST_ALERT_SEC;
	st->min_hr_min      = 0xFFU;
}

haptic_pattern_t dyad_state_on_hall_change(dyad_state_t *st, bool docked)
{
	if (st == NULL) {
		return HAPTIC_PAT_NONE;
	}

	bool prev = st->hall_docked;
	st->hall_docked = docked;

	if (docked) {
		/* Docking resets undocked anti-loss watchdog */
		st->undocked_disconn_sec       = 0U;
		st->lost_alert_fired           = false;
		st->ble_was_connected_undocked = false;
		if (!prev) {
			/* CPL-05/06: short 80ms vibration confirming magnetic lock-in */
			return HAPTIC_PAT_SHORT_CONFIRM;
		}
	} else {
		/* Undocked: track if BLE is already connected so later drop arms anti-loss */
		st->undocked_disconn_sec = 0U;
		st->lost_alert_fired     = false;
		if (st->ble_conn_count > 0U) {
			st->ble_was_connected_undocked = true;
		}
	}

	return HAPTIC_PAT_NONE;
}

void dyad_state_on_ble_conn_change(dyad_state_t *st, uint8_t active_conns)
{
	if (st == NULL) {
		return;
	}
	st->ble_conn_count = active_conns;
	if (active_conns > 0U) {
		st->undocked_disconn_sec = 0U;
		st->lost_alert_fired     = false;
		if (!st->hall_docked) {
			st->ble_was_connected_undocked = true;
		}
	}
}

void dyad_state_on_motor_run(dyad_state_t *st, uint16_t active_ms)
{
	if ((st == NULL) || (active_ms == 0U)) {
		return;
	}
	uint32_t sum = (uint32_t)st->motor_heat_accum_ms + (uint32_t)active_ms;
	st->motor_heat_accum_ms = (sum > UINT16_MAX) ? UINT16_MAX : (uint16_t)sum;
	if (st->motor_heat_accum_ms > DYAD_MOTOR_TMP_MASK_THRESH_MS) {
		st->tmp117_motor_mask_sec = DYAD_MOTOR_TMP_MASK_HOLD_SEC;
		st->motor_heat_accum_ms   = 0U;
	}
}

dyad_ctrl_status_t dyad_state_apply_cmd(dyad_state_t *st, const dyad_ctrl_cmd_t *cmd,
					haptic_pattern_t *out_haptic,
					bool *out_hist_req, uint32_t *out_hist_from,
					bool *out_hist_ack, uint32_t *out_hist_ack_id)
{
	if (out_haptic != NULL) {
		*out_haptic = HAPTIC_PAT_NONE;
	}
	if (out_hist_req != NULL) {
		*out_hist_req = false;
	}
	if (out_hist_ack != NULL) {
		*out_hist_ack = false;
	}
	if ((st == NULL) || (cmd == NULL)) {
		return DYAD_RSP_ERR_ARG;
	}

	switch (cmd->opcode) {
	case DYAD_OP_SYNC_TIME:
		st->unix_ts       = cmd->payload.sync_time.unix_ts;
		st->tz_offset_min = cmd->payload.sync_time.tz_offset_min;
		return DYAD_RSP_OK;

	case DYAD_OP_WORKOUT_CTRL:
		switch (cmd->payload.workout.action) {
		case DYAD_WORKOUT_STOP:
			st->workout_running = false;
			st->workout_paused  = false;
			st->workout_sec     = 0U;
			st->recovery_armed  = false;
			return DYAD_RSP_OK;
		case DYAD_WORKOUT_START:
			st->workout_running = true;
			st->workout_paused  = false;
			st->workout_sec     = 0U;
			st->recovery_armed  = false;
			if (out_haptic != NULL) {
				*out_haptic = HAPTIC_PAT_SHORT_CONFIRM;
			}
			return DYAD_RSP_OK;
		case DYAD_WORKOUT_PAUSE_RESUME:
			if (!st->workout_running) {
				return DYAD_RSP_ERR_ARG;
			}
			st->workout_paused = !st->workout_paused;
			return DYAD_RSP_OK;
		default:
			return DYAD_RSP_ERR_ARG;
		}

	case DYAD_OP_VIBRATE:
		if (out_haptic != NULL) {
			*out_haptic = (haptic_pattern_t)cmd->payload.vibrate.pattern;
		}
		return DYAD_RSP_OK;

	case DYAD_OP_SET_THRESHOLDS:
		st->max_hr_bpm      = cmd->payload.thresholds.max_hr_bpm;
		st->recovery_hr_bpm = cmd->payload.thresholds.recovery_hr_bpm;
		st->lost_alert_sec  = cmd->payload.thresholds.lost_alert_sec;
		st->recovery_armed  = false;
		return DYAD_RSP_OK;

	case DYAD_OP_HIST_SYNC_REQ:
		if (out_hist_req != NULL) {
			*out_hist_req = true;
		}
		if (out_hist_from != NULL) {
			*out_hist_from = cmd->payload.hist_req.from_record_id;
		}
		return DYAD_RSP_OK;

	case DYAD_OP_HIST_SYNC_ACK:
		if (out_hist_ack != NULL) {
			*out_hist_ack = true;
		}
		if (out_hist_ack_id != NULL) {
			*out_hist_ack_id = cmd->payload.hist_ack.acked_record_id;
		}
		return DYAD_RSP_OK;

	case DYAD_OP_PPG_DEBUG_CTRL:
		st->raw_ppg_stream_en = cmd->payload.ppg_debug.enable;
		return DYAD_RSP_OK;

	case DYAD_OP_SCREEN_STATUS:
		st->last_screen_batt = cmd->payload.screen_status.screen_batt;
		st->last_screen_hall = cmd->payload.screen_status.hall_state;
		return DYAD_RSP_OK;

	case DYAD_OP_BENCH_DIAG:
		/* Handled at application layer after ACK */
		return DYAD_RSP_OK;

	default:
		return DYAD_RSP_ERR_UNKNOWN_OP;
	}
}

void dyad_state_tick_1hz(dyad_state_t *st, const dyad_tick_input_t *in,
			 uint16_t steps_in_min, int16_t elev_delta_dm,
			 dyad_tick_output_t *out)
{
	if ((st == NULL) || (in == NULL) || (out == NULL)) {
		return;
	}

	memset(out, 0, sizeof(*out));
	out->trigger_haptic = HAPTIC_PAT_NONE;

	st->unix_ts++;
	if (st->workout_running && (!st->workout_paused)) {
		st->workout_sec++;
	}

	/* Decay latched transient alert */
	if (st->alert_hold_sec > 0U) {
		st->alert_hold_sec--;
		if (st->alert_hold_sec == 0U) {
			st->active_alert = DYAD_ALERT_NONE;
		}
	}

	/*
	 * Arch 1 bottom direct charging guard:
	 * Seated on dock (vbus_present) or actively charging (charging) — including
	 * docked+charging (ver_flags=0x16) and full-on-dock (PWR_CHG_FULL) — forces
	 * effective worn state to false, suppresses false alerts/anti-loss vibration,
	 * and blocks TP4057 charging heat from polluting TMP117 minute history.
	 */
	const bool on_charger          = in->vbus_present || in->charging;
	const bool eff_worn            = in->worn && (!on_charger);
	const bool tmp117_motor_masked = (st->tmp117_motor_mask_sec > 0U);

	/* ---- 1. Undocked anti-loss alert (PROJECT_CHARTER / CPL-05/06) ---- */
	if (on_charger) {
		st->undocked_disconn_sec = 0U;
		st->lost_alert_fired     = false;
		st->recovery_armed       = false;
		if (st->active_alert == DYAD_ALERT_UNDOCKED_LOST) {
			st->active_alert   = DYAD_ALERT_NONE;
			st->alert_hold_sec = 0U;
		}
	} else if ((!st->hall_docked) && st->ble_was_connected_undocked &&
		   (st->ble_conn_count == 0U) && (st->lost_alert_sec > 0U)) {
		if (st->undocked_disconn_sec < UINT16_MAX) {
			st->undocked_disconn_sec++;
		}
		if ((!st->lost_alert_fired) && (st->undocked_disconn_sec >= st->lost_alert_sec)) {
			st->lost_alert_fired = true;
			st->active_alert     = DYAD_ALERT_UNDOCKED_LOST;
			st->alert_hold_sec   = ALERT_HOLD_SECONDS;
			out->trigger_haptic  = HAPTIC_PAT_DOUBLE_ALERT;
		}
	} else if ((st->ble_conn_count > 0U) || (st->lost_alert_sec == 0U)) {
		st->undocked_disconn_sec = 0U;
	}

	/* ---- 2. Gym inter-set HR recovery alert (PROJECT_CHARTER / CPL-05) ---- */
	if (eff_worn && (st->recovery_hr_bpm > 0U) && (in->hr_bpm > 0U) && (in->hr_conf >= 50U)) {
		uint16_t arm_thresh = (uint16_t)st->recovery_hr_bpm + RECOVERY_ARM_HYST_BPM;
		if ((uint16_t)in->hr_bpm >= arm_thresh) {
			st->recovery_armed = true;
		} else if (st->recovery_armed && (in->hr_bpm <= st->recovery_hr_bpm)) {
			st->recovery_armed = false;
			st->active_alert   = DYAD_ALERT_HR_RECOVERY_DONE;
			st->alert_hold_sec = ALERT_HOLD_SECONDS;
			if (out->trigger_haptic == HAPTIC_PAT_NONE) {
				out->trigger_haptic = HAPTIC_PAT_RECOVERY_OK;
			}
		}
	}

	/* ---- 3. High HR threshold alert (with motor cooldown to avoid 1 Hz spam) ---- */
	if (st->high_hr_buzz_cooldown_s > 0U) {
		st->high_hr_buzz_cooldown_s--;
	}

	bool high_hr_now = eff_worn && (st->max_hr_bpm > 0U) &&
			   (in->hr_bpm >= st->max_hr_bpm) && (in->hr_conf >= 50U);
	if (high_hr_now) {
		if ((st->high_hr_buzz_cooldown_s == 0U) &&
		    (out->trigger_haptic == HAPTIC_PAT_NONE)) {
			out->trigger_haptic = HAPTIC_PAT_LONG_ALERT;
			st->high_hr_buzz_cooldown_s = HIGH_HR_BUZZ_COOLDOWN_SEC;
		}
	} else if (eff_worn && (st->max_hr_bpm > 5U) &&
		   (in->hr_bpm <= (uint8_t)(st->max_hr_bpm - 5U))) {
		/* Hysteresis release once HR drops 5 BPM below limit */
		st->high_hr_buzz_cooldown_s = 0U;
	}

	/* ---- 3b. Skin temperature thermal-equilibration baseline & anomaly ---- */
	bool skin_temp_anomaly = false;
	if (eff_worn && (!tmp117_motor_masked) && (in->skin_temp_x100 != TMP117_TEMP_UNAVAILABLE)) {
		st->skin_temp_off_sec = 0U;
		if (st->skin_temp_worn_sec < UINT16_MAX) {
			st->skin_temp_worn_sec++;
		}

		if (!st->skin_temp_baseline_valid) {
			st->skin_temp_baseline_x100  = in->skin_temp_x100;
			st->skin_temp_baseline_valid = true;
		} else if (st->skin_temp_worn_sec <= SKIN_TEMP_WARMUP_SEC) {
			/* Rapid EMA tracks wrist warm-up without false-triggering */
			st->skin_temp_baseline_x100 = (int16_t)(
				(((int32_t)st->skin_temp_baseline_x100 * 7) +
				 (int32_t)in->skin_temp_x100) / 8);
			if (in->skin_temp_x100 > SKIN_TEMP_WORN_MAX_X100) {
				skin_temp_anomaly = true;
			}
		} else {
			int32_t diff = (int32_t)in->skin_temp_x100 -
				       (int32_t)st->skin_temp_baseline_x100;
			if ((abs(diff) >= SKIN_TEMP_ANOMALY_DELTA) ||
			    (in->skin_temp_x100 < SKIN_TEMP_WORN_MIN_X100) ||
			    (in->skin_temp_x100 > SKIN_TEMP_WORN_MAX_X100)) {
				skin_temp_anomaly = true;
			}
			/* Always apply ultra-slow drift tracking so baseline never locks forever */
			st->skin_temp_baseline_x100 = (int16_t)(
				(((int32_t)st->skin_temp_baseline_x100 * 127) +
				 (int32_t)in->skin_temp_x100) / 128);
		}
	} else if (!eff_worn) {
		st->skin_temp_worn_sec = 0U;
		if (st->skin_temp_off_sec < UINT16_MAX) {
			st->skin_temp_off_sec++;
		}
		if (st->skin_temp_off_sec >= SKIN_TEMP_RESET_OFF_SEC) {
			st->skin_temp_baseline_valid = false;
		}
	}

	/* Priority arbitration for live telemetry alert_code */
	dyad_alert_code_t live_alert = st->active_alert;
	if (high_hr_now) {
		live_alert = DYAD_ALERT_HR_HIGH;
	} else if ((!on_charger) && (in->base_batt < DYAD_LOW_BATT_ALERT_PCT)) {
		if (live_alert == DYAD_ALERT_NONE) {
			live_alert = DYAD_ALERT_LOW_BATTERY;
		}
	} else if (skin_temp_anomaly) {
		if (live_alert == DYAD_ALERT_NONE) {
			live_alert = DYAD_ALERT_SKIN_TEMP_ANOMALY;
		}
	}

	/* ---- 4. Build 24B CPL-05 telemetry ---- */
	out->telemetry.proto_ver      = DYAD_PROTO_VERSION;
	out->telemetry.worn           = eff_worn;
	out->telemetry.hall_docked    = st->hall_docked;
	out->telemetry.charging       = in->charging;
	out->telemetry.workout_active = st->workout_running && (!st->workout_paused);
	out->telemetry.hr_bpm         = eff_worn ? in->hr_bpm : 0U;
	out->telemetry.hr_conf        = eff_worn ? in->hr_conf : 0U;
	out->telemetry.base_batt      = in->base_batt;
	out->telemetry.hrv_rmssd      = eff_worn ? in->hrv_rmssd_x10 : 0U;
	out->telemetry.steps_today    = in->steps_today;
	out->telemetry.workout_sec    = st->workout_sec;
	out->telemetry.unix_ts        = st->unix_ts;
	out->telemetry.hr_zone        = eff_worn ? in->hr_zone : 0U;
	out->telemetry.alert_code     = (uint8_t)live_alert;
	out->telemetry.skin_temp_x100 = in->skin_temp_x100;
	out->telemetry.elev_gain_dm   = in->elev_gain_dm;

	/* ---- 5. Minute-level 16B offline history accumulator ---- */
	if (eff_worn && (in->hr_bpm > 0U)) {
		st->min_hr_sum += in->hr_bpm;
		st->min_hr_valid_sec++;
		if (in->hr_bpm < st->min_hr_min) {
			st->min_hr_min = in->hr_bpm;
		}
		if (in->hr_bpm > st->min_hr_max) {
			st->min_hr_max = in->hr_bpm;
		}
		if (in->hrv_rmssd_x10 > 0U) {
			st->min_rmssd_sum += in->hrv_rmssd_x10;
			st->min_rmssd_cnt++;
		}
	}

	if ((!on_charger) && (!tmp117_motor_masked) &&
	    (in->skin_temp_x100 != TMP117_TEMP_UNAVAILABLE)) {
		st->min_temp_sum += (int32_t)in->skin_temp_x100;
		st->min_temp_cnt++;
	}

	st->min_sec_counter++;
	if (st->min_sec_counter >= DYAD_HISTORY_INTERVAL_SEC) {
		out->history_ready            = true;
		out->history_rec.unix_ts      = st->unix_ts;
		out->history_rec.steps_in_min = steps_in_min;
		if (st->min_temp_cnt > 0U) {
			int32_t avg_t = st->min_temp_sum / (int32_t)st->min_temp_cnt;
			out->history_rec.skin_temp_x100 = (int16_t)avg_t;
		} else {
			out->history_rec.skin_temp_x100 = TMP117_TEMP_UNAVAILABLE;
		}
		out->history_rec.elev_delta_dm  = elev_delta_dm;

		if (st->min_hr_valid_sec > 0U) {
			out->history_rec.avg_hr = (uint8_t)((st->min_hr_sum +
							     (st->min_hr_valid_sec / 2U)) /
							    st->min_hr_valid_sec);
			out->history_rec.min_hr = st->min_hr_min;
			out->history_rec.max_hr = st->min_hr_max;
			out->history_rec.valid_pct =
				(uint8_t)(((uint32_t)st->min_hr_valid_sec * 100U) /
					  DYAD_HISTORY_INTERVAL_SEC);
		} else {
			out->history_rec.avg_hr    = 0U;
			out->history_rec.min_hr    = 0U;
			out->history_rec.max_hr    = 0U;
			out->history_rec.valid_pct = 0U;
		}

		if (st->min_rmssd_cnt > 0U) {
			out->history_rec.rmssd_x10 = (uint16_t)(st->min_rmssd_sum / st->min_rmssd_cnt);
		} else {
			out->history_rec.rmssd_x10 = 0U;
		}

		/* Reset minute accumulators */
		st->min_sec_counter  = 0U;
		st->min_hr_sum       = 0U;
		st->min_hr_valid_sec = 0U;
		st->min_hr_min       = 0xFFU;
		st->min_hr_max       = 0U;
		st->min_rmssd_sum    = 0U;
		st->min_rmssd_cnt    = 0U;
		st->min_temp_sum     = 0;
		st->min_temp_cnt     = 0U;
	}

	/* Decay HW P0-5 motor Joule-heat accumulator & 60 s TMP117 thermal mask */
	if (st->tmp117_motor_mask_sec > 0U) {
		st->tmp117_motor_mask_sec--;
	}
	if (st->motor_heat_accum_ms > MOTOR_HEAT_DECAY_MS_PER_S) {
		st->motor_heat_accum_ms = (uint16_t)(st->motor_heat_accum_ms -
						     MOTOR_HEAT_DECAY_MS_PER_S);
	} else {
		st->motor_heat_accum_ms = 0U;
	}
}
