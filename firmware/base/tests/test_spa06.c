/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "spa06_core.h"
#include "test_framework.h"

#include <errno.h>

/* Pack 11 SPA06-003 coefficients into exact 21-byte register image (0x10..0x24) */
static void pack_spa06_calib(const spa06_calib_t *c, uint8_t buf[21])
{
	uint32_t uc0  = (uint32_t)c->c0  & 0xFFFU;
	uint32_t uc1  = (uint32_t)c->c1  & 0xFFFU;
	uint32_t uc00 = (uint32_t)c->c00 & 0xFFFFFU;
	uint32_t uc10 = (uint32_t)c->c10 & 0xFFFFFU;
	uint32_t uc31 = (uint32_t)c->c31 & 0xFFFU;
	uint32_t uc40 = (uint32_t)c->c40 & 0xFFFU;

	buf[0]  = (uint8_t)(uc0 >> 4);
	buf[1]  = (uint8_t)(((uc0 & 0x0FU) << 4) | ((uc1 >> 8) & 0x0FU));
	buf[2]  = (uint8_t)(uc1 & 0xFFU);

	buf[3]  = (uint8_t)(uc00 >> 12);
	buf[4]  = (uint8_t)((uc00 >> 4) & 0xFFU);
	buf[5]  = (uint8_t)(((uc00 & 0x0FU) << 4) | ((uc10 >> 16) & 0x0FU));
	buf[6]  = (uint8_t)((uc10 >> 8) & 0xFFU);
	buf[7]  = (uint8_t)(uc10 & 0xFFU);

	buf[8]  = (uint8_t)(((uint16_t)c->c01) >> 8);
	buf[9]  = (uint8_t)(((uint16_t)c->c01) & 0xFFU);
	buf[10] = (uint8_t)(((uint16_t)c->c11) >> 8);
	buf[11] = (uint8_t)(((uint16_t)c->c11) & 0xFFU);
	buf[12] = (uint8_t)(((uint16_t)c->c20) >> 8);
	buf[13] = (uint8_t)(((uint16_t)c->c20) & 0xFFU);
	buf[14] = (uint8_t)(((uint16_t)c->c21) >> 8);
	buf[15] = (uint8_t)(((uint16_t)c->c21) & 0xFFU);
	buf[16] = (uint8_t)(((uint16_t)c->c30) >> 8);
	buf[17] = (uint8_t)(((uint16_t)c->c30) & 0xFFU);

	buf[18] = (uint8_t)(uc31 >> 4);
	buf[19] = (uint8_t)(((uc31 & 0x0FU) << 4) | ((uc40 >> 8) & 0x0FU));
	buf[20] = (uint8_t)(uc40 & 0xFFU);
}

static void test_spa06_chip_id_and_osr_scales(void)
{
	EXPECT_EQ(spa06_identify_chip(0x11U), SPA06_CHIP_SPA06_003);
	EXPECT_EQ(spa06_identify_chip(0x10U), SPA06_CHIP_SPL06_001);
	EXPECT_EQ(spa06_identify_chip(0x00U), SPA06_CHIP_NONE);
	EXPECT_EQ(spa06_identify_chip(0xFFU), SPA06_CHIP_NONE);

	EXPECT_EQ(spa06_osr_scale_factor(SPA06_OSR_1X),   524288UL);
	EXPECT_EQ(spa06_osr_scale_factor(SPA06_OSR_2X),   1572864UL);
	EXPECT_EQ(spa06_osr_scale_factor(SPA06_OSR_4X),   3670016UL);
	EXPECT_EQ(spa06_osr_scale_factor(SPA06_OSR_8X),   7864320UL);
	EXPECT_EQ(spa06_osr_scale_factor(SPA06_OSR_16X),  253952UL);
	EXPECT_EQ(spa06_osr_scale_factor(SPA06_OSR_32X),  516096UL);
	EXPECT_EQ(spa06_osr_scale_factor(SPA06_OSR_64X),  1040384UL);
	EXPECT_EQ(spa06_osr_scale_factor(SPA06_OSR_128X), 2088960UL);
	EXPECT_EQ(spa06_osr_scale_factor((spa06_osr_t)9), 0UL);
}

static void test_spa06_21byte_11coeff_parsing_and_negative_sign_ext(void)
{
	/* Realistic negative & positive coefficients including SPA06-003 c31 & c40 */
	spa06_calib_t expected = {
		.c0  =  215,
		.c1  = -295,
		.c00 =  81234,
		.c10 = -56789,
		.c01 = -3210,
		.c11 =  1245,
		.c20 = -10234,
		.c21 =  -432,
		.c30 = -1456,
		.c31 =  -185, /* 12-bit signed negative */
		.c40 =   247, /* 12-bit signed positive */
	};

	uint8_t raw[21];
	pack_spa06_calib(&expected, raw);

	spa06_calib_t parsed;
	EXPECT_EQ(spa06_parse_calib(SPA06_CHIP_SPA06_003, raw, 21U, &parsed), 0);
	EXPECT_EQ(parsed.c0,  expected.c0);
	EXPECT_EQ(parsed.c1,  expected.c1);
	EXPECT_EQ(parsed.c00, expected.c00);
	EXPECT_EQ(parsed.c10, expected.c10);
	EXPECT_EQ(parsed.c01, expected.c01);
	EXPECT_EQ(parsed.c11, expected.c11);
	EXPECT_EQ(parsed.c20, expected.c20);
	EXPECT_EQ(parsed.c21, expected.c21);
	EXPECT_EQ(parsed.c30, expected.c30);
	EXPECT_EQ(parsed.c31, expected.c31);
	EXPECT_EQ(parsed.c40, expected.c40);

	/* SPL06-001 (18 bytes) must zero out c31 and c40 */
	spa06_calib_t parsed_spl;
	EXPECT_EQ(spa06_parse_calib(SPA06_CHIP_SPL06_001, raw, 18U, &parsed_spl), 0);
	EXPECT_EQ(parsed_spl.c30, expected.c30);
	EXPECT_EQ(parsed_spl.c31, 0);
	EXPECT_EQ(parsed_spl.c40, 0);

	/* Error checks: truncated buffer for SPA06-003, unknown chip */
	EXPECT_EQ(spa06_parse_calib(SPA06_CHIP_SPA06_003, raw, 18U, &parsed), -EINVAL);
	EXPECT_EQ(spa06_parse_calib(SPA06_CHIP_NONE, raw, 21U, &parsed), -ENODEV);
}

static void test_spa06_compensation_polynomial_and_c31_c40_effect(void)
{
	spa06_calib_t c = {
		.c0  =  50,    /* 0.5*50 = 25.0 C base */
		.c1  = -20,
		.c00 =  101325,
		.c10 = -50000,
		.c01 =  -1000,
		.c11 =    500,
		.c20 =  -4000,
		.c21 =   -200,
		.c30 =   -300,
		.c31 =   -120,
		.c40 =    150,
	};

	/* Pick p_sc = 0.5 (raw_prs = 126976 @ 16x OSR), t_sc = -0.25 (raw_tmp = -1966080 @ 8x OSR) */
	int32_t raw_prs = 126976;   /* p_sc = 0.5 */
	int32_t raw_tmp = -1966080; /* t_sc = -0.25 */

	spa06_sample_t out_spa;
	EXPECT_EQ(spa06_compensate(&c, raw_prs, SPA06_OSR_16X, raw_tmp, SPA06_OSR_8X, &out_spa), 0);

	/* Analytical expected values */
	double t_sc = -0.25;
	double p_sc = 0.5;
	double exp_t = (0.5 * 50.0) + (-20.0 * t_sc); /* 30.0 C */
	double exp_p = 101325.0 +
		       p_sc * (-50000.0 + p_sc * (-4000.0 + p_sc * (-300.0 + p_sc * 150.0))) +
		       t_sc * (-1000.0) +
		       t_sc * p_sc * (500.0 + p_sc * (-200.0 + p_sc * (-120.0)));

	EXPECT_NEAR(out_spa.temperature_c, exp_t, 0.001);
	EXPECT_NEAR(out_spa.pressure_pa, exp_p, 0.05);

	/* Verify c31 & c40 terms actually contribute compared to SPL06 (c31=c40=0) */
	spa06_calib_t c_spl = c;
	c_spl.c31 = 0;
	c_spl.c40 = 0;
	spa06_sample_t out_spl;
	EXPECT_EQ(spa06_compensate(&c_spl, raw_prs, SPA06_OSR_16X, raw_tmp, SPA06_OSR_8X, &out_spl), 0);
	double expected_diff = (150.0 * pow(p_sc, 4)) + (-120.0 * t_sc * pow(p_sc, 3));
	EXPECT_NEAR(out_spa.pressure_pa - out_spl.pressure_pa, expected_diff, 0.05);

	/* 24-bit signed raw parser check */
	uint8_t neg24[3] = { 0xFF, 0xFF, 0xF6 }; /* -10 */
	uint8_t pos24[3] = { 0x01, 0xF0, 0x00 }; /* 126976 */
	EXPECT_EQ(spa06_parse_raw24(neg24), -10);
	EXPECT_EQ(spa06_parse_raw24(pos24), 126976);
}

static void test_floor_climb_pressure_and_elev_tracker(void)
{
	/* PROJECT_CHARTER Stage 1: 1 floor (~3.2 m) corresponds to ~0.38 hPa (38 Pa) pressure drop */
	float alt0 = spa06_pressure_to_altitude_m(101325.0f);
	float alt1 = spa06_pressure_to_altitude_m(101325.0f - 38.0f);
	EXPECT_NEAR(alt0, 0.0f, 0.05f);
	EXPECT_NEAR(alt1 - alt0, 3.17f, 0.25f);

	spa06_elev_tracker_t trk;
	spa06_elev_tracker_init(&trk);

	/* Resting barometric jitter (+/- 0.25 m) must NOT accumulate false climb */
	for (int i = 0; i < 30; i++) {
		float noise = ((i % 2) == 0) ? 0.20f : -0.20f;
		spa06_elev_tracker_update(&trk, 10.0f + noise);
	}
	EXPECT_EQ(spa06_elev_tracker_total_dm(&trk), 0U);

	/* Walk up 2 floors (+6.4 m) smoothly */
	for (int i = 1; i <= 20; i++) {
		spa06_elev_tracker_update(&trk, 10.0f + (0.32f * (float)i));
	}
	/* Settle EMA at top */
	for (int i = 0; i < 15; i++) {
		spa06_elev_tracker_update(&trk, 16.4f);
	}
	uint16_t gain_dm = spa06_elev_tracker_total_dm(&trk);
	EXPECT_TRUE((gain_dm >= 55U) && (gain_dm <= 68U));

	int16_t min_delta = spa06_elev_tracker_consume_min_dm(&trk);
	EXPECT_TRUE(min_delta >= 55);
	/* Consuming resets minute delta */
	EXPECT_EQ(spa06_elev_tracker_consume_min_dm(&trk), 0);

	/* Descending 3 m must NOT increase total climb gain, but minute delta is negative */
	for (int i = 0; i < 20; i++) {
		spa06_elev_tracker_update(&trk, 13.4f);
	}
	EXPECT_EQ(spa06_elev_tracker_total_dm(&trk), gain_dm);
	EXPECT_TRUE(spa06_elev_tracker_consume_min_dm(&trk) < -20);
}

int main(void)
{
	printf("=== test_spa06 ===\n");
	RUN_TEST(test_spa06_chip_id_and_osr_scales);
	RUN_TEST(test_spa06_21byte_11coeff_parsing_and_negative_sign_ext);
	RUN_TEST(test_spa06_compensation_polynomial_and_c31_c40_effect);
	RUN_TEST(test_floor_climb_pressure_and_elev_tracker);
	TEST_SUMMARY();
}
