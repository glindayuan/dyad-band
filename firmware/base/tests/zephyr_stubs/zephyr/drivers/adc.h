#ifndef ZEPHYR_STUB_ADC_H_
#define ZEPHYR_STUB_ADC_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <zephyr/device.h>

struct adc_dt_spec { const struct device *dev; uint8_t channel_id; };
struct adc_sequence { void *buffer; size_t buffer_size; };

#define ADC_DT_SPEC_GET(node) { &g_stub_dev, 2 }

static inline bool adc_is_ready_dt(const struct adc_dt_spec *s) { return s && s->dev; }
static inline int adc_channel_setup_dt(const struct adc_dt_spec *s) { (void)s; return 0; }
static inline int adc_sequence_init_dt(const struct adc_dt_spec *s, struct adc_sequence *q) {
	(void)s; (void)q; return 0;
}
static inline int adc_read_dt(const struct adc_dt_spec *s, const struct adc_sequence *q) {
	(void)s; (void)q; return 0;
}
static inline int adc_raw_to_millivolts_dt(const struct adc_dt_spec *s, int32_t *val) {
	(void)s; (void)val; return 0;
}

#endif /* ZEPHYR_STUB_ADC_H_ */
