#ifndef ZEPHYR_STUB_SENSOR_H_
#define ZEPHYR_STUB_SENSOR_H_

#include <stdint.h>
#include <zephyr/device.h>

struct sensor_value { int32_t val1; int32_t val2; };
enum sensor_channel { SENSOR_CHAN_ACCEL_XYZ = 0, SENSOR_CHAN_GYRO_XYZ = 1 };
enum sensor_attribute {
	SENSOR_ATTR_FULL_SCALE = 0,
	SENSOR_ATTR_SAMPLING_FREQUENCY = 1,
	SENSOR_ATTR_OVERSAMPLING = 2,
};

static inline double sensor_value_to_double(const struct sensor_value *v) {
	return (double)v->val1 + ((double)v->val2 / 1000000.0);
}
static inline int sensor_attr_set(const struct device *d, enum sensor_channel c,
				  enum sensor_attribute a, const struct sensor_value *v) {
	(void)d; (void)c; (void)a; (void)v; return 0;
}
static inline int sensor_sample_fetch(const struct device *d) { (void)d; return 0; }
static inline int sensor_channel_get(const struct device *d, enum sensor_channel c,
				     struct sensor_value *v) {
	(void)d; (void)c; (void)v; return 0;
}

#endif /* ZEPHYR_STUB_SENSOR_H_ */
