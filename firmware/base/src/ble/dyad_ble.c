/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Dual-link BLE peripheral stack (CONFIG_BT_MAX_CONN=2):
 *   - Standard SIG Heart Rate Service (0x180D / 0x2A37 + 0x2A38) with dynamic
 *     Sensor Contact status bits and 1/1024s RR-Intervals (CPL-05).
 *   - Standard SIG Battery Service (0x180F / 0x2A19) via Zephyr BAS.
 *   - Standard SIG Device Information Service (0x180A) via Zephyr DIS.
 *   - Custom Dyad Service (7A42xxxx-8F1C-4B6E-9D2A-31E509C8B401):
 *       0x0001 Live Telemetry (24B Notify + Read)
 *       0x0002 Control Point  (Write + Indicate, per-connection safe)
 *       0x0003 History Stream (Notify, 16B records + CRC16)
 *       0x0004 Raw PPG Stream (Notify, 25Hz PPG + 3-axis accel)
 *       0x0005 Stage 1 POST Summary (28B Read)
 */

#include "dyad_ble.h"
#include "dyad_config.h"
#include "dyad_hrs_codec.h"
#include "dyad_proto.h"

#include <errno.h>
#include <string.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/hci.h>
#include <zephyr/bluetooth/services/bas.h>
#include <zephyr/bluetooth/uuid.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(dyad_ble, LOG_LEVEL_INF);

/* ---- Custom Dyad 128-bit UUIDs: 7A42xxxx-8F1C-4B6E-9D2A-31E509C8B401 ---- */
#define DYAD_BT_UUID_SVC_VAL \
	BT_UUID_128_ENCODE(0x7A420000, 0x8F1C, 0x4B6E, 0x9D2A, 0x31E509C8B401)
#define DYAD_BT_UUID_TELEMETRY_VAL \
	BT_UUID_128_ENCODE(0x7A420001, 0x8F1C, 0x4B6E, 0x9D2A, 0x31E509C8B401)
#define DYAD_BT_UUID_CTRL_PT_VAL \
	BT_UUID_128_ENCODE(0x7A420002, 0x8F1C, 0x4B6E, 0x9D2A, 0x31E509C8B401)
#define DYAD_BT_UUID_HIST_DATA_VAL \
	BT_UUID_128_ENCODE(0x7A420003, 0x8F1C, 0x4B6E, 0x9D2A, 0x31E509C8B401)
#define DYAD_BT_UUID_RAW_PPG_VAL \
	BT_UUID_128_ENCODE(0x7A420004, 0x8F1C, 0x4B6E, 0x9D2A, 0x31E509C8B401)
#define DYAD_BT_UUID_POST_DIAG_VAL \
	BT_UUID_128_ENCODE(0x7A420005, 0x8F1C, 0x4B6E, 0x9D2A, 0x31E509C8B401)

/*
 * Non-const bt_uuid_128 storage matches Zephyr's BT_GATT_PRIMARY_SERVICE
 * (which binds user_data as void *) cleanly without -Wdiscarded-qualifiers.
 */
static struct bt_uuid_128 s_uuid_dyad_svc  = BT_UUID_INIT_128(DYAD_BT_UUID_SVC_VAL);
static struct bt_uuid_128 s_uuid_telemetry = BT_UUID_INIT_128(DYAD_BT_UUID_TELEMETRY_VAL);
static struct bt_uuid_128 s_uuid_ctrl_pt   = BT_UUID_INIT_128(DYAD_BT_UUID_CTRL_PT_VAL);
static struct bt_uuid_128 s_uuid_hist_data = BT_UUID_INIT_128(DYAD_BT_UUID_HIST_DATA_VAL);
static struct bt_uuid_128 s_uuid_raw_ppg   = BT_UUID_INIT_128(DYAD_BT_UUID_RAW_PPG_VAL);
static struct bt_uuid_128 s_uuid_post_diag = BT_UUID_INIT_128(DYAD_BT_UUID_POST_DIAG_VAL);

/*
 * Portable connectable advertising parameter macro across NCS v2.6..v3.x:
 * BT_LE_ADV_CONN_FAST_2 is a real preprocessor #define macro (Zephyr 3.7+/NCS 2.7+),
 * unlike BT_LE_ADV_OPT_CONN which is an enum enumerator (cannot be tested via #ifndef).
 */
#ifdef BT_LE_ADV_CONN_FAST_2
#define DYAD_BLE_ADV_PARAM BT_LE_ADV_CONN_FAST_2
#else
#define DYAD_BLE_ADV_PARAM BT_LE_ADV_CONN
#endif

/* Advertising payload: 20 bytes total (<= 31B limit) */
static const struct bt_data s_adv_data[] = {
	BT_DATA_BYTES(BT_DATA_FLAGS, (BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR)),
	BT_DATA_BYTES(BT_DATA_UUID16_ALL,
		      BT_UUID_16_ENCODE(BT_UUID_HRS_VAL),
		      BT_UUID_16_ENCODE(BT_UUID_BAS_VAL)),
	BT_DATA(BT_DATA_NAME_COMPLETE, CONFIG_BT_DEVICE_NAME,
		sizeof(CONFIG_BT_DEVICE_NAME) - 1U),
};

/* Scan response payload: 18 bytes total (<= 31B limit) */
static const struct bt_data s_scan_rsp[] = {
	BT_DATA_BYTES(BT_DATA_UUID128_ALL, DYAD_BT_UUID_SVC_VAL),
};

typedef struct {
	struct bt_conn                 *conn;
	struct bt_gatt_indicate_params  ind_params;
	uint8_t                         ind_buf[8];
	bool                            ind_in_flight;
	struct bt_gatt_exchange_params  mtu_params;
} dyad_conn_slot_t;

/*
 * Thread-safety rule: s_ble_lock protects s_slots[], s_conn_count, s_adv_enabled,
 * s_adv_active, s_last_telemetry[], and s_post_diag_buf[]. NEVER hold s_ble_lock
 * while invoking application callbacks or Zephyr GATT/HCI calls to avoid lock
 * inversion with s_state_lock.
 */
static K_MUTEX_DEFINE(s_ble_lock);
static dyad_ble_callbacks_t s_cbs;
static dyad_conn_slot_t s_slots[CONFIG_BT_MAX_CONN];
static uint8_t s_conn_count;
static bool s_adv_enabled;
static bool s_adv_active;

static uint8_t s_last_telemetry[DYAD_TELEMETRY_FRAME_LEN];
static uint8_t s_post_diag_buf[DYAD_POST_DIAG_FRAME_LEN];

static const struct bt_gatt_attr *s_attr_hrm_val;
static const struct bt_gatt_attr *s_attr_tel_val;
static const struct bt_gatt_attr *s_attr_ctrl_val;
static const struct bt_gatt_attr *s_attr_hist_val;
static const struct bt_gatt_attr *s_attr_ppg_val;

static size_t snapshot_conns(struct bt_conn *out[CONFIG_BT_MAX_CONN])
{
	size_t n = 0U;

	k_mutex_lock(&s_ble_lock, K_FOREVER);
	for (size_t i = 0U; i < ARRAY_SIZE(s_slots); i++) {
		if (s_slots[i].conn != NULL) {
			out[n++] = bt_conn_ref(s_slots[i].conn);
		}
	}
	k_mutex_unlock(&s_ble_lock);
	return n;
}

static void release_conns(struct bt_conn *conns[CONFIG_BT_MAX_CONN], size_t n)
{
	for (size_t i = 0U; i < n; i++) {
		bt_conn_unref(conns[i]);
	}
}

static bool any_conn_subscribed(const struct bt_gatt_attr *attr, uint16_t ccc_type)
{
	if (attr == NULL) {
		return false;
	}

	struct bt_conn *conns[CONFIG_BT_MAX_CONN];
	size_t n = snapshot_conns(conns);
	bool subscribed = false;

	for (size_t i = 0U; i < n; i++) {
		if (bt_gatt_is_subscribed(conns[i], attr, ccc_type)) {
			subscribed = true;
			break;
		}
	}

	release_conns(conns, n);
	return subscribed;
}

static uint16_t min_payload_mtu_for_attr(const struct bt_gatt_attr *attr, uint16_t ccc_type)
{
	struct bt_conn *conns[CONFIG_BT_MAX_CONN];
	size_t n = snapshot_conns(conns);
	uint16_t min_mtu = 23U;
	bool found = false;

	for (size_t i = 0U; i < n; i++) {
		if ((attr != NULL) && !bt_gatt_is_subscribed(conns[i], attr, ccc_type)) {
			continue;
		}
		uint16_t mtu = bt_gatt_get_mtu(conns[i]);
		if ((!found) || (mtu < min_mtu)) {
			min_mtu = mtu;
			found = true;
		}
	}

	release_conns(conns, n);
	return (min_mtu > 3U) ? (uint16_t)(min_mtu - 3U) : 20U;
}

/* ---- CCC callbacks (logging only; per-connection CCC state queried via Zephyr API) ---- */
static void hrs_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	ARG_UNUSED(attr);
	LOG_INF("HRS 0x2A37 notify CCC=0x%04X", value);
}

static void tel_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	ARG_UNUSED(attr);
	LOG_INF("Dyad 0x0001 Telemetry notify CCC=0x%04X", value);
}

static void ctrl_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	ARG_UNUSED(attr);
	LOG_INF("Dyad 0x0002 Control Point indicate CCC=0x%04X", value);
}

static void hist_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	ARG_UNUSED(attr);
	LOG_INF("Dyad 0x0003 History notify CCC=0x%04X", value);
}

static void ppg_ccc_changed(const struct bt_gatt_attr *attr, uint16_t value)
{
	ARG_UNUSED(attr);
	LOG_INF("Dyad 0x0004 Raw PPG notify CCC=0x%04X", value);
}

/* ---- Read / Write / Indicate callbacks ---- */
static ssize_t read_body_sensor_loc(struct bt_conn *conn, const struct bt_gatt_attr *attr,
				    void *buf, uint16_t len, uint16_t offset)
{
	const uint8_t loc = DYAD_HRS_BODY_LOC_WRIST;
	return bt_gatt_attr_read(conn, attr, buf, len, offset, &loc, sizeof(loc));
}

static ssize_t read_telemetry_cb(struct bt_conn *conn, const struct bt_gatt_attr *attr,
				 void *buf, uint16_t len, uint16_t offset)
{
	uint8_t snap[DYAD_TELEMETRY_FRAME_LEN];

	k_mutex_lock(&s_ble_lock, K_FOREVER);
	memcpy(snap, s_last_telemetry, sizeof(snap));
	k_mutex_unlock(&s_ble_lock);

	return bt_gatt_attr_read(conn, attr, buf, len, offset, snap, sizeof(snap));
}

static ssize_t read_post_diag_cb(struct bt_conn *conn, const struct bt_gatt_attr *attr,
				 void *buf, uint16_t len, uint16_t offset)
{
	uint8_t snap[DYAD_POST_DIAG_FRAME_LEN];

	k_mutex_lock(&s_ble_lock, K_FOREVER);
	memcpy(snap, s_post_diag_buf, sizeof(snap));
	k_mutex_unlock(&s_ble_lock);

	return bt_gatt_attr_read(conn, attr, buf, len, offset, snap, sizeof(snap));
}

static void ctrl_indicate_done(struct bt_conn *conn,
			       struct bt_gatt_indicate_params *params, uint8_t err)
{
	ARG_UNUSED(conn);
	ARG_UNUSED(params);
	if (err != 0U) {
		LOG_WRN("Control Point indicate failed (att_err=0x%02X)", err);
	}
}

static void ctrl_indicate_destroy(struct bt_gatt_indicate_params *params)
{
	k_mutex_lock(&s_ble_lock, K_FOREVER);
	for (size_t i = 0U; i < ARRAY_SIZE(s_slots); i++) {
		if (&s_slots[i].ind_params == params) {
			s_slots[i].ind_in_flight = false;
			break;
		}
	}
	k_mutex_unlock(&s_ble_lock);
}

static ssize_t write_ctrl_pt_cb(struct bt_conn *conn, const struct bt_gatt_attr *attr,
				const void *buf, uint16_t len, uint16_t offset, uint8_t flags)
{
	ARG_UNUSED(attr);
	ARG_UNUSED(flags);

	if (offset != 0U) {
		return BT_GATT_ERR(BT_ATT_ERR_INVALID_OFFSET);
	}

	dyad_ctrl_cmd_t cmd;
	dyad_ctrl_status_t st = dyad_ctrl_parse((const uint8_t *)buf, len, &cmd);
	uint32_t detail = 0U;

	if ((st == DYAD_RSP_OK) && (s_cbs.on_ctrl_cmd != NULL)) {
		st = s_cbs.on_ctrl_cmd(&cmd, &detail);
	}

	uint8_t op  = (len >= 1U) ? ((const uint8_t *)buf)[0] : 0x7FU;
	uint8_t seq = (len >= 2U) ? ((const uint8_t *)buf)[1] : 0U;
	uint8_t local_rsp[8];
	size_t rsp_len = dyad_ctrl_encode_rsp(op, seq, st, detail,
					      local_rsp, sizeof(local_rsp));

	if ((s_attr_ctrl_val != NULL) && (rsp_len > 0U) &&
	    bt_gatt_is_subscribed(conn, s_attr_ctrl_val, BT_GATT_CCC_INDICATE)) {
		struct bt_gatt_indicate_params *ind_p = NULL;
		size_t slot_idx = ARRAY_SIZE(s_slots);

		k_mutex_lock(&s_ble_lock, K_FOREVER);
		for (size_t i = 0U; i < ARRAY_SIZE(s_slots); i++) {
			if ((s_slots[i].conn == conn) && (!s_slots[i].ind_in_flight)) {
				memcpy(s_slots[i].ind_buf, local_rsp, rsp_len);
				memset(&s_slots[i].ind_params, 0, sizeof(s_slots[i].ind_params));
				s_slots[i].ind_params.attr    = s_attr_ctrl_val;
				s_slots[i].ind_params.func    = ctrl_indicate_done;
				s_slots[i].ind_params.destroy = ctrl_indicate_destroy;
				s_slots[i].ind_params.data    = s_slots[i].ind_buf;
				s_slots[i].ind_params.len     = (uint16_t)rsp_len;
				s_slots[i].ind_in_flight      = true;
				ind_p = &s_slots[i].ind_params;
				slot_idx = i;
				break;
			}
		}
		k_mutex_unlock(&s_ble_lock);

		if (ind_p != NULL) {
			int irc = bt_gatt_indicate(conn, ind_p);
			if (irc < 0) {
				k_mutex_lock(&s_ble_lock, K_FOREVER);
				s_slots[slot_idx].ind_in_flight = false;
				k_mutex_unlock(&s_ble_lock);
				LOG_WRN("CtrlPt indicate submit failed (%d)", irc);
			}
		} else {
			LOG_WRN("CtrlPt indicate busy on this peer; skipping ACK for op=0x%02X", op);
		}
	}

	LOG_INF("CtrlPt op=0x%02X seq=%u -> status=%u detail=%u",
		op, seq, (unsigned int)st, (unsigned int)detail);
	return (ssize_t)len;
}

/* ---- Standard Bluetooth SIG Heart Rate Service (0x180D) ---- */
BT_GATT_SERVICE_DEFINE(
	dyad_hrs_svc,
	BT_GATT_PRIMARY_SERVICE(BT_UUID_HRS),
	BT_GATT_CHARACTERISTIC(BT_UUID_HRS_MEASUREMENT,
			       BT_GATT_CHRC_NOTIFY,
			       BT_GATT_PERM_NONE,
			       NULL, NULL, NULL),
	BT_GATT_CCC(hrs_ccc_changed, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE),
	BT_GATT_CHARACTERISTIC(BT_UUID_HRS_BODY_SENSOR,
			       BT_GATT_CHRC_READ,
			       BT_GATT_PERM_READ,
			       read_body_sensor_loc, NULL, NULL),
);

/* ---- Custom Dyad Service (7A420000-8F1C-4B6E-9D2A-31E509C8B401) ---- */
BT_GATT_SERVICE_DEFINE(
	dyad_custom_svc,
	BT_GATT_PRIMARY_SERVICE(&s_uuid_dyad_svc.uuid),

	/* 0x0001: 24B 1Hz Live Telemetry (Notify + Read for nRF Connect) */
	BT_GATT_CHARACTERISTIC(&s_uuid_telemetry.uuid,
			       BT_GATT_CHRC_READ | BT_GATT_CHRC_NOTIFY,
			       BT_GATT_PERM_READ,
			       read_telemetry_cb, NULL, NULL),
	BT_GATT_CCC(tel_ccc_changed, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE),

	/* 0x0002: Control Point (Write + Indicate) */
	BT_GATT_CHARACTERISTIC(&s_uuid_ctrl_pt.uuid,
			       BT_GATT_CHRC_WRITE | BT_GATT_CHRC_INDICATE,
			       BT_GATT_PERM_WRITE,
			       NULL, write_ctrl_pt_cb, NULL),
	BT_GATT_CCC(ctrl_ccc_changed, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE),

	/* 0x0003: History Data Stream (Notify, 16B records + CRC16) */
	BT_GATT_CHARACTERISTIC(&s_uuid_hist_data.uuid,
			       BT_GATT_CHRC_NOTIFY,
			       BT_GATT_PERM_NONE,
			       NULL, NULL, NULL),
	BT_GATT_CCC(hist_ccc_changed, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE),

	/* 0x0004: Raw PPG Debug Stream (Notify, 25Hz PPG + 3-axis accel) */
	BT_GATT_CHARACTERISTIC(&s_uuid_raw_ppg.uuid,
			       BT_GATT_CHRC_NOTIFY,
			       BT_GATT_PERM_NONE,
			       NULL, NULL, NULL),
	BT_GATT_CCC(ppg_ccc_changed, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE),

	/* 0x0005: Stage 1 POST Summary (28B Read) */
	BT_GATT_CHARACTERISTIC(&s_uuid_post_diag.uuid,
			       BT_GATT_CHRC_READ,
			       BT_GATT_PERM_READ,
			       read_post_diag_cb, NULL, NULL),
);

/* ---- Dual-link advertising restart worker ---- */
static void adv_manage_work_fn(struct k_work *work)
{
	k_mutex_lock(&s_ble_lock, K_FOREVER);
	bool want_adv   = s_adv_enabled;
	uint8_t conns   = s_conn_count;
	bool was_active = s_adv_active;
	k_mutex_unlock(&s_ble_lock);

	if ((!want_adv) || (conns >= CONFIG_BT_MAX_CONN)) {
		if (was_active) {
			(void)bt_le_adv_stop();
			k_mutex_lock(&s_ble_lock, K_FOREVER);
			s_adv_active = false;
			k_mutex_unlock(&s_ble_lock);
		}
		if (conns >= CONFIG_BT_MAX_CONN) {
			LOG_INF("BLE dual-link full (%u/%u); advertising paused",
				conns, CONFIG_BT_MAX_CONN);
		}
		return;
	}

	/* Ensure advertising is running whenever active connections < CONFIG_BT_MAX_CONN */
	(void)bt_le_adv_stop();

	int err = bt_le_adv_start(DYAD_BLE_ADV_PARAM, s_adv_data, ARRAY_SIZE(s_adv_data),
				  s_scan_rsp, ARRAY_SIZE(s_scan_rsp));
	if (err == 0) {
		k_mutex_lock(&s_ble_lock, K_FOREVER);
		s_adv_active = true;
		k_mutex_unlock(&s_ble_lock);
		LOG_INF("BLE advertising active (conns=%u/%u, name=%s)",
			conns, CONFIG_BT_MAX_CONN, CONFIG_BT_DEVICE_NAME);
	} else {
		k_mutex_lock(&s_ble_lock, K_FOREVER);
		s_adv_active = false;
		k_mutex_unlock(&s_ble_lock);
		LOG_ERR("BLE adv start failed (%d), retrying in 1s", err);
		(void)k_work_reschedule(k_work_delayable_from_work(work), K_SECONDS(1));
	}
}

static K_WORK_DELAYABLE_DEFINE(s_adv_work, adv_manage_work_fn);

/* ---- ATT MTU auto-exchange callback ---- */
static void mtu_exchange_cb(struct bt_conn *conn, uint8_t err,
			    struct bt_gatt_exchange_params *params)
{
	ARG_UNUSED(params);
	if (err == 0U) {
		LOG_INF("BLE ATT MTU negotiated: %u B (payload %u B)",
			bt_gatt_get_mtu(conn),
			(bt_gatt_get_mtu(conn) > 3U) ? (bt_gatt_get_mtu(conn) - 3U) : 20U);
	} else {
		LOG_WRN("BLE ATT MTU exchange failed (att_err=0x%02X, current=%u)",
			err, bt_gatt_get_mtu(conn));
	}
}

/* ---- Connection lifecycle callbacks ---- */
static void ble_connected(struct bt_conn *conn, uint8_t err)
{
	if (err != 0U) {
		LOG_WRN("BLE connection failed (err=0x%02X)", err);
		(void)k_work_reschedule(&s_adv_work, K_MSEC(50));
		return;
	}

	struct bt_gatt_exchange_params *mtu_p = NULL;
	uint8_t active = 0U;

	k_mutex_lock(&s_ble_lock, K_FOREVER);
	s_adv_active = false; /* Controller stops advertising automatically on connect */
	for (size_t i = 0U; i < ARRAY_SIZE(s_slots); i++) {
		if (s_slots[i].conn == NULL) {
			s_slots[i].conn          = bt_conn_ref(conn);
			s_slots[i].ind_in_flight = false;
			s_slots[i].mtu_params.func = mtu_exchange_cb;
			mtu_p = &s_slots[i].mtu_params;
			s_conn_count++;
			break;
		}
	}
	active = s_conn_count;
	k_mutex_unlock(&s_ble_lock);

	LOG_INF("BLE peer connected (active=%u/%u, initial MTU=%u)",
		active, CONFIG_BT_MAX_CONN, bt_gatt_get_mtu(conn));

	/*
	 * Proactively request ATT MTU 247 so 24-byte 0x0001 Live Telemetry works
	 * out-of-the-box on Android/iOS nRF Connect without manual MTU requests.
	 */
	if (mtu_p != NULL) {
		int mrc = bt_gatt_exchange_mtu(conn, mtu_p);
		if (mrc < 0) {
			LOG_DBG("bt_gatt_exchange_mtu returned %d (peer may initiate)", mrc);
		}
	}

	if (s_cbs.on_conn_count_changed != NULL) {
		s_cbs.on_conn_count_changed(active);
	}

	/*
	 * CPL-05 anti-pitfall: immediately re-advertise while active connections
	 * remain below CONFIG_BT_MAX_CONN (2) so phone App & screen can coexist.
	 */
	if (active < CONFIG_BT_MAX_CONN) {
		(void)k_work_reschedule(&s_adv_work, K_MSEC(100));
	}
}

static void ble_disconnected(struct bt_conn *conn, uint8_t reason)
{
	struct bt_conn *to_unref = NULL;
	uint8_t active = 0U;

	k_mutex_lock(&s_ble_lock, K_FOREVER);
	for (size_t i = 0U; i < ARRAY_SIZE(s_slots); i++) {
		if (s_slots[i].conn == conn) {
			to_unref = s_slots[i].conn;
			s_slots[i].conn          = NULL;
			s_slots[i].ind_in_flight = false;
			if (s_conn_count > 0U) {
				s_conn_count--;
			}
			break;
		}
	}
	active = s_conn_count;
	k_mutex_unlock(&s_ble_lock);

	if (to_unref != NULL) {
		bt_conn_unref(to_unref);
	}

	LOG_INF("BLE peer disconnected (reason=0x%02X, active=%u/%u)",
		reason, active, CONFIG_BT_MAX_CONN);

	if (s_cbs.on_conn_count_changed != NULL) {
		s_cbs.on_conn_count_changed(active);
	}

	(void)k_work_reschedule(&s_adv_work, K_MSEC(100));
}

BT_CONN_CB_DEFINE(s_dyad_conn_cbs) = {
	.connected    = ble_connected,
	.disconnected = ble_disconnected,
};

int dyad_ble_init(const dyad_ble_callbacks_t *cbs)
{
	if (cbs != NULL) {
		s_cbs = *cbs;
	}

	/* Resolve characteristic value attribute pointers by UUID (no hardcoded indices) */
	s_attr_hrm_val  = bt_gatt_find_by_uuid(dyad_hrs_svc.attrs, dyad_hrs_svc.attr_count,
					       BT_UUID_HRS_MEASUREMENT);
	s_attr_tel_val  = bt_gatt_find_by_uuid(dyad_custom_svc.attrs, dyad_custom_svc.attr_count,
					       &s_uuid_telemetry.uuid);
	s_attr_ctrl_val = bt_gatt_find_by_uuid(dyad_custom_svc.attrs, dyad_custom_svc.attr_count,
					       &s_uuid_ctrl_pt.uuid);
	s_attr_hist_val = bt_gatt_find_by_uuid(dyad_custom_svc.attrs, dyad_custom_svc.attr_count,
					       &s_uuid_hist_data.uuid);
	s_attr_ppg_val  = bt_gatt_find_by_uuid(dyad_custom_svc.attrs, dyad_custom_svc.attr_count,
					       &s_uuid_raw_ppg.uuid);

	int err = bt_enable(NULL);
	if (err < 0) {
		LOG_ERR("bt_enable failed (%d)", err);
		return err;
	}

	k_mutex_lock(&s_ble_lock, K_FOREVER);
	s_adv_enabled = true;
	k_mutex_unlock(&s_ble_lock);

	(void)k_work_reschedule(&s_adv_work, K_NO_WAIT);
	LOG_INF("BLE stack initialized (MAX_CONN=%u, MTU=%u)",
		CONFIG_BT_MAX_CONN, CONFIG_BT_L2CAP_TX_MTU);
	return 0;
}

int dyad_ble_set_advertising(bool enable)
{
	k_mutex_lock(&s_ble_lock, K_FOREVER);
	s_adv_enabled = enable;
	bool was_active = s_adv_active;
	if (!enable) {
		s_adv_active = false;
	}
	k_mutex_unlock(&s_ble_lock);

	if (!enable) {
		(void)k_work_cancel_delayable(&s_adv_work);
		if (was_active) {
			(void)bt_le_adv_stop();
		}
	} else {
		(void)k_work_reschedule(&s_adv_work, K_NO_WAIT);
	}
	return 0;
}

int dyad_ble_disconnect_all(void)
{
	struct bt_conn *conns[CONFIG_BT_MAX_CONN];
	size_t n = snapshot_conns(conns);
	int last_rc = 0;

	for (size_t i = 0U; i < n; i++) {
		int rc = bt_conn_disconnect(conns[i], BT_HCI_ERR_REMOTE_USER_TERM_CONN);
		if (rc < 0) {
			last_rc = rc;
		}
	}

	release_conns(conns, n);
	return last_rc;
}

uint8_t dyad_ble_conn_count(void)
{
	k_mutex_lock(&s_ble_lock, K_FOREVER);
	uint8_t cnt = s_conn_count;
	k_mutex_unlock(&s_ble_lock);
	return cnt;
}

int dyad_ble_notify_telemetry(const dyad_telemetry_t *tel)
{
	if (tel == NULL) {
		return -EINVAL;
	}

	uint8_t wire[DYAD_TELEMETRY_FRAME_LEN];
	int rc = dyad_telemetry_encode(tel, wire);
	if (rc < 0) {
		return rc;
	}

	k_mutex_lock(&s_ble_lock, K_FOREVER);
	memcpy(s_last_telemetry, wire, sizeof(wire));
	k_mutex_unlock(&s_ble_lock);

	if ((dyad_ble_conn_count() == 0U) ||
	    !any_conn_subscribed(s_attr_tel_val, BT_GATT_CCC_NOTIFY)) {
		return 0;
	}
	rc = bt_gatt_notify(NULL, s_attr_tel_val, wire, sizeof(wire));
	return (rc == -ENOTCONN) ? 0 : rc;
}

int dyad_ble_notify_hrs(uint16_t hr_bpm, bool sensor_contact,
			const uint16_t *rr_ms_list, uint8_t rr_count)
{
	if ((dyad_ble_conn_count() == 0U) ||
	    !any_conn_subscribed(s_attr_hrm_val, BT_GATT_CCC_NOTIFY)) {
		return 0;
	}
	uint8_t pkt[DYAD_HRS_MAX_PKT_LEN];
	int len = dyad_hrs_encode(hr_bpm, sensor_contact, rr_ms_list, rr_count,
				  pkt, sizeof(pkt));
	if (len <= 0) {
		return len;
	}
	int rc = bt_gatt_notify(NULL, s_attr_hrm_val, pkt, (uint16_t)len);
	return (rc == -ENOTCONN) ? 0 : rc;
}

int dyad_ble_update_battery(uint8_t battery_pct)
{
	if (battery_pct > 100U) {
		battery_pct = 100U;
	}
	return bt_bas_set_battery_level(battery_pct);
}

int dyad_ble_notify_history_batch(const uint8_t *pkt, size_t len)
{
	if ((pkt == NULL) || (len == 0U)) {
		return -EINVAL;
	}
	if ((dyad_ble_conn_count() == 0U) ||
	    !any_conn_subscribed(s_attr_hist_val, BT_GATT_CCC_NOTIFY)) {
		return -ENOTCONN;
	}
	return bt_gatt_notify(NULL, s_attr_hist_val, pkt, (uint16_t)len);
}

int dyad_ble_notify_raw_ppg(const uint8_t *pkt, size_t len)
{
	if ((pkt == NULL) || (len == 0U)) {
		return -EINVAL;
	}
	if ((dyad_ble_conn_count() == 0U) ||
	    !any_conn_subscribed(s_attr_ppg_val, BT_GATT_CCC_NOTIFY)) {
		return 0;
	}
	int rc = bt_gatt_notify(NULL, s_attr_ppg_val, pkt, (uint16_t)len);
	return (rc == -ENOTCONN) ? 0 : rc;
}

void dyad_ble_set_post_diag(const dyad_post_wire_t *post_wire)
{
	if (post_wire == NULL) {
		return;
	}
	uint8_t wire[DYAD_POST_DIAG_FRAME_LEN];
	if (dyad_post_wire_encode(post_wire, wire) == 0) {
		k_mutex_lock(&s_ble_lock, K_FOREVER);
		memcpy(s_post_diag_buf, wire, sizeof(wire));
		k_mutex_unlock(&s_ble_lock);
	}
}

bool dyad_ble_raw_ppg_subscribed(void)
{
	return (dyad_ble_conn_count() > 0U) &&
	       any_conn_subscribed(s_attr_ppg_val, BT_GATT_CCC_NOTIFY);
}

bool dyad_ble_history_subscribed(void)
{
	return (dyad_ble_conn_count() > 0U) &&
	       any_conn_subscribed(s_attr_hist_val, BT_GATT_CCC_NOTIFY);
}

uint16_t dyad_ble_min_payload_mtu(void)
{
	return min_payload_mtu_for_attr(NULL, 0U);
}

uint16_t dyad_ble_history_payload_mtu(void)
{
	return min_payload_mtu_for_attr(s_attr_hist_val, BT_GATT_CCC_NOTIFY);
}

uint16_t dyad_ble_raw_ppg_payload_mtu(void)
{
	return min_payload_mtu_for_attr(s_attr_ppg_val, BT_GATT_CCC_NOTIFY);
}
