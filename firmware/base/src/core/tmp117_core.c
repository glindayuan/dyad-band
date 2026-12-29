/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "tmp117_core.h"

#include <stddef.h>

bool tmp117_id_valid(uint16_t raw_dev_id)
{
	return (raw_dev_id & 0x0FFFU) == 0x0117U;
}

int16_t tmp117_raw_to_centi_c(int16_t raw)
{
	/*
	 * 1 LSB = 0.0078125 C = 1 / 128 C.
	 * In 0.01 C units: (raw * 100) / 128, rounded half away from zero.
	 * Range: raw in [-32768, 32767] -> [-25600, 25599] centi-C (fits int16_t).
	 */
	int32_t scaled = (int32_t)raw * 100;
	if (scaled >= 0) {
		return (int16_t)((scaled + 64) / 128);
	}
	return (int16_t)((scaled - 64) / 128);
}

int16_t tmp117_bytes_to_centi_c(const uint8_t be_bytes[2])
{
	if (be_bytes == NULL) {
		return TMP117_TEMP_UNAVAILABLE;
	}
	uint16_t u = ((uint16_t)be_bytes[0] << 8) | (uint16_t)be_bytes[1];
	return tmp117_raw_to_centi_c((int16_t)u);
}

float tmp117_raw_to_celsius(int16_t raw)
{
	return (float)raw * 0.0078125f;
}
