/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "spa06_core.h"

#include <errno.h>
#include <math.h>
#include <string.h>

static const uint32_t k_osr_scales[8] = {
	524288UL,  /* 1x */
	1572864UL, /* 2x */
	3670016UL, /* 4x */
	7864320UL, /* 8x */
	253952UL,  /* 16x (requires P_SHIFT / T_SHIFT) */
	516096UL,  /* 32x (requires P_SHIFT / T_SHIFT) */
	1040384UL, /* 64x (requires P_SHIFT / T_SHIFT) */
	2088960UL, /* 128x (requires P_SHIFT / T_SHIFT) */
};

int32_t spa06_sign_extend(uint32_t val, uint8_t bits)
{
	if ((bits == 0U) || (bits >= 32U)) {
		return (int32_t)val;
	}
	uint32_t mask = (1UL << bits) - 1UL;
	uint32_t sign_bit = 1UL << (bits - 1U);
	val &= mask;
	if ((val & sign_bit) != 0U) {
		val |= ~mask;
	}
	return (int32_t)val;
}

spa06_chip_type_t spa06_identify_chip(uint8_t prod_id)
{
	if (prod_id == 0x11U) {
		return SPA06_CHIP_SPA06_003;
	}
	if (prod_id == 0x10U) {
		return SPA06_CHIP_SPL06_001;
	}
	return SPA06_CHIP_NONE;
}

uint32_t spa06_osr_scale_factor(spa06_osr_t osr)
{
	if ((unsigned int)osr >= 8U) {
		return 0U;
	}
	return k_osr_scales[(unsigned int)osr];
}

int spa06_parse_calib(spa06_chip_type_t chip, const uint8_t *buf, size_t len,
		      spa06_calib_t *out)
{
	if ((buf == NULL) || (out == NULL)) {
		return -EINVAL;
	}
	if (chip == SPA06_CHIP_SPA06_003) {
		if (len < SPA06_COEF_LEN_SPA06_003) {
			return -EINVAL;
		}
	} else if (chip == SPA06_CHIP_SPL06_001) {
		if (len < SPA06_COEF_LEN_SPL06_001) {
			return -EINVAL;
		}
	} else {
		return -ENODEV;
	}

	memset(out, 0, sizeof(*out));

	/* 0x10..0x12: c0 (12b), c1 (12b) */
	out->c0 = spa06_sign_extend(((uint32_t)buf[0] << 4) | (((uint32_t)buf[1] >> 4) & 0x0FUL), 12);
	out->c1 = spa06_sign_extend((((uint32_t)buf[1] & 0x0FUL) << 8) | (uint32_t)buf[2], 12);

	/* 0x13..0x17: c00 (20b), c10 (20b) */
	out->c00 = spa06_sign_extend(((uint32_t)buf[3] << 12) |
				     ((uint32_t)buf[4] << 4) |
				     (((uint32_t)buf[5] >> 4) & 0x0FUL), 20);
	out->c10 = spa06_sign_extend((((uint32_t)buf[5] & 0x0FUL) << 16) |
				     ((uint32_t)buf[6] << 8) |
				     (uint32_t)buf[7], 20);

	/* 0x18..0x21: c01, c11, c20, c21, c30 (all 16b signed BE) */
	out->c01 = spa06_sign_extend(((uint32_t)buf[8] << 8) | (uint32_t)buf[9], 16);
	out->c11 = spa06_sign_extend(((uint32_t)buf[10] << 8) | (uint32_t)buf[11], 16);
	out->c20 = spa06_sign_extend(((uint32_t)buf[12] << 8) | (uint32_t)buf[13], 16);
	out->c21 = spa06_sign_extend(((uint32_t)buf[14] << 8) | (uint32_t)buf[15], 16);
	out->c30 = spa06_sign_extend(((uint32_t)buf[16] << 8) | (uint32_t)buf[17], 16);

	if (chip == SPA06_CHIP_SPA06_003) {
		/* 0x22..0x24: c31 (12b), c40 (12b) */
		out->c31 = spa06_sign_extend(((uint32_t)buf[18] << 4) |
					     (((uint32_t)buf[19] >> 4) & 0x0FUL), 12);
		out->c40 = spa06_sign_extend((((uint32_t)buf[19] & 0x0FUL) << 8) |
					     (uint32_t)buf[20], 12);
	} else {
		out->c31 = 0;
		out->c40 = 0;
	}

	return 0;
}

int32_t spa06_parse_raw24(const uint8_t buf[3])
{
	if (buf == NULL) {
		return 0;
	}
	uint32_t raw = ((uint32_t)buf[0] << 16) | ((uint32_t)buf[1] << 8) | (uint32_t)buf[2];
	return spa06_sign_extend(raw, 24);
}

float spa06_pressure_to_altitude_m(float pressure_pa)
{
	if (pressure_pa <= 100.0f) {
		return 0.0f;
	}
	/* Standard ISA hypsometric formula referenced to 101325 Pa */
	double ratio = (double)pressure_pa / 101325.0;
	return (float)(44330.0 * (1.0 - pow(ratio, 0.19029495718363465)));
}

int spa06_compensate(const spa06_calib_t *calib,
		     int32_t raw_prs, spa06_osr_t prs_osr,
		     int32_t raw_tmp, spa06_osr_t tmp_osr,
		     spa06_sample_t *out)
{
	if ((calib == NULL) || (out == NULL)) {
		return -EINVAL;
	}

	uint32_t kp = spa06_osr_scale_factor(prs_osr);
	uint32_t kt = spa06_osr_scale_factor(tmp_osr);
	if ((kp == 0U) || (kt == 0U)) {
		return -EINVAL;
	}

	double t_sc = (double)raw_tmp / (double)kt;
	double p_sc = (double)raw_prs / (double)kp;

	double temp_c = (0.5 * (double)calib->c0) + ((double)calib->c1 * t_sc);

	double p_poly = (double)calib->c00 +
			p_sc * ((double)calib->c10 +
				p_sc * ((double)calib->c20 +
					p_sc * ((double)calib->c30 +
						p_sc * (double)calib->c40)));

	double pt_cross = (t_sc * (double)calib->c01) +
			  (t_sc * p_sc * ((double)calib->c11 +
					  p_sc * ((double)calib->c21 +
						  p_sc * (double)calib->c31)));

	double pressure_pa = p_poly + pt_cross;

	out->temperature_c = (float)temp_c;
	out->pressure_pa   = (float)pressure_pa;
	out->altitude_m    = spa06_pressure_to_altitude_m((float)pressure_pa);
	return 0;
}

void spa06_elev_tracker_init(spa06_elev_tracker_t *trk)
{
	if (trk == NULL) {
		return;
	}
	memset(trk, 0, sizeof(*trk));
}

void spa06_elev_tracker_update(spa06_elev_tracker_t *trk, float altitude_m)
{
	if (trk == NULL) {
		return;
	}

	if (!trk->initialized) {
		trk->ema_alt_m    = altitude_m;
		trk->ref_alt_m    = altitude_m;
		trk->gain_total_m = 0.0f;
		trk->gain_min_m   = 0.0f;
		trk->initialized  = true;
		return;
	}

	/* Exponential smoothing suppresses single-sample gust jitter */
	trk->ema_alt_m = (0.75f * trk->ema_alt_m) + (0.25f * altitude_m);

	float delta = trk->ema_alt_m - trk->ref_alt_m;
	/* Hysteresis deadband of 0.6 m avoids false drift at rest while capturing 1-floor (~3m) climbs */
	if (delta >= 0.6f) {
		trk->gain_total_m += delta;
		trk->gain_min_m   += delta;
		trk->ref_alt_m     = trk->ema_alt_m;
	} else if (delta <= -0.6f) {
		/* Descend updates reference without incrementing climb gain, tracks net minute delta */
		trk->gain_min_m += delta;
		trk->ref_alt_m   = trk->ema_alt_m;
	}
}

uint16_t spa06_elev_tracker_total_dm(const spa06_elev_tracker_t *trk)
{
	if ((trk == NULL) || (trk->gain_total_m <= 0.0f)) {
		return 0U;
	}
	float dm = (trk->gain_total_m * 10.0f) + 0.5f;
	if (dm >= 65535.0f) {
		return 65535U;
	}
	return (uint16_t)dm;
}

int16_t spa06_elev_tracker_consume_min_dm(spa06_elev_tracker_t *trk)
{
	if (trk == NULL) {
		return 0;
	}
	float dm = trk->gain_min_m * 10.0f;
	trk->gain_min_m = 0.0f;
	if (dm > 32767.0f) {
		return 32767;
	}
	if (dm < -32768.0f) {
		return -32768;
	}
	return (int16_t)((dm >= 0.0f) ? (dm + 0.5f) : (dm - 0.5f));
}
