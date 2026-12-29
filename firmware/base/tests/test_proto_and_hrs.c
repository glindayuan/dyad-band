/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "dyad_hrs_codec.h"
#include "dyad_proto.h"
#include "test_framework.h"

#include <errno.h>
#include <limits.h>

static void test_telemetry_wire_offsets_cpl05(void)
{
	dyad_telemetry_t in = {
		.proto_ver      = 1U,
		.worn           = true,
		.hall_docked    = true,
		.charging       = false,
		.workout_active = true,
		.hr_bpm         = 142U,
		.hr_conf        = 95U,
		.base_batt      = 83U,
		.hrv_rmssd      = 425U,       /* 42.5 ms */
		.steps_today    = 0x00012345UL,
		.workout_sec    = 0x00001A2BUL,
		.unix_ts        = 0x6770ABCDUL,
		.hr_zone        = 3U,
		.alert_code     = DYAD_ALERT_HR_RECOVERY_DONE,
		.skin_temp_x100 = 3345,       /* 33.45 C */
		.elev_gain_dm   = 245U,       /* 24.5 m */
	};

	uint8_t wire[DYAD_TELEMETRY_FRAME_LEN];
	EXPECT_EQ(dyad_telemetry_encode(&in, wire), 0);

	/* Verify exact CPL-05 Section III.1 byte offsets & little-endian layout */
	EXPECT_EQ(wire[0], 0x1BU); /* ver=1 (0x10) | worn(1) | docked(2) | workout(8) */
	EXPECT_EQ(wire[1], 142U);
	EXPECT_EQ(wire[2], 95U);
	EXPECT_EQ(wire[3], 83U);
	EXPECT_EQ(wire[4], 425U & 0xFFU);
	EXPECT_EQ(wire[5], (425U >> 8) & 0xFFU);
	EXPECT_EQ(wire[6], 0x45U);
	EXPECT_EQ(wire[7], 0x23U);
	EXPECT_EQ(wire[8], 0x01U);
	EXPECT_EQ(wire[9], 0x00U);
	EXPECT_EQ(wire[10], 0x2BU);
	EXPECT_EQ(wire[11], 0x1AU);
	EXPECT_EQ(wire[14], 0xCDU);
	EXPECT_EQ(wire[15], 0xABU);
	EXPECT_EQ(wire[16], 0x70U);
	EXPECT_EQ(wire[17], 0x67U);
	EXPECT_EQ(wire[18], 3U);
	EXPECT_EQ(wire[19], DYAD_ALERT_HR_RECOVERY_DONE);
	EXPECT_EQ(wire[20], (uint8_t)(3345 & 0xFF));
	EXPECT_EQ(wire[21], (uint8_t)((3345 >> 8) & 0xFF));
	EXPECT_EQ(wire[22], 245U);
	EXPECT_EQ(wire[23], 0U);

	dyad_telemetry_t dec;
	EXPECT_EQ(dyad_telemetry_decode(wire, &dec), 0);
	EXPECT_EQ(dec.proto_ver, 1U);
	EXPECT_TRUE(dec.worn);
	EXPECT_TRUE(dec.hall_docked);
	EXPECT_FALSE(dec.charging);
	EXPECT_TRUE(dec.workout_active);
	EXPECT_EQ(dec.hr_bpm, 142U);
	EXPECT_EQ(dec.hr_conf, 95U);
	EXPECT_EQ(dec.base_batt, 83U);
	EXPECT_EQ(dec.hrv_rmssd, 425U);
	EXPECT_EQ(dec.steps_today, 0x00012345UL);
	EXPECT_EQ(dec.workout_sec, 0x00001A2BUL);
	EXPECT_EQ(dec.unix_ts, 0x6770ABCDUL);
	EXPECT_EQ(dec.hr_zone, 3U);
	EXPECT_EQ(dec.alert_code, DYAD_ALERT_HR_RECOVERY_DONE);
	EXPECT_EQ(dec.skin_temp_x100, 3345);
	EXPECT_EQ(dec.elev_gain_dm, 245U);
}

static void test_telemetry_clamping_and_dnp_sentinels(void)
{
	dyad_telemetry_t in = {
		.proto_ver      = 1U,
		.hr_conf        = 250U,       /* Clamped to 100 */
		.base_batt      = 150U,       /* Clamped to 100 */
		.hr_zone        = 9U,         /* Clamped to 5 */
		.skin_temp_x100 = INT16_MIN,  /* TMP117 DNP sentinel */
		.elev_gain_dm   = 0U,         /* SPA06 DNP sentinel */
	};
	uint8_t wire[DYAD_TELEMETRY_FRAME_LEN];
	dyad_telemetry_t dec;
	EXPECT_EQ(dyad_telemetry_encode(&in, wire), 0);
	EXPECT_EQ(dyad_telemetry_decode(wire, &dec), 0);
	EXPECT_EQ(dec.hr_conf, 100U);
	EXPECT_EQ(dec.base_batt, 100U);
	EXPECT_EQ(dec.hr_zone, 5U);
	EXPECT_EQ(dec.skin_temp_x100, INT16_MIN);
	EXPECT_EQ(dec.elev_gain_dm, 0U);

	EXPECT_EQ(dyad_telemetry_encode(NULL, wire), -EINVAL);
	EXPECT_EQ(dyad_telemetry_decode(wire, NULL), -EINVAL);
}

static void test_ctrl_point_all_opcodes_and_errors(void)
{
	dyad_ctrl_cmd_t cmd;

	/* 0x01: Sync time (+480 min = UTC+8) */
	uint8_t op_time[] = { 0x01, 0x07, 0x10, 0x20, 0x30, 0x40, 0xE0, 0x01 };
	EXPECT_EQ(dyad_ctrl_parse(op_time, sizeof(op_time), &cmd), DYAD_RSP_OK);
	EXPECT_EQ(cmd.opcode, DYAD_OP_SYNC_TIME);
	EXPECT_EQ(cmd.seq, 7U);
	EXPECT_EQ(cmd.payload.sync_time.unix_ts, 0x40302010UL);
	EXPECT_EQ(cmd.payload.sync_time.tz_offset_min, 480);

	/* Invalid tz offset (> +840) */
	uint8_t op_bad_tz[] = { 0x01, 0x08, 0x10, 0x20, 0x30, 0x40, 0xE8, 0x03 };
	EXPECT_EQ(dyad_ctrl_parse(op_bad_tz, sizeof(op_bad_tz), &cmd), DYAD_RSP_ERR_ARG);

	/* 0x02: Workout */
	uint8_t op_wo[] = { 0x02, 0x01, 0x01 };
	EXPECT_EQ(dyad_ctrl_parse(op_wo, sizeof(op_wo), &cmd), DYAD_RSP_OK);
	EXPECT_EQ(cmd.payload.workout.action, DYAD_WORKOUT_START);
	uint8_t op_wo_bad[] = { 0x02, 0x01, 0x05 };
	EXPECT_EQ(dyad_ctrl_parse(op_wo_bad, sizeof(op_wo_bad), &cmd), DYAD_RSP_ERR_ARG);

	/* 0x03: Vibrate */
	uint8_t op_vib[] = { 0x03, 0x02, 0x02 };
	EXPECT_EQ(dyad_ctrl_parse(op_vib, sizeof(op_vib), &cmd), DYAD_RSP_OK);
	EXPECT_EQ(cmd.payload.vibrate.pattern, 2U);
	uint8_t op_vib_bad[] = { 0x03, 0x02, 0x00 };
	EXPECT_EQ(dyad_ctrl_parse(op_vib_bad, sizeof(op_vib_bad), &cmd), DYAD_RSP_ERR_ARG);

	/* 0x04: Thresholds (max_hr=180, recovery_hr=115, lost_alert=5s) */
	uint8_t op_thr[] = { 0x04, 0x03, 180U, 115U, 5U };
	EXPECT_EQ(dyad_ctrl_parse(op_thr, sizeof(op_thr), &cmd), DYAD_RSP_OK);
	EXPECT_EQ(cmd.payload.thresholds.max_hr_bpm, 180U);
	EXPECT_EQ(cmd.payload.thresholds.recovery_hr_bpm, 115U);
	EXPECT_EQ(cmd.payload.thresholds.lost_alert_sec, 5U);

	/* 0x05 & 0x06: History request & ACK */
	uint8_t op_hreq[] = { 0x05, 0x04, 0x05, 0x00, 0x00, 0x00 };
	EXPECT_EQ(dyad_ctrl_parse(op_hreq, sizeof(op_hreq), &cmd), DYAD_RSP_OK);
	EXPECT_EQ(cmd.payload.hist_req.from_record_id, 5UL);
	uint8_t op_hack[] = { 0x06, 0x05, 0x0A, 0x01, 0x00, 0x00 };
	EXPECT_EQ(dyad_ctrl_parse(op_hack, sizeof(op_hack), &cmd), DYAD_RSP_OK);
	EXPECT_EQ(cmd.payload.hist_ack.acked_record_id, 266UL);

	/* 0x07: PPG debug toggle */
	uint8_t op_ppg[] = { 0x07, 0x06, 0x01 };
	EXPECT_EQ(dyad_ctrl_parse(op_ppg, sizeof(op_ppg), &cmd), DYAD_RSP_OK);
	EXPECT_TRUE(cmd.payload.ppg_debug.enable);

	/* 0x10: Screen status */
	uint8_t op_scr[] = { 0x10, 0x09, 77U, 1U };
	EXPECT_EQ(dyad_ctrl_parse(op_scr, sizeof(op_scr), &cmd), DYAD_RSP_OK);
	EXPECT_EQ(cmd.payload.screen_status.screen_batt, 77U);
	EXPECT_EQ(cmd.payload.screen_status.hall_state, 1U);

	/* Edge cases: short, unknown, NULL */
	uint8_t short_buf[] = { 0x01 };
	EXPECT_EQ(dyad_ctrl_parse(short_buf, 1U, &cmd), DYAD_RSP_ERR_LEN);
	EXPECT_EQ(dyad_ctrl_parse(NULL, 4U, &cmd), DYAD_RSP_ERR_LEN);
	uint8_t unk_buf[] = { 0x55, 0x00 };
	EXPECT_EQ(dyad_ctrl_parse(unk_buf, sizeof(unk_buf), &cmd), DYAD_RSP_ERR_UNKNOWN_OP);

	/* Indicate response encoding */
	uint8_t rsp[8];
	EXPECT_EQ(dyad_ctrl_encode_rsp(0x05, 0x04, DYAD_RSP_OK, 0x12345678UL, rsp, sizeof(rsp)), 7U);
	EXPECT_EQ(rsp[0], 0x85U);
	EXPECT_EQ(rsp[1], 0x04U);
	EXPECT_EQ(rsp[2], DYAD_RSP_OK);
	EXPECT_EQ(rsp[3], 0x78U);
	EXPECT_EQ(rsp[6], 0x12U);
}

static void test_history_batch_crc_and_mtu_fit(void)
{
	dyad_history_record_t recs[DYAD_HISTORY_BATCH_MAX];
	for (uint8_t i = 0; i < DYAD_HISTORY_BATCH_MAX; i++) {
		recs[i].unix_ts        = 1735370000UL + ((uint32_t)i * 60UL);
		recs[i].avg_hr         = (uint8_t)(65U + i);
		recs[i].min_hr         = (uint8_t)(60U + i);
		recs[i].max_hr         = (uint8_t)(75U + i);
		recs[i].valid_pct      = 98U;
		recs[i].steps_in_min   = (uint16_t)(10U * i);
		recs[i].rmssd_x10      = 420U;
		recs[i].skin_temp_x100 = 3320;
		recs[i].elev_delta_dm  = (int16_t)((i % 2U == 0U) ? 15 : -10);
	}

	uint8_t pkt[DYAD_HISTORY_BATCH_MAX_PKT];
	size_t pkt_len = 0U;
	EXPECT_EQ(dyad_history_batch_encode(12U, recs, DYAD_HISTORY_BATCH_MAX, true,
					    pkt, sizeof(pkt), &pkt_len), 0);
	/* 4B hdr + 14*16B (224B) + 2B CRC16 = 230B <= 244B ATT payload @ MTU=247 */
	EXPECT_EQ(pkt_len, 230U);
	EXPECT_TRUE(pkt_len <= (247U - 3U));

	uint16_t seq = 0U;
	uint8_t cnt = 0U;
	bool more = false;
	EXPECT_EQ(dyad_history_batch_verify(pkt, pkt_len, &seq, &cnt, &more), 0);
	EXPECT_EQ(seq, 12U);
	EXPECT_EQ(cnt, 14U);
	EXPECT_TRUE(more);

	/* Decode last record and check negative elev_delta_dm preserved */
	dyad_history_record_t dec;
	EXPECT_EQ(dyad_history_record_decode(&pkt[4 + (13 * 16)], &dec), 0);
	EXPECT_EQ(dec.elev_delta_dm, -10);
	EXPECT_EQ(dec.avg_hr, 78U);

	/* Single bit flip must fail CRC16 */
	pkt[40] ^= 0x01U;
	EXPECT_EQ(dyad_history_batch_verify(pkt, pkt_len, &seq, &cnt, &more), -EBADMSG);

	/* Oversized count rejected */
	EXPECT_EQ(dyad_history_batch_encode(0U, recs, 15U, false, pkt, sizeof(pkt), &pkt_len), -EINVAL);
}

static void test_raw_ppg_and_post_wire(void)
{
	dyad_raw_ppg_sample_t samples[DYAD_RAW_PPG_MAX_SAMPLES] = {
		{ 22100U, -12,  45, 998 },
		{ 22180U, -10,  40, 1004 },
		{ 22240U,  -8,  38, 1001 },
		{ 22190U, -15,  42, 995 },
		{ 22110U, -11,  44, 1000 },
	};
	uint8_t buf[DYAD_RAW_PPG_MAX_PKT];
	size_t len = 0U;
	EXPECT_EQ(dyad_raw_ppg_encode(7U, 123456UL, samples, 5U, buf, sizeof(buf), &len), 0);
	EXPECT_EQ(len, 46U);
	EXPECT_EQ(dyad_raw_ppg_encode(7U, 123456UL, samples, 0U, buf, sizeof(buf), &len), -EINVAL);

	dyad_post_wire_t p_in = {
		.pass_mask      = 0x03FBU,
		.warn_mask      = 0x0004U,
		.bmi270_chip_id = 0x24U,
		.baro_chip_id   = 0x00U,
		.em7028_pid     = 0x36U,
		.lfxo_src       = 1U,
		.tmp117_dev_id  = 0x0117U,
		.flash_jedec_id = 0x00856017UL,
		.vbat_mv        = 4050U,
		.skin_temp_x100 = 3340,
		.pressure_pa    = 0,
		.ppg_raw        = 18500U,
		.imu_norm_mg    = 1002U,
		.io_flags       = 0x03U,
		.post_overall   = 2U,
	};
	uint8_t pwire[DYAD_POST_DIAG_FRAME_LEN];
	dyad_post_wire_t p_out;
	EXPECT_EQ(dyad_post_wire_encode(&p_in, pwire), 0);
	EXPECT_EQ(dyad_post_wire_decode(pwire, &p_out), 0);
	EXPECT_EQ(p_out.pass_mask, 0x03FBU);
	EXPECT_EQ(p_out.warn_mask, 0x0004U);
	EXPECT_EQ(p_out.flash_jedec_id, 0x00856017UL);
	EXPECT_EQ(p_out.skin_temp_x100, 3340);
	EXPECT_EQ(p_out.post_overall, 2U);
}

static void test_sig_hrs_codec(void)
{
	uint8_t pkt[DYAD_HRS_MAX_PKT_LEN];

	/* 1. Standard 8-bit HR, contact detected, 2 RR intervals (800ms, 1000ms) */
	uint16_t rr[] = { 800U, 1000U };
	int len = dyad_hrs_encode(75U, true, rr, 2U, pkt, sizeof(pkt));
	EXPECT_EQ(len, 6);
	EXPECT_EQ(pkt[0], (DYAD_HRS_FLAG_CONTACT_DETECTED | DYAD_HRS_FLAG_RR_PRESENT));
	EXPECT_EQ(pkt[1], 75U);
	uint16_t rr0 = (uint16_t)pkt[2] | ((uint16_t)pkt[3] << 8);
	uint16_t rr1 = (uint16_t)pkt[4] | ((uint16_t)pkt[5] << 8);
	EXPECT_EQ(rr0, 819U);  /* round(800 * 1024 / 1000) */
	EXPECT_EQ(rr1, 1024U); /* round(1000 * 1024 / 1000) */

	/* 2. Off-wrist (contact NOT detected), no RR */
	len = dyad_hrs_encode(0U, false, NULL, 0U, pkt, sizeof(pkt));
	EXPECT_EQ(len, 2);
	EXPECT_EQ(pkt[0], DYAD_HRS_FLAG_CONTACT_NOT_DET);
	EXPECT_EQ(pkt[1], 0U);

	/* 3. High HR > 255 uses UINT16 format */
	len = dyad_hrs_encode(260U, true, NULL, 0U, pkt, sizeof(pkt));
	EXPECT_EQ(len, 3);
	EXPECT_EQ(pkt[0], (DYAD_HRS_FLAG_UINT16_FORMAT | DYAD_HRS_FLAG_CONTACT_DETECTED));
	EXPECT_EQ((uint16_t)pkt[1] | ((uint16_t)pkt[2] << 8), 260U);

	/* 4. Error paths */
	EXPECT_EQ(dyad_hrs_encode(70U, true, rr, 2U, pkt, 3U), -ENOBUFS);
	EXPECT_EQ(dyad_hrs_encode(70U, true, NULL, 1U, pkt, sizeof(pkt)), -EINVAL);
}

int main(void)
{
	printf("=== test_proto_and_hrs ===\n");
	RUN_TEST(test_telemetry_wire_offsets_cpl05);
	RUN_TEST(test_telemetry_clamping_and_dnp_sentinels);
	RUN_TEST(test_ctrl_point_all_opcodes_and_errors);
	RUN_TEST(test_history_batch_crc_and_mtu_fit);
	RUN_TEST(test_raw_ppg_and_post_wire);
	RUN_TEST(test_sig_hrs_codec);
	TEST_SUMMARY();
}
