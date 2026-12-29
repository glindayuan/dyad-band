/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "dyad_hrs_codec.h"

#include <errno.h>

uint16_t dyad_hrs_ms_to_rr1024(uint16_t rr_ms)
{
	/* Bluetooth SIG HRS spec: RR-Interval resolution = 1/1024 s, rounded */
	uint32_t ticks = (((uint32_t)rr_ms * 1024U) + 500U) / 1000U;
	if (ticks > 0xFFFFU) {
		return 0xFFFFU;
	}
	return (uint16_t)ticks;
}

int dyad_hrs_encode(uint16_t hr_bpm, bool sensor_contact,
		    const uint16_t *rr_ms_list, uint8_t rr_count,
		    uint8_t *out, size_t out_max)
{
	if (out == NULL) {
		return -EINVAL;
	}
	if ((rr_count > 0U) && (rr_ms_list == NULL)) {
		return -EINVAL;
	}

	uint8_t capped_rr = (rr_count > DYAD_HRS_MAX_RR_PER_PKT)
				    ? DYAD_HRS_MAX_RR_PER_PKT
				    : rr_count;
	bool use_u16 = (hr_bpm > 255U);

	size_t needed = 1U + (use_u16 ? 2U : 1U) + ((size_t)capped_rr * 2U);
	if (out_max < needed) {
		return -ENOBUFS;
	}

	uint8_t flags = sensor_contact ? DYAD_HRS_FLAG_CONTACT_DETECTED
				       : DYAD_HRS_FLAG_CONTACT_NOT_DET;
	if (use_u16) {
		flags |= DYAD_HRS_FLAG_UINT16_FORMAT;
	}
	if (capped_rr > 0U) {
		flags |= DYAD_HRS_FLAG_RR_PRESENT;
	}

	size_t idx = 0U;
	out[idx++] = flags;

	if (use_u16) {
		out[idx++] = (uint8_t)(hr_bpm & 0xFFU);
		out[idx++] = (uint8_t)((hr_bpm >> 8) & 0xFFU);
	} else {
		out[idx++] = (uint8_t)hr_bpm;
	}

	for (uint8_t i = 0; i < capped_rr; i++) {
		uint16_t rr1024 = dyad_hrs_ms_to_rr1024(rr_ms_list[i]);
		out[idx++] = (uint8_t)(rr1024 & 0xFFU);
		out[idx++] = (uint8_t)((rr1024 >> 8) & 0xFFU);
	}

	return (int)idx;
}
