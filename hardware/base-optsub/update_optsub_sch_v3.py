#!/usr/bin/env python3
"""
Reproducible Optical + Skin Temp Subboard (SplitBand_V1_Base_OptSub v3)
Schematic Layout, Zero-Overlap Net-Label Optimization, and Chinese Annotation Generator.

- Preserves all embedded SYMBOL/FOOTPRINT/DEVICE docs and every existing COMPONENT
  id / Unique ID / Device / Footprint / Supplier Part so PCB1.epcb2 stays 100% synced.
- Preserves all 4 NO_CONNECT markers at updated pin coordinates; enforces 5-unit grid.
- Merges touching wire segments per connected island into one WIRE group and omits
  ATTR(NET) on power/GND islands with power flags (zero duplicate power text).
- Expands sheet P1 to spacious A3 canvas (1680 x 1170) with top banner, 3 module
  headers, tailored Chinese IC/circuit note cards, and real passive values.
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

SHEET_W = 1680
SHEET_H = 1170

_id_seq = 0


def next_id(seed: str) -> str:
    global _id_seq
    _id_seq += 1
    return hashlib.sha256(f"dyad-optsub-sch-v3:{_id_seq}:{seed}".encode()).hexdigest()[:16]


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
    return (round(dx * math.cos(r) - dy * math.sin(r), 4), round(dx * math.sin(r) + dy * math.cos(r), 4))


def num_clean(v: float) -> int | float:
    return int(round(v)) if abs(v - round(v)) < 1e-6 else round(v, 3)


def parse_esch2(path: Path) -> tuple[list[str], list[tuple[dict, dict | None]], dict[str, dict]]:
    raw_lines = path.read_text(encoding="utf-8").splitlines()
    sch_head_idx = -1
    for i, line in enumerate(raw_lines):
        if "||" not in line:
            continue
        h_s, b_s = line.split("||", 1)
        h = json.loads(h_s)
        if h.get("type") == "DOCHEAD" and json.loads(b_s.rstrip("|")).get("docType") == "SCH_PAGE":
            sch_head_idx = i
    if sch_head_idx < 0:
        raise RuntimeError("No SCH_PAGE DOCHEAD found")

    prefix_lines = raw_lines[:sch_head_idx]
    sch_raw = raw_lines[sch_head_idx:]

    docs, cur = [], []
    for l in prefix_lines:
        if "||" not in l:
            continue
        h_s, b_s = l.split("||", 1)
        h = json.loads(h_s)
        bs = b_s.rstrip("|")
        b = json.loads(bs) if bs else None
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
            title, bbox, pins_raw, pattrs = "", None, [], {}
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
                    pattrs.setdefault(b["parentId"], {})[b["key"]] = b["value"]
            pins_map = {}
            for pid, px, py, plen, prot in pins_raw:
                pnum = str(pattrs.get(pid, {}).get("Pin Number", ""))
                pname = str(pattrs.get(pid, {}).get("Pin Name", ""))
                pins_map[pnum] = {"pinId": pid, "local": (px, py), "len": plen, "rot": prot, "name": pname}
            sym_info[suuid] = {"title": title, "bbox": bbox, "pins": pins_map}

    sch_records = []
    for l in sch_raw:
        if "||" not in l:
            continue
        h_s, b_s = l.split("||", 1)
        h = json.loads(h_s)
        bs = b_s.rstrip("|")
        b = json.loads(bs) if bs else None
        sch_records.append((h, b))

    return prefix_lines, sch_records, sym_info


PLACE: dict[str, tuple[int, int, int]] = {
    "J1": (190, 740, 180),
    "U1": (980, 845, 0),
    "R2": (835, 800, 270),
    "R1": (1160, 900, 0),
    "C1": (1330, 855, 270),
    "C2": (1430, 855, 270),
    "U2": (980, 310, 0),
    "C3": (1270, 300, 270),
}

CUSTOM_COMP_LABELS: dict[str, dict[str, Any]] = {
    "J1": {
        "des_xy": (168, 792), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (190, 792), "name_align": "LEFT_BOTTOM", "name_fs": 8.0,
    },
    "U1": {
        "des_xy": (950, 882), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (950, 810), "name_align": "LEFT_BOTTOM", "name_fs": 8.5,
    },
    "U2": {
        "des_xy": (945, 342), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (945, 268), "name_align": "LEFT_BOTTOM", "name_fs": 8.5,
    },
    "R2": {
        "des_xy": (823, 802), "des_align": "RIGHT_BOTTOM", "des_fs": 7.5,
        "name_xy": (823, 791), "name_align": "RIGHT_BOTTOM", "name_fs": 7.5,
    },
}

FRAMES = {
    "1": [45, 45, 585, 1060],
    "2": [625, 555, 1635, 1060],
    "3": [625, 45, 1635, 520],
}

BLOCK_META = {
    "1": {
        "zh_title": "模块一：8-Pin 光学子板 FPC 接口（OPT_FPC_8P）",
        "desc": "功能：经 15-20mm A型 FFC 对接主板 J3，引入 3.3V 与 I2C1",
        "desc2": "供电域：VDD_3V3 / GND ｜ 信号：I2C1_SDA · I2C1_SCL · OPT_INT",
    },
    "2": {
        "zh_title": "模块二：525nm 绿光 PPG 心率传感器（PPG_EM7028 · I2C1 0x24）",
        "desc": "功能：EM7028 一体化光电心率模组 + R1(10Ω) 限流保护 + R2(0Ω) LED1/LED2 跳线 + 10µF/100nF 双电容退耦",
        "desc2": "供电域：VDD_3V3 (L1 GND 铺铜仅限本岛) ｜ 信号：I2C1_SDA · I2C1_SCL · OPT_INT ｜ 贴装：底面 L2 (0, 0)mm",
    },
    "3": {
        "zh_title": "模块三：±0.1°C 医疗级皮温传感器（SKIN_TEMP_TMP117 · I2C1 0x48 · 独立热岛）",
        "desc": "功能：TMP117AIDRVR 高精度皮温检测 + 100nF 退耦 ｜ 热隔离：Y=-3.00mm 横置 6.40×0.90mm 铣槽 + 禁铺铜",
        "desc2": "供电域：VDD_3V3 (双侧 1.90mm 细桥低导热) ｜ 接口：I2C1_SDA · I2C1_SCL (ADD0=GND→0x48) ｜ 底面 (0,-5.20)mm",
    },
}

NOTE_CARDS: list[tuple[int, int, int, str, list[str]]] = [
    (
        65, 570, 565,
        "【J1】FH34SRJ-8S-0.5SH(50) (C88372) 双触点翻盖 FPC 接口",
        [
            "• 广濑 0.5mm 间距 8-Pin 上下双触点翻盖座 (H=1.00mm，耐 260°C LCP)",
            "• 贴装于子板顶面 L1 (0, +4.51)mm 朝 +Y，配 15~20mm A型 FFC 连主板 J3",
            "• Pin1 & 金属安装脚 Pin0 实接公共地 GND，提升排线屏蔽与 ESD 能力",
            "• Pin3 引入主板 VDD_3V3；I2C1 4.7kΩ 上拉电阻位于主板侧 (R10/R11)",
            "• Pin7 (OPT_INT) 回传 EM7028 心率/接近中断至 nRF52840 P1.06",
            "• Pin2 (VBAT) / Pin4 (OPT_PWR_EN) / Pin8 (OPT_RST) 本版标 NC 预留，",
            "  供 EVT-2 无缝升级 MAX86141 + MAX32664C 高精度血氧子板",
            "• 工艺提示：2 层 0.80mm ENIG 沉金，手焊 J1 建议 138°C 低温锡铋膏",
        ],
    ),
    (
        645, 725, 1615,
        "【U1 / R1-R2 / C1-C2】EM7028 (C91478) 525nm 绿光 PPG 心率电路",
        [
            "• U1: EM7028 一体化 525nm 绿光反射式心率传感器 (DFN-8 4.2×1.4mm)，I2C1 地址 0x24，底面 (0,0)mm 正对光学窗",
            "• R1 (10Ω 0402): 按手册 Fig.14/15 串入 LEDA 支路，抑制绿光 LED 脉冲电流尖峰并便于拆阻实测 LED 功耗",
            "• R2 (0Ω 0402): 按手册短接 LED1 (Pin3) 与 LED2 (Pin4)，配置为标准 HRS2 驱动模式",
            "• C1 (10µF 0603 C19702) + C2 (100nF 0402 C1525): 紧贴 VDD/LEDA 吸收大电流脉冲，防止 3.3V 轨跌落干扰皮温",
            "• OPT_INT (Pin2): 心率数据就绪 / 佩戴接近中断输出，直连主板 P1.06",
        ],
    ),
    (
        645, 210, 1615,
        "【U2 / C3】TMP117AIDRVR (C699536) 医疗级皮肤温度传感器（独立隔热岛）",
        [
            "• U2: TI TMP117AIDRVR (WSON-6 2.0×2.0mm)，±0.1°C 医疗级精度、16-bit 分辨率，与 EM7028 共用 I2C1 总线",
            "• ADD0 (Pin4) 接地设定 I2C1 地址 0x48；底部散热焊盘 EP (Pin7) 实接 GND 增强与底壳皮肤测温导热片热耦合",
            "• ALERT (Pin3) 轮询采样模式未使用规范标 NC；C3 (100nF 0402) 紧贴 V+ (Pin5) 局部滤波去耦",
            "• PCB 热隔离设计：位于底面 L2 (0, -5.20)mm，与 EM7028 之间由横置 6.40×0.90mm 隔热铣槽隔离且本岛禁止铺铜",
        ],
    ),
]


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
            raise RuntimeError(f"Off-grid pin {ref}.{snum} at ({x},{y})")
        return [x, y]

    def w(net: str, pts: list[list[int]], label: bool = False,
          label_xy: tuple[float, float] | None = None, align: str = "CENTER_BOTTOM", fs: float = 7.5) -> None:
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
        wires.append({
            "net": net, "points": clean, "label": label,
            "label_xy": [num_clean(label_xy[0]), num_clean(label_xy[1])] if label_xy else None,
            "label_align": align, "label_fs": fs,
        })

    def flag(net: str, at: list[int], kind: str) -> None:
        x, y = int(at[0]), int(at[1])
        if x % 5 != 0 or y % 5 != 0:
            raise RuntimeError(f"Off-grid flag {net} at ({x},{y})")
        flags.append({"net": net, "at": [x, y], "kind": kind})

    # --- Module 1: J1 (OPT_FPC_8P) ---
    j1_0 = pt("J1", 0)
    j1_1, j1_3, j1_5, j1_6, j1_7 = pt("J1", 1), pt("J1", 3), pt("J1", 5), pt("J1", 6), pt("J1", 7)
    w("GND", [j1_0, [115, 775], [115, 650]], label=False)
    flag("GND", [115, 650], "down")
    w("GND", [j1_1, [245, 705], [245, 640]], label=False)
    flag("GND", [245, 640], "down")
    w("VDD_3V3", [j1_3, [305, 725], [305, 650], [335, 650], [335, 665]], label=False)
    flag("VDD_3V3", [335, 665], "up")
    w("I2C1_SDA", [j1_5, [355, 745]], label=True, label_xy=(225, 746.5), align="LEFT_BOTTOM", fs=7.0)
    w("I2C1_SCL", [j1_6, [355, 755]], label=True, label_xy=(225, 756.5), align="LEFT_BOTTOM", fs=7.0)
    w("OPT_INT", [j1_7, [355, 765]], label=True, label_xy=(225, 766.5), align="LEFT_BOTTOM", fs=7.0)

    # --- Module 2: U1 (EM7028) + R1 (10R) + R2 (0R) + C1 (10uF) + C2 (100nF) ---
    u1_1, u1_2, u1_3, u1_4 = pt("U1", 1), pt("U1", 2), pt("U1", 3), pt("U1", 4)
    u1_5, u1_6, u1_7, u1_8 = pt("U1", 5), pt("U1", 6), pt("U1", 7), pt("U1", 8)
    r1_1, r1_2 = pt("R1", 1), pt("R1", 2)
    r2_1, r2_2 = pt("R2", 1), pt("R2", 2)
    c1_1, c1_2 = pt("C1", 1), pt("C1", 2)
    c2_1, c2_2 = pt("C2", 1), pt("C2", 2)

    w("I2C1_SDA", [u1_1, [780, 865]], label=True, label_xy=(920, 866.5), align="RIGHT_BOTTOM", fs=7.0)
    w("OPT_INT", [u1_2, [780, 855]], label=True, label_xy=(920, 856.5), align="RIGHT_BOTTOM", fs=7.0)
    w("EM_LED1", [u1_3, [835, 845], r2_1], label=True, label_xy=(918, 846.5), align="RIGHT_BOTTOM", fs=7.0)
    w("EM_LED2", [u1_4, [875, 835], [875, 780], r2_2], label=True, label_xy=(922, 836.5), align="RIGHT_BOTTOM", fs=7.0)

    # Right side of U1: VDD_3V3 rail -> R1 -> EM_LEDA, C1/C2, I2C1_SCL, GND
    w("VDD_3V3", [u1_8, [1060, 865], [1060, 900]], label=False)
    w("VDD_3V3", [[1060, 900], r1_1], label=False)
    w("VDD_3V3", [[1060, 900], [1060, 930], [1330, 930]], label=False)
    w("VDD_3V3", [c1_1, [1330, 930], [1380, 930]], label=False)
    w("VDD_3V3", [c2_1, [1430, 930], [1380, 930]], label=False)
    w("VDD_3V3", [[1380, 930], [1380, 955]], label=False)
    flag("VDD_3V3", [1380, 955], "up")

    w("EM_LEDA", [u1_5, [1240, 835], [1240, 900], r1_2], label=True, label_xy=(1165, 837), align="CENTER_BOTTOM", fs=7.5)
    w("I2C1_SCL", [u1_7, [1205, 855]], label=True, label_xy=(1080, 856.5), align="LEFT_BOTTOM", fs=7.0)
    w("GND", [u1_6, [1090, 845], [1090, 775], [1330, 775]], label=False)
    w("GND", [c1_2, [1330, 775], [1380, 775]], label=False)
    w("GND", [c2_2, [1430, 775], [1380, 775]], label=False)
    w("GND", [[1380, 775], [1380, 750]], label=False)
    flag("GND", [1380, 750], "down")

    # --- Module 3: U2 (TMP117AIDRVR) + C3 (100nF) — ZERO wire crossings! ---
    u2_1, u2_2, u2_4, u2_5, u2_6, u2_7 = pt("U2", 1), pt("U2", 2), pt("U2", 4), pt("U2", 5), pt("U2", 6), pt("U2", 7)
    c3_1, c3_2 = pt("C3", 1), pt("C3", 2)

    w("I2C1_SCL", [u2_1, [780, 315]], label=True, label_xy=(915, 316.5), align="RIGHT_BOTTOM", fs=7.0)
    w("GND", [u2_2, [895, 305], [895, 245]], label=False)
    flag("GND", [895, 245], "down")

    w("I2C1_SDA", [u2_6, [1205, 315]], label=True, label_xy=(1075, 316.5), align="LEFT_BOTTOM", fs=7.0)
    w("VDD_3V3", [u2_5, [1220, 305], [1220, 320], c3_1], label=False)
    w("VDD_3V3", [c3_1, [1270, 365]], label=False)
    flag("VDD_3V3", [1270, 365], "up")

    w("GND", [u2_4, [1085, 295], [1085, 260], [1270, 260]], label=False)
    w("GND", [u2_7, [1055, 325], [1055, 410], [1355, 410], [1355, 260], [1270, 260]], label=False)
    w("GND", [c3_2, [1270, 260], [1270, 240]], label=False)
    flag("GND", [1270, 240], "down")

    # Verify all non-NC pins wired
    missing = [f"{r}.{n}({p['net']})" for r, pm in P.items() for n, p in pm.items()
               if p["net"] and p["net"] != "NC" and (r, n) not in connected]
    if missing:
        raise RuntimeError("Unwired non-NC pins: " + ", ".join(missing))

    # Verify zero cross-net touch/overlap
    def segs_of(wo):
        pts = wo["points"]
        return [(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) for i in range(len(pts) - 1)]

    def on_seg(px, py, s):
        x1, y1, x2, y2 = s
        return (x1 == x2 == px and min(y1, y2) <= py <= max(y1, y2)) or (y1 == y2 == py and min(x1, x2) <= px <= max(x1, x2))

    all_segs = [(wi["net"], s) for wi in wires for s in segs_of(wi)]
    for i in range(len(all_segs)):
        n1, s1 = all_segs[i]
        for j in range(i + 1, len(all_segs)):
            n2, s2 = all_segs[j]
            if n1 == n2:
                continue
            if on_seg(s1[0], s1[1], s2) or on_seg(s1[2], s1[3], s2) or on_seg(s2[0], s2[1], s1) or on_seg(s2[2], s2[3], s1):
                raise RuntimeError(f"Cross-net touch: {n1} {s1} vs {n2} {s2}")

    # Verify unambiguous net per connected island
    adj = defaultdict(set)
    decl = defaultdict(set)
    for wi in wires:
        pts = [(p[0], p[1]) for p in wi["points"]]
        for a, b in zip(pts, pts[1:]):
            adj[a].add(b); adj[b].add(a)
        if wi["label"]:
            for pt_xy in pts:
                decl[pt_xy].add(wi["net"])
    for fl in flags:
        xy = (fl["at"][0], fl["at"][1])
        assert xy in adj, f"Flag {fl['net']} at {xy} not on wire endpoint!"
        decl[xy].add(fl["net"])
    seen = set()
    for node in adj:
        if node in seen:
            continue
        q, comp = deque([node]), []
        seen.add(node)
        while q:
            u = q.popleft(); comp.append(u)
            for v in adj[u]:
                if v not in seen:
                    seen.add(v); q.append(v)
        nets = set()
        for u in comp:
            nets |= decl.get(u, set())
        assert len(nets) == 1, f"Island at {node} has nets={nets}"

    return wires, flags


def make_rect(x1, y1, x2, y2, *, z, stroke="#1E3A5F", stroke_style="SOLID", stroke_width=1,
              fill=None, fill_style="NONE", radius=0):
    return (
        {"type": "RECT", "ticket": z, "id": next_id(f"rect:{x1},{y1},{x2},{y2}")},
        {
            "groupId": "", "locked": False, "zIndex": z,
            "dotX1": num_clean(x1), "dotY1": num_clean(y1), "dotX2": num_clean(x2), "dotY2": num_clean(y2),
            "radiusX": radius, "radiusY": radius, "rotation": 0,
            "strokeColor": stroke, "strokeStyle": stroke_style, "fillColor": fill,
            "strokeWidth": stroke_width, "fillStyle": fill_style, "yAxisDirection": "up",
        },
    )


def make_text(x, y, value, *, z, size=9.0, color="#1E293B", bold=False, align="LEFT_BOTTOM"):
    return (
        {"type": "TEXT", "ticket": z, "id": next_id(f"text:{x},{y}:{value[:16]}")},
        {
            "x": num_clean(x), "y": num_clean(y), "rotation": 0,
            "color": color, "fontFamily": None, "fontSize": size,
            "fontWeight": bold, "italic": False, "underline": False, "strikeout": False,
            "align": align, "value": value, "fillColor": None, "zIndex": z,
            "groupId": "", "locked": False, "yAxisDirection": "up",
        },
    )


def main() -> None:
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    prefix_lines, sch_records, sym_info = parse_esch2(SCH_PATH)

    dochead, meta = None, None
    orig_comps, orig_attrs = {}, {}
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
                for lst in orig_attrs.values():
                    lst[:] = [item for item in lst if item[0]["id"] != h["id"]]
            elif b.get("parentId"):
                lst = orig_attrs.setdefault(b["parentId"], [])
                lst[:] = [item for item in lst if item[0]["id"] != h["id"]]
                lst.append((h, b))

    frame_cid = None
    real_comp_by_des = {}
    flag_template = {}
    for cid, (ch, cb) in orig_comps.items():
        attrs = orig_attrs.get(cid, [])
        amap = {ab["key"]: ab for _, ab in attrs}
        des = amap.get("Designator", {}).get("value")
        dev = str(cb.get("attrs", {}).get("DeviceName") or "")
        if "Drawing-Symbol" in dev:
            frame_cid = cid
        elif des:
            real_comp_by_des[des] = cid
        else:
            gn = amap.get("Global Net Name", {}).get("value") or amap.get("Name", {}).get("value")
            if gn and gn not in flag_template:
                flag_template[gn] = (cb, attrs)

    assert frame_cid and set(real_comp_by_des) == set(PLACE)
    part_nets = {p["id"]: p["pins"] for p in design["parts"]}
    P, nc_markers = {}, []
    for ref, (cx, cy, rot) in PLACE.items():
        cid = real_comp_by_des[ref]
        suuid = {ab["key"]: ab for _, ab in orig_attrs[cid]}["Symbol"]["value"]
        P[ref] = {}
        for pnum, pi in sym_info[suuid]["pins"].items():
            rx, ry = rot_pt(pi["local"][0], pi["local"][1], rot)
            sx, sy = num_clean(cx + rx), num_clean(cy + ry)
            nv = part_nets.get(ref, {}).get(pnum, "")
            P[ref][pnum] = {"x": sx, "y": sy, "net": nv, "name": pi["name"], "pinId": pi["pinId"]}
            if nv == "NC":
                nc_markers.append((f"{cid}-{pi['pinId']}", sx, sy))

    wires, flags = build_wires_and_flags(P)

    out_records = []
    now_ms = int(time.time() * 1000)
    dh_h, dh_b = dict(dochead[0]), dict(dochead[1])
    dh_b["updateTime"] = now_ms
    dh_b["version"] = str(now_ms)
    out_records.append((dh_h, dh_b))
    out_records.append(meta)

    ticket = 10

    def next_t():
        nonlocal ticket
        ticket += 1
        return ticket

    # 1. Sheet frame (A3 1680 x 1170)
    fh, fb = orig_comps[frame_cid]
    out_records.append(({"type": "COMPONENT", "ticket": next_t(), "id": fh["id"]}, dict(fb)))
    for ah, ab in orig_attrs[frame_cid]:
        nb = dict(ab)
        k = nb["key"]
        if k == "Width":
            nb["value"] = str(SHEET_W)
        elif k == "Height":
            nb["value"] = str(SHEET_H)
        elif k in ("Size", "Page Size"):
            nb["value"] = "A3"
        elif k == "X Region Count":
            nb["value"] = "8"
        elif k == "Y Region Count":
            nb["value"] = "6"
        elif k == "Title Block":
            nb["value"] = "0"
        out_records.append(({"type": "ATTR", "ticket": next_t(), "id": ah["id"]}, nb))

    # 2. Banner, 3 Module Frames, 3 Chinese Note Cards
    z = 20
    out_records.append(make_rect(45, 1082, 1635, 1144, z=z, stroke="#1E3A5F", stroke_width=1.5, fill="#EAF1F8", fill_style="SOLID"))
    z += 1
    out_records.append(make_text(
        60, 1116,
        "Dyad Band v2.0 可替换光学心率与皮温子板原理图 — SplitBand_V1_Base_OptSub v3（10.2×14.0×0.80mm · 2层 ENIG 沉金）",
        z=z, size=13.5, color="#0F172A", bold=True,
    ))
    z += 1
    out_records.append(make_text(
        60, 1092,
        "心率传感: EM7028 (525nm 绿光 PPG, I2C1 0x24) ｜ 皮温传感: TMP117AIDRVR (±0.1°C, I2C1 0x48, 隔热铣槽独立热岛) ｜ 接口: FH34SRJ-8S 8P FPC ｜ 契约: CPL-01 v2.0 / CPL-03 v1.3",
        z=z, size=8.0, color="#334155",
    ))
    z += 1

    for bidx in ("1", "2", "3"):
        x1, y1, x2, y2 = FRAMES[bidx]
        bm = BLOCK_META[bidx]
        out_records.append(make_rect(x1, y1, x2, y2, z=z, stroke="#1E3A5F", stroke_width=1.5))
        z += 1
        out_records.append(make_rect(x1, y2 - 64, x2, y2, z=z, stroke="#1E3A5F", stroke_width=1.0, fill="#F1F6FB", fill_style="SOLID"))
        z += 1
        out_records.append(make_text(x1 + 14, y2 - 22, bm["zh_title"], z=z, size=11.5, color="#0F2942", bold=True))
        z += 1
        out_records.append(make_text(x1 + 14, y2 - 41, bm["desc"], z=z, size=8.0, color="#334155"))
        z += 1
        out_records.append(make_text(x1 + 14, y2 - 56, bm["desc2"], z=z, size=7.5, color="#475569"))
        z += 1

    for nx1, ny2, nx2, ntitle, nlines in NOTE_CARDS:
        step = 13.5
        ny1 = ny2 - (20 + len(nlines) * step + 8)
        out_records.append(make_rect(
            nx1, ny1, nx2, ny2, z=z, stroke="#64748B", stroke_style="SHORT_DASH", stroke_width=0.8,
            fill="#F8FAFC", fill_style="SOLID", radius=4,
        ))
        z += 1
        ty = ny2 - 17
        out_records.append(make_text(nx1 + 10, ty, ntitle, z=z, size=8.2, color="#0F4C81", bold=True))
        z += 1
        for lt in nlines:
            ty -= step
            out_records.append(make_text(nx1 + 10, ty, lt, z=z, size=7.4, color="#334155"))
            z += 1

    # 3. 8 Real Components
    z = 200
    for ref in sorted(PLACE):
        cx, cy, rot = PLACE[ref]
        cid = real_comp_by_des[ref]
        ch, cb = orig_comps[cid]
        nb = dict(cb)
        nb["x"], nb["y"], nb["rotation"], nb["zIndex"] = cx, cy, rot, z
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
                des_xy, des_align, des_fs = (cx + dx_off, cy + 2), "LEFT_BOTTOM", 7.5
                name_xy, name_align, name_fs = (cx + dx_off, cy - 9), "LEFT_BOTTOM", 7.5
            else:
                des_xy, des_align, des_fs = (cx, cy + 8), "CENTER_BOTTOM", 7.5
                name_xy, name_align, name_fs = (cx, cy - 14), "CENTER_BOTTOM", 7.5
        else:
            des_xy, des_align, des_fs = (cx, cy + 25), "CENTER_BOTTOM", 8.0
            name_xy, name_align, name_fs = (cx, cy - 30), "CENTER_BOTTOM", 7.5

        for ah, ab in orig_attrs[cid]:
            nab = dict(ab)
            k = nab["key"]
            if k == "Designator":
                nab["x"], nab["y"] = des_xy
                nab["rotation"], nab["align"], nab["fontSize"] = 0, des_align, des_fs
                nab["valueVisible"], nab["keyVisible"] = True, False
            elif k == "Name":
                if is_passive:
                    nab["valueVisible"], nab["keyVisible"] = False, False
                else:
                    nab["x"], nab["y"] = name_xy
                    nab["rotation"], nab["align"], nab["fontSize"] = 0, name_align, name_fs
                    nab["valueVisible"], nab["keyVisible"] = True, False
            elif k == "Value" and is_passive:
                nab["x"], nab["y"] = name_xy
                nab["rotation"], nab["align"], nab["fontSize"] = 0, name_align, name_fs
                nab["valueVisible"], nab["keyVisible"] = True, False
                nab["color"], nab["fillColor"], nab["fontFamily"] = "#1E40AF", None, None
                nab["strikeout"], nab["underline"], nab["italic"], nab["fontWeight"] = False, False, False, False
                nab["locked"], nab["yAxisDirection"] = False, "up"
            out_records.append(({"type": "ATTR", "ticket": next_t(), "id": ah["id"]}, nab))

    # 3b. Restore all 4 NO_CONNECT markers
    for parent_pin_id, nx, ny in nc_markers:
        out_records.append((
            {"type": "ATTR", "ticket": next_t(), "id": next_id(f"nc:{parent_pin_id}")},
            {"parentId": parent_pin_id, "key": "NO_CONNECT", "x": nx, "y": ny, "value": "yes", "zIndex": z, "yAxisDirection": "up"},
        ))
        z += 1

    # 4. Power Flags
    for idx, fl in enumerate(flags):
        net, (fx, fy) = fl["net"], fl["at"]
        tpl_cb, tpl_attrs = flag_template[net]
        fcid = next_id(f"flag:{idx}:{net}:{fx},{fy}")
        fcb = dict(tpl_cb)
        fcb["x"], fcb["y"], fcb["rotation"], fcb["zIndex"] = fx, fy, 0, z
        out_records.append(({"type": "COMPONENT", "ticket": next_t(), "id": fcid}, fcb))
        z += 1
        for _, ab in tpl_attrs:
            nab = dict(ab)
            nab["parentId"] = fcid
            if nab["key"] == "Name" and net != "GND":
                nab["fontSize"] = 7.5
                nab["valueVisible"] = True
            out_records.append(({"type": "ATTR", "ticket": next_t(), "id": next_id(f"flattr:{fcid}:{nab['key']}")}, nab))

    # 5. Connected-island WIRE groups (zero redundant power labels!)
    fl_pts_by_net = defaultdict(set)
    for fl in flags:
        fl_pts_by_net[fl["net"]].add((fl["at"][0], fl["at"][1]))

    parent_idx = list(range(len(wires)))

    def find(i):
        while parent_idx[i] != i:
            parent_idx[i] = parent_idx[parent_idx[i]]
            i = parent_idx[i]
        return i

    pt_owner = {}
    for idx, wi in enumerate(wires):
        for p in wi["points"]:
            key = (wi["net"], p[0], p[1])
            if key in pt_owner:
                ra, rb = find(idx), find(pt_owner[key])
                if ra != rb:
                    parent_idx[rb] = ra
            else:
                pt_owner[key] = idx

    islands = defaultdict(list)
    for idx in range(len(wires)):
        islands[find(idx)].append(idx)

    wg_cnt, lbl_cnt = 0, 0
    for root in sorted(islands):
        idxs = islands[root]
        net = wires[idxs[0]]["net"]
        wid = next_id(f"wiregrp:{root}:{net}")
        out_records.append(({"type": "WIRE", "ticket": next_t(), "id": wid}, {"groupId": "", "locked": False, "zIndex": z}))
        z += 1
        wg_cnt += 1
        island_pts, lspec = set(), None
        for idx in idxs:
            wi = wires[idx]
            pts = wi["points"]
            for p in pts:
                island_pts.add((p[0], p[1]))
            for si in range(len(pts) - 1):
                p1, p2 = pts[si], pts[si + 1]
                out_records.append((
                    {"type": "LINE", "ticket": next_t(), "id": next_id(f"line:{wid}:{idx}:{si}")},
                    {
                        "lineGroup": wid, "startX": p1[0], "startY": p1[1], "endX": p2[0], "endY": p2[1],
                        "strokeColor": None, "strokeStyle": None, "fillColor": None,
                        "strokeWidth": None, "fillStyle": None, "yAxisDirection": "up",
                    },
                ))
            if wi["label"] and wi["label_xy"]:
                lspec = (wi["label_xy"], wi["label_align"] or "CENTER_BOTTOM", wi["label_fs"])
        if not (island_pts & fl_pts_by_net.get(net, set())):
            assert lspec is not None, f"Signal island {net} missing label"
            (lx, ly), lalign, lfs = lspec
            out_records.append((
                {"type": "ATTR", "ticket": next_t(), "id": next_id(f"netattr:{wid}")},
                {
                    "x": lx, "y": ly, "rotation": 0, "color": "#0033CC", "fontFamily": None,
                    "fontSize": lfs, "fontWeight": False, "italic": False, "underline": False, "strikeout": False,
                    "align": lalign, "value": net, "keyVisible": False, "valueVisible": True, "key": "NET",
                    "fillColor": None, "parentId": wid, "zIndex": z, "groupId": "", "locked": False, "yAxisDirection": "up",
                },
            ))
            z += 1
            lbl_cnt += 1

    out_records[0][0]["ticket"] = ticket + 1
    sch_lines = [
        f"{json.dumps(h, ensure_ascii=False, separators=(',', ':'))}||{json.dumps(b, ensure_ascii=False, separators=(',', ':'))}|"
        for h, b in out_records
    ]
    SCH_PATH.write_text("\n".join(prefix_lines + sch_lines) + "\n", encoding="utf-8")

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
        f"OK [OptSub]: Updated P1.esch2 ({len(prefix_lines) + len(sch_lines)} lines) & design.json | "
        f"A3 ({SHEET_W}x{SHEET_H}), 8 comps, {len(nc_markers)} NC, {len(flags)} flags, {wg_cnt} wire groups ({lbl_cnt} signal labels)"
    )


if __name__ == "__main__":
    main()
