#ifndef ZEPHYR_STUB_BT_UUID_H_
#define ZEPHYR_STUB_BT_UUID_H_

#include <stdint.h>

struct bt_uuid { uint8_t type; };
struct bt_uuid_16 { struct bt_uuid uuid; uint16_t val; };
struct bt_uuid_128 { struct bt_uuid uuid; uint8_t val[16]; };

#define BT_UUID_16_ENCODE(w16) (uint8_t)((w16) & 0xFFU), (uint8_t)(((w16) >> 8) & 0xFFU)
#define BT_UUID_128_ENCODE(w32, w1, w2, w3, w48) \
	(uint8_t)((w48) & 0xFFULL), (uint8_t)(((w48) >> 8) & 0xFFULL), \
	(uint8_t)(((w48) >> 16) & 0xFFULL), (uint8_t)(((w48) >> 24) & 0xFFULL), \
	(uint8_t)(((w48) >> 32) & 0xFFULL), (uint8_t)(((w48) >> 40) & 0xFFULL), \
	(uint8_t)((w3) & 0xFFU), (uint8_t)(((w3) >> 8) & 0xFFU), \
	(uint8_t)((w2) & 0xFFU), (uint8_t)(((w2) >> 8) & 0xFFU), \
	(uint8_t)((w1) & 0xFFU), (uint8_t)(((w1) >> 8) & 0xFFU), \
	(uint8_t)((w32) & 0xFFU), (uint8_t)(((w32) >> 8) & 0xFFU), \
	(uint8_t)(((w32) >> 16) & 0xFFU), (uint8_t)(((w32) >> 24) & 0xFFU)

#define BT_UUID_INIT_128(...) { .uuid = { 2 }, .val = { __VA_ARGS__ } }

#define BT_UUID_HRS_VAL 0x180DU
#define BT_UUID_BAS_VAL 0x180FU

static const struct bt_uuid g_uuid_hrs = { 1 };
static const struct bt_uuid g_uuid_hrm = { 1 };
static const struct bt_uuid g_uuid_bsl = { 1 };
#define BT_UUID_HRS             (&g_uuid_hrs)
#define BT_UUID_HRS_MEASUREMENT (&g_uuid_hrm)
#define BT_UUID_HRS_BODY_SENSOR (&g_uuid_bsl)

#endif /* ZEPHYR_STUB_BT_UUID_H_ */
