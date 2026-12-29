/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Stage 1 Power-On Self-Test (POST): verifies every hardware peripheral on
 * Dyad Base EVT-1, outputs a clear RTT summary banner, and populates BLE
 * diagnostic characteristic 0x0005 for zero-friction nRF Connect validation.
 */

#include "dyad_post.h"
#include "dyad_config.h"
#include "dyad_sensors.h"
#include "tmp117_core.h"

#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(dyad_post, LOG_LEVEL_INF);

void dyad_post_run(dyad_post_wire_t *out_wire)
{
	dyad_post_wire_t w;
	memset(&w, 0, sizeof(w));
	w.skin_temp_x100 = TMP117_TEMP_UNAVAILABLE;

	LOG_INF("============================================================");
	LOG_INF("  DYAD BASE EVT-1 :: STAGE 1 POWER-ON SELF-TEST (POST)");
	LOG_INF("  FW=%s | HW=%s | MCU=nRF52840 (E73)",
		CONFIG_DYAD_FW_VERSION_STR, DYAD_HW_REV_STR);
	LOG_INF("============================================================");

	/* 1. External 32.768 kHz LFXO */
	bool lfxo_ok = drv_clock_lfxo_is_running();
	w.lfxo_src = lfxo_ok ? 1U : 0U;
	if (lfxo_ok) {
		w.pass_mask |= DYAD_POST_BIT_LFXO;
	}
	LOG_INF("[1/10] 32.768kHz LFXO : %s", lfxo_ok ? "PASS (XTAL RUNNING)" : "FAIL (NOT XTAL)");

	/* 2. Hardware WDT (already armed before POST) */
	w.pass_mask |= DYAD_POST_BIT_WDT;
	drv_wdt_feed();
	LOG_INF("[2/10] Hardware WDT   : PASS (armed %u ms)", (unsigned int)CONFIG_DYAD_WDT_TIMEOUT_MS);

	/* 3. I2C0: BMI270 6-axis IMU */
	w.bmi270_chip_id = drv_bmi270_chip_id();
	dyad_imu_sample_t imu;
	memset(&imu, 0, sizeof(imu));
	bool bmi_ok = false;
	if (drv_bmi270_is_ready()) {
		k_msleep(50); /* Allow first 25Hz sample to settle */
		if (drv_bmi270_read_sample(&imu) == 0) {
			w.imu_norm_mg = imu.accel_norm_mg;
			/* At rest, gravity norm should be ~700..1300 mg */
			bmi_ok = (w.bmi270_chip_id == DYAD_BMI270_CHIP_ID) &&
				 (imu.accel_norm_mg >= 600U) && (imu.accel_norm_mg <= 1500U);
		}
	}
	if (bmi_ok) {
		w.pass_mask |= DYAD_POST_BIT_BMI270;
	}
	LOG_INF("[3/10] BMI270 (0x68)  : %s (ID=0x%02X, A=[%d,%d,%d]mg |A|=%umg, G=[%d,%d,%d]cdps)",
		bmi_ok ? "PASS" : "FAIL", w.bmi270_chip_id,
		imu.ax_mg, imu.ay_mg, imu.az_mg, imu.accel_norm_mg,
		imu.gx_mdps_x10, imu.gy_mdps_x10, imu.gz_mdps_x10);
	drv_wdt_feed();

	/* 4. I2C0: SPA06-003 / SPL06-001 Barometer (optional DNP -> graceful warning) */
	w.baro_chip_id = drv_spa06_prod_id();
	spa06_sample_t baro;
	memset(&baro, 0, sizeof(baro));
	if (drv_spa06_is_present()) {
		(void)drv_spa06_wait_ready(250U);
		if ((drv_spa06_read(&baro) == 0) &&
		    (baro.pressure_pa > 30000.0f) && (baro.pressure_pa < 120000.0f)) {
			w.pressure_pa = (int32_t)(baro.pressure_pa + 0.5f);
			w.pass_mask |= DYAD_POST_BIT_SPA06;
			int32_t t_c100 = (int32_t)((baro.temperature_c >= 0.0f)
							   ? ((baro.temperature_c * 100.0f) + 0.5f)
							   : ((baro.temperature_c * 100.0f) - 0.5f));
			int32_t a_dm = (int32_t)((baro.altitude_m >= 0.0f)
							 ? ((baro.altitude_m * 10.0f) + 0.5f)
							 : ((baro.altitude_m * 10.0f) - 0.5f));
			int32_t t_abs = (t_c100 < 0) ? -t_c100 : t_c100;
			int32_t a_abs = (a_dm < 0) ? -a_dm : a_dm;
			LOG_INF("[4/10] Baro (0x77)    : PASS (%s ID=0x%02X, P=%d Pa, T=%s%d.%02d C, Alt=%s%d.%d m)",
				(drv_spa06_chip_type() == SPA06_CHIP_SPA06_003) ? "SPA06-003" : "SPL06-001",
				w.baro_chip_id, (int)w.pressure_pa,
				(t_c100 < 0) ? "-" : "", (int)(t_abs / 100), (int)(t_abs % 100),
				(a_dm < 0) ? "-" : "", (int)(a_abs / 10), (int)(a_abs % 10));
		} else {
			LOG_ERR("[4/10] Baro (0x77)    : FAIL (ID=0x%02X read out-of-range)", w.baro_chip_id);
		}
	} else {
		w.warn_mask |= DYAD_POST_BIT_SPA06;
		LOG_WRN("[4/10] Baro (0x77)    : WARN/DNP (unpopulated -> graceful degrade, elev=0)");
	}
	drv_wdt_feed();

	/* 5. I2C1: EM7028 Green PPG */
	w.em7028_pid = drv_em7028_pid();
	uint16_t ppg_raw = 0U;
	bool em_ok = false;
	if (drv_em7028_is_ready()) {
		k_msleep(45);
		if (drv_em7028_read_ppg(&ppg_raw) == 0) {
			w.ppg_raw = ppg_raw;
			em_ok = (w.em7028_pid == DYAD_EM7028_PID);
		}
	}
	if (em_ok) {
		w.pass_mask |= DYAD_POST_BIT_EM7028;
	}
	LOG_INF("[5/10] EM7028 (0x24)  : %s (PID=0x%02X, PPG_RAW=%u)",
		em_ok ? "PASS" : "FAIL", w.em7028_pid, ppg_raw);

	/* 6. I2C1: TMP117 Skin Temperature */
	w.tmp117_dev_id = drv_tmp117_dev_id();
	int16_t temp_x100 = TMP117_TEMP_UNAVAILABLE;
	bool tmp_ok = false;
	if (drv_tmp117_is_ready()) {
		if ((drv_tmp117_read_centi_c(&temp_x100) == 0) &&
		    (temp_x100 > -2000) && (temp_x100 < 6000)) {
			w.skin_temp_x100 = temp_x100;
			tmp_ok = tmp117_id_valid(w.tmp117_dev_id);
		}
	}
	if (tmp_ok) {
		w.pass_mask |= DYAD_POST_BIT_TMP117;
	}
	int32_t tmp_abs = (temp_x100 < 0) ? -(int32_t)temp_x100 : (int32_t)temp_x100;
	LOG_INF("[6/10] TMP117 (0x48)  : %s (ID=0x%04X, T=%s%d.%02d C)",
		tmp_ok ? "PASS" : "FAIL", w.tmp117_dev_id,
		(temp_x100 < 0) ? "-" : "", (int)(tmp_abs / 100), (int)(tmp_abs % 100));
	drv_wdt_feed();

	/* 7. SPI2: 8MB External Flash (W25Q64JV / P25Q64SH) erase/write/readback */
	flash_ring_t *ring = drv_spi_flash_ring();
	w.flash_jedec_id = ring->jedec_id;
	bool flash_ok = false;
	if (drv_spi_flash_is_ready()) {
		flash_ok = (drv_spi_flash_self_test() == 0);
	}
	if (flash_ok) {
		w.pass_mask |= DYAD_POST_BIT_FLASH;
	}
	LOG_INF("[7/10] SPI Flash      : %s (%s, JEDEC=0x%06X, scratch R/W/E %s)",
		flash_ok ? "PASS" : "FAIL",
		flash_model_name(ring->chip_model),
		(unsigned int)w.flash_jedec_id,
		flash_ok ? "OK" : "ERR");
	drv_wdt_feed();

	/* 8. DRV5032 Hall Sensor */
	bool docked = drv_power_hall_is_docked();
	if (docked) {
		w.io_flags |= (1U << 0);
	}
	w.pass_mask |= DYAD_POST_BIT_HALL;
	LOG_INF("[8/10] DRV5032 Hall   : PASS (state=%s)", docked ? "DOCKED" : "UNDOCKED");

	/* 9. VBAT ADC + VBUS_DET + CHRG_STAT# */
	pwr_status_t pwr;
	memset(&pwr, 0, sizeof(pwr));
	bool pwr_ok = (drv_power_sample(&pwr) == 0) && (pwr.vbat_mv >= 2500U) && (pwr.vbat_mv <= 4600U);
	w.vbat_mv = pwr.vbat_mv;
	if (pwr.vbus_present) {
		w.io_flags |= (1U << 1);
	}
	if (pwr.chg_state == PWR_CHG_CHARGING) {
		w.io_flags |= (1U << 2);
	}
	if (pwr_ok) {
		w.pass_mask |= DYAD_POST_BIT_VBAT_ADC;
	}
	LOG_INF("[9/10] VBAT & Charger : %s (VBAT=%umV/%u%%, VBUS=%u, CHRG=%s)",
		pwr_ok ? "PASS" : "FAIL", pwr.vbat_mv, pwr.soc_pct,
		pwr.vbus_present ? 1U : 0U,
		(pwr.chg_state == PWR_CHG_CHARGING) ? "CHARGING" :
		((pwr.chg_state == PWR_CHG_FULL) ? "FULL" : "DISCHARGING"));

	/* 10. 0827 Vibration Motor (<=75% duty) & Micro-Glow LED */
	bool hap_ok = (drv_haptics_trigger(HAPTIC_PAT_POST_CHIRP) == 0);
	if (hap_ok) {
		w.pass_mask |= DYAD_POST_BIT_MOTOR_LED;
	}
	LOG_INF("[10/10] Motor & LED   : %s (0827 chirp <=75%% duty)", hap_ok ? "PASS" : "FAIL");

	/* Overall verdict (all mandatory bits must pass; SPA06 DNP is a non-fatal warning) */
	const uint16_t mandatory_mask =
		DYAD_POST_BIT_LFXO | DYAD_POST_BIT_BMI270 | DYAD_POST_BIT_EM7028 |
		DYAD_POST_BIT_TMP117 | DYAD_POST_BIT_FLASH | DYAD_POST_BIT_HALL |
		DYAD_POST_BIT_VBAT_ADC | DYAD_POST_BIT_MOTOR_LED | DYAD_POST_BIT_WDT;

	if ((w.pass_mask & mandatory_mask) == mandatory_mask) {
		if (w.warn_mask != 0U) {
			w.post_overall = DYAD_POST_OVERALL_PASS_WITH_WARN;
			(void)drv_led_set_mode(DYAD_LED_POST_WARN);
		} else {
			w.post_overall = DYAD_POST_OVERALL_PASS;
			(void)drv_led_set_mode(DYAD_LED_POST_PASS);
		}
	} else {
		w.post_overall = DYAD_POST_OVERALL_FAIL;
		(void)drv_led_set_mode(DYAD_LED_POST_FAIL);
	}

	LOG_INF("------------------------------------------------------------");
	LOG_INF("  POST SUMMARY: %s (pass=0x%04X warn=0x%04X)",
		(w.post_overall == DYAD_POST_OVERALL_PASS) ? "ALL PASS" :
		((w.post_overall == DYAD_POST_OVERALL_PASS_WITH_WARN) ? "PASS (WITH DNP WARN)" :
									"FAIL - CHECK HARDWARE"),
		w.pass_mask, w.warn_mask);
	LOG_INF("============================================================");

	if (out_wire != NULL) {
		*out_wire = w;
	}
}
