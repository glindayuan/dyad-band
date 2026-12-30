#!/usr/bin/env python3
"""
Generate complete Dyad_V1_Screen v1 design.json with mathematically verified
5-unit-grid schematic placement, orthogonal wires, power flags, and initial
non-overlapping PCB placement for easyeda-eprj3 build.js.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict, deque
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DESIGN_PATH = BASE_DIR / "design.json"
GEOM_PATH = BASE_DIR / "geom.json"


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


# Spacious A2 (2360 x 1656) 4-Module Schematic Placement (all pins land on 5-unit grid)
SCH_FRAMES = {
    "1": [45, 885, 1140, 1540],
    "2": [1175, 505, 2315, 1540],
    "3": [45, 45, 1140, 855],
    "4": [1175, 45, 2315, 475],
}

SCH_PLACE: dict[str, list[int]] = {
    # --- Module 1: Symmetric 3-Pin Charging, TP4057 50mA LiPo & ADC ---
    "J1":   [110, 1345, 0],
    "D1":   [235, 1325, 270],
    "C1":   [315, 1325, 270],
    "R1":   [235, 1160, 270],
    "R2":   [235, 1060, 270],
    "U2":   [555, 1335, 0],
    "R3":   [700, 1315, 270],
    "C2":   [785, 1335, 270],
    "J2":   [920, 1345, 180],     # rot=180: Pin1 VBAT top-left (900,1355), Pin2 GND bot-left (900,1335)
    "R4":   [1005, 1345, 270],
    "R5":   [1005, 1245, 270],
    "C3":   [1085, 1245, 270],

    # --- Module 2: SF32LB52-MOD Core (U1A 50p + U1B 18p Center Shield/Internal), PA34 Reset & Debug ---
    "U1A":  [1665, 1145, 0],      # Body X=[1515..1815], Y=[890..1380]; left X=1505, bot Y=900, right X=1825
    "U1B":  [1285, 1020, 0],      # Center 12x GND LGA (49..60) + 6x internal Flash MPI2 NC (63..68)
    "C4":   [2045, 1365, 270],
    "C5":   [2125, 1365, 270],
    "R6":   [2045, 1225, 270],
    "C8":   [2125, 1225, 270],
    "J5":   [2210, 1060, 0],      # 1.27mm 6-Pin Debug clamp pads (pins at X=2145)
    "J6":   [2210, 910, 0],       # 1.27mm 2-Pin USB D+/D- pads (pins at X=2190)

    # --- Module 3: Huangshan-Pi 22-Pin 0.5mm AMOLED FPC & Touch Pull-Ups ---
    "J3":   [410, 560, 0],        # Pins 1..22 at X=380 (Y=660 down to 450), Pin 24 top (420,680), Pin 23 bot (420,430)
    "C6":   [600, 680, 270],
    "C7":   [680, 680, 270],
    "R7":   [820, 680, 270],
    "R8":   [900, 680, 270],

    # --- Module 4: DRV5032FA Always-On VBAT Hall Wakeup + Safe Divider & Status LED ---
    "U3":   [1625, 315, 0],       # Pins on left X=1600: 1:VCC(325), 2:OUT(315), 3:GND(305)
    "C9":   [1710, 315, 270],
    "R9":   [1500, 315, 180],     # rot=180: Pin1(HALL_OUT_RAW) right (1520,315), Pin2(HALL_DET#) left (1480,315)
    "R10":  [1430, 265, 270],     # Vertical 1M to GND: 1:(1430,285), 2:(1430,245)
    "R11":  [1920, 315, 0],       # Horizontal 1k LED current limit
    "LED1": [2050, 310, 180],     # rot=180: Pin1(A) left at (2030,315), Pin2(K) right at (2070,315)
}

# Initial valid non-overlapping Top-Layer PCB placement for build.js init
# (Final exact two-sided mechanical placement + 2-layer routing applied cleanly in lceda-pro!)
INIT_PCB_PLACE: dict[str, list[float]] = {
    "U1":   [560, 453, 270],
    "J3":   [1270, 770, 0],
    "U2":   [1220, 490, 0],
    "D1":   [1220, 340, 0],
    "U3":   [1080, 160, 0],
    "LED1": [1380, 160, 0],
    "J1":   [1270, 620, 0],
    "J2":   [1420, 490, 0],
    "J5":   [1270, 80, 0],
    "J6":   [1450, 260, 0],
    "C1":   [1100, 340, 0],
    "C2":   [1340, 490, 0],
    "C3":   [1420, 380, 0],
    "C4":   [1080, 490, 0],
    "C5":   [1080, 420, 0],
    "C6":   [1080, 760, 0],
    "C7":   [1080, 690, 0],
    "C8":   [1080, 260, 0],
    "C9":   [1180, 160, 0],
    "R1":   [1100, 270, 0],
    "R2":   [1200, 270, 0],
    "R3":   [1340, 410, 0],
    "R4":   [1340, 330, 0],
    "R5":   [1420, 330, 0],
    "R6":   [1080, 620, 0],
    "R7":   [1080, 560, 0],
    "R8":   [1160, 560, 0],
    "R9":   [1260, 160, 0],
    "R10":  [1260, 220, 0],
    "R11":  [1380, 220, 0],
}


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
    # MODULE 1: POWER & 50mA CHARGING
    # =========================================================================
    j1_1, j1_2, j1_3 = pt("J1", 1), pt("J1", 2), pt("J1", 3)
    d1_1, d1_2 = pt("D1", 1), pt("D1", 2)
    c1_1, c1_2 = pt("C1", 1), pt("C1", 2)
    w("5V_IN", [j1_2, d1_1], label=False)
    w("5V_IN", [d1_1, c1_1], label=False)
    w("5V_IN", [c1_1, [315, 1395]], label=False)
    flag("5V_IN", [315, 1395], "up")
    w("GND", [j1_1, [165, 1325], [165, 1280]], label=False)
    w("GND", [j1_3, [165, 1365], [165, 1325]], label=False)
    flag("GND", [165, 1280], "down")
    w("GND", [d1_2, [235, 1280]], label=False)
    flag("GND", [235, 1280], "down")
    w("GND", [c1_2, [315, 1280]], label=False)
    flag("GND", [315, 1280], "down")

    # R1/R2 VBUS_DET divider
    r1_1, r1_2 = pt("R1", 1), pt("R1", 2)
    r2_1, r2_2 = pt("R2", 1), pt("R2", 2)
    w("5V_IN", [r1_1, [235, 1210]], label=False)
    flag("5V_IN", [235, 1210], "up")
    w("VBUS_DET", [r1_2, [235, 1110], r2_1], label=False)
    w("VBUS_DET", [[235, 1110], [345, 1110]], label=True)
    w("GND", [r2_2, [235, 1015]], label=False)
    flag("GND", [235, 1015], "down")

    # U2 (TP4057-42) + R3 (20k -> 50mA) + C2 (10uF)
    u2_1, u2_2, u2_3, u2_4, u2_6 = pt("U2", 1), pt("U2", 2), pt("U2", 3), pt("U2", 4), pt("U2", 6)
    r3_1, r3_2 = pt("R3", 1), pt("R3", 2)
    c2_1, c2_2 = pt("C2", 1), pt("C2", 2)
    w("CHRG_STAT#", [u2_1, [395, 1355]], label=True)
    w("GND", [u2_2, [470, 1335], [470, 1260]], label=False)
    flag("GND", [470, 1260], "down")
    w("VBAT", [u2_3, [440, 1315], [440, 1280], [405, 1280], [405, 1300]], label=False)
    flag("VBAT", [405, 1300], "up")
    w("5V_IN", [u2_4, [645, 1315], [645, 1255], [605, 1255], [605, 1275]], label=False)
    flag("5V_IN", [605, 1275], "up")
    w("CHG_PROG", [u2_6, [700, 1355], r3_1], label=True)
    w("GND", [r3_2, [700, 1260]], label=False)
    flag("GND", [700, 1260], "down")
    w("VBAT", [c2_1, [785, 1395]], label=False)
    flag("VBAT", [785, 1395], "up")
    w("GND", [c2_2, [785, 1280]], label=False)
    flag("GND", [785, 1280], "down")

    # J2 (201022 LiPo) + R4/R5/C3 (1M/1M/100nF VBAT_ADC)
    j2_1, j2_2 = pt("J2", 1), pt("J2", 2)
    r4_1, r4_2 = pt("R4", 1), pt("R4", 2)
    r5_1, r5_2 = pt("R5", 1), pt("R5", 2)
    c3_1, c3_2 = pt("C3", 1), pt("C3", 2)
    w("VBAT", [j2_1, [865, 1355], [865, 1395]], label=False)
    flag("VBAT", [865, 1395], "up")
    w("GND", [j2_2, [865, 1335], [865, 1280]], label=False)
    flag("GND", [865, 1280], "down")
    w("VBAT", [r4_1, [1005, 1395]], label=False)
    flag("VBAT", [1005, 1395], "up")
    w("VBAT_ADC", [r4_2, [1005, 1295], r5_1], label=False)
    w("VBAT_ADC", [[1005, 1295], [1085, 1295], c3_1], label=True)
    w("GND", [r5_2, [1005, 1200]], label=False)
    flag("GND", [1005, 1200], "down")
    w("GND", [c3_2, [1085, 1200]], label=False)
    flag("GND", [1085, 1200], "down")

    # =========================================================================
    # MODULE 2: MCU SF32LB52-MOD + DECOUPLING + PA34 RESET + DEBUG
    # =========================================================================
    # U1 Left active pins: 1(GND), 4(HALL_DET#), 7(TP_INT), 10(VBUS_DET),
    # 12(USB_DM), 13(USB_DP), 14(PWR_RST), 15(TP_I2C_SDA), 17(VDD_3V3)
    u1_1 = pt("U1", 1)
    w("GND", [u1_1, [1455, 1320], [1455, 1285]], label=False)
    flag("GND", [1455, 1285], "down")

    for pnum in [4, 7, 10, 12, 13, 14, 15]:
        net = P["U1"][str(pnum)]["net"]
        x, y = pt("U1", pnum)
        w(net, [[x, y], [1395, y]], label=True)

    u1_17 = pt("U1", 17)
    w("VDD_3V3", [u1_17, [1435, 1000], [1435, 1020]], label=False)
    flag("VDD_3V3", [1435, 1020], "up")

    # U1 Bottom active pins:
    # 61(VBAT), 22(VBAT_ADC), 23(CHRG_STAT#), 24(TP_I2C_SCL), 25(STATUS_LED),
    # 26(GND), 27(VBAT), 29(DBG_TX_SWCLK), 30(DBG_RX_SWDIO)
    u1_61 = pt("U1", 61)
    w("VBAT", [u1_61, [1535, 875], [1485, 875], [1485, 895]], label=False)
    flag("VBAT", [1485, 895], "up")

    for pnum, y_row in [(22, 855), (23, 835), (24, 815), (25, 795)]:
        net = P["U1"][str(pnum)]["net"]
        x, y = pt("U1", pnum)
        w(net, [[x, y], [x, y_row], [1495, y_row]], label=True)

    u1_26 = pt("U1", 26)
    w("GND", [u1_26, [1695, 775]], label=False)
    flag("GND", [1695, 775], "down")

    u1_27 = pt("U1", 27)
    w("VBAT", [u1_27, [1715, 825], [1740, 825], [1740, 845]], label=False)
    flag("VBAT", [1740, 845], "up")

    u1_30 = pt("U1", 30)
    w("DBG_RX_SWDIO", [u1_30, [1775, 875], [1905, 875]], label=True)
    u1_29 = pt("U1", 29)
    w("DBG_TX_SWCLK", [u1_29, [1755, 855], [1905, 855]], label=True)

    # U1 Right active pins:
    # 35(GND), 38(TP_RST), 39..47(LCD_*), 48(GND)
    u1_35 = pt("U1", 35)
    w("GND", [u1_35, [1865, 1060], [1865, 1020]], label=False)
    flag("GND", [1865, 1020], "down")

    for pnum in [38, 39, 40, 41, 42, 43, 44, 45, 46, 47]:
        net = P["U1"][str(pnum)]["net"]
        x, y = pt("U1", pnum)
        w(net, [[x, y], [1940, y]], label=True)

    u1_48 = pt("U1", 48)
    w("GND", [u1_48, [1865, 1320], [1865, 1350], [1915, 1350], [1915, 1325]], label=False)
    flag("GND", [1915, 1325], "down")

    # C4 (10uF) + C5 (100nF) VSYS/VBAT decoupling
    c4_1, c4_2 = pt("C4", 1), pt("C4", 2)
    c5_1, c5_2 = pt("C5", 1), pt("C5", 2)
    w("VBAT", [c4_1, [2045, 1405], [2085, 1405]], label=False)
    w("VBAT", [c5_1, [2125, 1405], [2085, 1405]], label=False)
    w("VBAT", [[2085, 1405], [2085, 1425]], label=False)
    flag("VBAT", [2085, 1425], "up")
    w("GND", [c4_2, [2045, 1330], [2085, 1330]], label=False)
    w("GND", [c5_2, [2125, 1330], [2085, 1330]], label=False)
    w("GND", [[2085, 1330], [2085, 1310]], label=False)
    flag("GND", [2085, 1310], "down")

    # R6 (10k pull-down) + C8 (100nF) on PA34 PWR_RST
    r6_1, r6_2 = pt("R6", 1), pt("R6", 2)
    c8_1, c8_2 = pt("C8", 1), pt("C8", 2)
    w("PWR_RST", [r6_1, [2045, 1260], [2125, 1260], c8_1], label=True)
    w("GND", [r6_2, [2045, 1190], [2085, 1190]], label=False)
    w("GND", [c8_2, [2125, 1190], [2085, 1190]], label=False)
    w("GND", [[2085, 1190], [2085, 1170]], label=False)
    flag("GND", [2085, 1170], "down")

    # J5 (1.27mm 6-Pin Debug clamp pads)
    j5_1, j5_2, j5_3, j5_4, j5_5, j5_6 = [pt("J5", i) for i in range(1, 7)]
    w("5V_IN", [j5_6, [2120, 1085], [2120, 1105]], label=False)
    flag("5V_IN", [2120, 1105], "up")
    w("PWR_RST", [j5_5, [2030, 1075]], label=True)
    w("DBG_TX_SWCLK", [j5_4, [2030, 1065]], label=True)
    w("DBG_RX_SWDIO", [j5_3, [2030, 1055]], label=True)
    w("GND", [j5_2, [2100, 1045], [2100, 995]], label=False)
    flag("GND", [2100, 995], "down")
    w("VBAT", [j5_1, [2125, 1035], [2125, 1000], [2155, 1000], [2155, 1015]], label=False)
    flag("VBAT", [2155, 1015], "up")

    # J6 (1.27mm 2-Pin USB D+/D-)
    j6_1, j6_2 = pt("J6", 1), pt("J6", 2)
    w("USB_DP", [j6_1, [2090, 900]], label=True)
    w("USB_DM", [j6_2, [2090, 920]], label=True)

    # =========================================================================
    # MODULE 3: 22-PIN AMOLED FPC & TOUCH I2C PULL-UPS
    # =========================================================================
    # J3 at (410, 560, 0): active signal pins on left (X=380):
    # 2, 3, 4, 11, 12, 13, 14, 15, 16, 17(VDD_3V3), 18, 19, 20, 21, 22(GND)
    # plus mount tabs 23(420,430) & 24(420,680) -> GND
    for pnum in [2, 3, 4, 11, 12, 13, 14, 15, 16, 18, 19, 20, 21]:
        net = P["J3"][str(pnum)]["net"]
        x, y = pt("J3", pnum)
        w(net, [[x, y], [245, y]], label=True)

    j3_17 = pt("J3", 17)
    w("VDD_3V3", [j3_17, [195, 500], [195, 585], [150, 585], [150, 605]], label=False)
    flag("VDD_3V3", [150, 605], "up")

    j3_22 = pt("J3", 22)
    w("GND", [j3_22, [345, 450], [345, 405]], label=False)
    flag("GND", [345, 405], "down")

    j3_23 = pt("J3", 23)
    w("GND", [j3_23, [420, 405]], label=False)
    flag("GND", [420, 405], "down")

    j3_24 = pt("J3", 24)
    w("GND", [j3_24, [420, 705], [475, 705], [475, 675]], label=False)
    flag("GND", [475, 675], "down")

    # C6 (4.7uF) + C7 (100nF) VDD_3V3 decoupling
    c6_1, c6_2 = pt("C6", 1), pt("C6", 2)
    c7_1, c7_2 = pt("C7", 1), pt("C7", 2)
    w("VDD_3V3", [c6_1, [600, 725], [640, 725]], label=False)
    w("VDD_3V3", [c7_1, [680, 725], [640, 725]], label=False)
    w("VDD_3V3", [[640, 725], [640, 745]], label=False)
    flag("VDD_3V3", [640, 745], "up")
    w("GND", [c6_2, [600, 635], [640, 635]], label=False)
    w("GND", [c7_2, [680, 635], [640, 635]], label=False)
    w("GND", [[640, 635], [640, 615]], label=False)
    flag("GND", [640, 615], "down")

    # R7 (4.7k) + R8 (4.7k) Touch I2C pull-ups
    r7_1, r7_2 = pt("R7", 1), pt("R7", 2)
    r8_1, r8_2 = pt("R8", 1), pt("R8", 2)
    w("VDD_3V3", [r7_1, [820, 725], [860, 725]], label=False)
    w("VDD_3V3", [r8_1, [900, 725], [860, 725]], label=False)
    w("VDD_3V3", [[860, 725], [860, 745]], label=False)
    flag("VDD_3V3", [860, 745], "up")
    w("TP_I2C_SCL", [r8_2, [900, 635], [1035, 635]], label=True)
    w("TP_I2C_SDA", [r7_2, [820, 610], [1035, 610]], label=True)

    # =========================================================================
    # MODULE 4: DRV5032FA HALL WAKEUP + SAFE DIVIDER & STATUS LED
    # =========================================================================
    u3_1, u3_2, u3_3 = pt("U3", 1), pt("U3", 2), pt("U3", 3)
    c9_1, c9_2 = pt("C9", 1), pt("C9", 2)
    r9_1, r9_2 = pt("R9", 1), pt("R9", 2)
    r10_1, r10_2 = pt("R10", 1), pt("R10", 2)
    w("VBAT", [u3_1, [1290, 325], [1290, 355], [1245, 355], c9_1], label=False)
    w("VBAT", [[1245, 355], [1245, 375]], label=False)
    flag("VBAT", [1245, 375], "up")
    w("GND", [u3_3, [1290, 305], [1290, 275], [1245, 275], c9_2], label=False)
    w("GND", [[1245, 275], [1245, 255]], label=False)
    flag("GND", [1245, 255], "down")

    # U3.OUT (left side 1305,315) loops cleanly above/below? Wait: go around U3 bottom or flip U3?
    # Better: U3 at rot=180 puts Pins 1/2/3 on RIGHT facing R9 directly!!
    # Let's handle U3 rot=0 cleanly: route u3_2 left to 1300? Wait: let's check U3 rot=180!
    # Wait: if U3 is rot=0, u3_2 is at (1305,315) between u3_1(325) and u3_3(305).
    # We'll just put U3 at rot=180 in SCH_PLACE so pins face RIGHT! Wait — here we compute from actual P!
    w("HALL_OUT_RAW", [u3_2, [1300, 315], [1300, 385], [1425, 385], [1425, 315], r9_1], label=True)
    w("HALL_DET#", [r9_2, [1545, 315], r10_1], label=False)
    w("HALL_DET#", [[1545, 315], [1665, 315]], label=True)
    w("GND", [r10_2, [1545, 220]], label=False)
    flag("GND", [1545, 220], "down")

    # R11 (1k) + LED1 (KT-0603W, rot=180 -> Pin1 A left, Pin2 K right)
    r11_1, r11_2 = pt("R11", 1), pt("R11", 2)
    led_1, led_2 = pt("LED1", 1), pt("LED1", 2)
    w("STATUS_LED", [r11_1, [1800, 315]], label=True)
    w("LED_A", [r11_2, led_1], label=True)
    w("GND", [led_2, [2115, 315], [2115, 275]], label=False)
    flag("GND", [2115, 275], "down")

    # --- Mathematical Verification ---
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
    design = json.loads(DESIGN_PATH.read_text(encoding="utf-8"))
    geom = json.loads(GEOM_PATH.read_text(encoding="utf-8"))

    # Better yet: rotate U3 by 180 deg? No — let's check U3 at rot=0 vs rot=180!
    # At rot=180: Pin1(VCC) is at (+25,-10) bottom, Pin3(GND) at (+25,+10) top — inverted power!
    # At rot=0: Pin1(VCC) is TOP (-25,+10), Pin2(OUT) MID (-25,0), Pin3(GND) BOT (-25,-10)!
    # Keep power TOP and GND BOTTOM by placing U3 on the RIGHT of R9/R10 OR putting R9/R10 on the LEFT of U3?
    # Wait: if U3 is at (1560, 315, 0) with C9 at (1645, 315, 270) on right? Even cleaner:
    # Let's check! In build_wires_and_flags above, u3_2 routed neatly at x=1300 up to y=385,
    # Wait: u3_1 is at (1305,325) -> (1290,325) — THAT WOULD CROSS (1300,315)->(1300,385)!
    # Good catch! Let's place C9 at (1410, 315), U3 at (1325, 315, 0) -> No, if U3 pins are on LEFT:
    # Put C9 on LEFT of U3 (x=1225), put R9/R10 to the LEFT of U3? No, signal flows left-to-right!
    # Look at how clean U3 is if we route u3_1 UP at x=1285, u3_3 DOWN at x=1285, and u3_2 LEFT to x=1265 -> DOWN to y=260 -> RIGHT to R9!
    # Wait: u3_3 goes DOWN at x=1285, so u3_2 going LEFT to x=1265 crosses u3_3 vertically — NO!
    # u3_1 goes UP from (1305,325) -> (1285,325) -> (1285,355)!
    # u3_3 goes DOWN from (1305,305) -> (1285,305) -> (1285,275)!
    # Look at the OPEN horizontal corridor at y=315 between y=305 and y=325: it is 100% OPEN to the LEFT!!
    # So u3_2 goes LEFT from (1305,315) straight out to (1235,315) -> NO CROSSING AT ALL!
    # Place C9 at (1275,375)? Or simply place U3 at (1630,315,0) facing LEFT into R9 (1520,315,0) & R10 (1450,265,270) -> HALL_DET# on left!
    # Let's check that! U3 pins face LEFT:
    #   Pin 1 (VCC, 1605, 325) -> up to VBAT & right to C9 (1715, 315, 270)!
    #   Pin 3 (GND, 1605, 305) -> down to GND & right to C9!
    #   Pin 2 (OUT, 1605, 315) -> straight LEFT to R9 (1520, 315, 0) -> R10 (1440, 265, 270) -> HALL_DET# stub!
    # ZERO CROSSINGS! ZERO LOOPS! POWER UP, GND DOWN, SIGNAL STRAIGHT!
    SCH_PLACE["U3"]  = [1625, 315, 0]
    SCH_PLACE["C9"]  = [1710, 315, 270]
    SCH_PLACE["R9"]  = [1500, 315, 180]
    SCH_PLACE["R10"] = [1430, 265, 270]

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

    # Build clean Module 4 wiring override using the straight-left Hall topology
    wires, flags = build_wires_and_flags_clean(P)

    design["sch"] = {
        "place": SCH_PLACE,
        "frames": SCH_FRAMES,
        "wires": wires,
        "flags": flags,
    }
    design["pcb"] = {
        "place": INIT_PCB_PLACE,
        "tracks": [],
        "vias": [],
    }
    DESIGN_PATH.write_text(json.dumps(design, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OK: Generated design.json ({len(SCH_PLACE)} parts, {len(wires)} wires, {len(flags)} flags)")


def build_wires_and_flags_clean(P: dict[str, dict[str, dict]]) -> tuple[list[dict], list[dict]]:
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

    # MODULE 1
    j1_1, j1_2, j1_3 = pt("J1", 1), pt("J1", 2), pt("J1", 3)
    d1_1, d1_2 = pt("D1", 1), pt("D1", 2)
    c1_1, c1_2 = pt("C1", 1), pt("C1", 2)
    w("5V_IN", [j1_2, d1_1], label=False)
    w("5V_IN", [d1_1, c1_1], label=False)
    w("5V_IN", [c1_1, [315, 1395]], label=False)
    flag("5V_IN", [315, 1395], "up")
    w("GND", [j1_1, [165, 1325], [165, 1280]], label=False)
    w("GND", [j1_3, [165, 1365], [165, 1325]], label=False)
    flag("GND", [165, 1280], "down")
    w("GND", [d1_2, [235, 1280]], label=False)
    flag("GND", [235, 1280], "down")
    w("GND", [c1_2, [315, 1280]], label=False)
    flag("GND", [315, 1280], "down")

    r1_1, r1_2 = pt("R1", 1), pt("R1", 2)
    r2_1, r2_2 = pt("R2", 1), pt("R2", 2)
    w("5V_IN", [r1_1, [235, 1210]], label=False)
    flag("5V_IN", [235, 1210], "up")
    w("VBUS_DET", [r1_2, [235, 1110], r2_1], label=False)
    w("VBUS_DET", [[235, 1110], [345, 1110]], label=True)
    w("GND", [r2_2, [235, 1015]], label=False)
    flag("GND", [235, 1015], "down")

    u2_1, u2_2, u2_3, u2_4, u2_6 = pt("U2", 1), pt("U2", 2), pt("U2", 3), pt("U2", 4), pt("U2", 6)
    r3_1, r3_2 = pt("R3", 1), pt("R3", 2)
    c2_1, c2_2 = pt("C2", 1), pt("C2", 2)
    w("CHRG_STAT#", [u2_1, [395, 1355]], label=True)
    w("GND", [u2_2, [470, 1335], [470, 1260]], label=False)
    flag("GND", [470, 1260], "down")
    w("VBAT", [u2_3, [440, 1315], [440, 1280], [405, 1280], [405, 1300]], label=False)
    flag("VBAT", [405, 1300], "up")
    w("5V_IN", [u2_4, [645, 1315], [645, 1255], [605, 1255], [605, 1275]], label=False)
    flag("5V_IN", [605, 1275], "up")
    w("CHG_PROG", [u2_6, [700, 1355], r3_1], label=True)
    w("GND", [r3_2, [700, 1260]], label=False)
    flag("GND", [700, 1260], "down")
    w("VBAT", [c2_1, [785, 1395]], label=False)
    flag("VBAT", [785, 1395], "up")
    w("GND", [c2_2, [785, 1280]], label=False)
    flag("GND", [785, 1280], "down")

    j2_1, j2_2 = pt("J2", 1), pt("J2", 2)
    r4_1, r4_2 = pt("R4", 1), pt("R4", 2)
    r5_1, r5_2 = pt("R5", 1), pt("R5", 2)
    c3_1, c3_2 = pt("C3", 1), pt("C3", 2)
    w("VBAT", [j2_1, [865, 1355], [865, 1395]], label=False)
    flag("VBAT", [865, 1395], "up")
    w("GND", [j2_2, [865, 1335], [865, 1280]], label=False)
    flag("GND", [865, 1280], "down")
    w("VBAT", [r4_1, [1005, 1395]], label=False)
    flag("VBAT", [1005, 1395], "up")
    w("VBAT_ADC", [r4_2, [1005, 1295], r5_1], label=False)
    w("VBAT_ADC", [[1005, 1295], [1085, 1295], c3_1], label=True)
    w("GND", [r5_2, [1005, 1200]], label=False)
    flag("GND", [1005, 1200], "down")
    w("GND", [c3_2, [1085, 1200]], label=False)
    flag("GND", [1085, 1200], "down")

    # MODULE 2: U1A (50 perimeter pins) + U1B (12 center GND LGA + 6 internal PA12..PA17 NC)
    u1_1 = pt("U1A", 1)
    w("GND", [u1_1, [1455, 1320], [1455, 1285]], label=False)
    flag("GND", [1455, 1285], "down")

    for pnum in [4, 7, 10, 12, 13, 14, 15]:
        net = P["U1A"][str(pnum)]["net"]
        x, y = pt("U1A", pnum)
        w(net, [[x, y], [1395, y]], label=True)

    u1_17 = pt("U1A", 17)
    w("VDD_3V3", [u1_17, [1435, 1000], [1435, 1020]], label=False)
    flag("VDD_3V3", [1435, 1020], "up")

    u1_61 = pt("U1A", 61)
    w("VBAT", [u1_61, [1535, 875], [1485, 875], [1485, 895]], label=False)
    flag("VBAT", [1485, 895], "up")

    for pnum, y_row in [(22, 855), (23, 835), (24, 815), (25, 795)]:
        net = P["U1A"][str(pnum)]["net"]
        x, y = pt("U1A", pnum)
        w(net, [[x, y], [x, y_row], [1495, y_row]], label=True)

    u1_26 = pt("U1A", 26)
    w("GND", [u1_26, [1695, 775]], label=False)
    flag("GND", [1695, 775], "down")

    u1_27 = pt("U1A", 27)
    w("VBAT", [u1_27, [1715, 825], [1740, 825], [1740, 845]], label=False)
    flag("VBAT", [1740, 845], "up")

    u1_30 = pt("U1A", 30)
    w("DBG_RX_SWDIO", [u1_30, [1775, 875], [1905, 875]], label=True)
    u1_29 = pt("U1A", 29)
    w("DBG_TX_SWCLK", [u1_29, [1755, 855], [1905, 855]], label=True)

    u1_35 = pt("U1A", 35)
    w("GND", [u1_35, [1865, 1060], [1865, 1020]], label=False)
    flag("GND", [1865, 1020], "down")

    for pnum in [38, 39, 40, 41, 42, 43, 44, 45, 46, 47]:
        net = P["U1A"][str(pnum)]["net"]
        x, y = pt("U1A", pnum)
        w(net, [[x, y], [1940, y]], label=True)

    u1_48 = pt("U1A", 48)
    w("GND", [u1_48, [1865, 1320], [1865, 1350], [1915, 1350], [1915, 1325]], label=False)
    flag("GND", [1915, 1325], "down")

    # U1B: 12 center RF/thermal GND LGA pads (49..51 left, 52..60 right); 63..68 (PA12..PA17) are NC!
    left_ys = []
    for pnum in [49, 50, 51]:
        px, py = pt("U1B", pnum)
        w("GND", [[px, py], [1205, py]], label=False)
        left_ys.append(py)
    left_bus = [[1205, y] for y in sorted(set(left_ys), reverse=True)] + [[1205, 905]]
    w("GND", left_bus, label=False)
    flag("GND", [1205, 905], "down")

    right_ys = []
    for pnum in [52, 53, 54, 55, 56, 57, 58, 59, 60]:
        px, py = pt("U1B", pnum)
        w("GND", [[px, py], [1365, py]], label=False)
        right_ys.append(py)
    right_bus = [[1365, y] for y in sorted(set(right_ys), reverse=True)] + [[1365, 905]]
    w("GND", right_bus, label=False)
    flag("GND", [1365, 905], "down")

    c4_1, c4_2 = pt("C4", 1), pt("C4", 2)
    c5_1, c5_2 = pt("C5", 1), pt("C5", 2)
    w("VBAT", [c4_1, [2045, 1405], [2085, 1405]], label=False)
    w("VBAT", [c5_1, [2125, 1405], [2085, 1405]], label=False)
    w("VBAT", [[2085, 1405], [2085, 1425]], label=False)
    flag("VBAT", [2085, 1425], "up")
    w("GND", [c4_2, [2045, 1330], [2085, 1330]], label=False)
    w("GND", [c5_2, [2125, 1330], [2085, 1330]], label=False)
    w("GND", [[2085, 1330], [2085, 1310]], label=False)
    flag("GND", [2085, 1310], "down")

    r6_1, r6_2 = pt("R6", 1), pt("R6", 2)
    c8_1, c8_2 = pt("C8", 1), pt("C8", 2)
    w("PWR_RST", [r6_1, [2045, 1260], [2125, 1260], c8_1], label=True)
    w("GND", [r6_2, [2045, 1190], [2085, 1190]], label=False)
    w("GND", [c8_2, [2125, 1190], [2085, 1190]], label=False)
    w("GND", [[2085, 1190], [2085, 1170]], label=False)
    flag("GND", [2085, 1170], "down")

    j5_1, j5_2, j5_3, j5_4, j5_5, j5_6 = [pt("J5", i) for i in range(1, 7)]
    w("5V_IN", [j5_6, [2120, 1085], [2120, 1105]], label=False)
    flag("5V_IN", [2120, 1105], "up")
    w("PWR_RST", [j5_5, [2030, 1075]], label=True)
    w("DBG_TX_SWCLK", [j5_4, [2030, 1065]], label=True)
    w("DBG_RX_SWDIO", [j5_3, [2030, 1055]], label=True)
    w("GND", [j5_2, [2100, 1045], [2100, 995]], label=False)
    flag("GND", [2100, 995], "down")
    w("VBAT", [j5_1, [2125, 1035], [2125, 1000], [2155, 1000], [2155, 1015]], label=False)
    flag("VBAT", [2155, 1015], "up")

    j6_1, j6_2 = pt("J6", 1), pt("J6", 2)
    w("USB_DP", [j6_1, [2090, 900]], label=True)
    w("USB_DM", [j6_2, [2090, 920]], label=True)

    # MODULE 3
    for pnum in [2, 3, 4, 11, 12, 13, 14, 15, 16, 18, 19, 20, 21]:
        net = P["J3"][str(pnum)]["net"]
        x, y = pt("J3", pnum)
        w(net, [[x, y], [245, y]], label=True)

    j3_17 = pt("J3", 17)
    w("VDD_3V3", [j3_17, [195, 500], [195, 585], [150, 585], [150, 605]], label=False)
    flag("VDD_3V3", [150, 605], "up")

    j3_22 = pt("J3", 22)
    w("GND", [j3_22, [345, 450], [345, 405]], label=False)
    flag("GND", [345, 405], "down")

    j3_23 = pt("J3", 23)
    w("GND", [j3_23, [420, 405]], label=False)
    flag("GND", [420, 405], "down")

    j3_24 = pt("J3", 24)
    w("GND", [j3_24, [420, 705], [475, 705], [475, 675]], label=False)
    flag("GND", [475, 675], "down")

    c6_1, c6_2 = pt("C6", 1), pt("C6", 2)
    c7_1, c7_2 = pt("C7", 1), pt("C7", 2)
    w("VDD_3V3", [c6_1, [600, 725], [640, 725]], label=False)
    w("VDD_3V3", [c7_1, [680, 725], [640, 725]], label=False)
    w("VDD_3V3", [[640, 725], [640, 745]], label=False)
    flag("VDD_3V3", [640, 745], "up")
    w("GND", [c6_2, [600, 635], [640, 635]], label=False)
    w("GND", [c7_2, [680, 635], [640, 635]], label=False)
    w("GND", [[640, 635], [640, 615]], label=False)
    flag("GND", [640, 615], "down")

    r7_1, r7_2 = pt("R7", 1), pt("R7", 2)
    r8_1, r8_2 = pt("R8", 1), pt("R8", 2)
    w("VDD_3V3", [r7_1, [820, 725], [860, 725]], label=False)
    w("VDD_3V3", [r8_1, [900, 725], [860, 725]], label=False)
    w("VDD_3V3", [[860, 725], [860, 745]], label=False)
    flag("VDD_3V3", [860, 745], "up")
    w("TP_I2C_SCL", [r8_2, [900, 635], [1035, 635]], label=True)
    w("TP_I2C_SDA", [r7_2, [820, 610], [1035, 610]], label=True)

    # MODULE 4 (Zero-crossing straight left topology!)
    # U3 at (1625, 315, 0): Pin1 VCC=(1600,325), Pin2 OUT=(1600,315), Pin3 GND=(1600,305)
    # C9 at (1710, 315, 270): Pin1=(1710,335), Pin2=(1710,295)
    # R9 at (1500, 315, 0): Pin1=(1480,315) or swap? Wait: R9 Pin1=HALL_OUT_RAW, Pin2=HALL_DET#
    # At rot=180: Pin1(HALL_OUT_RAW) is RIGHT (1520,315), Pin2(HALL_DET#) is LEFT (1480,315)!
    u3_1, u3_2, u3_3 = pt("U3", 1), pt("U3", 2), pt("U3", 3)
    c9_1, c9_2 = pt("C9", 1), pt("C9", 2)
    r9_1, r9_2 = pt("R9", 1), pt("R9", 2)
    r10_1, r10_2 = pt("R10", 1), pt("R10", 2)
    w("VBAT", [u3_1, [1585, 325], [1585, 360], [1710, 360], c9_1], label=False)
    w("VBAT", [[1710, 360], [1710, 380]], label=False)
    flag("VBAT", [1710, 380], "up")
    w("GND", [u3_3, [1585, 305], [1585, 270], [1710, 270], c9_2], label=False)
    w("GND", [[1710, 270], [1710, 245]], label=False)
    flag("GND", [1710, 245], "down")
    w("HALL_OUT_RAW", [u3_2, r9_1], label=True)
    w("HALL_DET#", [r9_2, [1430, 315], r10_1], label=False)
    w("HALL_DET#", [[1430, 315], [1310, 315]], label=True)
    w("GND", [r10_2, [1430, 220]], label=False)
    flag("GND", [1430, 220], "down")

    r11_1, r11_2 = pt("R11", 1), pt("R11", 2)
    led_1, led_2 = pt("LED1", 1), pt("LED1", 2)
    w("STATUS_LED", [r11_1, [1800, 315]], label=True)
    w("LED_A", [r11_2, led_1], label=True)
    w("GND", [led_2, [2115, 315], [2115, 275]], label=False)
    flag("GND", [2115, 275], "down")

    # Mathematical Verification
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


if __name__ == "__main__":
    # Ensure R9 is rot=180 so Pin 1 (HALL_OUT_RAW) faces RIGHT toward U3.2, Pin 2 (HALL_DET#) faces LEFT!
    SCH_PLACE["R9"] = [1500, 315, 180]
    main()
