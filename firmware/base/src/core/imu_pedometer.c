/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "imu_pedometer.h"

#include <math.h>
#include <string.h>

/* Step cadence bounds at 25 Hz: 0.4 Hz (2.5 s) .. 3.5 Hz (0.28 s -> 7 samples) */
#define PEDO_MIN_STEP_SAMPLES     7U
#define PEDO_MIN_PEAK_MG          140.0f
#define PEDO_MAX_PEAK_MG          2500.0f

void imu_pedometer_init(imu_pedometer_t *p)
{
	if (p == NULL) {
		return;
	}
	memset(p, 0, sizeof(*p));
	p->grav_ema_mg = 1000.0f;
	p->peak_thresh_mg = 180.0f;
}

bool imu_pedometer_update(imu_pedometer_t *p, int16_t ax_mg, int16_t ay_mg, int16_t az_mg)
{
	if (p == NULL) {
		return false;
	}

	p->sample_idx++;

	float fx = (float)ax_mg;
	float fy = (float)ay_mg;
	float fz = (float)az_mg;
	float norm = sqrtf((fx * fx) + (fy * fy) + (fz * fz));

	if (norm > 65535.0f) {
		p->last_norm_mg = 65535U;
	} else {
		p->last_norm_mg = (uint16_t)(norm + 0.5f);
	}

	if (!p->primed) {
		p->grav_ema_mg = norm;
		p->dyn_ema_mg  = 0.0f;
		p->rms_var_ema = 0.0f;
		p->primed = true;
		return false;
	}

	/* Slow gravity baseline estimate */
	p->grav_ema_mg = (0.95f * p->grav_ema_mg) + (0.05f * norm);
	float dyn = norm - p->grav_ema_mg;

	/* Smooth dynamic signal (3-tap-like IIR) for peak detection */
	p->dyn_ema_mg = (0.55f * p->dyn_ema_mg) + (0.45f * dyn);

	/* Dynamic motion variance for PPG motion-artifact gating */
	p->rms_var_ema = (0.92f * p->rms_var_ema) + (0.08f * (dyn * dyn));

	/* Adaptive step threshold tracking dynamic envelope */
	float abs_dyn = fabsf(p->dyn_ema_mg);
	float target_thresh = abs_dyn * 0.70f;
	if (target_thresh < PEDO_MIN_PEAK_MG) {
		target_thresh = PEDO_MIN_PEAK_MG;
	}
	p->peak_thresh_mg = (0.94f * p->peak_thresh_mg) + (0.06f * target_thresh);
	if (p->peak_thresh_mg < PEDO_MIN_PEAK_MG) {
		p->peak_thresh_mg = PEDO_MIN_PEAK_MG;
	}

	/* Local maximum check on smoothed dynamic acceleration */
	float y_prev = p->prev2;
	float y_mid  = p->prev1;
	float y_curr = p->dyn_ema_mg;
	bool step_detected = false;

	if ((y_mid > y_prev) && (y_mid >= y_curr) &&
	    (y_mid >= p->peak_thresh_mg) && (y_mid <= PEDO_MAX_PEAK_MG)) {
		uint32_t dt = p->sample_idx - p->last_step_idx;
		if ((p->last_step_idx == 0U) || (dt >= PEDO_MIN_STEP_SAMPLES)) {
			p->last_step_idx = p->sample_idx;
			p->steps_total++;
			if (p->steps_in_min < UINT16_MAX) {
				p->steps_in_min++;
			}
			step_detected = true;
		}
	}

	p->prev2 = p->prev1;
	p->prev1 = p->dyn_ema_mg;
	return step_detected;
}

float imu_pedometer_motion_rms_mg(const imu_pedometer_t *p)
{
	if ((p == NULL) || (p->rms_var_ema <= 0.0f)) {
		return 0.0f;
	}
	return sqrtf(p->rms_var_ema);
}

uint32_t imu_pedometer_total_steps(const imu_pedometer_t *p)
{
	return (p != NULL) ? p->steps_total : 0U;
}

uint16_t imu_pedometer_consume_min_steps(imu_pedometer_t *p)
{
	if (p == NULL) {
		return 0U;
	}
	uint16_t v = p->steps_in_min;
	p->steps_in_min = 0U;
	return v;
}

void imu_pedometer_reset_daily(imu_pedometer_t *p)
{
	if (p == NULL) {
		return;
	}
	p->steps_total = 0U;
	p->steps_in_min = 0U;
}
