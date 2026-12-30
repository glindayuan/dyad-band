/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef DYAD_CONFIG_H_
#define DYAD_CONFIG_H_

#include <stdint.h>

/* Protocol & firmware identity */
#define DYAD_PROTO_VERSION                1U
#define DYAD_HW_REV_STR                   "EVT1"

/* I2C0 (TWIM0) addresses */
#define DYAD_I2C_ADDR_BMI270              0x68U
#define DYAD_I2C_ADDR_SPA06               0x77U

/* I2C1 (TWIM1) addresses (Dyad-OPT-8P / Base_OptSub v2/v3 subboard) */
#define DYAD_I2C_ADDR_EM7028              0x24U
#define DYAD_I2C_ADDR_TMP117              0x48U

/* Expected sensor silicon IDs */
#define DYAD_BMI270_CHIP_ID               0x24U
#define DYAD_SPA06_003_PROD_ID            0x11U
#define DYAD_SPL06_001_PROD_ID            0x10U
#define DYAD_EM7028_PID                   0x36U
#define DYAD_TMP117_DEV_ID_MASK           0x0FFFU
#define DYAD_TMP117_DEV_ID_VAL            0x0117U

/* Supported 8MB SPI NOR Flash JEDEC IDs (primary Base_Main v3: W25Q64JVXGIQ C2940195; compat P25Q64SH) */
#define DYAD_FLASH_JEDEC_W25Q64JV         0x00EF4017UL
#define DYAD_FLASH_JEDEC_P25Q64SH         0x00856017UL
#define DYAD_FLASH_TOTAL_BYTES            (8UL * 1024UL * 1024UL)
#define DYAD_FLASH_SECTOR_BYTES           4096UL
#define DYAD_FLASH_PAGE_BYTES             256UL

/*
 * External 8MB Flash partitioning (CPL-05):
 *   0x000000 .. 0x3FFFFF : 4MB reserved for Stage 2 MCUBoot secondary OTA / assets
 *   0x400000 .. 0x7FEFFF : 4092KB circular 16B minute history ring (~181 days)
 *   0x7FF000 .. 0x7FFFFF : 4KB dedicated POST scratch sector (safe erase/write/read test)
 */
#define DYAD_FLASH_HIST_BASE_ADDR         0x00400000UL
#define DYAD_FLASH_HIST_SECTOR_COUNT      1023UL
#define DYAD_FLASH_HIST_TOTAL_BYTES       (DYAD_FLASH_HIST_SECTOR_COUNT * DYAD_FLASH_SECTOR_BYTES)
#define DYAD_FLASH_POST_SCRATCH_ADDR      0x007FF000UL

/*
 * Dyad v2.0 side-by-side slim architecture battery & charger parameters
 * (frozen with mechanical/params.json & procurement/PROCUREMENT_BOM_V2_FINAL.md):
 *   - Primary cell : 501420 + 1S PCM (5.0x14.0x22.5 mm), 3.7V/4.2V LiPo,
 *                    measured real capacity 95-135 mAh (typical 115 mAh)
 *   - Compat cell  : 401420 + 1S PCM (4.0x14.0x22.5 mm), 3.7V/4.2V LiPo,
 *                    measured real capacity 75-110 mAh (drop-in slim option)
 *   - Charger IC   : TP4057-42 with Rprog = 10 kOhm -> ~100 mA CC
 *                    (0.74C-1.05C safe range for primary 501420; 0.87C @ 115 mAh typ)
 */
#define DYAD_BATT_CAPACITY_MAH            115U  /* Primary 501420 typical real capacity (95-135 mAh) */
#define DYAD_BATT_PRIMARY_MIN_MAH         95U   /* Primary 501420 min real capacity */
#define DYAD_BATT_COMPAT_MIN_MAH          75U   /* Drop-in compat 401420 min real capacity (75-110 mAh) */
#define DYAD_BATT_COMPAT_MAX_MAH          135U  /* Primary 501420 max real capacity */
#define DYAD_BATT_CHARGE_CURRENT_MA       100U
#define DYAD_BATT_RPROG_OHM               10000UL

/*
 * 0827 Vibration Motor hard safety limit (rated 2.7~3.3V driven from up to 4.2V VBAT)
 * & HW P0-5 TMP117 thermal-rise masking after sustained vibration (> 1.0 s -> 60 s mask).
 */
#define DYAD_MOTOR_MAX_DUTY_PCT           75U
#define DYAD_MOTOR_TMP_MASK_THRESH_MS     1000U
#define DYAD_MOTOR_TMP_MASK_HOLD_SEC      60U

/* Default runtime thresholds (configurable via BLE Control Point 0x0002 Opcode 0x04) */
#define DYAD_DEFAULT_MAX_HR_BPM           185U
#define DYAD_DEFAULT_RECOVERY_HR_BPM      0U    /* 0 = disabled until user enables */
#define DYAD_DEFAULT_LOST_ALERT_SEC       5U    /* Anti-loss double-buzz after 5s undocked disconnect */
#define DYAD_DEFAULT_USER_MAX_HR_ZONES    190U  /* Reference HRmax for Zone 0..5 calculation */
#define DYAD_LOW_BATT_ALERT_PCT           15U   /* Alert code 2 when base_batt < 15% */

/*
 * Hall sensor debounce (DRV5032FA 5 Hz / 200 ms sampling period):
 * 300 ms spans > 1.5x DRV5032FA period to eliminate double-trigger glitches
 * when sliding across the checkerboard corner magnets along -X.
 */
#define DYAD_HALL_DEBOUNCE_MS             300U

/* Sampling periods */
#define DYAD_PPG_SAMPLE_HZ                25U
#define DYAD_PPG_SAMPLE_PERIOD_MS         (1000U / DYAD_PPG_SAMPLE_HZ)
#define DYAD_TELEMETRY_PERIOD_MS          1000U
#define DYAD_HISTORY_INTERVAL_SEC         60U

#endif /* DYAD_CONFIG_H_ */
