#ifndef ZEPHYR_STUB_BT_GATT_H_
#define ZEPHYR_STUB_BT_GATT_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/uuid.h>

#define BT_GATT_CHRC_READ     0x02U
#define BT_GATT_CHRC_WRITE    0x08U
#define BT_GATT_CHRC_NOTIFY   0x10U
#define BT_GATT_CHRC_INDICATE 0x20U

#define BT_GATT_PERM_NONE     0x00U
#define BT_GATT_PERM_READ     0x01U
#define BT_GATT_PERM_WRITE    0x02U

#define BT_GATT_CCC_NOTIFY    0x0001U
#define BT_GATT_CCC_INDICATE  0x0002U

#define BT_ATT_ERR_INVALID_OFFSET 0x07U
#define BT_GATT_ERR(e) (-(int)(e))

struct bt_gatt_attr {
	const struct bt_uuid *uuid;
	ssize_t (*read)(struct bt_conn *, const struct bt_gatt_attr *, void *, uint16_t, uint16_t);
	ssize_t (*write)(struct bt_conn *, const struct bt_gatt_attr *, const void *, uint16_t, uint16_t, uint8_t);
	void (*ccc_cb)(const struct bt_gatt_attr *, uint16_t);
};

struct bt_gatt_service_static {
	const struct bt_gatt_attr *attrs;
	size_t attr_count;
};

struct bt_gatt_indicate_params {
	const struct bt_gatt_attr *attr;
	void (*func)(struct bt_conn *conn, struct bt_gatt_indicate_params *params, uint8_t err);
	void (*destroy)(struct bt_gatt_indicate_params *params);
	const void *data;
	uint16_t len;
};

struct bt_gatt_exchange_params {
	void (*func)(struct bt_conn *conn, uint8_t err, struct bt_gatt_exchange_params *params);
};

#define BT_GATT_PRIMARY_SERVICE(_u) { .uuid = (const struct bt_uuid *)(_u) }
#define BT_GATT_CHARACTERISTIC(_u, _p, _perm, _r, _w, _ud) \
	{ .uuid = (const struct bt_uuid *)(_u), .read = (_r), .write = (_w) }
#define BT_GATT_CCC(_cb, _perm) { .ccc_cb = (_cb) }

#define BT_GATT_SERVICE_DEFINE(_name, ...) \
	static const struct bt_gatt_attr _name##_attrs[] = { __VA_ARGS__ }; \
	static const struct bt_gatt_service_static _name = { \
		.attrs = _name##_attrs, \
		.attr_count = sizeof(_name##_attrs) / sizeof(_name##_attrs[0]), \
	}

static inline ssize_t bt_gatt_attr_read(struct bt_conn *c, const struct bt_gatt_attr *a,
					void *buf, uint16_t blen, uint16_t off,
					const void *val, uint16_t vlen) {
	(void)c; (void)a; (void)buf; (void)blen; (void)off; (void)val; (void)vlen; return 0;
}
static inline const struct bt_gatt_attr *bt_gatt_find_by_uuid(const struct bt_gatt_attr *a,
							      uint16_t cnt,
							      const struct bt_uuid *u) {
	(void)cnt; (void)u; return a;
}
static inline bool bt_gatt_is_subscribed(struct bt_conn *c, const struct bt_gatt_attr *a, uint16_t t) {
	(void)c; (void)a; (void)t; return true;
}
static inline int bt_gatt_notify(struct bt_conn *c, const struct bt_gatt_attr *a,
				 const void *d, uint16_t l) {
	(void)c; (void)a; (void)d; (void)l; return 0;
}
static inline int bt_gatt_indicate(struct bt_conn *c, struct bt_gatt_indicate_params *p) {
	(void)c; (void)p; return 0;
}
static inline uint16_t bt_gatt_get_mtu(struct bt_conn *c) { (void)c; return 247U; }
static inline int bt_gatt_exchange_mtu(struct bt_conn *c, struct bt_gatt_exchange_params *p) {
	(void)c; (void)p; return 0;
}

#endif /* ZEPHYR_STUB_BT_GATT_H_ */
