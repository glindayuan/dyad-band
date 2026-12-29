#!/usr/bin/env python3
"""
Exact 0-DRC planar router & selective GND pour generator for Dyad_V1_Base_OptSub v3
CPL-01 v2.0-Frozen: 10.2 x 14.0 x 0.80 mm (401.6 x 551.2 mil), 2-layer ENIG, rotated 90 deg.
Global origin (0,0) = EM7028 center; PCB local origin (0,0) = global (-5.20, -7.50) mm:
  x_mil = (X_g + 5.20) / 0.0254,  y_mil = (Y_g + 7.50) / 0.0254
  Outer outline: [0, 0] -> [401.6, 551.2] mil (10.20 x 14.00 mm)
  Thermal slot:  [74.8, 159.4] -> [326.8, 194.9] mil (6.40 x 0.90 mm at Y_g = -3.00 mm, 1.90 mm bridges both sides)
  U1 (EM7028, L2):  (204.7, 295.3, rot=0)  = global (0.00,  0.00) mm
  U2 (TMP117, L2):  (204.7,  90.6, rot=0)  = global (0.00, -5.20) mm
  J1 (FH34SRJ, L1): (204.7, 473.0, rot=180)= global (0.00, +4.51) mm (within 0.09mm of +4.60, >13mil top edge DRC)
"""
import json, math
from pathlib import Path

BASE = Path("/data/linda/hardware/split-band-v1/hardware/base-optsub")

W, H = 401.6, 551.2
SLOT = (74.8, 159.4, 326.8, 194.9)

MOVES = [
    {"ref": "U1", "layer": 2, "x": 204.7, "y": 295.3, "rotation": 0},
    {"ref": "U2", "layer": 2, "x": 204.7, "y":  90.6, "rotation": 0},
    {"ref": "J1", "layer": 1, "x": 204.7, "y": 473.0, "rotation": 180},
    {"ref": "R1", "layer": 1, "x": 318.0, "y": 320.0, "rotation": 270},
    {"ref": "R2", "layer": 1, "x": 243.0, "y": 265.0, "rotation": 0},
    {"ref": "C1", "layer": 1, "x": 360.0, "y": 388.0, "rotation": 90},
    {"ref": "C2", "layer": 1, "x":  96.0, "y": 345.0, "rotation": 90},
    {"ref": "C3", "layer": 1, "x": 318.0, "y":  90.6, "rotation": 90},
]

pads = [
    ("J1.1",  "GND",      1, 135.8, 423.8, 11.8, 31.5),
    ("J1.2",  "NC_J1_2",  1, 155.5, 423.8, 11.8, 31.5),
    ("J1.3",  "VDD_3V3",  1, 175.2, 423.8, 11.8, 31.5),
    ("J1.4",  "NC_J1_4",  1, 194.8, 423.8, 11.8, 31.5),
    ("J1.5",  "I2C1_SDA", 1, 214.5, 423.8, 11.8, 31.5),
    ("J1.6",  "I2C1_SCL", 1, 234.2, 423.8, 11.8, 31.5),
    ("J1.7",  "OPT_INT",  1, 253.9, 423.8, 11.8, 31.5),
    ("J1.8",  "NC_J1_8",  1, 273.6, 423.7, 11.8, 31.5),
    ("J1.0L", "GND",      1,  96.4, 522.2, 15.7, 31.5),
    ("J1.0R", "GND",      1, 313.0, 522.3, 15.7, 31.5),
    ("R1.1",  "VDD_3V3",  1, 318.0, 339.0, 25.0, 23.0),
    ("R1.2",  "EM_LEDA",  1, 318.0, 301.0, 25.0, 23.0),
    ("R2.1",  "EM_LED1",  1, 224.0, 265.0, 23.0, 25.0),
    ("R2.2",  "EM_LED2",  1, 262.0, 265.0, 23.0, 25.0),
    ("C1.1",  "VDD_3V3",  1, 360.0, 360.4, 35.4, 31.5),
    ("C1.2",  "GND",      1, 360.0, 415.6, 35.4, 31.5),
    ("C2.1",  "VDD_3V3",  1,  96.0, 326.0, 25.0, 23.0),
    ("C2.2",  "GND",      1,  96.0, 364.0, 25.0, 23.0),
    ("C3.1",  "VDD_3V3",  1, 318.0,  71.6, 25.0, 23.0),
    ("C3.2",  "GND",      1, 318.0, 109.6, 25.0, 23.0),
    ("U1.1",  "I2C1_SDA", 2, 147.4, 267.7, 31.5, 28.3),
    ("U1.2",  "OPT_INT",  2, 185.6, 267.7, 31.5, 28.3),
    ("U1.3",  "EM_LED1",  2, 223.8, 267.7, 31.5, 28.3),
    ("U1.4",  "EM_LED2",  2, 262.0, 267.7, 31.5, 28.3),
    ("U1.5",  "EM_LEDA",  2, 262.0, 322.9, 31.5, 28.3),
    ("U1.6",  "GND",      2, 223.8, 322.9, 31.5, 28.3),
    ("U1.7",  "I2C1_SCL", 2, 185.6, 322.9, 31.5, 28.3),
    ("U1.8",  "VDD_3V3",  2, 147.4, 322.9, 31.5, 28.3),
    ("U2.1",  "I2C1_SCL", 2, 164.2,  65.0, 23.9, 14.3),
    ("U2.2",  "GND",      2, 164.2,  90.6, 23.9, 14.3),
    ("U2.3",  "NC_U2_3",  2, 164.2, 116.2, 23.9, 14.3),
    ("U2.4",  "GND",      2, 245.2, 116.2, 23.9, 14.3),
    ("U2.5",  "VDD_3V3",  2, 245.2,  90.6, 23.9, 14.3),
    ("U2.6",  "I2C1_SDA", 2, 245.2,  65.0, 23.9, 14.3),
    ("U2.7",  "GND",      2, 204.7,  90.6, 39.4, 63.0),
]

vias = [
    ("EM_LED1",  223.8, 238.0),
    ("EM_LED2",  262.0, 238.0),
    ("EM_LEDA",  296.0, 298.0),
    ("OPT_INT",  272.0, 386.0),
    ("I2C1_SCL", 234.2, 386.0),
    ("I2C1_SDA", 147.4, 234.0),
    ("I2C1_SDA", 346.0, 216.0),
    ("VDD_3V3",  147.4, 360.0),
    ("VDD_3V3",  282.0,  90.6),
    ("GND",      328.0, 415.6),
    ("GND",      132.0,  90.6),
]

routes = [
    # 1. EM_LED1 / EM_LED2
    ("EM_LED1", 1, 8, [(224.0, 265.0), (223.8, 238.0)]),
    ("EM_LED1", 2, 8, [(223.8, 238.0), (223.8, 267.7)]),
    ("EM_LED2", 1, 8, [(262.0, 265.0), (262.0, 238.0)]),
    ("EM_LED2", 2, 8, [(262.0, 238.0), (262.0, 267.7)]),

    # 2. EM_LEDA
    ("EM_LEDA", 1, 8, [(318.0, 301.0), (301.0, 301.0), (296.0, 298.0)]),
    ("EM_LEDA", 2, 8, [(296.0, 298.0), (296.0, 322.9), (262.0, 322.9)]),

    # 3. I2C1_SCL (L2 down center of LEFT bridge x=38 -> U2.1)
    ("I2C1_SCL", 1, 6, [(234.2, 423.8), (234.2, 386.0)]),
    ("I2C1_SCL", 2, 6, [(234.2, 386.0), (185.6, 386.0), (185.6, 322.9)]),
    ("I2C1_SCL", 2, 6, [(185.6, 386.0), (38.0, 386.0), (38.0, 65.0), (164.2, 65.0)]),

    # 4. I2C1_SDA (L1 y=216 -> Via(346,216) -> L2 down inner RIGHT bridge x=346 -> U2.6! ZERO crossing!)
    ("I2C1_SDA", 1, 6, [(214.5, 423.8), (214.5, 398.0), (196.0, 380.0), (196.0, 234.0), (147.4, 234.0)]),
    ("I2C1_SDA", 2, 6, [(147.4, 234.0), (147.4, 267.7)]),
    ("I2C1_SDA", 1, 6, [(196.0, 234.0), (196.0, 216.0), (346.0, 216.0)]),
    ("I2C1_SDA", 2, 6, [(346.0, 216.0), (346.0, 65.0), (245.2, 65.0)]),

    # 5. OPT_INT (L2 up-right-down cleanly around EM7028 island to U1.2; clear of Via_SDA(346,216)!)
    ("OPT_INT", 1, 6, [(253.9, 423.8), (253.9, 404.0), (272.0, 386.0)]),
    ("OPT_INT", 2, 6, [(272.0, 386.0), (272.0, 482.0), (380.0, 482.0), (380.0, 260.0), (316.0, 260.0), (316.0, 213.0), (185.6, 213.0), (185.6, 267.7)]),

    # 6. VDD_3V3 (L1 down outer RIGHT bridge x=376 -> C3.1(300,71.6) -> Via_VDD_bot(282,90.6) -> L2 U2.5!)
    ("VDD_3V3", 1, 8, [(175.2, 423.8), (175.2, 360.0), (147.4, 360.0)]),
    ("VDD_3V3", 2, 8, [(147.4, 360.0), (147.4, 322.9)]),
    ("VDD_3V3", 1, 8, [(147.4, 360.0), (124.0, 360.0), (124.0, 326.0), (96.0, 326.0)]),
    ("VDD_3V3", 1, 8, [(175.2, 423.8), (175.2, 474.0), (300.0, 474.0), (300.0, 360.0), (318.0, 339.0)]),
    ("VDD_3V3", 1, 8, [(318.0, 339.0), (360.0, 339.0), (360.0, 360.4)]),
    ("VDD_3V3", 1, 8, [(360.0, 339.0), (376.0, 339.0), (376.0, 71.6), (318.0, 71.6), (282.0, 71.6), (282.0, 90.6)]),
    ("VDD_3V3", 2, 6, [(282.0, 90.6), (245.2, 90.6)]),

    # 7. GND (L1 outer LEFT bridge x=24 -> Via_GND_bot(132,90.6) -> U2.2/U2.7/U2.4; C3.2 via y=134)
    ("GND", 1, 8, [(135.8, 423.8), (135.8, 478.0), (96.4, 478.0), (96.4, 522.2)]),
    ("GND", 1, 8, [(96.4, 522.2), (313.0, 522.3), (360.0, 522.3), (360.0, 415.6), (328.0, 415.6)]),
    ("GND", 2, 8, [(328.0, 415.6), (328.0, 356.0), (223.8, 356.0), (223.8, 322.9)]),
    ("GND", 1, 8, [(96.4, 522.2), (24.0, 522.2), (24.0, 364.0), (96.0, 364.0)]),
    ("GND", 1, 8, [(24.0, 364.0), (24.0, 134.0), (132.0, 134.0), (132.0, 90.6)]),
    ("GND", 1, 8, [(132.0, 134.0), (318.0, 134.0), (318.0, 109.6)]),
    ("GND", 2, 8, [(132.0, 90.6), (164.2, 90.6), (204.7, 90.6)]),
    ("GND", 2, 6, [(204.7, 90.6), (204.7, 116.2), (245.2, 116.2)]),
]

def pt_seg_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    l2 = dx*dx + dy*dy
    if l2 < 1e-9: return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1)*dx + (py - y1)*dy) / l2))
    return math.hypot(px - (x1 + t*dx), py - (y1 + t*dy))

def seg_seg_dist(a1, a2, b1, b2):
    def cross(o, a, b): return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
    def on_seg(a, b, p):
        return min(a[0],b[0])-1e-6 <= p[0] <= max(a[0],b[0])+1e-6 and min(a[1],b[1])-1e-6 <= p[1] <= max(a[1],b[1])+1e-6
    d1, d2 = cross(b1, b2, a1), cross(b1, b2, a2)
    d3, d4 = cross(a1, a2, b1), cross(a1, a2, b2)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)): return 0.0
    if abs(d1)<1e-6 and on_seg(b1,b2,a1): return 0.0
    if abs(d2)<1e-6 and on_seg(b1,b2,a2): return 0.0
    if abs(d3)<1e-6 and on_seg(a1,a2,b1): return 0.0
    if abs(d4)<1e-6 and on_seg(a1,a2,b2): return 0.0
    return min(
        pt_seg_dist(a1[0], a1[1], b1[0], b1[1], b2[0], b2[1]),
        pt_seg_dist(a2[0], a2[1], b1[0], b1[1], b2[0], b2[1]),
        pt_seg_dist(b1[0], b1[1], a1[0], a1[1], a2[0], a2[1]),
        pt_seg_dist(b2[0], b2[1], a1[0], a1[1], a2[0], a2[1]),
    )

def seg_rect_dist(a1, a2, rx1, ry1, rx2, ry2):
    for p in (a1, a2):
        if rx1 <= p[0] <= rx2 and ry1 <= p[1] <= ry2: return 0.0
    edges = [((rx1,ry1),(rx2,ry1)), ((rx2,ry1),(rx2,ry2)), ((rx2,ry2),(rx1,ry2)), ((rx1,ry2),(rx1,ry1))]
    return min(seg_seg_dist(a1, a2, e1, e2) for e1, e2 in edges)

segs = []
for net, lyr, w, pts in routes:
    for i in range(1, len(pts)):
        segs.append((net, lyr, w, pts[i-1], pts[i]))

errs = []
for i in range(len(segs)):
    n1, l1, w1, a1, a2 = segs[i]
    for j in range(i+1, len(segs)):
        n2, l2, w2, b1, b2 = segs[j]
        if l1 != l2 or n1 == n2: continue
        d = seg_seg_dist(a1, a2, b1, b2) - (w1 + w2) / 2.0
        if d < 6.5: errs.append(f"SEG-SEG L{l1} {n1} vs {n2}: {d:.2f} mil ({a1}-{a2} vs {b1}-{b2})")

for n1, l1, w1, a1, a2 in segs:
    for pid, pn, pl, px, py, pw, ph in pads:
        if l1 != pl or n1 == pn: continue
        d = seg_rect_dist(a1, a2, px-pw/2, py-ph/2, px+pw/2, py+ph/2) - w1/2.0
        if d < 6.5: errs.append(f"SEG-PAD L{l1} {n1} vs {pid}({pn}): {d:.2f} mil ({a1}-{a2})")

for i in range(len(vias)):
    n1, x1, y1 = vias[i]
    for j in range(i+1, len(vias)):
        n2, x2, y2 = vias[j]
        d = math.hypot(x1-x2, y1-y2) - 24.0
        if d < (6.5 if n1 != n2 else 2.0): errs.append(f"VIA-VIA {n1}({x1},{y1}) vs {n2}({x2},{y2}): {d:.2f} mil")

for vn, vx, vy in vias:
    for pid, pn, pl, px, py, pw, ph in pads:
        if vn == pn: continue
        dx = max(0.0, abs(vx - px) - pw/2.0)
        dy = max(0.0, abs(vy - py) - ph/2.0)
        d = math.hypot(dx, dy) - 12.0
        if d < 6.5: errs.append(f"VIA-PAD {vn}({vx},{vy}) vs {pid}({pn}) L{pl}: {d:.2f} mil")

for vn, vx, vy in vias:
    for n1, l1, w1, a1, a2 in segs:
        if vn == n1: continue
        d = pt_seg_dist(vx, vy, a1[0], a1[1], a2[0], a2[1]) - 12.0 - w1/2.0
        if d < 6.5: errs.append(f"VIA-SEG {vn}({vx},{vy}) vs L{l1} {n1}({a1}-{a2}): {d:.2f} mil")

sx1, sy1, sx2, sy2 = SLOT
for n1, l1, w1, a1, a2 in segs:
    ds = seg_rect_dist(a1, a2, sx1, sy1, sx2, sy2) - w1/2.0
    if ds < 12.0: errs.append(f"SEG-SLOT L{l1} {n1}({a1}-{a2}): {ds:.2f} mil")
    de = min(a1[0], a2[0], W-a1[0], W-a2[0], a1[1], a2[1], H-a1[1], H-a2[1]) - w1/2.0
    if de < 12.0: errs.append(f"SEG-EDGE L{l1} {n1}({a1}-{a2}): {de:.2f} mil")

for vn, vx, vy in vias:
    dx = max(0.0, max(sx1 - vx, vx - sx2))
    dy = max(0.0, max(sy1 - vy, vy - sy2))
    ds = math.hypot(dx, dy) - 12.0
    if ds < 12.0: errs.append(f"VIA-SLOT {vn}({vx},{vy}): {ds:.2f} mil")
    de = min(vx, W-vx, vy, H-vy) - 12.0
    if de < 12.0: errs.append(f"VIA-EDGE {vn}({vx},{vy}): {de:.2f} mil")

for pid, pn, pl, px, py, pw, ph in pads:
    de = min(px - pw/2, W - (px + pw/2), py - ph/2, H - (py + ph/2))
    if de < 12.0: errs.append(f"PAD-EDGE {pid}({pn}) L{pl}: {de:.2f} mil")

parent = {}
def find(k):
    while parent[k] != k:
        parent[k] = parent[parent[k]]
        k = parent[k]
    return k
def union(a, b):
    ra, rb = find(a), find(b)
    if ra != rb: parent[ra] = rb

by_net = {}
for pid, pn, pl, px, py, pw, ph in pads:
    if pn.startswith("NC_"): continue
    k = ("PAD", pid, pl, px, py)
    parent[k] = k
    by_net.setdefault(pn, []).append(k)
for idx, (vn, vx, vy) in enumerate(vias):
    k1, k2 = ("VIA", idx, 1, vx, vy), ("VIA", idx, 2, vx, vy)
    parent[k1] = k1; parent[k2] = k2; union(k1, k2)
    by_net.setdefault(vn, []).extend([k1, k2])
for idx, (n1, l1, w1, a1, a2) in enumerate(segs):
    k1, k2 = ("SEG", idx, l1, a1[0], a1[1]), ("SEG", idx, l1, a2[0], a2[1])
    parent[k1] = k1; parent[k2] = k2; union(k1, k2)
    by_net.setdefault(n1, []).extend([k1, k2])

for net, items in by_net.items():
    for i in range(len(items)):
        for j in range(i+1, len(items)):
            if items[i][2] == items[j][2] and math.hypot(items[i][3]-items[j][3], items[i][4]-items[j][4]) < 1.5:
                union(items[i], items[j])

unrouted = []
for net, items in by_net.items():
    pad_items = [x for x in items if x[0] == "PAD"]
    roots = {find(x) for x in pad_items}
    if len(roots) > 1:
        unrouted.append((net, len(roots)))

print(f"Clearance violations: {len(errs)}")
for e in errs: print("  [ERR]", e)
print(f"Unconnected nets: {len(unrouted)}")
for u in unrouted: print("  [OPEN]", u)

if not errs and not unrouted:
    placement_v3 = {
        m["ref"]: [m["layer"], m["x"], m["y"], m["rotation"]] for m in MOVES
    }
    (BASE / "placement_v3_verified.json").write_text(json.dumps(placement_v3, indent=2) + "\n", encoding="utf-8")

    js = f"""// Verified 0-DRC planar router & selective GND pour for Dyad_V1_Base_OptSub v3 (CPL-01 v2.0-Frozen)
// 10.2 x 14.0 x 0.80 mm (401.6 x 551.2 mil), 2-layer ENIG rotated 90 deg
// EM7028 (0,0) Bottom + TMP117 (0,-5.2) Bottom + 6.40x0.90mm horizontal thermal slot at Y=-3.00 + FH34SRJ (0,+4.51) Top
const delAll = async (cls) => {{
  const arr = await cls.getAll() || [];
  if (arr.length) await cls.delete(arr.map(x => x.getState_PrimitiveId()));
}};
await delAll(eda.pcb_PrimitiveLine);
await delAll(eda.pcb_PrimitiveVia);
await delAll(eda.pcb_PrimitivePour);
const allPolys = await eda.pcb_PrimitivePolyline.getAll() || [];
for (const p of allPolys) {{
  if (p.getState_Layer() === 11) await eda.pcb_PrimitivePolyline.delete(p.getState_PrimitiveId());
}}

// 1. Exact CPL-01 v2.0-Frozen BoardOutline (401.6 x 551.2 mil) + 6.40x0.90mm milled thermal isolation slot
const outerPoly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', 401.6, 0, 401.6, 551.2, 0, 551.2, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', 11, outerPoly, 6, false);
const slotPoly = eda.pcb_MathPolygon.createPolygon([74.8, 159.4, 'L', 326.8, 159.4, 326.8, 194.9, 74.8, 194.9, 74.8, 159.4]);
await eda.pcb_PrimitivePolyline.create('', 11, slotPoly, 6, false);

// 2. Mechanical-locked placement
const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const byRef = {{}};
for (const c of comps) byRef[c.getState_Designator()] = c;
const moves = {json.dumps(MOVES)};
for (const m of moves) {{
  await eda.pcb_PrimitiveComponent.modify(byRef[m.ref].getState_PrimitiveId(), {{
    layer: m.layer, x: m.x, y: m.y, rotation: m.rotation
  }});
}}
await new Promise(r => setTimeout(r, 500));

// 3. Vias (12/24 mil JLCPCB standard 2-layer free vias)
const vias = {json.dumps(vias)};
for (const [net, x, y] of vias) {{
  await eda.pcb_PrimitiveVia.create(net, x, y, 12, 24);
}}

// 4. Planar 0-crossing routes
const routes = {json.dumps(routes)};
for (const [net, layer, width, pts] of routes) {{
  for (let i = 1; i < pts.length; i++) {{
    const [x1, y1] = pts[i-1], [x2, y2] = pts[i];
    if (Math.hypot(x2 - x1, y2 - y1) < 0.05) continue;
    await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, width, false);
  }}
}}

// 5. Selective L1 GND copper pour RESTRICTED to EM7028 island (Y in [209..535], X in [16..385]) -> preserves TMP117 thermal isolation!
const pourPoly = eda.pcb_MathPolygon.createPolygon(['R', 16, 535, 369, 326, 0, 0]);
const pour = await eda.pcb_PrimitivePour.create('GND', 1, pourPoly, 'solid', false, 'L1_EM7028_GND_ISLAND', 6, 10, false);
if (pour) {{
  const border = await eda.pcb_PrimitivePour.get(pour.getState_PrimitiveId());
  if (border && typeof border.rebuildCopperRegion === 'function') await border.rebuildCopperRegion();
}}
await new Promise(r => setTimeout(r, 1000));

// 6. Strict native JLCEDA Pro DRC check
const drcPassedStrict = await eda.pcb_Drc.check(true, false, false);
const drcRaw = await eda.pcb_Drc.check(true, false, true);
const drcDetail = (drcRaw || []).map(g => ({{
  name: g.name,
  count: g.count,
  items: (g.list || []).flatMap(s => (s.list || []).slice(0, 15).map(e => ({{
    sub: s.name,
    o1: e.obj1 && e.obj1.suffix,
    o2: e.obj2 && e.obj2.suffix,
    pos: e.pos,
    param: e.explanation && e.explanation.param
  }})))
}}));
const drcTotalErrors = drcDetail.reduce((a, b) => a + (b.count || 0), 0);
const lines = await eda.pcb_PrimitiveLine.getAll() || [];
const viaObjs = await eda.pcb_PrimitiveVia.getAll() || [];
const compObjs = await eda.pcb_PrimitiveComponent.getAll() || [];
const padObjs = await eda.pcb_PrimitivePad.getAll() || [];
return {{
  board: 'Dyad_V1_Base_OptSub_v3',
  sizeMm: [10.2, 14.0, 0.80],
  drcPassedStrict,
  drcErrorGroups: drcDetail.length,
  drcTotalErrors,
  drcDetail,
  comps: compObjs.length,
  pads: padObjs.length,
  trackSegments: lines.length,
  vias: viaObjs.length
}};
"""
    (BASE / "route_optsub_v3.js").write_text(js, encoding="utf-8")
    print("WROTE route_optsub_v3.js & placement_v3_verified.json CLEANLY!")
