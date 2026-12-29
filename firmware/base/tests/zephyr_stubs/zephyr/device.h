#ifndef ZEPHYR_STUB_DEVICE_H_
#define ZEPHYR_STUB_DEVICE_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

struct device { const char *name; };
static const struct device g_stub_dev = { "stub" };

#define DT_NODELABEL(lbl) lbl
#define DT_ALIAS(al) al
#define DT_PATH(p) p
#define DEVICE_DT_GET(node) (&g_stub_dev)

static inline bool device_is_ready(const struct device *dev) { return dev != NULL; }

#endif /* ZEPHYR_STUB_DEVICE_H_ */
