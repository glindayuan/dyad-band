/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * 25 Hz Green PPG Heart-Rate, RMSSD HRV, Confidence, Zone, and Wear-Detection
 * DSP pipeline with IMU motion-artifact gating. Pure portable C11.
 */

#ifndef PPG_HR_ALGO_H_
#define PPG_HR_ALGO_H_

#include <stdbool.h>
#include <stdint.h>

#define PPG_SAMPLE_RATE_HZ         25U
#define PPG_RR_RING_SIZE           12U
#define PPG_MAX_PENDING_RR         6U

typedef struct {
	bool     worn;
	uint8_t  hr_bpm;          /* 0 if off-wrist or not yet locked */
	uint8_t  hr_conf;         /* 0..100% */
	uint8_t  hr_zone;         /* 0..5 */
	uint16_t hrv_rmssd_x10;   /* RMSSD in 0.1 ms units */
	int8_t   agc_step_req;    /* -1 decrease LED current, 0 hold, +1 increase */
	uint16_t dc_level;        /* Estimated DC baseline */
	float    ac_filtered;     /* Bandpass-filtered AC component */
	/* Newly detected RR intervals (ms) since last consume */
	uint16_t pending_rr_ms[PPG_MAX_PENDING_RR];
	uint8_t  pending_rr_cnt;
} ppg_hr_output_t;

typedef struct {
	/* Wear detection debounce */
	bool     worn;
	uint16_t on_wrist_ticks;
	uint16_t off_wrist_ticks;
	uint16_t agc_cooldown_ticks;
	uint8_t  agc_blank_ticks;

	/* Filter states (DC blocker + 2nd-order Butterworth LP @ 3.5 Hz, fs=25 Hz) */
	bool     filter_primed;
	float    dc_ema;
	float    hp_prev_x;
	float    hp_prev_y;
	float    lp_x1;
	float    lp_x2;
	float    lp_y1;
	float    lp_y2;

	/* Adaptive peak envelope & detector */
	float    env_abs;
	float    raw_diff_ema;
	float    prev_y1;
	float    prev_y2;
	uint64_t sample_idx;
	uint64_t last_peak_idx;
	uint64_t last_valid_beat_sample;

	/* Motion gating */
	float    motion_rms_mg;
	uint16_t user_max_hr;

	/* RR interval ring buffer (ms) */
	uint16_t rr_ring[PPG_RR_RING_SIZE];
	uint8_t  rr_head;
	uint8_t  rr_count;

	/* Smoothed output */
	float    hr_ema;
	ppg_hr_output_t out;
} ppg_hr_ctx_t;

void ppg_hr_init(ppg_hr_ctx_t *ctx, uint16_t user_max_hr);

/**
 * Reset filter & HR lock state cleanly (e.g. when waking from off-wrist sleep).
 */
void ppg_hr_reset_filter(ppg_hr_ctx_t *ctx);

/**
 * Inform DSP that an AGC LED current change was just applied to the sensor
 * so the resulting DC step is re-anchored instead of spiking the peak envelope.
 */
void ppg_hr_notify_agc_step(ppg_hr_ctx_t *ctx);

/**
 * Push one 25 Hz raw 16-bit PPG sample along with current IMU dynamic
 * acceleration RMS (in mg; 0 when stationary).
 */
void ppg_hr_process(ppg_hr_ctx_t *ctx, uint16_t ppg_raw, float motion_rms_mg);

/**
 * Compute HR Zone (0=Rest, 1=Warmup, 2=FatBurn, 3=Aerobic, 4=Anaerobic, 5=Peak).
 */
uint8_t ppg_hr_calc_zone(uint8_t hr_bpm, uint16_t user_max_hr);

/**
 * Pop newly detected RR intervals (ms) for Bluetooth SIG 0x2A37 notification.
 * Returns number of RR intervals copied into dst (up to max_cnt).
 */
uint8_t ppg_hr_pop_rr_ms(ppg_hr_ctx_t *ctx, uint16_t *dst, uint8_t max_cnt);

#endif /* PPG_HR_ALGO_H_ */
