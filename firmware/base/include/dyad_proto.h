/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * CPL-05 BLE GATT Binary Protocol Codec (Little-Endian).
 * Pure portable C11 module shared between firmware and host unit tests.
 */

#ifndef DYAD_PROTO_H_
#define DYAD_PROTO_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Base UUID: 7A42xxxx-8F1C-4B6E-9D2A-31E509C8B401 */
#define DYAD_UUID_VAL_SVC         0x0000U
#define DYAD_UUID_VAL_TELEMETRY   0x0001U
#define DYAD_UUID_VAL_CTRL_PT     0x0002U
#define DYAD_UUID_VAL_HIST_DATA   0x0003U
#define DYAD_UUID_VAL_RAW_PPG     0x0004U
#define DYAD_UUID_VAL_POST_DIAG   0x0005U

/* Wire sizes frozen by CPL-05 */
#define DYAD_TELEMETRY_FRAME_LEN  24U
#define DYAD_HISTORY_RECORD_LEN   16U
#define DYAD_HISTORY_BATCH_MAX    14U
#define DYAD_HISTORY_BATCH_HDR    4U
#define DYAD_HISTORY_BATCH_CRC    2U
#define DYAD_HISTORY_BATCH_MAX_PKT \
	(DYAD_HISTORY_BATCH_HDR + (DYAD_HISTORY_BATCH_MAX * DYAD_HISTORY_RECORD_LEN) + \
	 DYAD_HISTORY_BATCH_CRC)

#define DYAD_RAW_PPG_MAX_SAMPLES  5U
#define DYAD_RAW_PPG_HDR_LEN      6U
#define DYAD_RAW_PPG_SAMPLE_LEN   8U
#define DYAD_RAW_PPG_MAX_PKT      (DYAD_RAW_PPG_HDR_LEN + \
				   (DYAD_RAW_PPG_MAX_SAMPLES * DYAD_RAW_PPG_SAMPLE_LEN))

#define DYAD_POST_DIAG_FRAME_LEN  28U

/* Telemetry ver_flags bits */
#define DYAD_FLAG_WORN            (1U << 0)
#define DYAD_FLAG_HALL_DOCKED     (1U << 1)
#define DYAD_FLAG_CHARGING        (1U << 2)
#define DYAD_FLAG_WORKOUT_ACTIVE  (1U << 3)
#define DYAD_FLAG_PROTO_VER_SHIFT 4U
#define DYAD_FLAG_PROTO_VER_MASK  0xF0U

/* Telemetry alert_code enum (CPL-05 Section III.1) */
typedef enum {
	DYAD_ALERT_NONE               = 0,
	DYAD_ALERT_HR_HIGH            = 1,
	DYAD_ALERT_LOW_BATTERY        = 2,
	DYAD_ALERT_SKIN_TEMP_ANOMALY  = 3,
	DYAD_ALERT_HR_RECOVERY_DONE   = 4,
	DYAD_ALERT_UNDOCKED_LOST      = 5,
} dyad_alert_code_t;

/* Control Point opcodes (CPL-05 Section III.2 + Stage 1 bench diag) */
typedef enum {
	DYAD_OP_SYNC_TIME        = 0x01,
	DYAD_OP_WORKOUT_CTRL     = 0x02,
	DYAD_OP_VIBRATE          = 0x03,
	DYAD_OP_SET_THRESHOLDS   = 0x04,
	DYAD_OP_HIST_SYNC_REQ    = 0x05,
	DYAD_OP_HIST_SYNC_ACK    = 0x06,
	DYAD_OP_PPG_DEBUG_CTRL   = 0x07,
	DYAD_OP_SCREEN_STATUS    = 0x10,
	DYAD_OP_BENCH_DIAG       = 0xF0,
} dyad_ctrl_opcode_t;

/* Workout action payload for DYAD_OP_WORKOUT_CTRL */
typedef enum {
	DYAD_WORKOUT_STOP         = 0,
	DYAD_WORKOUT_START        = 1,
	DYAD_WORKOUT_PAUSE_RESUME = 2,
} dyad_workout_action_t;

/* Bench diagnostic sub-actions for DYAD_OP_BENCH_DIAG */
typedef enum {
	DYAD_BENCH_RERUN_POST       = 0x01,
	DYAD_BENCH_ENTER_SLEEP_SEC  = 0x02,
	DYAD_BENCH_RESET_DAILY      = 0x03,
} dyad_bench_action_t;

/* Control Point Indicate response status */
typedef enum {
	DYAD_RSP_OK              = 0,
	DYAD_RSP_ERR_LEN         = 1,
	DYAD_RSP_ERR_ARG         = 2,
	DYAD_RSP_ERR_UNKNOWN_OP  = 3,
	DYAD_RSP_ERR_BUSY        = 4,
} dyad_ctrl_status_t;

/* 0x0001: 24-byte 1Hz Live Telemetry */
typedef struct {
	uint8_t  proto_ver;      /* 4-bit version (1) */
	bool     worn;
	bool     hall_docked;
	bool     charging;
	bool     workout_active;
	uint8_t  hr_bpm;
	uint8_t  hr_conf;
	uint8_t  base_batt;
	uint16_t hrv_rmssd;      /* 0.1 ms */
	uint32_t steps_today;
	uint32_t workout_sec;
	uint32_t unix_ts;
	uint8_t  hr_zone;        /* 0..5 */
	uint8_t  alert_code;     /* dyad_alert_code_t */
	int16_t  skin_temp_x100; /* 0.01 C; INT16_MIN if absent */
	uint16_t elev_gain_dm;   /* 0.1 m; 0 if absent */
} dyad_telemetry_t;

/* 0x0002: Parsed Control Point Command */
typedef struct {
	uint8_t opcode;
	uint8_t seq;
	union {
		struct {
			uint32_t unix_ts;
			int16_t  tz_offset_min;
		} sync_time;
		struct {
			uint8_t action;
		} workout;
		struct {
			uint8_t pattern;
		} vibrate;
		struct {
			uint8_t max_hr_bpm;
			uint8_t recovery_hr_bpm;
			uint8_t lost_alert_sec;
		} thresholds;
		struct {
			uint32_t from_record_id;
		} hist_req;
		struct {
			uint32_t acked_record_id;
		} hist_ack;
		struct {
			bool enable;
		} ppg_debug;
		struct {
			uint8_t screen_batt;
			uint8_t hall_state;
		} screen_status;
		struct {
			uint8_t  action;
			uint16_t param;
		} bench;
	} payload;
} dyad_ctrl_cmd_t;

/* 0x0003: 16-byte Minute-Level Offline History Record */
typedef struct {
	uint32_t unix_ts;
	uint8_t  avg_hr;
	uint8_t  min_hr;
	uint8_t  max_hr;
	uint8_t  valid_pct;
	uint16_t steps_in_min;
	uint16_t rmssd_x10;
	int16_t  skin_temp_x100;
	int16_t  elev_delta_dm;
} dyad_history_record_t;

/* 0x0004: Raw PPG + 3-Axis Accel Sample */
typedef struct {
	uint16_t ppg_raw;
	int16_t  acc_x_mg;
	int16_t  acc_y_mg;
	int16_t  acc_z_mg;
} dyad_raw_ppg_sample_t;

/* 0x0005: Stage 1 POST Summary Wire Struct */
typedef struct {
	uint16_t pass_mask;
	uint16_t warn_mask;
	uint8_t  bmi270_chip_id;
	uint8_t  baro_chip_id;
	uint8_t  em7028_pid;
	uint8_t  lfxo_src;
	uint16_t tmp117_dev_id;
	uint32_t flash_jedec_id;
	uint16_t vbat_mv;
	int16_t  skin_temp_x100;
	int32_t  pressure_pa;
	uint16_t ppg_raw;
	uint16_t imu_norm_mg;
	uint8_t  io_flags;
	uint8_t  post_overall;
} dyad_post_wire_t;

/* CRC16-CCITT (poly 0x1021, init 0xFFFF) */
uint16_t dyad_crc16_ccitt(const uint8_t *data, size_t len);

/* 0x0001 Telemetry encode/decode */
int dyad_telemetry_encode(const dyad_telemetry_t *in, uint8_t out[DYAD_TELEMETRY_FRAME_LEN]);
int dyad_telemetry_decode(const uint8_t in[DYAD_TELEMETRY_FRAME_LEN], dyad_telemetry_t *out);

/* 0x0002 Control Point decode + Indicate response encode */
dyad_ctrl_status_t dyad_ctrl_parse(const uint8_t *data, size_t len, dyad_ctrl_cmd_t *out);
size_t dyad_ctrl_encode_rsp(uint8_t opcode, uint8_t seq, dyad_ctrl_status_t status,
			    uint32_t detail, uint8_t *out, size_t out_max);

/* 0x0003 History record & batch framing */
int dyad_history_record_encode(const dyad_history_record_t *rec,
			       uint8_t out[DYAD_HISTORY_RECORD_LEN]);
int dyad_history_record_decode(const uint8_t in[DYAD_HISTORY_RECORD_LEN],
			       dyad_history_record_t *rec);
int dyad_history_batch_encode(uint16_t batch_seq, const dyad_history_record_t *recs,
			      uint8_t count, bool has_more,
			      uint8_t *out, size_t out_max, size_t *out_len);
int dyad_history_batch_verify(const uint8_t *pkt, size_t pkt_len,
			      uint16_t *batch_seq, uint8_t *count, bool *has_more);

/* 0x0004 Raw PPG debug stream batch encode */
int dyad_raw_ppg_encode(uint16_t seq, uint32_t base_uptime_ms,
			const dyad_raw_ppg_sample_t *samples, uint8_t count,
			uint8_t *out, size_t out_max, size_t *out_len);

/* 0x0005 POST diagnostic summary encode/decode */
int dyad_post_wire_encode(const dyad_post_wire_t *in, uint8_t out[DYAD_POST_DIAG_FRAME_LEN]);
int dyad_post_wire_decode(const uint8_t in[DYAD_POST_DIAG_FRAME_LEN], dyad_post_wire_t *out);

#endif /* DYAD_PROTO_H_ */
