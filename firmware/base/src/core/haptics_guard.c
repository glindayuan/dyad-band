/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "haptics_guard.h"
#include "dyad_config.h"

#include <stddef.h>
#include <string.h>

/* All pattern steps strictly respect DYAD_MOTOR_MAX_DUTY_PCT (<= 75%) */
static const haptic_step_t k_pat_short_confirm[] = {
	{ 65U,  80U },
	{  0U,   0U },
};

static const haptic_step_t k_pat_double_alert[] = {
	{ 70U, 120U },
	{  0U, 100U },
	{ 70U, 120U },
	{  0U,   0U },
};

static const haptic_step_t k_pat_long_alert[] = {
	{ 75U, 400U },
	{  0U,   0U },
};

static const haptic_step_t k_pat_recovery_ok[] = {
	{ 60U,  90U },
	{  0U,  70U },
	{ 60U,  90U },
	{  0U,   0U },
};

static const haptic_step_t k_pat_post_chirp[] = {
	{ 55U,  60U },
	{  0U,   0U },
};

static const haptic_step_t *pattern_table(haptic_pattern_t pat)
{
	switch (pat) {
	case HAPTIC_PAT_SHORT_CONFIRM:
		return k_pat_short_confirm;
	case HAPTIC_PAT_DOUBLE_ALERT:
		return k_pat_double_alert;
	case HAPTIC_PAT_LONG_ALERT:
		return k_pat_long_alert;
	case HAPTIC_PAT_RECOVERY_OK:
		return k_pat_recovery_ok;
	case HAPTIC_PAT_POST_CHIRP:
		return k_pat_post_chirp;
	default:
		return NULL;
	}
}

uint8_t haptics_clamp_duty_pct(uint32_t requested_pct)
{
	if (requested_pct > DYAD_MOTOR_MAX_DUTY_PCT) {
		return DYAD_MOTOR_MAX_DUTY_PCT;
	}
	return (uint8_t)requested_pct;
}

uint32_t haptics_duty_to_pulse_ns(uint32_t requested_pct, uint32_t period_ns)
{
	uint8_t safe_pct = haptics_clamp_duty_pct(requested_pct);
	uint64_t pulse = ((uint64_t)period_ns * (uint64_t)safe_pct) / 100ULL;
	uint64_t max_pulse = ((uint64_t)period_ns * (uint64_t)DYAD_MOTOR_MAX_DUTY_PCT) / 100ULL;
	if (pulse > max_pulse) {
		pulse = max_pulse;
	}
	return (uint32_t)pulse;
}

void haptics_seq_init(haptic_seq_t *seq)
{
	if (seq == NULL) {
		return;
	}
	memset(seq, 0, sizeof(*seq));
}

uint16_t haptics_seq_start(haptic_seq_t *seq, haptic_pattern_t pat, uint8_t *out_duty_pct)
{
	if (out_duty_pct != NULL) {
		*out_duty_pct = 0U;
	}
	if (seq == NULL) {
		return 0U;
	}

	const haptic_step_t *tbl = pattern_table(pat);
	if ((tbl == NULL) || (tbl[0].duration_ms == 0U)) {
		seq->active_pattern   = HAPTIC_PAT_NONE;
		seq->step_idx         = 0U;
		seq->running          = false;
		seq->current_duty_pct = 0U;
		return 0U;
	}

	uint8_t safe_duty = haptics_clamp_duty_pct(tbl[0].duty_pct);
	seq->active_pattern   = pat;
	seq->step_idx         = 0U;
	seq->running          = true;
	seq->current_duty_pct = safe_duty;

	if (out_duty_pct != NULL) {
		*out_duty_pct = safe_duty;
	}
	return tbl[0].duration_ms;
}

uint16_t haptics_seq_next(haptic_seq_t *seq, uint8_t *out_duty_pct)
{
	if (out_duty_pct != NULL) {
		*out_duty_pct = 0U;
	}
	if ((seq == NULL) || (!seq->running)) {
		return 0U;
	}

	const haptic_step_t *tbl = pattern_table(seq->active_pattern);
	if (tbl == NULL) {
		seq->running = false;
		seq->current_duty_pct = 0U;
		return 0U;
	}

	seq->step_idx++;
	if (tbl[seq->step_idx].duration_ms == 0U) {
		seq->active_pattern   = HAPTIC_PAT_NONE;
		seq->step_idx         = 0U;
		seq->running          = false;
		seq->current_duty_pct = 0U;
		return 0U;
	}

	uint8_t safe_duty = haptics_clamp_duty_pct(tbl[seq->step_idx].duty_pct);
	seq->current_duty_pct = safe_duty;
	if (out_duty_pct != NULL) {
		*out_duty_pct = safe_duty;
	}
	return tbl[seq->step_idx].duration_ms;
}

uint16_t haptics_pattern_on_duration_ms(haptic_pattern_t pat)
{
	const haptic_step_t *tbl = pattern_table(pat);
	if (tbl == NULL) {
		return 0U;
	}

	uint32_t on_ms = 0U;
	for (size_t i = 0U; tbl[i].duration_ms > 0U; i++) {
		if (tbl[i].duty_pct > 0U) {
			on_ms += tbl[i].duration_ms;
		}
	}
	if (on_ms > UINT16_MAX) {
		return UINT16_MAX;
	}
	return (uint16_t)on_ms;
}
