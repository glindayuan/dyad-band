# Copyright (c) 2026 Dyad Project
# SPDX-License-Identifier: Apache-2.0
#
# Host native C11 unit/integration test suite + Zephyr source strict-compile check.
# Run with:
#   cmake -S tests -B tests/build && cmake --build tests/build && ctest --test-dir tests/build --output-on-failure

cmake_minimum_required(VERSION 3.16)
project(dyad_base_host_tests LANGUAGES C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

set(FW_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/..")

set(STRICT_WARN_FLAGS -Wall -Wextra -Werror -Wpedantic -Wshadow -Wformat=2)
set(SANITIZER_FLAGS -fsanitize=address,undefined -fno-omit-frame-pointer -g)

# Core portable library compiled under ASan + UBSan + strict warnings
add_library(dyad_core STATIC
	${FW_ROOT}/src/core/dyad_proto.c
	${FW_ROOT}/src/core/dyad_hrs_codec.c
	${FW_ROOT}/src/core/spa06_core.c
	${FW_ROOT}/src/core/ppg_hr_algo.c
	${FW_ROOT}/src/core/tmp117_core.c
	${FW_ROOT}/src/core/imu_pedometer.c
	${FW_ROOT}/src/core/flash_ring.c
	${FW_ROOT}/src/core/pwr_battery.c
	${FW_ROOT}/src/core/haptics_guard.c
	${FW_ROOT}/src/core/dyad_state.c
)
target_include_directories(dyad_core PUBLIC ${FW_ROOT}/include)
target_compile_options(dyad_core PRIVATE ${STRICT_WARN_FLAGS} ${SANITIZER_FLAGS})
target_link_libraries(dyad_core PUBLIC m)

# Strict C syntax, type, and format-string check on ALL Zephyr-dependent .c files
# (Uses local API stubs in tests/zephyr_stubs; NOT a substitute for NCS west build)
add_library(zephyr_src_syntax_check OBJECT
	${FW_ROOT}/src/drivers/drv_bmi270.c
	${FW_ROOT}/src/drivers/drv_spa06.c
	${FW_ROOT}/src/drivers/drv_em7028.c
	${FW_ROOT}/src/drivers/drv_tmp117.c
	${FW_ROOT}/src/drivers/drv_spi_flash.c
	${FW_ROOT}/src/drivers/drv_power.c
	${FW_ROOT}/src/drivers/drv_haptics_led.c
	${FW_ROOT}/src/drivers/drv_wdt_pm.c
	${FW_ROOT}/src/ble/dyad_ble.c
	${FW_ROOT}/src/app/dyad_post.c
	${FW_ROOT}/src/main.c
)
target_include_directories(zephyr_src_syntax_check PRIVATE
	${CMAKE_CURRENT_SOURCE_DIR}/zephyr_stubs
	${FW_ROOT}/include
)
target_compile_options(zephyr_src_syntax_check PRIVATE
	-Wall -Wextra -Werror -Wshadow -Wformat=2 -Wno-gnu-zero-variadic-macro-arguments
)

enable_testing()

function(add_dyad_test name src)
	add_executable(${name} ${src})
	target_link_libraries(${name} PRIVATE dyad_core m)
	target_compile_options(${name} PRIVATE ${STRICT_WARN_FLAGS} ${SANITIZER_FLAGS})
	target_link_options(${name} PRIVATE ${SANITIZER_FLAGS})
	add_test(NAME ${name} COMMAND ${name})
endfunction()

add_dyad_test(test_proto_and_hrs   test_proto_and_hrs.c)
add_dyad_test(test_spa06           test_spa06.c)
add_dyad_test(test_ppg_and_imu     test_ppg_and_imu.c)
add_dyad_test(test_tmp117_and_pwr  test_tmp117_and_pwr.c)
add_dyad_test(test_flash_ring      test_flash_ring.c)
add_dyad_test(test_haptics_and_state test_haptics_and_state.c)

find_package(Python3 COMPONENTS Interpreter REQUIRED)
add_test(
	NAME test_board_dts_kconfig_consistency
	COMMAND ${Python3_EXECUTABLE} ${CMAKE_CURRENT_SOURCE_DIR}/verify_board_and_config.py
)
