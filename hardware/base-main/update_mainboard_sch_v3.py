#!/usr/bin/env python3
"""
Reproducible Mainboard (Dyad_V1_Base_Main v3) Schematic Layout, Zero-Overlap
Net-Label Optimization, and Chinese Engineering Annotation Generator.

Features:
  1. Preserves all embedded SYMBOL/FOOTPRINT/DEVICE docs and every existing
     COMPONENT's id / Unique ID / Device / Footprint / Supplier Part so
     PCB1.epcb2 (4-layer 0-DRC routed board) stays 100% synchronized.
  2. Preserves all 19 NO_CONNECT (NC) pin markers at updated pin coordinates
     and snaps every wire/flag coordinate strictly to the 5-unit schematic grid
     so JLCEDA Pro live schematic DRC achieves 0 errors & 0 warnings.
  3. Expands sheet P1 to spacious A2 canvas (2360 x 1656) with 4 clean module
     frames, header banners, and crisp Chinese module & IC/circuit note cards.
  4. Eliminates ALL net-label overlaps:
     - Omits redundant ATTR(NET) on power/GND wires already attached to power
       flags and on secondary branches touching a primary labeled wire.
     - Uses horizontal-only (rotation=0) signal labels placed on clean outward
       stubs well clear of pin numbers, pin names, IC borders, and passives.
     - Uses staircase horizontal fan-out for U1 bottom pins (zero vertical crush).
     - Displays real passive Values (10k, 4.7k, 100nF, 1M, ...) instead of
       generic RES/CAP while keeping BOM/netlist properties untouched.
  5. Mathematically verifies 100% pin connectivity, connected-component net
     determinism, 5-unit grid compliance, and zero cross-net wire contact;
     synchronizes design.json with P1.esch2.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DESIGN_PATH = BASE_DIR / "design.json"
SCH_PATH = BASE_DIR / "project" / "sch" / "Schematic1" / "P1.esch2"

SHEET_W = 2360
SHEET_H = 1656

_id_seq = 0


def next_id(seed: str) -> str:
    global _id_seq
    _id_seq += 1
    return hashlib.sha256(f"dyad-main-sch-v3-r2:{_id_seq}:{seed}".encode()).hexdigest()[:16]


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


def num_clean(v: float) -> int | float:
    if abs(v - round(v)) < 1e-6:
        return int(round(v))
    return round(v, 3)


def parse_esch2(path: Path) -> tuple[list[str], list[tuple[dict, dict | None]], dict[str, dict]]:
    """Split P1.esch2 into embedded-doc prefix lines, SCH_PAGE records, and parsed SYMBOL geometry."""
    raw_lines = path.read_text(encoding="utf-8").splitlines()
    sch_head_idx = -1
    for i, line in enumerate(raw_lines):
        if "||" not in line:
            continue
        h_s, b_s = line.split("||", 1)
        h = json.loads(h_s)
        if h.get("type") == "DOCHEAD":
            b = json.loads(b_s.rstrip("|"))
            if b.get("docType") == "SCH_PAGE":
                sch_head_idx = i
    if sch_head_idx < 0:
        raise RuntimeError("No SCH_PAGE DOCHEAD found in P1.esch2")

    prefix_lines = raw_lines[:sch_head_idx]
    sch_raw = raw_lines[sch_head_idx:]

    docs: list[list[tuple[dict, dict | None]]] = []
    cur: list[tuple[dict, dict | None]] = []
    for l in prefix_lines:
        if "||" not in l:
            continue
        h_s, b_s = l.split("||", 1)
        h = json.loads(h_s)
        b_str = b_s.rstrip("|")
        b = json.loads(b_str) if b_str else None
        if h["type"] == "DOCHEAD":
            if cur:
                docs.append(cur)
            cur = [(h, b)]
        else:
            cur.append((h, b))
    if cur:
        docs.append(cur)

    sym_info: dict[str, dict] = {}
    for doc in docs:
        dh = doc[0][1]
        if dh and dh.get("docType") == "SYMBOL":
            suuid = dh["uuid"]
            title = ""
            bbox = None
            pins_raw = []
            pin_attrs: dict[str, dict[str, Any]] = {}
            for h, b in doc[1:]:
                if not b:
                    continue
                if h["type"] == "META":
                    title = b.get("title", "")
                elif h["type"] == "PART":
                    bbox = b.get("BBOX")
                elif h["type"] == "PIN":
                    pins_raw.append((h["id"], b["x"], b["y"], b["length"], b["rotation"]))
                elif h["type"] == "ATTR" and b.get("parentId"):
                    pin_attrs.setdefault(b["parentId"], {})[b["key"]] = b["value"]
            pins_map = {}
            for pid, px, py, plen, prot in pins_raw:
                pnum = str(pin_attrs.get(pid, {}).get("Pin Number", ""))
                pname = str(pin_attrs.get(pid, {}).get("Pin Name", ""))
                pins_map[pnum] = {
                    "pinId": pid,
                    "local": (px, py),
                    "len": plen,
                    "rot": prot,
                    "name": pname,
                }
            sym_info[suuid] = {"title": title, "bbox": bbox, "pins": pins_map}

    sch_records: list[tuple[dict, dict | None]] = []
    for l in sch_raw:
        if "||" not in l:
            continue
        h_s, b_s = l.split("||", 1)
        h = json.loads(h_s)
        b_str = b_s.rstrip("|")
        b = json.loads(b_str) if b_str else None
        sch_records.append((h, b))

    return prefix_lines, sch_records, sym_info


# ---------------------------------------------------------------------------
# 1. Explicit Schematic Component Placement (46 parts on 2360 x 1656 A2 sheet)
#    All placements chosen so EVERY pin tip lands on the 5-unit schematic grid!
# ---------------------------------------------------------------------------
PLACE: dict[str, tuple[int, int, int]] = {
    # --- Module 1: Power, Symmetric 3-Pin Charging, LiPo & 3.3V LDO ---
    "J1": (110, 1340, 0),
    "D1": (240, 1320, 270),
    "C6": (320, 1320, 270),
    "R3": (240, 1140, 270),
    "R4": (240, 1040, 270),
    "U2": (570, 1330, 0),
    "R2": (720, 1310, 270),
    "C7": (800, 1330, 270),
    "J2": (940, 1340, 180),      # rot=180 -> Pin1 VBAT top-left, Pin2 GND bot-left (zero cross)
    "R5": (1025, 1340, 270),
    "R6": (1025, 1240, 270),
    "C8": (1105, 1240, 270),
    "C9": (540, 975, 270),
    "U3": (670, 985, 0),
    "C10": (790, 975, 270),

    # --- Module 2: MCU E73-2G4M08S1C, 32.768kHz XTAL, Reset & Debug ---
    "U1": (1570, 1245, 0),
    "Y1": (1320, 965, 0),
    "C1": (1235, 915, 270),
    "C2": (1405, 915, 270),
    "C3": (1910, 1375, 270),
    "C4": (1990, 1375, 270),
    "R1": (2100, 1390, 270),
    "C5": (2210, 1330, 270),
    "J5": (2200, 1140, 0),
    "J6": (2200, 990, 0),

    # --- Module 3: IMU BMI270, Baro SPA06-003, 8MB Flash, Hall ---
    "U4": (250, 600, 0),
    "C11": (450, 575, 270),
    "U5": (670, 600, 0),
    "C12": (815, 585, 270),
    "R7": (950, 615, 270),
    "R8": (1030, 615, 270),
    "R9": (125, 325, 270),
    "U6": (305, 270, 0),
    "C13": (500, 255, 270),
    "U7": (850, 270, 0),
    "C14": (975, 270, 270),

    # --- Module 4: Opt-8P FPC, Haptic Motor Driver & Micro-Glow LED ---
    "J3": (1320, 480, 180),
    "R10": (1490, 580, 270),
    "R11": (1560, 580, 270),
    "J4": (2010, 580, 180),      # rot=180 -> Pin1 VBAT top-right, Pin2 MOTOR_LOW bot-right
    "D2": (2165, 580, 270),
    "Q1": (2065, 455, 0),
    "R12": (1885, 455, 0),
    "R13": (1975, 405, 270),
    "R14": (1920, 265, 0),
    "LED1": (2065, 260, 180),    # rot=180 -> Pin1 Anode left (facing R14), Pin2 Cathode right
}

CUSTOM_COMP_LABELS: dict[str, dict[str, Any]] = {
    "U1": {
        "des_xy": (1460, 1353), "des_align": "LEFT_BOTTOM", "des_fs": 9.5,
        "name_xy": (1495, 1353), "name_align": "LEFT_BOTTOM", "name_fs": 9.5,
    },
    "U2": {
        "des_xy": (530, 1368), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (555, 1368), "name_align": "LEFT_BOTTOM", "name_fs": 8.5,
    },
    "U3": {
        "des_xy": (640, 1013), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (640, 950), "name_align": "LEFT_BOTTOM", "name_fs": 8.5,
    },
    "U4": {
        "des_xy": (215, 646), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (215, 545), "name_align": "LEFT_BOTTOM", "name_fs": 8.5,
    },
    "U5": {
        "des_xy": (635, 632), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (635, 560), "name_align": "LEFT_BOTTOM", "name_fs": 8.5,
    },
    "U6": {
        "des_xy": (260, 307), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (260, 224), "name_align": "LEFT_BOTTOM", "name_fs": 8.5,
    },
    "U7": {
        "des_xy": (835, 296), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (835, 234), "name_align": "LEFT_BOTTOM", "name_fs": 8.5,
    },
    "J1": {
        "des_xy": (98, 1375), "des_align": "LEFT_BOTTOM", "des_fs": 8.0,
        "name_xy": (78, 1296), "name_align": "LEFT_BOTTOM", "name_fs": 7.5,
    },
    "J2": {
        "des_xy": (930, 1366), "des_align": "LEFT_BOTTOM", "des_fs": 8.0,
        "name_xy": (920, 1306), "name_align": "LEFT_BOTTOM", "name_fs": 7.5,
    },
    "J3": {
        "des_xy": (1296, 532), "des_align": "LEFT_BOTTOM", "des_fs": 8.0,
        "name_xy": (1318, 532), "name_align": "LEFT_BOTTOM", "name_fs": 7.5,
    },
    "J4": {
        "des_xy": (1998, 606), "des_align": "LEFT_BOTTOM", "des_fs": 8.0,
        "name_xy": (1985, 546), "name_align": "LEFT_BOTTOM", "name_fs": 7.5,
    },
    "J5": {
        "des_xy": (2160, 1176), "des_align": "LEFT_BOTTOM", "des_fs": 8.0,
        "name_xy": (2184, 1176), "name_align": "LEFT_BOTTOM", "name_fs": 7.5,
    },
    "J6": {
        "des_xy": (2190, 1016), "des_align": "LEFT_BOTTOM", "des_fs": 8.0,
        "name_xy": (2185, 956), "name_align": "LEFT_BOTTOM", "name_fs": 7.5,
    },
    "Y1": {
        "des_xy": (1320, 978), "des_align": "CENTER_BOTTOM", "des_fs": 8.0,
        "name_xy": (1320, 945), "name_align": "CENTER_BOTTOM", "name_fs": 7.5,
    },
    "Q1": {
        "des_xy": (2096, 460), "des_align": "LEFT_BOTTOM", "des_fs": 8.0,
        "name_xy": (2096, 448), "name_align": "LEFT_BOTTOM", "name_fs": 7.5,
    },
    "D1": {
        "des_xy": (258, 1323), "des_align": "LEFT_BOTTOM", "des_fs": 7.5,
        "name_xy": (258, 1312), "name_align": "LEFT_BOTTOM", "name_fs": 7.0,
    },
    "D2": {
        "des_xy": (2180, 583), "des_align": "LEFT_BOTTOM", "des_fs": 7.5,
        "name_xy": (2180, 572), "name_align": "LEFT_BOTTOM", "name_fs": 7.0,
    },
    "LED1": {
        "des_xy": (2065, 282), "des_align": "CENTER_BOTTOM", "des_fs": 8.0,
        "name_xy": (2065, 232), "name_align": "CENTER_BOTTOM", "name_fs": 7.5,
    },
}


# ---------------------------------------------------------------------------
# 2. Module Frames, Header Bands & Auto-Sized Chinese Note Cards
# ---------------------------------------------------------------------------
FRAMES = {
    "1": [45, 825, 1165, 1540],
    "2": [1205, 825, 2315, 1540],
    "3": [45, 45, 1165, 785],
    "4": [1205, 45, 2315, 785],
}

BLOCK_META = {
    "1": {
        "title": "1_POWER_AND_3PIN_CHARGING",
        "zh_title": "模块一：对称 3-Pin 磁吸充电入口、锂电充电与 3.3V 低功耗电源（1_POWER_AND_3PIN_CHARGING）",
        "desc": "功能：5V 防反接/TVS 入口 → TP4057 100mA 线性充 → 锂电采样 → RT9080-33 3.3V LDO ｜ 供电域：5V_IN → VBAT → VDD_3V3",
        "desc2": "对外信号：VBUS_DET (P0.07 充电座检测) · CHRG_STAT# (P0.26 充电状态低有效) · VBAT_ADC (P0.04/AIN2 电池分压采样)",
    },
    "2": {
        "title": "2_MCU_NRF52840_AND_INTERNAL_DEBUG",
        "zh_title": "模块二：nRF52840 BLE 主控模组、32.768kHz 晶振与内部调试口（2_MCU_NRF52840_AND_INTERNAL_DEBUG）",
        "desc": "功能：E73-2G4M08S1C 主控核心 (Normal Mode 3.3V)、外部 32.768kHz 时钟、复位滤波及底面 0mm 裸铜 SWD/USB 调试测试点",
        "desc2": "外设总线：TWIM0 (I2C0 运动/气压) · TWIM1 (I2C1 光学子板) · SPIM2 (8MB Flash，避开 TWIM1 冲突) · 供电：VDD_3V3 (DCH=NC)",
    },
    "3": {
        "title": "3_IMU_BARO_FLASH_HALL",
        "zh_title": "模块三：6 轴 IMU、气压高度计、8MB SPI Flash 与全极性霍尔（3_IMU_BARO_FLASH_HALL）",
        "desc": "功能：I2C0 运动/气压双传感 (BMI270 + SPA06-003) + SPIM2 8MB 离线数据存储 (W25Q64JVXGIQ) + 屏幕合体霍尔检测 (DRV5032FA)",
        "desc2": "供电域：统一 VDD_3V3 (每颗 IC 独立 100nF 就近退耦) ｜ 接口信号：I2C0 (400kHz, 4.7kΩ上拉) · SPIM2 (8MHz) · IMU_INT1 · HALL_DET#",
    },
    "4": {
        "title": "4_OPT8P_HAPTIC_STATUS_LED",
        "zh_title": "模块四：8-Pin 光学子板接口、0827 震动马达驱动与侧壁微光灯（4_OPT8P_HAPTIC_STATUS_LED）",
        "desc": "功能：Dyad-OPT-8P 翻盖 FPC 扩展口 (I2C1 + 双电源) + AO3400A 马达低边 PWM 驱动与续流保护 + 侧壁微光状态指示灯",
        "desc2": "供电域：VBAT (马达/子板预留) · VDD_3V3 (I2C1 上拉/子板主供/微光灯) ｜ 控制信号：I2C1 · OPT_PWR_EN/INT/RST · MOTOR_PWM · STATUS_LED",
    },
}

# Note cards: (x1, y_top, x2, title, lines) — bottom y1 is auto-sized snugly!
NOTE_CARDS: list[tuple[int, int, int, str, list[str]]] = [
    # --- Module 1 ---
    (
        65, 965, 420,
        "【J1 / D1 / R3-R4】磁吸充电入口、TVS 防护与 VBUS 检测",
        [
            "• J1: [GND]-[5V_IN]-[GND] 对称 3-Pin 裸铜盘，正反盲插防反接",
            "• D1: SMF5.0A (C193402) 5V 单向 TVS；C6=1µF 入口高频滤波",
            "• R3/R4 (100kΩ/100kΩ): 5V 分压至 2.5V → VBUS_DET (P0.07)",
            "• 单向充电隔离，拔离充电座后底壳触点残压 <50mV 零反灌",
        ],
    ),
    (
        435, 1215, 815,
        "【U2】TP4057-42-SOT26-R (C12044) 锂电线性充电 IC",
        [
            "• 编程电阻 R2=10kΩ ±1% (C25744) → 恒流 ~100mA (约 1.4h 充满)",
            "• 适配首选 501420 (95-135mAh) / 兼容 401420 (75-110mAh) + 1S PCM",
            "• CHRG#(Pin1)→P0.26 (低电平=充电中)；STDBY(Pin5)=NC；C7=10µF",
            "• 散热：Pin2 经 3×散热过孔直连 L15 地平面，布局远离 -X 电池仓",
        ],
    ),
    (
        835, 1170, 1148,
        "【J2 / R5-R6-C8】锂电焊盘与超低漏电电压采样",
        [
            "• J2: 顶面 2-Pin 锂电焊线盘 (VBAT / GND)",
            "• R5/R6 (1MΩ/1MΩ) + C8 (100nF): 静态漏电 <2µA",
            "• VBAT_ADC = VBAT/2 → P0.04 (AIN2) 每 60s 采样",
        ],
    ),
    (
        850, 1025, 1148,
        "【U3】RT9080-33GJ5 (C841192) 3.3V 低功耗 LDO",
        [
            "• 输入 VBAT (3.0~4.2V) → 稳压输出 VDD_3V3 (3.3V)",
            "• 超低静态电流 Iq=2µA (续航核心，严禁换 1117)",
            "• EN(Pin3) 接 VBAT 常开；NC(Pin4) 悬空",
            "• C9=1µF 输入滤波，C10=4.7µF 输出稳压",
            "• 全板主控/传感器/Flash/光学子板共用 3.3V 域",
        ],
    ),

    # --- Module 2 ---
    (
        1218, 1458, 1420,
        "【U1】E73-2G4M08S1C (C356849)",
        [
            "nRF52840 BLE 5.3 蓝牙主控模组",
            "• 供电: Normal Voltage Mode",
            "  VCC=VDH=3.3V，DCH(Pin25)=NC",
            "  VBS(Pin27)=5V_IN (内部 USB)",
            "• 总线: TWIM0(I2C0)+TWIM1(I2C1)",
            "  +SPIM2(Flash，避 TWIM1 冲突)",
            "• +X 5.5mm 陶瓷天线四层净空",
        ],
    ),
    (
        1865, 1275, 2295,
        "【C3/C4 & R1/C5】主控供电退耦与复位 RC 滤波",
        [
            "• C3 (10µF) + C4 (100nF): 紧贴 U1 供电脚吸收 BLE 射频发射脉冲电流",
            "• R1 (10kΩ) 上拉 + C5 (100nF) 滤波: nRESET (P0.18) 防上电毛刺，引至 J5",
        ],
    ),
    (
        1465, 950, 1815,
        "【Y1 / C1-C2】32.768kHz 低速外部晶振 (LFXO)",
        [
            "• Y1: Q13FC1350000400 (C32346), 标称负载 CL=12.5pF",
            "• C1/C2 = 2×20pF (C1554): (20×20)/(20+20)+2.5pF = 12.5pF",
            "• 供 Zephyr RTC 与 BLE 深度休眠精准时钟 (整机待机 <30µA)",
        ],
    ),
    (
        1835, 940, 2295,
        "【J5 / J6】底面 L2 0.00mm 裸铜烧录与 USB 测试点（免焊排针）",
        [
            "• J5: 1.27mm 6-Pin SWD 烧录夹测试盘 (3V3/GND/SWDIO/SWDCLK/nRESET/5V)",
            "• J6: 1.27mm 2-Pin USB D+/D- 内部调试测试盘 (配合 VBS=5V_IN)",
            "• 均置于底面 L2 并避开下方 0827 马达，保 100% 顶面单面贴片工艺",
        ],
    ),

    # --- Module 3 ---
    (
        65, 515, 465,
        "【U4】BMI270 (C2836813) 6 轴超低功耗 IMU",
        [
            "• I2C0 地址 0x68 (SDO=GND, CSB=3V3 选 I2C 模式，400kHz)",
            "• INT1→P0.12 (计步/抬腕/运动中断唤醒)；C11=100nF 紧贴退耦",
            "• ASDX/ASCX/OSDO/OCSB/INT2 辅助接口未使用，规范标 NC",
        ],
    ),
    (
        495, 515, 865,
        "【U5】SPA06-003 (C30589048) 高精度气压高度计",
        [
            "• I2C0 地址 0x77 (SDO=3V3, CSB=3V3 选 I2C 模式)",
            "• 寄存器兼容 SPL06-001，支持爬楼/海拔气压高精度检测",
            "• VDD/VDDIO 共接 3.3V，C12=100nF 就近滤波去耦",
        ],
    ),
    (
        895, 515, 1148,
        "【R7 / R8】I2C0 总线上拉网络",
        [
            "• R7/R8: 4.7kΩ 0402 上拉至 VDD_3V3",
            "• 供 BMI270 (0x68) + SPA06-003 (0x77)",
            "• 挂接 nRF52840 TWIM0 (P0.06/P0.08)",
        ],
    ),
    (
        65, 175, 595,
        "【U6】W25Q64JVXGIQ (C2940195) 8MB SPI NOR Flash（超薄 XSON-8 4×4mm）",
        [
            "• 64Mbit (8MB) 离线数据存储，JEDEC ID: 0xEF 40 17；底部散热焊盘 EP(Pin9) 接地",
            "• 挂接 nRF52840 SPIM2 @8MHz (P0.13/15/20/24)，彻底避开 TWIM1 基址冲突",
            "• R9 (100kΩ) 上拉 FLASH_CS# 防上电误写；WP#(IO2)/HOLD#(IO3) 接 VDD_3V3",
            "• C13 (100nF) 紧贴 VCC(Pin8) 去耦，抑制擦写编程瞬间电流尖峰",
        ],
    ),
    (
        635, 175, 1148,
        "【U7】DRV5032FADBZR (C140921) 超低功耗全极性霍尔开关",
        [
            "• 静态功耗仅 1.6µA (20Hz 采样)，全极性响应不挑磁铁 N/S 极",
            "• HALL_DET#→P0.02 (低电平=可拆屏幕模块合体在位，支持 0°/180° 盲贴)",
            "• PCB 位于底座磁铁对称零点轴 (+0.13,-8.52)mm，消除自身底壳磁铁误触发",
            "• C14 (100nF) 就近供电退耦，提升磁吸合体瞬态抗干扰能力",
        ],
    ),

    # --- Module 4 ---
    (
        1225, 330, 1660,
        "【J3 / R10-R11】Dyad-OPT-8P 光学/皮温子板接口与 I2C1 上拉",
        [
            "• J3: 广濑 FH34SRJ-8S-0.5SH(50) (C88372) 0.5mm 8P 双触点翻盖 FPC",
            "  高度仅 1.00mm，耐 260°C LCP 塑壳，顶面 +Y 边直通子板排线槽",
            "• R10/R11 (4.7kΩ) 为独立 TWIM1 (I2C1, P1.02/P1.04) 400kHz 上拉",
            "• EVT-1 子板配置：EM7028 绿光 PPG 心率 (0x24) + TMP117 皮温 (0x48)",
            "• 预留 Pin2(VBAT) / Pin4(OPT_PWR_EN) / Pin8(OPT_RST) 升级通道，",
            "  支持 EVT-2 无缝替换为 MAX86141 + MAX32664C 高精度血氧子板",
            "• Pin0 金属安装脚实接 GND，增强屏蔽与 ESD 防护",
        ],
    ),
    (
        1685, 675, 1965,
        "【Q1 / D2 / J4】0827 震动马达低边驱动",
        [
            "• Q1: AO3400A (C20917) N-MOS (30V 5.7A)",
            "• D2: 1N5819WS (C191023) 肖特基续流保护，",
            "  吸收马达感性关断反电动势尖峰",
            "• R12 (100Ω) 栅极限流抑制振铃；",
            "  R13 (100kΩ) 下拉防止上电/复位误震",
            "• J4: 0827 马达底面裸铜盘，VBAT 直驱",
            "• MOTOR_PWM ← nRF52840 P0.22",
        ],
    ),
    (
        1715, 180, 2295,
        "【LED1 / R14】+Y 侧壁微光状态指示灯",
        [
            "• LED1: KT-0603W (C2290) 暖白 0603 贴片 LED，配 R14 (1kΩ) 限流约 0.5mA 柔和微光",
            "• PCB 位于 (+5.72, +8.96)mm 正对 +Y 侧壁导光孔，夜间提示不刺眼且极省电",
            "• 控制脚: STATUS_LED ← nRF52840 P0.17 (高电平点亮，休眠时关断)",
        ],
    ),
]


def build_wires_and_flags(P: dict[str, dict[str, dict]]) -> tuple[list[dict], list[dict]]:
    """
    Build all wires (strictly on 5-unit schematic grid!) and power flags.
    label=False omits ATTR(NET) completely (inheriting net from touching power flag or labeled wire).
    """
    wires: list[dict] = []
    flags: list[dict] = []
    connected: set[tuple[str, str]] = set()

    def pt(ref: str, num: int | str) -> list[int]:
        snum = str(num)
        p = P[ref][snum]
        connected.add((ref, snum))
        x, y = int(round(p["x"])), int(round(p["y"]))
        if x % 5 != 0 or y % 5 != 0:
            raise RuntimeError(f"Pin {ref}.{snum} at ({x},{y}) is not on 5-unit grid!")
        return [x, y]

    def w(
        net: str,
        pts: list[list[int]],
        label: bool = False,
        label_xy: tuple[float, float] | None = None,
        align: str = "CENTER_BOTTOM",
        fs: float = 7.5,
    ) -> None:
        clean = [[int(pts[0][0]), int(pts[0][1])]]
        for p in pts[1:]:
            cx, cy = int(p[0]), int(p[1])
            if cx != clean[-1][0] or cy != clean[-1][1]:
                clean.append([cx, cy])
        if len(clean) < 2:
            return
        for cx, cy in clean:
            if cx % 5 != 0 or cy % 5 != 0:
                raise RuntimeError(f"Off-grid wire vertex on {net}: ({cx},{cy}) (must be multiple of 5)")
        for a, b in zip(clean, clean[1:]):
            if a[0] != b[0] and a[1] != b[1]:
                raise RuntimeError(f"Non-orthogonal wire on {net}: {a} -> {b}")
        wires.append(
            {
                "net": net,
                "points": clean,
                "label": label,
                "label_xy": [num_clean(label_xy[0]), num_clean(label_xy[1])] if label_xy else None,
                "label_align": align,
                "label_fs": fs,
            }
        )

    def flag(net: str, at: list[int], kind: str) -> None:
        x, y = int(at[0]), int(at[1])
        if x % 5 != 0 or y % 5 != 0:
            raise RuntimeError(f"Off-grid power flag {net} at ({x},{y})")
        flags.append({"net": net, "at": [x, y], "kind": kind})

    # =========================================================================
    # MODULE 1: POWER & SYMMETRIC 3-PIN CHARGING
    # =========================================================================
    j1_1, j1_2, j1_3 = pt("J1", 1), pt("J1", 2), pt("J1", 3)
    d1_1, d1_2 = pt("D1", 1), pt("D1", 2)
    c6_1, c6_2 = pt("C6", 1), pt("C6", 2)
    w("5V_IN", [j1_2, d1_1], label=False)
    w("5V_IN", [d1_1, c6_1], label=False)
    w("5V_IN", [c6_1, [320, 1390]], label=False)
    flag("5V_IN", [320, 1390], "up")
    w("GND", [j1_1, [165, 1320], [165, 1275]], label=False)
    w("GND", [j1_3, [165, 1360], [165, 1320]], label=False)
    flag("GND", [165, 1275], "down")
    w("GND", [d1_2, [240, 1275]], label=False)
    flag("GND", [240, 1275], "down")
    w("GND", [c6_2, [320, 1275]], label=False)
    flag("GND", [320, 1275], "down")

    # R3/R4 VBUS_DET 100k/100k divider
    r3_1, r3_2 = pt("R3", 1), pt("R3", 2)
    r4_1, r4_2 = pt("R4", 1), pt("R4", 2)
    w("5V_IN", [r3_1, [240, 1190]], label=False)
    flag("5V_IN", [240, 1190], "up")
    w("VBUS_DET", [r3_2, [240, 1090], r4_1], label=False)
    w("VBUS_DET", [[240, 1090], [350, 1090]], label=True, label_xy=(260, 1092), align="LEFT_BOTTOM")
    w("GND", [r4_2, [240, 995]], label=False)
    flag("GND", [240, 995], "down")

    # U2 (TP4057-42) + R2 (10k) + C7 (10uF)
    u2_1, u2_2, u2_3, u2_4, u2_6 = pt("U2", 1), pt("U2", 2), pt("U2", 3), pt("U2", 4), pt("U2", 6)
    r2_1, r2_2 = pt("R2", 1), pt("R2", 2)
    c7_1, c7_2 = pt("C7", 1), pt("C7", 2)
    w("CHRG_STAT#", [u2_1, [405, 1350]], label=True, label_xy=(492, 1352), align="RIGHT_BOTTOM")
    w("GND", [u2_2, [485, 1330], [485, 1255]], label=False)
    flag("GND", [485, 1255], "down")
    w("VBAT", [u2_3, [455, 1310], [455, 1275], [420, 1275], [420, 1295]], label=False)
    flag("VBAT", [420, 1295], "up")
    w("5V_IN", [u2_4, [660, 1310], [660, 1250], [620, 1250], [620, 1270]], label=False)
    flag("5V_IN", [620, 1270], "up")
    w("CHG_PROG", [u2_6, [720, 1350], r2_1], label=True, label_xy=(675, 1352), align="CENTER_BOTTOM")
    w("GND", [r2_2, [720, 1255]], label=False)
    flag("GND", [720, 1255], "down")
    w("VBAT", [c7_1, [800, 1390]], label=False)
    flag("VBAT", [800, 1390], "up")
    w("GND", [c7_2, [800, 1275]], label=False)
    flag("GND", [800, 1275], "down")

    # J2 (rot=180: Pin1 VBAT at [920,1350], Pin2 GND at [920,1330]) + R5/R6/C8
    j2_1, j2_2 = pt("J2", 1), pt("J2", 2)
    r5_1, r5_2 = pt("R5", 1), pt("R5", 2)
    r6_1, r6_2 = pt("R6", 1), pt("R6", 2)
    c8_1, c8_2 = pt("C8", 1), pt("C8", 2)
    w("VBAT", [j2_1, [885, 1350], [885, 1390]], label=False)
    flag("VBAT", [885, 1390], "up")
    w("GND", [j2_2, [885, 1330], [885, 1275]], label=False)
    flag("GND", [885, 1275], "down")
    w("VBAT", [r5_1, [1025, 1390]], label=False)
    flag("VBAT", [1025, 1390], "up")
    w("VBAT_ADC", [r5_2, [1025, 1290], r6_1], label=False)
    w("VBAT_ADC", [[1025, 1290], [1105, 1290], c8_1], label=True, label_xy=(1065, 1292), align="CENTER_BOTTOM")
    w("GND", [r6_2, [1025, 1195]], label=False)
    flag("GND", [1025, 1195], "down")
    w("GND", [c8_2, [1105, 1195]], label=False)
    flag("GND", [1105, 1195], "down")

    # U3 (RT9080-33GJ5) + C9 (1uF) + C10 (4.7uF) — all vertices on 5-unit grid!
    u3_1, u3_2, u3_3, u3_5 = pt("U3", 1), pt("U3", 2), pt("U3", 3), pt("U3", 5)
    c9_1, c9_2 = pt("C9", 1), pt("C9", 2)
    c10_1, c10_2 = pt("C10", 1), pt("C10", 2)
    w("VBAT", [c9_1, [595, 995]], label=False)
    w("VBAT", [[595, 995], u3_1], label=False)
    w("VBAT", [u3_3, [595, 975], [595, 995]], label=False)
    w("VBAT", [c9_1, [540, 1030]], label=False)
    flag("VBAT", [540, 1030], "up")
    w("GND", [c9_2, [540, 925]], label=False)
    flag("GND", [540, 925], "down")
    w("GND", [u3_2, [610, 985], [610, 925]], label=False)
    flag("GND", [610, 925], "down")
    w("VDD_3V3", [u3_5, c10_1], label=False)
    w("VDD_3V3", [c10_1, [790, 1030]], label=False)
    flag("VDD_3V3", [790, 1030], "up")
    w("GND", [c10_2, [790, 925]], label=False)
    flag("GND", [790, 925], "down")

    # =========================================================================
    # MODULE 2: MCU E73-2G4M08S1C + 32.768kHz XTAL + RESET + DEBUG
    # =========================================================================
    # U1 at (1570, 1245): left pins at x=1450, bottom pins at y=1145, right pins at x=1685
    u1_5, u1_7 = pt("U1", 5), pt("U1", 7)
    w("GND", [u1_5, [1415, 1255], [1415, 1205]], label=False)
    flag("GND", [1415, 1205], "down")
    w("HALL_DET#", [u1_7, [1315, 1235]], label=True, label_xy=(1402, 1237), align="RIGHT_BOTTOM")

    # U1 bottom pins: Staircase horizontal fan-out on exact 15-unit pitch (ALL multiples of 5!)
    left_fan = [
        (11, 1125),
        (12, 1110),
        (13, 1095),
        (14, 1080),
        (16, 1065),
        (17, 1050),
        (18, 1035),
    ]
    for pnum, y_row in left_fan:
        net = P["U1"][str(pnum)]["net"]
        x, y = pt("U1", pnum)
        w(net, [[x, y], [x, y_row], [1370, y_row]], label=True, label_xy=(1455, y_row + 1.5), align="RIGHT_BOTTOM", fs=7.0)

    # Right-fanning signals on bottom: Pin 22 (VBUS_DET) & Pin 20 (IMU_INT1)
    u1_22 = pt("U1", 22)
    w("VBUS_DET", [u1_22, [u1_22[0], 1120], [1750, 1120]], label=True, label_xy=(1650, 1121.5), align="LEFT_BOTTOM", fs=7.0)
    u1_20 = pt("U1", 20)
    w("IMU_INT1", [u1_20, [u1_20[0], 1100], [1750, 1100]], label=True, label_xy=(1650, 1101.5), align="LEFT_BOTTOM", fs=7.0)

    # Bottom VDD_3V3: Pin 19 (1570) & Pin 23 (1610) joined -> right to clean VDD_3V3 flag
    u1_19 = pt("U1", 19)
    u1_23 = pt("U1", 23)
    w("VDD_3V3", [u1_19, [u1_19[0], 1045], [1610, 1045]], label=False)
    w("VDD_3V3", [u1_23, [u1_23[0], 1045]], label=False)
    w("VDD_3V3", [[1610, 1045], [1680, 1045], [1680, 1055]], label=False)
    flag("VDD_3V3", [1680, 1055], "up")

    # Bottom GND: Pin 21 (1590) & Pin 24 (1620) joined -> clean downward GND flag
    u1_21 = pt("U1", 21)
    u1_24 = pt("U1", 24)
    w("GND", [u1_21, [u1_21[0], 1005], [1605, 1005]], label=False)
    w("GND", [u1_24, [u1_24[0], 1005], [1605, 1005]], label=False)
    w("GND", [[1605, 1005], [1605, 985]], label=False)
    flag("GND", [1605, 985], "down")

    # U1 right pins (26..42): Pin 27 (5V_IN) routes past stubs to open-air flag; all others crisp horizontal
    for pnum in [26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 42]:
        net = P["U1"][str(pnum)]["net"]
        x, y = pt("U1", pnum)
        if pnum == 27:
            w("5V_IN", [[x, y], [1825, y], [1825, 1135], [1855, 1135], [1855, 1150]], label=False)
            flag("5V_IN", [1855, 1150], "up")
        else:
            w(net, [[x, y], [1795, y]], label=True, label_xy=(1702, y + 1.5), align="LEFT_BOTTOM", fs=7.0)

    # 32.768kHz XTAL (Y1 + C1 + C2)
    y1_1, y1_2 = pt("Y1", 1), pt("Y1", 2)
    c1_1, c1_2 = pt("C1", 1), pt("C1", 2)
    c2_1, c2_2 = pt("C2", 1), pt("C2", 2)
    w("XTAL_32K_1", [y1_1, [1235, 965], c1_1], label=True, label_xy=(1268, 967), align="CENTER_BOTTOM", fs=7.0)
    w("XTAL_32K_2", [y1_2, [1405, 965], c2_1], label=True, label_xy=(1372, 967), align="CENTER_BOTTOM", fs=7.0)
    w("GND", [c1_2, [1235, 880], [1320, 880]], label=False)
    w("GND", [c2_2, [1405, 880], [1320, 880]], label=False)
    w("GND", [[1320, 880], [1320, 865]], label=False)
    flag("GND", [1320, 865], "down")

    # MCU Decoupling (C3, C4) & Reset RC (R1, C5)
    c3_1, c3_2 = pt("C3", 1), pt("C3", 2)
    c4_1, c4_2 = pt("C4", 1), pt("C4", 2)
    w("VDD_3V3", [c3_1, [1910, 1410], [1950, 1410]], label=False)
    w("VDD_3V3", [c4_1, [1990, 1410], [1950, 1410]], label=False)
    w("VDD_3V3", [[1950, 1410], [1950, 1425]], label=False)
    flag("VDD_3V3", [1950, 1425], "up")
    w("GND", [c3_2, [1910, 1340], [1950, 1340]], label=False)
    w("GND", [c4_2, [1990, 1340], [1950, 1340]], label=False)
    w("GND", [[1950, 1340], [1950, 1320]], label=False)
    flag("GND", [1950, 1320], "down")

    r1_1, r1_2 = pt("R1", 1), pt("R1", 2)
    c5_1, c5_2 = pt("C5", 1), pt("C5", 2)
    w("VDD_3V3", [r1_1, [2100, 1425]], label=False)
    flag("VDD_3V3", [2100, 1425], "up")
    w("NRESET", [r1_2, [2100, 1350], c5_1], label=True, label_xy=(2155, 1352), align="CENTER_BOTTOM")
    w("GND", [c5_2, [2210, 1295]], label=False)
    flag("GND", [2210, 1295], "down")

    # J5 (SWD_127_6P)
    j5_1, j5_2, j5_3, j5_4, j5_5, j5_6 = [pt("J5", i) for i in range(1, 7)]
    w("5V_IN", [j5_6, [2110, 1165], [2110, 1185]], label=False)
    flag("5V_IN", [2110, 1185], "up")
    w("NRESET", [j5_5, [2025, 1155]], label=True, label_xy=(2122, 1156.5), align="RIGHT_BOTTOM", fs=7.0)
    w("SWDCLK", [j5_4, [2025, 1145]], label=True, label_xy=(2122, 1146.5), align="RIGHT_BOTTOM", fs=7.0)
    w("SWDIO", [j5_3, [2025, 1135]], label=True, label_xy=(2122, 1136.5), align="RIGHT_BOTTOM", fs=7.0)
    w("GND", [j5_2, [2095, 1125], [2095, 1065]], label=False)
    flag("GND", [2095, 1065], "down")
    w("VDD_3V3", [j5_1, [2120, 1115], [2120, 1070], [2155, 1070], [2155, 1080]], label=False)
    flag("VDD_3V3", [2155, 1080], "up")

    # J6 (USB_TP_2P)
    j6_1, j6_2 = pt("J6", 1), pt("J6", 2)
    w("USB_DP", [j6_1, [2080, 980]], label=True, label_xy=(2162, 982), align="RIGHT_BOTTOM")
    w("USB_DM", [j6_2, [2080, 1000]], label=True, label_xy=(2162, 1002), align="RIGHT_BOTTOM")

    # =========================================================================
    # MODULE 3: IMU (BMI270) + BARO (SPA06-003) + FLASH (W25Q64) + HALL (DRV5032)
    # =========================================================================
    # U4 (BMI270) + C11 (100nF) — all vertices on 5-unit grid & clear of NC X markers!
    u4_1, u4_4, u4_5, u4_6, u4_7 = pt("U4", 1), pt("U4", 4), pt("U4", 5), pt("U4", 6), pt("U4", 7)
    u4_8, u4_12, u4_13, u4_14 = pt("U4", 8), pt("U4", 12), pt("U4", 13), pt("U4", 14)
    c11_1, c11_2 = pt("C11", 1), pt("C11", 2)
    w("GND", [u4_1, [165, 630], [165, 580], u4_6], label=False)
    w("GND", [u4_7, [165, 570], [165, 580]], label=False)
    w("GND", [[165, 570], [165, 535]], label=False)
    flag("GND", [165, 535], "down")
    w("VDD_3V3", [u4_5, [185, 590], [185, 665]], label=False)
    flag("VDD_3V3", [185, 665], "up")
    w("IMU_INT1", [u4_4, [70, 600]], label=True, label_xy=(152, 602), align="RIGHT_BOTTOM")
    w("I2C0_SDA", [u4_14, [415, 630]], label=True, label_xy=(328, 631.5), align="LEFT_BOTTOM", fs=7.0)
    w("I2C0_SCL", [u4_13, [415, 620]], label=True, label_xy=(328, 621.5), align="LEFT_BOTTOM", fs=7.0)
    w("VDD_3V3", [u4_12, [320, 610], [320, 595]], label=False)
    w("VDD_3V3", [u4_8, [320, 570], [320, 595]], label=False)
    w("VDD_3V3", [[320, 595], c11_1], label=False)
    w("VDD_3V3", [c11_1, [450, 665]], label=False)
    flag("VDD_3V3", [450, 665], "up")
    w("GND", [c11_2, [450, 535]], label=False)
    flag("GND", [450, 535], "down")

    # U5 (SPA06-003) + C12 (100nF)
    u5_1, u5_2, u5_3, u5_4 = pt("U5", 1), pt("U5", 2), pt("U5", 3), pt("U5", 4)
    u5_5, u5_6, u5_7, u5_8 = pt("U5", 5), pt("U5", 6), pt("U5", 7), pt("U5", 8)
    c12_1, c12_2 = pt("C12", 1), pt("C12", 2)
    w("GND", [u5_1, [595, 615], [595, 540]], label=False)
    flag("GND", [595, 540], "down")
    w("VDD_3V3", [u5_2, [610, 605], [610, 660]], label=False)
    flag("VDD_3V3", [610, 660], "up")
    w("I2C0_SDA", [u5_3, [500, 595]], label=True, label_xy=(585, 596.5), align="RIGHT_BOTTOM", fs=7.0)
    w("I2C0_SCL", [u5_4, [500, 585]], label=True, label_xy=(585, 586.5), align="RIGHT_BOTTOM", fs=7.0)
    w("VDD_3V3", [u5_5, [740, 585], [740, 595], u5_6], label=False)
    w("VDD_3V3", [u5_8, [740, 615], [740, 595]], label=False)
    w("VDD_3V3", [[740, 615], [815, 615], c12_1], label=False)
    w("VDD_3V3", [[815, 615], [815, 660]], label=False)
    flag("VDD_3V3", [815, 660], "up")
    w("GND", [u5_7, [770, 605], [770, 565], c12_2], label=False)
    w("GND", [c12_2, [815, 540]], label=False)
    flag("GND", [815, 540], "down")

    # R7 / R8 (4.7k I2C0 Pull-ups) -> clean horizontal stubs
    r7_1, r7_2 = pt("R7", 1), pt("R7", 2)
    r8_1, r8_2 = pt("R8", 1), pt("R8", 2)
    w("VDD_3V3", [r7_1, [950, 650], [990, 650]], label=False)
    w("VDD_3V3", [r8_1, [1030, 650], [990, 650]], label=False)
    w("VDD_3V3", [[990, 650], [990, 665]], label=False)
    flag("VDD_3V3", [990, 665], "up")
    w("I2C0_SCL", [r8_2, [1030, 575], [1135, 575]], label=True, label_xy=(1048, 577), align="LEFT_BOTTOM")
    w("I2C0_SDA", [r7_2, [950, 550], [1135, 550]], label=True, label_xy=(1048, 552), align="LEFT_BOTTOM")

    # U6 (W25Q64JVXGIQ 8MB Flash) + R9 (100k CS# pull-up) + C13 (100nF)
    u6_1, u6_2, u6_3, u6_4 = pt("U6", 1), pt("U6", 2), pt("U6", 3), pt("U6", 4)
    u6_5, u6_6, u6_7, u6_8, u6_9 = pt("U6", 5), pt("U6", 6), pt("U6", 7), pt("U6", 8), pt("U6", 9)
    r9_1, r9_2 = pt("R9", 1), pt("R9", 2)
    c13_1, c13_2 = pt("C13", 1), pt("C13", 2)
    w("FLASH_CS#", [u6_1, [125, 280], r9_2], label=True, label_xy=(232, 281.5), align="RIGHT_BOTTOM", fs=7.0)
    w("VDD_3V3", [r9_1, [125, 365]], label=False)
    flag("VDD_3V3", [125, 365], "up")
    w("FLASH_MISO", [u6_2, [105, 270]], label=True, label_xy=(232, 271.5), align="RIGHT_BOTTOM", fs=7.0)
    w("VDD_3V3", [u6_3, [215, 260], [215, 215], [180, 215], [180, 230]], label=False)
    flag("VDD_3V3", [180, 230], "up")
    w("GND", [u6_4, [235, 250], [235, 205]], label=False)
    flag("GND", [235, 205], "down")
    w("FLASH_SCK", [u6_6, [475, 260]], label=True, label_xy=(395, 261.5), align="LEFT_BOTTOM", fs=7.0)
    w("FLASH_MOSI", [u6_5, [475, 250]], label=True, label_xy=(395, 251.5), align="LEFT_BOTTOM", fs=7.0)
    w("VDD_3V3", [u6_7, [385, 270], [385, 280], u6_8], label=False)
    w("VDD_3V3", [[385, 280], [500, 280], c13_1], label=False)
    w("VDD_3V3", [[500, 280], [500, 310]], label=False)
    flag("VDD_3V3", [500, 310], "up")
    w("GND", [c13_2, [500, 210]], label=False)
    flag("GND", [500, 210], "down")
    w("GND", [u6_9, [385, 290], [385, 360], [575, 360], [575, 210]], label=False)
    flag("GND", [575, 210], "down")

    # U7 (DRV5032FADBZR Hall) + C14 (100nF)
    u7_1, u7_2, u7_3 = pt("U7", 1), pt("U7", 2), pt("U7", 3)
    c14_1, c14_2 = pt("C14", 1), pt("C14", 2)
    w("VDD_3V3", [u7_1, [795, 280], [795, 330], [975, 330], c14_1], label=False)
    w("VDD_3V3", [[975, 330], [975, 355]], label=False)
    flag("VDD_3V3", [975, 355], "up")
    w("HALL_DET#", [u7_2, [680, 270]], label=True, label_xy=(780, 272), align="RIGHT_BOTTOM")
    w("GND", [u7_3, [795, 260], [795, 215], [975, 215], c14_2], label=False)
    w("GND", [[975, 215], [975, 195]], label=False)
    flag("GND", [975, 195], "down")

    # =========================================================================
    # MODULE 4: OPT-8P FPC + 0827 MOTOR DRIVER + MICRO-GLOW LED
    # =========================================================================
    j3_0 = pt("J3", 0)
    j3_1, j3_2, j3_3, j3_4 = pt("J3", 1), pt("J3", 2), pt("J3", 3), pt("J3", 4)
    j3_5, j3_6, j3_7, j3_8 = pt("J3", 5), pt("J3", 6), pt("J3", 7), pt("J3", 8)
    r10_1, r10_2 = pt("R10", 1), pt("R10", 2)
    r11_1, r11_2 = pt("R11", 1), pt("R11", 2)

    w("GND", [j3_0, [1260, 515], [1260, 410]], label=False)
    flag("GND", [1260, 410], "down")
    w("GND", [j3_1, [1360, 445], [1360, 380]], label=False)
    flag("GND", [1360, 380], "down")
    w("VBAT", [j3_2, [1395, 455], [1395, 385], [1425, 385], [1425, 400]], label=False)
    flag("VBAT", [1425, 400], "up")
    w("VDD_3V3", [j3_3, [1470, 465], [1470, 385], [1500, 385], [1500, 400]], label=False)
    flag("VDD_3V3", [1500, 400], "up")
    w("OPT_PWR_EN", [j3_4, [1455, 475]], label=True, label_xy=(1352, 476.5), align="LEFT_BOTTOM", fs=7.0)
    w("I2C1_SDA", [j3_5, [1490, 485], r10_2], label=True, label_xy=(1352, 486.5), align="LEFT_BOTTOM", fs=7.0)
    w("I2C1_SCL", [j3_6, [1560, 495], r11_2], label=True, label_xy=(1352, 496.5), align="LEFT_BOTTOM", fs=7.0)
    w("OPT_INT", [j3_7, [1455, 505]], label=True, label_xy=(1352, 506.5), align="LEFT_BOTTOM", fs=7.0)
    w("OPT_RST", [j3_8, [1455, 515]], label=True, label_xy=(1352, 516.5), align="LEFT_BOTTOM", fs=7.0)

    w("VDD_3V3", [r10_1, [1490, 625], [1525, 625]], label=False)
    w("VDD_3V3", [r11_1, [1560, 625], [1525, 625]], label=False)
    w("VDD_3V3", [[1525, 625], [1525, 645]], label=False)
    flag("VDD_3V3", [1525, 645], "up")

    # J4 (rot=180) + D2 + Q1 + R12 + R13
    j4_1, j4_2 = pt("J4", 1), pt("J4", 2)
    d2_1, d2_2 = pt("D2", 1), pt("D2", 2)
    q1_1, q1_2, q1_3 = pt("Q1", 1), pt("Q1", 2), pt("Q1", 3)
    r12_1, r12_2 = pt("R12", 1), pt("R12", 2)
    r13_1, r13_2 = pt("R13", 1), pt("R13", 2)

    w("VBAT", [j4_1, [2030, 625], [2100, 625]], label=False)
    w("VBAT", [d2_1, [2165, 625], [2100, 625]], label=False)
    w("VBAT", [[2100, 625], [2100, 645]], label=False)
    flag("VBAT", [2100, 645], "up")

    w("MOTOR_LOW", [j4_2, [2075, 570], [2075, 525], q1_3], label=False)
    w("MOTOR_LOW", [[2075, 525], [2165, 525], d2_2], label=True, label_xy=(2120, 527), align="CENTER_BOTTOM")
    w("GND", [q1_2, [2075, 400]], label=False)
    flag("GND", [2075, 400], "down")

    w("MOTOR_PWM", [r12_1, [1755, 455]], label=True, label_xy=(1845, 457), align="RIGHT_BOTTOM")
    w("MOTOR_G", [r12_2, [1975, 455]], label=False)
    w("MOTOR_G", [[1975, 455], q1_1], label=True, label_xy=(2010, 457), align="CENTER_BOTTOM")
    w("MOTOR_G", [[1975, 455], r13_1], label=False)
    w("GND", [r13_2, [1975, 360]], label=False)
    flag("GND", [1975, 360], "down")

    # R14 (1k) + LED1 (rot=180)
    r14_1, r14_2 = pt("R14", 1), pt("R14", 2)
    led_1, led_2 = pt("LED1", 1), pt("LED1", 2)
    w("STATUS_LED", [r14_1, [1780, 265]], label=True, label_xy=(1880, 267), align="RIGHT_BOTTOM")
    w("LED_A", [r14_2, led_1], label=True, label_xy=(1992, 267), align="CENTER_BOTTOM")
    w("GND", [led_2, [2125, 265], [2125, 225]], label=False)
    flag("GND", [2125, 225], "down")

    # -------------------------------------------------------------------------
    # Mathematical Verification Gates (run before writing disk)
    # -------------------------------------------------------------------------
    # 1) Every non-NC pin wired
    missing = []
    for ref, pmap in P.items():
        for num, p in pmap.items():
            if p["net"] and p["net"] != "NC" and (ref, num) not in connected:
                missing.append(f"{ref}.{num}({p['net']})")
    if missing:
        raise RuntimeError("Unwired non-NC pins: " + ", ".join(missing))

    # 2) Zero cross-net contact/overlap
    def segs_of(wire_obj: dict) -> list[tuple[int, int, int, int]]:
        pts = wire_obj["points"]
        return [(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1)]

    def pt_on_seg(px: int, py: int, s: tuple[int, int, int, int]) -> bool:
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
        raise RuntimeError("Cross-net short/overlap detected:\n  " + "\n  ".join(shorts[:20]))

    # 3) Every connected wire island (via shared endpoints) has an unambiguous net from EITHER a flag OR a labeled wire!
    adj: dict[tuple[int, int], set[tuple[int, int]]] = defaultdict(set)
    point_declared_nets: dict[tuple[int, int], set[str]] = defaultdict(set)
    for wi in wires:
        pts = [(p[0], p[1]) for p in wi["points"]]
        for a, b in zip(pts, pts[1:]):
            adj[a].add(b)
            adj[b].add(a)
        if wi["label"]:
            for pt_xy in pts:
                point_declared_nets[pt_xy].add(wi["net"])
    for fl in flags:
        xy = (fl["at"][0], fl["at"][1])
        if xy not in adj:
            raise RuntimeError(f"Flag {fl['net']} at {xy} does not land on a wire endpoint!")
        point_declared_nets[xy].add(fl["net"])

    visited: set[tuple[int, int]] = set()
    for node in list(adj.keys()):
        if node in visited:
            continue
        q = deque([node])
        comp: list[tuple[int, int]] = []
        visited.add(node)
        while q:
            u = q.popleft()
            comp.append(u)
            for v in adj[u]:
                if v not in visited:
                    visited.add(v)
                    q.append(v)
        declared = set()
        for u in comp:
            declared |= point_declared_nets.get(u, set())
        if len(declared) != 1:
            raise RuntimeError(f"Wire island starting at {node} has ambiguous/missing net declarations: {declared}")

    return wires, flags


def make_rect(x1: float, y1: float, x2: float, y2: float, *, z: int, stroke: str | None = "#1E3A5F",
              stroke_style: str = "SOLID", stroke_width: float = 1, fill: str | None = None,
              fill_style: str = "NONE", radius: float = 0) -> tuple[dict, dict]:
    return (
        {"type": "RECT", "ticket": z, "id": next_id(f"rect:{x1},{y1},{x2},{y2}")},
        {
            "groupId": "",
            "locked": False,
            "zIndex": z,
            "dotX1": num_clean(x1),
            "dotY1": num_clean(y1),
            "dotX2": num_clean(x2),
            "dotY2": num_clean(y2),
            "radiusX": radius,
            "radiusY": radius,
            "rotation": 0,
            "strokeColor": stroke,
            "strokeStyle": stroke_style,
            "fillColor": fill,
            "strokeWidth": stroke_width,
            "fillStyle": fill_style,
            "yAxisDirection": "up",
        },
    )


def make_text(x: float, y: float, value: str, *, z: int, size: float = 9.0,
              color: str | None = "#1E293B", bold: bool = False,
              align: str = "LEFT_BOTTOM") -> tuple[dict, dict]:
    return (
        {"type": "TEXT", "ticket": z, "id": next_id(f"text:{x},{y}:{value[:16]}")},
        {
            "x": num_clean(x),
            "y": num_clean(y),
            "rotation": 0,
            "color": color,
            "fontFamily": None,
            "fontSize": size,
            "fontWeight": bold,
            "italic": False,
            "underline": False,
            "strikeout": False,
            "align": align,
            "value": value,
            "fillColor": None,
            "zIndex": z,
            "groupId": "",
            "locked": False,
            "yAxisDirection": "up",
        },
    )


def main() -> None:
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    prefix_lines, sch_records, sym_info = parse_esch2(SCH_PATH)

    dochead = None
    meta = None
    orig_comps: dict[str, tuple[dict, dict]] = {}
    orig_attrs_by_parent: dict[str, list[tuple[dict, dict]]] = {}
    for h, b in sch_records:
        t = h["type"]
        if t == "DOCHEAD":
            dochead = (h, b)
        elif t == "META":
            meta = (h, b)
        elif t == "COMPONENT":
            if b is None:
                orig_comps.pop(h["id"], None)
            else:
                orig_comps[h["id"]] = (h, b)
        elif t == "ATTR":
            if b is None:
                for lst in orig_attrs_by_parent.values():
                    lst[:] = [item for item in lst if item[0]["id"] != h["id"]]
            elif b.get("parentId"):
                pid = b["parentId"]
                lst = orig_attrs_by_parent.setdefault(pid, [])
                lst[:] = [item for item in lst if item[0]["id"] != h["id"]]
                lst.append((h, b))

    frame_cid = None
    real_comp_by_des: dict[str, str] = {}
    flag_template: dict[str, tuple[dict, list[tuple[dict, dict]]]] = {}

    for cid, (ch, cb) in orig_comps.items():
        attrs = orig_attrs_by_parent.get(cid, [])
        amap = {ab["key"]: ab for _, ab in attrs}
        des = amap.get("Designator", {}).get("value")
        dev_name = str(cb.get("attrs", {}).get("DeviceName") or "")
        if "Drawing-Symbol" in dev_name:
            frame_cid = cid
        elif des:
            real_comp_by_des[des] = cid
        else:
            gn = amap.get("Global Net Name", {}).get("value") or amap.get("Name", {}).get("value")
            if gn and gn not in flag_template:
                flag_template[gn] = (cb, attrs)

    assert frame_cid is not None, "Missing Drawing-Symbol frame in P1.esch2"
    assert set(real_comp_by_des.keys()) == set(PLACE.keys()), (
        f"Component mismatch: esch2={sorted(real_comp_by_des.keys())} vs PLACE={sorted(PLACE.keys())}"
    )
    for req_net in ("5V_IN", "VBAT", "VDD_3V3", "GND"):
        assert req_net in flag_template, f"Missing power flag template for {req_net}"

    # Build exact pin coordinates P[ref][pin_num] AND collect all NC pins for NO_CONNECT markers
    part_nets = {p["id"]: p["pins"] for p in design["parts"]}
    P: dict[str, dict[str, dict]] = {}
    nc_markers: list[tuple[str, float, float]] = []
    for ref, (cx, cy, rot) in PLACE.items():
        cid = real_comp_by_des[ref]
        amap = {ab["key"]: ab for _, ab in orig_attrs_by_parent[cid]}
        suuid = amap["Symbol"]["value"]
        si = sym_info[suuid]
        P[ref] = {}
        for pnum, pi in si["pins"].items():
            rx, ry = rot_pt(pi["local"][0], pi["local"][1], rot)
            sx, sy = num_clean(cx + rx), num_clean(cy + ry)
            net_val = part_nets.get(ref, {}).get(pnum, "")
            P[ref][pnum] = {
                "x": sx,
                "y": sy,
                "net": net_val,
                "name": pi["name"],
                "pinId": pi["pinId"],
            }
            if net_val == "NC":
                nc_markers.append((f"{cid}-{pi['pinId']}", sx, sy))

    wires, flags = build_wires_and_flags(P)

    out_records: list[tuple[dict, dict]] = []
    now_ms = int(time.time() * 1000)
    dh_h, dh_b = dict(dochead[0]), dict(dochead[1])
    dh_b["updateTime"] = now_ms
    dh_b["version"] = str(now_ms)
    out_records.append((dh_h, dh_b))
    out_records.append(meta)

    ticket = 10

    def next_t() -> int:
        nonlocal ticket
        ticket += 1
        return ticket

    # 1. Sheet frame component (expanded to A2 2360 x 1656)
    fh, fb = orig_comps[frame_cid]
    out_records.append(({"type": "COMPONENT", "ticket": next_t(), "id": fh["id"]}, dict(fb)))
    for ah, ab in orig_attrs_by_parent[frame_cid]:
        nb = dict(ab)
        k = nb["key"]
        if k == "Width":
            nb["value"] = str(SHEET_W)
        elif k == "Height":
            nb["value"] = str(SHEET_H)
        elif k in ("Size", "Page Size"):
            nb["value"] = "A2"
        elif k == "X Region Count":
            nb["value"] = "12"
        elif k == "Y Region Count":
            nb["value"] = "8"
        elif k == "Title Block":
            nb["value"] = "0"
        out_records.append(({"type": "ATTR", "ticket": next_t(), "id": ah["id"]}, nb))

    # 2. Sheet Top Title Banner & Module Frames
    z = 20
    out_records.append(
        make_rect(45, 1558, 2315, 1620, z=z, stroke="#1E3A5F", stroke_width=1.5, fill="#EAF1F8", fill_style="SOLID")
    )
    z += 1
    out_records.append(
        make_text(
            62, 1592,
            "Dyad Band v2.0 腕带底座主板原理图 — Dyad_V1_Base_Main v3（25.0×21.0×0.80mm · 4层单面贴片）",
            z=z, size=14.5, color="#0F172A", bold=True,
        )
    )
    z += 1
    out_records.append(
        make_text(
            62, 1568,
            "主控: E73-2G4M08S1C (nRF52840) ｜ 电源: TP4057-42 (~100mA) + RT9080-33 (Iq=2µA) ｜ 传感/存储: BMI270 + SPA06-003 + W25Q64JVXGIQ (8MB) + DRV5032FA ｜ 契约: CPL-01 v2.0 / CPL-03 v1.3",
            z=z, size=8.5, color="#334155", bold=False,
        )
    )
    z += 1

    for bidx in ("1", "2", "3", "4"):
        x1, y1, x2, y2 = FRAMES[bidx]
        bm = BLOCK_META[bidx]
        out_records.append(
            make_rect(x1, y1, x2, y2, z=z, stroke="#1E3A5F", stroke_width=1.5, fill=None, fill_style="NONE")
        )
        z += 1
        hy1 = y2 - 64
        out_records.append(
            make_rect(x1, hy1, x2, y2, z=z, stroke="#1E3A5F", stroke_width=1.0, fill="#F1F6FB", fill_style="SOLID")
        )
        z += 1
        out_records.append(make_text(x1 + 14, y2 - 22, bm["zh_title"], z=z, size=12.0, color="#0F2942", bold=True))
        z += 1
        out_records.append(make_text(x1 + 14, y2 - 41, bm["desc"], z=z, size=8.0, color="#334155"))
        z += 1
        out_records.append(make_text(x1 + 14, y2 - 56, bm["desc2"], z=z, size=7.5, color="#475569"))
        z += 1

    # Tailored Chinese IC & Key Circuit Note Cards (auto-fitted bottom edge)
    for nx1, ny2, nx2, ntitle, nlines in NOTE_CARDS:
        line_step = 13
        ny1 = ny2 - (20 + len(nlines) * line_step + 8)
        out_records.append(
            make_rect(
                nx1, ny1, nx2, ny2,
                z=z, stroke="#64748B", stroke_style="SHORT_DASH", stroke_width=0.8,
                fill="#F8FAFC", fill_style="SOLID", radius=4,
            )
        )
        z += 1
        ty = ny2 - 17
        out_records.append(make_text(nx1 + 8, ty, ntitle, z=z, size=8.0, color="#0F4C81", bold=True))
        z += 1
        for line_txt in nlines:
            ty -= line_step
            out_records.append(make_text(nx1 + 8, ty, line_txt, z=z, size=7.2, color="#334155"))
            z += 1

    # 3. 46 Real Components
    z = 350
    for ref in sorted(PLACE.keys()):
        cx, cy, rot = PLACE[ref]
        cid = real_comp_by_des[ref]
        ch, cb = orig_comps[cid]
        nb = dict(cb)
        nb["x"] = cx
        nb["y"] = cy
        nb["rotation"] = rot
        nb["zIndex"] = z
        out_records.append(({"type": "COMPONENT", "ticket": next_t(), "id": ch["id"]}, nb))
        z += 1

        is_passive = ref[0] in ("R", "C") and ref[1:].isdigit()
        custom = CUSTOM_COMP_LABELS.get(ref)

        if custom:
            des_xy, des_align, des_fs = custom["des_xy"], custom["des_align"], custom["des_fs"]
            name_xy, name_align, name_fs = custom["name_xy"], custom["name_align"], custom["name_fs"]
        elif is_passive:
            if rot in (90, 270):
                dx_off = 12 if ref.startswith("C") else 9
                des_xy, des_align, des_fs = (cx + dx_off, cy + 2), "LEFT_BOTTOM", 7.0
                name_xy, name_align, name_fs = (cx + dx_off, cy - 9), "LEFT_BOTTOM", 7.0
            else:
                des_xy, des_align, des_fs = (cx, cy + 8), "CENTER_BOTTOM", 7.0
                name_xy, name_align, name_fs = (cx, cy - 14), "CENTER_BOTTOM", 7.0
        else:
            des_xy, des_align, des_fs = (cx, cy + 25), "CENTER_BOTTOM", 8.0
            name_xy, name_align, name_fs = (cx, cy - 30), "CENTER_BOTTOM", 7.5

        for ah, ab in orig_attrs_by_parent[cid]:
            nab = dict(ab)
            k = nab["key"]
            if k == "Designator":
                nab["x"], nab["y"] = des_xy
                nab["rotation"] = 0
                nab["align"] = des_align
                nab["fontSize"] = des_fs
                nab["valueVisible"] = True
                nab["keyVisible"] = False
            elif k == "Name":
                if is_passive:
                    nab["valueVisible"] = False
                    nab["keyVisible"] = False
                else:
                    nab["x"], nab["y"] = name_xy
                    nab["rotation"] = 0
                    nab["align"] = name_align
                    nab["fontSize"] = name_fs
                    nab["valueVisible"] = True
                    nab["keyVisible"] = False
            elif k == "Value":
                if is_passive:
                    nab["x"], nab["y"] = name_xy
                    nab["rotation"] = 0
                    nab["align"] = name_align
                    nab["fontSize"] = name_fs
                    nab["valueVisible"] = True
                    nab["keyVisible"] = False
                    nab["color"] = "#1E40AF"
                    nab["fillColor"] = None
                    nab["fontFamily"] = None
                    nab["strikeout"] = False
                    nab["underline"] = False
                    nab["italic"] = False
                    nab["fontWeight"] = False
                    nab["locked"] = False
                    nab["yAxisDirection"] = "up"
            out_records.append(({"type": "ATTR", "ticket": next_t(), "id": ah["id"]}, nab))

    # 3b. Restore all 19 NO_CONNECT (green X) markers at exact moved pin coordinates!
    for parent_pin_id, nx, ny in nc_markers:
        out_records.append(
            (
                {"type": "ATTR", "ticket": next_t(), "id": next_id(f"nc:{parent_pin_id}")},
                {
                    "parentId": parent_pin_id,
                    "key": "NO_CONNECT",
                    "x": nx,
                    "y": ny,
                    "value": "yes",
                    "zIndex": z,
                    "yAxisDirection": "up",
                },
            )
        )
        z += 1

    # 4. Power Flags
    for idx, fl in enumerate(flags):
        net = fl["net"]
        fx, fy = fl["at"]
        tpl_cb, tpl_attrs = flag_template[net]
        fcid = next_id(f"flag:{idx}:{net}:{fx},{fy}")
        fcb = dict(tpl_cb)
        fcb["x"] = fx
        fcb["y"] = fy
        fcb["rotation"] = 0
        fcb["zIndex"] = z
        out_records.append(({"type": "COMPONENT", "ticket": next_t(), "id": fcid}, fcb))
        z += 1
        for _, ab in tpl_attrs:
            nab = dict(ab)
            nab["parentId"] = fcid
            if nab["key"] == "Name" and net != "GND":
                nab["fontSize"] = 7.5
                nab["valueVisible"] = True
            out_records.append(({"type": "ATTR", "ticket": next_t(), "id": next_id(f"flattr:{fcid}:{nab['key']}")}, nab))

    # 5. Merge touching wire segments of the same net into ONE WIRE group per connected
    #    component (per JLCEDA Pro TSchLine spec: a connected wire island = one WIRE group!).
    #    - If the island touches a Power Flag (5V_IN/VBAT/VDD_3V3/GND), omit ATTR(NET) completely
    #      so JLCEDA Pro inherits the net from the Power Flag with ZERO redundant text!
    #    - Otherwise (signal island), emit EXACTLY ONE crisp horizontal ATTR(NET) at our chosen anchor!
    fl_pts_by_net: dict[str, set[tuple[int, int]]] = defaultdict(set)
    for fl in flags:
        fl_pts_by_net[fl["net"]].add((fl["at"][0], fl["at"][1]))

    # Group wires by (net) and find connected islands via shared endpoints
    parent_idx = list(range(len(wires)))

    def find(i: int) -> int:
        while parent_idx[i] != i:
            parent_idx[i] = parent_idx[parent_idx[i]]
            i = parent_idx[i]
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent_idx[rb] = ra

    pt_owner: dict[tuple[str, int, int], int] = {}
    for idx, wi in enumerate(wires):
        net = wi["net"]
        for p in wi["points"]:
            key = (net, p[0], p[1])
            if key in pt_owner:
                union(idx, pt_owner[key])
            else:
                pt_owner[key] = idx

    islands: dict[int, list[int]] = defaultdict(list)
    for idx in range(len(wires)):
        islands[find(idx)].append(idx)

    emitted_wire_groups = 0
    emitted_net_labels = 0
    for root_idx in sorted(islands.keys()):
        idxs = islands[root_idx]
        net = wires[idxs[0]]["net"]
        wid = next_id(f"wiregrp:{root_idx}:{net}")
        out_records.append(
            ({"type": "WIRE", "ticket": next_t(), "id": wid}, {"groupId": "", "locked": False, "zIndex": z})
        )
        z += 1
        emitted_wire_groups += 1

        island_pts: set[tuple[int, int]] = set()
        label_spec = None
        for idx in idxs:
            wi = wires[idx]
            pts = wi["points"]
            for p in pts:
                island_pts.add((p[0], p[1]))
            for si in range(len(pts) - 1):
                p1, p2 = pts[si], pts[si + 1]
                out_records.append(
                    (
                        {"type": "LINE", "ticket": next_t(), "id": next_id(f"line:{wid}:{idx}:{si}")},
                        {
                            "lineGroup": wid,
                            "startX": p1[0],
                            "startY": p1[1],
                            "endX": p2[0],
                            "endY": p2[1],
                            "strokeColor": None,
                            "strokeStyle": None,
                            "fillColor": None,
                            "strokeWidth": None,
                            "fillStyle": None,
                            "yAxisDirection": "up",
                        },
                    )
                )
            if wi["label"] and wi["label_xy"]:
                label_spec = (wi["label_xy"], wi["label_align"] or "CENTER_BOTTOM", wi["label_fs"])

        has_flag = bool(island_pts & fl_pts_by_net.get(net, set()))
        if not has_flag:
            assert label_spec is not None, f"Signal wire island {net} (wires {idxs}) has no flag and no label!"
            (lx, ly), lalign, lfs = label_spec
            out_records.append(
                (
                    {"type": "ATTR", "ticket": next_t(), "id": next_id(f"netattr:{wid}")},
                    {
                        "x": lx,
                        "y": ly,
                        "rotation": 0,
                        "color": "#0033CC",
                        "fontFamily": None,
                        "fontSize": lfs,
                        "fontWeight": False,
                        "italic": False,
                        "underline": False,
                        "strikeout": False,
                        "align": lalign,
                        "value": net,
                        "keyVisible": False,
                        "valueVisible": True,
                        "key": "NET",
                        "fillColor": None,
                        "parentId": wid,
                        "zIndex": z,
                        "groupId": "",
                        "locked": False,
                        "yAxisDirection": "up",
                    },
                )
            )
            z += 1
            emitted_net_labels += 1

    out_records[0][0]["ticket"] = ticket + 1

    sch_out_lines = [
        f"{json.dumps(h, ensure_ascii=False, separators=(',', ':'))}||{json.dumps(b, ensure_ascii=False, separators=(',', ':'))}|"
        for h, b in out_records
    ]
    all_lines = prefix_lines + sch_out_lines
    SCH_PATH.write_text("\n".join(all_lines) + "\n", encoding="utf-8")

    # Sync design.json
    design["sch"]["place"] = {k: [v[0], v[1], v[2]] for k, v in PLACE.items()}
    design["sch"]["wires"] = [
        {"net": wi["net"], "points": wi["points"], **({} if wi["label"] else {"label": False})}
        for wi in wires
    ]
    design["sch"]["flags"] = flags
    design["sch"]["frames"] = FRAMES
    for idx, blk in enumerate(design.get("blocks", []), 1):
        bm = BLOCK_META.get(str(idx))
        if bm:
            blk["desc"] = bm["desc"]

    DESIGN_PATH.write_text(json.dumps(design, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        f"OK: Updated P1.esch2 ({len(all_lines)} lines) and design.json!\n"
        f"  Sheet: A2 ({SHEET_W}x{SHEET_H}), 46 components, {len(nc_markers)} NC markers, {len(flags)} power flags\n"
        f"  Wire groups: {emitted_wire_groups} connected islands ({emitted_net_labels} clean horizontal signal labels, {emitted_wire_groups - emitted_net_labels} power-flag islands with zero redundant text)\n"
        f"  Chinese annotations: 1 sheet banner + 4 module headers + {len(NOTE_CARDS)} tailored IC/circuit note cards"
    )


if __name__ == "__main__":
    main()
