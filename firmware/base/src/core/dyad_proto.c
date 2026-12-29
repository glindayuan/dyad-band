/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "dyad_proto.h"

#include <errno.h>
#include <string.h>

static void put_le16(uint8_t *dst, uint16_t v)
{
	dst[0] = (uint8_t)(v & 0xFFU);
	dst[1] = (uint8_t)((v >> 8) & 0xFFU);
}

static void put_le32(uint8_t *dst, uint32_t v)
{
	dst[0] = (uint8_t)(v & 0xFFU);
	dst[1] = (uint8_t)((v >> 8) & 0xFFU);
	dst[2] = (uint8_t)((v >> 16) & 0xFFU);
	dst[3] = (uint8_t)((v >> 24) & 0xFFU);
}

static uint16_t get_le16(const uint8_t *src)
{
	return (uint16_t)src[0] | ((uint16_t)src[1] << 8);
}

static uint32_t get_le32(const uint8_t *src)
{
	return (uint32_t)src[0] |
	       ((uint32_t)src[1] << 8) |
	       ((uint32_t)src[2] << 16) |
	       ((uint32_t)src[3] << 24);
}

uint16_t dyad_crc16_ccitt(const uint8_t *data, size_t len)
{
	uint16_t crc = 0xFFFFU;

	if (data == NULL) {
		return crc;
	}

	for (size_t i = 0; i < len; i++) {
		crc ^= (uint16_t)data[i] << 8;
		for (int bit = 0; bit < 8; bit++) {
			if ((crc & 0x8000U) != 0U) {
				crc = (uint16_t)((crc << 1) ^ 0x1021U);
			} else {
				crc = (uint16_t)(crc << 1);
			}
		}
	}
	return crc;
}

int dyad_telemetry_encode(const dyad_telemetry_t *in, uint8_t out[DYAD_TELEMETRY_FRAME_LEN])
{
	if ((in == NULL) || (out == NULL)) {
		return -EINVAL;
	}

	uint8_t ver_flags = (uint8_t)((in->proto_ver & 0x0FU) << DYAD_FLAG_PROTO_VER_SHIFT);
	if (in->worn) {
		ver_flags |= DYAD_FLAG_WORN;
	}
	if (in->hall_docked) {
		ver_flags |= DYAD_FLAG_HALL_DOCKED;
	}
	if (in->charging) {
		ver_flags |= DYAD_FLAG_CHARGING;
	}
	if (in->workout_active) {
		ver_flags |= DYAD_FLAG_WORKOUT_ACTIVE;
	}

	out[0] = ver_flags;
	out[1] = in->hr_bpm;
	out[2] = (in->hr_conf > 100U) ? 100U : in->hr_conf;
	out[3] = (in->base_batt > 100U) ? 100U : in->base_batt;
	put_le16(&out[4], in->hrv_rmssd);
	put_le32(&out[6], in->steps_today);
	put_le32(&out[10], in->workout_sec);
	put_le32(&out[14], in->unix_ts);
	out[18] = (in->hr_zone > 5U) ? 5U : in->hr_zone;
	out[19] = in->alert_code;
	put_le16(&out[20], (uint16_t)in->skin_temp_x100);
	put_le16(&out[22], in->elev_gain_dm);

	return 0;
}

int dyad_telemetry_decode(const uint8_t in[DYAD_TELEMETRY_FRAME_LEN], dyad_telemetry_t *out)
{
	if ((in == NULL) || (out == NULL)) {
		return -EINVAL;
	}

	memset(out, 0, sizeof(*out));
	out->proto_ver      = (uint8_t)((in[0] & DYAD_FLAG_PROTO_VER_MASK) >> DYAD_FLAG_PROTO_VER_SHIFT);
	out->worn           = (in[0] & DYAD_FLAG_WORN) != 0U;
	out->hall_docked    = (in[0] & DYAD_FLAG_HALL_DOCKED) != 0U;
	out->charging       = (in[0] & DYAD_FLAG_CHARGING) != 0U;
	out->workout_active = (in[0] & DYAD_FLAG_WORKOUT_ACTIVE) != 0U;
	out->hr_bpm         = in[1];
	out->hr_conf        = in[2];
	out->base_batt      = in[3];
	out->hrv_rmssd      = get_le16(&in[4]);
	out->steps_today    = get_le32(&in[6]);
	out->workout_sec    = get_le32(&in[10]);
	out->unix_ts        = get_le32(&in[14]);
	out->hr_zone        = in[18];
	out->alert_code     = in[19];
	out->skin_temp_x100 = (int16_t)get_le16(&in[20]);
	out->elev_gain_dm   = get_le16(&in[22]);

	return 0;
}

dyad_ctrl_status_t dyad_ctrl_parse(const uint8_t *data, size_t len, dyad_ctrl_cmd_t *out)
{
	if ((data == NULL) || (out == NULL) || (len < 2U)) {
		return DYAD_RSP_ERR_LEN;
	}

	memset(out, 0, sizeof(*out));
	out->opcode = data[0];
	out->seq    = data[1];

	const uint8_t *p = &data[2];
	size_t plen = len - 2U;

	switch (out->opcode) {
	case DYAD_OP_SYNC_TIME:
		if (plen != 6U) {
			return DYAD_RSP_ERR_LEN;
		}
		out->payload.sync_time.unix_ts = get_le32(&p[0]);
		out->payload.sync_time.tz_offset_min = (int16_t)get_le16(&p[4]);
		if ((out->payload.sync_time.tz_offset_min < -720) ||
		    (out->payload.sync_time.tz_offset_min > 840)) {
			return DYAD_RSP_ERR_ARG;
		}
		return DYAD_RSP_OK;

	case DYAD_OP_WORKOUT_CTRL:
		if (plen != 1U) {
			return DYAD_RSP_ERR_LEN;
		}
		if (p[0] > DYAD_WORKOUT_PAUSE_RESUME) {
			return DYAD_RSP_ERR_ARG;
		}
		out->payload.workout.action = p[0];
		return DYAD_RSP_OK;

	case DYAD_OP_VIBRATE:
		if (plen != 1U) {
			return DYAD_RSP_ERR_LEN;
		}
		if ((p[0] < 1U) || (p[0] > 3U)) {
			return DYAD_RSP_ERR_ARG;
		}
		out->payload.vibrate.pattern = p[0];
		return DYAD_RSP_OK;

	case DYAD_OP_SET_THRESHOLDS:
		if (plen != 3U) {
			return DYAD_RSP_ERR_LEN;
		}
		if ((p[0] != 0U) && ((p[0] < 80U) || (p[0] > 230U))) {
			return DYAD_RSP_ERR_ARG;
		}
		if ((p[1] != 0U) && ((p[1] < 40U) || (p[1] > 200U))) {
			return DYAD_RSP_ERR_ARG;
		}
		out->payload.thresholds.max_hr_bpm      = p[0];
		out->payload.thresholds.recovery_hr_bpm = p[1];
		out->payload.thresholds.lost_alert_sec  = p[2];
		return DYAD_RSP_OK;

	case DYAD_OP_HIST_SYNC_REQ:
		if (plen != 4U) {
			return DYAD_RSP_ERR_LEN;
		}
		out->payload.hist_req.from_record_id = get_le32(&p[0]);
		return DYAD_RSP_OK;

	case DYAD_OP_HIST_SYNC_ACK:
		if (plen != 4U) {
			return DYAD_RSP_ERR_LEN;
		}
		out->payload.hist_ack.acked_record_id = get_le32(&p[0]);
		return DYAD_RSP_OK;

	case DYAD_OP_PPG_DEBUG_CTRL:
		if (plen != 1U) {
			return DYAD_RSP_ERR_LEN;
		}
		if (p[0] > 1U) {
			return DYAD_RSP_ERR_ARG;
		}
		out->payload.ppg_debug.enable = (p[0] == 1U);
		return DYAD_RSP_OK;

	case DYAD_OP_SCREEN_STATUS:
		if (plen != 2U) {
			return DYAD_RSP_ERR_LEN;
		}
		if ((p[0] > 100U) || (p[1] > 1U)) {
			return DYAD_RSP_ERR_ARG;
		}
		out->payload.screen_status.screen_batt = p[0];
		out->payload.screen_status.hall_state  = p[1];
		return DYAD_RSP_OK;

	case DYAD_OP_BENCH_DIAG:
		if ((plen != 1U) && (plen != 3U)) {
			return DYAD_RSP_ERR_LEN;
		}
		out->payload.bench.action = p[0];
		out->payload.bench.param  = (plen == 3U) ? get_le16(&p[1]) : 0U;
		if ((p[0] < DYAD_BENCH_RERUN_POST) || (p[0] > DYAD_BENCH_RESET_DAILY)) {
			return DYAD_RSP_ERR_ARG;
		}
		return DYAD_RSP_OK;

	default:
		return DYAD_RSP_ERR_UNKNOWN_OP;
	}
}

size_t dyad_ctrl_encode_rsp(uint8_t opcode, uint8_t seq, dyad_ctrl_status_t status,
			    uint32_t detail, uint8_t *out, size_t out_max)
{
	if ((out == NULL) || (out_max < 7U)) {
		return 0U;
	}
	out[0] = (uint8_t)(opcode | 0x80U);
	out[1] = seq;
	out[2] = (uint8_t)status;
	put_le32(&out[3], detail);
	return 7U;
}

int dyad_history_record_encode(const dyad_history_record_t *rec,
			       uint8_t out[DYAD_HISTORY_RECORD_LEN])
{
	if ((rec == NULL) || (out == NULL)) {
		return -EINVAL;
	}

	put_le32(&out[0], rec->unix_ts);
	out[4] = rec->avg_hr;
	out[5] = rec->min_hr;
	out[6] = rec->max_hr;
	out[7] = (rec->valid_pct > 100U) ? 100U : rec->valid_pct;
	put_le16(&out[8], rec->steps_in_min);
	put_le16(&out[10], rec->rmssd_x10);
	put_le16(&out[12], (uint16_t)rec->skin_temp_x100);
	put_le16(&out[14], (uint16_t)rec->elev_delta_dm);

	return 0;
}

int dyad_history_record_decode(const uint8_t in[DYAD_HISTORY_RECORD_LEN],
			       dyad_history_record_t *rec)
{
	if ((in == NULL) || (rec == NULL)) {
		return -EINVAL;
	}

	rec->unix_ts        = get_le32(&in[0]);
	rec->avg_hr         = in[4];
	rec->min_hr         = in[5];
	rec->max_hr         = in[6];
	rec->valid_pct      = in[7];
	rec->steps_in_min   = get_le16(&in[8]);
	rec->rmssd_x10      = get_le16(&in[10]);
	rec->skin_temp_x100 = (int16_t)get_le16(&in[12]);
	rec->elev_delta_dm  = (int16_t)get_le16(&in[14]);

	return 0;
}

int dyad_history_batch_encode(uint16_t batch_seq, const dyad_history_record_t *recs,
			      uint8_t count, bool has_more,
			      uint8_t *out, size_t out_max, size_t *out_len)
{
	if ((out == NULL) || (out_len == NULL) || (count > DYAD_HISTORY_BATCH_MAX)) {
		return -EINVAL;
	}
	if ((count > 0U) && (recs == NULL)) {
		return -EINVAL;
	}

	size_t body_len = DYAD_HISTORY_BATCH_HDR + ((size_t)count * DYAD_HISTORY_RECORD_LEN);
	size_t total_len = body_len + DYAD_HISTORY_BATCH_CRC;
	if (out_max < total_len) {
		return -ENOBUFS;
	}

	put_le16(&out[0], batch_seq);
	out[2] = count;
	out[3] = has_more ? 0x01U : 0x02U; /* bit0=more, bit1=last */

	for (uint8_t i = 0; i < count; i++) {
		dyad_history_record_encode(&recs[i],
					   &out[DYAD_HISTORY_BATCH_HDR +
						((size_t)i * DYAD_HISTORY_RECORD_LEN)]);
	}

	uint16_t crc = dyad_crc16_ccitt(out, body_len);
	put_le16(&out[body_len], crc);
	*out_len = total_len;
	return 0;
}

int dyad_history_batch_verify(const uint8_t *pkt, size_t pkt_len,
			      uint16_t *batch_seq, uint8_t *count, bool *has_more)
{
	if ((pkt == NULL) || (pkt_len < (DYAD_HISTORY_BATCH_HDR + DYAD_HISTORY_BATCH_CRC))) {
		return -EINVAL;
	}

	uint8_t cnt = pkt[2];
	if (cnt > DYAD_HISTORY_BATCH_MAX) {
		return -EBADMSG;
	}

	size_t expected = DYAD_HISTORY_BATCH_HDR +
			  ((size_t)cnt * DYAD_HISTORY_RECORD_LEN) +
			  DYAD_HISTORY_BATCH_CRC;
	if (pkt_len != expected) {
		return -EBADMSG;
	}

	uint16_t calc_crc = dyad_crc16_ccitt(pkt, pkt_len - DYAD_HISTORY_BATCH_CRC);
	uint16_t wire_crc = get_le16(&pkt[pkt_len - DYAD_HISTORY_BATCH_CRC]);
	if (calc_crc != wire_crc) {
		return -EBADMSG;
	}

	if (batch_seq != NULL) {
		*batch_seq = get_le16(&pkt[0]);
	}
	if (count != NULL) {
		*count = cnt;
	}
	if (has_more != NULL) {
		*has_more = (pkt[3] & 0x01U) != 0U;
	}
	return 0;
}

int dyad_raw_ppg_encode(uint16_t seq, uint32_t base_uptime_ms,
			const dyad_raw_ppg_sample_t *samples, uint8_t count,
			uint8_t *out, size_t out_max, size_t *out_len)
{
	if ((samples == NULL) || (out == NULL) || (out_len == NULL) ||
	    (count == 0U) || (count > DYAD_RAW_PPG_MAX_SAMPLES)) {
		return -EINVAL;
	}

	size_t total = DYAD_RAW_PPG_HDR_LEN + ((size_t)count * DYAD_RAW_PPG_SAMPLE_LEN);
	if (out_max < total) {
		return -ENOBUFS;
	}

	put_le16(&out[0], seq);
	put_le32(&out[2], base_uptime_ms);

	for (uint8_t i = 0; i < count; i++) {
		size_t off = DYAD_RAW_PPG_HDR_LEN + ((size_t)i * DYAD_RAW_PPG_SAMPLE_LEN);
		put_le16(&out[off + 0U], samples[i].ppg_raw);
		put_le16(&out[off + 2U], (uint16_t)samples[i].acc_x_mg);
		put_le16(&out[off + 4U], (uint16_t)samples[i].acc_y_mg);
		put_le16(&out[off + 6U], (uint16_t)samples[i].acc_z_mg);
	}

	*out_len = total;
	return 0;
}

int dyad_post_wire_encode(const dyad_post_wire_t *in, uint8_t out[DYAD_POST_DIAG_FRAME_LEN])
{
	if ((in == NULL) || (out == NULL)) {
		return -EINVAL;
	}

	put_le16(&out[0], in->pass_mask);
	put_le16(&out[2], in->warn_mask);
	out[4] = in->bmi270_chip_id;
	out[5] = in->baro_chip_id;
	out[6] = in->em7028_pid;
	out[7] = in->lfxo_src;
	put_le16(&out[8], in->tmp117_dev_id);
	put_le32(&out[10], in->flash_jedec_id);
	put_le16(&out[14], in->vbat_mv);
	put_le16(&out[16], (uint16_t)in->skin_temp_x100);
	put_le32(&out[18], (uint32_t)in->pressure_pa);
	put_le16(&out[22], in->ppg_raw);
	put_le16(&out[24], in->imu_norm_mg);
	out[26] = in->io_flags;
	out[27] = in->post_overall;

	return 0;
}

int dyad_post_wire_decode(const uint8_t in[DYAD_POST_DIAG_FRAME_LEN], dyad_post_wire_t *out)
{
	if ((in == NULL) || (out == NULL)) {
		return -EINVAL;
	}

	out->pass_mask      = get_le16(&in[0]);
	out->warn_mask      = get_le16(&in[2]);
	out->bmi270_chip_id = in[4];
	out->baro_chip_id   = in[5];
	out->em7028_pid     = in[6];
	out->lfxo_src       = in[7];
	out->tmp117_dev_id  = get_le16(&in[8]);
	out->flash_jedec_id = get_le32(&in[10]);
	out->vbat_mv        = get_le16(&in[14]);
	out->skin_temp_x100 = (int16_t)get_le16(&in[16]);
	out->pressure_pa    = (int32_t)get_le32(&in[18]);
	out->ppg_raw        = get_le16(&in[22]);
	out->imu_norm_mg    = get_le16(&in[24]);
	out->io_flags       = in[26];
	out->post_overall   = in[27];

	return 0;
}
