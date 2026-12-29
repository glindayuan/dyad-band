# Copyright (c) 2026 Dyad Project
# SPDX-License-Identifier: Apache-2.0

cmake_minimum_required(VERSION 3.20.0)

list(APPEND BOARD_ROOT "${CMAKE_CURRENT_SOURCE_DIR}")
list(APPEND DTS_ROOT "${CMAKE_CURRENT_SOURCE_DIR}")

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(dyad_base_stage1 LANGUAGES C)

target_include_directories(app PRIVATE
	${CMAKE_CURRENT_SOURCE_DIR}/include
)

target_sources(app PRIVATE
	src/main.c

	# Portable pure-C11 core logic & algorithms (also unit-tested natively on host)
	src/core/dyad_proto.c
	src/core/dyad_hrs_codec.c
	src/core/spa06_core.c
	src/core/ppg_hr_algo.c
	src/core/tmp117_core.c
	src/core/imu_pedometer.c
	src/core/flash_ring.c
	src/core/pwr_battery.c
	src/core/haptics_guard.c
	src/core/dyad_state.c

	# Zephyr / nRF52840 hardware drivers
	src/drivers/drv_bmi270.c
	src/drivers/drv_spa06.c
	src/drivers/drv_em7028.c
	src/drivers/drv_tmp117.c
	src/drivers/drv_spi_flash.c
	src/drivers/drv_power.c
	src/drivers/drv_haptics_led.c
	src/drivers/drv_wdt_pm.c

	# Dual-link BLE GATT stack (HRS 0x180D, BAS 0x180F, DIS 0x180A, Dyad 7A42xxxx)
	src/ble/dyad_ble.c

	# Stage 1 Power-On Self-Test (POST) runner & formatter
	src/app/dyad_post.c
)
