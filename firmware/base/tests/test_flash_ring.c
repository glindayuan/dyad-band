/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * Realistic SPI NOR Flash physics simulator (1->0 programming, 4KB erase to 0xFF)
 * testing W25Q64JV / P25Q64SH auto-detection, POST scratch self-test, circular
 * wrap-around, power-loss recovery, CRC corruption handling, and ACK watermarks.
 */

#include "dyad_config.h"
#include "flash_ring.h"
#include "test_framework.h"

#include <errno.h>
#include <stdlib.h>
#include <string.h>

/* Simulate 4 sectors (16 KB) of history + 1 scratch sector (4 KB) = 20 KB */
#define SIM_BASE_ADDR     0x00000000UL
#define SIM_HIST_SECTORS  3UL
#define SIM_SCRATCH_ADDR  (SIM_HIST_SECTORS * 4096UL)
#define SIM_TOTAL_BYTES   ((SIM_HIST_SECTORS + 1UL) * 4096UL)

typedef struct {
	uint8_t  mem[SIM_TOTAL_BYTES];
	uint32_t jedec_id;
	uint32_t erase_count;
} sim_flash_t;

static int sim_read_jedec(void *ctx, uint32_t *out)
{
	sim_flash_t *f = (sim_flash_t *)ctx;
	*out = f->jedec_id;
	return 0;
}

static int sim_read(void *ctx, uint32_t addr, uint8_t *buf, size_t len)
{
	sim_flash_t *f = (sim_flash_t *)ctx;
	if ((addr + len) > SIM_TOTAL_BYTES) {
		return -EINVAL;
	}
	memcpy(buf, &f->mem[addr], len);
	return 0;
}

static int sim_write(void *ctx, uint32_t addr, const uint8_t *buf, size_t len)
{
	sim_flash_t *f = (sim_flash_t *)ctx;
	if ((addr + len) > SIM_TOTAL_BYTES) {
		return -EINVAL;
	}
	/* Real NOR Flash physics: programming can ONLY clear 1 bits to 0 (AND operation) */
	for (size_t i = 0; i < len; i++) {
		f->mem[addr + i] &= buf[i];
	}
	return 0;
}

static int sim_erase_sector(void *ctx, uint32_t sector_addr)
{
	sim_flash_t *f = (sim_flash_t *)ctx;
	if (((sector_addr % 4096UL) != 0UL) || ((sector_addr + 4096UL) > SIM_TOTAL_BYTES)) {
		return -EINVAL;
	}
	memset(&f->mem[sector_addr], 0xFF, 4096UL);
	f->erase_count++;
	return 0;
}

static void init_sim(sim_flash_t *f, uint32_t jedec)
{
	memset(f->mem, 0xFF, sizeof(f->mem));
	f->jedec_id = jedec;
	f->erase_count = 0U;
}

static flash_ring_ops_t make_ops(sim_flash_t *f)
{
	flash_ring_ops_t ops = {
		.user_ctx     = f,
		.read_jedec   = sim_read_jedec,
		.read         = sim_read,
		.write        = sim_write,
		.erase_sector = sim_erase_sector,
	};
	return ops;
}

static void test_flash_jedec_and_self_test(void)
{
	sim_flash_t sim;
	flash_ring_t ring;

	/* 1. Winbond W25Q64JV */
	init_sim(&sim, DYAD_FLASH_JEDEC_W25Q64JV);
	flash_ring_ops_t ops = make_ops(&sim);
	EXPECT_EQ(flash_ring_init(&ring, &ops, SIM_BASE_ADDR, SIM_HIST_SECTORS, SIM_SCRATCH_ADDR), 0);
	EXPECT_EQ(ring.chip_model, FLASH_CHIP_W25Q64JV);
	EXPECT_EQ(flash_ring_self_test(&ring), 0);
	/* Scratch sector must be left clean (0xFF) after self-test */
	EXPECT_EQ(sim.mem[SIM_SCRATCH_ADDR], 0xFFU);

	/* 2. Puya P25Q64SH */
	init_sim(&sim, DYAD_FLASH_JEDEC_P25Q64SH);
	EXPECT_EQ(flash_ring_init(&ring, &ops, SIM_BASE_ADDR, SIM_HIST_SECTORS, SIM_SCRATCH_ADDR), 0);
	EXPECT_EQ(ring.chip_model, FLASH_CHIP_P25Q64SH);
	EXPECT_EQ(flash_ring_self_test(&ring), 0);

	/* 3. Unknown / missing Flash rejected cleanly */
	init_sim(&sim, 0x00FFFFFFUL);
	EXPECT_EQ(flash_ring_init(&ring, &ops, SIM_BASE_ADDR, SIM_HIST_SECTORS, SIM_SCRATCH_ADDR), -ENODEV);
}

static void test_flash_ring_wraparound_reboot_and_ack(void)
{
	sim_flash_t sim;
	init_sim(&sim, DYAD_FLASH_JEDEC_P25Q64SH);
	flash_ring_ops_t ops = make_ops(&sim);

	flash_ring_t ring;
	EXPECT_EQ(flash_ring_init(&ring, &ops, SIM_BASE_ADDR, SIM_HIST_SECTORS, SIM_SCRATCH_ADDR), 0);

	/*
	 * 3 sectors * 128 slots/sector = 384 slots total.
	 * Append 420 records -> forces full circular wrap erasing sector 0!
	 */
	for (uint32_t i = 1; i <= 420U; i++) {
		dyad_history_record_t rec = {
			.unix_ts        = 1735370000UL + (i * 60UL),
			.avg_hr         = (uint8_t)(60U + (i % 80U)),
			.min_hr         = 55U,
			.max_hr         = 145U,
			.valid_pct      = 100U,
			.steps_in_min   = (uint16_t)(i % 150U),
			.rmssd_x10      = 450U,
			.skin_temp_x100 = 3350,
			.elev_delta_dm  = (int16_t)((i % 5U) - 2),
		};
		uint32_t rid = 0U;
		EXPECT_EQ(flash_ring_append(&ring, &rec, &rid), 0);
		EXPECT_EQ(rid, i);
	}

	/* Sector 0 (ids 1..128) was overwritten; oldest readable must now be 129 */
	EXPECT_EQ(ring.oldest_record_id, 129UL);
	EXPECT_EQ(ring.next_record_id, 421UL);

	/* Simulate cold power cycle: re-init ring from raw Flash memory only */
	flash_ring_t recovered;
	EXPECT_EQ(flash_ring_init(&recovered, &ops, SIM_BASE_ADDR, SIM_HIST_SECTORS, SIM_SCRATCH_ADDR), 0);
	EXPECT_EQ(recovered.oldest_record_id, 129UL);
	EXPECT_EQ(recovered.next_record_id, 421UL);
	EXPECT_EQ(recovered.write_slot_idx, ring.write_slot_idx);

	/* Requesting from ID 1 automatically clamps to oldest available (129) */
	dyad_history_record_t out[14];
	bool has_more = false;
	uint32_t next_id = 0U;
	int cnt = flash_ring_read_from(&recovered, 1UL, out, 14U, &has_more, &next_id);
	EXPECT_EQ(cnt, 14);
	EXPECT_TRUE(has_more);
	EXPECT_EQ(next_id, 143UL);
	EXPECT_EQ(out[0].unix_ts, 1735370000UL + (129UL * 60UL));
	EXPECT_EQ(out[13].unix_ts, 1735370000UL + (142UL * 60UL));

	/* Read tail batch */
	cnt = flash_ring_read_from(&recovered, 415UL, out, 14U, &has_more, &next_id);
	EXPECT_EQ(cnt, 6); /* 415..420 */
	EXPECT_FALSE(has_more);
	EXPECT_EQ(next_id, 421UL);
	EXPECT_EQ(out[5].unix_ts, 1735370000UL + (420UL * 60UL));

	/* Unread count & ACK watermark */
	EXPECT_EQ(flash_ring_count_unread(&recovered), (420UL - 129UL + 1UL));
	EXPECT_EQ(flash_ring_ack(&recovered, 400UL), 0);
	EXPECT_EQ(flash_ring_count_unread(&recovered), 20UL);
	EXPECT_EQ(flash_ring_ack(&recovered, 999UL), -EINVAL);

	/* Corrupt one slot's CRC on flash -> read_from skips corrupted slot cleanly */
	uint32_t target_slot = (recovered.write_slot_idx + recovered.total_slots - 1U) % recovered.total_slots;
	sim.mem[SIM_BASE_ADDR + (target_slot * FLASH_RING_SLOT_BYTES) + 10U] ^= 0xFFU;
	cnt = flash_ring_read_from(&recovered, 419UL, out, 4U, &has_more, &next_id);
	EXPECT_EQ(cnt, 1); /* Only 419 valid, 420 rejected by CRC */
	EXPECT_EQ(next_id, 420UL);
}

static void test_flash_torn_write_recovery_under_nor_physics(void)
{
	sim_flash_t sim;
	init_sim(&sim, DYAD_FLASH_JEDEC_W25Q64JV);
	flash_ring_ops_t ops = make_ops(&sim);

	flash_ring_t ring;
	EXPECT_EQ(flash_ring_init(&ring, &ops, SIM_BASE_ADDR, SIM_HIST_SECTORS, SIM_SCRATCH_ADDR), 0);

	/* Append 6 valid records (slots 0..5, record IDs 1..6) */
	for (uint32_t i = 1; i <= 6U; i++) {
		dyad_history_record_t rec = {
			.unix_ts = 1735370000UL + (i * 60UL),
			.avg_hr  = (uint8_t)(70U + i),
		};
		EXPECT_EQ(flash_ring_append(&ring, &rec, NULL), 0);
	}

	/* Simulate power loss mid-write on slot 6: partial non-0xFF garbage bytes */
	uint32_t torn_addr = SIM_BASE_ADDR + (6U * FLASH_RING_SLOT_BYTES);
	sim.mem[torn_addr + 0] = 0x59U; /* partial magic */
	sim.mem[torn_addr + 1] = 0x00U;
	sim.mem[torn_addr + 4] = 0x07U; /* torn ID with bad CRC */
	sim.mem[torn_addr + 5] = 0x00U;

	/* Reboot and recover */
	flash_ring_t recovered;
	EXPECT_EQ(flash_ring_init(&recovered, &ops, SIM_BASE_ADDR, SIM_HIST_SECTORS, SIM_SCRATCH_ADDR), 0);
	EXPECT_EQ(recovered.oldest_record_id, 1UL);
	EXPECT_EQ(recovered.next_record_id, 7UL);
	/* Must skip torn slot 6 and point to clean erased slot 7! */
	EXPECT_EQ(recovered.write_slot_idx, 7UL);

	/* Append record 7 -> must land cleanly in slot 7 and pass CRC under NOR 1->0 rules */
	dyad_history_record_t rec7 = {
		.unix_ts = 1735370000UL + (7UL * 60UL),
		.avg_hr  = 99U,
		.steps_in_min = 42U,
	};
	uint32_t rid7 = 0U;
	EXPECT_EQ(flash_ring_append(&recovered, &rec7, &rid7), 0);
	EXPECT_EQ(rid7, 7UL);

	/* Read back ALL 7 valid records seamlessly skipping torn slot 6 */
	dyad_history_record_t out[10];
	bool has_more = false;
	uint32_t next_id = 0U;
	int cnt = flash_ring_read_from(&recovered, 1UL, out, 10U, &has_more, &next_id);
	EXPECT_EQ(cnt, 7);
	EXPECT_FALSE(has_more);
	EXPECT_EQ(next_id, 8UL);
	EXPECT_EQ(out[0].avg_hr, 71U);
	EXPECT_EQ(out[5].avg_hr, 76U);
	EXPECT_EQ(out[6].avg_hr, 99U);
	EXPECT_EQ(out[6].steps_in_min, 42U);
}

int main(void)
{
	printf("=== test_flash_ring ===\n");
	RUN_TEST(test_flash_jedec_and_self_test);
	RUN_TEST(test_flash_ring_wraparound_reboot_and_ack);
	RUN_TEST(test_flash_torn_write_recovery_under_nor_physics);
	TEST_SUMMARY();
}
