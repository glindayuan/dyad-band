#ifndef ZEPHYR_STUB_KERNEL_H_
#define ZEPHYR_STUB_KERNEL_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>

#ifndef CONFIG_BT_MAX_CONN
#define CONFIG_BT_MAX_CONN 2
#endif
#ifndef CONFIG_BT_L2CAP_TX_MTU
#define CONFIG_BT_L2CAP_TX_MTU 247
#endif
#ifndef CONFIG_BT_DEVICE_NAME
#define CONFIG_BT_DEVICE_NAME "Dyad-Base"
#endif
#ifndef CONFIG_DYAD_FW_VERSION_STR
#define CONFIG_DYAD_FW_VERSION_STR "0.1.0-stage1"
#endif
#ifndef CONFIG_DYAD_WDT_TIMEOUT_MS
#define CONFIG_DYAD_WDT_TIMEOUT_MS 8000
#endif
#ifndef CONFIG_DYAD_VBAT_SAMPLE_INTERVAL_SEC
#define CONFIG_DYAD_VBAT_SAMPLE_INTERVAL_SEC 60
#endif
#ifndef CONFIG_DYAD_OFF_WRIST_SLEEP_SEC
#define CONFIG_DYAD_OFF_WRIST_SLEEP_SEC 60
#endif
#ifndef CONFIG_DYAD_LOW_POWER_BENCH_MODE
#define CONFIG_DYAD_LOW_POWER_BENCH_MODE 0
#endif

#define IS_ENABLED(x) ((x) != 0)
#define ARG_UNUSED(x) ((void)(x))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define BIT(n) (1UL << (n))
#define BUILD_ASSERT(EXPR, MSG) _Static_assert(EXPR, MSG)

typedef struct { int32_t ticks; } k_timeout_t;
#define K_NO_WAIT ((k_timeout_t){0})
#define K_FOREVER ((k_timeout_t){-1})
#define K_MSEC(ms) ((k_timeout_t){(int32_t)(ms)})
#define K_SECONDS(s) ((k_timeout_t){(int32_t)((s) * 1000)})

struct k_mutex { int dummy; };
#define K_MUTEX_DEFINE(name) struct k_mutex name = {0}
static inline int k_mutex_lock(struct k_mutex *m, k_timeout_t t) { (void)m; (void)t; return 0; }
static inline int k_mutex_unlock(struct k_mutex *m) { (void)m; return 0; }

struct k_work { int dummy; };
typedef void (*k_work_handler_t)(struct k_work *work);
struct k_work_delayable { struct k_work work; k_work_handler_t handler; };
#define K_WORK_DELAYABLE_DEFINE(name, fn) struct k_work_delayable name = { {0}, (fn) }

static inline struct k_work_delayable *k_work_delayable_from_work(struct k_work *w) {
	return (struct k_work_delayable *)w;
}
static inline int k_work_reschedule(struct k_work_delayable *d, k_timeout_t t) {
	(void)d; (void)t; return 0;
}
static inline int k_work_cancel_delayable(struct k_work_delayable *d) { (void)d; return 0; }

static inline void k_msleep(int32_t ms) { (void)ms; }
static inline void k_sleep(k_timeout_t t) { (void)t; }
static inline void k_busy_wait(uint32_t us) { (void)us; }
static inline int64_t k_uptime_get(void) { return 0; }

#endif /* ZEPHYR_STUB_KERNEL_H_ */
