import json, math

W, H = 551.0, 472.0
SLOT = (148.0, 94.0, 184.0, 378.0)  # 0.91 x 7.21 mm full-span milled thermal slot

MOVES = [
    {"ref": "U1", "layer": 2, "x": 276, "y": 236, "rotation": 0},
    {"ref": "U2", "layer": 2, "x": 71,  "y": 236, "rotation": 0},
    {"ref": "J1", "layer": 1, "x": 380, "y": 392, "rotation": 180},
    {"ref": "R1", "layer": 1, "x": 420, "y": 228, "rotation": 90},
    {"ref": "R2", "layer": 1, "x": 314, "y": 126, "rotation": 0},
    {"ref": "C1", "layer": 1, "x": 475, "y": 195, "rotation": 90},
    {"ref": "C2", "layer": 1, "x": 260, "y": 236, "rotation": 0},
    {"ref": "C3", "layer": 1, "x": 71,  "y": 125, "rotation": 270},
]

pads = [
    ("J1.1",  "GND",      1, 311.1, 342.8, 11.8, 31.5),
    ("J1.2",  "NC_J1_2",  1, 330.8, 342.8, 11.8, 31.5),
    ("J1.3",  "VDD_3V3",  1, 350.5, 342.8, 11.8, 31.5),
    ("J1.4",  "NC_J1_4",  1, 370.1, 342.8, 11.8, 31.5),
    ("J1.5",  "I2C1_SDA", 1, 389.8, 342.8, 11.8, 31.5),
    ("J1.6",  "I2C1_SCL", 1, 409.5, 342.8, 11.8, 31.5),
    ("J1.7",  "OPT_INT",  1, 429.2, 342.8, 11.8, 31.5),
    ("J1.8",  "NC_J1_8",  1, 448.9, 342.7, 11.8, 31.5),
    ("J1.0L", "GND",      1, 271.7, 441.2, 15.7, 31.5),
    ("J1.0R", "GND",      1, 488.3, 441.3, 15.7, 31.5),
    ("R1.1",  "VDD_3V3",  1, 420.0, 209.0, 23.0, 25.0),
    ("R1.2",  "EM_LEDA",  1, 420.0, 247.0, 23.0, 25.0),
    ("R2.1",  "EM_LED1",  1, 295.0, 126.0, 23.0, 25.0),
    ("R2.2",  "EM_LED2",  1, 333.0, 126.0, 23.0, 25.0),
    ("C1.1",  "VDD_3V3",  1, 475.0, 167.4, 31.5, 35.4),
    ("C1.2",  "GND",      1, 475.0, 222.6, 31.5, 35.4),
    ("C2.1",  "VDD_3V3",  1, 241.0, 236.0, 23.0, 25.0),
    ("C2.2",  "GND",      1, 279.0, 236.0, 23.0, 25.0),
    ("C3.1",  "VDD_3V3",  1,  71.0, 144.0, 23.0, 25.0),
    ("C3.2",  "GND",      1,  71.0, 106.0, 23.0, 25.0),
    ("U1.1",  "I2C1_SDA", 2, 218.7, 208.4, 31.5, 28.3),
    ("U1.2",  "OPT_INT",  2, 256.9, 208.4, 31.5, 28.3),
    ("U1.3",  "EM_LED1",  2, 295.1, 208.4, 31.5, 28.3),
    ("U1.4",  "EM_LED2",  2, 333.3, 208.4, 31.5, 28.3),
    ("U1.5",  "EM_LEDA",  2, 333.3, 263.6, 31.5, 28.3),
    ("U1.6",  "GND",      2, 295.1, 263.6, 31.5, 28.3),
    ("U1.7",  "I2C1_SCL", 2, 256.9, 263.6, 31.5, 28.3),
    ("U1.8",  "VDD_3V3",  2, 218.7, 263.6, 31.5, 28.3),
    ("U2.1",  "I2C1_SCL", 2,  30.5, 210.4, 23.9, 14.3),
    ("U2.2",  "GND",      2,  30.5, 236.0, 23.9, 14.3),
    ("U2.3",  "NC_U2_3",  2,  30.5, 261.6, 23.9, 14.3),
    ("U2.4",  "GND",      2, 111.5, 261.6, 23.9, 14.3),
    ("U2.5",  "VDD_3V3",  2, 111.5, 236.0, 23.9, 14.3),
    ("U2.6",  "I2C1_SDA", 2, 111.5, 210.4, 23.9, 14.3),
    ("U2.7",  "GND",      2,  71.0, 236.0, 39.4, 63.0),
]

vias = [
    ("EM_LED1",  295.1, 168.0),
    ("EM_LED2",  333.3, 168.0),
    ("EM_LEDA",  386.0, 263.6),
    ("OPT_INT",  446.0, 296.0),
    ("I2C1_SCL", 409.5, 296.0),
    ("I2C1_SCL", 232.0, 412.0),
    ("I2C1_SCL",  30.5, 168.0),
    ("I2C1_SDA", 362.0,  78.0),
    ("VDD_3V3",  208.0, 314.0),
    ("VDD_3V3",  111.5, 304.0),
    ("GND",      295.1, 304.0),
    ("GND",       71.0,  62.0),
]

routes = [
    # EM_LED1 / EM_LED2
    ("EM_LED1", 1, 8, [(295.0, 126.0), (295.1, 168.0)]),
    ("EM_LED1", 2, 8, [(295.1, 168.0), (295.1, 208.4)]),
    ("EM_LED2", 1, 8, [(333.0, 126.0), (333.3, 168.0)]),
    ("EM_LED2", 2, 8, [(333.3, 168.0), (333.3, 208.4)]),

    # EM_LEDA
    ("EM_LEDA", 1, 8, [(420.0, 247.0), (402.0, 247.0), (386.0, 263.6)]),
    ("EM_LEDA", 2, 8, [(386.0, 263.6), (333.3, 263.6)]),

    # OPT_INT
    ("OPT_INT", 1, 6, [(429.2, 342.8), (429.2, 312.0), (446.0, 296.0)]),
    ("OPT_INT", 2, 6, [(446.0, 296.0), (446.0, 130.0), (256.9, 130.0), (256.9, 208.4)]),

    # I2C1_SCL
    ("I2C1_SCL", 1, 6, [(409.5, 342.8), (409.5, 296.0)]),
    ("I2C1_SCL", 2, 6, [(409.5, 296.0), (409.5, 352.0), (256.9, 352.0), (256.9, 263.6)]),
    ("I2C1_SCL", 2, 6, [(256.9, 352.0), (232.0, 352.0), (232.0, 412.0)]),
    ("I2C1_SCL", 1, 6, [(232.0, 412.0), (30.5, 412.0), (30.5, 168.0)]),
    ("I2C1_SCL", 2, 6, [(30.5, 168.0), (30.5, 210.4)]),

    # I2C1_SDA (L1 down X=362 -> Via(362,78) -> L2 Y=78 to U1.1 & U2.6)
    ("I2C1_SDA", 1, 6, [(389.8, 342.8), (389.8, 316.0), (362.0, 288.0), (362.0, 78.0)]),
    ("I2C1_SDA", 2, 6, [(362.0, 78.0), (218.7, 78.0), (218.7, 208.4)]),
    ("I2C1_SDA", 2, 6, [(218.7, 78.0), (111.5, 78.0), (111.5, 210.4)]),

    # VDD_3V3 (L1 around GND pocket, down X=241 to Y=42, right to C1/R1, left under slot to C3/U2.5)
    ("VDD_3V3", 1, 8, [(350.5, 342.8), (350.5, 298.0), (344.0, 291.0), (344.0, 202.0), (241.0, 202.0), (241.0, 236.0)]),
    ("VDD_3V3", 1, 8, [(241.0, 236.0), (241.0, 314.0), (208.0, 314.0)]),
    ("VDD_3V3", 2, 8, [(208.0, 314.0), (208.0, 263.6), (218.7, 263.6)]),
    ("VDD_3V3", 1, 8, [(241.0, 202.0), (241.0, 42.0), (475.0, 42.0), (475.0, 167.4)]),
    ("VDD_3V3", 1, 8, [(475.0, 167.4), (420.0, 167.4), (420.0, 209.0)]),
    ("VDD_3V3", 1, 8, [(241.0, 42.0), (104.0, 42.0), (104.0, 144.0), (71.0, 144.0)]),
    ("VDD_3V3", 1, 8, [(104.0, 144.0), (111.5, 152.0), (111.5, 304.0)]),
    ("VDD_3V3", 2, 5, [(111.5, 304.0), (133.0, 304.0), (133.0, 236.0), (111.5, 236.0)]),

    # GND
    ("GND", 1, 8, [(311.1, 342.8), (311.1, 304.0), (295.1, 304.0)]),
    ("GND", 1, 8, [(279.0, 236.0), (279.0, 304.0), (295.1, 304.0)]),
    ("GND", 2, 8, [(295.1, 304.0), (295.1, 263.6)]),
    ("GND", 1, 8, [(311.1, 342.8), (311.1, 384.0), (271.7, 384.0), (271.7, 441.2)]),
    ("GND", 1, 8, [(271.7, 441.2), (488.3, 441.3), (516.0, 441.3), (516.0, 222.6), (475.0, 222.6)]),
    ("GND", 1, 8, [(516.0, 222.6), (516.0, 18.0), (71.0, 18.0), (71.0, 62.0), (71.0, 106.0)]),
    ("GND", 2, 8, [(71.0, 62.0), (71.0, 236.0)]),
    ("GND", 2, 8, [(71.0, 236.0), (30.5, 236.0)]),
    ("GND", 2, 6, [(71.0, 236.0), (71.0, 261.6), (111.5, 261.6)]),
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
        if d < 6.5: errs.append(f"SEG-PAD L{l1} {n1} vs {pid}({pn}): {d:.2f} mil")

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
    if de < 11.5: errs.append(f"SEG-EDGE L{l1} {n1}({a1}-{a2}): {de:.2f} mil")

for vn, vx, vy in vias:
    dx = max(0.0, max(sx1 - vx, vx - sx2))
    dy = max(0.0, max(sy1 - vy, vy - sy2))
    ds = math.hypot(dx, dy) - 12.0
    if ds < 12.0: errs.append(f"VIA-SLOT {vn}({vx},{vy}): {ds:.2f} mil")
    de = min(vx, W-vx, vy, H-vy) - 12.0
    if de < 11.5: errs.append(f"VIA-EDGE {vn}({vx},{vy}): {de:.2f} mil")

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
    js = f"""// Verified 0-DRC planar router & selective GND pour for Dyad_V1_Base_OptSub v2 (14.0 x 12.0 mm, 2-layer ENIG)
// FH34SRJ-8S-0.5SH(50) (C88372, H=1.0mm dual-contact) + EM7028 + R1(10R)/R2(0R) + TMP117 + 0.91x7.21mm thermal slot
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

// 1. BoardOutline + 0.91x7.21mm milled thermal isolation slot
const outerPoly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', 551, 0, 551, 472, 0, 472, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', 11, outerPoly, 6, false);
const slotPoly = eda.pcb_MathPolygon.createPolygon([148, 94, 'L', 184, 94, 184, 378, 148, 378, 148, 94]);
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
await new Promise(r => setTimeout(r, 400));

// 3. Vias (12/24 mil JLCPCB standard)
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

// 5. Selective L1 GND copper pour RESTRICTED to EM7028 island (X=[196..535], Y=[16..456]) -> preserves TMP117 thermal isolation!
const pourPoly = eda.pcb_MathPolygon.createPolygon(['R', 196, 456, 339, 440, 0, 0]);
const pour = await eda.pcb_PrimitivePour.create('GND', 1, pourPoly, 'solid', false, 'L1_EM7028_GND_ISLAND', 6, 10, false);
if (pour) {{
  const border = await eda.pcb_PrimitivePour.get(pour.getState_PrimitiveId());
  if (border && typeof border.rebuildCopperRegion === 'function') await border.rebuildCopperRegion();
}}
await new Promise(r => setTimeout(r, 900));

// 6. Strict native JLCEDA Pro DRC check
const drcPassed = await eda.pcb_Drc.check(true, false, false);
const drcRaw = await eda.pcb_Drc.check(true, false, true);
const drcSummary = (drcRaw || []).map(g => ({{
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
const totalDrc = drcSummary.reduce((a, b) => a + (b.count || 0), 0);
return {{ drcPassed, totalDrc, drcSummary, vias: vias.length, tracks: routes.reduce((a,r)=>a+r[3].length-1, 0) }};
"""
    open("/data/linda/hardware/split-band-v1/hardware/base-optsub/route_optsub_v2.js", "w").write(js)
    print("WROTE route_optsub_v2.js cleanly!")
