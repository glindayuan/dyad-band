#ifndef ZEPHYR_STUB_I2C_H_
#define ZEPHYR_STUB_I2C_H_

#include <stddef.h>
#include <stdint.h>
#include <zephyr/device.h>

static inline int i2c_write(const struct device *dev, const uint8_t *buf, uint32_t len, uint16_t addr) {
	(void)dev; (void)buf; (void)len; (void)addr; return 0;
}
static inline int i2c_write_read(const struct device *dev, uint16_t addr,
				 const void *wbuf, size_t wlen, void *rbuf, size_t rlen) {
	(void)dev; (void)addr; (void)wbuf; (void)wlen; (void)rbuf; (void)rlen; return 0;
}

#endif /* ZEPHYR_STUB_I2C_H_ */
