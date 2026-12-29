#!/usr/bin/env python3
"""
Reproducible Desktop Dual-Bay Magnetic Charging Dock (SplitBand_V1_ChargeDock v2)
Schematic Layout, Zero-Overlap Net-Label Optimization, and Chinese Annotation Generator.

- Preserves all embedded SYMBOL/FOOTPRINT/DEVICE docs and every existing COMPONENT
  id / Unique ID / Device / Footprint / Supplier Part so PCB1.epcb2 stays 100% synced.
- Enforces strict 5-unit schematic grid on all wire vertices and power flags.
- Merges touching wire segments per connected island into one WIRE group and omits
  ATTR(NET) on power/GND islands with power flags (zero duplicate power/GND text).
- Expands sheet P1 to spacious A3 canvas (1680 x 1170) with top banner, 2 module
  headers, 4 tailored Chinese circuit note cards, and real passive values.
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
    return hashlib.sha256(f"dyad-chargedock-sch-v2:{_id_seq}:{seed}".encode()).hexdigest()[:16]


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
    "J1": (230, 740, 0),
    "R1": (390, 590, 270),
    "R2": (470, 590, 270),
    "C3": (410, 800, 270),
    "F1": (540, 860, 0),
    "D1": (680, 790, 270),
    "C1": (780, 790, 270),
    "C2": (870, 790, 270),
    "R3": (980, 800, 270),
    "LED1": (975, 700, 90),     # Pin1 A at (980,720), Pin2 K at (980,680)
    "J2": (1450, 820, 0),
    "J3": (1450, 560, 0),
}

CUSTOM_COMP_LABELS: dict[str, dict[str, Any]] = {
    "J1": {
        "des_xy": (210, 777), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (210, 686), "name_align": "LEFT_BOTTOM", "name_fs": 8.0,
    },
    "F1": {
        "des_xy": (540, 870), "des_align": "CENTER_BOTTOM", "des_fs": 8.0,
        "name_xy": (540, 842), "name_align": "CENTER_BOTTOM", "name_fs": 7.5,
    },
    "D1": {
        "des_xy": (695, 793), "des_align": "LEFT_BOTTOM", "des_fs": 7.5,
        "name_xy": (695, 782), "name_align": "LEFT_BOTTOM", "name_fs": 7.0,
    },
    "LED1": {
        "des_xy": (1000, 704), "des_align": "LEFT_BOTTOM", "des_fs": 7.5,
        "name_xy": (1000, 692), "name_align": "LEFT_BOTTOM", "name_fs": 7.0,
    },
    "J2": {
        "des_xy": (1435, 858), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (1460, 858), "name_align": "LEFT_BOTTOM", "name_fs": 7.5,
    },
    "J3": {
        "des_xy": (1435, 598), "des_align": "LEFT_BOTTOM", "des_fs": 8.5,
        "name_xy": (1460, 598), "name_align": "LEFT_BOTTOM", "name_fs": 7.5,
    },
}

FRAMES = {
    "1": [45, 45, 1095, 1060],
    "2": [1135, 45, 1635, 1060],
}

BLOCK_META = {
    "1": {
        "zh_title": "模块一：USB-C 5V 供电入口、CC 识别与过流/TVS 保护（USB_C_6P_INPUT_AND_PROTECT）",
        "desc": "功能：6P USB-C (双 5.1kΩ CC 兼容 C-to-C) → 100nF 滤波 → 500mA 自恢复 PPTC → SMF5.0A TVS → 10µF/100nF 稳压 + 电源灯",
        "desc2": "供电域：VBUS_RAW → 5V_DOCK (双工位满载 152mA，PPTC 500mA 具 3.3× 裕量) ｜ 走线：5V_DOCK 24mil 压降 <5mV",
    },
    "2": {
        "zh_title": "模块二：双工位对称 3-Pin 磁吸弹簧顶针（DUAL_SYM_3PIN_POGO）",
        "desc": "功能：左工位充腕带底座 (J2) + 右工位充可拆屏幕 (J3)",
        "desc2": "引脚序：[GND]-[5V_DOCK]-[GND] 4.0mm 对称防反接 · 契约 CPL-02",
    },
}

NOTE_CARDS: list[tuple[int, int, int, str, list[str]]] = [
    (
        65, 480, 1075,
        "【J1 / R1-R2 / C3】USB-C 6P 仅供电母座与 CC 下拉识别网络",
        [
            "• J1: TYPE-C 6P 贴片母座 (C456012)，仅引出双路 VBUS / GND、CC1 / CC2 与金属外壳地 EH (Pin7)",
            "• R1 / R2 (5.1kΩ 0603 C23186): 分别独立下拉 CC1 / CC2 至 GND，100% 兼容 USB-C to C 充电头协议请求 5V 输出",
            "• C3 (100nF 0603 C14663): 位于 PPTC 保险丝前级，就近滤除 VBUS_RAW 电源入口高频纹波",
        ],
    ),
    (
        65, 360, 1075,
        "【F1 / D1 / C1-C2】500mA 自恢复过流保护与 5V TVS 浪涌钳位",
        [
            "• F1: 0805L050/6XRL (C7501939) 500mA 保持 / 1A 跳闸自恢复 PPTC，防止金属异物吸到磁吸顶针导致电源短路",
            "• 负载裕量核验：底座 100mA + 屏幕 50mA + 指示灯 2mA = 152mA，仅为 PPTC 保持电流的 30.4%（3.3× 安全裕量）",
            "• D1: SMF5.0A (C193402) 5V 单向 TVS 管，吸收热插拔浪涌与静电；C1 (10µF C19702) + C2 (100nF C14663) 稳定 5V_DOCK",
        ],
    ),
    (
        65, 240, 1075,
        "【R3 / LED1】充电座通电状态微光指示灯",
        [
            "• LED1: KT-0603W (C2290) 暖白 0603 贴片 LED + R3 (1kΩ 0603 C21190)，限流约 2mA 柔光常亮指示底座已通 5V 电",
            "• 全板无源件统一 0603 基础库物料，2 层 1.60mm HASL 常规工艺，零换料费、极易手工焊接调试",
        ],
    ),
    (
        1155, 420, 1615,
        "【J2 / J3】双工位对称 3-Pin 镀金弹簧顶针（CPL-02）",
        [
            "• 选型：6 颗 YTC1P-8530-01 (C5221283) 贴片镀金弹簧顶针",
            "• 机械规格：底座 Ø2.0mm / 针管 Ø1.5mm，自由高 11.5mm，",
            "  压缩工作高 10.50mm（严格匹配充电座底壳凹槽深度）",
            "• 引脚对称：[GND]-[5V_DOCK]-[GND] 沿 Y 轴 4.0mm 间距，",
            "  无论 0° / 180° 盲放均不反接，单向供电零反向抽电",
            "• 工位布局：J2 位于 X=-21.5mm 充腕带底座 (~100mA)；",
            "  J3 位于 X=+21.5mm 充可拆屏幕 (~50mA)",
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

    # --- Module 1: J1 + R1/R2 + C3 + F1 + D1 + C1/C2 + R3 + LED1 ---
    j1_b12, j1_a12, j1_eh = pt("J1", "B12"), pt("J1", "A12"), pt("J1", "7")
    j1_b9, j1_a9 = pt("J1", "B9"), pt("J1", "A9")
    j1_a5, j1_b5 = pt("J1", "A5"), pt("J1", "B5")
    r1_1, r1_2 = pt("R1", 1), pt("R1", 2)
    r2_1, r2_2 = pt("R2", 1), pt("R2", 2)
    c3_1, c3_2 = pt("C3", 1), pt("C3", 2)
    f1_1, f1_2 = pt("F1", 1), pt("F1", 2)
    d1_1, d1_2 = pt("D1", 1), pt("D1", 2)
    c1_1, c1_2 = pt("C1", 1), pt("C1", 2)
    c2_1, c2_2 = pt("C2", 1), pt("C2", 2)
    r3_1, r3_2 = pt("R3", 1), pt("R3", 2)
    led_1, led_2 = pt("LED1", 1), pt("LED1", 2)

    # J1 GND (split at T-junction [110,710])
    w("GND", [j1_b12, [110, 760], [110, 710]], label=False)
    w("GND", [j1_a12, [110, 710]], label=False)
    w("GND", [[110, 710], [110, 625]], label=False)
    flag("GND", [110, 625], "down")
    w("GND", [j1_eh, [325, 740], [325, 685]], label=False)
    flag("GND", [325, 685], "down")

    # VBUS_RAW rail (split at every T-junction so junction dots render cleanly!)
    w("VBUS_RAW", [j1_a9, [130, 720], [130, 860], [150, 860]], label=False)
    w("VBUS_RAW", [j1_b9, [150, 750], [150, 860]], label=False)
    w("VBUS_RAW", [[150, 860], [350, 860]], label=False)
    w("VBUS_RAW", [[350, 860], [350, 895]], label=False)
    flag("VBUS_RAW", [350, 895], "up")
    w("VBUS_RAW", [[350, 860], [410, 860]], label=False)
    w("VBUS_RAW", [c3_1, [410, 860]], label=False)
    w("VBUS_RAW", [[410, 860], f1_1], label=False)
    w("GND", [c3_2, [410, 755]], label=False)
    flag("GND", [410, 755], "down")

    # USB_CC1 & USB_CC2 to R1/R2 (clean horizontal labels far clear of J1!)
    w("USB_CC1", [j1_a5, [170, 740], [170, 645], [390, 645], r1_1],
      label=True, label_xy=(290, 647), align="CENTER_BOTTOM", fs=7.5)
    w("USB_CC2", [j1_b5, [155, 730], [155, 620], [470, 620], r2_1],
      label=True, label_xy=(290, 622), align="CENTER_BOTTOM", fs=7.5)
    w("GND", [r1_2, [390, 545]], label=False)
    flag("GND", [390, 545], "down")
    w("GND", [r2_2, [470, 545]], label=False)
    flag("GND", [470, 545], "down")

    # 5V_DOCK protected rail (split cleanly at every T-junction)
    w("5V_DOCK", [f1_2, [680, 860]], label=False)
    w("5V_DOCK", [[680, 860], [680, 895]], label=False)
    flag("5V_DOCK", [680, 895], "up")
    w("5V_DOCK", [d1_1, [680, 860]], label=False)
    w("5V_DOCK", [[680, 860], [780, 860]], label=False)
    w("5V_DOCK", [c1_1, [780, 860]], label=False)
    w("5V_DOCK", [[780, 860], [870, 860]], label=False)
    w("5V_DOCK", [c2_1, [870, 860]], label=False)
    w("5V_DOCK", [[870, 860], [980, 860], r3_1], label=False)

    # D1/C1/C2 shared GND
    w("GND", [d1_2, [680, 730], [780, 730]], label=False)
    w("GND", [c2_2, [870, 730], [780, 730]], label=False)
    w("GND", [c1_2, [780, 730]], label=False)
    w("GND", [[780, 730], [780, 705]], label=False)
    flag("GND", [780, 705], "down")

    # R3 -> LED_A -> LED1 -> GND (clean horizontal LED_A label on right side of wire!)
    w("LED_A", [r3_2, led_1], label=True, label_xy=(992, 746), align="LEFT_BOTTOM", fs=7.5)
    w("GND", [led_2, [980, 655]], label=False)
    flag("GND", [980, 655], "down")

    # --- Module 2: J2 (Base Bay) & J3 (Screen Bay) ---
    j2_1, j2_2, j2_3 = pt("J2", 1), pt("J2", 2), pt("J2", 3)
    w("5V_DOCK", [j2_2, [1300, 820], [1300, 860]], label=False)
    flag("5V_DOCK", [1300, 860], "up")
    w("GND", [j2_1, [1380, 800], [1380, 760]], label=False)
    w("GND", [j2_3, [1380, 840], [1380, 900], [1565, 900], [1565, 760], [1380, 760]], label=False)
    w("GND", [[1380, 760], [1380, 740]], label=False)
    flag("GND", [1380, 740], "down")

    j3_1, j3_2, j3_3 = pt("J3", 1), pt("J3", 2), pt("J3", 3)
    w("5V_DOCK", [j3_2, [1300, 560], [1300, 600]], label=False)
    flag("5V_DOCK", [1300, 600], "up")
    w("GND", [j3_1, [1380, 540], [1380, 500]], label=False)
    w("GND", [j3_3, [1380, 580], [1380, 640], [1565, 640], [1565, 500], [1380, 500]], label=False)
    w("GND", [[1380, 500], [1380, 480]], label=False)
    flag("GND", [1380, 480], "down")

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
    adj, decl = defaultdict(set), defaultdict(set)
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
    P = {}
    for ref, (cx, cy, rot) in PLACE.items():
        cid = real_comp_by_des[ref]
        suuid = {ab["key"]: ab for _, ab in orig_attrs[cid]}["Symbol"]["value"]
        P[ref] = {}
        for pnum, pi in sym_info[suuid]["pins"].items():
            rx, ry = rot_pt(pi["local"][0], pi["local"][1], rot)
            sx, sy = num_clean(cx + rx), num_clean(cy + ry)
            nv = part_nets.get(ref, {}).get(pnum, "")
            P[ref][pnum] = {"x": sx, "y": sy, "net": nv, "name": pi["name"], "pinId": pi["pinId"]}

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

    # 2. Banner, 2 Module Frames, 4 Chinese Note Cards
    z = 20
    out_records.append(make_rect(45, 1082, 1635, 1144, z=z, stroke="#1E3A5F", stroke_width=1.5, fill="#EAF1F8", fill_style="SOLID"))
    z += 1
    out_records.append(make_text(
        60, 1116,
        "Dyad Band v2.0 桌面双位磁吸充电座原理图 — SplitBand_V1_ChargeDock v2（80.0×26.0×1.60mm · 2层 HASL）",
        z=z, size=13.5, color="#0F172A", bold=True,
    ))
    z += 1
    out_records.append(make_text(
        60, 1092,
        "电源输入: 6P 仅供电 USB-C (双 5.1kΩ CC 兼容 C-to-C) ｜ 保护: 500mA 自恢复 PPTC + SMF5.0A TVS ｜ 输出: 双工位对称 3-Pin 镀金弹簧顶针 ｜ 契约: CPL-02",
        z=z, size=8.0, color="#334155",
    ))
    z += 1

    for bidx in ("1", "2"):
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

    # 3. 12 Real Components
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
        f"OK [ChargeDock]: Updated P1.esch2 ({len(prefix_lines) + len(sch_lines)} lines) & design.json | "
        f"A3 ({SHEET_W}x{SHEET_H}), 12 comps, {len(flags)} flags, {wg_cnt} wire groups ({lbl_cnt} signal labels)"
    )


if __name__ == "__main__":
    main()
