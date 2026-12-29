#ifndef ZEPHYR_STUB_NRFX_H_
#define ZEPHYR_STUB_NRFX_H_

#include <stdint.h>

typedef struct { volatile uint32_t LFCLKSTAT; } NRF_CLOCK_Type;
static NRF_CLOCK_Type g_stub_nrf_clock = { 0x00010001U };
#define NRF_CLOCK (&g_stub_nrf_clock)

#define CLOCK_LFCLKSTAT_STATE_Pos     16U
#define CLOCK_LFCLKSTAT_STATE_Msk     (1UL << 16)
#define CLOCK_LFCLKSTAT_STATE_Running 1UL
#define CLOCK_LFCLKSTAT_SRC_Pos       0U
#define CLOCK_LFCLKSTAT_SRC_Msk       3UL
#define CLOCK_LFCLKSTAT_SRC_Xtal      1UL

#endif /* ZEPHYR_STUB_NRFX_H_ */
