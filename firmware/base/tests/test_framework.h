/*
 * Copyright (c) 2026 Dyad Project
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef TEST_FRAMEWORK_H_
#define TEST_FRAMEWORK_H_

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int g_tests_run = 0;
static int g_tests_failed = 0;

#define EXPECT_TRUE(cond) do { \
	if (!(cond)) { \
		fprintf(stderr, "  FAIL %s:%d: expected true: %s\n", __FILE__, __LINE__, #cond); \
		g_tests_failed++; \
		return; \
	} \
} while (0)

#define EXPECT_FALSE(cond) EXPECT_TRUE(!(cond))

#define EXPECT_EQ(a, b) do { \
	long long _va = (long long)(a); \
	long long _vb = (long long)(b); \
	if (_va != _vb) { \
		fprintf(stderr, "  FAIL %s:%d: %s (%lld) != %s (%lld)\n", \
			__FILE__, __LINE__, #a, _va, #b, _vb); \
		g_tests_failed++; \
		return; \
	} \
} while (0)

#define EXPECT_NEAR(a, b, tol) do { \
	double _va = (double)(a); \
	double _vb = (double)(b); \
	double _vt = (double)(tol); \
	if (fabs(_va - _vb) > _vt) { \
		fprintf(stderr, "  FAIL %s:%d: %s (%.4f) not within %.4f of %s (%.4f)\n", \
			__FILE__, __LINE__, #a, _va, _vt, #b, _vb); \
		g_tests_failed++; \
		return; \
	} \
} while (0)

#define RUN_TEST(fn) do { \
	int _before = g_tests_failed; \
	g_tests_run++; \
	fn(); \
	if (g_tests_failed == _before) { \
		printf("  [PASS] %s\n", #fn); \
	} else { \
		printf("  [FAIL] %s\n", #fn); \
	} \
} while (0)

#define TEST_SUMMARY() do { \
	printf("Summary: %d tests run, %d failed\n", g_tests_run, g_tests_failed); \
	return (g_tests_failed == 0) ? 0 : 1; \
} while (0)

#endif /* TEST_FRAMEWORK_H_ */
