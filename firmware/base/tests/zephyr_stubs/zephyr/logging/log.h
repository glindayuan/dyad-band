#ifndef ZEPHYR_STUB_LOG_H_
#define ZEPHYR_STUB_LOG_H_

#include <stdio.h>

#define LOG_LEVEL_INF 3
#define LOG_MODULE_REGISTER(name, level) static const int _log_mod_##name __attribute__((unused)) = (level)

static inline void _stub_log_check(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static inline void _stub_log_check(const char *fmt, ...) { (void)fmt; }

#define LOG_INF(...) _stub_log_check(__VA_ARGS__)
#define LOG_WRN(...) _stub_log_check(__VA_ARGS__)
#define LOG_ERR(...) _stub_log_check(__VA_ARGS__)
#define LOG_DBG(...) _stub_log_check(__VA_ARGS__)

#endif /* ZEPHYR_STUB_LOG_H_ */
