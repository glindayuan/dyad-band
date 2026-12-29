#ifndef ZEPHYR_STUB_PM_DEVICE_H_
#define ZEPHYR_STUB_PM_DEVICE_H_

#include <zephyr/device.h>

enum pm_device_action {
	PM_DEVICE_ACTION_SUSPEND = 0,
	PM_DEVICE_ACTION_RESUME  = 1,
};

static inline int pm_device_action_run(const struct device *dev, enum pm_device_action act) {
	(void)dev; (void)act; return 0;
}

#endif /* ZEPHYR_STUB_PM_DEVICE_H_ */
