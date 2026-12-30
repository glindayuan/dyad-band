/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Zephyr hardware driver layer interfaces for Dyad Base EVT-1.
 */

#ifndef DYAD_SENSORS_H_
#define DYAD_SENSORS_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "dyad_proto.h"
#include "flash_ring.h"
#include "haptics_guard.h"
#include "pwr_battery.h"
#include "spa06_core.h"

/* ---- BMI270 6-axis IMU (I2C0 0x68 + INT1 P0.12) ---- */
typedef struct {
	int16_t ax_mg;
	int16_t ay_mg;
	int16_t az_mg;
	int16_t gx_mdps_x10; /* 0.01 dps */
	int16_t gy_mdps_x10;
	int16_t gz_mdps_x10;
	uint16_t accel_norm_mg;
} dyad_imu_sample_t;

typedef void (*dyad_imu_int_cb_t)(void);

int drv_bmi270_init(dyad_imu_int_cb_t int_cb);
bool drv_bmi270_is_ready(void);
uint8_t drv_bmi270_chip_id(void);
int drv_bmi270_read_sample(dyad_imu_sample_t *out);
int drv_bmi270_set_gyro_enabled(bool enable);
int drv_bmi270_set_sleep(bool sleep);
uint32_t drv_bmi270_steps_today(void);
uint16_t drv_bmi270_consume_min_steps(void);
void drv_bmi270_reset_daily_steps(void);
float drv_bmi270_motion_rms_mg(void);

/* ---- SPA06-003 / SPL06-001 Barometer (I2C0 0x77, optional DNP) ---- */
int drv_spa06_init(void);
bool drv_spa06_is_present(void);
spa06_chip_type_t drv_spa06_chip_type(void);
uint8_t drv_spa06_prod_id(void);
int drv_spa06_wait_ready(uint32_t timeout_ms);
int drv_spa06_read(spa06_sample_t *out);
int drv_spa06_set_sleep(bool sleep);
uint16_t drv_spa06_elev_gain_dm(void);
int16_t drv_spa06_consume_min_elev_dm(void);
void drv_spa06_reset_daily_elev(void);

/* ---- EM7028 Green PPG (I2C1 0x24) ---- */
int drv_em7028_init(void);
bool drv_em7028_is_ready(void);
uint8_t drv_em7028_pid(void);
int drv_em7028_read_ppg(uint16_t *raw_out);
int drv_em7028_adjust_led_current(int8_t step);
int drv_em7028_set_sleep(bool sleep);

/* ---- TMP117 Skin Temp (I2C1 0x48) ---- */
int drv_tmp117_init(void);
bool drv_tmp117_is_ready(void);
uint16_t drv_tmp117_dev_id(void);
/* Blocking One-Shot read (for boot POST only; ~130 ms) */
int drv_tmp117_read_centi_c(int16_t *temp_x100_out);
/* Non-blocking One-Shot split API (for 25 Hz runtime loop; <0.2 ms each) */
int drv_tmp117_trigger_oneshot(void);
int drv_tmp117_fetch_centi_c(int16_t *temp_x100_out);
int drv_tmp117_set_sleep(bool sleep);

/* ---- SPI2 8MB External Flash (W25Q64JV / P25Q64SH) ---- */
int drv_spi_flash_init(void);
bool drv_spi_flash_is_ready(void);
int drv_spi_flash_self_test(void);
flash_ring_t *drv_spi_flash_ring(void);
int drv_spi_flash_append(const dyad_history_record_t *rec, uint32_t *assigned_id_out);
int drv_spi_flash_read_from(uint32_t from_record_id, dyad_history_record_t *out_recs,
			    uint8_t max_count, bool *has_more_out, uint32_t *next_id_out);
int drv_spi_flash_ack(uint32_t acked_record_id);
uint32_t drv_spi_flash_count_unread(void);
uint32_t drv_spi_flash_oldest_id(void);
int drv_spi_flash_sleep(void);

/* ---- Power (VBAT ADC P0.04, VBUS P0.07, CHRG# P0.26) & Hall (P0.02) ---- */
typedef void (*dyad_hall_cb_t)(bool docked);

int drv_power_init(dyad_hall_cb_t hall_cb);
int drv_power_sample(pwr_status_t *out);
bool drv_power_poll_charger(pwr_status_t *st);
bool drv_power_hall_is_docked(void);

/* ---- 0827 Vibration Motor (PWM0 Ch0 P0.22, <=75%) & Status LED (PWM0 Ch1 P0.17) ---- */
typedef enum {
	DYAD_LED_OFF = 0,
	DYAD_LED_POST_PASS,
	DYAD_LED_POST_WARN,
	DYAD_LED_POST_FAIL,
	DYAD_LED_ADV_PULSE,
	DYAD_LED_CHARGING_GLOW,
	DYAD_LED_CHARGED_FULL,
} dyad_led_mode_t;

int drv_haptics_led_init(void);
int drv_haptics_trigger(haptic_pattern_t pat);
int drv_haptics_stop(void);
int drv_led_set_mode(dyad_led_mode_t mode);
dyad_led_mode_t drv_led_get_mode(void);
int drv_haptics_led_sleep(bool sleep);

/* ---- Watchdog, 32.768kHz LFXO verification & Low-Power PM ---- */
int drv_wdt_init(uint32_t timeout_ms);
void drv_wdt_feed(void);
bool drv_clock_lfxo_is_running(void);
void drv_pm_enter_low_power_sensors(bool sleep);
int drv_pm_probe_em7028(uint16_t *raw_out);
void drv_pm_run_bench_sleep(uint16_t duration_sec);

#endif /* DYAD_SENSORS_H_ */
