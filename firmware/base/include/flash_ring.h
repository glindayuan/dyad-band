/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Portable SPI NOR Flash abstraction (W25Q64JV / P25Q64SH) + 4MB circular
 * 16-byte minute-level history ring buffer + POST scratch-sector self-test.
 */

#ifndef FLASH_RING_H_
#define FLASH_RING_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "dyad_proto.h"

/* Standard JEDEC SPI NOR opcodes (common to Winbond W25Q64JV and Puya P25Q64SH) */
#define SPI_NOR_CMD_WREN          0x06U
#define SPI_NOR_CMD_RDSR1         0x05U
#define SPI_NOR_CMD_READ          0x03U
#define SPI_NOR_CMD_PAGE_PROG     0x02U
#define SPI_NOR_CMD_SECTOR_ERASE  0x20U /* 4KB erase */
#define SPI_NOR_CMD_RDID          0x9FU
#define SPI_NOR_CMD_DPD           0xB9U /* Deep Power-Down (~1 uA) */
#define SPI_NOR_CMD_RDPD          0xABU /* Release Deep Power-Down */
#define SPI_NOR_SR_WIP            0x01U /* Write-In-Progress bit */

/*
 * On-flash record slot layout (32 bytes per slot -> 128 slots per 4KB sector,
 * aligned cleanly to 256-byte SPI NOR page boundaries; 1023 sectors = 130,944
 * minute records = ~90.9 days full redundancy with per-slot magic + record_id + CRC16).
 */
#define FLASH_RING_SLOT_BYTES         32U
#define FLASH_RING_SLOTS_PER_SECTOR   (4096U / FLASH_RING_SLOT_BYTES) /* 128 */
#define FLASH_RING_SLOT_MAGIC         0x4459U /* "DY" */

typedef enum {
	FLASH_CHIP_UNKNOWN  = 0,
	FLASH_CHIP_W25Q64JV = 1,
	FLASH_CHIP_P25Q64SH = 2,
} flash_chip_model_t;

/* Low-level hardware ops (implemented by drv_spi_flash.c on Zephyr and RAM sim in tests) */
typedef struct {
	void *user_ctx;
	int (*read_jedec)(void *ctx, uint32_t *jedec_id_out);
	int (*read)(void *ctx, uint32_t addr, uint8_t *buf, size_t len);
	int (*write)(void *ctx, uint32_t addr, const uint8_t *buf, size_t len);
	int (*erase_sector)(void *ctx, uint32_t sector_addr);
} flash_ring_ops_t;

typedef struct {
	flash_ring_ops_t   ops;
	uint32_t           base_addr;
	uint32_t           sector_count;
	uint32_t           scratch_addr;
	uint32_t           total_slots;
	uint32_t           next_record_id;  /* Next monotonic record ID to assign (starts at 1) */
	uint32_t           oldest_record_id;/* Oldest readable record ID in ring (0 if empty) */
	uint32_t           acked_record_id; /* Highest record ID ACKed by App */
	uint32_t           write_slot_idx;  /* 0 .. total_slots-1 */
	flash_chip_model_t chip_model;
	uint32_t           jedec_id;
	bool               ready;
} flash_ring_t;

flash_chip_model_t flash_identify_jedec(uint32_t jedec_id);
const char *flash_model_name(flash_chip_model_t model);

/**
 * Initialize ring metadata by checking JEDEC ID and scanning sector heads
 * to recover the latest monotonic record_id across power cycles.
 */
int flash_ring_init(flash_ring_t *ring, const flash_ring_ops_t *ops,
		    uint32_t base_addr, uint32_t sector_count, uint32_t scratch_addr);

/**
 * Safe Stage 1 POST self-test on dedicated scratch_addr (4KB erase -> 256B
 * pattern write -> readback verify -> clean erase). Does not touch history.
 */
int flash_ring_self_test(flash_ring_t *ring);

/**
 * Append one 16-byte CPL-05 history record. Automatically erases next 4KB
 * sector when crossing a sector boundary (circular wrap-around).
 * Optionally returns assigned monotonic record_id.
 */
int flash_ring_append(flash_ring_t *ring, const dyad_history_record_t *rec,
		      uint32_t *assigned_id_out);

/**
 * Read up to max_count sequential history records starting from from_record_id.
 * Returns number of records read (0..max_count), or negative errno.
 * Sets *has_more_out = true if additional valid records remain after this batch.
 * Sets *next_id_out (if non-NULL) to the next record_id cursor to request
 * (last_returned_id + 1, preventing duplicates or infinite loops across gaps/wraps).
 */
int flash_ring_read_from(const flash_ring_t *ring, uint32_t from_record_id,
			 dyad_history_record_t *out_recs, uint8_t max_count,
			 bool *has_more_out, uint32_t *next_id_out);

/**
 * Record App ACK watermark (from BLE Control Point 0x0002 Opcode 0x06).
 */
int flash_ring_ack(flash_ring_t *ring, uint32_t acked_record_id);

uint32_t flash_ring_count_unread(const flash_ring_t *ring);

#endif /* FLASH_RING_H_ */
