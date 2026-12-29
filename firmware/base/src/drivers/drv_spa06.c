/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Goertek SPA06-003 (Chip ID 0x11, 21B / 11-coeff) & SPL06-001 (0x10, 18B / 9-coeff)
 * I2C0 (0x77) driver with graceful DNP degradation when unpopulated.
 */

#include "dyad_config.h"
#include "dyad_sensors.h"
#include "spa06_core.h"

#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(drv_spa06, LOG_LEVEL_INF);

#define SPA06_REG_COEF_SRCE   0x28U
#define SPA06_PRS_OSR_CFG     SPA06_OSR_16X /* 16x oversampling (~27.6ms), needs P_SHIFT */
#define SPA06_TMP_OSR_CFG     SPA06_OSR_8X  /* 8x oversampling (~14.8ms), no T_SHIFT */

static const struct device *const s_i2c0 = DEVICE_DT_GET(DT_NODELABEL(i2c0));

static bool s_present;
static uint8_t s_prod_id;
static spa06_chip_type_t s_chip_type;
static spa06_calib_t s_calib;
static spa06_elev_tracker_t s_elev;
static uint8_t s_tmp_ext_bit;

static int reg_write(uint8_t reg, uint8_t val)
{
	uint8_t buf[2] = { reg, val };
	return i2c_write(s_i2c0, buf, sizeof(buf), DYAD_I2C_ADDR_SPA06);
}

static int reg_read(uint8_t reg, uint8_t *dst, size_t len)
{
	return i2c_write_read(s_i2c0, DYAD_I2C_ADDR_SPA06, &reg, 1, dst, len);
}

static int configure_background_mode(void)
{
	/* PRS_CFG: 1 meas/sec (bits 7:4 = 0) | OSR 16x (bits 3:0 = 4) */
	int rc = reg_write(SPA06_REG_PRS_CFG, (uint8_t)SPA06_PRS_OSR_CFG);
	if (rc < 0) {
		return rc;
	}

	/* TMP_CFG: TMP_EXT from COEF_SRCE bit 7 | 1 meas/sec | OSR 8x */
	rc = reg_write(SPA06_REG_TMP_CFG,
		       (uint8_t)(s_tmp_ext_bit | (uint8_t)SPA06_TMP_OSR_CFG));
	if (rc < 0) {
		return rc;
	}

	/* CFG_REG: P_SHIFT=1 mandatory because PRS_OSR=16x > 8x; T_SHIFT=0 (8x <= 8x) */
	rc = reg_write(SPA06_REG_CFG_REG, SPA06_CFG_P_SHIFT);
	if (rc < 0) {
		return rc;
	}

	/* Start continuous background pressure + temperature measurements */
	return reg_write(SPA06_REG_MEAS_CFG, SPA06_MEAS_CTRL_BG_BOTH);
}

int drv_spa06_init(void)
{
	s_present   = false;
	s_prod_id   = 0U;
	s_chip_type = SPA06_CHIP_NONE;
	spa06_elev_tracker_init(&s_elev);

	if (!device_is_ready(s_i2c0)) {
		LOG_ERR("I2C0 bus not ready");
		return -ENODEV;
	}

	/* Probe Product ID (0x0D) with graceful DNP handling if unpopulated */
	uint8_t id = 0U;
	int rc = reg_read(SPA06_REG_PROD_ID, &id, 1);
	if (rc < 0) {
		LOG_WRN("SPA06-003/SPL06 not detected at I2C0 0x%02X (DNP graceful degrade)",
			DYAD_I2C_ADDR_SPA06);
		return -ENODEV;
	}

	s_prod_id   = id;
	s_chip_type = spa06_identify_chip(id);
	if (s_chip_type == SPA06_CHIP_NONE) {
		LOG_WRN("Unexpected barometer PROD_ID=0x%02X at 0x%02X (disabling gracefully)",
			id, DYAD_I2C_ADDR_SPA06);
		return -ENODEV;
	}

	/* Soft reset and wait for COEF_RDY | SENSOR_RDY */
	(void)reg_write(SPA06_REG_RESET, SPA06_CMD_SOFT_RESET);
	k_msleep(45);

	bool ready = false;
	for (int attempt = 0; attempt < 20; attempt++) {
		uint8_t meas = 0U;
		if (reg_read(SPA06_REG_MEAS_CFG, &meas, 1) == 0) {
			if ((meas & (SPA06_MEAS_COEF_RDY | SPA06_MEAS_SENSOR_RDY)) ==
			    (SPA06_MEAS_COEF_RDY | SPA06_MEAS_SENSOR_RDY)) {
				ready = true;
				break;
			}
		}
		k_msleep(5);
	}
	if (!ready) {
		LOG_WRN("Barometer coeff/sensor ready timeout (graceful degrade)");
		return -ETIMEDOUT;
	}

	/* Read calibration block: 21B for SPA06-003 (0x11), 18B for SPL06-001 (0x10) */
	uint8_t coef_buf[SPA06_COEF_LEN_SPA06_003];
	size_t coef_len = (s_chip_type == SPA06_CHIP_SPA06_003)
				  ? SPA06_COEF_LEN_SPA06_003
				  : SPA06_COEF_LEN_SPL06_001;
	rc = reg_read(SPA06_REG_COEF_START, coef_buf, coef_len);
	if (rc < 0) {
		LOG_WRN("Barometer calibration read failed (%d)", rc);
		return rc;
	}

	rc = spa06_parse_calib(s_chip_type, coef_buf, coef_len, &s_calib);
	if (rc < 0) {
		LOG_WRN("Barometer calibration parse failed (%d)", rc);
		return rc;
	}

	/* Match temperature sensor source to factory calibration (COEF_SRCE bit 7) */
	uint8_t srce = 0U;
	if (reg_read(SPA06_REG_COEF_SRCE, &srce, 1) == 0) {
		s_tmp_ext_bit = srce & 0x80U;
	} else {
		s_tmp_ext_bit = 0x80U; /* Default external MEMS temp sensor */
	}

	rc = configure_background_mode();
	if (rc < 0) {
		LOG_WRN("Barometer config failed (%d)", rc);
		return rc;
	}

	s_present = true;
	LOG_INF("%s ready on I2C0 0x%02X (PROD_ID=0x%02X, %uB coeffs)",
		(s_chip_type == SPA06_CHIP_SPA06_003) ? "SPA06-003" : "SPL06-001",
		DYAD_I2C_ADDR_SPA06, s_prod_id, (unsigned int)coef_len);
	return 0;
}

bool drv_spa06_is_present(void)
{
	return s_present;
}

spa06_chip_type_t drv_spa06_chip_type(void)
{
	return s_chip_type;
}

uint8_t drv_spa06_prod_id(void)
{
	return s_prod_id;
}

int drv_spa06_wait_ready(uint32_t timeout_ms)
{
	if (!s_present) {
		return -ENODEV;
	}
	int64_t deadline = k_uptime_get() + (int64_t)timeout_ms;
	while (k_uptime_get() <= deadline) {
		uint8_t meas = 0U;
		if (reg_read(SPA06_REG_MEAS_CFG, &meas, 1) == 0) {
			if ((meas & (SPA06_MEAS_PRS_RDY | SPA06_MEAS_TMP_RDY)) ==
			    (SPA06_MEAS_PRS_RDY | SPA06_MEAS_TMP_RDY)) {
				return 0;
			}
		}
		k_msleep(10);
	}
	return -ETIMEDOUT;
}

int drv_spa06_read(spa06_sample_t *out)
{
	if ((!s_present) || (out == NULL)) {
		return -ENODEV;
	}

	uint8_t raw[6];
	int rc = reg_read(SPA06_REG_PSR_B2, raw, sizeof(raw));
	if (rc < 0) {
		return rc;
	}

	int32_t raw_prs = spa06_parse_raw24(&raw[0]);
	int32_t raw_tmp = spa06_parse_raw24(&raw[3]);

	rc = spa06_compensate(&s_calib, raw_prs, SPA06_PRS_OSR_CFG,
			      raw_tmp, SPA06_TMP_OSR_CFG, out);
	if (rc == 0) {
		spa06_elev_tracker_update(&s_elev, out->altitude_m);
	}
	return rc;
}

int drv_spa06_set_sleep(bool sleep)
{
	if (!s_present) {
		return 0;
	}
	if (sleep) {
		return reg_write(SPA06_REG_MEAS_CFG, SPA06_MEAS_CTRL_STANDBY);
	}
	return configure_background_mode();
}

uint16_t drv_spa06_elev_gain_dm(void)
{
	return s_present ? spa06_elev_tracker_total_dm(&s_elev) : 0U;
}

int16_t drv_spa06_consume_min_elev_dm(void)
{
	return s_present ? spa06_elev_tracker_consume_min_dm(&s_elev) : 0;
}

void drv_spa06_reset_daily_elev(void)
{
	spa06_elev_tracker_init(&s_elev);
}
