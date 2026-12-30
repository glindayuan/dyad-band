/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Mandatory Hardware Watchdog (WDT0), external 32.768 kHz LFXO verification,
 * and <50 uA System ON Idle / low-power peripheral suspension helpers.
 */

#include "dyad_ble.h"
#include "dyad_sensors.h"

#include <errno.h>
#include <nrfx.h>
#include <zephyr/device.h>
#include <zephyr/drivers/watchdog.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/pm/device.h>

LOG_MODULE_REGISTER(drv_wdt_pm, LOG_LEVEL_INF);

static const struct device *const s_wdt  = DEVICE_DT_GET(DT_ALIAS(watchdog0));
static const struct device *const s_i2c0 = DEVICE_DT_GET(DT_NODELABEL(i2c0));
static const struct device *const s_i2c1 = DEVICE_DT_GET(DT_NODELABEL(i2c1));
static const struct device *const s_adc  = DEVICE_DT_GET(DT_NODELABEL(adc));

static int s_wdt_channel_id = -1;
static bool s_buses_suspended;

int drv_wdt_init(uint32_t timeout_ms)
{
	if (!device_is_ready(s_wdt)) {
		LOG_ERR("Hardware WDT device not ready");
		return -ENODEV;
	}

	struct wdt_timeout_cfg cfg = {
		.window = {
			.min = 0U,
			.max = timeout_ms,
		},
		.callback = NULL,
		.flags = WDT_FLAG_RESET_SOC,
	};

	s_wdt_channel_id = wdt_install_timeout(s_wdt, &cfg);
	if (s_wdt_channel_id < 0) {
		LOG_ERR("WDT install timeout failed (%d)", s_wdt_channel_id);
		return s_wdt_channel_id;
	}

	int rc = wdt_setup(s_wdt, WDT_OPT_PAUSE_HALTED_BY_DBG);
	if (rc < 0) {
		LOG_ERR("WDT setup failed (%d)", rc);
		return rc;
	}

	LOG_INF("Hardware WDT armed (timeout=%u ms, pause-on-debug enabled)",
		(unsigned int)timeout_ms);
	return 0;
}

void drv_wdt_feed(void)
{
	if (s_wdt_channel_id >= 0) {
		(void)wdt_feed(s_wdt, s_wdt_channel_id);
	}
}

bool drv_clock_lfxo_is_running(void)
{
	uint32_t stat = NRF_CLOCK->LFCLKSTAT;
	bool running = ((stat & CLOCK_LFCLKSTAT_STATE_Msk) >> CLOCK_LFCLKSTAT_STATE_Pos) ==
		       CLOCK_LFCLKSTAT_STATE_Running;
	bool is_xtal = ((stat & CLOCK_LFCLKSTAT_SRC_Msk) >> CLOCK_LFCLKSTAT_SRC_Pos) ==
		       CLOCK_LFCLKSTAT_SRC_Xtal;
	return running && is_xtal;
}

static void pm_set_bus_suspend(const struct device *dev, bool suspend)
{
	if (!device_is_ready(dev)) {
		return;
	}
	enum pm_device_action act = suspend ? PM_DEVICE_ACTION_SUSPEND
					    : PM_DEVICE_ACTION_RESUME;
	(void)pm_device_action_run(dev, act);
}

void drv_pm_enter_low_power_sensors(bool sleep)
{
	if (sleep == s_buses_suspended) {
		return;
	}

	if (sleep) {
		/*
		 * Power down external sensors while I2C buses are awake.
		 * SPI2 and PWM0 manage their own PM suspend/resume automatically
		 * inside drv_spi_flash_sleep() and drv_haptics_led_sleep(true), so
		 * spontaneous Hall haptics or 60s Flash writes never touch a
		 * suspended peripheral.
		 */
		(void)drv_em7028_set_sleep(true);
		(void)drv_tmp117_set_sleep(true);
		(void)drv_spa06_set_sleep(true);
		(void)drv_bmi270_set_sleep(true);
		(void)drv_spi_flash_sleep();

		/*
		 * Protect charging / full-on-dock status LED indication while
		 * suspending sensors; always stop vibration motor cleanly.
		 */
		dyad_led_mode_t led_mode = drv_led_get_mode();
		if ((led_mode == DYAD_LED_CHARGING_GLOW) ||
		    (led_mode == DYAD_LED_CHARGED_FULL)) {
			(void)drv_haptics_stop();
		} else {
			(void)drv_haptics_led_sleep(true);
		}

		/* Transition I2C0/I2C1 pinctrl to low-power-enable sleep state */
		pm_set_bus_suspend(s_i2c0, true);
		pm_set_bus_suspend(s_i2c1, true);
		s_buses_suspended = true;
		LOG_INF("Entered low-power sensor suspend (System ON Idle target <50 uA)");
	} else {
		/* Wake I2C buses before re-enabling sensors */
		pm_set_bus_suspend(s_i2c1, false);
		pm_set_bus_suspend(s_i2c0, false);
		s_buses_suspended = false;

		(void)drv_bmi270_set_sleep(false);
		(void)drv_spa06_set_sleep(false);
		(void)drv_tmp117_set_sleep(false);
		(void)drv_em7028_set_sleep(false);
		LOG_INF("Resumed active sensor operation");
	}
}

int drv_pm_probe_em7028(uint16_t *raw_out)
{
	if ((raw_out == NULL) || (!drv_em7028_is_ready())) {
		return -ENODEV;
	}

	/*
	 * Lightweight off-wrist wake probe: resume ONLY I2C1 + EM7028 without
	 * waking BMI270, SPA06, TMP117, SPI2, or PWM0.
	 */
	bool was_suspended = s_buses_suspended;
	if (was_suspended) {
		pm_set_bus_suspend(s_i2c1, false);
	}
	int rc = drv_em7028_set_sleep(false);
	if (rc == 0) {
		k_msleep(25);
		rc = drv_em7028_read_ppg(raw_out);
	}
	(void)drv_em7028_set_sleep(true);
	if (was_suspended) {
		pm_set_bus_suspend(s_i2c1, true);
	}
	return rc;
}

void drv_pm_run_bench_sleep(uint16_t duration_sec)
{
	LOG_INF("Entering <50 uA bench sleep mode for %u s (BLE off, all sensors off)",
		(unsigned int)duration_sec);

	/* Allow any pending BLE 0x0002 Indicate ACK to flush over the air first */
	k_msleep(250);

	(void)dyad_ble_set_advertising(false);
	(void)dyad_ble_disconnect_all();

	/* Wait briefly for active BLE connections to terminate cleanly */
	for (int i = 0; i < 25; i++) {
		if (dyad_ble_conn_count() == 0U) {
			break;
		}
		k_msleep(20);
	}

	drv_pm_enter_low_power_sensors(true);
	/* Bench <50 uA static current measurement must force LED & PWM0 OFF */
	(void)drv_haptics_led_sleep(true);
	pm_set_bus_suspend(s_adc, true);

	/*
	 * Sleep in WDT-safe slices (<= half of CONFIG_DYAD_WDT_TIMEOUT_MS,
	 * clamped to [500, 3000] ms) so System ON Idle stays >99.9% active
	 * without ever risking a watchdog reset even at 2000 ms WDT timeout.
	 */
	uint32_t slice_ms = (uint32_t)CONFIG_DYAD_WDT_TIMEOUT_MS / 2U;
	if (slice_ms < 500U) {
		slice_ms = 500U;
	} else if (slice_ms > 3000U) {
		slice_ms = 3000U;
	}

	uint32_t remaining_ms = ((duration_sec == 0U) ? 30UL : (uint32_t)duration_sec) * 1000UL;
	while (remaining_ms > 0UL) {
		uint32_t step = (remaining_ms > slice_ms) ? slice_ms : remaining_ms;
		k_msleep((int32_t)step);
		drv_wdt_feed();
		remaining_ms -= step;
	}

	pm_set_bus_suspend(s_adc, false);
	drv_pm_enter_low_power_sensors(false);
	(void)dyad_ble_set_advertising(true);
	LOG_INF("Exited bench sleep mode; BLE advertising resumed");
}
