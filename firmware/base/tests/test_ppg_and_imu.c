/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "imu_pedometer.h"
#include "ppg_hr_algo.h"
#include "test_framework.h"

#include <math.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

static void feed_synthetic_ppg(ppg_hr_ctx_t *ctx, double bpm, double seconds,
			       double dc, double ac_amp, float motion_mg)
{
	int total = (int)(seconds * (double)PPG_SAMPLE_RATE_HZ);
	double freq = bpm / 60.0;
	for (int i = 0; i < total; i++) {
		double t = (double)i / (double)PPG_SAMPLE_RATE_HZ;
		/* Asymmetric systolic pulse shape (fundamental + 2nd harmonic) */
		double wave = sin(2.0 * M_PI * freq * t) + 0.30 * sin(4.0 * M_PI * freq * t);
		double val = dc + (ac_amp * wave);
		if (val < 0.0) {
			val = 0.0;
		}
		if (val > 65535.0) {
			val = 65535.0;
		}
		ppg_hr_process(ctx, (uint16_t)(val + 0.5), motion_mg);
	}
}

static void test_ppg_heart_rate_accuracy_across_zones(void)
{
	const double target_bpms[] = { 60.0, 75.0, 120.0, 165.0 };

	for (size_t k = 0; k < (sizeof(target_bpms) / sizeof(target_bpms[0])); k++) {
		ppg_hr_ctx_t ctx;
		ppg_hr_init(&ctx, 190U);
		feed_synthetic_ppg(&ctx, target_bpms[k], 14.0, 26000.0, 450.0, 0.0f);

		EXPECT_TRUE(ctx.out.worn);
		EXPECT_NEAR(ctx.out.hr_bpm, target_bpms[k], 2.0);
		EXPECT_TRUE(ctx.out.hr_conf >= 80U);
	}

	/* Verify HR zones for max_hr=190 */
	EXPECT_EQ(ppg_hr_calc_zone(0U, 190U), 0U);
	EXPECT_EQ(ppg_hr_calc_zone(70U, 190U), 0U);
	EXPECT_EQ(ppg_hr_calc_zone(105U, 190U), 1U);
	EXPECT_EQ(ppg_hr_calc_zone(125U, 190U), 2U);
	EXPECT_EQ(ppg_hr_calc_zone(145U, 190U), 3U);
	EXPECT_EQ(ppg_hr_calc_zone(162U, 190U), 4U);
	EXPECT_EQ(ppg_hr_calc_zone(178U, 190U), 5U);
}

static void test_ppg_hrv_rmssd_and_rr_pop(void)
{
	/* Generate pulses with alternating RR intervals: 800 ms, 860 ms -> true RMSSD = 60 ms */
	ppg_hr_ctx_t ctx;
	ppg_hr_init(&ctx, 190U);

	double beat_times[16];
	beat_times[0] = 0.5;
	for (int b = 1; b < 16; b++) {
		beat_times[b] = beat_times[b - 1] + (((b % 2) == 1) ? 0.800 : 0.860);
	}

	int total_samples = (int)(13.5 * (double)PPG_SAMPLE_RATE_HZ);
	for (int i = 0; i < total_samples; i++) {
		double t = (double)i / (double)PPG_SAMPLE_RATE_HZ;
		double ac = 0.0;
		for (int b = 0; b < 16; b++) {
			double dt = t - beat_times[b];
			ac += 600.0 * exp(-(dt * dt) / (2.0 * 0.065 * 0.065));
		}
		ppg_hr_process(&ctx, (uint16_t)(24000.0 + ac), 0.0f);
	}

	EXPECT_TRUE(ctx.out.worn);
	EXPECT_NEAR(ctx.out.hr_bpm, 72.3, 2.5);
	/* Expected RMSSD = 60.0 ms -> 600 in 0.1 ms units (allow modest 25 Hz filter tolerance) */
	EXPECT_NEAR(ctx.out.hrv_rmssd_x10, 600.0, 120.0);

	uint16_t rr_out[PPG_MAX_PENDING_RR];
	uint8_t n = ppg_hr_pop_rr_ms(&ctx, rr_out, PPG_MAX_PENDING_RR);
	EXPECT_TRUE(n > 0U);
	EXPECT_EQ(ppg_hr_pop_rr_ms(&ctx, rr_out, PPG_MAX_PENDING_RR), 0U);
}

static void test_ppg_off_wrist_under_3_seconds_and_agc(void)
{
	ppg_hr_ctx_t ctx;
	ppg_hr_init(&ctx, 190U);

	/* 1. Establish worn state */
	feed_synthetic_ppg(&ctx, 72.0, 8.0, 26000.0, 400.0, 0.0f);
	EXPECT_TRUE(ctx.out.worn);
	EXPECT_TRUE(ctx.out.hr_bpm > 60U);

	/* 2. Remove from wrist (open air low signal = 300) -> MUST detect off-wrist in < 3.0s */
	int ticks_to_off = 0;
	for (int i = 1; i <= 75; i++) {
		ppg_hr_process(&ctx, 300U, 0.0f);
		if (!ctx.out.worn) {
			ticks_to_off = i;
			break;
		}
	}
	EXPECT_TRUE((ticks_to_off > 0) && (ticks_to_off < 75));
	EXPECT_EQ(ctx.out.hr_bpm, 0U);
	EXPECT_EQ(ctx.out.hr_conf, 0U);

	/* 2b. Placed face-down on table (constant DC = 22000, zero pulse AC) -> ALSO < 3.0s */
	ppg_hr_init(&ctx, 190U);
	feed_synthetic_ppg(&ctx, 72.0, 8.0, 22000.0, 400.0, 0.0f);
	EXPECT_TRUE(ctx.out.worn);
	int flatline_ticks = 0;
	for (int i = 1; i <= 75; i++) {
		ppg_hr_process(&ctx, 22000U, 0.0f);
		if (!ctx.out.worn) {
			flatline_ticks = i;
			break;
		}
	}
	EXPECT_TRUE((flatline_ticks > 0) && (flatline_ticks < 75));
	EXPECT_EQ(ctx.out.hr_bpm, 0U);

	/* 3. Saturation (65000) -> AGC requests decrease (-1) */
	ppg_hr_init(&ctx, 190U);
	ppg_hr_process(&ctx, 64000U, 0.0f);
	EXPECT_EQ(ctx.out.agc_step_req, -1);

	/* 4. Weak skin reflection (4000) -> AGC requests increase (+1) */
	ppg_hr_init(&ctx, 190U);
	ppg_hr_process(&ctx, 4000U, 0.0f);
	EXPECT_EQ(ctx.out.agc_step_req, 1);

	/* 5. High IMU motion reduces confidence compared to stationary */
	ppg_hr_ctx_t still_ctx, move_ctx;
	ppg_hr_init(&still_ctx, 190U);
	ppg_hr_init(&move_ctx, 190U);
	feed_synthetic_ppg(&still_ctx, 90.0, 10.0, 26000.0, 450.0, 10.0f);
	feed_synthetic_ppg(&move_ctx,  90.0, 10.0, 26000.0, 450.0, 400.0f);
	EXPECT_TRUE(still_ctx.out.hr_conf > move_ctx.out.hr_conf);
}

static void test_imu_pedometer_rest_and_walking(void)
{
	imu_pedometer_t pedo;
	imu_pedometer_init(&pedo);

	/* 5 seconds completely stationary at 1g (1000 mg) */
	for (int i = 0; i < 125; i++) {
		EXPECT_FALSE(imu_pedometer_update(&pedo, 5, -8, 1000));
	}
	EXPECT_EQ(imu_pedometer_total_steps(&pedo), 0UL);
	EXPECT_TRUE(imu_pedometer_motion_rms_mg(&pedo) < 20.0f);

	/* 20 synthetic walking steps at 1.8 Hz (~11.1 s @ 25 Hz, +/- 450 mg vertical swing) */
	int total = 278;
	for (int i = 0; i < total; i++) {
		double t = (double)i / (double)IMU_PEDO_SAMPLE_HZ;
		int16_t az = (int16_t)(1000.0 + (450.0 * sin(2.0 * M_PI * 1.8 * t)));
		int16_t ax = (int16_t)(150.0 * cos(2.0 * M_PI * 1.8 * t));
		(void)imu_pedometer_update(&pedo, ax, 0, az);
	}

	uint32_t steps = imu_pedometer_total_steps(&pedo);
	EXPECT_TRUE((steps >= 18UL) && (steps <= 22UL));
	EXPECT_TRUE(imu_pedometer_motion_rms_mg(&pedo) > 150.0f);
	EXPECT_EQ(imu_pedometer_consume_min_steps(&pedo), steps);
	EXPECT_EQ(imu_pedometer_consume_min_steps(&pedo), 0U);

	imu_pedometer_reset_daily(&pedo);
	EXPECT_EQ(imu_pedometer_total_steps(&pedo), 0UL);
}

int main(void)
{
	printf("=== test_ppg_and_imu ===\n");
	RUN_TEST(test_ppg_heart_rate_accuracy_across_zones);
	RUN_TEST(test_ppg_hrv_rmssd_and_rr_pop);
	RUN_TEST(test_ppg_off_wrist_under_3_seconds_and_agc);
	RUN_TEST(test_imu_pedometer_rest_and_walking);
	TEST_SUMMARY();
}
