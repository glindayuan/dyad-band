#!/usr/bin/env python3
"""
Verified two-sided PCB placement & geometric clearance audit for Dyad_V1_Screen v1
(39.0 x 23.0 x 0.60 mm = 1535.43 x 905.51 mil, 2-layer Lead-Free HASL, 100% 0603 passives).

Coordinate convention (matching mechanical/params.json & screen_pcb_outline.dxf):
  Global center (0.0, 0.0) mm = Local PCB (767.72, 452.76) mil
  x_loc = (X_g + 19.50) / 0.0254,  y_loc = (Y_g + 11.50) / 0.0254

Two-sided mechanical plan (zero collision + ultra-short routing + easy hotplate self-soldering):
  - Bottom Layer (L2): ONLY U1 (LC-OPEN-SF32LB52-MOD-N16R8, C42924267) at
    (690.0, 452.8, rot=270) -> global body center (-5.25, 0.00) mm, BLE antenna strictly
    facing -X (X_loc in [0..265] mil = 6.73 mm 2-layer copper-free antenna keepout!),
    cleanly clearing +X 201022 battery bay (X_g in [+9.30, +19.30] mm, X_loc >= 1134 mil).
      * -Y edge of U1 (Y=115.2 mil): PA00..PA09 QSPI LCD + TP_RST (Pads 47..38)
      * +Y edge of U1 (Y=790.4 mil): PA42(HALL_DET#), PA41(TP_INT), PA38(VBUS_DET),
        PA36/35(USB), PA34(PWR_RST), PA33(TP_I2C_SDA), VDD33_VOUT2 (Pads 1..18)
      * +X edge of U1 (X=1091.1 mil): PA18/19(DBG), VSYS(27), PA31/30/29/28, VBATS(61)
  - Top Layer (L1): All 29 remaining low-profile parts (H <= 1.15 mm, 20/20 passives 0603),
    strictly clear of -X BLE antenna keepout (all copper/parts X_loc >= 275 mil):
      * J3 (FH34SRJ-22S-0.5SH(50), H=1.00mm) on -Y edge (660, 105, rot=0), mouth facing -Y
        outward, sitting right above U1's -Y QSPI edge for ultra-short direct QSPI routing!
      * U3 (DRV5032FA Hall) at exact magnetic symmetry null axis (0.0, +8.5) mm =
        (767.7, 787.4) mil right beside U1's +Y HALL_DET# edge!
      * J1 (3-Pin symmetric [GND]-[5V_IN]-[GND], 4.0mm pitch) at exact DXF center
        (-4,0)/(0,0)/(+4,0) mm = (610.2/767.7/925.2, 452.8) mil!
      * Charging/Power (U2 TP4057, R3 20k, D1 SMF5.0A, C1/C2/C4/C5, R1/R2/R4/R5/C3, J2 201022)
        in +X wing right beside U1's VSYS/VBATS/VBAT_ADC/CHRG_STAT# edge!
      * J5 (1.27mm 6P Debug) along -Y/+X right beside U1.30/29 (PA18/PA19); J6 (2P USB) on +Y!
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
BW, BH = 1535.43, 905.51
ANT_X_MAX = 265.0  # 2-layer 100% copper-free BLE antenna keepout (X_loc <= 265 mil)

PLACE: dict[str, list[float]] = {
    # --- Bottom Layer (L2): ONLY U1 (SF32LB52-MOD) ---
    "U1":   [2,  690.0, 452.8, 270],  # Global body center (-5.25, 0.00)mm, antenna -X, QSPI -Y!

    # --- Top Layer (L1): -Y Edge 22-Pin AMOLED FPC (wide-open 180 mil fanout runway above J3!) ---
    "J3":   [1,  660.0, 105.0,   0],  # FH34SRJ-22S (H=1.00mm), mouth facing -Y! Pads X=[414..906], Y=[56..154]
    "C6":   [1,  355.0, 560.0,  90],  # 4.7uF 0603 VDD_3V3 (left pocket, wide open!)
    "C7":   [1,  445.0, 560.0,  90],  # 100nF 0603 VDD_3V3 HF decouple
    "R7":   [1,  355.0, 420.0,  90],  # 4.7k 0603 TP_I2C_SDA pull-up
    "R8":   [1,  445.0, 420.0,  90],  # 4.7k 0603 TP_I2C_SCL pull-up

    # --- Top Layer (L1): Exact DXF Center Symmetric 3-Pin Charging Pads ---
    "J1":   [1,  767.7, 452.8,   0],  # Exact (-4.0,0)/(0,0)/(+4.0,0)mm = (610.2/767.7/925.2, 452.8) mil!

    # --- Top Layer (L1): +Y Edge Magnetic Symmetry Null Axis Hall Wakeup + USB + PA34 Reset ---
    "U3":   [1,  767.7, 787.4,   0],  # DRV5032FA exact (0.0, +8.5)mm null axis!
    "C9":   [1,  655.0, 787.4,  90],  # 100nF 0603 VBAT right beside U3
    "R9":   [1,  560.0, 787.4,  90],  # 330k 0603 Hall level-shift top
    "R10":  [1,  475.0, 787.4,  90],  # 1M 0603 Hall level-shift bottom (right next to U1.4 PA42!)
    "R6":   [1,  905.0, 787.4,  90],  # 10k 0603 PA34 PWR_RST pull-down (right over U1.14 PA34!)
    "C8":   [1,  985.0, 787.4,  90],  # 100nF 0603 PA34 debounce filter
    "J6":   [1, 1085.0, 825.0,   0],  # 1.27mm 2-Pin bare-copper USB D+/D- test pads (+Y edge)

    # --- Top Layer (L1): +X Wing — 50mA Charging, TVS, 201022 LiPo, ADC, VSYS Decouple, LED, Debug ---
    "R1":   [1, 1075.0, 625.0,  90],  # 100k 0603 VBUS_DET top
    "R2":   [1, 1075.0, 505.0,  90],  # 100k 0603 VBUS_DET bottom
    "D1":   [1, 1215.0, 645.0,   0],  # SMF5.0A 5V TVS (near J1 & U2)
    "C1":   [1, 1215.0, 540.0,   0],  # 1uF 0603 5V_IN input cap
    "U2":   [1, 1365.0, 645.0,   0],  # TP4057-42 50mA charger IC
    "R3":   [1, 1460.0, 645.0,  90],  # 20k 1% 0603 Rprog (50mA) right next to U2.Pin6!
    "C2":   [1, 1365.0, 520.0,   0],  # 10uF 0603 VBAT charger cap
    "J2":   [1, 1445.0, 360.0,  90],  # 2-Pin 201022 LiPo battery wire pads (right over +X battery bay!)
    "C4":   [1, 1185.0, 395.0,   0],  # 10uF 0603 VSYS bulk decouple right next to U1.27!
    "C5":   [1, 1185.0, 315.0,   0],  # 100nF 0603 VSYS HF decouple right next to U1.27!
    "R4":   [1, 1320.0, 395.0,  90],  # 1M 0603 VBAT_ADC top
    "R5":   [1, 1320.0, 275.0,  90],  # 1M 0603 VBAT_ADC bottom
    "C3":   [1, 1185.0, 225.0,   0],  # 100nF 0603 VBAT_ADC GPADC filter

    # --- Top Layer (L1): +X/+Y Status LED & -Y/+X 1.27mm 6-Pin Bare-Copper Debug Pads ---
    "R11":  [1, 1265.0, 815.0,   0],  # 1k 0603 LED current limit
    "LED1": [1, 1415.0, 815.0,   0],  # KT-0603W warm white status LED (+X/+Y corner)
    "J5":   [1, 1295.0,  85.0,   0],  # 1.27mm 6-Pin bare-copper SWD/UART debug clamp pads (right beside U1.30/29!)
}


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


def main() -> None:
    proj = str((BASE_DIR / "project" / "Dyad_V1_Screen.eprj3").resolve())
    js_file = str((BASE_DIR / "place_screen_pcb_v1.js").resolve())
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
const info = CLI.requireCli({{}});
const code = fs.readFileSync({json.dumps(js_file)}, 'utf8');
const session = CLI.openProject(info.bin, {json.dumps(proj)});
try {{
  const res = CLI.invoke(info.bin, session, code, {{ args: {{ place: {json.dumps(PLACE)} }}, timeout: 120000 }});
  fs.writeFileSync({json.dumps(str(BASE_DIR / 'live_pads_v1.json'))}, JSON.stringify(res, null, 2));
  console.log('PLACED:', res.moved, 'comps:', res.compCount, 'pads:', res.padCount, 'imported:', res.imported);
}} finally {{
  CLI.closeSession(info.bin, session);
}}
"""
    subprocess.run(["node", "-e", runner], check=True)

    live = json.loads((BASE_DIR / "live_pads_v1.json").read_text(encoding="utf-8"))
    pads = live["pads"]
    # Verify: (1) Zero antenna keepout intrusion on L1, (2) Board-edge margin >= 14 mil on all pads,
    # (3) Same-layer inter-component pad clearance >= 12 mil!
    errors = []
    for p in pads:
        x0, y0, x1, y1 = pad_bbox(p)
        if x0 < 14.0 or x1 > BW - 14.0 or y0 < 14.0 or y1 > BH - 14.0:
            errors.append(f"Edge margin violation: {p['comp']}.{p['num']} ({p['net']}) bbox=({x0:.1f},{y0:.1f},{x1:.1f},{y1:.1f})")
        if p["layer"] == 1 and x0 < ANT_X_MAX:
            errors.append(f"L1 antenna keepout violation: {p['comp']}.{p['num']} x0={x0:.1f} < {ANT_X_MAX}")

    by_layer = {1: [], 2: []}
    for p in pads:
        by_layer[p["layer"]].append((p, pad_bbox(p)))
    for layer, plist in by_layer.items():
        for i in range(len(plist)):
            p1, b1 = plist[i]
            for j in range(i + 1, len(plist)):
                p2, b2 = plist[j]
                if p1["comp"] == p2["comp"]:
                    continue
                dx = max(0.0, max(b1[0] - b2[2], b2[0] - b1[2]))
                dy = max(0.0, max(b1[1] - b2[3], b2[1] - b1[3]))
                dist = math.hypot(dx, dy)
                if dist < 12.0:
                    errors.append(f"L{layer} pad clash ({dist:.1f} mil): {p1['comp']}.{p1['num']} vs {p2['comp']}.{p2['num']}")

    l2 = [p for p in pads if p["layer"] == 2]
    l1 = [p for p in pads if p["layer"] == 1]
    print(f"L2 (U1) pads: {len(l2)}, X=[{min(p['x'] for p in l2):.1f}..{max(p['x'] for p in l2):.1f}], Y=[{min(p['y'] for p in l2):.1f}..{max(p['y'] for p in l2):.1f}]")
    print(f"L1 (29 parts) pads: {len(l1)}, X=[{min(p['x'] for p in l1):.1f}..{max(p['x'] for p in l1):.1f}], Y=[{min(p['y'] for p in l1):.1f}..{max(p['y'] for p in l1):.1f}]")
    if errors:
        print("PLACEMENT ERRORS:")
        for e in errors[:20]:
            print("  !", e)
        raise SystemExit(1)
    print("PLACEMENT AUDIT: 0 ERRORS! (Zero edge violations, zero antenna keepout violations, zero pad clashes!)")


if __name__ == "__main__":
    main()
