/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Battery SAADC (VBAT_ADC P0.04/AIN2 via 1M/1M divider for primary 501420 + 1S PCM
 * 95-135 mAh / drop-in compat 401420 + 1S PCM 75-110 mAh LiPo), VBUS_DET (P0.07),
 * TP4057-42 CHRG_STAT# (P0.26, ~100 mA CC @ Rprog=10k, 0.74C-1.05C on 501420),
 * and DRV5032FA omnipolar Hall sensor (P0.02, dual-edge IRQ).
 */

#include "dyad_config.h"
#include "dyad_sensors.h"
#include "pwr_battery.h"

#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(drv_power, LOG_LEVEL_INF);

static const struct adc_dt_spec s_vbat_adc =
	ADC_DT_SPEC_GET(DT_PATH(zephyr_user));
static const struct gpio_dt_spec s_hall_gpio =
	GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), hall_gpios);
static const struct gpio_dt_spec s_vbus_gpio =
	GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), vbus_det_gpios);
static const struct gpio_dt_spec s_chrg_gpio =
	GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), chrg_stat_gpios);

/*
 * HW P0-5 SAFETY GUARD (Arch 1 bottom skin-facing charging pad):
 * Zephyr has no built-in GPIO_INPUT_NOPULL macro; plain GPIO_INPUT without
 * GPIO_PULL_UP or GPIO_PULL_DOWN configures high-Z NOPULL on nRF52840.
 * P0.07 (VBUS_DET) MUST NEVER enable internal pull-up, otherwise pull-up bias
 * feeds through the 100k/100k divider to the exposed bottom 5V pad touching
 * skin sweat and causes galvanic/electrolytic corrosion + false VBUS detects.
 */
#define DYAD_GPIO_INPUT_NOPULL  (GPIO_INPUT)

static struct gpio_callback s_hall_cb_data;
static dyad_hall_cb_t s_user_hall_cb;
static bool s_hall_docked;
static bool s_adc_ready;

static void hall_debounce_work_fn(struct k_work *work)
{
	ARG_UNUSED(work);
	int level = gpio_pin_get_dt(&s_hall_gpio);
	if (level < 0) {
		return;
	}

	bool docked = (level > 0); /* GPIO_ACTIVE_LOW handled by Zephyr _dt API */
	if (docked != s_hall_docked) {
		s_hall_docked = docked;
		LOG_INF("DRV5032 Hall debounced state: %s", docked ? "DOCKED" : "UNDOCKED");
		if (s_user_hall_cb != NULL) {
			s_user_hall_cb(docked);
		}
	}
}

static K_WORK_DELAYABLE_DEFINE(s_hall_debounce_work, hall_debounce_work_fn);

static void hall_isr(const struct device *dev, struct gpio_callback *cb, uint32_t pins)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(cb);
	ARG_UNUSED(pins);
	(void)k_work_reschedule(&s_hall_debounce_work, K_MSEC(DYAD_HALL_DEBOUNCE_MS));
}

int drv_power_init(dyad_hall_cb_t hall_cb)
{
	s_user_hall_cb = hall_cb;
	s_adc_ready = false;

	/* 1. VBAT SAADC channel setup */
	if (!adc_is_ready_dt(&s_vbat_adc)) {
		LOG_ERR("VBAT SAADC device not ready");
		return -ENODEV;
	}
	int rc = adc_channel_setup_dt(&s_vbat_adc);
	if (rc < 0) {
		LOG_ERR("VBAT SAADC channel setup failed (%d)", rc);
		return rc;
	}
	s_adc_ready = true;

	/*
	 * 2. Charging detection GPIOs
	 *    HW P0-5 invariant: P0.07 (VBUS_DET) MUST stay strictly high-Z NOPULL
	 *    (never GPIO_PULL_UP / GPIO_PULL_DOWN) to prevent galvanic/electrolytic
	 *    corrosion on the bottom skin-facing 5V charging pad.
	 */
	BUILD_ASSERT((DT_GPIO_FLAGS(DT_PATH(zephyr_user), vbus_det_gpios) &
		      (GPIO_PULL_UP | GPIO_PULL_DOWN)) == 0U,
		     "HW P0-5 violation: VBUS_DET (P0.07) MUST be NOPULL");
	if (gpio_is_ready_dt(&s_vbus_gpio)) {
		gpio_flags_t vbus_flags = (s_vbus_gpio.dt_flags &
					   ~(gpio_flags_t)(GPIO_PULL_UP | GPIO_PULL_DOWN)) |
					  DYAD_GPIO_INPUT_NOPULL;
		(void)gpio_pin_configure(s_vbus_gpio.port, s_vbus_gpio.pin, vbus_flags);
	}
	if (gpio_is_ready_dt(&s_chrg_gpio)) {
		(void)gpio_pin_configure_dt(&s_chrg_gpio, GPIO_INPUT);
	}

	/* 3. DRV5032 Hall sensor (P0.02, dual-edge interrupt + 300ms DYAD_HALL_DEBOUNCE_MS) */
	if (!gpio_is_ready_dt(&s_hall_gpio)) {
		LOG_ERR("Hall GPIO device not ready");
		return -ENODEV;
	}
	rc = gpio_pin_configure_dt(&s_hall_gpio, GPIO_INPUT);
	if (rc < 0) {
		return rc;
	}

	int init_lvl = gpio_pin_get_dt(&s_hall_gpio);
	s_hall_docked = (init_lvl > 0);

	rc = gpio_pin_interrupt_configure_dt(&s_hall_gpio, GPIO_INT_EDGE_BOTH);
	if (rc < 0) {
		LOG_ERR("Hall dual-edge IRQ config failed (%d)", rc);
		return rc;
	}
	gpio_init_callback(&s_hall_cb_data, hall_isr, BIT(s_hall_gpio.pin));
	gpio_add_callback(s_hall_gpio.port, &s_hall_cb_data);

	LOG_INF("Power & Hall initialized (Hall=%s)", s_hall_docked ? "DOCKED" : "UNDOCKED");
	return 0;
}

int drv_power_sample(pwr_status_t *out)
{
	if ((!s_adc_ready) || (out == NULL)) {
		return -ENODEV;
	}

	int32_t mv_sum = 0;
	const int k_samples = 4;

	for (int i = 0; i < k_samples; i++) {
		int16_t raw = 0;
		struct adc_sequence seq = {
			.buffer = &raw,
			.buffer_size = sizeof(raw),
		};
		int rc = adc_sequence_init_dt(&s_vbat_adc, &seq);
		if (rc < 0) {
			return rc;
		}
		rc = adc_read_dt(&s_vbat_adc, &seq);
		if (rc < 0) {
			return rc;
		}
		int32_t mv = (int32_t)raw;
		rc = adc_raw_to_millivolts_dt(&s_vbat_adc, &mv);
		if (rc < 0) {
			return rc;
		}
		mv_sum += mv;
	}

	int32_t avg_pin_mv = mv_sum / k_samples;
	bool vbus = gpio_is_ready_dt(&s_vbus_gpio) && (gpio_pin_get_dt(&s_vbus_gpio) > 0);
	bool chrg = gpio_is_ready_dt(&s_chrg_gpio) && (gpio_pin_get_dt(&s_chrg_gpio) > 0);

	pwr_status_update(out, avg_pin_mv, vbus, chrg);
	return 0;
}

bool drv_power_poll_charger(pwr_status_t *st)
{
	if (st == NULL) {
		return false;
	}
	bool vbus = gpio_is_ready_dt(&s_vbus_gpio) && (gpio_pin_get_dt(&s_vbus_gpio) > 0);
	bool chrg = gpio_is_ready_dt(&s_chrg_gpio) && (gpio_pin_get_dt(&s_chrg_gpio) > 0);
	pwr_charge_state_t next_chg = pwr_eval_charge_state(vbus, chrg);

	bool changed = (vbus != st->vbus_present) || (next_chg != st->chg_state);
	st->vbus_present             = vbus;
	st->chrg_active_low_asserted = chrg;
	st->chg_state                = next_chg;
	st->low_battery              = (!vbus) && (st->soc_pct < DYAD_LOW_BATT_ALERT_PCT);
	return changed;
}

bool drv_power_hall_is_docked(void)
{
	return s_hall_docked;
}
