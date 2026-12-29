/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * External 8MB SPI NOR Flash driver on SPIM2 (P0.13 SCK, P0.15 MOSI,
 * P0.20 MISO, P0.24 CS#). Auto-detects both W25Q64JV (0xEF4017) and
 * P25Q64SH (0x856017) and backs the 4MB circular 16B minute history ring.
 */

#include "dyad_config.h"
#include "dyad_sensors.h"
#include "flash_ring.h"

#include <errno.h>
#include <string.h>
#include <zephyr/device.h>
#include <zephyr/drivers/spi.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>
#include <zephyr/pm/device.h>

LOG_MODULE_REGISTER(drv_spi_flash, LOG_LEVEL_INF);

static const struct spi_dt_spec s_flash_spi = SPI_DT_SPEC_GET(
	DT_NODELABEL(ext_flash),
	SPI_WORD_SET(8) | SPI_TRANSFER_MSB,
	0);

static K_MUTEX_DEFINE(s_ring_lock);
static K_MUTEX_DEFINE(s_flash_lock);
static flash_ring_t s_ring;
static bool s_sleeping;
static bool s_bus_suspended;

static int spi_tx_only(const uint8_t *tx, size_t len)
{
	const struct spi_buf tx_buf = { .buf = (void *)tx, .len = len };
	const struct spi_buf_set tx_set = { .buffers = &tx_buf, .count = 1 };
	return spi_write_dt(&s_flash_spi, &tx_set);
}

static int flash_wake_locked(void)
{
	if (s_bus_suspended) {
		(void)pm_device_action_run(s_flash_spi.bus, PM_DEVICE_ACTION_RESUME);
		s_bus_suspended = false;
	}
	if (!s_sleeping) {
		return 0;
	}
	uint8_t cmd = SPI_NOR_CMD_RDPD;
	int rc = spi_tx_only(&cmd, 1);
	if (rc == 0) {
		/* tRES1 max: 3 us (W25Q64JV), 30 us (P25Q64SH) */
		k_busy_wait(40);
		s_sleeping = false;
	}
	return rc;
}

static int flash_wait_ready_locked(uint32_t timeout_ms)
{
	uint8_t cmd[2] = { SPI_NOR_CMD_RDSR1, 0x00U };
	uint8_t rx[2] = { 0U, 0U };
	const struct spi_buf tx_buf = { .buf = cmd, .len = sizeof(cmd) };
	const struct spi_buf rx_buf = { .buf = rx, .len = sizeof(rx) };
	const struct spi_buf_set tx_set = { .buffers = &tx_buf, .count = 1 };
	const struct spi_buf_set rx_set = { .buffers = &rx_buf, .count = 1 };

	int64_t deadline = k_uptime_get() + (int64_t)timeout_ms;
	while (k_uptime_get() <= deadline) {
		int rc = spi_transceive_dt(&s_flash_spi, &tx_set, &rx_set);
		if (rc < 0) {
			return rc;
		}
		if ((rx[1] & SPI_NOR_SR_WIP) == 0U) {
			return 0;
		}
		k_msleep(1);
	}
	return -ETIMEDOUT;
}

static int flash_wren_locked(void)
{
	uint8_t cmd = SPI_NOR_CMD_WREN;
	return spi_tx_only(&cmd, 1);
}

static int ops_read_jedec(void *ctx, uint32_t *jedec_id_out)
{
	ARG_UNUSED(ctx);
	uint8_t tx[4] = { SPI_NOR_CMD_RDID, 0U, 0U, 0U };
	uint8_t rx[4] = { 0U, 0U, 0U, 0U };
	const struct spi_buf tx_buf = { .buf = tx, .len = sizeof(tx) };
	const struct spi_buf rx_buf = { .buf = rx, .len = sizeof(rx) };
	const struct spi_buf_set tx_set = { .buffers = &tx_buf, .count = 1 };
	const struct spi_buf_set rx_set = { .buffers = &rx_buf, .count = 1 };

	k_mutex_lock(&s_flash_lock, K_FOREVER);
	(void)flash_wake_locked();
	int rc = spi_transceive_dt(&s_flash_spi, &tx_set, &rx_set);
	k_mutex_unlock(&s_flash_lock);

	if (rc < 0) {
		return rc;
	}
	*jedec_id_out = ((uint32_t)rx[1] << 16) | ((uint32_t)rx[2] << 8) | (uint32_t)rx[3];
	return 0;
}

static int ops_read(void *ctx, uint32_t addr, uint8_t *buf, size_t len)
{
	ARG_UNUSED(ctx);
	uint8_t hdr[4] = {
		SPI_NOR_CMD_READ,
		(uint8_t)((addr >> 16) & 0xFFU),
		(uint8_t)((addr >> 8) & 0xFFU),
		(uint8_t)(addr & 0xFFU),
	};
	const struct spi_buf tx_bufs[1] = {
		{ .buf = hdr, .len = sizeof(hdr) },
	};
	const struct spi_buf rx_bufs[2] = {
		{ .buf = NULL, .len = sizeof(hdr) },
		{ .buf = buf,  .len = len },
	};
	const struct spi_buf_set tx_set = { .buffers = tx_bufs, .count = 1 };
	const struct spi_buf_set rx_set = { .buffers = rx_bufs, .count = 2 };

	k_mutex_lock(&s_flash_lock, K_FOREVER);
	int rc = flash_wake_locked();
	if (rc == 0) {
		rc = spi_transceive_dt(&s_flash_spi, &tx_set, &rx_set);
	}
	k_mutex_unlock(&s_flash_lock);
	return rc;
}

static int ops_write(void *ctx, uint32_t addr, const uint8_t *buf, size_t len)
{
	ARG_UNUSED(ctx);
	k_mutex_lock(&s_flash_lock, K_FOREVER);
	int rc = flash_wake_locked();
	if (rc < 0) {
		k_mutex_unlock(&s_flash_lock);
		return rc;
	}

	size_t off = 0U;
	while (off < len) {
		uint32_t cur_addr = addr + (uint32_t)off;
		size_t page_rem = DYAD_FLASH_PAGE_BYTES - (cur_addr % DYAD_FLASH_PAGE_BYTES);
		size_t chunk = ((len - off) < page_rem) ? (len - off) : page_rem;

		rc = flash_wren_locked();
		if (rc < 0) {
			break;
		}

		uint8_t hdr[4] = {
			SPI_NOR_CMD_PAGE_PROG,
			(uint8_t)((cur_addr >> 16) & 0xFFU),
			(uint8_t)((cur_addr >> 8) & 0xFFU),
			(uint8_t)(cur_addr & 0xFFU),
		};
		const struct spi_buf tx_bufs[2] = {
			{ .buf = hdr, .len = sizeof(hdr) },
			{ .buf = (void *)(buf + off), .len = chunk },
		};
		const struct spi_buf_set tx_set = { .buffers = tx_bufs, .count = 2 };

		rc = spi_write_dt(&s_flash_spi, &tx_set);
		if (rc < 0) {
			break;
		}

		rc = flash_wait_ready_locked(50U);
		if (rc < 0) {
			break;
		}
		off += chunk;
	}

	k_mutex_unlock(&s_flash_lock);
	return rc;
}

static int ops_erase_sector(void *ctx, uint32_t sector_addr)
{
	ARG_UNUSED(ctx);
	uint8_t cmd[4] = {
		SPI_NOR_CMD_SECTOR_ERASE,
		(uint8_t)((sector_addr >> 16) & 0xFFU),
		(uint8_t)((sector_addr >> 8) & 0xFFU),
		(uint8_t)(sector_addr & 0xFFU),
	};

	k_mutex_lock(&s_flash_lock, K_FOREVER);
	int rc = flash_wake_locked();
	if (rc == 0) {
		rc = flash_wren_locked();
	}
	if (rc == 0) {
		rc = spi_tx_only(cmd, sizeof(cmd));
	}
	if (rc == 0) {
		rc = flash_wait_ready_locked(500U);
	}
	k_mutex_unlock(&s_flash_lock);
	return rc;
}

int drv_spi_flash_init(void)
{
	if (!spi_is_ready_dt(&s_flash_spi)) {
		LOG_ERR("SPI2 external Flash bus not ready");
		return -ENODEV;
	}

	/* Ensure chip is awake if MCU reset while Flash was in Deep Power-Down */
	s_sleeping = true;

	const flash_ring_ops_t ops = {
		.user_ctx     = NULL,
		.read_jedec   = ops_read_jedec,
		.read         = ops_read,
		.write        = ops_write,
		.erase_sector = ops_erase_sector,
	};

	int rc = flash_ring_init(&s_ring, &ops,
				 DYAD_FLASH_HIST_BASE_ADDR,
				 DYAD_FLASH_HIST_SECTOR_COUNT,
				 DYAD_FLASH_POST_SCRATCH_ADDR);
	if (rc < 0) {
		LOG_ERR("SPI Flash init failed (%d, JEDEC=0x%06X)",
			rc, (unsigned int)s_ring.jedec_id);
		return rc;
	}

	LOG_INF("SPI Flash ready: %s (JEDEC=0x%06X, history next_id=%u)",
		flash_model_name(s_ring.chip_model),
		(unsigned int)s_ring.jedec_id,
		(unsigned int)s_ring.next_record_id);
	return 0;
}

bool drv_spi_flash_is_ready(void)
{
	return s_ring.ready;
}

int drv_spi_flash_self_test(void)
{
	k_mutex_lock(&s_ring_lock, K_FOREVER);
	int rc = flash_ring_self_test(&s_ring);
	k_mutex_unlock(&s_ring_lock);
	(void)drv_spi_flash_sleep();
	return rc;
}

flash_ring_t *drv_spi_flash_ring(void)
{
	return &s_ring;
}

int drv_spi_flash_append(const dyad_history_record_t *rec, uint32_t *assigned_id_out)
{
	k_mutex_lock(&s_ring_lock, K_FOREVER);
	int rc = flash_ring_append(&s_ring, rec, assigned_id_out);
	k_mutex_unlock(&s_ring_lock);
	return rc;
}

int drv_spi_flash_read_from(uint32_t from_record_id, dyad_history_record_t *out_recs,
			    uint8_t max_count, bool *has_more_out, uint32_t *next_id_out)
{
	k_mutex_lock(&s_ring_lock, K_FOREVER);
	int rc = flash_ring_read_from(&s_ring, from_record_id, out_recs, max_count,
				      has_more_out, next_id_out);
	k_mutex_unlock(&s_ring_lock);
	return rc;
}

int drv_spi_flash_ack(uint32_t acked_record_id)
{
	k_mutex_lock(&s_ring_lock, K_FOREVER);
	int rc = flash_ring_ack(&s_ring, acked_record_id);
	k_mutex_unlock(&s_ring_lock);
	return rc;
}

uint32_t drv_spi_flash_count_unread(void)
{
	k_mutex_lock(&s_ring_lock, K_FOREVER);
	uint32_t cnt = flash_ring_count_unread(&s_ring);
	k_mutex_unlock(&s_ring_lock);
	return cnt;
}

uint32_t drv_spi_flash_oldest_id(void)
{
	k_mutex_lock(&s_ring_lock, K_FOREVER);
	uint32_t oid = s_ring.ready ? s_ring.oldest_record_id : 0U;
	k_mutex_unlock(&s_ring_lock);
	return oid;
}

int drv_spi_flash_sleep(void)
{
	if (!s_ring.ready) {
		return 0;
	}
	k_mutex_lock(&s_flash_lock, K_FOREVER);
	int rc = 0;
	if (!s_sleeping) {
		uint8_t cmd = SPI_NOR_CMD_DPD;
		rc = spi_tx_only(&cmd, 1);
		if (rc == 0) {
			k_busy_wait(5); /* tDP max 3 us */
			s_sleeping = true;
		}
	}
	if (s_sleeping && (!s_bus_suspended)) {
		(void)pm_device_action_run(s_flash_spi.bus, PM_DEVICE_ACTION_SUSPEND);
		s_bus_suspended = true;
	}
	k_mutex_unlock(&s_flash_lock);
	return rc;
}
