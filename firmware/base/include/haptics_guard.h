/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * 0827 coin vibration motor safety guard (hard duty-cycle clamp <= 75% for
 * 3.3V motor wired to 4.2V VBAT) and non-blocking haptic pattern sequencer.
 */

#ifndef HAPTICS_GUARD_H_
#define HAPTICS_GUARD_H_

#include <stdbool.h>
#include <stdint.h>

typedef enum {
	HAPTIC_PAT_NONE          = 0,
	HAPTIC_PAT_SHORT_CONFIRM = 1, /* 80ms @ 65% (Hall dock confirm / UI ack) */
	HAPTIC_PAT_DOUBLE_ALERT  = 2, /* 120ms on / 100ms off / 120ms on @ 70% (anti-loss) */
	HAPTIC_PAT_LONG_ALERT    = 3, /* 400ms @ 75% (max HR / urgent alert) */
	HAPTIC_PAT_RECOVERY_OK   = 4, /* 90ms on / 70ms off / 90ms on @ 60% (gym HR recovery) */
	HAPTIC_PAT_POST_CHIRP    = 5, /* 60ms @ 55% (boot POST verification) */
} haptic_pattern_t;

typedef struct {
	uint8_t  duty_pct;    /* Always <= DYAD_MOTOR_MAX_DUTY_PCT (75%) */
	uint16_t duration_ms; /* 0 = end of pattern */
} haptic_step_t;

typedef struct {
	haptic_pattern_t active_pattern;
	uint8_t          step_idx;
	bool             running;
	uint8_t          current_duty_pct;
} haptic_seq_t;

/**
 * Clamp requested duty cycle percentage to safe [0 .. 75%] range for 0827 motor.
 */
uint8_t haptics_clamp_duty_pct(uint32_t requested_pct);

/**
 * Convert clamped duty percentage and PWM period (ns) to safe pulse width (ns).
 * Guarantees pulse_ns <= (period_ns * 75) / 100.
 */
uint32_t haptics_duty_to_pulse_ns(uint32_t requested_pct, uint32_t period_ns);

void haptics_seq_init(haptic_seq_t *seq);

/**
 * Start a haptic pattern. Returns first step's duration_ms (0 if invalid/none)
 * and sets *out_duty_pct (guaranteed <= 75%).
 */
uint16_t haptics_seq_start(haptic_seq_t *seq, haptic_pattern_t pat, uint8_t *out_duty_pct);

/**
 * Advance to next pattern step when current step timer expires.
 * Returns next duration_ms (0 means pattern finished and motor MUST be turned off).
 */
uint16_t haptics_seq_next(haptic_seq_t *seq, uint8_t *out_duty_pct);

/**
 * Return total active motor-ON duration (ms) for a predefined haptic pattern
 * (excluding silent gaps). Used for HW P0-5 TMP117 thermal-rise guard (> 1.0 s).
 */
uint16_t haptics_pattern_on_duration_ms(haptic_pattern_t pat);

#endif /* HAPTICS_GUARD_H_ */
