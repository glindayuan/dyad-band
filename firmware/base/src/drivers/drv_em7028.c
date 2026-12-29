/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * EM7028 525nm Green Optical PPG Heart-Rate Sensor driver (I2C1 0x24).
 */

#include "dyad_config.h"
#include "dyad_sensors.h"
#include "em7028_regs.h"

#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(drv_em7028, LOG_LEVEL_INF);

static const struct device *const s_i2c1 = DEVICE_DT_GET(DT_NODELABEL(i2c1));
static const struct gpio_dt_spec s_opt_pwr_en =
	GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), opt_pwr_en_gpios);
static const struct gpio_dt_spec s_opt_rst =
	GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), opt_rst_gpios);
static const struct gpio_dt_spec s_opt_int =
	GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), opt_int_gpios);

static bool s_ready;
static uint8_t s_pid;
static uint8_t s_led_drv = EM7028_LED_DRV_DEFAULT;

static int reg_write(uint8_t reg, uint8_t val)
{
	uint8_t buf[2] = { reg, val };
	return i2c_write(s_i2c1, buf, sizeof(buf), DYAD_I2C_ADDR_EM7028);
}

static int reg_read(uint8_t reg, uint8_t *dst, size_t len)
{
	return i2c_write_read(s_i2c1, DYAD_I2C_ADDR_EM7028, &reg, 1, dst, len);
}

static int configure_continuous_mode(uint8_t led_drv)
{
	/* Safe reconfiguration: halt sampling first before touching gain/LED regs */
	int rc = reg_write(EM7028_REG_HRS_CFG, EM7028_CFG_STANDBY);
	if (rc < 0) {
		return rc;
	}
	k_msleep(20);

	rc = reg_write(EM7028_REG_HRS2_DATA_OFFSET, 0x00U);
	if (rc < 0) {
		return rc;
	}
	rc = reg_write(EM7028_REG_HRS1_CTRL, EM7028_HRS1_CTRL_DEFAULT);
	if (rc < 0) {
		return rc;
	}
	rc = reg_write(EM7028_REG_INT_CTRL,
		       (uint8_t)(EM7028_INT_CTRL_BASE | (led_drv & 0x07U)));
	if (rc < 0) {
		return rc;
	}

	/* Enable continuous green PPG mode (HRS1_EN = bit 3) */
	return reg_write(EM7028_REG_HRS_CFG, EM7028_CFG_HRS1_EN);
}

int drv_em7028_init(void)
{
	s_ready = false;
	s_pid = 0U;
	s_led_drv = EM7028_LED_DRV_DEFAULT;

	/*
	 * Configure SplitBand-OPT-8P auxiliary control pins cleanly (EVT-2 compatible).
	 * Disconnect OPT_INT (P1.06) while polling in EVT-1 so open-drain EM7028 INT
	 * never floats and leaks current in low-power sleep.
	 */
	if (gpio_is_ready_dt(&s_opt_pwr_en)) {
		(void)gpio_pin_configure_dt(&s_opt_pwr_en, GPIO_OUTPUT_ACTIVE);
	}
	if (gpio_is_ready_dt(&s_opt_rst)) {
		(void)gpio_pin_configure_dt(&s_opt_rst, GPIO_OUTPUT_INACTIVE);
	}
	if (gpio_is_ready_dt(&s_opt_int)) {
		(void)gpio_pin_configure_dt(&s_opt_int, GPIO_DISCONNECTED);
	}

	if (!device_is_ready(s_i2c1)) {
		LOG_ERR("I2C1 bus not ready");
		return -ENODEV;
	}

	uint8_t pid = 0U;
	int rc = reg_read(EM7028_REG_PID, &pid, 1);
	if (rc < 0) {
		LOG_ERR("EM7028 not responding on I2C1 0x%02X (%d)",
			DYAD_I2C_ADDR_EM7028, rc);
		return -ENODEV;
	}
	s_pid = pid;
	if (pid != EM7028_PID_EXPECTED) {
		LOG_ERR("EM7028 unexpected PID=0x%02X (expected 0x%02X)",
			pid, EM7028_PID_EXPECTED);
		return -ENODEV;
	}

	rc = configure_continuous_mode(s_led_drv);
	if (rc < 0) {
		LOG_ERR("EM7028 init sequence failed (%d)", rc);
		return rc;
	}

	s_ready = true;
	LOG_INF("EM7028 ready on I2C1 0x%02X (PID=0x%02X, LED_DRV=%u)",
		DYAD_I2C_ADDR_EM7028, s_pid, s_led_drv);
	return 0;
}

bool drv_em7028_is_ready(void)
{
	return s_ready;
}

uint8_t drv_em7028_pid(void)
{
	return s_pid;
}

int drv_em7028_read_ppg(uint16_t *raw_out)
{
	if ((!s_ready) || (raw_out == NULL)) {
		return -ENODEV;
	}

	/* Single atomic 2-byte I2C burst read (0x30 low, 0x31 high) avoids MSB/LSB tearing */
	uint8_t buf[2] = { 0U, 0U };
	int rc = reg_read(EM7028_REG_HRS1_DATA0_L, buf, sizeof(buf));
	if (rc < 0) {
		return rc;
	}

	*raw_out = ((uint16_t)buf[1] << 8) | (uint16_t)buf[0];
	return 0;
}

int drv_em7028_adjust_led_current(int8_t step)
{
	if ((!s_ready) || (step == 0)) {
		return 0;
	}
	int next = (int)s_led_drv + (int)step;
	if (next < (int)EM7028_LED_DRV_MIN) {
		next = (int)EM7028_LED_DRV_MIN;
	} else if (next > (int)EM7028_LED_DRV_MAX) {
		next = (int)EM7028_LED_DRV_MAX;
	}
	if ((uint8_t)next == s_led_drv) {
		return 0;
	}

	s_led_drv = (uint8_t)next;
	int rc = reg_write(EM7028_REG_INT_CTRL,
			   (uint8_t)(EM7028_INT_CTRL_BASE | (s_led_drv & 0x07U)));
	if (rc == 0) {
		LOG_DBG("EM7028 AGC LED_DRV -> %u", s_led_drv);
		return 1; /* Positive indicates actual hardware step change */
	}
	return rc;
}

int drv_em7028_set_sleep(bool sleep)
{
	if (!s_ready) {
		return 0;
	}
	if (sleep) {
		int rc = reg_write(EM7028_REG_HRS_CFG, EM7028_CFG_STANDBY);
		/* Disconnect OPT_RST before cutting OPT_PWR_EN to prevent EVT-2 back-powering */
		if (gpio_is_ready_dt(&s_opt_rst)) {
			(void)gpio_pin_configure_dt(&s_opt_rst, GPIO_DISCONNECTED);
		}
		if (gpio_is_ready_dt(&s_opt_pwr_en)) {
			(void)gpio_pin_set_dt(&s_opt_pwr_en, 0);
		}
		return rc;
	}
	if (gpio_is_ready_dt(&s_opt_pwr_en)) {
		(void)gpio_pin_set_dt(&s_opt_pwr_en, 1);
		k_msleep(5);
	}
	if (gpio_is_ready_dt(&s_opt_rst)) {
		(void)gpio_pin_configure_dt(&s_opt_rst, GPIO_OUTPUT_INACTIVE);
	}
	return configure_continuous_mode(s_led_drv);
}
