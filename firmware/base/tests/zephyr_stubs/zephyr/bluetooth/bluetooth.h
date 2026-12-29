#ifndef ZEPHYR_STUB_BT_BLUETOOTH_H_
#define ZEPHYR_STUB_BT_BLUETOOTH_H_

#include <stddef.h>
#include <stdint.h>

#define BT_DATA_FLAGS         0x01U
#define BT_DATA_UUID16_ALL    0x03U
#define BT_DATA_UUID128_ALL   0x07U
#define BT_DATA_NAME_COMPLETE 0x09U

#define BT_LE_AD_GENERAL      0x02U
#define BT_LE_AD_NO_BREDR     0x04U

struct bt_data { uint8_t type; uint8_t data_len; const uint8_t *data; };
#define BT_DATA(_type, _data, _len) { .type = (_type), .data_len = (_len), .data = (const uint8_t *)(_data) }
#define BT_DATA_BYTES(_type, _bytes...) BT_DATA(_type, ((uint8_t[]){ _bytes }), sizeof((uint8_t[]){ _bytes }))

struct bt_le_adv_param { uint32_t options; uint16_t interval_min; uint16_t interval_max; const void *peer; };
#define BT_LE_ADV_OPT_CONN         (1U << 0)
#define BT_GAP_ADV_FAST_INT_MIN_2  0x00A0U
#define BT_GAP_ADV_FAST_INT_MAX_2  0x00F0U
#define BT_LE_ADV_PARAM_INIT(_opt, _min, _max, _peer) \
	{ .options = (_opt), .interval_min = (_min), .interval_max = (_max), .peer = (_peer) }
#define BT_LE_ADV_PARAM(_opt, _min, _max, _peer) \
	((const struct bt_le_adv_param[]){ BT_LE_ADV_PARAM_INIT(_opt, _min, _max, _peer) })
#define BT_LE_ADV_CONN_FAST_2 \
	BT_LE_ADV_PARAM(BT_LE_ADV_OPT_CONN, BT_GAP_ADV_FAST_INT_MIN_2, BT_GAP_ADV_FAST_INT_MAX_2, NULL)
#define BT_LE_ADV_CONN BT_LE_ADV_CONN_FAST_2

static inline int bt_enable(void (*cb)(int err)) { (void)cb; return 0; }
static inline int bt_le_adv_start(const struct bt_le_adv_param *p,
				  const struct bt_data *ad, size_t ad_len,
				  const struct bt_data *sd, size_t sd_len) {
	(void)p; (void)ad; (void)ad_len; (void)sd; (void)sd_len; return 0;
}
static inline int bt_le_adv_stop(void) { return 0; }

#endif /* ZEPHYR_STUB_BT_BLUETOOTH_H_ */
