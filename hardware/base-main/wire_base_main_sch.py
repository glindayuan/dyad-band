#!/usr/bin/env python3
"""
Author exact orthogonal schematic wires, power flags, and block frames for SplitBand_V1_Base_Main
from resolved JLCEDA official symbol pin coordinates (geom.json).
"""
import json
from pathlib import Path

BASE = Path("/data/linda/hardware/split-band-v1/hardware/base-main")
design = json.loads((BASE / "design.json").read_text(encoding="utf-8"))
geom = json.loads((BASE / "geom.json").read_text(encoding="utf-8"))

# Build pin lookup: pins[ref][pin_num] = (x, y, net, rot)
P = {}
for part in geom["parts"]:
    ref = part["ref"]
    P[ref] = {}
    for pin in part["pins"]:
        P[ref][str(pin["num"])] = {
            "x": pin["sheetAt"][0],
            "y": pin["sheetAt"][1],
            "net": pin.get("net"),
            "rot": pin.get("rotation", 0),
        }

wires = []
flags = []
connected = set()

def w(net, pts, label=None):
    # Clean collinear/zero-len points
    clean = [list(pts[0])]
    for pt in pts[1:]:
        if pt[0] != clean[-1][0] or pt[1] != clean[-1][1]:
            clean.append(list(pt))
    if len(clean) < 2:
        return
    obj = {"net": net, "points": clean}
    if label is False:
        obj["label"] = False
    wires.append(obj)

def flag(net, at, kind):
    flags.append({"net": net, "at": list(at), "kind": kind})

def pt(ref, num):
    p = P[ref][str(num)]
    connected.add((ref, str(num)))
    return [p["x"], p["y"]]

# --- BLOCK 1: POWER & SYMMETRIC 3-PIN CHARGING ---
# J1 (3-Pin symmetric [GND]-[5V_IN]-[GND]) -> D1 (SMF5.0A) -> C6 -> 5V_IN rail
j1_1 = pt("J1", 1); j1_2 = pt("J1", 2); j1_3 = pt("J1", 3)
d1_1 = pt("D1", 1); d1_2 = pt("D1", 2)
c6_1 = pt("C6", 1); c6_2 = pt("C6", 2)
w("5V_IN", [j1_2, d1_1])
w("5V_IN", [d1_1, c6_1])
w("5V_IN", [c6_1, [340, 1005]])
flag("5V_IN", [340, 1005], "up")
w("GND", [j1_1, [180, 940], [180, 900]])
w("GND", [j1_3, [180, 980], [180, 940]])
flag("GND", [180, 900], "down")
w("GND", [d1_2, [260, 900]])
flag("GND", [260, 900], "down")
w("GND", [c6_2, [340, 900]])
flag("GND", [340, 900], "down")

# R3/R4 VBUS_DET 100k/100k divider
r3_1 = pt("R3", 1); r3_2 = pt("R3", 2)
r4_1 = pt("R4", 1); r4_2 = pt("R4", 2)
w("5V_IN", [r3_1, [340, 855]])
flag("5V_IN", [340, 855], "up")
w("VBUS_DET", [r3_2, [340, 765], r4_1])
w("VBUS_DET", [[340, 765], [395, 765]])
w("GND", [r4_2, [340, 680]])
flag("GND", [340, 680], "down")

# U2 (TP4057) + R2 (10k PROG) + C7 (10uF VBAT)
u2_1 = pt("U2", 1); u2_2 = pt("U2", 2); u2_3 = pt("U2", 3); u2_4 = pt("U2", 4); u2_6 = pt("U2", 6)
r2_1 = pt("R2", 1); r2_2 = pt("R2", 2)
c7_1 = pt("C7", 1); c7_2 = pt("C7", 2)
w("CHRG_STAT#", [u2_1, [385, 970]])
w("GND", [u2_2, [405, 960], [405, 900]])
flag("GND", [405, 900], "down")
w("VBAT", [u2_3, [415, 950], [415, 1005]])
flag("VBAT", [415, 1005], "up")
w("5V_IN", [u2_4, [555, 950], [555, 1005]])
flag("5V_IN", [555, 1005], "up")
w("CHG_PROG", [u2_6, [590, 970], r2_1])
w("GND", [r2_2, [590, 860]])
flag("GND", [590, 860], "down")
w("VBAT", [c7_1, [650, 1005]])
flag("VBAT", [650, 1005], "up")
w("GND", [c7_2, [650, 900]])
flag("GND", [650, 900], "down")

# J2 (Battery pad) + R5/R6/C8 (1M/1M/100nF VBAT_ADC divider)
j2_1 = pt("J2", 1); j2_2 = pt("J2", 2)
r5_1 = pt("R5", 1); r5_2 = pt("R5", 2)
r6_1 = pt("R6", 1); r6_2 = pt("R6", 2)
c8_1 = pt("C8", 1); c8_2 = pt("C8", 2)
w("VBAT", [j2_1, [795, 950], [795, 1005]])
flag("VBAT", [795, 1005], "up")
w("GND", [j2_2, [780, 970], [780, 900]])
flag("GND", [780, 900], "down")
w("VBAT", [r5_1, [860, 1005]])
flag("VBAT", [860, 1005], "up")
w("VBAT_ADC", [r5_2, [860, 915], r6_1])
w("VBAT_ADC", [[860, 915], [930, 915], c8_1])
w("VBAT_ADC", [[930, 915], [980, 915]])
w("GND", [r6_2, [860, 830]])
flag("GND", [860, 830], "down")
w("GND", [c8_2, [930, 830]])
flag("GND", [930, 830], "down")

# U3 (RT9080-33GJ5) + C9 (1uF) + C10 (4.7uF)
u3_1 = pt("U3", 1); u3_2 = pt("U3", 2); u3_3 = pt("U3", 3); u3_5 = pt("U3", 5)
c9_1 = pt("C9", 1); c9_2 = pt("C9", 2)
c10_1 = pt("C10", 1); c10_2 = pt("C10", 2)
w("VBAT", [c9_1, u3_1])
w("VBAT", [u3_3, [660, 760], [660, 780], u3_1])
w("VBAT", [[620, 780], [620, 805]])
flag("VBAT", [620, 805], "up")
w("GND", [c9_2, [620, 720]])
flag("GND", [620, 720], "down")
w("GND", [u3_2, [680, 770], [680, 720]])
flag("GND", [680, 720], "down")
w("VDD_3V3", [u3_5, c10_1])
w("VDD_3V3", [c10_1, [870, 805]])
flag("VDD_3V3", [870, 805], "up")
w("GND", [c10_2, [870, 720]])
flag("GND", [870, 720], "down")

# --- BLOCK 2: MCU E73-2G4M08S1C + 32.768kHz XTAL + RESET + INTERNAL DEBUG ---
# U1 left side: P5 GND, P7 HALL_DET#
u1_5 = pt("U1", 5); u1_7 = pt("U1", 7)
w("GND", [u1_5, [1300, 870], [1300, 825]])
flag("GND", [1300, 825], "down")
w("HALL_DET#", [u1_7, [1270, 850]])

# U1 bottom side (P11..P24): drop clean staggered stubs downwards!
# Bottom pins are at y=760, x=1380..1510 step 10! Fan cleanly by net!
bot_pins = [11, 12, 13, 14, 16, 17, 18, 19, 20, 21, 22, 23, 24]
# Separate power/GND pins vs signal stubs cleanly
for idx, pnum in enumerate(bot_pins):
    p = P["U1"][str(pnum)]
    net = p["net"]
    x, y = pt("U1", pnum)
    if net == "GND":
        w("GND", [[x, y], [x, 705]])
        flag("GND", [x, 705], "down")
    elif net == "VDD_3V3":
        w("VDD_3V3", [[x, y], [x, 730], [x, 730]])  # wait - vertical down then small stub to VDD flag!
        # Even cleaner: go down to y=725, right 5? No, x=1460 & 1500 -> go straight down to y=665 then left/right to flag!
        w("VDD_3V3", [[x, y], [x, 680]])
        flag("VDD_3V3", [x, 680], "up")
    else:
        # Stagger downward length so adjacent net labels NEVER collide!
        dy = 25 + (idx % 4) * 20
        w(net, [[x, y], [x, y - dy]])

# U1 right side (P26..P42): x=1575, y=785..945 step 10 -> clean horizontal stubs right to x=1635!
right_pins = [26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 42]
for pnum in right_pins:
    p = P["U1"][str(pnum)]
    net = p["net"]
    x, y = pt("U1", pnum)
    if net == "5V_IN":
        w("5V_IN", [[x, y], [1605, y]])
        flag("5V_IN", [1605, y], "up")
    else:
        w(net, [[x, y], [1655, y]])

# Y1 (32.768kHz XTAL) + C1 + C2
y1_1 = pt("Y1", 1); y1_2 = pt("Y1", 2)
c1_1 = pt("C1", 1); c1_2 = pt("C1", 2)
c2_1 = pt("C2", 1); c2_2 = pt("C2", 2)
w("XTAL_32K_1", [y1_1, [1140, 710], c1_1])
w("XTAL_32K_2", [y1_2, [1260, 710], c2_1])
w("GND", [c1_2, [1140, 600], [1260, 600], c2_2])
w("GND", [[1200, 600], [1200, 585]])
flag("GND", [1200, 585], "down")

# C3 + C4 (MCU decoupling)
c3_1 = pt("C3", 1); c3_2 = pt("C3", 2)
c4_1 = pt("C4", 1); c4_2 = pt("C4", 2)
w("VDD_3V3", [c3_1, [1680, 1065], [1740, 1065], c4_1])
w("VDD_3V3", [[1710, 1065], [1710, 1085]])
flag("VDD_3V3", [1710, 1085], "up")
w("GND", [c3_2, [1680, 980], [1740, 980], c4_2])
w("GND", [[1710, 980], [1710, 965]])
flag("GND", [1710, 965], "down")

# R1 (10k NRESET pull-up) + C5 (100nF filter)
r1_1 = pt("R1", 1); r1_2 = pt("R1", 2)
c5_1 = pt("C5", 1); c5_2 = pt("C5", 2)
w("VDD_3V3", [r1_1, [1700, 955]])
flag("VDD_3V3", [1700, 955], "up")
w("NRESET", [r1_2, [1700, 885], [1760, 885], c5_1])
w("GND", [c5_2, [1760, 810]])
flag("GND", [1760, 810], "down")

# J5 (Internal 6-Pin 1.27mm SWD Debug Header) + J6 (Internal 2-Pin USB Test Pads)
for pnum in [1, 2, 3, 4, 5, 6]:
    p = P["J5"][str(pnum)]
    net = p["net"]
    x, y = pt("J5", pnum)
    if net == "VDD_3V3":
        w("VDD_3V3", [[x, y], [1710, y]])
        flag("VDD_3V3", [1710, y], "up")
    elif net == "GND":
        w("GND", [[x, y], [1710, y]])
        flag("GND", [1710, y], "down")
    elif net == "5V_IN":
        w("5V_IN", [[x, y], [1710, y]])
        flag("5V_IN", [1710, y], "up")
    else:
        w(net, [[x, y], [1700, y]])

j6_1 = pt("J6", 1); j6_2 = pt("J6", 2)
w("USB_DP", [j6_1, [1735, 590]])
w("USB_DM", [j6_2, [1735, 610]])

# --- BLOCK 3: IMU (BMI270) + BARO (SPL06-001) + FLASH (W25Q64) + HALL (DRV5032) ---
# U4 (BMI270) + C11
u4_1 = pt("U4", 1); u4_4 = pt("U4", 4); u4_5 = pt("U4", 5); u4_6 = pt("U4", 6); u4_7 = pt("U4", 7)
u4_8 = pt("U4", 8); u4_12 = pt("U4", 12); u4_13 = pt("U4", 13); u4_14 = pt("U4", 14)
c11_1 = pt("C11", 1); c11_2 = pt("C11", 2)
w("GND", [u4_1, [145, 450], [145, 400], u4_6])
w("GND", [u4_7, [145, 390], [145, 400]])
w("GND", [[145, 390], [145, 365]])
flag("GND", [145, 365], "down")
w("IMU_INT1", [u4_4, [110, 420]])
w("VDD_3V3", [u4_5, [155, 410], [155, 475]])
flag("VDD_3V3", [155, 475], "up")
w("VDD_3V3", [u4_8, [305, 390], [305, 430], u4_12])
w("VDD_3V3", [[305, 430], [305, 465], [340, 465], c11_1])
w("VDD_3V3", [[340, 465], [340, 480]])
flag("VDD_3V3", [340, 480], "up")
w("GND", [c11_2, [340, 380]])
flag("GND", [340, 380], "down")
w("I2C0_SCL", [u4_13, [320, 440]])
w("I2C0_SDA", [u4_14, [320, 450]])

# U5 (SPL06-001) + C12 + R7/R8 (4.7k I2C0 pull-ups)
u5_1 = pt("U5", 1); u5_2 = pt("U5", 2); u5_3 = pt("U5", 3); u5_4 = pt("U5", 4)
u5_5 = pt("U5", 5); u5_6 = pt("U5", 6); u5_7 = pt("U5", 7); u5_8 = pt("U5", 8)
c12_1 = pt("C12", 1); c12_2 = pt("C12", 2)
r7_1 = pt("R7", 1); r7_2 = pt("R7", 2)
r8_1 = pt("R8", 1); r8_2 = pt("R8", 2)
w("GND", [u5_1, [430, 435], [430, 375]])
flag("GND", [430, 375], "down")
w("VDD_3V3", [u5_2, [440, 425], [440, 475]])
flag("VDD_3V3", [440, 475], "up")
w("I2C0_SDA", [u5_3, [395, 415]])
w("I2C0_SCL", [u5_4, [395, 405]])
w("VDD_3V3", [u5_5, [575, 405], [575, 415], u5_6])
w("VDD_3V3", [u5_8, [575, 435], [575, 415]])
w("VDD_3V3", [[575, 435], [575, 465], [620, 465], c12_1])
w("VDD_3V3", [[620, 465], [620, 480]])
flag("VDD_3V3", [620, 480], "up")
w("GND", [u5_7, [595, 425], [595, 380], [620, 380], c12_2])
w("GND", [[620, 380], [620, 365]])
flag("GND", [620, 365], "down")
w("VDD_3V3", [r7_1, [700, 480], [760, 480], r8_1])
w("VDD_3V3", [[730, 480], [730, 495]])
flag("VDD_3V3", [730, 495], "up")
w("I2C0_SDA", [r7_2, [700, 395]])
w("I2C0_SCL", [r8_2, [760, 395]])

# U6 (W25Q64JV) + C13 + R9 (100k CS# pull-up)
u6_1 = pt("U6", 1); u6_2 = pt("U6", 2); u6_3 = pt("U6", 3); u6_4 = pt("U6", 4)
u6_5 = pt("U6", 5); u6_6 = pt("U6", 6); u6_7 = pt("U6", 7); u6_8 = pt("U6", 8); u6_9 = pt("U6", 9)
c13_1 = pt("C13", 1); c13_2 = pt("C13", 2)
r9_1 = pt("R9", 1); r9_2 = pt("R9", 2)
w("FLASH_CS#", [u6_1, [120, 190], r9_2])
w("VDD_3V3", [r9_1, [120, 270]])
flag("VDD_3V3", [120, 270], "up")
w("FLASH_MISO", [u6_2, [130, 180]])
w("VDD_3V3", [u6_3, [165, 170], [165, 270]])
flag("VDD_3V3", [165, 270], "up")
w("GND", [u6_4, [155, 160], [155, 130]])
flag("GND", [155, 130], "down")
w("FLASH_MOSI", [u6_5, [345, 160]])
w("FLASH_SCK", [u6_6, [345, 170]])
w("VDD_3V3", [u6_7, [330, 180], [330, 190], u6_8])
w("VDD_3V3", [[330, 190], [330, 225], [380, 225], c13_1])
w("VDD_3V3", [[380, 225], [380, 240]])
flag("VDD_3V3", [380, 240], "up")
w("GND", [u6_9, [315, 200], [315, 220]])
flag("GND", [315, 220], "down")
w("GND", [c13_2, [380, 140]])
flag("GND", [380, 140], "down")

# U7 (DRV5032 Hall) + C14
u7_1 = pt("U7", 1); u7_2 = pt("U7", 2); u7_3 = pt("U7", 3)
c14_1 = pt("C14", 1); c14_2 = pt("C14", 2)
w("VDD_3V3", [u7_1, [570, 190], [570, 225], [740, 225], c14_1])
w("VDD_3V3", [[740, 225], [740, 240]])
flag("VDD_3V3", [740, 240], "up")
w("HALL_DET#", [u7_2, [535, 180]])
w("GND", [u7_3, [570, 170], [570, 140], [740, 140], c14_2])
w("GND", [[740, 140], [740, 125]])
flag("GND", [740, 125], "down")

# --- BLOCK 4: OPT-8P EXPANSION + 0827 MOTOR + END MICRO-GLOW LED ---
# J3 (AFC07-S08FCC-00 SplitBand-OPT-8P) + R10/R11 (4.7k I2C1 pull-ups)
j3_1 = pt("J3", 1); j3_2 = pt("J3", 2); j3_3 = pt("J3", 3); j3_4 = pt("J3", 4)
j3_5 = pt("J3", 5); j3_6 = pt("J3", 6); j3_7 = pt("J3", 7); j3_8 = pt("J3", 8)
j3_9 = pt("J3", 9); j3_10 = pt("J3", 10)
r10_1 = pt("R10", 1); r10_2 = pt("R10", 2)
r11_1 = pt("R11", 1); r11_2 = pt("R11", 2)
w("GND", [j3_9, [1205, 305], [1205, 285]])
w("GND", [j3_1, [1205, 325], [1205, 305]])
flag("GND", [1205, 285], "down")
w("GND", [j3_10, [1205, 415], [1205, 435]])
flag("GND", [1205, 435], "down")
w("VBAT", [j3_2, [1225, 335]])
flag("VBAT", [1225, 335], "up")
w("VDD_3V3", [j3_3, [1255, 345]])
flag("VDD_3V3", [1255, 345], "up")
w("OPT_PWR_EN", [j3_4, [1265, 355]])
w("I2C1_SDA", [j3_5, [1280, 365], r10_2])
w("I2C1_SCL", [j3_6, [1340, 375], r11_2])
w("OPT_INT", [j3_7, [1265, 385]])
w("OPT_RST", [j3_8, [1265, 395]])
w("VDD_3V3", [r10_1, [1280, 480], [1340, 480], r11_1])
w("VDD_3V3", [[1310, 480], [1310, 495]])
flag("VDD_3V3", [1310, 495], "up")

# J4 (0827 Haptic Motor) + D2 (B5819W flyback) + Q1 (AO3400A) + R12/R13
j4_1 = pt("J4", 1); j4_2 = pt("J4", 2)
d2_1 = pt("D2", 1); d2_2 = pt("D2", 2)
q1_1 = pt("Q1", 1); q1_2 = pt("Q1", 2); q1_3 = pt("Q1", 3)
r12_1 = pt("R12", 1); r12_2 = pt("R12", 2)
r13_1 = pt("R13", 1); r13_2 = pt("R13", 2)
w("VBAT", [j4_1, [1530, 410], [1530, 460], [1660, 460], d2_1])
w("VBAT", [[1660, 460], [1660, 480]])
flag("VBAT", [1660, 480], "up")
w("MOTOR_N", [j4_2, [1545, 430], [1545, 370], [1580, 370], q1_3])
w("MOTOR_N", [[1580, 370], [1660, 370], d2_2])
w("GND", [q1_2, [1580, 230]])
flag("GND", [1580, 230], "down")
w("MOTOR_PWM", [r12_1, [1395, 270]])
w("MOTOR_G", [r12_2, [1510, 270], q1_1])
w("MOTOR_G", [[1510, 270], r13_1])
w("GND", [r13_2, [1510, 160]])
flag("GND", [1510, 160], "down")

# R14 (1k) + LED1 (0603 end micro-glow status LED)
r14_1 = pt("R14", 1); r14_2 = pt("R14", 2)
led_1 = pt("LED1", 1); led_2 = pt("LED1", 2)
w("STATUS_LED", [r14_1, [1420, 110]])
w("LED_A", [r14_2, led_1])
w("GND", [led_2, [1680, 110], [1680, 85]])
flag("GND", [1680, 85], "down")

# Verify EVERY single non-NC pin in geom.json was wired!
missing = []
for ref, pmap in P.items():
    for num, p in pmap.items():
        if p["net"] and p["net"] != "NC" and (ref, num) not in connected:
            missing.append(f"{ref}.{num}({p['net']})")
if missing:
    raise RuntimeError("Unwired pins: " + ", ".join(missing))

design["sch"]["wires"] = wires
design["sch"]["flags"] = flags
design["sch"]["frames"] = {
    "1": [70, 660, 1020, 1060],
    "2": [1080, 560, 1920, 1110],
    "3": [70, 100, 820, 530],
    "4": [1080, 60, 1740, 530],
}

(BASE / "design.json").write_text(json.dumps(design, indent=2) + "\n", encoding="utf-8")
print(f"OK: wired ALL {len(connected)} non-NC pins with {len(wires)} wire chains and {len(flags)} power flags!")
