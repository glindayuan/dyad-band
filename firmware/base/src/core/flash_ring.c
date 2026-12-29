/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#include "flash_ring.h"
#include "dyad_config.h"

#include <errno.h>
#include <string.h>

static void put_le16(uint8_t *dst, uint16_t v)
{
	dst[0] = (uint8_t)(v & 0xFFU);
	dst[1] = (uint8_t)((v >> 8) & 0xFFU);
}

static void put_le32(uint8_t *dst, uint32_t v)
{
	dst[0] = (uint8_t)(v & 0xFFU);
	dst[1] = (uint8_t)((v >> 8) & 0xFFU);
	dst[2] = (uint8_t)((v >> 16) & 0xFFU);
	dst[3] = (uint8_t)((v >> 24) & 0xFFU);
}

static uint16_t get_le16(const uint8_t *src)
{
	return (uint16_t)src[0] | ((uint16_t)src[1] << 8);
}

static uint32_t get_le32(const uint8_t *src)
{
	return (uint32_t)src[0] |
	       ((uint32_t)src[1] << 8) |
	       ((uint32_t)src[2] << 16) |
	       ((uint32_t)src[3] << 24);
}

flash_chip_model_t flash_identify_jedec(uint32_t jedec_id)
{
	uint32_t id24 = jedec_id & 0x00FFFFFFUL;
	if (id24 == DYAD_FLASH_JEDEC_W25Q64JV) {
		return FLASH_CHIP_W25Q64JV;
	}
	if (id24 == DYAD_FLASH_JEDEC_P25Q64SH) {
		return FLASH_CHIP_P25Q64SH;
	}
	return FLASH_CHIP_UNKNOWN;
}

const char *flash_model_name(flash_chip_model_t model)
{
	switch (model) {
	case FLASH_CHIP_W25Q64JV:
		return "W25Q64JV (Winbond 8MB)";
	case FLASH_CHIP_P25Q64SH:
		return "P25Q64SH (Puya 8MB)";
	default:
		return "UNKNOWN";
	}
}

static void encode_slot(uint32_t record_id, const dyad_history_record_t *rec,
			uint8_t slot[FLASH_RING_SLOT_BYTES])
{
	memset(slot, 0xFF, FLASH_RING_SLOT_BYTES);
	put_le16(&slot[0], FLASH_RING_SLOT_MAGIC);
	put_le16(&slot[2], 0x0001U);
	put_le32(&slot[4], record_id);
	dyad_history_record_encode(rec, &slot[8]);
	uint16_t crc = dyad_crc16_ccitt(slot, 24U);
	put_le16(&slot[24], crc);
}

static bool decode_slot(const uint8_t slot[FLASH_RING_SLOT_BYTES],
			uint32_t *record_id_out, dyad_history_record_t *rec_out)
{
	if (get_le16(&slot[0]) != FLASH_RING_SLOT_MAGIC) {
		return false;
	}
	if (get_le16(&slot[2]) != 0x0001U) {
		return false;
	}
	uint16_t calc_crc = dyad_crc16_ccitt(slot, 24U);
	uint16_t wire_crc = get_le16(&slot[24]);
	if (calc_crc != wire_crc) {
		return false;
	}
	uint32_t rid = get_le32(&slot[4]);
	if (rid == 0U) {
		return false;
	}
	if (record_id_out != NULL) {
		*record_id_out = rid;
	}
	if (rec_out != NULL) {
		dyad_history_record_decode(&slot[8], rec_out);
	}
	return true;
}

static bool slot_is_erased(const uint8_t slot[FLASH_RING_SLOT_BYTES])
{
	for (size_t i = 0U; i < FLASH_RING_SLOT_BYTES; i++) {
		if (slot[i] != 0xFFU) {
			return false;
		}
	}
	return true;
}

static uint32_t slot_to_addr(const flash_ring_t *ring, uint32_t slot_idx)
{
	return ring->base_addr + ((slot_idx % ring->total_slots) * FLASH_RING_SLOT_BYTES);
}

int flash_ring_init(flash_ring_t *ring, const flash_ring_ops_t *ops,
		    uint32_t base_addr, uint32_t sector_count, uint32_t scratch_addr)
{
	if ((ring == NULL) || (ops == NULL) || (ops->read_jedec == NULL) ||
	    (ops->read == NULL) || (ops->write == NULL) || (ops->erase_sector == NULL) ||
	    (sector_count < 2U)) {
		return -EINVAL;
	}

	memset(ring, 0, sizeof(*ring));
	ring->ops          = *ops;
	ring->base_addr    = base_addr;
	ring->sector_count = sector_count;
	ring->scratch_addr = scratch_addr;
	ring->total_slots  = sector_count * FLASH_RING_SLOTS_PER_SECTOR;

	uint32_t jedec = 0U;
	int rc = ring->ops.read_jedec(ring->ops.user_ctx, &jedec);
	if (rc < 0) {
		return rc;
	}

	ring->jedec_id   = jedec & 0x00FFFFFFUL;
	ring->chip_model = flash_identify_jedec(ring->jedec_id);
	if (ring->chip_model == FLASH_CHIP_UNKNOWN) {
		return -ENODEV;
	}

	/*
	 * Fast power-loss recovery:
	 * Step 1: Read slot 0 of every sector to find sector with lowest & highest record_id.
	 */
	uint32_t min_id = UINT32_MAX;
	uint32_t max_head_id = 0U;
	uint32_t max_head_sector = 0U;
	bool found_any = false;
	uint8_t slot[FLASH_RING_SLOT_BYTES];

	for (uint32_t s = 0U; s < sector_count; s++) {
		uint32_t sector_base_slot = s * FLASH_RING_SLOTS_PER_SECTOR;
		uint32_t addr = base_addr + (s * DYAD_FLASH_SECTOR_BYTES);
		rc = ring->ops.read(ring->ops.user_ctx, addr, slot, sizeof(slot));
		if (rc < 0) {
			return rc;
		}
		uint32_t rid = 0U;
		bool got_rid = decode_slot(slot, &rid, NULL);
		if ((!got_rid) && (!slot_is_erased(slot))) {
			/*
			 * Slot 0 is non-erased garbage (torn write or bit-rot):
			 * scan remaining slots in this sector so valid records are not lost.
			 */
			for (uint32_t i = 1U; i < FLASH_RING_SLOTS_PER_SECTOR; i++) {
				rc = ring->ops.read(ring->ops.user_ctx,
						    slot_to_addr(ring, sector_base_slot + i),
						    slot, sizeof(slot));
				if (rc < 0) {
					return rc;
				}
				if (decode_slot(slot, &rid, NULL)) {
					got_rid = true;
					break;
				}
			}
		}
		if (got_rid) {
			found_any = true;
			if (rid < min_id) {
				min_id = rid;
			}
			if (rid > max_head_id) {
				max_head_id = rid;
				max_head_sector = s;
			}
		}
	}

	if (!found_any) {
		ring->oldest_record_id = 0U;
		ring->next_record_id   = 1U;
		ring->write_slot_idx   = 0U;
		ring->ready            = true;
		return 0;
	}

	/*
	 * Step 2: Scan all slots inside max_head_sector to find both the latest
	 * valid record AND the last non-erased slot (so we never overwrite a
	 * torn-write NOR slot without erasing first).
	 */
	uint32_t best_id = max_head_id;
	uint32_t last_used_slot_idx = max_head_sector * FLASH_RING_SLOTS_PER_SECTOR;

	for (uint32_t i = 1U; i < FLASH_RING_SLOTS_PER_SECTOR; i++) {
		uint32_t idx = (max_head_sector * FLASH_RING_SLOTS_PER_SECTOR) + i;
		rc = ring->ops.read(ring->ops.user_ctx, slot_to_addr(ring, idx), slot, sizeof(slot));
		if (rc < 0) {
			return rc;
		}
		if (!slot_is_erased(slot)) {
			last_used_slot_idx = idx;
		}
		uint32_t rid = 0U;
		if (decode_slot(slot, &rid, NULL)) {
			if (rid > best_id) {
				best_id = rid;
			}
		}
	}

	ring->oldest_record_id = min_id;
	ring->next_record_id   = best_id + 1U;
	ring->write_slot_idx   = (last_used_slot_idx + 1U) % ring->total_slots;
	ring->ready            = true;
	return 0;
}

int flash_ring_self_test(flash_ring_t *ring)
{
	if ((ring == NULL) || (!ring->ready)) {
		return -ENODEV;
	}

	uint8_t tx_buf[DYAD_FLASH_PAGE_BYTES];
	uint8_t rx_buf[DYAD_FLASH_PAGE_BYTES];

	/* 1. Erase dedicated 4KB POST scratch sector */
	int rc = ring->ops.erase_sector(ring->ops.user_ctx, ring->scratch_addr);
	if (rc < 0) {
		return rc;
	}

	/* 2. Verify erased state (0xFF) */
	rc = ring->ops.read(ring->ops.user_ctx, ring->scratch_addr, rx_buf, sizeof(rx_buf));
	if (rc < 0) {
		return rc;
	}
	for (size_t i = 0; i < sizeof(rx_buf); i++) {
		if (rx_buf[i] != 0xFFU) {
			return -EIO;
		}
	}

	/* 3. Write deterministic 256-byte pattern */
	for (size_t i = 0; i < sizeof(tx_buf); i++) {
		tx_buf[i] = (uint8_t)((i * 37U) ^ 0xA5U);
	}
	rc = ring->ops.write(ring->ops.user_ctx, ring->scratch_addr, tx_buf, sizeof(tx_buf));
	if (rc < 0) {
		return rc;
	}

	/* 4. Read back and verify byte-for-byte */
	memset(rx_buf, 0, sizeof(rx_buf));
	rc = ring->ops.read(ring->ops.user_ctx, ring->scratch_addr, rx_buf, sizeof(rx_buf));
	if (rc < 0) {
		return rc;
	}
	if (memcmp(tx_buf, rx_buf, sizeof(tx_buf)) != 0) {
		return -EIO;
	}

	/* 5. Clean up scratch sector */
	rc = ring->ops.erase_sector(ring->ops.user_ctx, ring->scratch_addr);
	return rc;
}

int flash_ring_append(flash_ring_t *ring, const dyad_history_record_t *rec,
		      uint32_t *assigned_id_out)
{
	if ((ring == NULL) || (rec == NULL) || (!ring->ready)) {
		return -EINVAL;
	}

	uint32_t slot_in_sector = ring->write_slot_idx % FLASH_RING_SLOTS_PER_SECTOR;
	uint32_t addr = slot_to_addr(ring, ring->write_slot_idx);

	/* Erase 4KB sector before writing slot 0 of that sector */
	if (slot_in_sector == 0U) {
		/* Check if erasing overwrites oldest existing sector */
		uint8_t existing[FLASH_RING_SLOT_BYTES];
		uint32_t overwritten_rid = 0U;
		bool had_old = false;
		if (ring->ops.read(ring->ops.user_ctx, addr, existing, sizeof(existing)) == 0) {
			had_old = decode_slot(existing, &overwritten_rid, NULL);
		}

		int rc = ring->ops.erase_sector(ring->ops.user_ctx, addr);
		if (rc < 0) {
			return rc;
		}

		if (had_old && (ring->oldest_record_id != 0U) &&
		    (overwritten_rid <= ring->oldest_record_id)) {
			/* Advance oldest_record_id to start of the next sector */
			uint32_t next_sector_slot =
				(ring->write_slot_idx + FLASH_RING_SLOTS_PER_SECTOR) %
				ring->total_slots;
			uint8_t next_head[FLASH_RING_SLOT_BYTES];
			uint32_t next_rid = 0U;
			if ((ring->ops.read(ring->ops.user_ctx,
					    slot_to_addr(ring, next_sector_slot),
					    next_head, sizeof(next_head)) == 0) &&
			    decode_slot(next_head, &next_rid, NULL)) {
				ring->oldest_record_id = next_rid;
			} else {
				ring->oldest_record_id = ring->next_record_id;
			}
		}
	}

	uint32_t rid = ring->next_record_id;
	uint8_t slot[FLASH_RING_SLOT_BYTES];
	encode_slot(rid, rec, slot);

	int rc = ring->ops.write(ring->ops.user_ctx, addr, slot, sizeof(slot));
	if (rc < 0) {
		return rc;
	}

	if (ring->oldest_record_id == 0U) {
		ring->oldest_record_id = rid;
	}
	ring->next_record_id = rid + 1U;
	ring->write_slot_idx = (ring->write_slot_idx + 1U) % ring->total_slots;

	if (assigned_id_out != NULL) {
		*assigned_id_out = rid;
	}
	return 0;
}

int flash_ring_read_from(const flash_ring_t *ring, uint32_t from_record_id,
			 dyad_history_record_t *out_recs, uint8_t max_count,
			 bool *has_more_out, uint32_t *next_id_out)
{
	if ((ring == NULL) || (!ring->ready) || (out_recs == NULL) || (max_count == 0U)) {
		return -EINVAL;
	}
	if (has_more_out != NULL) {
		*has_more_out = false;
	}
	if (next_id_out != NULL) {
		*next_id_out = from_record_id;
	}
	if ((ring->oldest_record_id == 0U) || (ring->next_record_id <= ring->oldest_record_id)) {
		return 0;
	}

	uint32_t latest_id = ring->next_record_id - 1U;
	uint32_t start_id = from_record_id;
	if (start_id < ring->oldest_record_id) {
		start_id = ring->oldest_record_id;
	}
	if (start_id > latest_id) {
		if (next_id_out != NULL) {
			*next_id_out = ring->next_record_id;
		}
		return 0;
	}

	/*
	 * O(1) estimated seek + torn-write-safe walk:
	 * Without torn writes, record start_id sits (latest_id - start_id) slots
	 * behind latest_slot. Step backward until we find a slot with id <= start_id,
	 * hit an erased (0xFF) gap (meaning the next slot forward is the oldest data),
	 * or reach write_slot_idx (oldest possible slot in a 100%-full ring).
	 */
	uint32_t latest_slot = (ring->write_slot_idx + ring->total_slots - 1U) % ring->total_slots;
	uint32_t est_back = latest_id - start_id;
	if (est_back >= ring->total_slots) {
		est_back = ring->total_slots - 1U;
	}
	uint32_t pos = (latest_slot + ring->total_slots - est_back) % ring->total_slots;
	uint8_t slot[FLASH_RING_SLOT_BYTES];

	uint32_t back_guard = 0U;
	while (back_guard < ring->total_slots) {
		int rc = ring->ops.read(ring->ops.user_ctx, slot_to_addr(ring, pos),
					slot, sizeof(slot));
		if (rc < 0) {
			return rc;
		}
		if (slot_is_erased(slot)) {
			/* Crossed behind the oldest populated slot -> step forward by 1 */
			pos = (pos + 1U) % ring->total_slots;
			break;
		}
		uint32_t rid = 0U;
		if (decode_slot(slot, &rid, NULL) && (rid <= start_id)) {
			break;
		}
		if (pos == ring->write_slot_idx) {
			break;
		}
		pos = (pos + ring->total_slots - 1U) % ring->total_slots;
		back_guard++;
	}

	/*
	 * Walk forward from pos up to write_slot_idx collecting up to max_count
	 * valid records. Allow pos == write_slot_idx on step 0 so a 100%-full ring
	 * starting at write_slot_idx is scanned rather than returning 0 records!
	 */
	uint8_t read_cnt = 0U;
	uint32_t last_returned_id = 0U;
	for (uint32_t step = 0U; step < ring->total_slots; step++) {
		if ((step > 0U) && (pos == ring->write_slot_idx)) {
			break;
		}
		int rc = ring->ops.read(ring->ops.user_ctx, slot_to_addr(ring, pos),
					slot, sizeof(slot));
		if (rc < 0) {
			return rc;
		}
		uint32_t decoded_id = 0U;
		dyad_history_record_t rec;
		if (decode_slot(slot, &decoded_id, &rec) && (decoded_id >= start_id)) {
			if (read_cnt < max_count) {
				out_recs[read_cnt++] = rec;
				last_returned_id = decoded_id;
			} else {
				if (has_more_out != NULL) {
					*has_more_out = true;
				}
				break;
			}
		}
		pos = (pos + 1U) % ring->total_slots;
	}

	if (next_id_out != NULL) {
		*next_id_out = (read_cnt > 0U) ? (last_returned_id + 1U) : ring->next_record_id;
	}
	return (int)read_cnt;
}

int flash_ring_ack(flash_ring_t *ring, uint32_t acked_record_id)
{
	if ((ring == NULL) || (!ring->ready)) {
		return -EINVAL;
	}
	if (acked_record_id >= ring->next_record_id) {
		return -EINVAL;
	}
	if (acked_record_id > ring->acked_record_id) {
		ring->acked_record_id = acked_record_id;
	}
	return 0;
}

uint32_t flash_ring_count_unread(const flash_ring_t *ring)
{
	if ((ring == NULL) || (!ring->ready) || (ring->oldest_record_id == 0U)) {
		return 0U;
	}
	uint32_t latest_id = ring->next_record_id - 1U;
	uint32_t baseline = (ring->acked_record_id >= ring->oldest_record_id)
				    ? ring->acked_record_id
				    : (ring->oldest_record_id - 1U);
	if (latest_id <= baseline) {
		return 0U;
	}
	return latest_id - baseline;
}
