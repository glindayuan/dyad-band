#ifndef ZEPHYR_STUB_BT_CONN_H_
#define ZEPHYR_STUB_BT_CONN_H_

#include <stdint.h>

struct bt_conn { int dummy; };
struct bt_conn_cb {
	void (*connected)(struct bt_conn *conn, uint8_t err);
	void (*disconnected)(struct bt_conn *conn, uint8_t reason);
};

#define BT_CONN_CB_DEFINE(name) static const struct bt_conn_cb name __attribute__((unused))

static inline struct bt_conn *bt_conn_ref(struct bt_conn *c) { return c; }
static inline void bt_conn_unref(struct bt_conn *c) { (void)c; }
static inline int bt_conn_disconnect(struct bt_conn *c, uint8_t reason) { (void)c; (void)reason; return 0; }

#endif /* ZEPHYR_STUB_BT_CONN_H_ */
