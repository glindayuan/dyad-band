#!/usr/bin/env python3
"""
Generate complete Dyad_V1_Screen v2 (Scheme B: 9.40 mm Long-Battery Full-Voice Watch)
design.json for easyeda-eprj3 build.js.

Two-stage reproducible workflow:
  1. python3 hardware/screen/build_screen_v2_design.py --init-parts
     -> writes parts/nets/blocks skeleton to hardware/screen/design.json
  2. node <easyeda-eprj3>/scripts/build.js --design hardware/screen/design.json \
       --dir hardware/screen/project --geometry > hardware/screen/geom_v2.json
  3. python3 hardware/screen/build_screen_v2_design.py
     -> reads geom_v2.json, computes exact 5-unit-grid A1 (3360 x 2360) 6-module
        schematic placement, zero-overlap orthogonal wires & power flags, and
        valid non-overlapping initial PCB placement; mathematically proves 100%
        pin connectivity & zero cross-net contact.
"""
from __future__ import annotations

import json
import math
import sys
from collections import defaultdict, deque
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DESIGN_PATH = BASE_DIR / "design.json"
GEOM_PATH = BASE_DIR / "geom_v2.json"


def rot_pt(dx: float, dy: float, ang: int) -> tuple[float, float]:
    a = ang % 360
    if a == 0:
        return (dx, dy)
    if a == 90:
        return (-dy, dx)
    if a == 180:
        return (-dx, -dy)
    if a == 270:
        return (dy, -dx)
    r = math.radians(a)
    return (
        round(dx * math.cos(r) - dy * math.sin(r), 4),
        round(dx * math.sin(r) + dy * math.cos(r), 4),
    )


def make_base_design() -> dict:
    """Build complete v2 Scheme-B parts, custom footprints, blocks, and netlist."""
    # Custom bare-copper pads & EC06 mechanical crown placeholder
    J1_CUSTOM = {
        "id": "J1",
        "value": "GND-5V-GND_2mm",
        "symbol": {
            "name": "CHG_3PIN_V2_SYM",
            "pins": [
                {"num": "1", "name": "GND", "at": [20, -20]},
                {"num": "2", "name": "5V_IN", "at": [20, 0]},
                {"num": "3", "name": "GND", "at": [20, 20]},
            ],
            "body": [-10, -30, 10, 30],
        },
        # 2.0 mm (78.74 mil) pitch along Y at (-5.6, -2.0/0.0/+2.0) mm -> wire-lead pads
        "footprint": {
            "name": "PAD_3P_2MM_CHG_V2",
            "pads": [
                [1, 0, -78.74, 44, 44],
                [2, 0, 0, 44, 44],
                [3, 0, 78.74, 44, 44],
            ],
            "outline": [-30, -108, 30, 108],
        },
        "pins": {"1": "GND", "2": "5V_IN", "3": "GND"},
    }

    J2_CUSTOM = {
        "id": "J2",
        "value": "LiPo_502030_250mAh",
        "symbol": {
            "name": "BAT_2PIN_V2_SYM",
            "pins": [
                {"num": "1", "name": "VBAT", "at": [20, 10]},
                {"num": "2", "name": "GND", "at": [20, -10]},
            ],
            "body": [-10, -20, 10, 20],
        },
        "footprint": {
            "name": "PAD_2P_BAT_502030",
            "pads": [
                [1, -36, 0, 50, 56],
                [2, 36, 0, 50, 56],
            ],
            "outline": [-68, -36, 68, 36],
        },
        "pins": {"1": "VBAT", "2": "GND"},
    }

    J4_CUSTOM = {
        "id": "J4",
        "value": "MOT_0827_PAD",
        "symbol": {
            "name": "MOT_2PIN_SYM",
            "pins": [
                {"num": "1", "name": "MOT+", "at": [-20, 10]},
                {"num": "2", "name": "MOT-", "at": [-20, -10]},
            ],
            "body": [-10, -20, 10, 20],
        },
        "footprint": {
            "name": "PAD_2P_MOT_0827",
            "pads": [
                [1, -32, 0, 44, 48],
                [2, 32, 0, 44, 48],
            ],
            "outline": [-60, -32, 60, 32],
        },
        "pins": {"1": "VBAT", "2": "MOT_N"},
    }

    J5_CUSTOM = {
        "id": "J5",
        "value": "DBG_CLAMP_1.27mm",
        "symbol": {
            "name": "DBG_6PIN_127_V2_SYM",
            "pins": [
                {"num": "1", "name": "VBAT", "at": [-65, -25]},
                {"num": "2", "name": "GND", "at": [-65, -15]},
                {"num": "3", "name": "DBG_RX", "at": [-65, -5]},
                {"num": "4", "name": "DBG_TX", "at": [-65, 5]},
                {"num": "5", "name": "KEY_SIDE", "at": [-65, 15]},
                {"num": "6", "name": "5V_IN", "at": [-65, 25]},
            ],
            "body": [-45, -35, 10, 35],
        },
        "footprint": {
            "name": "TP_STRIP_6P_127",
            "pads": [
                [1, -125, 0, 32, 48],
                [2, -75, 0, 32, 48],
                [3, -25, 0, 32, 48],
                [4, 25, 0, 32, 48],
                [5, 75, 0, 32, 48],
                [6, 125, 0, 32, 48],
            ],
            "outline": [-150, -32, 150, 32],
        },
        "pins": {
            "1": "VBAT",
            "2": "GND",
            "3": "DBG_RX_SWDIO",
            "4": "DBG_TX_SWCLK",
            "5": "KEY_SIDE",
            "6": "5V_IN",
        },
    }

    J6_CUSTOM = {
        "id": "J6",
        "value": "USB_DBG_TP",
        "symbol": {
            "name": "USB_2PIN_TP_SYM",
            "pins": [
                {"num": "1", "name": "DP", "at": [-20, -10]},
                {"num": "2", "name": "DM", "at": [-20, 10]},
            ],
            "body": [-10, -20, 10, 20],
        },
        "footprint": {
            "name": "TP_STRIP_2P_127",
            "pads": [
                [1, -25, 0, 32, 44],
                [2, 25, 0, 32, 44],
            ],
            "outline": [-48, -28, 48, 28],
        },
        "pins": {"1": "USB_DP", "2": "USB_DM"},
    }

    J7_CUSTOM = {
        "id": "J7",
        "value": "SPK_1506_8R",
        "symbol": {
            "name": "SPK_2PIN_SYM",
            "pins": [
                {"num": "1", "name": "SPK+", "at": [-20, 10]},
                {"num": "2", "name": "SPK-", "at": [-20, -10]},
            ],
            "body": [-10, -20, 10, 20],
        },
        # Compact 2-pad solder footprint fitting cleanly inside 2.80mm (110 mil) +Y bridge!
        "footprint": {
            "name": "PAD_2P_SPK_1506",
            "pads": [
                [1, -30, 0, 40, 44],
                [2, 30, 0, 40, 44],
            ],
            "outline": [-56, -28, 56, 28],
        },
        "pins": {"1": "SPK_P", "2": "SPK_N"},
    }

    J8_CUSTOM = {
        "id": "J8",
        "value": "ECM_MIC_DNP",
        "symbol": {
            "name": "ECM_2PIN_DNP_SYM",
            "pins": [
                {"num": "1", "name": "ECM+", "at": [-20, 10]},
                {"num": "2", "name": "ECM-", "at": [-20, -10]},
            ],
            "body": [-10, -20, 10, 20],
        },
        "footprint": {
            "name": "PAD_2P_ECM_FALLBACK",
            "pads": [
                [1, -26, 0, 34, 40],
                [2, 26, 0, 34, 40],
            ],
            "outline": [-48, -26, 48, 26],
        },
        "pins": {"1": "MIC_OUT", "2": "GND"},
    }

    # 2 o'clock Mechanical Rotary Crown w/ Push (typical EC06 / EC0601S SMD sunken/edge placeholder,
    # pending caliper verification of actual sample!). Footprint body 5.4 x 4.8 mm (212 x 189 mil),
    # placed on Bottom L4 at (-9.5, +15.4) mm -> X in [-12.2, -6.8], Y in [+13.0, +17.8] mm,
    # cleanly clearing (-13.2, +11.8) by 1.56 mm and (-5.2, +16.5) by 1.60 mm!
    ENC1_CUSTOM = {
        "id": "ENC1",
        "value": "EC06_CROWN_SW",
        "symbol": {
            "name": "ENC_EC06_CROWN_SYM",
            "pins": [
                {"num": "1", "name": "A", "at": [-50, 20]},
                {"num": "2", "name": "COM", "at": [-50, 0]},
                {"num": "3", "name": "B", "at": [-50, -20]},
                {"num": "4", "name": "SW1", "at": [50, 20]},
                {"num": "5", "name": "SW2", "at": [50, 0]},
                {"num": "6", "name": "SHLD", "at": [50, -20]},
            ],
            "body": [-30, -30, 30, 30],
        },
        "footprint": {
            "name": "ENC_EC06_CROWN_6P_SMD",
            "pads": [
                [1, -60, -70, 34, 42],  # Phase A
                [2, 0, -70, 34, 42],    # COM (GND)
                [3, 60, -70, 34, 42],   # Phase B
                [4, -60, 70, 34, 42],   # Push SW1 (KEY_CROWN_SW)
                [5, 60, 70, 34, 42],    # Push SW2 (GND)
                [6, 0, 70, 36, 42],     # Metal Shield (GND)
            ],
            "outline": [-106, -94, 106, 94],
        },
        "pins": {
            "1": "ENC_A_RAW",
            "2": "GND",
            "3": "ENC_B_RAW",
            "4": "KEY_CROWN_SW",
            "5": "GND",
            "6": "GND",
        },
    }

    parts = [
        # --- Module 1: Symmetric 3-Pin Charging, TP4057 147mA Charger, Dual RT9080-33GJ5 LDOs ---
        J1_CUSTOM,
        {"id": "D1", "ic": "SMF5.0A_C193402", "lcsc": "C193402", "value": "SMF5.0A", "role": "shunt", "pins": {"1": "5V_IN", "2": "GND"}},
        {"id": "C1", "symbol": "CAP", "footprint": "C0603", "value": "1uF", "pins": {"1": "5V_IN", "2": "GND"}},
        {"id": "R1", "symbol": "RES", "footprint": "R0603", "value": "100k", "pins": {"1": "5V_IN", "2": "VBUS_DET"}},
        {"id": "R2", "symbol": "RES", "footprint": "R0603", "value": "100k", "pins": {"1": "VBUS_DET", "2": "GND"}},
        {"id": "U2", "ic": "TP4057-42-SOT26-R", "lcsc": "C12044", "value": "TP4057-42", "pins": {"1": "CHRG_STAT#", "2": "GND", "3": "VBAT", "4": "5V_IN", "5": "NC", "6": "CHG_PROG"}},
        {"id": "R3", "symbol": "RES", "footprint": "R0603", "value": "6.8k", "pins": {"1": "CHG_PROG", "2": "GND"}},
        {"id": "C2", "symbol": "CAP", "footprint": "C0603", "value": "10uF", "pins": {"1": "VBAT", "2": "GND"}},
        J2_CUSTOM,
        {"id": "R4", "symbol": "RES", "footprint": "R0603", "value": "1M", "pins": {"1": "VBAT", "2": "VBAT_ADC"}},
        {"id": "R5", "symbol": "RES", "footprint": "R0603", "value": "1M", "pins": {"1": "VBAT_ADC", "2": "GND"}},
        {"id": "C3", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "VBAT_ADC", "2": "GND"}},
        # LDO1: Always-On 3V3_AON (EN=VBAT, Iq=2uA)
        {"id": "U7", "ic": "RT9080-33GJ5", "lcsc": "C841192", "value": "RT9080-33GJ5", "pins": {"1": "VBAT", "2": "GND", "3": "VBAT", "4": "NC", "5": "3V3_AON"}},
        {"id": "C10", "symbol": "CAP", "footprint": "C0603", "value": "1uF", "pins": {"1": "VBAT", "2": "GND"}},
        {"id": "C11", "symbol": "CAP", "footprint": "C0603", "value": "4.7uF", "pins": {"1": "3V3_AON", "2": "GND"}},
        # LDO2: SW-Controlled 600mA VDD_SCR_3V3 (EN=SCR_PWR_EN PA20 + 100k pull-down)
        {"id": "U8", "ic": "RT9080-33GJ5", "lcsc": "C841192", "value": "RT9080-33GJ5", "pins": {"1": "VBAT", "2": "GND", "3": "SCR_PWR_EN", "4": "NC", "5": "VDD_SCR_3V3"}},
        {"id": "R12", "symbol": "RES", "footprint": "R0603", "value": "100k", "pins": {"1": "SCR_PWR_EN", "2": "GND"}},
        {"id": "C13", "symbol": "CAP", "footprint": "C0603", "value": "1uF", "pins": {"1": "VBAT", "2": "GND"}},

        # --- Module 2: SF32LB52-MOD-N16R8 Core (U1A 50p + U1B 18p Center LGA) + Debug & LED ---
        {
            "id": "U1",
            "ic": "LC-OPEN-SF32LB52-MOD-N16R8",
            "lcsc": "C42924267",
            "value": "SF32LB52-MOD-N16R8",
            "units": [
                {
                    "id": "A",
                    "subPartName": "SF32LB52-MOD-1-N16R8.1",
                    "pins": {
                        "1": "GND",
                        "2": "NC",
                        "3": "NC",
                        "4": "HALL_INT#",
                        "5": "NC",
                        "6": "NC",
                        "7": "TP_INT",
                        "8": "IMU_INT1",
                        "9": "NC",
                        "10": "VBUS_DET",
                        "11": "KEY_CROWN_SW",
                        "12": "USB_DM",
                        "13": "USB_DP",
                        "14": "KEY_SIDE",
                        "15": "I2C1_SDA",
                        "16": "NC",
                        "17": "NC",
                        "18": "I2C2_SDA",
                        "19": "I2C2_SCL",
                        "20": "ENC_A",
                        "21": "ENC_B",
                        "22": "VBAT_ADC",
                        "23": "CHRG_STAT#",
                        "24": "I2C1_SCL",
                        "25": "STATUS_LED",
                        "26": "GND",
                        "27": "VBAT",
                        "28": "SCR_PWR_EN",
                        "29": "DBG_TX_SWCLK",
                        "30": "DBG_RX_SWDIO",
                        "31": "PA_SHDN",
                        "32": "MOTOR_PWM",
                        "33": "DAC_P",
                        "34": "DAC_N",
                        "35": "GND",
                        "36": "MIC_BIAS",
                        "37": "MIC_ADC_IN",
                        "38": "TP_RST",
                        "39": "LCD_QSPI_D3",
                        "40": "LCD_QSPI_D2",
                        "41": "LCD_QSPI_D1",
                        "42": "LCD_QSPI_D0",
                        "43": "LCD_QSPI_CLK",
                        "44": "LCD_QSPI_CS",
                        "45": "LCD_TE",
                        "46": "LCD_BL_EN",
                        "47": "LCD_RST",
                        "48": "GND",
                        "61": "VBAT",
                        "62": "NC",
                    },
                },
                {
                    "id": "B",
                    "subPartName": "SF32LB52-MOD-1-N16R8.2",
                    "pins": {
                        "49": "GND", "50": "GND", "51": "GND", "52": "GND",
                        "53": "GND", "54": "GND", "55": "GND", "56": "GND",
                        "57": "GND", "58": "GND", "59": "GND", "60": "GND",
                        "63": "NC", "64": "NC", "65": "NC",
                        "66": "NC", "67": "NC", "68": "NC",
                    },
                },
            ],
        },
        {"id": "C4", "symbol": "CAP", "footprint": "C0603", "value": "22uF", "pins": {"1": "VBAT", "2": "GND"}},
        {"id": "C5", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "VBAT", "2": "GND"}},
        J5_CUSTOM,
        J6_CUSTOM,
        {"id": "R11", "symbol": "RES", "footprint": "R0603", "value": "1k", "pins": {"1": "STATUS_LED", "2": "LED_A"}},
        {"id": "LED1", "ic": "KT-0603W_C2290", "lcsc": "C2290", "value": "KT-0603W", "pins": {"1": "LED_A", "2": "GND"}},

        # --- Module 3: Huangshan-Pi 22-Pin AMOLED FPC & LTR-329ALS-01 (I2C1 Switched VDD_SCR_3V3) ---
        {
            "id": "J3",
            "ic": "FH34SRJ-22S-0.5SH(50)",
            "lcsc": "C2889325",
            "value": "FH34SRJ-22S-0.5SH",
            "pins": {
                "1": "NC",
                "2": "LCD_BL_EN",
                "3": "LCD_QSPI_D2",
                "4": "LCD_QSPI_D3",
                "5": "NC", "6": "NC", "7": "NC", "8": "NC", "9": "NC", "10": "NC",
                "11": "LCD_TE",
                "12": "LCD_RST",
                "13": "LCD_QSPI_CLK",
                "14": "LCD_QSPI_D0",
                "15": "LCD_QSPI_CS",
                "16": "LCD_QSPI_D1",
                "17": "VDD_SCR_3V3",
                "18": "TP_INT",
                "19": "I2C1_SDA",
                "20": "I2C1_SCL",
                "21": "TP_RST",
                "22": "GND",
                "23": "GND",
                "24": "GND",
            },
        },
        {"id": "C6", "symbol": "CAP", "footprint": "C0603", "value": "10uF", "pins": {"1": "VDD_SCR_3V3", "2": "GND"}},
        {"id": "C7", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "VDD_SCR_3V3", "2": "GND"}},
        {"id": "R7", "symbol": "RES", "footprint": "R0603", "value": "4.7k", "pins": {"1": "VDD_SCR_3V3", "2": "I2C1_SDA"}},
        {"id": "R8", "symbol": "RES", "footprint": "R0603", "value": "4.7k", "pins": {"1": "VDD_SCR_3V3", "2": "I2C1_SCL"}},
        {"id": "U5", "ic": "LTR-329ALS-01", "lcsc": "C284894", "value": "LTR-329ALS-01", "pins": {"1": "VDD_SCR_3V3", "2": "GND", "3": "I2C1_SDA", "4": "I2C1_SCL"}},
        {"id": "C16", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "VDD_SCR_3V3", "2": "GND"}},

        # --- Module 4: Always-On 3V3_AON Sensor Subsystem (I2C2: BMI270 0x68 + TMAG5273A1 0x35) ---
        {
            "id": "U4",
            "ic": "BMI270",
            "lcsc": "C2836813",
            "value": "BMI270",
            "pins": {
                "1": "GND",         # SDO=GND -> 7-bit I2C addr 0x68
                "2": "NC",          # ASDX
                "3": "NC",          # ASCX
                "4": "IMU_INT1",    # 30uA wrist-raise wakeup -> PA40 (WKUP16)
                "5": "3V3_AON",     # VDDIO
                "6": "GND",         # GNDIO
                "7": "GND",         # GND
                "8": "3V3_AON",     # VDD
                "9": "NC",          # INT2
                "10": "NC",         # OCSB
                "11": "NC",         # OSDO
                "12": "3V3_AON",    # CSB=HIGH -> I2C mode
                "13": "I2C2_SCL",   # SCX
                "14": "I2C2_SDA",   # SDX
            },
        },
        {"id": "C17", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "3V3_AON", "2": "GND"}},
        {
            "id": "U3",
            "ic": "TMAG5273A1QDBVT",
            "lcsc": "C5220660",
            "value": "TMAG5273A1",
            "pins": {
                "1": "I2C2_SCL",
                "2": "GND",
                "3": "GND",         # GND(TEST) must tie to GND
                "4": "3V3_AON",     # VCC
                "5": "HALL_INT#",   # Open-drain INT# -> PA42 (WKUP18)
                "6": "I2C2_SDA",
            },
        },
        {"id": "C9", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "3V3_AON", "2": "GND"}},
        {"id": "R13", "symbol": "RES", "footprint": "R0603", "value": "100k", "pins": {"1": "3V3_AON", "2": "HALL_INT#"}},
        {"id": "R14", "symbol": "RES", "footprint": "R0603", "value": "4.7k", "pins": {"1": "3V3_AON", "2": "I2C2_SDA"}},
        {"id": "R15", "symbol": "RES", "footprint": "R0603", "value": "4.7k", "pins": {"1": "3V3_AON", "2": "I2C2_SCL"}},

        # --- Module 5: Apple Watch Dual HMI (4 o'clock Side Key TS24CA + 2 o'clock Rotary Crown EC06) ---
        {"id": "SW1", "ic": "TS24CA", "lcsc": "C393942", "value": "TS24CA", "pins": {"1": "3V3_AON", "2": "KEY_SIDE_RAW", "3": "GND", "4": "GND"}},
        {"id": "R16", "symbol": "RES", "footprint": "R0603", "value": "1k", "pins": {"1": "KEY_SIDE_RAW", "2": "KEY_SIDE"}},
        {"id": "R6", "symbol": "RES", "footprint": "R0603", "value": "10k", "pins": {"1": "KEY_SIDE", "2": "GND"}},
        {"id": "C8", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "KEY_SIDE", "2": "GND"}},
        ENC1_CUSTOM,
        {"id": "R17", "symbol": "RES", "footprint": "R0603", "value": "10k", "pins": {"1": "VDD_SCR_3V3", "2": "ENC_A_RAW"}},
        {"id": "R18", "symbol": "RES", "footprint": "R0603", "value": "10k", "pins": {"1": "VDD_SCR_3V3", "2": "ENC_B_RAW"}},
        {"id": "R19", "symbol": "RES", "footprint": "R0603", "value": "10k", "pins": {"1": "ENC_A_RAW", "2": "ENC_A"}},
        {"id": "R20", "symbol": "RES", "footprint": "R0603", "value": "10k", "pins": {"1": "ENC_B_RAW", "2": "ENC_B"}},
        {"id": "C19", "symbol": "CAP", "footprint": "C0603", "value": "10nF", "pins": {"1": "ENC_A", "2": "GND"}},
        {"id": "C20", "symbol": "CAP", "footprint": "C0603", "value": "10nF", "pins": {"1": "ENC_B", "2": "GND"}},
        {"id": "R21", "symbol": "RES", "footprint": "R0603", "value": "100k", "pins": {"1": "3V3_AON", "2": "KEY_CROWN_SW"}},
        {"id": "C21", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "KEY_CROWN_SW", "2": "GND"}},

        # --- Module 6: Full Voice (Top-Port MEMS Mic + ECM Fallback + NS4150B PA) & 0827 Haptic Motor ---
        {"id": "MK1", "ic": "SPU0410HR5H-PB", "lcsc": "C73122", "value": "SPU0410HR5H-PB", "pins": {"1": "MIC_BIAS", "2": "GND", "3": "GND", "4": "MIC_OUT"}},
        {"id": "C22", "symbol": "CAP", "footprint": "C0603", "value": "1uF", "pins": {"1": "MIC_BIAS", "2": "GND"}},
        {"id": "R22", "symbol": "RES", "footprint": "R0603", "value": "2.2k(DNP)", "pins": {"1": "MIC_BIAS", "2": "MIC_OUT"}},
        J8_CUSTOM,
        {"id": "C23", "symbol": "CAP", "footprint": "C0603", "value": "2.2uF", "pins": {"1": "MIC_OUT", "2": "MIC_ADC_IN"}},
        {
            "id": "U6",
            "ic": "NS4150B_C189961",
            "lcsc": "C189961",
            "value": "NS4150B",
            "pins": {
                "1": "PA_SHDN",
                "2": "PA_BYP",
                "3": "PA_INP",
                "4": "PA_INN",
                "5": "SPK_N",
                "6": "VBAT",
                "7": "GND",
                "8": "SPK_P",
            },
        },
        {"id": "R25", "symbol": "RES", "footprint": "R0603", "value": "100k", "pins": {"1": "PA_SHDN", "2": "GND"}},
        {"id": "C26", "symbol": "CAP", "footprint": "C0603", "value": "1uF", "pins": {"1": "PA_BYP", "2": "GND"}},
        {"id": "C24", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "DAC_P", "2": "DAC_P_AC"}},
        {"id": "R23", "symbol": "RES", "footprint": "R0603", "value": "10k", "pins": {"1": "DAC_P_AC", "2": "PA_INP"}},
        {"id": "C25", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "DAC_N", "2": "DAC_N_AC"}},
        {"id": "R24", "symbol": "RES", "footprint": "R0603", "value": "10k", "pins": {"1": "DAC_N_AC", "2": "PA_INN"}},
        {"id": "C27", "symbol": "CAP", "footprint": "C0603", "value": "22uF", "pins": {"1": "VBAT", "2": "GND"}},
        {"id": "C28", "symbol": "CAP", "footprint": "C0603", "value": "22uF", "pins": {"1": "VBAT", "2": "GND"}},
        {"id": "C29", "symbol": "CAP", "footprint": "C0603", "value": "100nF", "pins": {"1": "VBAT", "2": "GND"}},
        J7_CUSTOM,
        {"id": "R26", "symbol": "RES", "footprint": "R0603", "value": "100R", "pins": {"1": "MOTOR_PWM", "2": "MOT_G"}},
        {"id": "R27", "symbol": "RES", "footprint": "R0603", "value": "100k", "pins": {"1": "MOT_G", "2": "GND"}},
        {"id": "Q1", "ic": "AO3400A_C20917", "lcsc": "C20917", "value": "AO3400A", "pins": {"1": "MOT_G", "2": "GND", "3": "MOT_N"}},
        {"id": "D2", "ic": "1N5819WS_C191023", "lcsc": "C191023", "value": "1N5819WS", "pins": {"1": "VBAT", "2": "MOT_N"}},
        J4_CUSTOM,
    ]

    return {
        "name": "Dyad_V1_Screen",
        "sheet": "Screen_v2_SchemeB_FullVoice",
        "notes": [
            "Dyad Band Detachable Screen Module v2 (Scheme B: 9.40 mm Long-Battery Full-Voice Smart Watch)",
            "PCB: L-shaped 4-layer 0.80 mm FR-4 HASL (45.30 x 35.80 mm envelope; -X wing 18.4x35.8 mm + +Y bridge 26.9x2.8 mm); 100% 0603 Basic passives; 12/18 mil (0.30/0.45 mm) JLCPCB free vias + 5x 12/24 mil TP4057 thermal vias; 0 VIA_IN_PAD",
            "BLE Antenna Keepout: -Y edge X in [-22.8,-4.4], Y in [-18.0,-11.2] mm (6.80 mm) 4-layer 100% copper/part/via free",
            "3x M1.4 Mounting Holes (R=1.45 mm keepout, synced w/ mech-bot): (+21.0,+16.5), (-5.2,+16.5), (-13.2,+11.8) mm",
            "Dual RT9080-33GJ5 (C841192): U7 3V3_AON (always-on Iq=2uA -> BMI270, TMAG5273A1, I2C2, PA34/PA37) + U8 VDD_SCR_3V3 (600mA SW-controlled PA20 -> 1.85\" AMOLED, FT6146, LTR-329, I2C1, ENC A/B)",
            "6x PA33..PA42 Deep-Sleep Wakeups: PA34 KEY_SIDE (10s hw reset), PA37 KEY_CROWN_SW (Home/AI PTT), PA38 VBUS_DET, PA40 IMU_INT1, PA41 TP_INT, PA42 HALL_INT#",
            "Voice & Haptics: Top-port SPU0410HR5H-PB (C73122) + ECM fallback (J8/R22), NS4150B (C189961) star-fed from J2 w/ 2x22uF -> 1506 8R speaker, AO3400A+1N5819WS -> 0827 motor",
            "Charging: TP4057-42 (C12044) R3=6.8k 1% (C23212 -> ~147mA default for 50C ChargeDock PPTC 1.34x margin; drop-in 5.1k C23186 -> ~196mA for 502030 250mAh battery)",
        ],
        "board": {"width": 1783, "height": 1409, "layers": 4},
        "powers": {
            "5V_IN": "up",
            "VBAT": "up",
            "3V3_AON": "up",
            "VDD_SCR_3V3": "up",
            "GND": "down",
        },
        "blocks": [
            {
                "title": "1_POWER_CHARGING_DUAL_LDO",
                "parts": ["J1", "D1", "C1", "R1", "R2", "U2", "R3", "C2", "J2", "R4", "R5", "C3", "U7", "C10", "C11", "U8", "R12", "C13"],
                "desc": "对称3P磁吸充电(147mA/可扩展196mA) + 250mAh锂电 + 双RT9080-33GJ5分域供电(3V3_AON常供 / VDD_SCR_3V3 600mA软控)",
            },
            {
                "title": "2_MCU_SF32LB52_AND_DEBUG",
                "parts": ["U1", "C4", "C5", "J5", "J6", "R11", "LED1"],
                "desc": "思澈 SF32LB52-MOD-N16R8 (68脚零冲突Pinmux + 6路PA33..PA42休眠唤醒) + 1.27mm 6P烧录夹/2P USB + 状态灯",
            },
            {
                "title": "3_AMOLED_22P_AND_ALS_I2C1",
                "parts": ["J3", "C6", "C7", "R7", "R8", "U5", "C16"],
                "desc": "立创黄山派 1.85\" AMOLED 22P双触点FPC + LTR-329ALS-01环境光(0x29) · 独立I2C1(VDD_SCR_3V3息屏断电零反灌)",
            },
            {
                "title": "4_AON_SENSORS_I2C2",
                "parts": ["U4", "C17", "U3", "C9", "R13", "R14", "R15"],
                "desc": "常供3V3_AON传感域 · 独立I2C2(PA24/PA25)：BMI270 6轴抬腕(0x68,30uA) + TMAG5273A1 3D霍尔(0x35,免疫自磁)",
            },
            {
                "title": "5_CROWN_AND_SIDE_KEY_HMI",
                "parts": ["SW1", "R16", "R6", "C8", "ENC1", "R17", "R18", "R19", "R20", "C19", "C20", "R21", "C21"],
                "desc": "4点钟独立侧键TS24CA(PA34高有效+10s硬复位) + 2点钟EC06旋按表冠(PA37按压PTT / PA26-27正交编码息屏零漏电)",
            },
            {
                "title": "6_VOICE_AUDIO_AND_HAPTIC",
                "parts": ["MK1", "C22", "R22", "J8", "C23", "U6", "R25", "C26", "C24", "R23", "C25", "R24", "C27", "C28", "C29", "J7", "R26", "R27", "Q1", "D2", "J4"],
                "desc": "原生零Codec全语音(顶进声SPU0410+ECM兜底+NS4150B星型2x22uF直驱1506喇叭) + 0827震动马达(AO3400A/PA10)",
            },
        ],
        "parts": parts,
    }


# =============================================================================
# Spacious A1 (3360 x 2360) 6-Module Schematic Layout (all pins on 5-unit grid)
# =============================================================================
SCH_FRAMES = {
    "1": [35, 1185, 1120, 2215],
    "2": [1150, 1185, 2360, 2215],
    "3": [2390, 1185, 3325, 2215],
    "4": [35, 40, 1120, 1155],
    "5": [1150, 40, 2150, 1155],
    "6": [2180, 40, 3325, 1155],
}

SCH_PLACE: dict[str, list[int]] = {
    # --- Module 1 (X=35..1120, Y=1185..2215): Charging + Dual RT9080 LDO ---
    "J1":   [120, 2030, 0],       # 1:GND(100,2015), 3:GND(100,2045), 2:5V_IN(140,2030)
    "D1":   [230, 2010, 270],     # 1:C(230,2030), 2:A(230,1990)
    "C1":   [310, 2010, 270],     # 1(310,2030), 2(310,1990)
    "R1":   [230, 1845, 270],
    "R2":   [230, 1745, 270],
    "U2":   [540, 2020, 0],
    "R3":   [685, 2000, 270],
    "C2":   [770, 2020, 270],
    "J2":   [875, 2020, 270],     # rot=270: Pin1 VBAT top (875,2040), Pin2 GND bot (875,2000)
    "R4":   [990, 2020, 270],
    "R5":   [990, 1920, 270],
    "C3":   [1070, 1920, 270],
    # Lower row (Y ~ 1420..1620): U7 (LDO1 3V3_AON) + U8 (LDO2 VDD_SCR_3V3)
    "C10":  [165, 1515, 270],
    "U7":   [310, 1525, 0],       # 1:VIN(270,1535), 2:GND(270,1525), 3:EN(270,1515), 4:NC(350,1515), 5:VOUT(350,1535)
    "C11":  [455, 1515, 270],
    "C13":  [595, 1515, 270],
    "R12":  [730, 1455, 270],     # SCR_PWR_EN 100k pull-down
    "U8":   [875, 1525, 0],

    # --- Module 2 (X=1150..2360, Y=1185..2215): MCU SF32LB52-MOD + Debug + LED ---
    "U1A":  [1715, 1835, 0],
    "U1B":  [1290, 1745, 0],
    "C4":   [2115, 2050, 270],
    "C5":   [2195, 2050, 270],
    "J5":   [2210, 1840, 0],      # Left X=2140: 1:VBAT(1830), 3:DBG_RX(1840), 5:KEY_SIDE(1850); Right X=2280: 2:GND(1830), 4:DBG_TX(1840), 6:5V_IN(1850)
    "J6":   [2210, 1690, 270],    # rot=270: 1:DP top (2210,1710), 2:DM bot (2210,1670)
    "R11":  [2130, 1555, 0],
    "LED1": [2245, 1550, 180],

    # --- Module 3 (X=2390..3325, Y=1185..2215): 22-Pin AMOLED FPC + LTR-329ALS-01 ---
    "J3":   [2760, 1890, 0],
    "C6":   [2955, 2010, 270],
    "C7":   [3035, 2010, 270],
    "R7":   [3145, 2010, 270],
    "R8":   [3225, 2010, 270],
    "U5":   [3035, 1605, 0],
    "C16":  [2925, 1575, 270],

    # --- Module 4 (X=35..1120, Y=40..1155): AON 3V3 Sensors (BMI270 + TMAG5273A1 + I2C2) ---
    "U4":   [310, 810, 0],
    "C17":  [145, 755, 270],
    "U3":   [810, 810, 0],
    "C9":   [1020, 770, 270],
    "R13":  [945, 880, 270],
    "R14":  [555, 920, 270],
    "R15":  [635, 920, 270],

    # --- Module 5 (X=1150..2150, Y=40..1155): Side Key TS24CA + Rotary Crown EC06 ---
    "SW1":  [1310, 915, 0],
    "R16":  [1440, 905, 0],
    "R6":   [1535, 845, 270],
    "C8":   [1615, 845, 270],
    "ENC1": [1650, 495, 0],       # Left X=1600: 1:A(485), 3:B(495), 5:SW2(505); Right X=1700: 2:COM(485), 4:SW1(495), 6:SHLD(505)
    # Swap ENC_A (y=330) & ENC_B (y=520) vertical rows so e1(485)->330 and e3(495)->520 have ZERO visual wire crossings!
    "R18":  [1515, 595, 270],     # 10k ENC_B pull-up (top row y=520)
    "R20":  [1430, 520, 180],     # 10k ENC_B series
    "C20":  [1365, 460, 270],     # 10nF ENC_B filter
    "R17":  [1515, 405, 270],     # 10k ENC_A pull-up (bottom row y=330)
    "R19":  [1430, 330, 180],     # 10k ENC_A series
    "C19":  [1365, 270, 270],     # 10nF ENC_A filter
    "R21":  [1805, 575, 270],     # 100k KEY_CROWN_SW pull-up
    "C21":  [1885, 445, 270],     # 100nF KEY_CROWN_SW debounce

    # --- Module 6 (X=2180..3325, Y=40..1155): Voice Mic + NS4150B PA + 0827 Motor ---
    "C22":  [2275, 920, 270],
    "MK1":  [2410, 965, 0],
    "R22":  [2530, 920, 270],
    "J8":   [2675, 910, 270],     # rot=270: 1:ECM+ top (2675,930), 2:ECM- bot (2675,890)
    "C23":  [2755, 970, 0],
    "R25":  [2315, 625, 270],
    "C26":  [2415, 595, 270],
    "C24":  [2330, 505, 0],
    "R23":  [2430, 505, 0],
    "C25":  [2330, 445, 0],
    "R24":  [2430, 445, 0],
    "U6":   [2615, 540, 0],
    "C27":  [2810, 465, 270],
    "C28":  [2890, 465, 270],
    "C29":  [2970, 465, 270],
    "J7":   [3135, 565, 270],     # rot=270: 1:SPK+ top (3135,585), 2:SPK- bot (3135,545)
    "R26":  [2335, 215, 0],
    "R27":  [2420, 155, 270],
    "Q1":   [2515, 215, 0],
    "D2":   [2605, 285, 270],     # rot=270: 1:K top (2605,305), 2:A bot (2605,265)
    "J4":   [2720, 285, 270],     # rot=270: 1:MOT+ top (2720,305), 2:MOT- bot (2720,265)
}
# Fix D2 rot=270 so K (VBAT) is TOP and A (MOT_N) is BOTTOM!
SCH_PLACE["D2"] = [2605, 285, 270]


def make_init_pcb_place(parts: list[dict]) -> dict[str, list[float]]:
    """Initial grid non-overlapping top-layer placement for build.js init (final exact
    L-shaped 4-layer placement & routing applied cleanly in lceda-pro)."""
    place: dict[str, list[float]] = {}
    place["U1"] = [420, 720, 0]
    place["J3"] = [420, 1280, 0]
    # Place remaining parts on a clean grid inside [850..1720] x [100..1320] for init only
    rem = [p["id"] for p in parts if p["id"] not in place]
    col, row = 0, 0
    for pid in rem:
        x = 920 + col * 130
        y = 1280 - row * 110
        place[pid] = [x, y, 0]
        col += 1
        if col >= 6:
            col = 0
            row += 1
    return place


def build_wires_and_flags(P: dict[str, dict[str, dict]]) -> tuple[list[dict], list[dict]]:
    wires: list[dict] = []
    flags: list[dict] = []
    connected: set[tuple[str, str]] = set()

    def pt(ref: str, num: int | str) -> list[int]:
        snum = str(num)
        p = P[ref][snum]
        connected.add((ref, snum))
        x, y = int(round(p["x"])), int(round(p["y"]))
        if x % 5 != 0 or y % 5 != 0:
            raise RuntimeError(f"Pin {ref}.{snum} at ({x},{y}) off 5-unit grid!")
        return [x, y]

    def w(net: str, pts: list[list[int]], label: bool = False) -> None:
        clean = [[int(pts[0][0]), int(pts[0][1])]]
        for p in pts[1:]:
            cx, cy = int(p[0]), int(p[1])
            if cx != clean[-1][0] or cy != clean[-1][1]:
                clean.append([cx, cy])
        if len(clean) < 2:
            return
        for cx, cy in clean:
            if cx % 5 != 0 or cy % 5 != 0:
                raise RuntimeError(f"Off-grid wire vertex on {net}: ({cx},{cy})")
        for a, b in zip(clean, clean[1:]):
            if a[0] != b[0] and a[1] != b[1]:
                raise RuntimeError(f"Non-orthogonal wire on {net}: {a} -> {b}")
        rec: dict = {"net": net, "points": clean}
        if not label:
            rec["label"] = False
        wires.append(rec)

    def flag(net: str, at: list[int], kind: str) -> None:
        x, y = int(at[0]), int(at[1])
        if x % 5 != 0 or y % 5 != 0:
            raise RuntimeError(f"Off-grid flag {net} at ({x},{y})")
        flags.append({"net": net, "at": [x, y], "kind": kind})

    # =========================================================================
    # MODULE 1: CHARGING + DUAL RT9080-33GJ5 SPLIT LDOs
    # =========================================================================
    j1_1, j1_2, j1_3 = pt("J1", 1), pt("J1", 2), pt("J1", 3)
    d1_1, d1_2 = pt("D1", 1), pt("D1", 2)
    c1_1, c1_2 = pt("C1", 1), pt("C1", 2)
    w("5V_IN", [j1_2, d1_1], label=False)
    w("5V_IN", [d1_1, c1_1], label=False)
    w("5V_IN", [c1_1, [310, 2080]], label=False)
    flag("5V_IN", [310, 2080], "up")
    w("GND", [j1_1, [75, 2015], [75, 1965]], label=False)
    w("GND", [j1_3, [75, 2045], [75, 2015]], label=False)
    flag("GND", [75, 1965], "down")
    w("GND", [d1_2, [230, 1965]], label=False)
    flag("GND", [230, 1965], "down")
    w("GND", [c1_2, [310, 1965]], label=False)
    flag("GND", [310, 1965], "down")

    r1_1, r1_2 = pt("R1", 1), pt("R1", 2)
    r2_1, r2_2 = pt("R2", 1), pt("R2", 2)
    w("5V_IN", [r1_1, [230, 1895]], label=False)
    flag("5V_IN", [230, 1895], "up")
    w("VBUS_DET", [r1_2, [230, 1795], r2_1], label=False)
    w("VBUS_DET", [[230, 1795], [340, 1795]], label=True)
    w("GND", [r2_2, [230, 1700]], label=False)
    flag("GND", [230, 1700], "down")

    u2_1, u2_2, u2_3, u2_4, u2_6 = pt("U2", 1), pt("U2", 2), pt("U2", 3), pt("U2", 4), pt("U2", 6)
    r3_1, r3_2 = pt("R3", 1), pt("R3", 2)
    c2_1, c2_2 = pt("C2", 1), pt("C2", 2)
    w("CHRG_STAT#", [u2_1, [385, 2040]], label=True)
    w("GND", [u2_2, [455, 2020], [455, 1945]], label=False)
    flag("GND", [455, 1945], "down")
    w("VBAT", [u2_3, [425, 2000], [425, 1965], [390, 1965], [390, 1985]], label=False)
    flag("VBAT", [390, 1985], "up")
    w("5V_IN", [u2_4, [630, 2000], [630, 1940], [590, 1940], [590, 1960]], label=False)
    flag("5V_IN", [590, 1960], "up")
    w("CHG_PROG", [u2_6, [685, 2040], r3_1], label=True)
    w("GND", [r3_2, [685, 1945]], label=False)
    flag("GND", [685, 1945], "down")
    w("VBAT", [c2_1, [770, 2080]], label=False)
    flag("VBAT", [770, 2080], "up")
    w("GND", [c2_2, [770, 1965]], label=False)
    flag("GND", [770, 1965], "down")

    j2_1, j2_2 = pt("J2", 1), pt("J2", 2)
    r4_1, r4_2 = pt("R4", 1), pt("R4", 2)
    r5_1, r5_2 = pt("R5", 1), pt("R5", 2)
    c3_1, c3_2 = pt("C3", 1), pt("C3", 2)
    w("VBAT", [j2_1, [875, 2080]], label=False)
    flag("VBAT", [875, 2080], "up")
    w("GND", [j2_2, [875, 1965]], label=False)
    flag("GND", [875, 1965], "down")
    w("VBAT", [r4_1, [990, 2080]], label=False)
    flag("VBAT", [990, 2080], "up")
    w("VBAT_ADC", [r4_2, [990, 1970], r5_1], label=False)
    w("VBAT_ADC", [[990, 1970], [1070, 1970], c3_1], label=True)
    w("GND", [r5_2, [990, 1875]], label=False)
    flag("GND", [990, 1875], "down")
    w("GND", [c3_2, [1070, 1875]], label=False)
    flag("GND", [1070, 1875], "down")

    # U7: LDO1 Always-On 3V3_AON (VIN & EN tied to VBAT)
    c10_1, c10_2 = pt("C10", 1), pt("C10", 2)
    u7_1, u7_2, u7_3, u7_5 = pt("U7", 1), pt("U7", 2), pt("U7", 3), pt("U7", 5)
    c11_1, c11_2 = pt("C11", 1), pt("C11", 2)
    w("VBAT", [c10_1, [165, 1575], [225, 1575], [225, 1535], u7_1], label=False)
    w("VBAT", [[225, 1535], [225, 1515], u7_3], label=False)
    w("VBAT", [[165, 1575], [165, 1595]], label=False)
    flag("VBAT", [165, 1595], "up")
    w("GND", [c10_2, [165, 1460]], label=False)
    flag("GND", [165, 1460], "down")
    w("GND", [u7_2, [250, 1525], [250, 1460]], label=False)
    flag("GND", [250, 1460], "down")
    w("3V3_AON", [u7_5, [455, 1535], c11_1], label=False)
    w("3V3_AON", [[455, 1535], [455, 1595]], label=False)
    flag("3V3_AON", [455, 1595], "up")
    w("GND", [c11_2, [455, 1460]], label=False)
    flag("GND", [455, 1460], "down")

    # U8: LDO2 SW-Controlled 600mA VDD_SCR_3V3 (EN=SCR_PWR_EN + 100k pull-down R12)
    c13_1, c13_2 = pt("C13", 1), pt("C13", 2)
    r12_1, r12_2 = pt("R12", 1), pt("R12", 2)
    u8_1, u8_2, u8_3, u8_5 = pt("U8", 1), pt("U8", 2), pt("U8", 3), pt("U8", 5)
    w("VBAT", [c13_1, [595, 1575], [775, 1575], [775, 1535], u8_1], label=False)
    w("VBAT", [[595, 1575], [595, 1595]], label=False)
    flag("VBAT", [595, 1595], "up")
    w("GND", [c13_2, [595, 1460]], label=False)
    flag("GND", [595, 1460], "down")
    w("GND", [u8_2, [800, 1525], [800, 1460]], label=False)
    flag("GND", [800, 1460], "down")
    w("SCR_PWR_EN", [u8_3, [730, 1515], r12_1], label=False)
    w("SCR_PWR_EN", [[730, 1515], [645, 1515]], label=True)
    w("GND", [r12_2, [730, 1410]], label=False)
    flag("GND", [730, 1410], "down")
    w("VDD_SCR_3V3", [u8_5, [995, 1535], [995, 1595]], label=False)
    flag("VDD_SCR_3V3", [995, 1595], "up")

    # =========================================================================
    # MODULE 2: SF32LB52-MOD CORE (U1A + U1B) + VSYS DECOUPLE + DEBUG + LED
    # =========================================================================
    # U1A Left active pins: 1(GND), 4(HALL_INT#), 7(TP_INT), 8(IMU_INT1),
    # 10(VBUS_DET), 11(KEY_CROWN_SW), 12(USB_DM), 13(USB_DP), 14(KEY_SIDE),
    # 15(I2C1_SDA), 18(I2C2_SDA)
    u1_1 = pt("U1A", 1)
    w("GND", [u1_1, [1495, 2010], [1495, 1985]], label=False)
    flag("GND", [1495, 1985], "down")

    for pnum in [4, 7, 8, 10, 11, 12, 13, 14, 15, 18]:
        net = P["U1A"][str(pnum)]["net"]
        x, y = pt("U1A", pnum)
        w(net, [[x, y], [1425, y]], label=True)

    # U1A Bottom active pins:
    # 61(VBAT), 19(I2C2_SCL), 20(ENC_A), 21(ENC_B), 22(VBAT_ADC), 23(CHRG_STAT#),
    # 24(I2C1_SCL), 25(STATUS_LED), 26(GND), 27(VBAT), 28(SCR_PWR_EN), 29(DBG_TX), 30(DBG_RX)
    u1_61 = pt("U1A", 61)
    w("VBAT", [u1_61, [1585, 1560], [1540, 1560], [1540, 1580]], label=False)
    flag("VBAT", [1540, 1580], "up")

    for pnum, y_row in [
        (19, 1545), (20, 1525), (21, 1505), (22, 1485),
        (23, 1465), (24, 1445), (25, 1425),
    ]:
        net = P["U1A"][str(pnum)]["net"]
        x, y = pt("U1A", pnum)
        w(net, [[x, y], [x, y_row], [1490, y_row]], label=True)

    u1_26 = pt("U1A", 26)
    w("GND", [u1_26, [1745, 1405]], label=False)
    flag("GND", [1745, 1405], "down")

    u1_27 = pt("U1A", 27)
    w("VBAT", [u1_27, [1765, 1440], [1805, 1440], [1805, 1460]], label=False)
    flag("VBAT", [1805, 1460], "up")

    for pnum, y_row in [(30, 1545), (29, 1525), (28, 1505)]:
        net = P["U1A"][str(pnum)]["net"]
        x, y = pt("U1A", pnum)
        w(net, [[x, y], [x, y_row], [1985, y_row]], label=True)

    # U1A Right active pins:
    # 31(PA_SHDN), 32(MOTOR_PWM), 33(DAC_P), 34(DAC_N), 35(GND),
    # 36(MIC_BIAS), 37(MIC_ADC_IN), 38(TP_RST), 39..47(LCD_*), 48(GND)
    for pnum in [31, 32, 33, 34, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47]:
        net = P["U1A"][str(pnum)]["net"]
        x, y = pt("U1A", pnum)
        w(net, [[x, y], [2015, y]], label=True)

    u1_35 = pt("U1A", 35)
    w("GND", [u1_35, [1915, 1750], [1915, 1715]], label=False)
    flag("GND", [1915, 1715], "down")

    u1_48 = pt("U1A", 48)
    w("GND", [u1_48, [1915, 2010], [1915, 2040], [1965, 2040], [1965, 2015]], label=False)
    flag("GND", [1965, 2015], "down")

    # U1B: 12 center GND LGA pads (49..51 left, 52..60 right)
    left_ys = []
    for pnum in [49, 50, 51]:
        px, py = pt("U1B", pnum)
        w("GND", [[px, py], [1210, py]], label=False)
        left_ys.append(py)
    w("GND", [[1210, y] for y in sorted(set(left_ys), reverse=True)] + [[1210, 1630]], label=False)
    flag("GND", [1210, 1630], "down")

    right_ys = []
    for pnum in [52, 53, 54, 55, 56, 57, 58, 59, 60]:
        px, py = pt("U1B", pnum)
        w("GND", [[px, py], [1370, py]], label=False)
        right_ys.append(py)
    w("GND", [[1370, y] for y in sorted(set(right_ys), reverse=True)] + [[1370, 1630]], label=False)
    flag("GND", [1370, 1630], "down")

    # C4 (22uF) + C5 (100nF) VSYS decoupling
    c4_1, c4_2 = pt("C4", 1), pt("C4", 2)
    c5_1, c5_2 = pt("C5", 1), pt("C5", 2)
    w("VBAT", [c4_1, [2115, 2090], [2155, 2090]], label=False)
    w("VBAT", [c5_1, [2195, 2090], [2155, 2090]], label=False)
    w("VBAT", [[2155, 2090], [2155, 2110]], label=False)
    flag("VBAT", [2155, 2110], "up")
    w("GND", [c4_2, [2115, 2015], [2155, 2015]], label=False)
    w("GND", [c5_2, [2195, 2015], [2155, 2015]], label=False)
    w("GND", [[2155, 2015], [2155, 1995]], label=False)
    flag("GND", [2155, 1995], "down")

    # J5 (1.27mm 6-Pin Debug clamp pads: Left 1:VBAT,3:DBG_RX,5:KEY_SIDE; Right 2:GND,4:DBG_TX,6:5V_IN)
    j5_1, j5_2, j5_3, j5_4, j5_5, j5_6 = [pt("J5", i) for i in range(1, 7)]
    w("VBAT", [j5_1, [2115, 1830], [2115, 1785], [2080, 1785], [2080, 1805]], label=False)
    flag("VBAT", [2080, 1805], "up")
    w("DBG_RX_SWDIO", [j5_3, [2040, 1840]], label=True)
    w("KEY_SIDE", [j5_5, [2040, 1850]], label=True)
    w("GND", [j5_2, [2310, 1830], [2310, 1795]], label=False)
    flag("GND", [2310, 1795], "down")
    w("DBG_TX_SWCLK", [j5_4, [2345, 1840]], label=True)
    w("5V_IN", [j5_6, [2310, 1850], [2310, 1885]], label=False)
    flag("5V_IN", [2310, 1885], "up")

    # J6 (1.27mm 2-Pin USB: rot=270 -> 1:DP top 2210,1710; 2:DM bot 2210,1670)
    j6_1, j6_2 = pt("J6", 1), pt("J6", 2)
    w("USB_DP", [j6_1, [2210, 1720], [2115, 1720]], label=True)
    w("USB_DM", [j6_2, [2210, 1660], [2115, 1660]], label=True)

    # R11 + LED1
    r11_1, r11_2 = pt("R11", 1), pt("R11", 2)
    led_1, led_2 = pt("LED1", 1), pt("LED1", 2)
    w("STATUS_LED", [r11_1, [2035, 1555]], label=True)
    w("LED_A", [r11_2, led_1], label=True)
    w("GND", [led_2, [2310, 1555], [2310, 1515]], label=False)
    flag("GND", [2310, 1515], "down")

    # =========================================================================
    # MODULE 3: 22-PIN AMOLED FPC & LTR-329ALS-01 (I2C1 Switched VDD_SCR_3V3)
    # =========================================================================
    for pnum in [2, 3, 4, 11, 12, 13, 14, 15, 16, 18, 19, 20, 21]:
        net = P["J3"][str(pnum)]["net"]
        x, y = pt("J3", pnum)
        w(net, [[x, y], [2595, y]], label=True)

    j3_17 = pt("J3", 17)
    w("VDD_SCR_3V3", [j3_17, [2540, 1830], [2540, 1915], [2495, 1915], [2495, 1935]], label=False)
    flag("VDD_SCR_3V3", [2495, 1935], "up")

    j3_22 = pt("J3", 22)
    w("GND", [j3_22, [2695, 1780], [2695, 1735]], label=False)
    flag("GND", [2695, 1735], "down")
    j3_23 = pt("J3", 23)
    w("GND", [j3_23, [2770, 1735]], label=False)
    flag("GND", [2770, 1735], "down")
    j3_24 = pt("J3", 24)
    w("GND", [j3_24, [2770, 2035], [2825, 2035], [2825, 2005]], label=False)
    flag("GND", [2825, 2005], "down")

    c6_1, c6_2 = pt("C6", 1), pt("C6", 2)
    c7_1, c7_2 = pt("C7", 1), pt("C7", 2)
    w("VDD_SCR_3V3", [c6_1, [2955, 2055], [2995, 2055]], label=False)
    w("VDD_SCR_3V3", [c7_1, [3035, 2055], [2995, 2055]], label=False)
    w("VDD_SCR_3V3", [[2995, 2055], [2995, 2075]], label=False)
    flag("VDD_SCR_3V3", [2995, 2075], "up")
    w("GND", [c6_2, [2955, 1965], [2995, 1965]], label=False)
    w("GND", [c7_2, [3035, 1965], [2995, 1965]], label=False)
    w("GND", [[2995, 1965], [2995, 1945]], label=False)
    flag("GND", [2995, 1945], "down")

    r7_1, r7_2 = pt("R7", 1), pt("R7", 2)
    r8_1, r8_2 = pt("R8", 1), pt("R8", 2)
    w("VDD_SCR_3V3", [r7_1, [3145, 2055], [3185, 2055]], label=False)
    w("VDD_SCR_3V3", [r8_1, [3225, 2055], [3185, 2055]], label=False)
    w("VDD_SCR_3V3", [[3185, 2055], [3185, 2075]], label=False)
    flag("VDD_SCR_3V3", [3185, 2075], "up")
    w("I2C1_SCL", [r8_2, [3225, 1955], [3295, 1955]], label=True)
    w("I2C1_SDA", [r7_2, [3145, 1925], [3295, 1925]], label=True)

    # U5: LTR-329ALS-01 (1:VDD bot-L, 2:GND bot-R, 3:SDA top-R, 4:SCL top-L) + C16
    u5_1, u5_2, u5_3, u5_4 = pt("U5", 1), pt("U5", 2), pt("U5", 3), pt("U5", 4)
    c16_1, c16_2 = pt("C16", 1), pt("C16", 2)
    w("VDD_SCR_3V3", [u5_1, [3025, 1545], [2975, 1545], [2975, 1620], [2925, 1620], c16_1], label=False)
    w("VDD_SCR_3V3", [[2925, 1620], [2925, 1645]], label=False)
    flag("VDD_SCR_3V3", [2925, 1645], "up")
    w("GND", [c16_2, [2925, 1520]], label=False)
    flag("GND", [2925, 1520], "down")
    w("GND", [u5_2, [3045, 1520]], label=False)
    flag("GND", [3045, 1520], "down")
    w("I2C1_SCL", [u5_4, [3025, 1705], [2930, 1705]], label=True)
    w("I2C1_SDA", [u5_3, [3045, 1685], [3165, 1685]], label=True)

    # =========================================================================
    # MODULE 4: ALWAYS-ON 3V3_AON SENSORS (I2C2: BMI270 + TMAG5273A1)
    # =========================================================================
    u4_1, u4_4, u4_5, u4_6, u4_7 = pt("U4", 1), pt("U4", 4), pt("U4", 5), pt("U4", 6), pt("U4", 7)
    u4_8, u4_12, u4_13, u4_14 = pt("U4", 8), pt("U4", 12), pt("U4", 13), pt("U4", 14)
    c17_1, c17_2 = pt("C17", 1), pt("C17", 2)
    # U4 SDO (Pin 1) -> GND (0x68), GNDIO(6)/GND(7) -> GND
    w("GND", [u4_1, [225, 840], [225, 875], [200, 875], [200, 845]], label=False)
    flag("GND", [200, 845], "down")
    w("IMU_INT1", [u4_4, [180, 810]], label=True)
    w("3V3_AON", [u4_5, [145, 800], c17_1], label=False)
    w("3V3_AON", [[145, 800], [145, 855]], label=False)
    flag("3V3_AON", [145, 855], "up")
    w("GND", [c17_2, [145, 705]], label=False)
    flag("GND", [145, 705], "down")
    w("GND", [u4_6, [235, 790], [235, 780], u4_7], label=False)
    w("GND", [[235, 780], [235, 735]], label=False)
    flag("GND", [235, 735], "down")
    # U4 right: VDD(8), CSB(12) -> 3V3_AON; SCX(13) -> I2C2_SCL; SDX(14) -> I2C2_SDA
    w("3V3_AON", [u4_8, [405, 780], [405, 820], u4_12], label=False)
    w("3V3_AON", [[405, 780], [445, 780], [445, 800]], label=False)
    flag("3V3_AON", [445, 800], "up")
    w("I2C2_SCL", [u4_13, [465, 830]], label=True)
    w("I2C2_SDA", [u4_14, [465, 840]], label=True)

    # I2C2 pull-ups R14 (SDA) & R15 (SCL) to 3V3_AON
    r14_1, r14_2 = pt("R14", 1), pt("R14", 2)
    r15_1, r15_2 = pt("R15", 1), pt("R15", 2)
    w("3V3_AON", [r14_1, [555, 965], [595, 965]], label=False)
    w("3V3_AON", [r15_1, [635, 965], [595, 965]], label=False)
    w("3V3_AON", [[595, 965], [595, 985]], label=False)
    flag("3V3_AON", [595, 985], "up")
    w("I2C2_SDA", [r14_2, [555, 875], [495, 875]], label=True)
    w("I2C2_SCL", [r15_2, [635, 860], [705, 860]], label=True)

    # U3: TMAG5273A1 (1:SCL, 2:GND, 3:GND(TEST), 4:VCC, 5:INT#, 6:SDA) + C9 + R13
    u3_1, u3_2, u3_3, u3_4, u3_5, u3_6 = [pt("U3", i) for i in range(1, 7)]
    c9_1, c9_2 = pt("C9", 1), pt("C9", 2)
    r13_1, r13_2 = pt("R13", 1), pt("R13", 2)
    w("I2C2_SCL", [u3_1, [660, 820]], label=True)
    w("GND", [u3_2, [725, 810], [725, 800], u3_3], label=False)
    w("GND", [[725, 800], [725, 750]], label=False)
    flag("GND", [725, 750], "down")
    w("I2C2_SDA", [u3_6, [985, 820]], label=True)
    w("HALL_INT#", [u3_5, [945, 810], [945, 840], r13_2], label=False)
    w("HALL_INT#", [[945, 840], [1055, 840]], label=True)
    w("3V3_AON", [r13_1, [945, 930]], label=False)
    flag("3V3_AON", [945, 930], "up")
    w("3V3_AON", [u3_4, [1020, 800], c9_1], label=False)
    w("3V3_AON", [[1020, 800], [1065, 800], [1065, 815]], label=False)
    flag("3V3_AON", [1065, 815], "up")
    w("GND", [c9_2, [1020, 725]], label=False)
    flag("GND", [1020, 725], "down")

    # =========================================================================
    # MODULE 5: 4 O'CLOCK SIDE KEY (TS24CA) + 2 O'CLOCK ROTARY CROWN (EC06)
    # =========================================================================
    sw1_1, sw1_2, sw1_3, sw1_4 = [pt("SW1", i) for i in range(1, 5)]
    r16_1, r16_2 = pt("R16", 1), pt("R16", 2)
    r6_1, r6_2 = pt("R6", 1), pt("R6", 2)
    c8_1, c8_2 = pt("C8", 1), pt("C8", 2)
    w("3V3_AON", [sw1_1, [1220, 905], [1220, 985]], label=False)
    flag("3V3_AON", [1220, 985], "up")
    w("GND", [sw1_4, [1255, 925], [1255, 975], [1365, 975], [1365, 925], sw1_3], label=False)
    w("GND", [[1365, 975], [1395, 975], [1395, 945]], label=False)
    flag("GND", [1395, 945], "down")
    w("KEY_SIDE_RAW", [sw1_2, r16_1], label=True)
    w("KEY_SIDE", [r16_2, [1535, 905], r6_1], label=False)
    w("KEY_SIDE", [[1535, 905], [1615, 905], c8_1], label=False)
    w("KEY_SIDE", [[1615, 905], [1745, 905]], label=True)
    w("GND", [r6_2, [1535, 795]], label=False)
    flag("GND", [1535, 795], "down")
    w("GND", [c8_2, [1615, 795]], label=False)
    flag("GND", [1615, 795], "down")

    # ENC1 (Left: 1:A(1600,485), 3:B(1600,495), 5:SW2(1600,505); Right: 2:COM(1700,485), 4:SW1(1700,495), 6:SHLD(1700,505))
    e1, e2, e3, e4, e5, e6 = [pt("ENC1", i) for i in range(1, 7)]
    r17_1, r17_2 = pt("R17", 1), pt("R17", 2)
    r18_1, r18_2 = pt("R18", 1), pt("R18", 2)
    r19_1, r19_2 = pt("R19", 1), pt("R19", 2)
    r20_1, r20_2 = pt("R20", 1), pt("R20", 2)
    c19_1, c19_2 = pt("C19", 1), pt("C19", 2)
    c20_1, c20_2 = pt("C20", 1), pt("C20", 2)
    r21_1, r21_2 = pt("R21", 1), pt("R21", 2)
    c21_1, c21_2 = pt("C21", 1), pt("C21", 2)

    # Pin 5 (SW2 GND) on top-left -> straight up-left to GND (cleanly clear of ENC1 body!)
    w("GND", [e5, [1580, 505], [1580, 555], [1555, 555], [1555, 540]], label=False)
    flag("GND", [1555, 540], "down")

    # Phase B (e3 at 1600,495 -> up-left to R18/R20 @ y=520, ZERO crossing!)
    w("VDD_SCR_3V3", [r18_1, [1515, 640]], label=False)
    flag("VDD_SCR_3V3", [1515, 640], "up")
    w("ENC_B_RAW", [e3, [1560, 495], [1560, 520], [1515, 520], r18_2], label=False)
    w("ENC_B_RAW", [[1515, 520], r20_1], label=True)
    w("ENC_B", [r20_2, [1365, 520], c20_1], label=False)
    w("ENC_B", [[1365, 520], [1235, 520]], label=True)
    w("GND", [c20_2, [1365, 415]], label=False)
    flag("GND", [1365, 415], "down")

    # Phase A (e1 at 1600,485 -> down-left to R17/R19 @ y=330, ZERO crossing!)
    w("VDD_SCR_3V3", [r17_1, [1515, 450]], label=False)
    flag("VDD_SCR_3V3", [1515, 450], "up")
    w("ENC_A_RAW", [e1, [1560, 485], [1560, 330], [1515, 330], r17_2], label=False)
    w("ENC_A_RAW", [[1515, 330], r19_1], label=True)
    w("ENC_A", [r19_2, [1365, 330], c19_1], label=False)
    w("ENC_A", [[1365, 330], [1235, 330]], label=True)
    w("GND", [c19_2, [1365, 225]], label=False)
    flag("GND", [1365, 225], "down")

    # Right side of ENC1: 2:COM(1700,485 GND), 4:SW1(1700,495 KEY_CROWN_SW), 6:SHLD(1700,505 GND)
    w("GND", [e2, [1725, 485], [1725, 435]], label=False)
    flag("GND", [1725, 435], "down")
    w("GND", [e6, [1725, 505], [1725, 550], [1755, 550], [1755, 525]], label=False)
    flag("GND", [1755, 525], "down")
    w("3V3_AON", [r21_1, [1805, 625]], label=False)
    flag("3V3_AON", [1805, 625], "up")
    w("KEY_CROWN_SW", [e4, [1805, 495], r21_2], label=False)
    w("KEY_CROWN_SW", [[1805, 495], [1885, 495], c21_1], label=False)
    w("KEY_CROWN_SW", [[1885, 495], [2040, 495]], label=True)
    w("GND", [c21_2, [1885, 400]], label=False)
    flag("GND", [1885, 400], "down")

    # =========================================================================
    # MODULE 6: VOICE (MIC + ECM + NS4150B PA) & 0827 MOTOR DRIVER
    # =========================================================================
    # Mic sub-block
    c22_1, c22_2 = pt("C22", 1), pt("C22", 2)
    mk1, mk2, mk3, mk4 = [pt("MK1", i) for i in range(1, 5)]
    r22_1, r22_2 = pt("R22", 1), pt("R22", 2)
    j8_1, j8_2 = pt("J8", 1), pt("J8", 2)
    c23_1, c23_2 = pt("C23", 1), pt("C23", 2)

    w("MIC_BIAS", [mk1, [2275, 970], c22_1], label=False)
    w("MIC_BIAS", [[2275, 970], [2275, 1020], [2530, 1020], [2530, 940], r22_1], label=False)
    w("MIC_BIAS", [[2275, 1020], [2195, 1020]], label=True)
    w("GND", [c22_2, [2275, 875]], label=False)
    flag("GND", [2275, 875], "down")
    w("GND", [mk2, [2325, 960], [2325, 875]], label=False)
    flag("GND", [2325, 875], "down")
    w("GND", [mk3, [2490, 960], [2490, 875]], label=False)
    flag("GND", [2490, 875], "down")
    w("MIC_OUT", [mk4, [2620, 970], c23_1], label=True)
    w("MIC_OUT", [[2620, 970], [2620, 930], j8_1], label=False)
    w("MIC_OUT", [[2620, 930], [2620, 895], [2530, 895], r22_2], label=False)
    w("GND", [j8_2, [2675, 865]], label=False)
    flag("GND", [2675, 865], "down")
    w("MIC_ADC_IN", [c23_2, [2875, 970]], label=True)

    # NS4150B Class-D PA sub-block
    u6_1, u6_2, u6_3, u6_4, u6_5, u6_6, u6_7, u6_8 = [pt("U6", i) for i in range(1, 9)]
    r25_1, r25_2 = pt("R25", 1), pt("R25", 2)
    c26_1, c26_2 = pt("C26", 1), pt("C26", 2)
    c24_1, c24_2 = pt("C24", 1), pt("C24", 2)
    r23_1, r23_2 = pt("R23", 1), pt("R23", 2)
    c25_1, c25_2 = pt("C25", 1), pt("C25", 2)
    r24_1, r24_2 = pt("R24", 1), pt("R24", 2)
    c27_1, c27_2 = pt("C27", 1), pt("C27", 2)
    c28_1, c28_2 = pt("C28", 1), pt("C28", 2)
    c29_1, c29_2 = pt("C29", 1), pt("C29", 2)
    j7_1, j7_2 = pt("J7", 1), pt("J7", 2)

    w("PA_SHDN", [u6_1, [2515, 555], [2515, 665], [2315, 665], r25_1], label=False)
    w("PA_SHDN", [[2315, 665], [2210, 665]], label=True)
    w("GND", [r25_2, [2315, 580]], label=False)
    flag("GND", [2315, 580], "down")

    w("PA_BYP", [u6_2, [2475, 545], [2475, 645], [2415, 645], c26_1], label=True)
    w("GND", [c26_2, [2415, 550]], label=False)
    flag("GND", [2415, 550], "down")

    w("DAC_P", [c24_1, [2215, 505]], label=True)
    w("DAC_P_AC", [c24_2, r23_1], label=True)
    w("PA_INP", [r23_2, [2505, 505], [2505, 535], u6_3], label=True)

    w("DAC_N", [c25_1, [2215, 445]], label=True)
    w("DAC_N_AC", [c25_2, r24_1], label=True)
    w("PA_INN", [r24_2, [2525, 445], [2525, 525], u6_4], label=True)

    # NS4150B Right: 8:VoP(555), 7:GND(545), 6:VCC(535), 5:VON(525)
    w("SPK_P", [u6_8, [2755, 555], [2755, 585], j7_1], label=True)
    w("GND", [u6_7, [2725, 545], [2725, 625], [2775, 625], [2775, 605]], label=False)
    flag("GND", [2775, 605], "down")
    w("VBAT", [u6_6, [2810, 535], [2810, 510], c27_1], label=False)
    w("VBAT", [[2810, 510], [2890, 510], c28_1], label=False)
    w("VBAT", [[2890, 510], [2970, 510], c29_1], label=False)
    w("VBAT", [[2890, 510], [2890, 540]], label=False)
    flag("VBAT", [2890, 540], "up")
    w("GND", [c27_2, [2810, 420], [2890, 420]], label=False)
    w("GND", [c28_2, [2890, 420]], label=False)
    w("GND", [c29_2, [2970, 420], [2890, 420]], label=False)
    w("GND", [[2890, 420], [2890, 400]], label=False)
    flag("GND", [2890, 400], "down")
    w("SPK_N", [u6_5, [2735, 525], [2735, 360], [3050, 360], [3050, 545], j7_2], label=True)

    # 0827 ERM Motor Driver sub-block
    r26_1, r26_2 = pt("R26", 1), pt("R26", 2)
    r27_1, r27_2 = pt("R27", 1), pt("R27", 2)
    q1_1, q1_2, q1_3 = pt("Q1", 1), pt("Q1", 2), pt("Q1", 3)
    d2_1, d2_2 = pt("D2", 1), pt("D2", 2)
    j4_1, j4_2 = pt("J4", 1), pt("J4", 2)

    w("MOTOR_PWM", [r26_1, [2210, 215]], label=True)
    w("MOT_G", [r26_2, [2420, 215], r27_1], label=True)
    w("MOT_G", [[2420, 215], q1_1], label=False)
    w("GND", [r27_2, [2420, 110]], label=False)
    flag("GND", [2420, 110], "down")
    w("GND", [q1_2, [2525, 110]], label=False)
    flag("GND", [2525, 110], "down")
    w("MOT_N", [q1_3, [2525, 265], [2605, 265], d2_2], label=False)
    w("MOT_N", [[2605, 265], j4_2], label=True)
    w("VBAT", [d2_1, [2605, 305], [2605, 335]], label=False)
    w("VBAT", [[2605, 305], j4_1], label=False)
    flag("VBAT", [2605, 335], "up")

    # =========================================================================
    # MATHEMATICAL VERIFICATION (ZERO UNWIRED, ZERO SHORTS, ZERO AMBIGUITY!)
    # =========================================================================
    missing = []
    for ref, pmap in P.items():
        for num, p in pmap.items():
            if p["net"] and p["net"] != "NC" and (ref, num) not in connected:
                missing.append(f"{ref}.{num}({p['net']})")
    if missing:
        raise RuntimeError("Unwired non-NC pins: " + ", ".join(missing))

    def segs_of(wi):
        pts = wi["points"]
        return [(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1)]

    def pt_on_seg(px, py, s):
        x1, y1, x2, y2 = s
        if x1 == x2 == px and min(y1, y2) <= py <= max(y1, y2):
            return True
        if y1 == y2 == py and min(x1, x2) <= px <= max(x1, x2):
            return True
        return False

    all_segs = [(wi["net"], s) for wi in wires for s in segs_of(wi)]
    shorts = []
    for i in range(len(all_segs)):
        n1, s1 = all_segs[i]
        for j in range(i + 1, len(all_segs)):
            n2, s2 = all_segs[j]
            if n1 == n2:
                continue
            if (
                pt_on_seg(s1[0], s1[1], s2)
                or pt_on_seg(s1[2], s1[3], s2)
                or pt_on_seg(s2[0], s2[1], s1)
                or pt_on_seg(s2[2], s2[3], s1)
            ):
                shorts.append(f"{n1} {s1} touches {n2} {s2}")
            if s1[0] == s1[2] == s2[0] == s2[2]:
                if max(min(s1[1], s1[3]), min(s2[1], s2[3])) <= min(max(s1[1], s1[3]), max(s2[1], s2[3])):
                    shorts.append(f"{n1} {s1} overlaps {n2} {s2}")
            if s1[1] == s1[3] == s2[1] == s2[3]:
                if max(min(s1[0], s1[2]), min(s2[0], s2[2])) <= min(max(s1[0], s1[2]), max(s2[0], s2[2])):
                    shorts.append(f"{n1} {s1} overlaps {n2} {s2}")
    if shorts:
        raise RuntimeError("Cross-net short/overlap:\n  " + "\n  ".join(shorts[:20]))

    adj = defaultdict(set)
    decl = defaultdict(set)
    for wi in wires:
        pts = [(p[0], p[1]) for p in wi["points"]]
        for a, b in zip(pts, pts[1:]):
            adj[a].add(b)
            adj[b].add(a)
        if wi.get("label", True):
            for pxy in pts:
                decl[pxy].add(wi["net"])
    for fl in flags:
        xy = (fl["at"][0], fl["at"][1])
        if xy not in adj:
            raise RuntimeError(f"Flag {fl['net']} at {xy} does not touch wire!")
        decl[xy].add(fl["net"])

    vis = set()
    for node in list(adj.keys()):
        if node in vis:
            continue
        q = deque([node])
        comp = []
        vis.add(node)
        while q:
            u = q.popleft()
            comp.append(u)
            for v in adj[u]:
                if v not in vis:
                    vis.add(v)
                    q.append(v)
        ds = set()
        for u in comp:
            ds |= decl.get(u, set())
        if len(ds) != 1:
            raise RuntimeError(f"Wire island at {node} has invalid net decls: {ds}")

    return wires, flags


def main() -> None:
    design = make_base_design()
    if "--init-parts" in sys.argv:
        DESIGN_PATH.write_text(json.dumps(design, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"OK: Wrote {DESIGN_PATH} parts skeleton ({len(design['parts'])} parts)")
        return

    geom = json.loads(GEOM_PATH.read_text(encoding="utf-8"))
    part_nets: dict[str, dict[str, str]] = {}
    for p in design["parts"]:
        if p.get("units"):
            for u in p["units"]:
                part_nets[f"{p['id']}{u['id']}"] = u["pins"]
        else:
            part_nets[p["id"]] = p["pins"]
    geom_by_ref = {p["ref"]: p for p in geom["parts"]}

    P: dict[str, dict[str, dict]] = {}
    for ref, (cx, cy, rot) in SCH_PLACE.items():
        gp = geom_by_ref[ref]
        P[ref] = {}
        for sp in gp["pins"]:
            rx, ry = rot_pt(sp["at"][0], sp["at"][1], rot)
            P[ref][str(sp["num"])] = {
                "x": cx + rx,
                "y": cy + ry,
                "net": part_nets.get(ref, {}).get(str(sp["num"]), ""),
                "name": sp.get("name", ""),
            }

    wires, flags = build_wires_and_flags(P)
    design["sch"] = {
        "place": SCH_PLACE,
        "frames": SCH_FRAMES,
        "wires": wires,
        "flags": flags,
    }
    design["pcb"] = {
        "place": make_init_pcb_place(design["parts"]),
        "mode": "routed",
        "tracks": [],
        "vias": [],
    }
    DESIGN_PATH.write_text(json.dumps(design, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OK: Generated complete v2 design.json ({len(design['parts'])} parts, {len(SCH_PLACE)} sch units, {len(wires)} wires, {len(flags)} flags)")


if __name__ == "__main__":
    main()
