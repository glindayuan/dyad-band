/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "dyad_config.h"
#include "pwr_battery.h"
#include "tmp117_core.h"
#include "test_framework.h"

static void test_tmp117_id_and_conversion(void)
{
	EXPECT_TRUE(tmp117_id_valid(0x0117U));
	EXPECT_TRUE(tmp117_id_valid(0x2117U)); /* Silicon rev bits in upper nibble */
	EXPECT_FALSE(tmp117_id_valid(0x0116U));
	EXPECT_FALSE(tmp117_id_valid(0x0000U));
	EXPECT_FALSE(tmp117_id_valid(0xFFFFU));

	/* 25.00 C = 25 * 128 = 3200 (0x0C80) */
	uint8_t b25[2] = { 0x0C, 0x80 };
	EXPECT_EQ(tmp117_bytes_to_centi_c(b25), 2500);

	/* 33.45 C skin temperature: 33.453125 C = 4282 (0x10BA) */
	EXPECT_EQ(tmp117_raw_to_centi_c(4282), 3345);
	EXPECT_NEAR(tmp117_raw_to_celsius(4282), 33.453125f, 0.0001f);

	/* Negative temperature: -25.00 C = -3200 (0xF380), -0.0078125 C = -1 -> -1 centi-C */
	uint8_t bm25[2] = { 0xF3, 0x80 };
	EXPECT_EQ(tmp117_bytes_to_centi_c(bm25), -2500);
	EXPECT_EQ(tmp117_raw_to_centi_c(-1), -1);
	EXPECT_EQ(tmp117_raw_to_centi_c(0), 0);

	/* NULL bytes returns CPL-05 DNP sentinel INT16_MIN */
	EXPECT_EQ(tmp117_bytes_to_centi_c(NULL), TMP117_TEMP_UNAVAILABLE);
}

static void test_power_vbat_soc_and_charger(void)
{
	/* 1M/1M divider doubles SAADC pin voltage */
	EXPECT_EQ(pwr_adc_mv_to_vbat_mv(2100), 4200U);
	EXPECT_EQ(pwr_adc_mv_to_vbat_mv(1910), 3820U);
	EXPECT_EQ(pwr_adc_mv_to_vbat_mv(-10), 0U);
	EXPECT_EQ(pwr_adc_mv_to_vbat_mv(4000), 6000U); /* Clamped */

	/* Monotonic LiPo SoC curve */
	EXPECT_EQ(pwr_vbat_mv_to_soc(4300U), 100U);
	EXPECT_EQ(pwr_vbat_mv_to_soc(4200U), 100U);
	EXPECT_EQ(pwr_vbat_mv_to_soc(3820U), 50U);
	EXPECT_EQ(pwr_vbat_mv_to_soc(3700U), 20U);
	EXPECT_EQ(pwr_vbat_mv_to_soc(3300U), 0U);
	EXPECT_EQ(pwr_vbat_mv_to_soc(3000U), 0U);

	uint8_t prev = 100U;
	for (uint16_t mv = 4200U; mv >= 3300U; mv -= 10U) {
		uint8_t pct = pwr_vbat_mv_to_soc(mv);
		EXPECT_TRUE(pct <= prev);
		prev = pct;
	}

	/*
	 * Dyad v2.0 frozen battery & TP4057-42 charging spec invariants:
	 *   - Primary 501420 + 1S PCM: 95-135 mAh (typical 115 mAh)
	 *   - Drop-in compat 401420 + 1S PCM: 75-110 mAh
	 *   - TP4057-42 Rprog = 10 kOhm -> ~100 mA CC (0.74C-1.05C on primary 501420)
	 */
	EXPECT_EQ(DYAD_BATT_CAPACITY_MAH, 115U);
	EXPECT_EQ(DYAD_BATT_PRIMARY_MIN_MAH, 95U);
	EXPECT_EQ(DYAD_BATT_COMPAT_MIN_MAH, 75U);
	EXPECT_EQ(DYAD_BATT_COMPAT_MAX_MAH, 135U);
	EXPECT_EQ(DYAD_BATT_CHARGE_CURRENT_MA, 100U);
	EXPECT_EQ(DYAD_BATT_RPROG_OHM, 10000UL);
	EXPECT_TRUE(DYAD_BATT_COMPAT_MIN_MAH <= DYAD_BATT_PRIMARY_MIN_MAH);
	EXPECT_TRUE(DYAD_BATT_PRIMARY_MIN_MAH <= DYAD_BATT_CAPACITY_MAH);
	EXPECT_TRUE(DYAD_BATT_CAPACITY_MAH <= DYAD_BATT_COMPAT_MAX_MAH);
	EXPECT_TRUE(DYAD_BATT_CHARGE_CURRENT_MA <= DYAD_BATT_CAPACITY_MAH);
	EXPECT_TRUE((DYAD_BATT_CHARGE_CURRENT_MA * 100U) <= (DYAD_BATT_PRIMARY_MIN_MAH * 106U));

	/* TP4057-42 charging states + low battery alert boundary (15%) */
	pwr_status_t st;
	pwr_status_update(&st, 1800, false, false); /* 3600 mV = 10%, not on dock */
	EXPECT_EQ(st.vbat_mv, 3600U);
	EXPECT_EQ(st.soc_pct, 10U);
	EXPECT_EQ(st.chg_state, PWR_CHG_DISCHARGING);
	EXPECT_TRUE(st.low_battery);

	pwr_status_update(&st, 1825, false, false); /* 3650 mV = 15%, right at threshold -> no alert */
	EXPECT_EQ(st.vbat_mv, 3650U);
	EXPECT_EQ(st.soc_pct, 15U);
	EXPECT_FALSE(st.low_battery);

	pwr_status_update(&st, 1800, true, true); /* Same voltage, now on dock charging (100mA CC) */
	EXPECT_EQ(st.chg_state, PWR_CHG_CHARGING);
	EXPECT_FALSE(st.low_battery);

	pwr_status_update(&st, 2095, true, false); /* On dock, CHRG# released -> FULL */
	EXPECT_EQ(st.chg_state, PWR_CHG_FULL);
	EXPECT_FALSE(st.low_battery);
}

int main(void)
{
	printf("=== test_tmp117_and_pwr ===\n");
	RUN_TEST(test_tmp117_id_and_conversion);
	RUN_TEST(test_power_vbat_soc_and_charger);
	TEST_SUMMARY();
}
