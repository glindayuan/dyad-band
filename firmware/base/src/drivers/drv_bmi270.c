/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 *
 * BMI270 6-axis IMU driver wrapper (I2C0 0x68 + INT1 P0.12).
 * Uses Zephyr's upstream bosch,bmi270 sensor driver (handles 8KB Bosch
 * microcode upload) alongside raw Chip-ID verification, INT1 wake interrupt,
 * and portable 25 Hz pedometer + motion-RMS tracking.
 */

#include "dyad_config.h"
#include "dyad_sensors.h"
#include "imu_pedometer.h"

#include <errno.h>
#include <math.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/sensor.h>
#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

LOG_MODULE_REGISTER(drv_bmi270, LOG_LEVEL_INF);

#define BMI270_REG_CHIP_ID      0x00U
#define BMI270_REG_INT1_IO_CTRL 0x53U
#define BMI270_INT1_PUSH_PULL_HI 0x0AU /* output_en=1, push-pull=0, active-high=1 */

static const struct device *const s_i2c0 = DEVICE_DT_GET(DT_NODELABEL(i2c0));
static const struct device *const s_bmi270 = DEVICE_DT_GET(DT_NODELABEL(bmi270));
static const struct gpio_dt_spec s_int1_gpio =
	GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), imu_int1_gpios);

static struct gpio_callback s_int1_cb_data;
static dyad_imu_int_cb_t s_user_int_cb;
static imu_pedometer_t s_pedo;
static bool s_ready;
static uint8_t s_chip_id;

static void imu_int1_isr(const struct device *dev, struct gpio_callback *cb, uint32_t pins)
{
	ARG_UNUSED(dev);
	ARG_UNUSED(cb);
	ARG_UNUSED(pins);

	if (s_user_int_cb != NULL) {
		s_user_int_cb();
	}
}

static int16_t ms2_to_mg(const struct sensor_value *v)
{
	double val = sensor_value_to_double(v);
	double mg = (val * 1000.0) / 9.80665;
	if (mg > 32767.0) {
		return 32767;
	}
	if (mg < -32768.0) {
		return -32768;
	}
	return (int16_t)((mg >= 0.0) ? (mg + 0.5) : (mg - 0.5));
}

static int16_t rads_to_cdps(const struct sensor_value *v)
{
	/* Convert rad/s to 0.01 deg/s (centi-dps) */
	double val = sensor_value_to_double(v);
	double cdps = val * 5729.5779513;
	if (cdps > 32767.0) {
		return 32767;
	}
	if (cdps < -32768.0) {
		return -32768;
	}
	return (int16_t)((cdps >= 0.0) ? (cdps + 0.5) : (cdps - 0.5));
}

static int configure_bmi270_rates(int32_t acc_hz, int32_t gyr_hz)
{
	struct sensor_value fs_acc = { .val1 = 4, .val2 = 0 };      /* +/- 4g */
	struct sensor_value odr_acc = { .val1 = acc_hz, .val2 = 0 };
	struct sensor_value fs_gyr = { .val1 = 500, .val2 = 0 };    /* +/- 500 dps */
	struct sensor_value odr_gyr = { .val1 = gyr_hz, .val2 = 0 };
	struct sensor_value osr = { .val1 = 2, .val2 = 0 };

	int rc = sensor_attr_set(s_bmi270, SENSOR_CHAN_ACCEL_XYZ,
				 SENSOR_ATTR_FULL_SCALE, &fs_acc);
	if (rc < 0) {
		return rc;
	}
	rc = sensor_attr_set(s_bmi270, SENSOR_CHAN_ACCEL_XYZ,
			     SENSOR_ATTR_OVERSAMPLING, &osr);
	if (rc < 0) {
		return rc;
	}
	rc = sensor_attr_set(s_bmi270, SENSOR_CHAN_ACCEL_XYZ,
			     SENSOR_ATTR_SAMPLING_FREQUENCY, &odr_acc);
	if (rc < 0) {
		return rc;
	}

	rc = sensor_attr_set(s_bmi270, SENSOR_CHAN_GYRO_XYZ,
			     SENSOR_ATTR_FULL_SCALE, &fs_gyr);
	if (rc < 0) {
		return rc;
	}
	rc = sensor_attr_set(s_bmi270, SENSOR_CHAN_GYRO_XYZ,
			     SENSOR_ATTR_OVERSAMPLING, &osr);
	if (rc < 0) {
		return rc;
	}
	return sensor_attr_set(s_bmi270, SENSOR_CHAN_GYRO_XYZ,
			       SENSOR_ATTR_SAMPLING_FREQUENCY, &odr_gyr);
}

int drv_bmi270_init(dyad_imu_int_cb_t int_cb)
{
	imu_pedometer_init(&s_pedo);
	s_user_int_cb = int_cb;
	s_ready = false;
	s_chip_id = 0U;

	/* Configure INT1 GPIO (P0.12) for hardware motion wakeup */
	if (gpio_is_ready_dt(&s_int1_gpio)) {
		int grc = gpio_pin_configure_dt(&s_int1_gpio, GPIO_INPUT);
		if (grc == 0) {
			grc = gpio_pin_interrupt_configure_dt(&s_int1_gpio,
							      GPIO_INT_EDGE_TO_ACTIVE);
			if (grc == 0) {
				gpio_init_callback(&s_int1_cb_data, imu_int1_isr,
						   BIT(s_int1_gpio.pin));
				gpio_add_callback(s_int1_gpio.port, &s_int1_cb_data);
			}
		}
	}

	if (device_is_ready(s_i2c0)) {
		uint8_t reg = BMI270_REG_CHIP_ID;
		uint8_t id = 0U;
		if (i2c_write_read(s_i2c0, DYAD_I2C_ADDR_BMI270, &reg, 1, &id, 1) == 0) {
			s_chip_id = id;
		}
	}

	if (!device_is_ready(s_bmi270)) {
		LOG_ERR("BMI270 device not ready (raw chip_id=0x%02X)", s_chip_id);
		return -ENODEV;
	}

	/* Start with both Accel & Gyro @ 25 Hz so Stage 1 POST verifies all 6 axes */
	int rc = configure_bmi270_rates(25, 25);
	if (rc < 0) {
		LOG_ERR("BMI270 rate config failed (%d)", rc);
		return rc;
	}

	/*
	 * Actively drive INT1 pin push-pull active-high (idles solidly LOW) so
	 * P0.12 never floats in System ON Idle (eliminates CMOS input leakage).
	 */
	if (device_is_ready(s_i2c0)) {
		uint8_t io_cfg[2] = { BMI270_REG_INT1_IO_CTRL, BMI270_INT1_PUSH_PULL_HI };
		(void)i2c_write(s_i2c0, io_cfg, sizeof(io_cfg), DYAD_I2C_ADDR_BMI270);
	}

	s_ready = true;
	LOG_INF("BMI270 ready on I2C0 0x%02X (Chip ID=0x%02X)",
		DYAD_I2C_ADDR_BMI270, s_chip_id);
	return 0;
}

bool drv_bmi270_is_ready(void)
{
	return s_ready;
}

uint8_t drv_bmi270_chip_id(void)
{
	return s_chip_id;
}

int drv_bmi270_read_sample(dyad_imu_sample_t *out)
{
	if ((!s_ready) || (out == NULL)) {
		return -ENODEV;
	}

	int rc = sensor_sample_fetch(s_bmi270);
	if (rc < 0) {
		return rc;
	}

	struct sensor_value acc[3];
	struct sensor_value gyr[3];

	rc = sensor_channel_get(s_bmi270, SENSOR_CHAN_ACCEL_XYZ, acc);
	if (rc < 0) {
		return rc;
	}
	rc = sensor_channel_get(s_bmi270, SENSOR_CHAN_GYRO_XYZ, gyr);
	if (rc < 0) {
		return rc;
	}

	out->ax_mg = ms2_to_mg(&acc[0]);
	out->ay_mg = ms2_to_mg(&acc[1]);
	out->az_mg = ms2_to_mg(&acc[2]);
	out->gx_mdps_x10 = rads_to_cdps(&gyr[0]);
	out->gy_mdps_x10 = rads_to_cdps(&gyr[1]);
	out->gz_mdps_x10 = rads_to_cdps(&gyr[2]);

	(void)imu_pedometer_update(&s_pedo, out->ax_mg, out->ay_mg, out->az_mg);
	out->accel_norm_mg = s_pedo.last_norm_mg;
	return 0;
}

int drv_bmi270_set_gyro_enabled(bool enable)
{
	if (!s_ready) {
		return -ENODEV;
	}
	struct sensor_value odr = { .val1 = enable ? 25 : 0, .val2 = 0 };
	return sensor_attr_set(s_bmi270, SENSOR_CHAN_GYRO_XYZ,
			       SENSOR_ATTR_SAMPLING_FREQUENCY, &odr);
}

int drv_bmi270_set_sleep(bool sleep)
{
	if (!s_ready) {
		return 0;
	}
	if (sleep) {
		return configure_bmi270_rates(0, 0);
	}
	/* Normal wearable operation: 25 Hz accel active, gyro disabled until workout */
	return configure_bmi270_rates(25, 0);
}

uint32_t drv_bmi270_steps_today(void)
{
	return imu_pedometer_total_steps(&s_pedo);
}

uint16_t drv_bmi270_consume_min_steps(void)
{
	return imu_pedometer_consume_min_steps(&s_pedo);
}

void drv_bmi270_reset_daily_steps(void)
{
	imu_pedometer_reset_daily(&s_pedo);
}

float drv_bmi270_motion_rms_mg(void)
{
	return imu_pedometer_motion_rms_mg(&s_pedo);
}
