#ifndef ZEPHYR_STUB_PWM_H_
#define ZEPHYR_STUB_PWM_H_

#include <stdbool.h>
#include <stdint.h>
#include <zephyr/device.h>

struct pwm_dt_spec { const struct device *dev; uint32_t channel; uint32_t period; uint8_t flags; };

#define PWM_DT_SPEC_GET(node) { &g_stub_dev, 0, 5000000U, 0 }

static inline bool pwm_is_ready_dt(const struct pwm_dt_spec *s) { return s && s->dev; }
static inline int pwm_set_dt(const struct pwm_dt_spec *s, uint32_t period, uint32_t pulse) {
	(void)s; (void)period; (void)pulse; return 0;
}

#endif /* ZEPHYR_STUB_PWM_H_ */
