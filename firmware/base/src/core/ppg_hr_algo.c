/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "ppg_hr_algo.h"
#include "em7028_regs.h"

#include <math.h>
#include <string.h>

/*
 * 2nd-order Butterworth Low-Pass at fc = 3.5 Hz, fs = 25.0 Hz
 * (bilinear transform, DC gain = 1.000000).
 */
#define LP_B0  0.1173511f
#define LP_B1  0.2347022f
#define LP_B2  0.1173511f
#define LP_A1 (-0.8252323f)
#define LP_A2  0.2946365f

/* DC-blocking 1st-order High-Pass at fc ~ 0.5 Hz, fs = 25.0 Hz */
#define HP_R   0.8800f

/* Physiological RR bounds: 40 BPM (1500 ms) .. 200 BPM (300 ms) */
#define RR_MIN_MS                  300U
#define RR_MAX_MS                  1500U
#define WEAR_ON_DEBOUNCE_TICKS     25U  /* 1.0 s stable skin contact */
#define WEAR_OFF_DEBOUNCE_TICKS    35U  /* 1.4 s (< 3.0 s CPL-04 limit even on flatline!) */
#define AGC_COOLDOWN_TICKS         25U  /* 1.0 s between LED current adjustments */
#define AGC_STEP_JUMP_THRESH       3000.0f
#define BEAT_TIMEOUT_DECAY_TICKS   100ULL /* 4.0 s without beat -> decay confidence */
#define BEAT_TIMEOUT_CLEAR_TICKS   200ULL /* 8.0 s without beat -> clear stale HR */

static void sort_u16(uint16_t *arr, uint8_t n)
{
	for (uint8_t i = 1; i < n; i++) {
		uint16_t key = arr[i];
		int j = (int)i - 1;
		while ((j >= 0) && (arr[j] > key)) {
			arr[j + 1] = arr[j];
			j--;
		}
		arr[j + 1] = key;
	}
}

uint8_t ppg_hr_calc_zone(uint8_t hr_bpm, uint16_t user_max_hr)
{
	if ((hr_bpm == 0U) || (user_max_hr == 0U)) {
		return 0U;
	}
	uint32_t pct = ((uint32_t)hr_bpm * 100U) / (uint32_t)user_max_hr;
	if (pct < 50U) {
		return 0U; /* Rest */
	}
	if (pct < 60U) {
		return 1U; /* Warm-up */
	}
	if (pct < 70U) {
		return 2U; /* Fat Burn */
	}
	if (pct < 80U) {
		return 3U; /* Aerobic */
	}
	if (pct < 90U) {
		return 4U; /* Anaerobic */
	}
	return 5U; /* Peak */
}

void ppg_hr_init(ppg_hr_ctx_t *ctx, uint16_t user_max_hr)
{
	if (ctx == NULL) {
		return;
	}
	memset(ctx, 0, sizeof(*ctx));
	ctx->user_max_hr = (user_max_hr >= 120U) ? user_max_hr : 190U;
}

void ppg_hr_reset_filter(ppg_hr_ctx_t *ctx)
{
	if (ctx == NULL) {
		return;
	}
	uint16_t max_hr = ctx->user_max_hr;
	ppg_hr_init(ctx, max_hr);
}

void ppg_hr_notify_agc_step(ppg_hr_ctx_t *ctx)
{
	if (ctx == NULL) {
		return;
	}
	ctx->agc_blank_ticks = 3U;
}

static void reset_hr_estimates(ppg_hr_ctx_t *ctx)
{
	ctx->rr_head = 0U;
	ctx->rr_count = 0U;
	ctx->hr_ema = 0.0f;
	ctx->last_peak_idx = 0ULL;
	ctx->last_valid_beat_sample = 0ULL;
	ctx->out.hr_bpm = 0U;
	ctx->out.hr_conf = 0U;
	ctx->out.hr_zone = 0U;
	ctx->out.hrv_rmssd_x10 = 0U;
	ctx->out.pending_rr_cnt = 0U;
}

static void update_hr_and_rmssd(ppg_hr_ctx_t *ctx)
{
	if (ctx->rr_count < 3U) {
		return;
	}

	uint16_t sorted[PPG_RR_RING_SIZE];
	for (uint8_t i = 0; i < ctx->rr_count; i++) {
		sorted[i] = ctx->rr_ring[i];
	}
	sort_u16(sorted, ctx->rr_count);
	uint16_t median_rr = sorted[ctx->rr_count / 2U];

	/* Trimmed mean within +/- 20% of median rejects single motion spikes */
	uint32_t sum = 0U;
	uint8_t valid = 0U;
	uint32_t lo = ((uint32_t)median_rr * 80U) / 100U;
	uint32_t hi = ((uint32_t)median_rr * 120U) / 100U;

	for (uint8_t i = 0; i < ctx->rr_count; i++) {
		if ((ctx->rr_ring[i] >= lo) && (ctx->rr_ring[i] <= hi)) {
			sum += ctx->rr_ring[i];
			valid++;
		}
	}
	if (valid == 0U) {
		return;
	}

	float mean_rr_ms = (float)sum / (float)valid;
	float bpm = 60000.0f / mean_rr_ms;
	if (ctx->hr_ema <= 1.0f) {
		ctx->hr_ema = bpm;
	} else {
		ctx->hr_ema = (0.65f * ctx->hr_ema) + (0.35f * bpm);
	}

	if (ctx->hr_ema < 35.0f) {
		ctx->hr_ema = 35.0f;
	} else if (ctx->hr_ema > 220.0f) {
		ctx->hr_ema = 220.0f;
	}

	/* RMSSD across chronological valid consecutive RR intervals */
	uint8_t n = ctx->rr_count;
	uint8_t oldest = (n < PPG_RR_RING_SIZE) ? 0U : ctx->rr_head;
	double diff_sq_sum = 0.0;
	uint8_t diff_cnt = 0U;

	for (uint8_t i = 1; i < n; i++) {
		uint16_t r_prev = ctx->rr_ring[(oldest + i - 1U) % PPG_RR_RING_SIZE];
		uint16_t r_curr = ctx->rr_ring[(oldest + i) % PPG_RR_RING_SIZE];
		if ((r_prev >= lo) && (r_prev <= hi) && (r_curr >= lo) && (r_curr <= hi)) {
			double d = (double)r_curr - (double)r_prev;
			diff_sq_sum += d * d;
			diff_cnt++;
		}
	}

	uint16_t rmssd_x10 = 0U;
	if (diff_cnt >= 2U) {
		double rmssd_ms = sqrt(diff_sq_sum / (double)diff_cnt);
		double scaled = (rmssd_ms * 10.0) + 0.5;
		if (scaled > 65535.0) {
			scaled = 65535.0;
		}
		rmssd_x10 = (uint16_t)scaled;
	}

	/* Confidence: RR consistency + sample count - motion artifact penalty */
	uint32_t consistency = ((uint32_t)valid * 100U) / (uint32_t)ctx->rr_count;
	uint32_t warmup_cap = (ctx->rr_count >= 6U) ? 100U : (55U + (ctx->rr_count * 7U));
	uint32_t conf = (consistency < warmup_cap) ? consistency : warmup_cap;

	if (ctx->motion_rms_mg > 120.0f) {
		uint32_t penalty = (uint32_t)((ctx->motion_rms_mg - 120.0f) * 0.15f);
		conf = (penalty >= conf) ? 10U : (conf - penalty);
	}
	if (conf > 100U) {
		conf = 100U;
	}

	ctx->out.hr_bpm        = (uint8_t)(ctx->hr_ema + 0.5f);
	ctx->out.hr_conf       = (uint8_t)conf;
	ctx->out.hr_zone       = ppg_hr_calc_zone(ctx->out.hr_bpm, ctx->user_max_hr);
	ctx->out.hrv_rmssd_x10 = rmssd_x10;
}

void ppg_hr_process(ppg_hr_ctx_t *ctx, uint16_t ppg_raw, float motion_rms_mg)
{
	if (ctx == NULL) {
		return;
	}

	ctx->sample_idx++;
	ctx->motion_rms_mg = (motion_rms_mg >= 0.0f) ? motion_rms_mg : 0.0f;
	ctx->out.agc_step_req = 0;

	/* 1. DC tracking & AGC step recommendation */
	float x = (float)ppg_raw;
	bool dc_in_range = (ppg_raw >= EM7028_ADC_OFF_WRIST_LOW) &&
			   (ppg_raw <= EM7028_ADC_SAT_HIGH);

	if (!ctx->filter_primed) {
		ctx->dc_ema = x;
		ctx->hp_prev_x = x;
		ctx->hp_prev_y = 0.0f;
		ctx->filter_primed = true;
	} else {
		/*
		 * Re-anchor bandpass filter cleanly across AGC LED current steps
		 * (or sudden in-range DC jumps) so the peak envelope is not blinded.
		 */
		float step_dx = fabsf(x - ctx->hp_prev_x);
		if ((ctx->agc_blank_ticks > 0U) ||
		    (ctx->worn && dc_in_range && (step_dx > AGC_STEP_JUMP_THRESH))) {
			if (ctx->agc_blank_ticks > 0U) {
				ctx->agc_blank_ticks--;
			}
			ctx->dc_ema    = x;
			ctx->hp_prev_x = x;
			ctx->hp_prev_y = 0.0f;
			ctx->lp_x1     = 0.0f;
			ctx->lp_x2     = 0.0f;
			ctx->lp_y1     = 0.0f;
			ctx->lp_y2     = 0.0f;
			ctx->prev_y1   = 0.0f;
			ctx->prev_y2   = 0.0f;
			ctx->out.dc_level = ppg_raw;
			ctx->out.ac_filtered = 0.0f;
			ctx->out.worn = ctx->worn;
			return;
		}
		ctx->dc_ema = (0.96f * ctx->dc_ema) + (0.04f * x);
	}
	ctx->out.dc_level = (uint16_t)(ctx->dc_ema + 0.5f);

	if (ctx->agc_cooldown_ticks > 0U) {
		ctx->agc_cooldown_ticks--;
	} else {
		if (ppg_raw > EM7028_ADC_TARGET_HIGH) {
			ctx->out.agc_step_req = -1;
			ctx->agc_cooldown_ticks = AGC_COOLDOWN_TICKS;
		} else if ((ppg_raw >= EM7028_ADC_OFF_WRIST_LOW) &&
			   (ppg_raw < EM7028_ADC_TARGET_LOW)) {
			ctx->out.agc_step_req = 1;
			ctx->agc_cooldown_ticks = AGC_COOLDOWN_TICKS;
		}
	}

	/* 2. Bandpass filter: 0.5 Hz DC blocker -> 3.5 Hz 2nd-order Butterworth LP */
	float raw_dx = fabsf(x - ctx->hp_prev_x);
	ctx->raw_diff_ema = (0.75f * ctx->raw_diff_ema) + (0.25f * raw_dx);

	float hp = (x - ctx->hp_prev_x) + (HP_R * ctx->hp_prev_y);
	ctx->hp_prev_x = x;
	ctx->hp_prev_y = hp;

	float lp = (LP_B0 * hp) + (LP_B1 * ctx->lp_x1) + (LP_B2 * ctx->lp_x2) -
		   (LP_A1 * ctx->lp_y1) - (LP_A2 * ctx->lp_y2);
	ctx->lp_x2 = ctx->lp_x1;
	ctx->lp_x1 = hp;
	ctx->lp_y2 = ctx->lp_y1;
	ctx->lp_y1 = lp;

	ctx->out.ac_filtered = lp;

	float abs_ac = fabsf(lp);
	ctx->env_abs = (0.88f * ctx->env_abs) + (0.12f * abs_ac);

	/* 3. Skin-contact / wear detection (< 3 s off-wrist hysteresis even on flat surface) */
	bool ac_alive = (ctx->env_abs >= 4.0f) && (ctx->raw_diff_ema >= 1.5f);

	if (dc_in_range && ac_alive) {
		if (ctx->on_wrist_ticks < WEAR_ON_DEBOUNCE_TICKS) {
			ctx->on_wrist_ticks++;
		}
		ctx->off_wrist_ticks = 0U;
		if (ctx->on_wrist_ticks >= WEAR_ON_DEBOUNCE_TICKS) {
			ctx->worn = true;
		}
	} else {
		/* Open-air low DC, saturated, or constant-DC desk flatline -> off-wrist */
		ctx->on_wrist_ticks = 0U;
		if (ctx->off_wrist_ticks < WEAR_OFF_DEBOUNCE_TICKS) {
			ctx->off_wrist_ticks++;
		}
		if (ctx->off_wrist_ticks >= WEAR_OFF_DEBOUNCE_TICKS) {
			ctx->worn = false;
		}
	}

	ctx->out.worn = ctx->worn;
	if (!ctx->worn) {
		reset_hr_estimates(ctx);
		ctx->prev_y2 = ctx->prev_y1;
		ctx->prev_y1 = lp;
		return;
	}

	/* Expire stale HR lock if sustained motion prevents valid beats for too long */
	if ((ctx->out.hr_bpm > 0U) && (ctx->last_valid_beat_sample > 0ULL) &&
	    (ctx->sample_idx > ctx->last_valid_beat_sample)) {
		uint64_t since_beat = ctx->sample_idx - ctx->last_valid_beat_sample;
		if (since_beat >= BEAT_TIMEOUT_CLEAR_TICKS) {
			reset_hr_estimates(ctx);
		} else if ((since_beat >= BEAT_TIMEOUT_DECAY_TICKS) &&
			   (((since_beat - BEAT_TIMEOUT_DECAY_TICKS) % PPG_SAMPLE_RATE_HZ) == 0ULL)) {
			ctx->out.hr_conf = (ctx->out.hr_conf > 15U) ? (uint8_t)(ctx->out.hr_conf - 15U) : 0U;
		}
	}

	/* 4. Adaptive peak detection with parabolic sub-sample interpolation */
	float y_prev = ctx->prev_y2;
	float y_mid  = ctx->prev_y1;
	float y_curr = lp;

	/* Adaptive threshold scales with signal envelope; raised slightly under motion */
	float thresh = ctx->env_abs * 0.55f;
	if (thresh < 5.0f) {
		thresh = 5.0f;
	}
	if (ctx->motion_rms_mg > 250.0f) {
		thresh *= 1.25f;
	}

	bool is_local_peak = (y_mid > y_prev) && (y_mid >= y_curr) && (y_mid > thresh);

	if (is_local_peak) {
		/* Parabolic vertex offset in [-0.5, +0.5] samples */
		float denom = y_prev - (2.0f * y_mid) + y_curr;
		float delta = 0.0f;
		if (fabsf(denom) > 1e-4f) {
			delta = 0.5f * (y_prev - y_curr) / denom;
			if (delta < -0.5f) {
				delta = -0.5f;
			} else if (delta > 0.5f) {
				delta = 0.5f;
			}
		}

		/* Represent refined peak time in tenths of a sample (4 ms resolution, 64-bit) */
		uint64_t peak_tick_x10 = (uint64_t)((((double)(ctx->sample_idx - 1ULL)) +
						     (double)delta) * 10.0 + 0.5);

		if ((ctx->last_peak_idx > 0ULL) && (peak_tick_x10 > ctx->last_peak_idx)) {
			uint64_t dt_x10 = peak_tick_x10 - ctx->last_peak_idx;
			/* 1 sample = 40 ms -> 0.1 sample = 4 ms */
			uint64_t rr_ms = (dt_x10 * (1000ULL / PPG_SAMPLE_RATE_HZ)) / 10ULL;

			if ((rr_ms >= RR_MIN_MS) && (rr_ms <= RR_MAX_MS)) {
				/* Severe motion gating: reject huge sudden RR jumps during violent motion */
				bool accept = true;
				if ((ctx->motion_rms_mg > 450.0f) && (ctx->hr_ema > 30.0f)) {
					float expected_rr = 60000.0f / ctx->hr_ema;
					if (fabsf((float)rr_ms - expected_rr) > (0.30f * expected_rr)) {
						accept = false;
					}
				}

				if (accept) {
					ctx->rr_ring[ctx->rr_head] = (uint16_t)rr_ms;
					ctx->rr_head = (uint8_t)((ctx->rr_head + 1U) % PPG_RR_RING_SIZE);
					if (ctx->rr_count < PPG_RR_RING_SIZE) {
						ctx->rr_count++;
					}
					if (ctx->out.pending_rr_cnt < PPG_MAX_PENDING_RR) {
						ctx->out.pending_rr_ms[ctx->out.pending_rr_cnt++] =
							(uint16_t)rr_ms;
					}
					ctx->last_peak_idx = peak_tick_x10;
					ctx->last_valid_beat_sample = ctx->sample_idx;
					update_hr_and_rmssd(ctx);
				}
			} else if (rr_ms > RR_MAX_MS) {
				/* Gap after missed beat -> re-anchor */
				ctx->last_peak_idx = peak_tick_x10;
			}
		} else {
			ctx->last_peak_idx = peak_tick_x10;
		}
	}

	ctx->prev_y2 = ctx->prev_y1;
	ctx->prev_y1 = lp;
}

uint8_t ppg_hr_pop_rr_ms(ppg_hr_ctx_t *ctx, uint16_t *dst, uint8_t max_cnt)
{
	if ((ctx == NULL) || (dst == NULL) || (max_cnt == 0U)) {
		return 0U;
	}
	uint8_t n = (ctx->out.pending_rr_cnt < max_cnt) ? ctx->out.pending_rr_cnt : max_cnt;
	for (uint8_t i = 0; i < n; i++) {
		dst[i] = ctx->out.pending_rr_ms[i];
	}
	/* Shift any remaining RR intervals forward */
	uint8_t rem = (uint8_t)(ctx->out.pending_rr_cnt - n);
	for (uint8_t i = 0; i < rem; i++) {
		ctx->out.pending_rr_ms[i] = ctx->out.pending_rr_ms[i + n];
	}
	ctx->out.pending_rr_cnt = rem;
	return n;
}
