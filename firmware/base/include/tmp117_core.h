/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * TI TMP117 (+/- 0.1 C medical skin temperature sensor, I2C1 0x48)
 * register definitions and exact fixed-point conversion.
 */

#ifndef TMP117_CORE_H_
#define TMP117_CORE_H_

#include <stdbool.h>
#include <stdint.h>

#define TMP117_REG_TEMP_RESULT    0x00U
#define TMP117_REG_CONFIG         0x01U
#define TMP117_REG_THIGH_LIMIT    0x02U
#define TMP117_REG_TLOW_LIMIT     0x03U
#define TMP117_REG_EEPROM_UL      0x04U
#define TMP117_REG_DEVICE_ID      0x0FU

/* Configuration Register (0x01) bit fields (TI TMP117 datasheet Table 7-7) */
#define TMP117_CFG_DATA_READY     (1U << 13)
#define TMP117_CFG_EEPROM_BUSY    (1U << 12)
#define TMP117_CFG_MOD_SHIFT      10U
#define TMP117_CFG_MOD_CONT       (0U << TMP117_CFG_MOD_SHIFT)
#define TMP117_CFG_MOD_SHUTDOWN   (1U << TMP117_CFG_MOD_SHIFT)
#define TMP117_CFG_MOD_ONESHOT    (3U << TMP117_CFG_MOD_SHIFT)
#define TMP117_CFG_CONV_SHIFT     7U
#define TMP117_CFG_CONV_1S        (4U << TMP117_CFG_CONV_SHIFT)
#define TMP117_CFG_AVG_SHIFT      5U
#define TMP117_CFG_AVG_NONE       (0U << TMP117_CFG_AVG_SHIFT)
#define TMP117_CFG_AVG_8          (1U << TMP117_CFG_AVG_SHIFT) /* ~125 ms active, low noise */
#define TMP117_CFG_AVG_32         (2U << TMP117_CFG_AVG_SHIFT)
#define TMP117_CFG_AVG_64         (3U << TMP117_CFG_AVG_SHIFT)
#define TMP117_CFG_SOFT_RESET     (1U << 1)

/* One-shot with 8x averaging (~125 ms active then ~250 nA auto-shutdown) */
#define TMP117_CFG_ONESHOT_AVG8   (TMP117_CFG_MOD_ONESHOT | TMP117_CFG_AVG_8)

/* Sentinel value when sensor is unpopulated/unavailable (CPL-05 Section III.1) */
#define TMP117_TEMP_UNAVAILABLE   INT16_MIN

/* Validate Device ID register (0x0F): lower 12 bits == 0x117 */
bool tmp117_id_valid(uint16_t raw_dev_id);

/*
 * Convert big-endian 2-byte register 0x00 reading to centi-degrees Celsius
 * (0.01 C/LSB). Exact formula: raw * 0.0078125 C = (raw * 100) / 128 with
 * round-half-away-from-zero.
 */
int16_t tmp117_raw_to_centi_c(int16_t raw);
int16_t tmp117_bytes_to_centi_c(const uint8_t be_bytes[2]);
float tmp117_raw_to_celsius(int16_t raw);

#endif /* TMP117_CORE_H_ */
