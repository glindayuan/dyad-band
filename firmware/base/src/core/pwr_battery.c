/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "pwr_battery.h"
#include "dyad_config.h"

#include <stddef.h>

typedef struct {
	uint16_t mv;
	uint8_t  pct;
} soc_point_t;

/*
 * Standard single-cell 3.7V/4.2V LiPo OCV discharge curve.
 * Applies identically to Dyad v2.0 primary 501420 + 1S PCM (95-135 mAh) and
 * drop-in compatible 401420 + 1S PCM (75-110 mAh) packs.
 */
static const soc_point_t k_lipo_curve[] = {
	{ 4200U, 100U },
	{ 4130U,  95U },
	{ 4060U,  88U },
	{ 3980U,  78U },
	{ 3900U,  65U },
	{ 3820U,  50U },
	{ 3760U,  35U },
	{ 3700U,  20U },
	{ 3600U,  10U },
	{ 3450U,   4U },
	{ 3300U,   0U },
};

uint16_t pwr_adc_mv_to_vbat_mv(int32_t adc_pin_mv)
{
	if (adc_pin_mv <= 0) {
		return 0U;
	}
	uint32_t vbat = ((uint32_t)adc_pin_mv * PWR_VBAT_DIVIDER_NUM) / PWR_VBAT_DIVIDER_DEN;
	if (vbat > 6000U) {
		return 6000U;
	}
	return (uint16_t)vbat;
}

uint8_t pwr_vbat_mv_to_soc(uint16_t vbat_mv)
{
	const size_t n = sizeof(k_lipo_curve) / sizeof(k_lipo_curve[0]);

	if (vbat_mv >= k_lipo_curve[0].mv) {
		return 100U;
	}
	if (vbat_mv <= k_lipo_curve[n - 1U].mv) {
		return 0U;
	}

	for (size_t i = 0U; i < (n - 1U); i++) {
		uint16_t hi_mv  = k_lipo_curve[i].mv;
		uint16_t lo_mv  = k_lipo_curve[i + 1U].mv;
		uint8_t  hi_pct = k_lipo_curve[i].pct;
		uint8_t  lo_pct = k_lipo_curve[i + 1U].pct;

		if (vbat_mv >= lo_mv) {
			uint32_t num = (uint32_t)(vbat_mv - lo_mv) * (uint32_t)(hi_pct - lo_pct);
			uint32_t den = (uint32_t)(hi_mv - lo_mv);
			return (uint8_t)(lo_pct + ((num + (den / 2U)) / den));
		}
	}

	return 0U;
}

pwr_charge_state_t pwr_eval_charge_state(bool vbus_present, bool chrg_asserted)
{
	if (!vbus_present) {
		return PWR_CHG_DISCHARGING;
	}
	return chrg_asserted ? PWR_CHG_CHARGING : PWR_CHG_FULL;
}

void pwr_status_update(pwr_status_t *st, int32_t adc_pin_mv,
		       bool vbus_present, bool chrg_asserted)
{
	if (st == NULL) {
		return;
	}
	st->vbat_mv                  = pwr_adc_mv_to_vbat_mv(adc_pin_mv);
	st->soc_pct                  = pwr_vbat_mv_to_soc(st->vbat_mv);
	st->vbus_present             = vbus_present;
	st->chrg_active_low_asserted = chrg_asserted;
	st->chg_state                = pwr_eval_charge_state(vbus_present, chrg_asserted);
	st->low_battery              = (!vbus_present) && (st->soc_pct < DYAD_LOW_BATT_ALERT_PCT);
}
