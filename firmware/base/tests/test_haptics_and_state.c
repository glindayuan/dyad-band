/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "dyad_config.h"
#include "dyad_state.h"
#include "haptics_guard.h"
#include "pwr_battery.h"
#include "tmp117_core.h"
#include "test_framework.h"

#include <limits.h>

static void test_motor_75pct_hard_safety_clamp(void)
{
	/* 0827 motor is rated 3.3V on 4.2V VBAT -> MUST NEVER exceed 75% duty */
	EXPECT_EQ(haptics_clamp_duty_pct(0U), 0U);
	EXPECT_EQ(haptics_clamp_duty_pct(50U), 50U);
	EXPECT_EQ(haptics_clamp_duty_pct(75U), 75U);
	EXPECT_EQ(haptics_clamp_duty_pct(76U), 75U);
	EXPECT_EQ(haptics_clamp_duty_pct(100U), 75U);
	EXPECT_EQ(haptics_clamp_duty_pct(255U), 75U);
	EXPECT_EQ(haptics_clamp_duty_pct(UINT32_MAX), 75U);

	const uint32_t period_ns = 5000000UL; /* 5 ms (200 Hz) */
	const uint32_t max_pulse = 3750000UL; /* 75% of 5 ms */
	EXPECT_EQ(haptics_duty_to_pulse_ns(0U, period_ns), 0UL);
	EXPECT_EQ(haptics_duty_to_pulse_ns(50U, period_ns), 2500000UL);
	EXPECT_EQ(haptics_duty_to_pulse_ns(75U, period_ns), max_pulse);
	EXPECT_EQ(haptics_duty_to_pulse_ns(100U, period_ns), max_pulse);

	/* Walk every predefined haptic pattern -> every step <= 75%, ends cleanly at 0 */
	haptic_seq_t seq;
	haptics_seq_init(&seq);
	for (int p = HAPTIC_PAT_SHORT_CONFIRM; p <= HAPTIC_PAT_POST_CHIRP; p++) {
		uint8_t duty = 0xFFU;
		uint16_t dur = haptics_seq_start(&seq, (haptic_pattern_t)p, &duty);
		EXPECT_TRUE(dur > 0U);
		EXPECT_TRUE(duty <= DYAD_MOTOR_MAX_DUTY_PCT);

		int guard = 0;
		while (dur > 0U) {
			dur = haptics_seq_next(&seq, &duty);
			EXPECT_TRUE(duty <= DYAD_MOTOR_MAX_DUTY_PCT);
			guard++;
			EXPECT_TRUE(guard < 16);
		}
		EXPECT_EQ(duty, 0U);
		EXPECT_FALSE(seq.running);
	}
}

static void test_gym_interset_hr_recovery_alert(void)
{
	dyad_state_t st;
	dyad_state_init(&st, 1735370000UL);

	/* Configure recovery_hr_bpm = 115 via Opcode 0x04 */
	dyad_ctrl_cmd_t cmd;
	uint8_t raw[] = { 0x04, 0x01, 190U, 115U, 5U };
	EXPECT_EQ(dyad_ctrl_parse(raw, sizeof(raw), &cmd), DYAD_RSP_OK);
	EXPECT_EQ(dyad_state_apply_cmd(&st, &cmd, NULL, NULL, NULL, NULL, NULL), DYAD_RSP_OK);

	dyad_tick_input_t in = {
		.worn = true, .hr_bpm = 85U, .hr_conf = 90U, .hr_zone = 0U,
		.base_batt = 80U, .skin_temp_x100 = 3350,
	};
	dyad_tick_output_t out;

	/* 1. Resting at 85 BPM (below 115) BEFORE set must NOT false-trigger */
	dyad_state_tick_1hz(&st, &in, 0U, 0, &out);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);
	EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_NONE);

	/* 2. Lifting set raises HR to 140 BPM (>= 115 + 5) -> arms recovery detector */
	in.hr_bpm = 140U;
	dyad_state_tick_1hz(&st, &in, 0U, 0, &out);
	EXPECT_TRUE(st.recovery_armed);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);

	/* 3. Resting between sets: HR drops to 118 -> still above 115 */
	in.hr_bpm = 118U;
	dyad_state_tick_1hz(&st, &in, 0U, 0, &out);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);

	/* 4. HR hits 114 <= 115 -> FIRES alert 4 + recovery buzz, disarms */
	in.hr_bpm = 114U;
	dyad_state_tick_1hz(&st, &in, 0U, 0, &out);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_HR_RECOVERY_DONE);
	EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_RECOVERY_OK);
	EXPECT_FALSE(st.recovery_armed);

	/* 5. Continued rest at 105 BPM must NOT re-trigger vibration */
	in.hr_bpm = 105U;
	dyad_state_tick_1hz(&st, &in, 0U, 0, &out);
	EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_NONE);
}

static void test_undocked_anti_loss_and_hall_dock_confirm(void)
{
	dyad_state_t st;
	dyad_state_init(&st, 1000UL);

	/* Start docked -> Hall undock with active BLE connection -> BLE drops */
	EXPECT_EQ(dyad_state_on_hall_change(&st, true), HAPTIC_PAT_SHORT_CONFIRM);
	dyad_state_on_ble_conn_change(&st, 1U);
	EXPECT_EQ(dyad_state_on_hall_change(&st, false), HAPTIC_PAT_NONE);
	dyad_state_on_ble_conn_change(&st, 0U); /* Screen walked away / dropped */

	dyad_tick_input_t in = {
		.worn = true, .hr_bpm = 75U, .hr_conf = 90U,
		.base_batt = 80U, .skin_temp_x100 = 3350,
	};
	dyad_tick_output_t out;

	/* Seconds 1..4: waiting for lost_alert_sec = 5 */
	for (int s = 1; s <= 4; s++) {
		dyad_state_tick_1hz(&st, &in, 0U, 0, &out);
		EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);
		EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_NONE);
	}

	/* Second 5: fires anti-loss double-buzz + alert code 5 */
	dyad_state_tick_1hz(&st, &in, 0U, 0, &out);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_UNDOCKED_LOST);
	EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_DOUBLE_ALERT);

	/* Second 6: does not spam vibration again while latched */
	dyad_state_tick_1hz(&st, &in, 0U, 0, &out);
	EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_NONE);

	/* Docking back triggers short 80ms confirmation buzz & resets watchdog */
	EXPECT_EQ(dyad_state_on_hall_change(&st, true), HAPTIC_PAT_SHORT_CONFIRM);
	EXPECT_FALSE(st.lost_alert_fired);
}

static void test_minute_history_aggregation_and_alerts(void)
{
	dyad_state_t st;
	dyad_state_init(&st, 1735370000UL);

	/* Start workout */
	dyad_ctrl_cmd_t cmd;
	uint8_t wo_start[] = { 0x02, 0x01, DYAD_WORKOUT_START };
	EXPECT_EQ(dyad_ctrl_parse(wo_start, sizeof(wo_start), &cmd), DYAD_RSP_OK);
	haptic_pattern_t hap = HAPTIC_PAT_NONE;
	EXPECT_EQ(dyad_state_apply_cmd(&st, &cmd, &hap, NULL, NULL, NULL, NULL), DYAD_RSP_OK);
	EXPECT_EQ(hap, HAPTIC_PAT_SHORT_CONFIRM);

	dyad_tick_output_t out;
	for (int s = 0; s < 60; s++) {
		dyad_tick_input_t in = {
			.worn           = (s < 30), /* Worn 30/60s = 50% valid */
			.hr_bpm         = (uint8_t)(100 + s), /* 100..129 */
			.hr_conf        = 95U,
			.hr_zone        = 2U,
			.hrv_rmssd_x10  = 350U,
			.base_batt      = 75U,
			.charging       = false,
			.steps_today    = (uint32_t)(s * 2),
			.skin_temp_x100 = 3360,
			.elev_gain_dm   = 32U,
		};
		dyad_state_tick_1hz(&st, &in, (s == 59) ? 118U : 0U, (s == 59) ? 32 : 0, &out);
		if (s < 59) {
			EXPECT_FALSE(out.history_ready);
		}
	}

	EXPECT_TRUE(out.history_ready);
	EXPECT_EQ(out.telemetry.workout_sec, 60UL);
	EXPECT_EQ(out.history_rec.valid_pct, 50U);
	EXPECT_EQ(out.history_rec.min_hr, 100U);
	EXPECT_EQ(out.history_rec.max_hr, 129U);
	EXPECT_EQ(out.history_rec.avg_hr, 115U); /* mean(100..129) = 114.5 -> rounded 115 */
	EXPECT_EQ(out.history_rec.steps_in_min, 118U);
	EXPECT_EQ(out.history_rec.rmssd_x10, 350U);
	EXPECT_EQ(out.history_rec.elev_delta_dm, 32);

	/* Low battery alert (< 15%, not charging) */
	dyad_tick_input_t low_in = {
		.worn = false, .base_batt = 12U, .charging = false,
		.skin_temp_x100 = INT16_MIN,
	};
	dyad_state_tick_1hz(&st, &low_in, 0U, 0, &out);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_LOW_BATTERY);

	/* High HR alert */
	dyad_tick_input_t hi_in = {
		.worn = true, .hr_bpm = 190U, .hr_conf = 90U,
		.base_batt = 80U, .skin_temp_x100 = 3350,
	};
	dyad_state_tick_1hz(&st, &hi_in, 0U, 0, &out);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_HR_HIGH);
	EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_LONG_ALERT);
}

static void test_docked_and_vbus_charging_simultaneous(void)
{
	dyad_state_t st;
	dyad_state_init(&st, 1735371000UL);

	/* Configure HR recovery threshold & pre-arm recovery before placing on dock */
	dyad_ctrl_cmd_t cmd;
	uint8_t thr[] = { 0x04, 0x01, 185U, 115U, 5U };
	EXPECT_EQ(dyad_ctrl_parse(thr, sizeof(thr), &cmd), DYAD_RSP_OK);
	EXPECT_EQ(dyad_state_apply_cmd(&st, &cmd, NULL, NULL, NULL, NULL, NULL), DYAD_RSP_OK);

	/* Dock screen onto base (magnetic lock-in confirm) */
	EXPECT_EQ(dyad_state_on_hall_change(&st, true), HAPTIC_PAT_SHORT_CONFIRM);
	st.recovery_armed = true;

	/*
	 * Arch 1 docked + bottom VBUS charging simultaneously:
	 * Strong dock reflection simulates worn=true & high phantom HR (195 BPM),
	 * low battery (10%), and hot TP4057 skin_temp (42.00 C).
	 */
	dyad_tick_input_t in = {
		.worn           = true,
		.hr_bpm         = 195U,
		.hr_conf        = 96U,
		.hr_zone        = 5U,
		.hrv_rmssd_x10  = 420U,
		.base_batt      = 10U,
		.charging       = true,
		.vbus_present   = true,
		.steps_today    = 2500UL,
		.skin_temp_x100 = 4200,
		.elev_gain_dm   = 10U,
	};
	dyad_tick_output_t out;
	dyad_state_tick_1hz(&st, &in, 0U, 0, &out);

	uint8_t wire[DYAD_TELEMETRY_FRAME_LEN];
	EXPECT_EQ(dyad_telemetry_encode(&out.telemetry, wire), 0);

	/* CPL-05 ver_flags: ver=1 (0x10) | hall_docked (0x02) | charging (0x04) = 0x16, worn=0 */
	EXPECT_EQ(wire[0], 0x16U);
	EXPECT_FALSE(out.telemetry.worn);
	EXPECT_TRUE(out.telemetry.hall_docked);
	EXPECT_TRUE(out.telemetry.charging);
	EXPECT_EQ(out.telemetry.hr_bpm, 0U);
	EXPECT_EQ(out.telemetry.hr_conf, 0U);
	EXPECT_EQ(out.telemetry.hr_zone, 0U);
	EXPECT_EQ(out.telemetry.hrv_rmssd, 0U);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);
	EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_NONE);
	EXPECT_FALSE(st.recovery_armed);

	/* Drop phantom HR below recovery target while charging: still zero false buzz */
	in.hr_bpm = 100U;
	dyad_state_tick_1hz(&st, &in, 0U, 0, &out);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);
	EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_NONE);
	EXPECT_FALSE(out.telemetry.worn);
	EXPECT_EQ(out.telemetry.hr_bpm, 0U);
}

static void test_vbus_full_charge_suppresses_worn_and_temp_history(void)
{
	dyad_state_t st;
	dyad_state_init(&st, 1735372000UL);
	EXPECT_EQ(dyad_state_on_hall_change(&st, true), HAPTIC_PAT_SHORT_CONFIRM);

	/* Verify PWR_CHG_FULL corresponds to vbus_present=true, chrg_asserted=false */
	pwr_status_t pwr;
	pwr_status_update(&pwr, 2100, true, false);
	EXPECT_EQ(pwr.chg_state, PWR_CHG_FULL);
	EXPECT_TRUE(pwr.vbus_present);
	EXPECT_FALSE(pwr.low_battery);

	dyad_tick_output_t out;
	for (int s = 0; s < 60; s++) {
		dyad_tick_input_t in = {
			.worn           = true, /* Phantom optical reflection on dock */
			.hr_bpm         = 132U,
			.hr_conf        = 92U,
			.hr_zone        = 2U,
			.hrv_rmssd_x10  = 380U,
			.base_batt      = (s == 0) ? 10U : pwr.soc_pct, /* Verify low-batt masked too */
			.charging       = (pwr.chg_state == PWR_CHG_CHARGING), /* false in FULL */
			.vbus_present   = pwr.vbus_present,                    /* true on dock */
			.steps_today    = 1000UL,
			.skin_temp_x100 = 4150, /* 41.50 C TP4057 thermal soak */
			.elev_gain_dm   = 0U,
		};
		dyad_state_tick_1hz(&st, &in, 0U, 0, &out);

		EXPECT_FALSE(out.telemetry.worn);
		EXPECT_FALSE(out.telemetry.charging);
		EXPECT_TRUE(out.telemetry.hall_docked);
		EXPECT_EQ(out.telemetry.hr_bpm, 0U);
		EXPECT_EQ(out.telemetry.hr_conf, 0U);
		EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);
		EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_NONE);
	}

	uint8_t wire[DYAD_TELEMETRY_FRAME_LEN];
	EXPECT_EQ(dyad_telemetry_encode(&out.telemetry, wire), 0);
	EXPECT_EQ(wire[0], 0x12U); /* ver=1 | hall_docked, worn=0, charging=0 */

	/* Minute history must exclude phantom HR and charging-heat TMP117 samples */
	EXPECT_TRUE(out.history_ready);
	EXPECT_EQ(out.history_rec.avg_hr, 0U);
	EXPECT_EQ(out.history_rec.valid_pct, 0U);
	EXPECT_EQ(out.history_rec.skin_temp_x100, TMP117_TEMP_UNAVAILABLE);
}

static void test_undock_on_charger_no_false_anti_loss(void)
{
	dyad_state_t st;
	dyad_state_init(&st, 1735373000UL);

	/* Docked on charger with BLE active -> detach screen mid-charge -> BLE drops */
	EXPECT_EQ(dyad_state_on_hall_change(&st, true), HAPTIC_PAT_SHORT_CONFIRM);
	dyad_state_on_ble_conn_change(&st, 1U);
	EXPECT_EQ(dyad_state_on_hall_change(&st, false), HAPTIC_PAT_NONE);
	dyad_state_on_ble_conn_change(&st, 0U);

	dyad_tick_output_t out;

	/* 10 s seated on charger (5 s CHARGING + 5 s FULL): zero false anti-loss buzz */
	for (int s = 0; s < 10; s++) {
		dyad_tick_input_t on_dock = {
			.worn           = false,
			.base_batt      = (s < 5) ? 60U : 100U,
			.charging       = (s < 5),
			.vbus_present   = true,
			.skin_temp_x100 = 3600,
		};
		dyad_state_tick_1hz(&st, &on_dock, 0U, 0, &out);
		EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);
		EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_NONE);
		EXPECT_EQ(st.undocked_disconn_sec, 0U);
		EXPECT_FALSE(st.lost_alert_fired);
	}

	/* Lift base off charger while still undocked & BLE disconnected -> triggers at 5 s */
	dyad_tick_input_t off_dock = {
		.worn           = true,
		.hr_bpm         = 72U,
		.hr_conf        = 90U,
		.base_batt      = 100U,
		.charging       = false,
		.vbus_present   = false,
		.skin_temp_x100 = 3350,
	};
	for (int s = 1; s <= 4; s++) {
		dyad_state_tick_1hz(&st, &off_dock, 0U, 0, &out);
		EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);
		EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_NONE);
		EXPECT_EQ(st.undocked_disconn_sec, (uint16_t)s);
	}

	dyad_state_tick_1hz(&st, &off_dock, 0U, 0, &out);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_UNDOCKED_LOST);
	EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_DOUBLE_ALERT);
	EXPECT_TRUE(st.lost_alert_fired);
}

static void test_hall_debounce_spans_drv5032fa_period(void)
{
	/*
	 * DRV5032FA samples at 5 Hz (200 ms period). Debounce >= 250 ms (frozen 300 ms)
	 * spans > 1.5x sensor period to reject checkerboard -X corner magnet glitches.
	 */
	EXPECT_TRUE(DYAD_HALL_DEBOUNCE_MS >= 250U);
	EXPECT_EQ(DYAD_HALL_DEBOUNCE_MS, 300U);
}

static void test_lost_alert_zero_disables_desk_stand_buzz(void)
{
	dyad_state_t st;
	dyad_state_init(&st, 1735374000UL);

	/* Opcode 0x04: set lost_alert_sec = 0 (disable anti-loss for desk-stand mode) */
	dyad_ctrl_cmd_t cmd;
	uint8_t raw[] = { 0x04, 0x0A, 185U, 0U, 0U };
	EXPECT_EQ(dyad_ctrl_parse(raw, sizeof(raw), &cmd), DYAD_RSP_OK);
	EXPECT_EQ(dyad_state_apply_cmd(&st, &cmd, NULL, NULL, NULL, NULL, NULL), DYAD_RSP_OK);
	EXPECT_EQ(st.lost_alert_sec, 0U);

	/* Undock with active BLE, then disconnect BLE off charger */
	EXPECT_EQ(dyad_state_on_hall_change(&st, true), HAPTIC_PAT_SHORT_CONFIRM);
	dyad_state_on_ble_conn_change(&st, 1U);
	EXPECT_EQ(dyad_state_on_hall_change(&st, false), HAPTIC_PAT_NONE);
	dyad_state_on_ble_conn_change(&st, 0U);

	dyad_tick_input_t in = {
		.worn           = false,
		.base_batt      = 85U,
		.charging       = false,
		.vbus_present   = false,
		.skin_temp_x100 = 2600,
	};
	dyad_tick_output_t out;

	for (int s = 0; s < 60; s++) {
		dyad_state_tick_1hz(&st, &in, 0U, 0, &out);
		EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);
		EXPECT_EQ(out.trigger_haptic, HAPTIC_PAT_NONE);
		EXPECT_FALSE(st.lost_alert_fired);
		EXPECT_EQ(st.undocked_disconn_sec, 0U);
	}
}

static void test_motor_long_buzz_tmp117_60s_thermal_mask(void)
{
	/* Verify HW P0-5 constants & pattern active-ON duration accounting */
	EXPECT_EQ(DYAD_MOTOR_TMP_MASK_THRESH_MS, 1000U);
	EXPECT_EQ(DYAD_MOTOR_TMP_MASK_HOLD_SEC, 60U);
	EXPECT_EQ(haptics_pattern_on_duration_ms(HAPTIC_PAT_NONE), 0U);
	EXPECT_EQ(haptics_pattern_on_duration_ms(HAPTIC_PAT_SHORT_CONFIRM), 80U);
	EXPECT_EQ(haptics_pattern_on_duration_ms(HAPTIC_PAT_DOUBLE_ALERT), 240U);
	EXPECT_EQ(haptics_pattern_on_duration_ms(HAPTIC_PAT_LONG_ALERT), 400U);
	EXPECT_EQ(haptics_pattern_on_duration_ms(HAPTIC_PAT_RECOVERY_OK), 180U);
	EXPECT_EQ(haptics_pattern_on_duration_ms(HAPTIC_PAT_POST_CHIRP), 60U);

	dyad_state_t st;
	dyad_state_init(&st, 1735375000UL);

	/* Settle worn skin temperature baseline at 33.50 C for 120 s (2 full minutes) */
	dyad_tick_input_t worn_norm = {
		.worn           = true,
		.hr_bpm         = 72U,
		.hr_conf        = 95U,
		.base_batt      = 80U,
		.skin_temp_x100 = 3350,
	};
	dyad_tick_output_t out;
	for (int s = 0; s < 120; s++) {
		dyad_state_tick_1hz(&st, &worn_norm, 0U, 0, &out);
		EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);
	}
	EXPECT_TRUE(st.skin_temp_baseline_valid);
	EXPECT_EQ(st.skin_temp_baseline_x100, 3350);
	EXPECT_EQ(st.min_sec_counter, 0U);

	/* Boundary check: <= 1000 ms (1.0 s) does NOT arm thermal mask */
	dyad_state_on_motor_run(&st, 1000U);
	EXPECT_EQ(st.tmp117_motor_mask_sec, 0U);

	/* Sustained / cumulative > 1000 ms arms exact 60 s TMP117 thermal-rise mask */
	dyad_state_on_motor_run(&st, 1U);
	EXPECT_EQ(st.tmp117_motor_mask_sec, 60U);

	/* Feed 60 s of motor-heated TMP117 spike (+3.00 C -> 36.50 C) on fresh minute */
	dyad_tick_input_t motor_hot = worn_norm;
	motor_hot.skin_temp_x100 = 3650;
	for (int s = 0; s < 60; s++) {
		dyad_state_tick_1hz(&st, &motor_hot, 0U, 0, &out);
		EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_NONE);
	}

	/* Baseline stays unpolluted & minute history drops motor-heated temp samples */
	EXPECT_TRUE(out.history_ready);
	EXPECT_EQ(out.history_rec.skin_temp_x100, TMP117_TEMP_UNAVAILABLE);
	EXPECT_EQ(st.skin_temp_baseline_x100, 3350);
	EXPECT_EQ(st.tmp117_motor_mask_sec, 0U);

	/* Tick 61 (mask expired): real +2.00 C anomaly triggers normally */
	dyad_tick_input_t real_anom = worn_norm;
	real_anom.skin_temp_x100 = 3550;
	dyad_state_tick_1hz(&st, &real_anom, 0U, 0, &out);
	EXPECT_EQ(out.telemetry.alert_code, DYAD_ALERT_SKIN_TEMP_ANOMALY);
}

int main(void)
{
	printf("=== test_haptics_and_state ===\n");
	RUN_TEST(test_motor_75pct_hard_safety_clamp);
	RUN_TEST(test_gym_interset_hr_recovery_alert);
	RUN_TEST(test_undocked_anti_loss_and_hall_dock_confirm);
	RUN_TEST(test_minute_history_aggregation_and_alerts);
	RUN_TEST(test_docked_and_vbus_charging_simultaneous);
	RUN_TEST(test_vbus_full_charge_suppresses_worn_and_temp_history);
	RUN_TEST(test_undock_on_charger_no_false_anti_loss);
	RUN_TEST(test_hall_debounce_spans_drv5032fa_period);
	RUN_TEST(test_lost_alert_zero_disables_desk_stand_buzz);
	RUN_TEST(test_motor_long_buzz_tmp117_60s_thermal_mask);
	TEST_SUMMARY();
}
