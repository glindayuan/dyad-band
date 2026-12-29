/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Bluetooth SIG Heart Rate Measurement (0x2A37) packet encoder with
 * dynamic Sensor Contact Status bits and RR-Interval (1/1024 s) support.
 */

#ifndef DYAD_HRS_CODEC_H_
#define DYAD_HRS_CODEC_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define DYAD_HRS_FLAG_UINT16_FORMAT       (1U << 0)
#define DYAD_HRS_FLAG_CONTACT_NOT_DET     (2U << 1) /* Supported, not detected */
#define DYAD_HRS_FLAG_CONTACT_DETECTED    (3U << 1) /* Supported, detected */
#define DYAD_HRS_FLAG_RR_PRESENT          (1U << 4)

#define DYAD_HRS_MAX_RR_PER_PKT           6U
#define DYAD_HRS_MAX_PKT_LEN              (1U + 2U + (DYAD_HRS_MAX_RR_PER_PKT * 2U))

/* Body Sensor Location (0x2A38) = Wrist */
#define DYAD_HRS_BODY_LOC_WRIST           0x02U

/**
 * Convert RR-interval in milliseconds to Bluetooth SIG 1/1024-second ticks.
 */
uint16_t dyad_hrs_ms_to_rr1024(uint16_t rr_ms);

/**
 * Encode Bluetooth SIG 0x2A37 Heart Rate Measurement payload.
 * Uses UINT8 HR format when hr_bpm <= 255, UINT16 otherwise.
 * Appends up to DYAD_HRS_MAX_RR_PER_PKT RR-intervals (in 1/1024 s units).
 * Returns encoded byte length, or negative errno on invalid arguments.
 */
int dyad_hrs_encode(uint16_t hr_bpm, bool sensor_contact,
		    const uint16_t *rr_ms_list, uint8_t rr_count,
		    uint8_t *out, size_t out_max);

#endif /* DYAD_HRS_CODEC_H_ */
