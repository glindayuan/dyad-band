/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * 0827 Vibration Motor (PWM0 Ch0 P0.22, hard duty-cycle clamp <= 75% for 3.3V
 * motor on 4.2V VBAT) and +Y Side Wall (+5.5, +9.5 mm) Micro-Glow Status LED (PWM0 Ch1 P0.17).
 */

#include "dyad_config.h"
#include "dyad_sensors.h"
#include "haptics_guard.h"

#include <errno.h>
#include <zephyr/device.h>
#include <zephyr/drivers/pwm.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/pm/device.h>

LOG_MODULE_REGISTER(drv_haptics_led, LOG_LEVEL_INF);

static const struct pwm_dt_spec s_motor_pwm =
	PWM_DT_SPEC_GET(DT_ALIAS(motor_pwm));
static const struct pwm_dt_spec s_led_pwm =
	PWM_DT_SPEC_GET(DT_ALIAS(status_led_pwm));

static K_MUTEX_DEFINE(s_pwm_lock);
static haptic_seq_t s_haptic_seq;
static dyad_led_mode_t s_led_mode = DYAD_LED_OFF;
static uint8_t s_led_phase;
static uint8_t s_motor_duty;
static uint8_t s_led_duty;
static bool s_pwm_suspended;
static bool s_ready;

static void pwm_ensure_awake_locked(void)
{
	if (s_pwm_suspended) {
		(void)pm_device_action_run(s_motor_pwm.dev, PM_DEVICE_ACTION_RESUME);
		s_pwm_suspended = false;
	}
}

static void pwm_suspend_if_idle_locked(void)
{
	if ((s_motor_duty == 0U) && (s_led_duty == 0U) && (!s_pwm_suspended)) {
		(void)pm_device_action_run(s_motor_pwm.dev, PM_DEVICE_ACTION_SUSPEND);
		s_pwm_suspended = true;
	}
}

static int motor_apply_duty_locked(uint8_t duty_pct)
{
	if (!s_ready) {
		return -ENODEV;
	}
	uint8_t safe_pct = haptics_clamp_duty_pct(duty_pct);
	if (safe_pct > 0U) {
		pwm_ensure_awake_locked();
	} else if (s_pwm_suspended) {
		s_motor_duty = 0U;
		return 0;
	}
	uint32_t pulse_ns = haptics_duty_to_pulse_ns(safe_pct, s_motor_pwm.period);
	int rc = pwm_set_dt(&s_motor_pwm, s_motor_pwm.period, pulse_ns);
	s_motor_duty = safe_pct;
	pwm_suspend_if_idle_locked();
	return rc;
}

static int led_apply_brightness_locked(uint8_t pct)
{
	if (!s_ready) {
		return -ENODEV;
	}
	/* Keep micro-glow LED tasteful & low-power (cap at 30%) */
	if (pct > 30U) {
		pct = 30U;
	}
	if (pct > 0U) {
		pwm_ensure_awake_locked();
	} else if (s_pwm_suspended) {
		s_led_duty = 0U;
		return 0;
	}
	uint32_t pulse_ns = (uint32_t)(((uint64_t)s_led_pwm.period * (uint64_t)pct) / 100ULL);
	int rc = pwm_set_dt(&s_led_pwm, s_led_pwm.period, pulse_ns);
	s_led_duty = pct;
	pwm_suspend_if_idle_locked();
	return rc;
}

static void haptic_step_work_fn(struct k_work *work)
{
	k_mutex_lock(&s_pwm_lock, K_FOREVER);
	uint8_t next_duty = 0U;
	uint16_t next_ms = haptics_seq_next(&s_haptic_seq, &next_duty);
	(void)motor_apply_duty_locked(next_duty);
	k_mutex_unlock(&s_pwm_lock);

	if (next_ms > 0U) {
		(void)k_work_reschedule(k_work_delayable_from_work(work), K_MSEC(next_ms));
	}
}

static K_WORK_DELAYABLE_DEFINE(s_haptic_work, haptic_step_work_fn);

static void led_anim_work_fn(struct k_work *work)
{
	struct k_work_delayable *dwork = k_work_delayable_from_work(work);
	int32_t next_delay_ms = -1;

	k_mutex_lock(&s_pwm_lock, K_FOREVER);
	switch (s_led_mode) {
	case DYAD_LED_OFF:
		(void)led_apply_brightness_locked(0U);
		break;

	case DYAD_LED_POST_PASS:
		/* Two crisp low-power pulses then off */
		if ((s_led_phase == 0U) || (s_led_phase == 2U)) {
			(void)led_apply_brightness_locked(20U);
			s_led_phase++;
			next_delay_ms = 120;
		} else if (s_led_phase == 1U) {
			(void)led_apply_brightness_locked(0U);
			s_led_phase++;
			next_delay_ms = 100;
		} else {
			(void)led_apply_brightness_locked(0U);
			s_led_mode = DYAD_LED_OFF;
		}
		break;

	case DYAD_LED_POST_WARN:
		/* Single steady 400ms micro-glow (e.g. SPA06 DNP) */
		if (s_led_phase == 0U) {
			(void)led_apply_brightness_locked(15U);
			s_led_phase++;
			next_delay_ms = 400;
		} else {
			(void)led_apply_brightness_locked(0U);
			s_led_mode = DYAD_LED_OFF;
		}
		break;

	case DYAD_LED_POST_FAIL:
		/* Rapid triple flash */
		if (s_led_phase < 6U) {
			(void)led_apply_brightness_locked(((s_led_phase % 2U) == 0U) ? 25U : 0U);
			s_led_phase++;
			next_delay_ms = 120;
		} else {
			(void)led_apply_brightness_locked(0U);
			s_led_mode = DYAD_LED_OFF;
		}
		break;

	case DYAD_LED_ADV_PULSE:
		/* Brief 40ms micro-pulse every 4s while advertising */
		if ((s_led_phase % 2U) == 0U) {
			(void)led_apply_brightness_locked(10U);
			s_led_phase++;
			next_delay_ms = 40;
		} else {
			(void)led_apply_brightness_locked(0U);
			s_led_phase++;
			next_delay_ms = 3960;
		}
		break;

	case DYAD_LED_CHARGING_GLOW: {
		static const uint8_t breath[] = { 3U, 8U, 15U, 22U, 15U, 8U, 3U, 0U };
		uint8_t idx = s_led_phase % (uint8_t)ARRAY_SIZE(breath);
		(void)led_apply_brightness_locked(breath[idx]);
		s_led_phase++;
		next_delay_ms = 250;
		break;
	}

	case DYAD_LED_CHARGED_FULL:
		/* Steady 5% micro-glow when charge completed and still seated on dock */
		(void)led_apply_brightness_locked(5U);
		break;
	}
	k_mutex_unlock(&s_pwm_lock);

	if (next_delay_ms >= 0) {
		(void)k_work_reschedule(dwork, K_MSEC(next_delay_ms));
	}
}

static K_WORK_DELAYABLE_DEFINE(s_led_work, led_anim_work_fn);

int drv_haptics_led_init(void)
{
	haptics_seq_init(&s_haptic_seq);
	s_ready = false;
	s_pwm_suspended = false;
	s_motor_duty = 0U;
	s_led_duty = 0U;

	if (!pwm_is_ready_dt(&s_motor_pwm) || !pwm_is_ready_dt(&s_led_pwm)) {
		LOG_ERR("PWM0 controller not ready");
		return -ENODEV;
	}

	k_mutex_lock(&s_pwm_lock, K_FOREVER);
	s_ready = true;
	(void)motor_apply_duty_locked(0U);
	(void)led_apply_brightness_locked(0U);
	k_mutex_unlock(&s_pwm_lock);

	LOG_INF("Haptics (0827 <=%u%% clamp) & micro-glow LED ready",
		DYAD_MOTOR_MAX_DUTY_PCT);
	return 0;
}

int drv_haptics_trigger(haptic_pattern_t pat)
{
	if (!s_ready) {
		return -ENODEV;
	}

	(void)k_work_cancel_delayable(&s_haptic_work);
	k_mutex_lock(&s_pwm_lock, K_FOREVER);
	uint8_t duty = 0U;
	uint16_t dur_ms = haptics_seq_start(&s_haptic_seq, pat, &duty);
	int rc = motor_apply_duty_locked(duty);
	k_mutex_unlock(&s_pwm_lock);

	if ((rc == 0) && (dur_ms > 0U)) {
		(void)k_work_reschedule(&s_haptic_work, K_MSEC(dur_ms));
	}
	return rc;
}

int drv_haptics_stop(void)
{
	(void)k_work_cancel_delayable(&s_haptic_work);
	k_mutex_lock(&s_pwm_lock, K_FOREVER);
	haptics_seq_init(&s_haptic_seq);
	int rc = motor_apply_duty_locked(0U);
	k_mutex_unlock(&s_pwm_lock);
	return rc;
}

int drv_led_set_mode(dyad_led_mode_t mode)
{
	if (!s_ready) {
		return -ENODEV;
	}

	k_mutex_lock(&s_pwm_lock, K_FOREVER);
	if ((mode == s_led_mode) && (mode != DYAD_LED_POST_PASS) &&
	    (mode != DYAD_LED_POST_WARN) && (mode != DYAD_LED_POST_FAIL)) {
		k_mutex_unlock(&s_pwm_lock);
		return 0;
	}
	k_mutex_unlock(&s_pwm_lock);

	(void)k_work_cancel_delayable(&s_led_work);

	k_mutex_lock(&s_pwm_lock, K_FOREVER);
	s_led_mode = mode;
	s_led_phase = 0U;
	if (mode == DYAD_LED_OFF) {
		int rc = led_apply_brightness_locked(0U);
		k_mutex_unlock(&s_pwm_lock);
		return rc;
	}
	k_mutex_unlock(&s_pwm_lock);

	(void)k_work_reschedule(&s_led_work, K_NO_WAIT);
	return 0;
}

dyad_led_mode_t drv_led_get_mode(void)
{
	k_mutex_lock(&s_pwm_lock, K_FOREVER);
	dyad_led_mode_t mode = s_led_mode;
	k_mutex_unlock(&s_pwm_lock);
	return mode;
}

int drv_haptics_led_sleep(bool sleep)
{
	if (sleep) {
		(void)drv_haptics_stop();
		(void)drv_led_set_mode(DYAD_LED_OFF);
	}
	return 0;
}
