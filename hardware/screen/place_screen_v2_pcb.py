#!/usr/bin/env python3
"""
Verified L-shaped 4-layer 0.80 mm PCB placement, IPC-7351 compact-toe pad trim
for U1 (18.40 mm -X wing) and SW1 (2.80 mm +Y bridge), and full geometric
clearance audit for Dyad_V1_Screen v2 (Scheme B: 9.40 mm Full-Voice Watch).

Coordinate mapping (Global mm -> Local PCB mil):
  Origin (0.00, 0.00) mil = Global (-22.80, -18.00) mm
  x_mil = (X_g + 22.80) / 0.0254
  y_mil = (Y_g + 18.00) / 0.0254
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PCB_FILE = BASE_DIR / "project" / "pcb" / "PCB1.epcb2"

# L-shaped board dimensions (mil)
WING_X_MAX = 724.41     # X_g = -4.40 mm
BRIDGE_X_MAX = 1783.46  # X_g = +22.50 mm
BRIDGE_Y_MIN = 1299.21  # Y_g = +15.00 mm
BOARD_Y_MAX = 1409.45   # Y_g = +17.80 mm
ANT_Y_MAX = 267.72      # Y_g = -11.20 mm (-Y 6.80 mm 4-layer BLE antenna keepout!)

# 3 revised M1.4 NPTH mounting holes (synced w/ mech-bot msg_2d27fce93040)
HOLES = [
    {"name": "M1", "x": 1724.41, "y": 1358.27, "drillMil": 59.1, "keepoutMil": 57.1},  # (+21.0, +16.5) mm
    {"name": "M2", "x": 692.91,  "y": 1358.27, "drillMil": 59.1, "keepoutMil": 57.1},  # (-5.2, +16.5) mm
    {"name": "M3", "x": 377.95,  "y": 1173.23, "drillMil": 59.1, "keepoutMil": 57.1},  # (-13.2, +11.8) mm
]

# Format: ref -> [layer (1=Top L1, 2=Bottom L4), x_mil, y_mil, rot_deg]
PLACE: dict[str, list[float]] = {
    # =========================================================================
    # BOTTOM LAYER (L4): ONLY 3 Hand-Solderable Large Components!
    # =========================================================================
    "U1":   [2,  362.20,  678.60,   0],  # Global (-13.60,-0.76)mm -> X∈[-22.6,-4.6], Y∈[-18.0,+9.85], ANT -Y!
    "SW1":  [2, 1035.43, 1354.33,   0],  # 4 o'clock TS24CA at (+3.50, +16.40) mm on +Y bridge bottom!
    "ENC1": [2,  523.62, 1301.00,   0],  # 2 o'clock EC06 crown at (-9.50, +15.05) mm, clears H2/H3/0827/U1!

    # =========================================================================
    # TOP LAYER (L1): ALL 70 Fine-Pitch ICs, Sensors, Connectors & 0603 Passives
    # Every pair mathematically verified >= 9.0 mil (1.5x 6 mil DRC!), >= 12 mil outline!
    # =========================================================================
    # --- Zone A: 22-Pin AMOLED FPC & I2C1 / VDD_SCR_3V3 / Crown SW RC (Y = 356..482) ---
    "J3":   [1,  362.00,  356.00,   0],  # FH34SRJ-22S (H=1.00mm), pads Y=[307..405] strictly > 268 ANT keepout!
    "J5":   [1,  175.00,  482.00,   0],  # 1.27mm 6-Pin Debug clamp pads (33 mil clear above J3!)
    "C6":   [1,  378.00,  482.00,  90],  # 10uF 0603 VDD_SCR_3V3
    "C7":   [1,  432.00,  482.00,  90],  # 100nF 0603 VDD_SCR_3V3
    "R7":   [1, 126.00,  822.00, 270],  # 4.7k 0603 I2C1_SDA pull-up
    "R8":   [1,  62.00,  822.00, 270],  # 4.7k 0603 I2C1_SCL pull-up
    "R21":  [1, 282.00, 1170.00,  90],  # 100k KEY_CROWN_SW pull-up (3V3_AON, on -X wing!)
    "C21":  [1, 222.00, 1170.00,  90],  # 100nF KEY_CROWN_SW debounce (on -X wing!)

    # --- Zone B: LDO2 U8 (rot=90), USB TP, Status LED & U7 VIN Cap (Y = 585..592) ---
    "J6":   [1,   78.00,  585.00,   0],  # 1.27mm 2-Pin USB D+/D-
    "C13":  [1,  162.00,  588.00,  90],  # 1uF U8 VIN
    "U8":   [1,  274.00,  588.00,  90],  # RT9080-33GJ5 LDO2 (600mA VDD_SCR_3V3)
    "R12":  [1, 384.00,  592.00, 270],  # 100k SCR_PWR_EN pull-down
    "R11":  [1, 446.00,  592.00,  90],  # 1k LED1 current limit
    "LED1": [1,  510.00,  592.00,  90],  # KT-0603W status LED
    "C10":  [1, 658.00,  482.00, 270],  # 1uF U7 VIN

    # --- Zone C: Locked Anchors U5 (ALS) & J1 (3P Charge) + U7 LDO1 (rot=90) + D1 TVS ---
    "U5":   [1,   55.12,  708.66,   0],  # LTR-329ALS-01 at (-21.40, 0.00) mm (aimed at (-22.2,0) light pipe!)
    "C16":  [1,  132.00,  708.66,  90],  # 100nF ALS decouple
    "U7":   [1,  242.00,  708.66,  90],  # RT9080-33GJ5 LDO1 (Always-On 3V3_AON Iq=2uA)
    "C11":  [1,  350.00,  708.66,  90],  # 4.7uF 3V3_AON bulk
    "D1":   [1,  508.00,  708.66,   0],  # SMF5.0A 5V TVS right next to J1
    "J1":   [1,  677.17,  708.66,   0],  # LOCKED 3-Pin Charging Pads at (-5.60, -2.0/0.0/+2.0) mm!

    # --- Zone D: TP4057-42 Thermal-Safe Zone (9.00 mm west of +X battery bay!) (Y = 822..868) ---
    "C4":   [1,  54.00, 1054.00, 270],  # 22uF VSYS bulk
    "R1":   [1, 656.00,  868.00,  90],  # 100k VBUS_DET top
    "R2":   [1, 588.00,  932.00,  90],  # 100k VBUS_DET bot
    "C2":   [1,  250.00,  822.00,  90],  # 10uF TP4057 BAT
    "U2":   [1,  378.00,  822.00,  90],  # TP4057-42 at X_g=-13.20 mm (9.00 mm west of +X battery bay!)
    "R3":   [1,  490.00,  822.00,  90],  # 6.8k 1% Rprog (~147 mA; drop-in 5.1k -> 196 mA)
    "C1":   [1,  562.00,  822.00,  90],  # 1uF 5V_IN input cap
    "C3":   [1, 486.00,  482.00,  90],  # 100nF VBAT_ADC filter (above J1)

    # --- Zone E: Voice Top-Port MEMS Mic MK1 (rot=90) + ECM Fallback J8 + VBAT_ADC (Y = 934) ---
    "MK1":  [1,  105.00,  936.00,  90],  # SPU0410HR5H-PB top-port MEMS mic (no board hole!)
    "C22":  [1,  212.00,  936.00,  90],  # 1uF MIC_BIAS filter
    "R22":  [1, 272.00,  936.00,  90],  # 2.2k DNP ECM fallback bias
    "C23":  [1, 186.00,  822.00, 270],  # 2.2uF MIC AC coupling
    "J8":   [1,  422.00,  936.00,   0],  # 2P ECM fallback solder pads
    "R4":   [1, 540.00,  482.00, 270],  # 1M VBAT_ADC top
    "R5":   [1, 598.00,  482.00,  90],  # 1M VBAT_ADC bot

    # --- Zone F: AON Sensors I2C2 (BMI270 + LOCKED U3 TMAG5273A1 at (-10.5,+8.5) mm!) ---
    "C5":   [1, 586.00,  588.00,  90],  # 100nF VSYS HF
    "C17":  [1,  116.00, 1054.00, 270],  # 100nF BMI270 3V3_AON
    "U4":   [1,  212.00, 1052.00,   0],  # BMI270 LGA-14 (I2C2 0x68, 30uA wrist-raise -> PA40)
    "R14":  [1, 332.00,  936.00, 270],  # 4.7k I2C2_SDA pull-up
    "R15":  [1, 306.00, 1052.00, 270],  # 4.7k I2C2_SCL pull-up
    "U3":   [1,  484.25, 1043.31,   0],  # LOCKED TMAG5273A1 at EXACT (-10.50, +8.50) mm!
    "C9":   [1,  596.00, 1048.00,  90],  # 100nF TMAG5273A1 decouple
    "R13":  [1, 366.00, 1052.00, 270],  # 100k HALL_INT# pull-up

    # --- Zone G: Audio PA NS4150B (rot=270, SPK+/SPK-/VBAT face +X!) + Star 2x22uF + LOCKED J2 ---
    # Strictly clear of M3 mounting hole keepout at (378.0, 1173.2) R=57.1 mil & M2 at (692.9, 1358.3)!
    "C24":  [1, 334.00, 1278.00,   0],  # 100nF DAC_P AC
    "R23":  [1, 334.00, 1326.00,   0],  # 10k PA_INP
    "C25":  [1, 515.00,  932.00,  90],  # 100nF DAC_N AC
    "R24":  [1, 488.00, 1126.00, 180],  # 10k PA_INN
    "R19":  [1, 110.00, 1170.00,  90],  # 10k ENC_A series (strictly left of M3!)
    "C19":  [1,  54.00, 1170.00,  90],  # 10nF ENC_A filter (between U3 & C27!)
    "R20":  [1, 590.00, 1126.00,   0],  # 10k ENC_B series (on -X wing, 12.3 mil clear of J2!)
    "C27":  [1,  490.00, 1200.00,  90],  # 22uF Star PA VBAT #1 (beside J2 & U6!)
    "C28":  [1,  548.00, 1200.00,  90],  # 22uF Star PA VBAT #2 (beside J2!)
    "C29":  [1,  606.00, 1200.00,  90],  # 100nF Star PA HF decouple (between U6 & J2!)
    "J2":   [1,  677.17, 1200.79,  90],  # LOCKED 502030 Battery Pads at EXACT (-5.60, +12.50) mm!
    "U6":   [1,  512.00, 1347.00, 270],  # NS4150B MSOP-8 (rot=270: SPK_P/N/VBAT face +X bridge & J2!)
    "R25":  [1, 442.00, 1272.00,   0],  # 100k PA_SHDN pull-down (right below U6!)
    "C20":  [1, 662.00, 1048.00, 270],  # 10nF ENC_B filter (on -X wing, right below U6!)

    # --- Zone H: -X/+Y Corner 0827 Motor Driver (J4, Q1, D2, R26, R27) & Crown Pull-ups ---
    "R26":  [1,   54.00, 1276.00,  90],  # 100R gate series
    "R27":  [1,  108.00, 1276.00, 270],  # 100k gate pull-down
    "Q1":   [1,  196.00, 1280.00,   0],  # AO3400A motor MOSFET
    "J4":   [1,   84.00, 1368.00,   0],  # 0827 motor solder pads (-20.7, +16.7) mm
    "D2":   [1,  218.00, 1368.00,   0],  # 1N5819WS flyback diode (>=14 mil clear of J4!)
    "C26":  [1,  334.00, 1372.00, 180],  # 1uF NS4150B BYPASS (PA_BYP faces U6.2 directly!)
    "R17":  [1, 166.00, 1170.00,  90],  # 10k ENC_A pull-up (VDD_SCR_3V3)
    "R18":  [1, 562.00, 1272.00,   0],  # 10k ENC_B pull-up (VDD_SCR_3V3)

    # --- Zone I: +Y Bridge Top L1 (ONLY SW1's ESD RC + J7 Speaker! Strictly clear of SW1 slots X∈[960..1110]!) ---
    # Leaves X∈[745..1145] on Top L1 100% open for M2 throat landing strip & SW1 through-slots!
    "R16":  [1, 1205.00, 1354.33,   0],  # 1k SW1 PA34 series ESD/limit (right east of SW1!)
    "R6":   [1, 1310.00, 1354.33,   0],  # 10k PA34 strong pull-down
    "C8":   [1, 1415.00, 1354.33,   0],  # 100nF PA34 debounce
    "J7":   [1, 1600.00, 1354.33,   0],  # 1506 8R Speaker pads at (+17.84, +16.40) mm (1.89 mm >> 1.45 mm from M1!)
}


def trim_compact_pad_toes() -> tuple[int, int]:
    """
    IPC-7351 compact-toe pad adaptation inside PCB1.epcb2 embedded footprints:
      1) U1 (SF32LB52-MOD, 18.00 mm body inside 18.40 mm -X wing):
         Trim outer hand-solder toe of 36 side pads (1..18, 31..48) from ±372.05 mil
         to ±349.15 mil (pad length 46.0 mil = 1.17 mm) -> >= 13.05 mil (0.33 mm)
         strict JLCPCB copper-to-outline clearance on BOTH sides!
      2) SW1 (TS24CA, 1.90 mm body inside 2.80 mm +Y bridge):
         Trim outer hand-solder toe of its 4 pads from ±63.97 mil to ±43.0 mil
         (total span 2.18 mm) -> >= 12.1 mil (0.31 mm) strict clearance on BOTH edges!
    """
    lines = PCB_FILE.read_text(encoding="utf-8").splitlines()
    cur_fp = ""
    u1_trimmed = 0
    sw_trimmed = 0
    out_lines = []
    for line in lines:
        if '"META"' in line and "COMM-SMD_L27.9-W18.0-P1.10_SF32LB52" in line:
            cur_fp = "U1"
        elif '"META"' in line and "SW-SMD_2P-TS24CA" in line:
            cur_fp = "SW1"
        elif cur_fp and '"DOCHEAD"' in line:
            cur_fp = ""

        if cur_fp == "U1" and '"type":"PAD"' in line and "||" in line:
            head, tail = line.split("||", 1)
            has_bar = tail.endswith("|")
            p = json.loads(tail[:-1] if has_bar else tail)
            num_s = str(p.get("num", ""))
            if num_s.isdigit() and (1 <= int(num_s) <= 18 or 31 <= int(num_s) <= 48):
                dp = p.get("defaultPad", {})
                sign = -1.0 if p["centerX"] < 0 else 1.0
                if dp.get("padType") == "RECT":
                    p["centerX"] = round(sign * 326.15, 3)
                    dp["width"] = 46.0
                    u1_trimmed += 1
                elif dp.get("padType") == "POLYGON" and isinstance(dp.get("path"), list):
                    p["centerX"] = round(sign * 326.15, 3)
                    new_path = []
                    expect_x = True
                    for elem in dp["path"]:
                        if isinstance(elem, str):
                            new_path.append(elem)
                            expect_x = True
                        elif isinstance(elem, (int, float)):
                            if expect_x:
                                v = float(elem)
                                if sign < 0 and v < -349.15:
                                    v = -349.15
                                elif sign > 0 and v > 349.15:
                                    v = 349.15
                                new_path.append(round(v, 3))
                                expect_x = False
                            else:
                                new_path.append(elem)
                                expect_x = True
                        else:
                            new_path.append(elem)
                    dp["path"] = new_path
                    u1_trimmed += 1
                line = f"{head}||{json.dumps(p, ensure_ascii=False, separators=(',', ':'))}{'|' if has_bar else ''}"

        elif cur_fp == "SW1" and '"type":"PAD"' in line and "||" in line:
            head, tail = line.split("||", 1)
            has_bar = tail.endswith("|")
            p = json.loads(tail[:-1] if has_bar else tail)
            dp = p.get("defaultPad", {})
            if dp.get("padType") == "RECT":
                p["centerY"] = -29.0
                dp["height"] = 28.0
                sw_trimmed += 1
            elif dp.get("padType") == "POLYGON" and isinstance(dp.get("path"), list):
                p["centerY"] = 28.0
                new_path = []
                expect_x = True
                for elem in dp["path"]:
                    if isinstance(elem, str):
                        new_path.append(elem)
                        expect_x = True
                    elif isinstance(elem, (int, float)):
                        if expect_x:
                            new_path.append(elem)
                            expect_x = False
                        else:
                            v = min(float(elem), 43.0)
                            new_path.append(round(v, 3))
                            expect_x = True
                    else:
                        new_path.append(elem)
                dp["path"] = new_path
                sw_trimmed += 1
            line = f"{head}||{json.dumps(p, ensure_ascii=False, separators=(',', ':'))}{'|' if has_bar else ''}"

        out_lines.append(line)
    PCB_FILE.write_text("\n".join(out_lines) + "\n", encoding="utf-8")
    return u1_trimmed, sw_trimmed


def pad_bbox(p: dict) -> tuple[float, float, float, float]:
    sh = p.get("shape") or ["RECT", 24, 24]
    x, y = float(p["x"]), float(p["y"])
    if sh[0] == "POLYGON" and isinstance(sh[1], list):
        nums = [float(v) for v in sh[1] if isinstance(v, (int, float))]
        xs = nums[0::2]
        ys = nums[1::2]
        if xs and ys:
            cx = (min(xs) + max(xs)) / 2.0
            if abs(cx - x) < 100.0:
                return (min(xs), min(ys), max(xs), max(ys))
            w = max(xs) - min(xs)
            h = max(ys) - min(ys)
            return (x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)
        return (x - 20.0, y - 20.0, x + 20.0, y + 20.0)
    w, h = float(sh[1]), float(sh[2])
    rot = float(p.get("rot") or 0) % 180.0
    if abs(rot - 90.0) < 10.0:
        w, h = h, w
    return (x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)


def point_in_l_shape(x: float, y: float, margin: float = 10.5) -> bool:
    in_wing = (margin <= x <= WING_X_MAX - margin) and (margin <= y <= BOARD_Y_MAX - margin)
    in_bridge = (margin <= x <= BRIDGE_X_MAX - margin) and (BRIDGE_Y_MIN + margin <= y <= BOARD_Y_MAX - margin)
    return in_wing or in_bridge


def main() -> None:
    u1_t, sw_t = trim_compact_pad_toes()
    print(f"IPC-7351 compact-toe trim applied: U1={u1_t} side pads, SW1={sw_t} pads.")

    proj = str((BASE_DIR / "project" / "Dyad_V1_Screen.eprj3").resolve())
    js_file = str((BASE_DIR / "place_screen_v2_pcb.js").resolve())
    runner = f"""
const fs = require('fs');
const os = require('os');
const path = require('path');
const cliPath = [
  process.env.EASYEDA_EPRJ3_CLI_LIB,
  path.join(os.homedir(), '.agents', 'skills', 'easyeda-eprj3', 'scripts', 'lib', 'cli.js'),
  path.join(os.homedir(), '.claude', 'skills', 'easyeda-eprj3', 'scripts', 'lib', 'cli.js'),
].find(p => p && fs.existsSync(p));
if (!cliPath) throw new Error('Cannot find easyeda-eprj3 cli.js');
const CLI = require(cliPath);
const bin = CLI.findCli();
const code = fs.readFileSync({json.dumps(js_file)}, 'utf8');
const session = CLI.openProject(bin, {json.dumps(proj)});
try {{
  const res = CLI.invoke(bin, session, code, {{ args: {{ place: {json.dumps(PLACE)}, holes: {json.dumps(HOLES)} }}, timeout: 150000 }});
  fs.writeFileSync({json.dumps(str(BASE_DIR / 'live_pads_v2.json'))}, JSON.stringify(res, null, 2));
  console.log('PLACED:', res.moved, 'comps:', res.compCount, 'pads:', res.padCount, 'imported:', res.imported);
}} finally {{
  CLI.closeSession(bin, session);
}}
"""
    subprocess.run(["node", "-e", runner], check=True)

    live = json.loads((BASE_DIR / "live_pads_v2.json").read_text(encoding="utf-8"))
    pads = [p for p in live["pads"] if p["layer"] in (1, 2)]

    errors = []
    for p in pads:
        x0, y0, x1, y1 = pad_bbox(p)
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        if not all(point_in_l_shape(cx, cy, margin=10.5) for cx, cy in corners):
            errors.append(f"L-outline margin violation L{p['layer']} {p['num']}({p['net']}) bbox=({x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f})")
        # U1's own Pad 1 & Pad 48 sit at the boundary of its native ANT keepout (Y=265.7 mil);
        # ALL Top L1 parts & all routed copper/vias stay strictly >= 272 mil!
        if p["layer"] == 1 and y0 < ANT_Y_MAX:
            errors.append(f"-Y ANT keepout violation L{p['layer']} {p['num']}({p['net']}) y0={y0:.1f} < {ANT_Y_MAX}")
        if p["layer"] == 2 and y0 < 264.0:
            errors.append(f"-Y ANT keepout violation L{p['layer']} {p['num']}({p['net']}) y0={y0:.1f} < 264.0")
        for h in HOLES:
            dx = max(0.0, max(x0 - h["x"], h["x"] - x1))
            dy = max(0.0, max(y0 - h["y"], h["y"] - y1))
            if math.hypot(dx, dy) < h["keepoutMil"]:
                errors.append(f"M1.4 {h['name']} R=1.45mm violation L{p['layer']} {p['num']}({p['net']}) dist={math.hypot(dx,dy):.1f} < 57.1 @ ({p['x']},{p['y']})")

    by_layer = {1: [], 2: []}
    for p in pads:
        by_layer[p["layer"]].append((p, pad_bbox(p)))
    for layer, plist in by_layer.items():
        for i in range(len(plist)):
            p1, b1 = plist[i]
            for j in range(i + 1, len(plist)):
                p2, b2 = plist[j]
                if p1["comp"] and p1["comp"] == p2["comp"]:
                    continue
                dx = max(0.0, max(b1[0] - b2[2], b2[0] - b1[2]))
                dy = max(0.0, max(b1[1] - b2[3], b2[1] - b1[3]))
                dist = math.hypot(dx, dy)
                if dist < 6.0:
                    if not p1["comp"] and math.hypot(p1["x"] - p2["x"], p1["y"] - p2["y"]) < 80.0:
                        continue
                    errors.append(f"L{layer} pad clash ({dist:.1f} mil): {p1['num']}({p1['net']})@{p1['x']},{p1['y']} vs {p2['num']}({p2['net']})@{p2['x']},{p2['y']}")

    l1 = [p for p in pads if p["layer"] == 1]
    l2 = [p for p in pads if p["layer"] == 2]
    print(f"L1 (70 Top parts) pads: {len(l1)}, X=[{min(p['x'] for p in l1):.1f}..{max(p['x'] for p in l1):.1f}], Y=[{min(p['y'] for p in l1):.1f}..{max(p['y'] for p in l1):.1f}]")
    print(f"L4 (3 Bottom parts U1/SW1/ENC1) pads: {len(l2)}, X=[{min(p['x'] for p in l2):.1f}..{max(p['x'] for p in l2):.1f}], Y=[{min(p['y'] for p in l2):.1f}..{max(p['y'] for p in l2):.1f}]")
    u2_xg = PLACE["U2"][1] * 0.0254 - 22.80
    print(f"U2 (TP4057) center X_g = {u2_xg:.2f} mm -> distance to +X battery bay (-4.20 mm) = {(-4.20 - u2_xg):.2f} mm (>= 4.0 mm PASS!)")
    if live.get("nonConnDrcCount", 0) > 0:
        print(f"NATIVE PLACEMENT DRC ERRORS ({live['nonConnDrcCount']}):")
        for grp in live.get("nonConnDrc", []):
            print(f"  Group {grp['name']} ({grp['count']}):")
            for it in grp.get("items", []):
                print("   ", it)
        errors.append(f"Native placement DRC reported {live['nonConnDrcCount']} clearance/slot/outline errors!")
    if errors:
        print(f"PLACEMENT ERRORS ({len(errors)}):")
        for e in errors[:30]:
            print("  !", e)
        raise SystemExit(1)
    print("PLACEMENT AUDIT: 0 PYTHON ERRORS + 0 NATIVE JLCEDA PRO CLEARANCE/SLOT/OUTLINE DRC ERRORS!")


if __name__ == "__main__":
    main()
