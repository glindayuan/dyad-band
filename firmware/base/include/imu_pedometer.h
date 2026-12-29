/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Lightweight 25 Hz 3-axis accelerometer step counter and dynamic motion-RMS
 * estimator (feeds both daily step count and PPG motion-artifact gating).
 */

#ifndef IMU_PEDOMETER_H_
#define IMU_PEDOMETER_H_

#include <stdbool.h>
#include <stdint.h>

#define IMU_PEDO_SAMPLE_HZ        25U

typedef struct {
	bool     primed;
	float    grav_ema_mg;      /* Low-pass gravity magnitude (~1000 mg) */
	float    dyn_ema_mg;       /* Smoothed dynamic acceleration magnitude */
	float    rms_var_ema;      /* Exponential moving variance (mg^2) */
	float    prev1;
	float    prev2;
	float    peak_thresh_mg;
	uint32_t sample_idx;
	uint32_t last_step_idx;
	uint32_t steps_total;
	uint16_t steps_in_min;
	uint16_t last_norm_mg;
} imu_pedometer_t;

void imu_pedometer_init(imu_pedometer_t *p);

/**
 * Process one 25 Hz 3-axis accelerometer sample in milli-g (1g = 1000 mg).
 * Returns true if a new step was detected on this sample.
 */
bool imu_pedometer_update(imu_pedometer_t *p, int16_t ax_mg, int16_t ay_mg, int16_t az_mg);

/**
 * Current dynamic motion RMS in mg (0 when stationary, >150 mg during brisk motion).
 */
float imu_pedometer_motion_rms_mg(const imu_pedometer_t *p);

uint32_t imu_pedometer_total_steps(const imu_pedometer_t *p);
uint16_t imu_pedometer_consume_min_steps(imu_pedometer_t *p);
void imu_pedometer_reset_daily(imu_pedometer_t *p);

#endif /* IMU_PEDOMETER_H_ */
