#!/usr/bin/env python3
"""
Reproducible Dyad_V1_Screen v2 (Scheme B: 9.40 mm Long-Battery Full-Voice Watch)
A1 (3360 x 2360) Schematic Visual Polish, Zero-Overlap Label Engine & Chinese
Engineering Annotation Generator.

Single-source-of-truth: imports SCH_PLACE, SCH_FRAMES and build_wires_and_flags
directly from build_screen_v2_design.py so design.json and P1.esch2 never drift.
"""
from __future__ import annotations

import hashlib
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from build_screen_v2_design import (
    SCH_FRAMES as FRAMES,
    SCH_PLACE as PLACE,
    build_wires_and_flags,
    rot_pt,
)

BASE_DIR = Path(__file__).resolve().parent
DESIGN_PATH = BASE_DIR / "design.json"
SCH_PATH = BASE_DIR / "project" / "sch" / "Schematic1" / "P1.esch2"

SHEET_W = 3360
SHEET_H = 2360

_id_seq = 0


def next_id(seed: str) -> str:
    global _id_seq
    _id_seq += 1
    return hashlib.sha256(f"dyad-screen-sch-v2:{_id_seq}:{seed}".encode()).hexdigest()[:16]


def num_clean(v: float) -> int | float:
    if abs(v - round(v)) < 1e-6:
        return int(round(v))
    return round(v, 3)


def parse_esch2(path: Path) -> tuple[list[str], list[tuple[dict, dict | None]], dict[str, dict]]:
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
            pins_raw = []
            pin_attrs: dict[str, dict[str, Any]] = {}
            for h, b in doc[1:]:
                if not b:
                    continue
                t = h["type"]
                if t == "META":
                    title = b.get("title", "")
                elif t == "PIN":
                    pins_raw.append((h["id"], b))
                elif t == "ATTR":
                    pid = b.get("parentId")
                    if pid:
                        pin_attrs.setdefault(pid, {})[b.get("key")] = b.get("value")
            pins: dict[str, dict] = {}
            pins_by_part: dict[str, dict[str, dict]] = {}
            for pid, pb in pins_raw:
                attrs = pin_attrs.get(pid, {})
                pnum = str(attrs.get("Pin Number", "")).strip()
                pname = str(attrs.get("Pin Name", "")).strip()
                part_id = str(pb.get("partId") or "")
                if pnum:
                    entry = {
                        "pinId": pid,
                        "local": (pb["x"], pb["y"]),
                        "name": pname,
                        "partId": part_id,
                    }
                    pins[pnum] = entry
                    if part_id:
                        pins_by_part.setdefault(part_id, {})[pnum] = entry
            sym_info[suuid] = {"title": title, "pins": pins, "pins_by_part": pins_by_part}

    sch_records = []
    for l in sch_raw:
        if "||" not in l:
            continue
        h_s, b_s = l.split("||", 1)
        h = json.loads(h_s)
        b_str = b_s.rstrip("|")
        b = json.loads(b_str) if b_str else None
        sch_records.append((h, b))
    return prefix_lines, sch_records, sym_info


def make_rect(
    x1: float, y1: float, x2: float, y2: float, *,
    z: int, stroke: str = "#1E3A5F", stroke_width: float = 1.2,
    stroke_style: str = "SOLID", fill: str | None = None,
    fill_style: str = "NONE", radius: float = 0,
) -> tuple[dict, dict]:
    return (
        {"type": "RECT", "ticket": 0, "id": next_id(f"rect:{x1},{y1},{x2},{y2}")},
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


def make_text(
    x: float, y: float, text: str, *,
    z: int, size: float = 9.0, color: str = "#0F172A",
    bold: bool = False, align: str = "LEFT_BOTTOM",
) -> tuple[dict, dict]:
    return (
        {"type": "TEXT", "ticket": 0, "id": next_id(f"txt:{x},{y}:{text[:24]}")},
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
            "value": text,
            "fillColor": None,
            "zIndex": z,
            "groupId": "",
            "locked": False,
            "yAxisDirection": "up",
        },
    )


BLOCK_META = {
    "1": {
        "zh_title": "模块一：对称 3-Pin 磁吸充电 · 147mA 锂电管理 · 双 RT9080 分域稳压",
        "desc": "供电链路：J1 3P防反接 → SMF5.0A TVS → TP4057-42 (R3=6.8k→147mA/可换5.1k→196mA) → 502030 250mAh 锂电",
        "desc2": "双域稳压：U7 3V3_AON(常供 Iq=2µA 供传感/按键) + U8 VDD_SCR_3V3(600mA PA20软控 供1.85\"屏/触控/ALS/表冠上拉)",
    },
    "2": {
        "zh_title": "模块二：思澈 SF32LB52-MOD-N16R8 主控核心（68 脚全核验）与 1.27mm 烧录口",
        "desc": "U1(C42924267) 贴 Bottom L4 旋转90°(-Y 6.8mm 4层天线净空)；U1B 12×中心地盘接L2地，63..68 内部Flash/PSRAM 严禁复用",
        "desc2": "6路 PA33..PA42 深度休眠并发唤醒(PA34/37/38/40/41/42) + 共用1.27mm 6P烧录夹(J5) + 2P USB(J6) + PA31调测灯",
    },
    "3": {
        "zh_title": "模块三：黄山派 22-Pin 0.5mm 1.85\" AMOLED FPC 与 LTR-329ALS-01 环境光（I2C1）",
        "desc": "I2C1 息屏断电域(VDD_SCR_3V3，PA33/PA30 配4.7k上拉)：FT6146 触控(0x38) + LTR-329ALS-01 环境光(0x29) 息屏0µA零反灌",
        "desc2": "J3=广濑 FH34SRJ-22S-0.5SH(50)(C2889325, H=1.00mm 上下双触点) · 屏幕由600mA U8直供，彻底解绑片内150mA限流",
    },
    "4": {
        "zh_title": "模块四：常供 3V3_AON 传感子系统（独立 I2C2 · BMI270 6轴抬腕 + TMAG5273A1 3D 霍尔）",
        "desc": "独立常供 I2C2(PA24 SDA / PA25 SCL，4.7k上拉至3V3_AON)：物理隔离I2C1彻底消灭跨域反灌漏电",
        "desc2": "U4 BMI270(0x68, 30µA硬件抬腕→PA40) + U3 TMAG5273A1(0x35, 2.3µA 3D霍尔置于(-10.5,+8.5) 免疫屏幕自磁→PA42)",
    },
    "5": {
        "zh_title": "模块五：Apple Watch 风格双控人机交互（4 点钟侧键 TS24CA + 2 点钟旋按表冠 EC06）",
        "desc": "SW1 4点钟侧键(PA34高有效接3V3_AON→1k+10k下拉+100nF，承担10s硬复位)；ENC1 2点钟表冠按压接PA37(Home/AI PTT绝不误复位)",
        "desc2": "EC06 A/B相经10k上拉至息屏断电域 VDD_SCR_3V3 + 10k/10nF RC滤波→PA26/PA27(GPTIM1)，卡半档息屏绝对0.00µA零漏电",
    },
    "6": {
        "zh_title": "模块六：原生零 Codec 全语音链路（顶进声硅麦 + NS4150B 功放）与 0827 震动马达",
        "desc": "拾音：顶进声孔 SPU0410HR5H-PB(C73122)直连MIC_BIAS/MIC_ADC_IN + 并联J8/R22(2.2k DNP)驻极体咪头兜底位",
        "desc2": "外放：NS4150B(C189961)直连AU_DAC1P/N，PA_SHDN(PA11+100k下拉→0.1µA)，星型VBAT+2×22µF驱1506 8Ω喇叭；PA10驱0827马达",
    },
}

# Crisp dashed Chinese engineering note cards — strictly positioned in open zones (zero wire/part overlap!)
NOTE_CARDS: list[tuple[int, int, int, str, list[str]]] = [
    # --- Module 1 ---
    (55, 1920, 195, "【J1+D1】磁吸充电入口", [
        "• 2.0mm 间距飞线盘 (-5.6,-2/0/+2)",
        "• 接底壳对称 3P [GND-5V-GND]",
        "• SMF5.0A (C193402) 浪涌/ESD",
        "• R1/R2 100k/100k → PA38(2.5V)",
    ]),
    (385, 1890, 745, "【U2 TP4057-42】充电热设计与充电座复用", [
        "• 料号 C12044 (SOT-23-6)，默认 R3=6.8kΩ 1% (C23212) → ~147 mA",
        "• 保 50°C ChargeDock v2 500mA PPTC 1.34× 安全裕量（零改座）",
        "• 装 250mAh 502030 时可原地换焊 5.1kΩ (C23186) 升至 ~196 mA",
        "• PCB 规范：U2 距 +X 电池仓 ≥4mm，Pin2 紧贴 4~6 颗散热过孔直连 L2 地",
    ]),
    (775, 1845, 1105, "【J2 电池 + VBAT_ADC】", [
        "• 502030+1S PCM (250mAh, ≥2C, OCP≥1.2A)",
        "• R4/R5=1M/1M+C3 100nF (<2.1µA 漏电)",
        "• 与 U1.61(VBATS) 形成双通道冗余电量监测",
    ]),
    (55, 1405, 535, "【U7 LDO1 · 3V3_AON 常供域】", [
        "• RT9080-33GJ5 (C841192, Iq=2µA, 600mA, 与底座共料)",
        "• EN 接 VBAT 常开，专供 BMI270/TMAG5273/I2C2/PA34/PA37",
        "• 彻底删除 v1 R9/R10 分压电阻，净省功耗且免 4.2V 过压",
    ]),
    (560, 1405, 1105, "【U8 LDO2 · VDD_SCR_3V3 软控 600mA 域】", [
        "• RT9080-33GJ5 (C841192), EN=PA20 + R12 100k 下拉 (关断 <0.5µA)",
        "• 专供 1.85\" AMOLED/FT6146/LTR-329/I2C1 及 EC06 A/B 上拉",
        "• 根治片内 VDD33_VOUT2 150mA 限流、7.4µF 容限及表冠卡半档漏电",
    ]),
    # --- Module 2 ---
    (1170, 1400, 1690, "【U1 SF32LB52-MOD-N16R8】68 脚实核与休眠铁律", [
        "• 料号 C42924267：Bottom L4 旋转 90° (-Y 6.8mm 4层天线净空)",
        "• U1B 中心 12 盘 (49..60) 接地；63..68 (PA12..17) 内部 MPI2 严格 NC!",
        "• 6路唤醒全落 PA33..42：PA34侧键/PA37冠按/PA38充/PA40抬腕/PA41触/PA42霍尔",
        "• 固件铁律：日常息屏进 Standby(全并发)；仅<3%进 Hibernate(PIN0=PA34,PIN1=PA38)",
        "• 片内 VDD33_VOUT2(Pin17) 停用悬空 NC，由外置 600mA U8 接管",
    ]),
    (1760, 1390, 2345, "【J5/J6 烧录口 & 方案 B 机械/安装孔耦合契约】", [
        "• J5 1.27mm 6P 裸盘与底座共用烧录夹 (VBAT/GND/PA18/PA19/PA34/5V)",
        "• L 型 4 层 0.80mm FR-4 (45.3×35.8mm)，Top L1 全细间距/全0603(≤1.35mm)",
        "• 3×M1.4 孔(R=1.45mm 同步结构修订)：(+21.0,+16.5)/(-5.2,+16.5)/(-13.2,+11.8)",
        "• 删除 (-21.5,-9.8)/(-5.8,-9.8) 避让 U1 半孔；+X 电池仓 X∈[-4.2,+17.0]",
    ]),
    # --- Module 3 ---
    (2405, 1690, 2875, "【J3 黄山派 22P AMOLED FPC & 排线指南】", [
        "• 广濑 FH34SRJ-22S-0.5SH(50) (C2889325, H=1.00mm)",
        "• 适配 1.85\" 390×450 (CO5300+BV6802W+FT6146)",
        "• 上下双触点座，插接必测 Pin22=GND / Pin17=3V3 防镜像",
        "• 【实物复测】冻结前框前须卡尺复测 ZC-A1D85W-010 凸台厚度",
    ]),
    (2895, 1455, 3310, "【U5 LTR-329ALS-01 环境光】", [
        "• 料号 C284894 (I2C1 0x29, Active)",
        "• 随 VDD_SCR_3V3 息屏断电 0µA",
        "• PCB 置 (-21.4,0.0) 保 0.45mm 板边距，",
        "  光窗直对 12 点前框 (-22.2,0.0) Ø1.5 导光柱",
    ]),
    # --- Module 4 ---
    (55, 650, 565, "【U4 BMI270】常供 3V3_AON 6 轴抬腕引擎", [
        "• 料号 C2836813 (LGA-14 0.5mm, 与底座 100% 共料)",
        "• CSB=3V3_AON, SDO=GND → 7-bit I2C2 地址 0x68",
        "• 硅片原生 Wrist-Wear Wakeup 仅 30µA，INT1 → PA40(WKUP16)",
        "• 自焊建议：配合 Top L1 单面无框小钢网 + 138°C 低温锡膏回流",
    ]),
    (595, 650, 1105, "【U3 TMAG5273A1】3D 霍尔彻底免疫自磁", [
        "• 料号 C5220660 (SOT-23-6, 3V3_AON, I2C2 地址 0x35)",
        "• 精确定位 (-10.5,+8.5) 位于 -X/+Y N52 磁铁正上方",
        "• 读取 +11.0~15.8 mT 净合体阶跃，彻底解决旧开关自触发死锁",
        "• INT# 经 R13 100k 上拉直连 PA42(WKUP18)，已删 v1 R9/R10",
    ]),
    (55, 290, 1105, "【双独立 I2C 防反灌与全板 0603 自焊工艺说明】", [
        "• I2C1 (PA33/PA30, VDD_SCR_3V3)：FT6146 (0x38) + LTR-329 (0x29) — 息屏随 U8 物理断电，固件须同步切 IO 高阻防反灌",
        "• I2C2 (PA24/PA25, 3V3_AON)：BMI270 (0x68) + TMAG5273A1 (0x35) — 24h 常供电零冲突；两路总线物理隔离零跨域漏电",
        "• 全板 49 颗无源阻容 100% 采用 0603 立创基础库（0 颗 0402），全部细间距 IC 集中 Top L1，仅 1 次加热台回流即可完工！",
    ]),
    # --- Module 5 ---
    (1170, 760, 2130, "【SW1 4 点钟独立侧键 · PA34 硬复位解耦设计】", [
        "• TS24CA (C393942, 4.7×1.9mm 卧贴)，贴 +Y 桥 Bottom L4 (+3.5,+16.4)，Pin3/4 金属耳接地抗侧推",
        "• 按键一端接 3V3_AON (严禁接 4.2V VBAT 防超 3.63V!)，经 R16 1kΩ 限流进 PA34 + R6 10k 下拉 + C8 100nF",
        "• 静息 0.0µA，短按唤醒/菜单，长按 10s 硬件强复位（与表冠按压彻底解耦，AI 语音长按绝不误复位！）",
    ]),
    (1170, 195, 2130, "【ENC1 2 点钟 EC06 旋按表冠 · 半档零漏电与实物复测提醒】", [
        "• 贴 Bottom L4 X=-9.5 靠 +Y 边 (避让 -X/+Y 0827 马达与 (-13.2,+11.8)/(-5.2,+16.5) M1.4 安装孔)",
        "• A/B 相经 R17/R18 10k 上拉至息屏断电域 VDD_SCR_3V3 + 10k/10nF RC 滤波进 PA26/27 (GPTIM1)，卡半档 0.00µA",
        "• 按压键接 PA37(WKUP13, 100k 上拉至 3V3_AON) 承担短按回表盘 + 长按 AI 语音 PTT",
        "• 【P0 实物复测红线】EC06/EC0601S 封装当前按典型 5.4×4.8mm 预留，投板前必用游标卡尺核对到货实物脚距与轴高！",
    ]),
    # --- Module 6 ---
    (2810, 1098, 3310, "【MK1 顶进声硅麦 + ECM 兜底】", [
        "• SPU0410HR5H-PB (C73122, 顶进声孔)",
        "• 焊盘下无穿孔防助焊剂灌死振膜!",
        "• 回流前用 Kapton 胶带封顶孔、禁洗板",
        "• 并联 J8+R22(2.2k DNP) 兜底 ¥0.5 ECM",
        "  (贴 MK1 时 R22/J8 空贴，换 ECM 时焊上)",
    ]),
    (2835, 315, 3310, "【U6 NS4150B 功放 & Q1 0827 马达】", [
        "• NS4150B (C189961 MSOP-8) 直连 DAC1P/N",
        "• PA_SHDN(PA11)+100k 下拉 → 0.1µA 休眠",
        "• VCC 星型粗线直连 J2 + 2×22µF(C59461)",
        "• 严控 8Ω 0.5W 1506 喇叭 (禁 4Ω 3W!)",
        "• PA10(GPTIM2) 驱 AO3400A+1N5819WS→0827",
        "  (固件限 PWM≤75% 且与功放峰值互斥!)",
    ]),
]

# Custom clean label offsets for ICs, connectors & switches
CUSTOM_COMP_LABELS: dict[str, dict[str, Any]] = {
    "J1":   {"des_xy": (120, 2065), "des_align": "CENTER_BOTTOM", "des_fs": 8.0, "name_xy": (120, 1982), "name_align": "CENTER_BOTTOM", "name_fs": 7.0},
    "D1":   {"des_xy": (244, 2012), "des_align": "LEFT_BOTTOM", "des_fs": 7.5, "name_xy": (244, 2000), "name_align": "LEFT_BOTTOM", "name_fs": 7.0},
    "U2":   {"des_xy": (540, 2070), "des_align": "CENTER_BOTTOM", "des_fs": 8.5, "name_xy": (540, 1958), "name_align": "CENTER_BOTTOM", "name_fs": 7.5},
    "J2":   {"des_xy": (898, 2026), "des_align": "LEFT_BOTTOM", "des_fs": 8.0, "name_xy": (898, 2014), "name_align": "LEFT_BOTTOM", "name_fs": 6.8},
    "U7":   {"des_xy": (310, 1560), "des_align": "CENTER_BOTTOM", "des_fs": 8.0, "name_xy": (310, 1485), "name_align": "CENTER_BOTTOM", "name_fs": 7.0},
    "U8":   {"des_xy": (875, 1560), "des_align": "CENTER_BOTTOM", "des_fs": 8.0, "name_xy": (875, 1485), "name_align": "CENTER_BOTTOM", "name_fs": 7.0},
    "U1A":  {"des_xy": (1715, 2092), "des_align": "CENTER_BOTTOM", "des_fs": 9.5, "name_xy": (1715, 2078), "name_align": "CENTER_BOTTOM", "name_fs": 7.8},
    "U1B":  {"des_xy": (1290, 1858), "des_align": "CENTER_BOTTOM", "des_fs": 8.5, "name_xy": (1290, 1844), "name_align": "CENTER_BOTTOM", "name_fs": 7.0},
    "J5":   {"des_xy": (2210, 1872), "des_align": "CENTER_BOTTOM", "des_fs": 8.0, "name_xy": (2210, 1802), "name_align": "CENTER_BOTTOM", "name_fs": 7.0},
    "J6":   {"des_xy": (2232, 1694), "des_align": "LEFT_BOTTOM", "des_fs": 7.8, "name_xy": (2232, 1682), "name_align": "LEFT_BOTTOM", "name_fs": 6.8},
    "LED1": {"des_xy": (2245, 1572), "des_align": "CENTER_BOTTOM", "des_fs": 7.5, "name_xy": (2245, 1528), "name_align": "CENTER_BOTTOM", "name_fs": 7.0},
    "J3":   {"des_xy": (2838, 2014), "des_align": "LEFT_BOTTOM", "des_fs": 8.5, "name_xy": (2838, 2000), "name_align": "LEFT_BOTTOM", "name_fs": 7.2},
    "U5":   {"des_xy": (3065, 1612), "des_align": "LEFT_BOTTOM", "des_fs": 8.0, "name_xy": (3065, 1598), "name_align": "LEFT_BOTTOM", "name_fs": 7.0},
    "U4":   {"des_xy": (310, 868), "des_align": "CENTER_BOTTOM", "des_fs": 8.5, "name_xy": (310, 745), "name_align": "CENTER_BOTTOM", "name_fs": 7.5},
    "U3":   {"des_xy": (810, 845), "des_align": "CENTER_BOTTOM", "des_fs": 8.5, "name_xy": (810, 768), "name_align": "CENTER_BOTTOM", "name_fs": 7.2},
    "SW1":  {"des_xy": (1310, 948), "des_align": "CENTER_BOTTOM", "des_fs": 8.0, "name_xy": (1310, 872), "name_align": "CENTER_BOTTOM", "name_fs": 7.2},
    "ENC1": {"des_xy": (1650, 535), "des_align": "CENTER_BOTTOM", "des_fs": 8.5, "name_xy": (1650, 445), "name_align": "CENTER_BOTTOM", "name_fs": 7.2},
    "MK1":  {"des_xy": (2410, 995), "des_align": "CENTER_BOTTOM", "des_fs": 8.0, "name_xy": (2410, 922), "name_align": "CENTER_BOTTOM", "name_fs": 7.0},
    "J8":   {"des_xy": (2695, 914), "des_align": "LEFT_BOTTOM", "des_fs": 7.5, "name_xy": (2695, 902), "name_align": "LEFT_BOTTOM", "name_fs": 6.8},
    "U6":   {"des_xy": (2615, 582), "des_align": "CENTER_BOTTOM", "des_fs": 8.5, "name_xy": (2615, 488), "name_align": "CENTER_BOTTOM", "name_fs": 7.2},
    "J7":   {"des_xy": (3158, 570), "des_align": "LEFT_BOTTOM", "des_fs": 8.0, "name_xy": (3158, 558), "name_align": "LEFT_BOTTOM", "name_fs": 7.0},
    "Q1":   {"des_xy": (2542, 218), "des_align": "LEFT_BOTTOM", "des_fs": 7.8, "name_xy": (2542, 206), "name_align": "LEFT_BOTTOM", "name_fs": 7.0},
    "D2":   {"des_xy": (2622, 286), "des_align": "LEFT_BOTTOM", "des_fs": 7.5, "name_xy": (2622, 274), "name_align": "LEFT_BOTTOM", "name_fs": 6.8},
    "J4":   {"des_xy": (2742, 290), "des_align": "LEFT_BOTTOM", "des_fs": 8.0, "name_xy": (2742, 278), "name_align": "LEFT_BOTTOM", "name_fs": 7.0},
}


def pick_label_pos(pts: list[list[int]]) -> tuple[tuple[float, float], str, float]:
    """Choose the longest horizontal segment (falling back to longest segment) for a crisp non-overlapping label."""
    best_h = None
    best_any = None
    for a, b in zip(pts, pts[1:]):
        dx = abs(b[0] - a[0])
        dy = abs(b[1] - a[1])
        dist = dx + dy
        if dy == 0 and (best_h is None or dx > best_h[0]):
            best_h = (dx, a, b)
        if best_any is None or dist > best_any[0]:
            best_any = (dist, a, b)
    seg = best_h if best_h is not None else best_any
    assert seg is not None
    _, a, b = seg
    mx = (a[0] + b[0]) / 2.0
    my = (a[1] + b[1]) / 2.0
    return ((mx, my + 2.0), "CENTER_BOTTOM", 7.0)


def main() -> None:
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    prefix_lines, sch_records, sym_info = parse_esch2(SCH_PATH)

    dochead = None
    meta = None
    orig_comps: dict[str, tuple[dict, dict]] = {}
    orig_attrs_by_parent: dict[str, list[tuple[dict, dict]]] = defaultdict(list)

    for h, b in sch_records:
        t = h["type"]
        if t == "DOCHEAD":
            dochead = (h, b)
        elif t == "META":
            meta = (h, b)
        elif t == "COMPONENT":
            orig_comps[h["id"]] = (h, b)
        elif t == "ATTR" and b:
            orig_attrs_by_parent[b.get("parentId", "")].append((h, b))

    assert dochead and meta, "Missing DOCHEAD or META in P1.esch2"

    frame_cid = None
    real_comp_by_des: dict[str, str] = {}
    flag_template: dict[str, tuple[dict, list[tuple[dict, dict]]]] = {}

    for cid, (ch, cb) in orig_comps.items():
        attrs = orig_attrs_by_parent[cid]
        amap = {ab["key"]: ab for _, ab in attrs}
        suuid = amap.get("Symbol", {}).get("value", "")
        stitle = sym_info.get(suuid, {}).get("title", "")
        des = amap.get("Designator", {}).get("value", "")
        if "Drawing-Symbol" in stitle or "Sheet" in stitle or amap.get("Title Block"):
            frame_cid = cid
        elif des and not des.startswith("FLAG") and "NetFlag" not in stitle and "Global Net Name" not in amap:
            pid_str = str(cb.get("partId") or "")
            if des == "U1" and pid_str.endswith(".1"):
                real_comp_by_des["U1A"] = cid
            elif des == "U1" and pid_str.endswith(".2"):
                real_comp_by_des["U1B"] = cid
            else:
                real_comp_by_des[des] = cid
        else:
            gn = amap.get("Global Net Name", {}).get("value") or amap.get("Name", {}).get("value")
            if gn and gn not in flag_template:
                flag_template[gn] = (cb, attrs)

    assert frame_cid is not None, "Missing Drawing-Symbol frame in P1.esch2"
    assert set(real_comp_by_des.keys()) == set(PLACE.keys()), (
        f"Component mismatch: esch2={sorted(real_comp_by_des.keys())} vs PLACE={sorted(PLACE.keys())}"
    )
    for req_net in ("5V_IN", "VBAT", "3V3_AON", "VDD_SCR_3V3", "GND"):
        assert req_net in flag_template, f"Missing power flag template for {req_net}"

    part_nets: dict[str, dict[str, str]] = {}
    part_vals: dict[str, str] = {}
    for p in design["parts"]:
        if p.get("units"):
            for u in p["units"]:
                part_nets[f"{p['id']}{u['id']}"] = u["pins"]
                part_vals[f"{p['id']}{u['id']}"] = p.get("value", "")
        else:
            part_nets[p["id"]] = p["pins"]
            part_vals[p["id"]] = p.get("value", "")

    P: dict[str, dict[str, dict]] = {}
    nc_markers: list[tuple[str, float, float]] = []
    for ref, (cx, cy, rot) in PLACE.items():
        cid = real_comp_by_des[ref]
        _, cb_cur = orig_comps[cid]
        amap = {ab["key"]: ab for _, ab in orig_attrs_by_parent[cid]}
        suuid = amap["Symbol"]["value"]
        si = sym_info[suuid]
        part_id = str(cb_cur.get("partId") or "")
        pins_src = si["pins_by_part"].get(part_id, si["pins"]) if part_id else si["pins"]
        P[ref] = {}
        for pnum, pi in pins_src.items():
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

    # 1. Sheet frame component (A1 3360 x 2360)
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
            nb["value"] = "A1"
        elif k == "X Region Count":
            nb["value"] = "16"
        elif k == "Y Region Count":
            nb["value"] = "10"
        elif k == "Title Block":
            nb["value"] = "0"
        out_records.append(({"type": "ATTR", "ticket": next_t(), "id": ah["id"]}, nb))

    # 2. Top Chinese Master Title Banner, 6 Module Frames & 16 Dashed Note Cards
    z = 20
    out_records.append(
        make_rect(35, 2240, 3325, 2320, z=z, stroke="#1E3A5F", stroke_width=1.8, fill="#EAF1F8", fill_style="SOLID")
    )
    z += 1
    out_records.append(
        make_text(
            55, 2285,
            "Dyad Band 可拆屏幕模块原理图 — Dyad_V1_Screen v2（方案 B：9.40 mm 长续航全语音手表版 · L 型 4 层 0.80 mm · 全 0603 基础库）",
            z=z, size=16.5, color="#0F172A", bold=True,
        )
    )
    z += 1
    out_records.append(
        make_text(
            55, 2255,
            "主控: SF32LB52-MOD-N16R8 (C42924267) ｜ 屏: 黄山派 1.85\" 22P AMOLED ｜ 电源: TP4057(147mA) + 双 RT9080-33GJ5 ｜ 传感: BMI270(0x68)+TMAG5273A1(0x35)+LTR-329(0x29) ｜ 语音/交互: 顶进声硅麦+NS4150B+1506喇叭+0827马达+EC06表冠+TS24CA侧键",
            z=z, size=8.8, color="#334155", bold=False,
        )
    )
    z += 1

    for bidx in ("1", "2", "3", "4", "5", "6"):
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
        out_records.append(make_text(x1 + 14, y2 - 22, bm["zh_title"], z=z, size=11.8, color="#0F2942", bold=True))
        z += 1
        out_records.append(make_text(x1 + 14, y2 - 41, bm["desc"], z=z, size=7.8, color="#334155"))
        z += 1
        out_records.append(make_text(x1 + 14, y2 - 56, bm["desc2"], z=z, size=7.4, color="#475569"))
        z += 1

    for nx1, ny2, nx2, ntitle, nlines in NOTE_CARDS:
        line_step = 13.5
        ny1 = ny2 - (21 + len(nlines) * line_step + 8)
        out_records.append(
            make_rect(
                nx1, ny1, nx2, ny2,
                z=z, stroke="#64748B", stroke_style="SHORT_DASH", stroke_width=0.85,
                fill="#F8FAFC", fill_style="SOLID", radius=4,
            )
        )
        z += 1
        ty = ny2 - 17
        out_records.append(make_text(nx1 + 8, ty, ntitle, z=z, size=8.2, color="#0F4C81", bold=True))
        z += 1
        for line_txt in nlines:
            ty -= line_step
            out_records.append(make_text(nx1 + 8, ty, line_txt, z=z, size=7.2, color="#334155"))
            z += 1

    # 3. Real Components (emit U1B before U1A so multi-part U1A 50p is latest in order)
    z = 500
    comp_order = sorted(PLACE.keys(), key=lambda r: (0 if r == "U1B" else 1, r))
    custom_pads = {"J1", "J2", "J4", "J5", "J6", "J7", "J8", "ENC1"}
    for ref in comp_order:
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
        is_custom = ref in custom_pads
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
                name_xy, name_align, name_fs = (cx, cy - 15), "CENTER_BOTTOM", 7.0
        else:
            des_xy, des_align, des_fs = (cx, cy + 25), "CENTER_BOTTOM", 8.0
            name_xy, name_align, name_fs = (cx, cy - 30), "CENTER_BOTTOM", 7.5

        has_value_attr = False
        val_display = f"{part_vals.get(ref, '')} 0603" if is_passive else part_vals.get(ref, "")
        for ah, ab in orig_attrs_by_parent[cid]:
            nab = dict(ab)
            k = nab["key"]
            if (is_passive or is_custom) and k in ("Supplier", "Supplier Part"):
                continue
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
                has_value_attr = True
                nab["value"] = val_display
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
                else:
                    nab["valueVisible"] = False
                    nab["keyVisible"] = False
            out_records.append(({"type": "ATTR", "ticket": next_t(), "id": ah["id"]}, nab))

        if not has_value_attr:
            out_records.append(
                (
                    {"type": "ATTR", "ticket": next_t(), "id": next_id(f"val:{cid}")},
                    {
                        "x": name_xy[0],
                        "y": name_xy[1],
                        "rotation": 0,
                        "color": "#1E40AF" if is_passive else None,
                        "fontFamily": None,
                        "fontSize": name_fs,
                        "fontWeight": False,
                        "italic": False,
                        "underline": False,
                        "strikeout": False,
                        "align": name_align,
                        "value": val_display,
                        "keyVisible": False,
                        "valueVisible": is_passive,
                        "key": "Value",
                        "fillColor": None,
                        "parentId": cid,
                        "zIndex": z,
                        "groupId": "",
                        "locked": False,
                        "yAxisDirection": "up",
                    },
                )
            )
            z += 1

    # 3b. Restore all NO_CONNECT (green X) markers at exact pin coordinates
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

    # 5. Merge connected wire islands per net
    fl_pts_by_net: dict[str, set[tuple[int, int]]] = defaultdict(set)
    for fl in flags:
        fl_pts_by_net[fl["net"]].add((fl["at"][0], fl["at"][1]))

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
            if wi.get("label", True) and label_spec is None:
                label_spec = pick_label_pos(pts)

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

    print(
        f"OK: Updated P1.esch2 ({len(all_lines)} lines)!\n"
        f"  Sheet: A1 ({SHEET_W}x{SHEET_H}), {len(PLACE)} units, {len(nc_markers)} NC markers, {len(flags)} power flags\n"
        f"  Wire groups: {emitted_wire_groups} islands ({emitted_net_labels} horizontal signal labels)\n"
        f"  Chinese annotations: 1 master banner + 6 module headers + {len(NOTE_CARDS)} tailored IC/circuit note cards"
    )


if __name__ == "__main__":
    main()
