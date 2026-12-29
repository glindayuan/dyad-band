/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * TI TMP117 (+/- 0.1 C medical skin temperature sensor, I2C1 0x48).
 * Operates in One-Shot + 8x Avg mode to eliminate self-heating and keep
 * average current below 1 uA (~250 nA shutdown between samples).
 */

#include "dyad_config.h"
#include "dyad_sensors.h"
#include "tmp117_core.h"

#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(drv_tmp117, LOG_LEVEL_INF);

static const struct device *const s_i2c1 = DEVICE_DT_GET(DT_NODELABEL(i2c1));

static bool s_ready;
static uint16_t s_dev_id;

static int reg_write16(uint8_t reg, uint16_t val)
{
	uint8_t buf[3] = {
		reg,
		(uint8_t)((val >> 8) & 0xFFU),
		(uint8_t)(val & 0xFFU),
	};
	return i2c_write(s_i2c1, buf, sizeof(buf), DYAD_I2C_ADDR_TMP117);
}

static int reg_read16(uint8_t reg, uint16_t *out)
{
	uint8_t buf[2] = { 0U, 0U };
	int rc = i2c_write_read(s_i2c1, DYAD_I2C_ADDR_TMP117, &reg, 1, buf, sizeof(buf));
	if (rc < 0) {
		return rc;
	}
	*out = ((uint16_t)buf[0] << 8) | (uint16_t)buf[1];
	return 0;
}

int drv_tmp117_init(void)
{
	s_ready = false;
	s_dev_id = 0U;

	if (!device_is_ready(s_i2c1)) {
		LOG_ERR("I2C1 bus not ready");
		return -ENODEV;
	}

	uint16_t id = 0U;
	int rc = reg_read16(TMP117_REG_DEVICE_ID, &id);
	if (rc < 0) {
		LOG_ERR("TMP117 not responding on I2C1 0x%02X (%d)",
			DYAD_I2C_ADDR_TMP117, rc);
		return -ENODEV;
	}
	s_dev_id = id;
	if (!tmp117_id_valid(id)) {
		LOG_ERR("TMP117 invalid Device ID=0x%04X (expected *117)", id);
		return -ENODEV;
	}

	/* Soft reset then immediately enter Shutdown (~250 nA) until sampled */
	(void)reg_write16(TMP117_REG_CONFIG, TMP117_CFG_SOFT_RESET);
	k_msleep(5);
	rc = reg_write16(TMP117_REG_CONFIG, TMP117_CFG_MOD_SHUTDOWN | TMP117_CFG_AVG_8);
	if (rc < 0) {
		LOG_ERR("TMP117 shutdown config failed (%d)", rc);
		return rc;
	}

	s_ready = true;
	LOG_INF("TMP117 ready on I2C1 0x%02X (Device ID=0x%04X)",
		DYAD_I2C_ADDR_TMP117, s_dev_id);
	return 0;
}

bool drv_tmp117_is_ready(void)
{
	return s_ready;
}

uint16_t drv_tmp117_dev_id(void)
{
	return s_dev_id;
}

int drv_tmp117_trigger_oneshot(void)
{
	if (!s_ready) {
		return -ENODEV;
	}
	/* Trigger single One-Shot conversion with 8x averaging (~125 ms then auto-shutdown) */
	return reg_write16(TMP117_REG_CONFIG, TMP117_CFG_ONESHOT_AVG8);
}

int drv_tmp117_fetch_centi_c(int16_t *temp_x100_out)
{
	if (temp_x100_out == NULL) {
		return -EINVAL;
	}
	if (!s_ready) {
		*temp_x100_out = TMP117_TEMP_UNAVAILABLE;
		return -ENODEV;
	}

	uint16_t cfg = 0U;
	int rc = reg_read16(TMP117_REG_CONFIG, &cfg);
	if (rc < 0) {
		return rc;
	}
	if ((cfg & TMP117_CFG_DATA_READY) == 0U) {
		return -EAGAIN;
	}

	uint8_t raw_be[2] = { 0U, 0U };
	uint8_t reg = TMP117_REG_TEMP_RESULT;
	rc = i2c_write_read(s_i2c1, DYAD_I2C_ADDR_TMP117, &reg, 1, raw_be, sizeof(raw_be));
	if (rc < 0) {
		*temp_x100_out = TMP117_TEMP_UNAVAILABLE;
		return rc;
	}

	*temp_x100_out = tmp117_bytes_to_centi_c(raw_be);
	return 0;
}

int drv_tmp117_read_centi_c(int16_t *temp_x100_out)
{
	if (temp_x100_out == NULL) {
		return -EINVAL;
	}
	int rc = drv_tmp117_trigger_oneshot();
	if (rc < 0) {
		*temp_x100_out = TMP117_TEMP_UNAVAILABLE;
		return rc;
	}

	/* Blocking wait for Data_Ready (bit 13), max 250 ms — intended for boot POST only */
	for (int attempt = 0; attempt < 25; attempt++) {
		k_msleep(10);
		rc = drv_tmp117_fetch_centi_c(temp_x100_out);
		if (rc == 0) {
			return 0;
		}
		if (rc != -EAGAIN) {
			return rc;
		}
	}

	*temp_x100_out = TMP117_TEMP_UNAVAILABLE;
	return -ETIMEDOUT;
}

int drv_tmp117_set_sleep(bool sleep)
{
	if (!s_ready) {
		return 0;
	}
	if (sleep) {
		return reg_write16(TMP117_REG_CONFIG, TMP117_CFG_MOD_SHUTDOWN);
	}
	return 0;
}
