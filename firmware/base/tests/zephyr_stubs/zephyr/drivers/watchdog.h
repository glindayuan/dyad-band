#ifndef ZEPHYR_STUB_WDT_H_
#define ZEPHYR_STUB_WDT_H_

#include <stdint.h>
#include <zephyr/device.h>

#define WDT_FLAG_RESET_SOC          1U
#define WDT_OPT_PAUSE_HALTED_BY_DBG 1U

struct wdt_window { uint32_t min; uint32_t max; };
struct wdt_timeout_cfg {
	struct wdt_window window;
	void (*callback)(const struct device *dev, int channel_id);
	uint8_t flags;
};

static inline int wdt_install_timeout(const struct device *d, const struct wdt_timeout_cfg *c) {
	(void)d; (void)c; return 0;
}
static inline int wdt_setup(const struct device *d, uint8_t opt) { (void)d; (void)opt; return 0; }
static inline int wdt_feed(const struct device *d, int ch) { (void)d; (void)ch; return 0; }

#endif /* ZEPHYR_STUB_WDT_H_ */
