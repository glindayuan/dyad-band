/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Goertek SPA06-003 (Chip ID 0x11, 21-byte / 11-coeff compensation) and
 * SPL06-001 (Chip ID 0x10, 18-byte / 9-coeff compensation) core register
 * definitions, compensation math, and elevation-gain tracker.
 */

#ifndef SPA06_CORE_H_
#define SPA06_CORE_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Register Map */
#define SPA06_REG_PSR_B2          0x00U
#define SPA06_REG_PSR_B1          0x01U
#define SPA06_REG_PSR_B0          0x02U
#define SPA06_REG_TMP_B2          0x03U
#define SPA06_REG_TMP_B1          0x04U
#define SPA06_REG_TMP_B0          0x05U
#define SPA06_REG_PRS_CFG         0x06U
#define SPA06_REG_TMP_CFG         0x07U
#define SPA06_REG_MEAS_CFG        0x08U
#define SPA06_REG_CFG_REG         0x09U
#define SPA06_REG_INT_STS         0x0AU
#define SPA06_REG_FIFO_STS        0x0BU
#define SPA06_REG_RESET           0x0CU
#define SPA06_REG_PROD_ID         0x0DU
#define SPA06_REG_COEF_START      0x10U

#define SPA06_COEF_LEN_SPA06_003  21U /* 0x10..0x24: 11 coefficients */
#define SPA06_COEF_LEN_SPL06_001  18U /* 0x10..0x21: 9 coefficients */

/* RESET command */
#define SPA06_CMD_SOFT_RESET      0x09U
#define SPA06_CMD_FIFO_FLUSH      0x80U

/* MEAS_CFG bits */
#define SPA06_MEAS_COEF_RDY       (1U << 7)
#define SPA06_MEAS_SENSOR_RDY     (1U << 6)
#define SPA06_MEAS_TMP_RDY        (1U << 5)
#define SPA06_MEAS_PRS_RDY        (1U << 4)
#define SPA06_MEAS_CTRL_STANDBY   0x00U
#define SPA06_MEAS_CTRL_CMD_PRS   0x01U
#define SPA06_MEAS_CTRL_CMD_TMP   0x02U
#define SPA06_MEAS_CTRL_BG_BOTH   0x07U

/* CFG_REG bits */
#define SPA06_CFG_T_SHIFT         (1U << 3)
#define SPA06_CFG_P_SHIFT         (1U << 2)

/* Oversampling rate codes (PM_PRC / TM_PRC bits 3:0) */
typedef enum {
	SPA06_OSR_1X   = 0,
	SPA06_OSR_2X   = 1,
	SPA06_OSR_4X   = 2,
	SPA06_OSR_8X   = 3,
	SPA06_OSR_16X  = 4,
	SPA06_OSR_32X  = 5,
	SPA06_OSR_64X  = 6,
	SPA06_OSR_128X = 7,
} spa06_osr_t;

typedef enum {
	SPA06_CHIP_NONE      = 0,
	SPA06_CHIP_SPL06_001 = 1, /* ID 0x10, 18B / 9 coeffs */
	SPA06_CHIP_SPA06_003 = 2, /* ID 0x11, 21B / 11 coeffs */
} spa06_chip_type_t;

typedef struct {
	int32_t c0;   /* 12-bit signed */
	int32_t c1;   /* 12-bit signed */
	int32_t c00;  /* 20-bit signed */
	int32_t c10;  /* 20-bit signed */
	int32_t c01;  /* 16-bit signed */
	int32_t c11;  /* 16-bit signed */
	int32_t c20;  /* 16-bit signed */
	int32_t c21;  /* 16-bit signed */
	int32_t c30;  /* 16-bit signed */
	int32_t c31;  /* 12-bit signed (SPA06-003 only; 0 for SPL06-001) */
	int32_t c40;  /* 12-bit signed (SPA06-003 only; 0 for SPL06-001) */
} spa06_calib_t;

typedef struct {
	float    temperature_c;
	float    pressure_pa;
	float    altitude_m;
} spa06_sample_t;

typedef struct {
	bool     initialized;
	float    ema_alt_m;
	float    ref_alt_m;
	float    gain_total_m;
	float    gain_min_m;
} spa06_elev_tracker_t;

/* Sign-extend an N-bit two's complement unsigned value to int32_t */
int32_t spa06_sign_extend(uint32_t val, uint8_t bits);

/* Identify chip variant from PROD_ID register (0x0D) */
spa06_chip_type_t spa06_identify_chip(uint8_t prod_id);

/* Return scale factor kP/kT for given oversampling code (0 if invalid) */
uint32_t spa06_osr_scale_factor(spa06_osr_t osr);

/* Parse 21-byte (SPA06-003) or 18-byte (SPL06-001) calibration buffer */
int spa06_parse_calib(spa06_chip_type_t chip, const uint8_t *buf, size_t len,
		      spa06_calib_t *out);

/* Parse 3-byte big-endian signed 24-bit ADC sample */
int32_t spa06_parse_raw24(const uint8_t buf[3]);

/* Compensate raw 24-bit pressure & temperature to Pa, C, and ISA altitude (m) */
int spa06_compensate(const spa06_calib_t *calib,
		     int32_t raw_prs, spa06_osr_t prs_osr,
		     int32_t raw_tmp, spa06_osr_t tmp_osr,
		     spa06_sample_t *out);

/* Standard ISA pressure (Pa) to relative altitude (m, sea level 101325 Pa) */
float spa06_pressure_to_altitude_m(float pressure_pa);

/* Cumulative elevation gain tracker (filters barometric noise with 0.6m hysteresis) */
void spa06_elev_tracker_init(spa06_elev_tracker_t *trk);
void spa06_elev_tracker_update(spa06_elev_tracker_t *trk, float altitude_m);
uint16_t spa06_elev_tracker_total_dm(const spa06_elev_tracker_t *trk);
int16_t spa06_elev_tracker_consume_min_dm(spa06_elev_tracker_t *trk);

#endif /* SPA06_CORE_H_ */
