/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Dyad Base EVT-1 Stage 1 Main Firmware Entry Point
 *
 * Architecture:
 *   1. Arm mandatory hardware WDT immediately.
 *   2. Initialize all base peripherals (BMI270, SPA06-003/SPL06, EM7028,
 *      TMP117, W25Q64/P25Q64 Flash, DRV5032 Hall, VBAT ADC/Charger, Motor/LED).
 *   3. Run Stage 1 Power-On Self-Test (POST) -> RTT summary + BLE 0x0005.
 *   4. Start dual-link BLE peripheral (CONFIG_BT_MAX_CONN=2) exposing HRS,
 *      BAS, DIS, and Custom Dyad Service (0x0001..0x0005).
 *   5. Run LFXO-anchored 25 Hz PPG/IMU acquisition + non-blocking TMP117 +
 *      1 Hz telemetry/alert/history loop with desk-immune off-wrist sleep
 *      and on-demand <50uA bench sleep mode.
 */

#include "dyad_ble.h"
#include "dyad_config.h"
#include "dyad_post.h"
#include "dyad_proto.h"
#include "dyad_sensors.h"
#include "dyad_state.h"
#include "em7028_regs.h"
#include "ppg_hr_algo.h"
#include "tmp117_core.h"

#include <stdlib.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(dyad_main, LOG_LEVEL_INF);

static dyad_state_t s_state;
static ppg_hr_ctx_t s_ppg;
static pwr_status_t s_pwr;
static dyad_post_wire_t s_post;

static K_MUTEX_DEFINE(s_state_lock);
static K_MUTEX_DEFINE(s_hist_lock);

/* Pending deferred actions triggered from BLE Control Point or ISRs */
static volatile bool s_rerun_post_req;
static volatile uint16_t s_bench_sleep_req_sec;
static volatile bool s_reset_daily_req;
static volatile bool s_wake_event;

/* History sync streaming state (protected by s_hist_lock) */
static uint32_t s_hist_sync_cursor;
static uint16_t s_hist_batch_seq;
static bool s_hist_sync_active;

static void hist_sync_work_fn(struct k_work *work)
{
	k_mutex_lock(&s_hist_lock, K_FOREVER);
	bool active = s_hist_sync_active;
	uint32_t cursor = s_hist_sync_cursor;
	uint16_t batch_seq = s_hist_batch_seq;
	k_mutex_unlock(&s_hist_lock);

	if ((!active) || (!dyad_ble_history_subscribed())) {
		k_mutex_lock(&s_hist_lock, K_FOREVER);
		s_hist_sync_active = false;
		k_mutex_unlock(&s_hist_lock);
		(void)drv_spi_flash_sleep();
		return;
	}

	if (!drv_spi_flash_is_ready()) {
		k_mutex_lock(&s_hist_lock, K_FOREVER);
		s_hist_sync_active = false;
		k_mutex_unlock(&s_hist_lock);
		return;
	}

	/* Fit batch size to subscribed History peer MTU (up to 14 records @ MTU >= 233) */
	uint16_t payload_mtu = dyad_ble_history_payload_mtu();
	uint8_t max_recs = DYAD_HISTORY_BATCH_MAX;
	if (payload_mtu > (DYAD_HISTORY_BATCH_HDR + DYAD_HISTORY_BATCH_CRC)) {
		uint16_t fit = (uint16_t)((payload_mtu - DYAD_HISTORY_BATCH_HDR -
					   DYAD_HISTORY_BATCH_CRC) / DYAD_HISTORY_RECORD_LEN);
		if (fit == 0U) {
			fit = 1U;
		}
		if (fit < max_recs) {
			max_recs = (uint8_t)fit;
		}
	}

	dyad_history_record_t recs[DYAD_HISTORY_BATCH_MAX];
	bool has_more = false;
	uint32_t next_id = cursor;
	int cnt = drv_spi_flash_read_from(cursor, recs, max_recs, &has_more, &next_id);
	if (cnt < 0) {
		LOG_WRN("History read failed (%d)", cnt);
		k_mutex_lock(&s_hist_lock, K_FOREVER);
		s_hist_sync_active = false;
		k_mutex_unlock(&s_hist_lock);
		(void)drv_spi_flash_sleep();
		return;
	}

	uint8_t pkt[DYAD_HISTORY_BATCH_MAX_PKT];
	size_t pkt_len = 0U;
	int rc = dyad_history_batch_encode(batch_seq, recs, (uint8_t)cnt,
					   has_more, pkt, sizeof(pkt), &pkt_len);
	if (rc == 0) {
		int nrc = dyad_ble_notify_history_batch(pkt, pkt_len);
		if (nrc == 0) {
			k_mutex_lock(&s_hist_lock, K_FOREVER);
			if (s_hist_sync_active && (s_hist_sync_cursor == cursor)) {
				s_hist_batch_seq   = (uint16_t)(batch_seq + 1U);
				s_hist_sync_cursor = next_id;
			}
			k_mutex_unlock(&s_hist_lock);
		} else {
			/* Back off slightly on TX congestion */
			(void)k_work_reschedule(k_work_delayable_from_work(work), K_MSEC(40));
			return;
		}
	}

	if (has_more && (cnt > 0)) {
		(void)k_work_reschedule(k_work_delayable_from_work(work), K_MSEC(20));
	} else {
		k_mutex_lock(&s_hist_lock, K_FOREVER);
		s_hist_sync_active = false;
		uint16_t done_batches = s_hist_batch_seq;
		k_mutex_unlock(&s_hist_lock);
		(void)drv_spi_flash_sleep();
		LOG_INF("History sync complete (batches=%u)", done_batches);
	}
}

static K_WORK_DELAYABLE_DEFINE(s_hist_sync_work, hist_sync_work_fn);

static void update_status_led_for_state(void)
{
	if (s_pwr.chg_state == PWR_CHG_CHARGING) {
		(void)drv_led_set_mode(DYAD_LED_CHARGING_GLOW);
	} else if (s_pwr.chg_state == PWR_CHG_FULL) {
		(void)drv_led_set_mode(DYAD_LED_CHARGED_FULL);
	} else if (dyad_ble_conn_count() == 0U) {
		(void)drv_led_set_mode(DYAD_LED_ADV_PULSE);
	} else {
		(void)drv_led_set_mode(DYAD_LED_OFF);
	}
}

static void trigger_haptics_with_thermal_guard(haptic_pattern_t pat)
{
	if (pat == HAPTIC_PAT_NONE) {
		return;
	}
	if (drv_haptics_trigger(pat) == 0) {
		uint16_t on_ms = haptics_pattern_on_duration_ms(pat);
		if (on_ms > 0U) {
			k_mutex_lock(&s_state_lock, K_FOREVER);
			dyad_state_on_motor_run(&s_state, on_ms);
			k_mutex_unlock(&s_state_lock);
		}
	}
}

/* ---- Hardware & BLE event callbacks ---- */
static void on_hall_changed(bool docked)
{
	k_mutex_lock(&s_state_lock, K_FOREVER);
	haptic_pattern_t pat = dyad_state_on_hall_change(&s_state, docked);
	k_mutex_unlock(&s_state_lock);

	s_wake_event = true;
	trigger_haptics_with_thermal_guard(pat);
}

static void on_imu_int1(void)
{
	s_wake_event = true;
}

static void on_ble_conn_count_changed(uint8_t active_conns)
{
	k_mutex_lock(&s_state_lock, K_FOREVER);
	dyad_state_on_ble_conn_change(&s_state, active_conns);
	k_mutex_unlock(&s_state_lock);

	if (active_conns > 0U) {
		s_wake_event = true;
	}
}

static dyad_ctrl_status_t on_ble_ctrl_cmd(const dyad_ctrl_cmd_t *cmd, uint32_t *detail_out)
{
	haptic_pattern_t hap = HAPTIC_PAT_NONE;
	bool hist_req = false;
	uint32_t hist_from = 0U;
	bool hist_ack = false;
	uint32_t hist_ack_id = 0U;

	k_mutex_lock(&s_state_lock, K_FOREVER);
	dyad_ctrl_status_t st = dyad_state_apply_cmd(&s_state, cmd, &hap,
						     &hist_req, &hist_from,
						     &hist_ack, &hist_ack_id);
	k_mutex_unlock(&s_state_lock);

	if (st != DYAD_RSP_OK) {
		return st;
	}

	trigger_haptics_with_thermal_guard(hap);

	/* Wake main thread; BMI270 gyro enable is synchronized on main thread (single I2C0 owner) */
	s_wake_event = true;

	if (hist_req) {
		if (!drv_spi_flash_is_ready()) {
			return DYAD_RSP_ERR_BUSY;
		}
		uint32_t oldest = drv_spi_flash_oldest_id();
		uint32_t start_id = (hist_from < oldest) ? oldest : hist_from;
		if (start_id == 0U) {
			start_id = 1U;
		}
		k_mutex_lock(&s_hist_lock, K_FOREVER);
		s_hist_sync_cursor = start_id;
		s_hist_batch_seq   = 0U;
		s_hist_sync_active = true;
		k_mutex_unlock(&s_hist_lock);

		if (detail_out != NULL) {
			*detail_out = drv_spi_flash_count_unread();
		}
		(void)k_work_reschedule(&s_hist_sync_work, K_MSEC(20));
	}

	if (hist_ack) {
		(void)drv_spi_flash_ack(hist_ack_id);
	}

	if (cmd->opcode == DYAD_OP_BENCH_DIAG) {
		if (cmd->payload.bench.action == DYAD_BENCH_RERUN_POST) {
			s_rerun_post_req = true;
		} else if (cmd->payload.bench.action == DYAD_BENCH_ENTER_SLEEP_SEC) {
			s_bench_sleep_req_sec = (cmd->payload.bench.param == 0U)
							? 30U
							: cmd->payload.bench.param;
		} else if (cmd->payload.bench.action == DYAD_BENCH_RESET_DAILY) {
			s_reset_daily_req = true;
		}
	}

	return DYAD_RSP_OK;
}

int main(void)
{
	LOG_INF("Dyad Base EVT-1 Stage 1 booting...");

	/* 1. Arm mandatory hardware watchdog first */
	(void)drv_wdt_init(CONFIG_DYAD_WDT_TIMEOUT_MS);

	/* 2. Initialize all hardware peripherals */
	(void)drv_haptics_led_init();
	(void)drv_power_init(on_hall_changed);
	(void)drv_bmi270_init(on_imu_int1);
	(void)drv_spa06_init();
	(void)drv_em7028_init();
	(void)drv_tmp117_init();
	(void)drv_spi_flash_init();

	/* Initialize core state machine & PPG DSP */
	dyad_state_init(&s_state, 0U);
	s_state.hall_docked = drv_power_hall_is_docked();
	ppg_hr_init(&s_ppg, DYAD_DEFAULT_USER_MAX_HR_ZONES);

	/* 3. Execute Stage 1 Power-On Self-Test */
	dyad_post_run(&s_post);

	/* Power down BMI270 gyro after POST 6-axis check to save ~650 uA at rest */
	bool gyro_enabled = false;
	(void)drv_bmi270_set_gyro_enabled(false);
	(void)drv_power_sample(&s_pwr);

	/* 4. Start dual-link BLE GATT stack */
	const dyad_ble_callbacks_t ble_cbs = {
		.on_conn_count_changed = on_ble_conn_count_changed,
		.on_ctrl_cmd           = on_ble_ctrl_cmd,
	};
	int err = dyad_ble_init(&ble_cbs);
	if (err == 0) {
		dyad_ble_set_post_diag(&s_post);
		(void)dyad_ble_update_battery(s_pwr.soc_pct);
	}

#if IS_ENABLED(CONFIG_DYAD_LOW_POWER_BENCH_MODE)
	/* Optional bench measurement mode for <50 uA static current acceptance */
	LOG_INF("CONFIG_DYAD_LOW_POWER_BENCH_MODE enabled: holding <50 uA sleep loop");
	while (1) {
		drv_pm_run_bench_sleep(60U);
	}
#endif

	/* 5. Main LFXO-anchored 25 Hz acquisition & 1 Hz telemetry / history loop */
	uint32_t sec_counter = 0U;
	uint32_t off_wrist_sec = 0U;
	bool low_power_idle = false;
	bool charger_opt_suspended = false;
	int16_t skin_temp_x100 = s_post.skin_temp_x100;
	bool tmp117_pending = false;
	uint8_t tmp117_wait_ticks = 0U;
	uint16_t last_ppg_raw = s_post.ppg_raw;
	uint16_t sleep_ref_ppg = s_post.ppg_raw;

	dyad_raw_ppg_sample_t raw_batch[DYAD_RAW_PPG_MAX_SAMPLES];
	uint8_t raw_batch_cnt = 0U;
	uint16_t raw_seq = 0U;
	uint32_t raw_base_ms = 0U;

	int64_t next_tick_ms = k_uptime_get();
	int64_t next_1hz_ms  = next_tick_ms + 1000;

	while (1) {
		drv_wdt_feed();

		/* Snapshot protected state flags once per tick */
		k_mutex_lock(&s_state_lock, K_FOREVER);
		bool workout_active = s_state.workout_running;
		bool raw_ppg_en     = s_state.raw_ppg_stream_en;
		k_mutex_unlock(&s_state_lock);

		/* Handle deferred bench / diagnostic commands from BLE Control Point */
		if (s_rerun_post_req) {
			s_rerun_post_req = false;
			if (low_power_idle) {
				drv_pm_enter_low_power_sensors(false);
				ppg_hr_reset_filter(&s_ppg);
				low_power_idle = false;
				charger_opt_suspended = false;
			} else if (charger_opt_suspended) {
				(void)drv_tmp117_set_sleep(false);
				(void)drv_em7028_set_sleep(false);
				ppg_hr_reset_filter(&s_ppg);
				charger_opt_suspended = false;
			}
			tmp117_pending = false;
			(void)drv_bmi270_set_gyro_enabled(true);
			dyad_post_run(&s_post);
			dyad_ble_set_post_diag(&s_post);
			gyro_enabled = workout_active || raw_ppg_en;
			(void)drv_bmi270_set_gyro_enabled(gyro_enabled);
			next_tick_ms = k_uptime_get();
		}
		if (s_reset_daily_req) {
			s_reset_daily_req = false;
			drv_bmi270_reset_daily_steps();
			drv_spa06_reset_daily_elev();
		}
		if (s_bench_sleep_req_sec > 0U) {
			uint16_t dur = s_bench_sleep_req_sec;
			s_bench_sleep_req_sec = 0U;
			tmp117_pending = false;
			int64_t before_ms = k_uptime_get();
			drv_pm_run_bench_sleep(dur);
			int64_t after_ms = k_uptime_get();
			/* Preserve LFXO wall-clock Unix time across bench sleep */
			if (after_ms > before_ms) {
				uint32_t delta_s = (uint32_t)((after_ms - before_ms) / 1000);
				k_mutex_lock(&s_state_lock, K_FOREVER);
				s_state.unix_ts += delta_s;
				k_mutex_unlock(&s_state_lock);
			}
			ppg_hr_reset_filter(&s_ppg);
			low_power_idle = false;
			charger_opt_suspended = false;
			gyro_enabled = false;
			next_tick_ms = after_ms;
			next_1hz_ms  = after_ms + 1000;
		}

		/*
		 * Wake from off-wrist sensor suspend on Hall/IMU/VBUS-unplug/BLE event
		 * or active session. While seated on VBUS without Opcode 0x07 debug or
		 * active workout, ignore spurious wakes so EM7028 stays off on dock;
		 * VBUS falling edge clears s_pwr.vbus_present and sets s_wake_event
		 * for <1 s acquisition recovery.
		 */
		if (low_power_idle) {
			bool allow_wake = raw_ppg_en || workout_active ||
					  ((!s_pwr.vbus_present) &&
					   (s_wake_event || (dyad_ble_conn_count() > 0U)));
			if (allow_wake) {
				s_wake_event = false;
				drv_pm_enter_low_power_sensors(false);
				ppg_hr_reset_filter(&s_ppg);
				low_power_idle = false;
				charger_opt_suspended = false;
				gyro_enabled = false;
				off_wrist_sec = 0U;
				next_tick_ms = k_uptime_get();
			} else if (s_wake_event) {
				s_wake_event = false;
			}
		}

		/*
		 * Arch 1 bottom direct charging: automatically suspend EM7028 & TMP117
		 * whenever VBUS is present and Opcode 0x07 raw PPG bench debug is off.
		 * Eliminates left-slot green LED leakage, dock reflection false-worn,
		 * and TP4057 charging heat sampling while preserving boot POST and
		 * bench debug (Opcode 0x07).
		 */
		if (!low_power_idle) {
			bool want_opt_suspend = s_pwr.vbus_present && (!raw_ppg_en);
			if (want_opt_suspend && (!charger_opt_suspended)) {
				tmp117_pending = false;
				(void)drv_em7028_set_sleep(true);
				(void)drv_tmp117_set_sleep(true);
				ppg_hr_reset_filter(&s_ppg);
				charger_opt_suspended = true;
				LOG_INF("VBUS present: suspended EM7028 & TMP117");
			} else if ((!want_opt_suspend) && charger_opt_suspended) {
				(void)drv_tmp117_set_sleep(false);
				(void)drv_em7028_set_sleep(false);
				ppg_hr_reset_filter(&s_ppg);
				charger_opt_suspended = false;
				LOG_INF("Resumed EM7028 & TMP117 (VBUS=%u, raw_ppg=%u)",
					s_pwr.vbus_present ? 1U : 0U,
					raw_ppg_en ? 1U : 0U);
			}
		}

		/* Synchronize BMI270 gyro power state on main thread (single I2C0 owner) */
		if (!low_power_idle) {
			bool want_gyro = workout_active || raw_ppg_en;
			if (want_gyro != gyro_enabled) {
				if (drv_bmi270_set_gyro_enabled(want_gyro) == 0) {
					gyro_enabled = want_gyro;
				}
			}
		}

		/* 25 Hz sampling of BMI270 + EM7028 + non-blocking TMP117 fetch when active */
		if (!low_power_idle) {
			dyad_imu_sample_t imu;
			memset(&imu, 0, sizeof(imu));
			(void)drv_bmi270_read_sample(&imu);

			if (!charger_opt_suspended) {
				uint16_t ppg_raw = 0U;
				if (drv_em7028_read_ppg(&ppg_raw) == 0) {
					last_ppg_raw = ppg_raw;
					ppg_hr_process(&s_ppg, ppg_raw, drv_bmi270_motion_rms_mg());
					if (s_ppg.out.agc_step_req != 0) {
						if (drv_em7028_adjust_led_current(s_ppg.out.agc_step_req) > 0) {
							ppg_hr_notify_agc_step(&s_ppg);
						}
					}

					if (raw_ppg_en && dyad_ble_raw_ppg_subscribed()) {
						if (raw_batch_cnt == 0U) {
							raw_base_ms = (uint32_t)k_uptime_get();
						}
						raw_batch[raw_batch_cnt].ppg_raw  = ppg_raw;
						raw_batch[raw_batch_cnt].acc_x_mg = imu.ax_mg;
						raw_batch[raw_batch_cnt].acc_y_mg = imu.ay_mg;
						raw_batch[raw_batch_cnt].acc_z_mg = imu.az_mg;
						raw_batch_cnt++;

						uint8_t target = (dyad_ble_raw_ppg_payload_mtu() >= DYAD_RAW_PPG_MAX_PKT)
									 ? DYAD_RAW_PPG_MAX_SAMPLES
									 : 1U;
						if (raw_batch_cnt >= target) {
							uint8_t raw_pkt[DYAD_RAW_PPG_MAX_PKT];
							size_t raw_len = 0U;
							if (dyad_raw_ppg_encode(raw_seq++, raw_base_ms,
										raw_batch, raw_batch_cnt,
										raw_pkt, sizeof(raw_pkt),
										&raw_len) == 0) {
								(void)dyad_ble_notify_raw_ppg(raw_pkt, raw_len);
							}
							raw_batch_cnt = 0U;
						}
					} else {
						raw_batch_cnt = 0U;
					}
				}

				/* Non-blocking TMP117 One-Shot fetch (~240 ms after trigger, <0.2 ms I2C read) */
				if (tmp117_pending) {
					if (tmp117_wait_ticks > 0U) {
						tmp117_wait_ticks--;
					}
					if (tmp117_wait_ticks == 0U) {
						int16_t t = TMP117_TEMP_UNAVAILABLE;
						if (drv_tmp117_fetch_centi_c(&t) == 0) {
							skin_temp_x100 = t;
						}
						tmp117_pending = false;
					}
				}
			} else {
				raw_batch_cnt = 0U;
			}
		}

		/* LFXO-anchored 1 Hz processing (immune to I2C/Flash latency drift) */
		int64_t now_ms = k_uptime_get();
		if (now_ms >= next_1hz_ms) {
			next_1hz_ms += 1000;
			if ((now_ms - next_1hz_ms) > 3000) {
				next_1hz_ms = now_ms + 1000;
			}
			sec_counter++;

			/*
			 * Poll VBUS_DET & CHRG_STAT# GPIOs every 1 s (~0 uA) for instant
			 * charging state visibility in nRF Connect; run SAADC VBAT every 60 s
			 * or immediately on charger plug/unplug transition.
			 * On VBUS falling edge (dock removal), set s_wake_event immediately
			 * for <1 s acquisition recovery.
			 */
			bool prev_vbus = s_pwr.vbus_present;
			bool chg_changed = drv_power_poll_charger(&s_pwr);
			if (prev_vbus && (!s_pwr.vbus_present)) {
				s_wake_event = true;
			}
			if (chg_changed ||
			    ((sec_counter % (uint32_t)CONFIG_DYAD_VBAT_SAMPLE_INTERVAL_SEC) == 0U)) {
				if (drv_power_sample(&s_pwr) == 0) {
					(void)dyad_ble_update_battery(s_pwr.soc_pct);
				}
				update_status_led_for_state();
			} else if (s_pwr.vbus_present && (drv_led_get_mode() == DYAD_LED_OFF)) {
				/* Apply charging/full LED once boot POST blink completes */
				update_status_led_for_state();
			}

			/* Barometer @ 1 Hz (if populated) */
			if ((!low_power_idle) && drv_spa06_is_present()) {
				spa06_sample_t baro;
				(void)drv_spa06_read(&baro);
			}

			/* Trigger non-blocking TMP117 One-Shot every 5 s (zero 25 Hz loop stall) */
			if ((!low_power_idle) && (!charger_opt_suspended) &&
			    (!(s_pwr.vbus_present && (!raw_ppg_en))) &&
			    (!tmp117_pending) && ((sec_counter % 5U) == 0U)) {
				if (drv_tmp117_trigger_oneshot() == 0) {
					tmp117_pending = true;
					tmp117_wait_ticks = 6U; /* 6 * 40ms = 240ms > 125ms 8x avg */
				}
			}

			/* Advance 1 Hz state machine & emit BLE telemetry + HRS */
			dyad_tick_input_t tin = {
				.worn           = (!low_power_idle) && (!charger_opt_suspended) &&
						  s_ppg.out.worn,
				.hr_bpm         = s_ppg.out.hr_bpm,
				.hr_conf        = s_ppg.out.hr_conf,
				.hr_zone        = s_ppg.out.hr_zone,
				.hrv_rmssd_x10  = s_ppg.out.hrv_rmssd_x10,
				.base_batt      = s_pwr.soc_pct,
				.charging       = (s_pwr.chg_state == PWR_CHG_CHARGING),
				.vbus_present   = s_pwr.vbus_present,
				.steps_today    = drv_bmi270_steps_today(),
				.skin_temp_x100 = skin_temp_x100,
				.elev_gain_dm   = drv_spa06_elev_gain_dm(),
			};

			dyad_tick_output_t tout;
			k_mutex_lock(&s_state_lock, K_FOREVER);
			bool closing_minute = ((s_state.min_sec_counter + 1U) >=
					       DYAD_HISTORY_INTERVAL_SEC);
			uint16_t min_steps = closing_minute ? drv_bmi270_consume_min_steps() : 0U;
			int16_t  min_elev  = closing_minute ? drv_spa06_consume_min_elev_dm() : 0;
			dyad_state_tick_1hz(&s_state, &tin, min_steps, min_elev, &tout);
			k_mutex_unlock(&s_state_lock);

			trigger_haptics_with_thermal_guard(tout.trigger_haptic);

			/* Push 24B CPL-05 telemetry & standard SIG HRS (with contact + RR) */
			(void)dyad_ble_notify_telemetry(&tout.telemetry);
			uint16_t rr_buf[PPG_MAX_PENDING_RR];
			uint8_t rr_cnt = ppg_hr_pop_rr_ms(&s_ppg, rr_buf, PPG_MAX_PENDING_RR);
			(void)dyad_ble_notify_hrs(tout.telemetry.hr_bpm, tout.telemetry.worn,
						  rr_buf, rr_cnt);

			/* Persist 16B minute record to external Flash & sleep Flash immediately */
			if (tout.history_ready && drv_spi_flash_is_ready()) {
				uint32_t assigned_id = 0U;
				if (drv_spi_flash_append(&tout.history_rec, &assigned_id) == 0) {
					LOG_DBG("Saved minute history id=%u (hr=%u steps=%u)",
						(unsigned int)assigned_id,
						tout.history_rec.avg_hr,
						tout.history_rec.steps_in_min);
				}
				k_mutex_lock(&s_hist_lock, K_FOREVER);
				bool syncing = s_hist_sync_active;
				k_mutex_unlock(&s_hist_lock);
				if (!syncing) {
					(void)drv_spi_flash_sleep();
				}
			}

			/*
			 * Automatic off-wrist sensor sleep with desk-immune lightweight I2C1 probe.
			 * Skip the 5 s EM7028 optical wake probe while seated on VBUS to eliminate
			 * left-slot green LED flashes and dock reflection wakeups.
			 */
			if (low_power_idle) {
				if ((!s_pwr.vbus_present) && ((sec_counter % 5U) == 0U)) {
					uint16_t probe_raw = 0U;
					if (drv_pm_probe_em7028(&probe_raw) == 0) {
						bool in_skin_band = (probe_raw >= EM7028_ADC_OFF_WRIST_LOW) &&
								    (probe_raw <= EM7028_ADC_SAT_HIGH);
						bool ref_was_open = (sleep_ref_ppg < EM7028_ADC_OFF_WRIST_LOW) ||
								    (sleep_ref_ppg > EM7028_ADC_SAT_HIGH);
						int32_t delta = abs((int32_t)probe_raw - (int32_t)sleep_ref_ppg);

						/*
						 * Wake if skin appears after open air OR reflection shifts
						 * significantly (>1000 counts) — stays asleep on a static desk!
						 */
						if (in_skin_band && (ref_was_open || (delta > 1000))) {
							drv_pm_enter_low_power_sensors(false);
							ppg_hr_reset_filter(&s_ppg);
							low_power_idle = false;
							charger_opt_suspended = false;
							gyro_enabled = false;
							off_wrist_sec = 0U;
							next_tick_ms = k_uptime_get();
							LOG_INF("Optical wake detected (raw=%u, ref=%u)",
								probe_raw, sleep_ref_ppg);
						} else if (!in_skin_band) {
							/* Band lifted from desk into open air: update baseline */
							sleep_ref_ppg = probe_raw;
						}
					}
				}
			} else if (!tin.worn && !raw_ppg_en &&
				   !workout_active && (dyad_ble_conn_count() == 0U)) {
				off_wrist_sec++;
				if (off_wrist_sec >= (uint32_t)CONFIG_DYAD_OFF_WRIST_SLEEP_SEC) {
					sleep_ref_ppg = last_ppg_raw;
					tmp117_pending = false;
					s_wake_event = false;
					drv_pm_enter_low_power_sensors(true);
					low_power_idle = true;
					charger_opt_suspended = false;
					gyro_enabled = false;
				}
			} else {
				off_wrist_sec = 0U;
			}
		}

		/* Sleep until next deadline (1 s in off-wrist suspend, 40 ms active) */
		if (low_power_idle) {
			if (s_wake_event && (!s_pwr.vbus_present)) {
				/* Immediate wakeup on VBUS falling edge (dock removal) */
				continue;
			}
			int64_t sleep_ms = next_1hz_ms - k_uptime_get();
			if (sleep_ms < 50) {
				sleep_ms = 50;
			} else if (sleep_ms > 1000) {
				sleep_ms = 1000;
			}
			k_msleep((int32_t)sleep_ms);
		} else {
			next_tick_ms += (int64_t)DYAD_PPG_SAMPLE_PERIOD_MS;
			int64_t rem = next_tick_ms - k_uptime_get();
			if (rem < -200) {
				next_tick_ms = k_uptime_get();
			} else if (rem > 0) {
				k_msleep((int32_t)rem);
			}
		}
	}

	return 0;
}
