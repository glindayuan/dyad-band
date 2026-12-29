/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "dyad_config.h"
#include "dyad_state.h"
#include "haptics_guard.h"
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

int main(void)
{
	printf("=== test_haptics_and_state ===\n");
	RUN_TEST(test_motor_75pct_hard_safety_clamp);
	RUN_TEST(test_gym_interset_hr_recovery_alert);
	RUN_TEST(test_undocked_anti_loss_and_hall_dock_confirm);
	RUN_TEST(test_minute_history_aggregation_and_alerts);
	TEST_SUMMARY();
}
