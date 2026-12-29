/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * LiPo battery voltage (1M/1M divider SAADC) to SoC % conversion and
 * TP4057-42 / VBUS charging status logic.
 *
 * Dyad v2.0 frozen battery baseline (aligned with CPL-01 / BOM v2.0-Frozen):
 *   - Primary 501420 + 1S PCM (5.0x14.0x22.5 mm, real 95-135 mAh, typ 115 mAh)
 *   - Drop-in compat 401420 + 1S PCM (4.0x14.0x22.5 mm, real 75-110 mAh)
 *   - 3.7V/4.2V LiPo; TP4057-42 Rprog = 10 kOhm -> ~100 mA CC (0.74C-1.05C on 501420)
 */

#ifndef PWR_BATTERY_H_
#define PWR_BATTERY_H_

#include <stdbool.h>
#include <stdint.h>

/* 1M / 1M divider scales VBAT by 0.5x at AIN2 (P0.04) */
#define PWR_VBAT_DIVIDER_NUM      2U
#define PWR_VBAT_DIVIDER_DEN      1U

typedef enum {
	PWR_CHG_DISCHARGING = 0,
	PWR_CHG_CHARGING    = 1,
	PWR_CHG_FULL        = 2,
} pwr_charge_state_t;

typedef struct {
	uint16_t           vbat_mv;
	uint8_t            soc_pct;
	bool               vbus_present;
	bool               chrg_active_low_asserted;
	pwr_charge_state_t chg_state;
	bool               low_battery;
} pwr_status_t;

/**
 * Convert SAADC pin millivolts (post-1M/1M divider) to true VBAT millivolts.
 */
uint16_t pwr_adc_mv_to_vbat_mv(int32_t adc_pin_mv);

/**
 * Piecewise-linear single-cell 3.7V/4.2V LiPo discharge curve (3300..4200 mV -> 0..100%).
 */
uint8_t pwr_vbat_mv_to_soc(uint16_t vbat_mv);

/**
 * Compute charge state from VBUS_DET (P0.07) and CHRG_STAT# (P0.26, active-low).
 */
pwr_charge_state_t pwr_eval_charge_state(bool vbus_present, bool chrg_asserted);

void pwr_status_update(pwr_status_t *st, int32_t adc_pin_mv,
		       bool vbus_present, bool chrg_asserted);

#endif /* PWR_BATTERY_H_ */
