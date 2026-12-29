#ifndef ZEPHYR_STUB_SPI_H_
#define ZEPHYR_STUB_SPI_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <zephyr/device.h>

#define SPI_WORD_SET(n) ((n) << 4)
#define SPI_TRANSFER_MSB 0U

struct spi_buf { void *buf; size_t len; };
struct spi_buf_set { const struct spi_buf *buffers; size_t count; };
struct spi_dt_spec { const struct device *bus; uint32_t config; };

#define SPI_DT_SPEC_GET(node, op, delay) { &g_stub_dev, (op) + (delay) }

static inline bool spi_is_ready_dt(const struct spi_dt_spec *s) { return s && s->bus; }
static inline int spi_write_dt(const struct spi_dt_spec *s, const struct spi_buf_set *tx) {
	(void)s; (void)tx; return 0;
}
static inline int spi_transceive_dt(const struct spi_dt_spec *s,
				    const struct spi_buf_set *tx, const struct spi_buf_set *rx) {
	(void)s; (void)tx; (void)rx; return 0;
}

#endif /* ZEPHYR_STUB_SPI_H_ */
