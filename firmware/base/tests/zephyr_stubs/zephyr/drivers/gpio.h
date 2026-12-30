#ifndef ZEPHYR_STUB_GPIO_H_
#define ZEPHYR_STUB_GPIO_H_

#include <stdbool.h>
#include <stdint.h>
#include <zephyr/device.h>

typedef uint32_t gpio_flags_t;
typedef uint8_t gpio_pin_t;

#define GPIO_DISCONNECTED       0U
#define GPIO_INPUT              (1U << 0)
#define GPIO_OUTPUT_ACTIVE      (1U << 1)
#define GPIO_OUTPUT_INACTIVE    (1U << 2)
#define GPIO_INT_EDGE_BOTH      (1U << 3)
#define GPIO_INT_EDGE_TO_ACTIVE (1U << 4)
#define GPIO_PULL_UP            (1U << 5)
#define GPIO_PULL_DOWN          (1U << 6)

struct gpio_dt_spec {
	const struct device *port;
	gpio_pin_t pin;
	uint16_t dt_flags;
};

struct gpio_callback;
typedef void (*gpio_callback_handler_t)(const struct device *port,
					struct gpio_callback *cb, uint32_t pins);
struct gpio_callback {
	gpio_callback_handler_t handler;
	uint32_t pin_mask;
};

#define GPIO_DT_SPEC_GET(node, prop) { &g_stub_dev, 0, 0 }
#define DT_GPIO_FLAGS(node, prop)    0U

static inline bool gpio_is_ready_dt(const struct gpio_dt_spec *s) { return s && s->port; }
static inline int gpio_pin_configure(const struct device *port, gpio_pin_t pin, gpio_flags_t f) {
	(void)port; (void)pin; (void)f; return 0;
}
static inline int gpio_pin_configure_dt(const struct gpio_dt_spec *s, gpio_flags_t f) {
	(void)s; (void)f; return 0;
}
static inline int gpio_pin_interrupt_configure_dt(const struct gpio_dt_spec *s, gpio_flags_t f) {
	(void)s; (void)f; return 0;
}
static inline int gpio_pin_get_dt(const struct gpio_dt_spec *s) { (void)s; return 0; }
static inline int gpio_pin_set_dt(const struct gpio_dt_spec *s, int v) { (void)s; (void)v; return 0; }
static inline void gpio_init_callback(struct gpio_callback *cb, gpio_callback_handler_t h, uint32_t m) {
	cb->handler = h; cb->pin_mask = m;
}
static inline int gpio_add_callback(const struct device *p, struct gpio_callback *cb) {
	(void)p; (void)cb; return 0;
}

#endif /* ZEPHYR_STUB_GPIO_H_ */
