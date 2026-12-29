/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Stage 1 Power-On Self-Test (POST) orchestrator & RTT / BLE summary publisher.
 */

#ifndef DYAD_POST_H_
#define DYAD_POST_H_

#include <stdint.h>
#include "dyad_proto.h"

/* POST pass_mask / warn_mask bit positions */
#define DYAD_POST_BIT_LFXO       (1U << 0)
#define DYAD_POST_BIT_BMI270     (1U << 1)
#define DYAD_POST_BIT_SPA06      (1U << 2)
#define DYAD_POST_BIT_EM7028     (1U << 3)
#define DYAD_POST_BIT_TMP117     (1U << 4)
#define DYAD_POST_BIT_FLASH      (1U << 5)
#define DYAD_POST_BIT_HALL       (1U << 6)
#define DYAD_POST_BIT_VBAT_ADC   (1U << 7)
#define DYAD_POST_BIT_MOTOR_LED  (1U << 8)
#define DYAD_POST_BIT_WDT        (1U << 9)

#define DYAD_POST_OVERALL_FAIL           0U
#define DYAD_POST_OVERALL_PASS           1U
#define DYAD_POST_OVERALL_PASS_WITH_WARN 2U

/**
 * Execute complete Stage 1 Power-On Self-Test, print structured RTT table,
 * and populate wire summary (also readable via BLE 0x0005 in nRF Connect).
 */
void dyad_post_run(dyad_post_wire_t *out_wire);

#endif /* DYAD_POST_H_ */
