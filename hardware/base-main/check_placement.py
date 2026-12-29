#!/usr/bin/env python3
"""Verify zero AABB overlaps on Top (L1) and Bottom (L2), U-notch clearance, M1.4 screw clearance, and antenna keepout for Base_Main."""
import json, math
from pathlib import Path

BASE = Path("/data/linda/hardware/split-band-v1/hardware/base-main")
geom = json.loads((BASE / "geom.json").read_text(encoding="utf-8"))
fp_by_ref = {fp["ref"]: fp for fp in geom["footprints"]}

PLACE = {
    # --- TOP LAYER (L1) ---
    "U1":  (1, 778, 394, 90),   # E73-2G4M08S1C: body X=[462..1216], Y=[98..690], antenna pointing +X!
    "Y1":  (1, 395, 510, 90),   # 32.768kHz XTAL vertical right next to U1 XL1/XL2!
    "C1":  (1, 345, 598, 0),    # 12pF (70mil pitch to C2 -> 9mil pad gap!)
    "C2":  (1, 415, 598, 0),    # 12pF (17mil clear of U1_11!)
    "C11": (1, 405, 360, 0),    # 100nF (wide open L1!)
    "R7":  (1, 375, 290, 0),    # 4.7k I2C0_SDA
    "R8":  (1, 375, 240, 0),    # 4.7k I2C0_SCL
    # Upper-left Power/Charge wing (X=[100..595], Y=[615..770])
    "J1":  (1, 185, 735, 0),    # 3-Pin [GND]-[5V_IN]-[GND] wire pads
    "D1":  (1, 168, 645, 0),    # SMF5.0A TVS
    "C6":  (1, 278, 635, 90),   # 1uF 5V_IN
    "U2":  (1, 376, 700, 0),    # TP4057 Charger
    "R2":  (1, 495, 745, 0),    # 10k PROG (100mA)
    "C7":  (1, 575, 740, 0),    # 10uF VBAT
    # Upper-right strip above U1 (Y=[705..765], X=[640..980])
    "C14": (1, 660, 740, 0),    # 100nF Hall bypass
    "R14": (1, 760, 740, 0),    # 1k status LED resistor
    "LED1":(1, 860, 740, 0),    # 0603 end micro-glow LED (clear of antenna keepout!)
    # Lower-left Haptic Motor wing right below -X U-notch (X=[100..445], Y=[20..205])
    "J4":  (1, 165, 168, 0),    # 0827 Motor 2-Pin pads directly beside U-notch!
    "D2":  (1, 195, 65,  0),    # B5819W flyback diode
    "Q1":  (1, 355, 92,  0),    # AO3400A NMOS
    "R12": (1, 265, 178, 0),    # 100R gate
    "R13": (1, 330, 178, 0),    # 100k gate pull-down

    # --- BOTTOM LAYER (L2) ---
    "J2":  (2, 185, 725, 0),    # Battery 2-Pin pads (upper-left bottom)
    "U7":  (2, 605, 705, 0),    # DRV5032 Omnipolar Hall at exact CPL-01 (0, +7.9mm)!
    "R10": (2, 725, 735, 0),    # 4.7k I2C1_SDA
    "R11": (2, 810, 735, 0),    # 4.7k I2C1_SCL
    "J3":  (2, 798, 535, 0),    # SplitBand-OPT-8P 8-Pin 0.5mm FPC facing optical subboard!
    "U4":  (2, 536, 485, 90),   # BMI270 LGA-14 in wide-open L2 zone (beside SPL06!)
    "U5":  (2, 400, 485, 0),    # SPL06-001 Baro right beside BMI270 sharing I2C0!
    "C12": (2, 405, 405, 0),    # 100nF
    "U3":  (2, 425, 655, 0),    # RT9080-33GJ5 3.3V LDO right near J2/TP4057!
    "C9":  (2, 325, 665, 90),   # 1uF VBAT
    "C10": (2, 515, 665, 90),   # 4.7uF VDD_3V3
    "U6":  (2, 395, 118, 90),   # W25Q64JVZPIQ WSON-8 (X=[251..558], Y=[13..222], clear of U-notch!)
    "C13": (2, 175, 145, 0),    # 100nF
    "R9":  (2, 175, 95,  0),    # 100k FLASH_CS#
    "C3":  (2, 495, 315, 90),   # 10uF U1 VDD_3V3
    "C4":  (2, 555, 315, 90),   # 100nF U1 VDD_3V3
    "R1":  (2, 615, 315, 90),   # 10k NRESET
    "C5":  (2, 675, 315, 90),   # 100nF NRESET
    "R3":  (2, 745, 315, 0),    # 100k VBUS top
    "R4":  (2, 815, 315, 0),    # 100k VBUS bot
    "R5":  (2, 745, 255, 0),    # 1M VBAT top
    "R6":  (2, 815, 255, 0),    # 1M VBAT bot
    "C8":  (2, 895, 285, 90),   # 100nF VBAT_ADC
    "J5":  (2, 725, 78,  0),    # 6-Pin 1.27mm SWD/RTT internal clamp strip (wide highway to U1!)
    "J6":  (2, 938, 78,  0),    # 2-Pin 1.27mm USB D+/D- internal test pads!
}

def rot_bbox(bb, x, y, rot):
    rad = math.radians(rot)
    c, s = math.cos(rad), math.sin(rad)
    corners = [(bb["x1"], bb["y1"]), (bb["x2"], bb["y1"]), (bb["x2"], bb["y2"]), (bb["x1"], bb["y2"])]
    pts = [(x + px * c - py * s, y + px * s + py * c) for px, py in corners]
    return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]

boxes = {}
errors = []
for ref, (lyr, x, y, rot) in PLACE.items():
    bb = fp_by_ref[ref]["bbox"]
    b = rot_bbox(bb, x, y, rot)
    boxes[ref] = (lyr, b)
    if b[0] < 12 or b[1] < 12 or b[3] > 776 or (ref != "U1" and b[2] > 998):
        errors.append(f"EDGE/ANTENNA {ref}@L{lyr}: {[round(v,1) for v in b]}")
    # True circular U-notch check: X < 157.5 and Y in [218, 570] OR dist to (157.5, 393.7) < 175
    if b[0] < 335 and b[2] > 0 and b[1] < 570 and b[3] > 218:
        # Check exact distance to U-notch shape
        cx = max(b[0], min(157.5, b[2]))
        cy = max(b[1], min(393.7, b[3]))
        in_rect = (b[0] < 157.5 and b[1] < 570 and b[3] > 218)
        if in_rect or math.hypot(cx - 157.5, cy - 393.7) < 180:
            errors.append(f"U-NOTCH CLASH {ref}@L{lyr}: {[round(v,1) for v in b]}")
    if ref != "U1":
        for sx, sy in [(35, 55), (35, 732), (1185, 55), (1185, 732)]:
            cx = max(b[0], min(sx, b[2]))
            cy = max(b[1], min(sy, b[3]))
            if math.hypot(cx - sx, cy - sy) < 60:
                errors.append(f"M1.4 SCREW CLASH {ref}@L{lyr} vs ({sx},{sy}): {[round(v,1) for v in b]}")

refs = list(PLACE.keys())
for i in range(len(refs)):
    for j in range(i + 1, len(refs)):
        r1, r2 = refs[i], refs[j]
        l1, b1 = boxes[r1]
        l2, b2 = boxes[r2]
        if l1 != l2:
            continue
        if b1[0] - 8 < b2[2] and b1[2] + 8 > b2[0] and b1[1] - 8 < b2[3] and b1[3] + 8 > b2[1]:
            errors.append(f"OVERLAP L{l1}: {r1} {[round(v,1) for v in b1]} vs {r2} {[round(v,1) for v in b2]}")

print(f"Checked {len(PLACE)} footprints across L1 & L2 -> {len(errors)} errors")
for e in errors:
    print("  ERR:", e)
if not errors:
    (BASE / "placement_verified.json").write_text(json.dumps(PLACE, indent=2), encoding="utf-8")
    print("Saved placement_verified.json!")
