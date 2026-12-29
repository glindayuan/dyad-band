/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Epticore EM7028 525nm green PPG heart-rate sensor register map (I2C1 0x24).
 */

#ifndef EM7028_REGS_H_
#define EM7028_REGS_H_

#define EM7028_REG_PID               0x00U /* RO: 0x36 */
#define EM7028_REG_HRS_CFG           0x01U /* R/W: bit7=HRS2_EN, bit3=HRS1_EN */
#define EM7028_REG_INT_FLAG          0x02U /* R/W: interrupt flags */
#define EM7028_REG_HRS_LT_L          0x03U
#define EM7028_REG_HRS_LT_H          0x04U
#define EM7028_REG_HRS_HT_L          0x05U
#define EM7028_REG_HRS_HT_H          0x06U
#define EM7028_REG_HRS2_DATA_OFFSET  0x08U /* DC/ambient offset cancellation */
#define EM7028_REG_HRS2_GAIN         0x09U /* Pulse-mode gain/control */
#define EM7028_REG_HRS_LED_DRV       0x0AU /* LED driver step / gain trim */
#define EM7028_REG_HRS1_CTRL         0x0DU /* bit7=GAIN, bit6=RANGE, [5:3]=FREQ, [2:1]=RES, bit0=IR */
#define EM7028_REG_INT_CTRL          0x0EU /* [7:4]=INT ctrl, [2:0]=LED current drive level */
#define EM7028_REG_HRS2_DATA0_L      0x20U /* RO: Pulse-mode 16-bit ADC low byte */
#define EM7028_REG_HRS2_DATA0_H      0x21U /* RO: Pulse-mode 16-bit ADC high byte */
#define EM7028_REG_HRS1_DATA0_L      0x30U /* RO: Continuous-mode 16-bit ADC low byte */
#define EM7028_REG_HRS1_DATA0_H      0x31U /* RO: Continuous-mode 16-bit ADC high byte */

#define EM7028_PID_EXPECTED          0x36U

/* HRS_CFG (0x01) bits */
#define EM7028_CFG_STANDBY           0x00U
#define EM7028_CFG_HRS1_EN           (1U << 3) /* 0x08: Continuous green PPG mode */
#define EM7028_CFG_HRS2_EN           (1U << 7) /* 0x80: Pulse/proximity mode */

/* HRS1_CTRL (0x0D) default for 16-bit ADC continuous PPG */
#define EM7028_HRS1_CTRL_DEFAULT     0x36U     /* 16-bit res, medium freq, nominal range */

/* INT_CTRL (0x0E) LED drive level [2:0]: 0 (min) .. 7 (max) */
#define EM7028_LED_DRV_MIN           0U
#define EM7028_LED_DRV_DEFAULT       3U
#define EM7028_LED_DRV_MAX           7U
#define EM7028_INT_CTRL_BASE         0x90U     /* Base bits [7:4] from datasheet default */

/* Saturation / AGC target window for 16-bit ADC (0..65535) */
#define EM7028_ADC_SAT_HIGH          61000U
#define EM7028_ADC_TARGET_HIGH       48000U
#define EM7028_ADC_TARGET_LOW        8000U
#define EM7028_ADC_OFF_WRIST_LOW     1500U

#endif /* EM7028_REGS_H_ */
