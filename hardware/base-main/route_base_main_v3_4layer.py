#!/usr/bin/env python3
"""
Pathfinder Per-Edge Rip-Up-and-Reroute 4-Layer PCB Router for Dyad_V1_Base_Main v2
(31.0 x 20.0 mm, U-shaped -X motor notch + 4x M1.4 corner cutouts).
100% Single-Sided Top SMT: ALL 44 soldered parts on L1; Bottom L2 has ONLY flat 0.00mm bare-copper SWD/USB pads (J5, J6).

4-Layer Lead-Free HASL Stackup:
  L1  (TOP):     Short fanouts + local signals + ALL 44 soldered SMD components
  L15 (INNER_1): 100% SOLID UNBROKEN GND plane (X in [18..988], clear of +X BLE ceramic antenna keepout)
  L16 (INNER_2): Open horizontal-preferred signal/power expressway (zero SMD pads!)
  L2  (BOTTOM):  Open vertical-preferred signal/power expressway + flat 0.00mm bare-copper SWD/USB test pads (J5, J6)

Key algorithmic advantage:
  1. All 40 GND pads are independent 1-pad plane-drop tasks into solid L15 GND.
  2. Every multi-pad net (including 29-pad VDD_3V3, 10-pad VBAT, 7-pad 5V_IN) is decomposed into
     independent 2-pin Prim MST edges — ripping a colliding segment ONLY rips ONE tiny edge, never a whole power net!
  3. L16 (Horizontal) + L2 (Vertical) form an orthogonal 2-layer pad-free Manhattan highway underneath L1.
"""

import heapq
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

BASE = Path("/data/linda/hardware/split-band-v1/hardware/base-main")
LIVE = json.loads((BASE / "live_pads_v3.json").read_text(encoding="utf-8"))["value"]
PADS = [dict(p) for p in LIVE["pads"]]

GRID = 3.0  # 3 mil fine grid (407 x 263) -> 9 mil track pitch, 24 mil via pitch, 18 mil via-track!
BW, BH = 984.25, 826.77
NX = int(BW / GRID) + 1
NY = int(BH / GRID) + 1

M14_CORNERS = [(342.52, 39.37), (342.52, 787.40), (913.39, 39.37), (913.39, 787.40)]
M14_R = 57.09

VIA_DRILL = 8.0    # 0.20 mm (100% FREE JLCPCB 4-layer standard!)
VIA_DIA = 18.0     # 0.45 mm (5.0 mil annular ring -> passes strict JLCEDA Pro DRC!)
VIA_R = VIA_DIA / 2.0  # 9.0 mil
LAYER_IDS = [1, 2, 16]  # 0=L1(TOP), 1=L2(BOT-Vert), 2=L16(INNER_2-Horiz); L15=100% SOLID GND PLANE!


def pad_bbox(p):
    sh = p.get("shape") or ["RECT", 24, 24]
    w, h = float(sh[1]), float(sh[2])
    rot = float(p.get("rot") or 0) % 180.0
    if abs(rot - 90.0) < 10.0:
        w, h = h, w
    x, y = float(p["x"]), float(p["y"])
    return (x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)


def build_board_masks():
    xs = np.arange(NX) * GRID
    ys = np.arange(NY) * GRID
    XX, YY = np.meshgrid(xs, ys, indexing="ij")

    def inside(margin):
        m = (XX >= margin) & (XX <= BW - margin) & (YY >= margin) & (YY <= BH - margin)
        # CPL-01 v2.0-Frozen Plan 1B: NO U-notch! Left corners 100% uncut!
        for sx, sy in M14_CORNERS:
            m = m & (((XX - sx) ** 2 + (YY - sy) ** 2) > (M14_R + margin) ** 2)
        return m

    # Strict JLCEDA Pro BoardOutline clearance is 11.8 mil:
    # track_w<=6 (r=3): 16.0 - 3.0 = 13.0 mil > 11.8 mil
    # via_dia=18 (r=9): 23.0 - 9.0 = 14.0 mil > 11.8 mil
    track_ok = inside(16.0)
    via_ok = inside(23.0) & (XX <= 752.0) & (XX >= 23.0)
    return track_ok, via_ok


TRACK_OK, VIA_OK = build_board_masks()
PAD_BOXES = [pad_bbox(p) for p in PADS]
NET_NAMES = sorted({p["net"] for p in PADS if p["net"]})
NET_ID = {n: i + 1 for i, n in enumerate(NET_NAMES)}

task_tracks = defaultdict(list)
task_vias = defaultdict(list)
task_spec = {}  # tid -> ("GND", pad_idx) or ("EDGE", net, pad_a_idx, pad_b_idx)
task_net = {}   # tid -> net_name
task_parent_via = {}  # GND task -> (vx, vy) if sharing another GND task's via

HIST_TRK = np.zeros((3, NX, NY), dtype=np.float32)
HIST_VIA = np.zeros((NX, NY), dtype=np.float32)

# Prefer off-pad dogbone vias on small HASL pads, while allowing clean via drops on U1's giant 35.4x35.4 inner LGA pads
VIP_PENALTY = np.zeros((NX, NY), dtype=np.float32)
for idx, p in enumerate(PADS):
    x0, y0, x1, y1 = PAD_BOXES[idx]
    is_u1_inner = (334.0 < float(p["x"]) < 824.0 and 210.0 < float(p["y"]) < 620.0)
    pen = 1.5 if is_u1_inner else 8.0
    gx0 = max(0, int(math.floor((x0 - 3.0) / GRID)))
    gx1 = min(NX - 1, int(math.ceil((x1 + 3.0) / GRID)))
    gy0 = max(0, int(math.floor((y0 - 3.0) / GRID)))
    gy1 = min(NY - 1, int(math.ceil((y1 + 3.0) / GRID)))
    VIP_PENALTY[gx0:gx1 + 1, gy0:gy1 + 1] = np.maximum(VIP_PENALTY[gx0:gx1 + 1, gy0:gy1 + 1], pen)

# Pre-seeded locked TP4057 (U2) thermal heatsink: 3x 8/18mil GND thermal stitching vias straight into L15 solid GND plane
# + wide 8mil L1 copper thermal spreader directly bonded to U2.Pin 2 (666.2, 765.0), leaving CHG_PROG north escape open!
TP4057_THERMAL_VIAS = [(672.0, 765.0), (648.0, 765.0), (627.0, 720.0)]
TP4057_THERMAL_L1_SEGS = [
    (8.0, [[672.0, 765.0], [666.2, 765.0], [648.0, 765.0], [627.0, 756.0], [627.0, 720.0]]),
]

STATIC_CACHE = {}


def get_static_obstacles(nid, track_w=5.0, clr_pad=6.2, clr_via=6.6):
    key = (nid, track_w, clr_pad, clr_via)
    if key in STATIC_CACHE:
        return STATIC_CACHE[key]
    b_trk = np.zeros((3, NX, NY), dtype=bool)
    b_via = np.zeros((NX, NY), dtype=bool)
    b_trk[0] = ~TRACK_OK
    b_trk[1] = ~TRACK_OK
    b_trk[2] = ~TRACK_OK
    b_via[:] = ~VIA_OK

    # +X BLE 2.4GHz ceramic antenna keepout (X >= 765 mil copper-free on ALL 4 layers;
    # only allow OPT_INT on L1 to reach U1.42 at X=802.8, Y=220.6!)
    ant_x = int(765 / GRID)
    b_trk[1, ant_x:, :] = True
    b_trk[2, ant_x:, :] = True
    if nid != NET_ID.get("OPT_INT", -99):
        b_trk[0, ant_x:, :] = True

    hw = track_w / 2.0
    pad_inf_t = hw + clr_pad
    pad_inf_v = VIA_R + clr_via

    # Hard-protect pre-seeded TP4057 (U2) GND thermal vias & L1 10mil spreader from foreign nets
    if nid != NET_ID.get("GND", -99):
        r_vt = VIA_R + hw + clr_via
        r_vv = VIA_R + VIA_R + 6.6
        for vx, vy in TP4057_THERMAL_VIAS:
            for rad, is_via in ((r_vt, False), (r_vv, True)):
                gx0 = max(0, int(math.floor((vx - rad) / GRID)))
                gx1 = min(NX - 1, int(math.ceil((vx + rad) / GRID)))
                gy0 = max(0, int(math.floor((vy - rad) / GRID)))
                gy1 = min(NY - 1, int(math.ceil((vy + rad) / GRID)))
                xs = (np.arange(gx0, gx1 + 1) * GRID - vx)[:, None]
                ys = (np.arange(gy0, gy1 + 1) * GRID - vy)[None, :]
                m = (xs * xs + ys * ys) < (rad * rad)
                if is_via:
                    b_via[gx0:gx1 + 1, gy0:gy1 + 1] |= m
                else:
                    b_trk[:, gx0:gx1 + 1, gy0:gy1 + 1] |= m[None, :, :]
        for sw, pts in TP4057_THERMAL_L1_SEGS:
            r_t = sw / 2.0 + hw + 5.0
            r_v = sw / 2.0 + VIA_R + clr_via
            for k in range(1, len(pts)):
                x1, y1 = pts[k - 1]
                x2, y2 = pts[k]
                bx0, bx1 = min(x1, x2), max(x1, x2)
                by0, by1 = min(y1, y2), max(y1, y2)
                dx, dy = x2 - x1, y2 - y1
                l2 = dx * dx + dy * dy
                for rad, is_via in ((r_t, False), (r_v, True)):
                    gx0 = max(0, int(math.floor((bx0 - rad) / GRID)))
                    gx1 = min(NX - 1, int(math.ceil((bx1 + rad) / GRID)))
                    gy0 = max(0, int(math.floor((by0 - rad) / GRID)))
                    gy1 = min(NY - 1, int(math.ceil((by1 + rad) / GRID)))
                    px = (np.arange(gx0, gx1 + 1) * GRID)[:, None]
                    py = (np.arange(gy0, gy1 + 1) * GRID)[None, :]
                    tt = np.clip(((px - x1) * dx + (py - y1) * dy) / max(l2, 1e-6), 0.0, 1.0)
                    m = ((px - (x1 + tt * dx)) ** 2 + (py - (y1 + tt * dy)) ** 2) < (rad * rad)
                    if is_via:
                        b_via[gx0:gx1 + 1, gy0:gy1 + 1] |= m
                    else:
                        b_trk[0, gx0:gx1 + 1, gy0:gy1 + 1] |= m

    for idx, p in enumerate(PADS):
        pnid = NET_ID[p["net"]] if p["net"] else -1
        if pnid == nid:
            continue
        li = 0 if p["layer"] == 1 else 1
        x0, y0, x1, y1 = PAD_BOXES[idx]

        gx0 = max(0, int(math.floor((x0 - pad_inf_t) / GRID)))
        gx1 = min(NX - 1, int(math.ceil((x1 + pad_inf_t) / GRID)))
        gy0 = max(0, int(math.floor((y0 - pad_inf_t) / GRID)))
        gy1 = min(NY - 1, int(math.ceil((y1 + pad_inf_t) / GRID)))
        xs = np.arange(gx0, gx1 + 1) * GRID
        ys = np.arange(gy0, gy1 + 1) * GRID
        dx = np.maximum(0.0, np.maximum(x0 - xs, xs - x1))[:, None]
        dy = np.maximum(0.0, np.maximum(y0 - ys, ys - y1))[None, :]
        b_trk[li, gx0:gx1 + 1, gy0:gy1 + 1] |= (dx * dx + dy * dy) < (pad_inf_t * pad_inf_t)

        vx0 = max(0, int(math.floor((x0 - pad_inf_v) / GRID)))
        vx1 = min(NX - 1, int(math.ceil((x1 + pad_inf_v) / GRID)))
        vy0 = max(0, int(math.floor((y0 - pad_inf_v) / GRID)))
        vy1 = min(NY - 1, int(math.ceil((y1 + pad_inf_v) / GRID)))
        xs2 = np.arange(vx0, vx1 + 1) * GRID
        ys2 = np.arange(vy0, vy1 + 1) * GRID
        dx2 = np.maximum(0.0, np.maximum(x0 - xs2, xs2 - x1))[:, None]
        dy2 = np.maximum(0.0, np.maximum(y0 - ys2, ys2 - y1))[None, :]
        b_via[vx0:vx1 + 1, vy0:vy1 + 1] |= (dx2 * dx2 + dy2 * dy2) < (pad_inf_v * pad_inf_v)

    STATIC_CACHE[key] = (b_trk, b_via)
    return b_trk, b_via


def mask_same_via(b_via, vx, vy):
    rad = 22.0
    gx0 = max(0, int(math.floor((vx - rad) / GRID)))
    gx1 = min(NX - 1, int(math.ceil((vx + rad) / GRID)))
    gy0 = max(0, int(math.floor((vy - rad) / GRID)))
    gy1 = min(NY - 1, int(math.ceil((vy + rad) / GRID)))
    xs = (np.arange(gx0, gx1 + 1) * GRID - vx)[:, None]
    ys = (np.arange(gy0, gy1 + 1) * GRID - vy)[None, :]
    b_via[gx0:gx1 + 1, gy0:gy1 + 1] |= (xs * xs + ys * ys) < (rad * rad)
    vgx, vgy = int(round(vx / GRID)), int(round(vy / GRID))
    if 0 <= vgx < NX and 0 <= vgy < NY:
        b_via[vgx, vgy] = False


def build_dynamic_obstacles(nid, track_w=4.5, clr_trk=4.4, clr_via=5.8):
    s_trk, s_via = get_static_obstacles(nid, track_w)
    b_trk = s_trk.copy()
    b_via = s_via.copy()
    same_copper = np.zeros((3, NX, NY), dtype=bool)
    same_vias = []

    hw = track_w / 2.0
    r_vt = VIA_R + hw + clr_via
    r_vv = VIA_R + VIA_R + 6.2

    for tid, vlist in task_vias.items():
        if not vlist:
            continue
        onid = NET_ID[task_net[tid]]
        for v in vlist:
            vx, vy = v["x"], v["y"]
            if onid == nid:
                mask_same_via(b_via, vx, vy)
                same_vias.append((vx, vy))
                continue
            for rad, is_via in ((r_vt, False), (r_vv, True)):
                gx0 = max(0, int(math.floor((vx - rad) / GRID)))
                gx1 = min(NX - 1, int(math.ceil((vx + rad) / GRID)))
                gy0 = max(0, int(math.floor((vy - rad) / GRID)))
                gy1 = min(NY - 1, int(math.ceil((vy + rad) / GRID)))
                xs = (np.arange(gx0, gx1 + 1) * GRID - vx)[:, None]
                ys = (np.arange(gy0, gy1 + 1) * GRID - vy)[None, :]
                mask = (xs * xs + ys * ys) < (rad * rad)
                if is_via:
                    b_via[gx0:gx1 + 1, gy0:gy1 + 1] |= mask
                else:
                    b_trk[:, gx0:gx1 + 1, gy0:gy1 + 1] |= mask[None, :, :]

    for tid, tlist in task_tracks.items():
        if not tlist:
            continue
        onid = NET_ID[task_net[tid]]
        for t in tlist:
            li = t["li"]
            sw = t["width"]
            pts = t["points"]
            if onid == nid:
                for k in range(1, len(pts)):
                    x1, y1 = pts[k - 1]
                    x2, y2 = pts[k]
                    if (abs(x1 % GRID) < 0.05 and abs(y1 % GRID) < 0.05 and
                        abs(x2 % GRID) < 0.05 and abs(y2 % GRID) < 0.05 and
                        (abs(x1 - x2) < 0.05 or abs(y1 - y2) < 0.05)):
                        gx1, gy1 = int(round(x1 / GRID)), int(round(y1 / GRID))
                        gx2, gy2 = int(round(x2 / GRID)), int(round(y2 / GRID))
                        if gx1 == gx2:
                            for gy in range(min(gy1, gy2), max(gy1, gy2) + 1):
                                if 0 <= gx1 < NX and 0 <= gy < NY:
                                    same_copper[li, gx1, gy] = True
                        elif gy1 == gy2:
                            for gx in range(min(gx1, gx2), max(gx1, gx2) + 1):
                                if 0 <= gx < NX and 0 <= gy1 < NY:
                                    same_copper[li, gx, gy1] = True
                continue
            r_t = sw / 2.0 + hw + clr_trk
            r_v = sw / 2.0 + VIA_R + clr_via
            for k in range(1, len(pts)):
                x1, y1 = pts[k - 1]
                x2, y2 = pts[k]
                bx0, bx1 = min(x1, x2), max(x1, x2)
                by0, by1 = min(y1, y2), max(y1, y2)
                dx, dy = x2 - x1, y2 - y1
                seg_l2 = dx * dx + dy * dy
                for rad, is_via in ((r_t, False), (r_v, True)):
                    gx0 = max(0, int(math.floor((bx0 - rad) / GRID)))
                    gx1 = min(NX - 1, int(math.ceil((bx1 + rad) / GRID)))
                    gy0 = max(0, int(math.floor((by0 - rad) / GRID)))
                    gy1 = min(NY - 1, int(math.ceil((by1 + rad) / GRID)))
                    px = (np.arange(gx0, gx1 + 1) * GRID)[:, None]
                    py = (np.arange(gy0, gy1 + 1) * GRID)[None, :]
                    if seg_l2 < 1e-6:
                        d2 = (px - x1) ** 2 + (py - y1) ** 2
                    else:
                        tt = np.clip(((px - x1) * dx + (py - y1) * dy) / seg_l2, 0.0, 1.0)
                        d2 = (px - (x1 + tt * dx)) ** 2 + (py - (y1 + tt * dy)) ** 2
                    mask = d2 < (rad * rad)
                    if is_via:
                        b_via[gx0:gx1 + 1, gy0:gy1 + 1] |= mask
                    else:
                        b_trk[li, gx0:gx1 + 1, gy0:gy1 + 1] |= mask

    return s_trk, s_via, b_trk, b_via, same_copper, same_vias


def pad_entry_with_stubs(p, s_trk):
    li = 0 if p["layer"] == 1 else 1
    px, py = float(p["x"]), float(p["y"])
    gx, gy = int(round(px / GRID)), int(round(py / GRID))
    cells = set()
    stubs = {}

    def register(c, pts):
        if c not in stubs or len(pts) < len(stubs[c]):
            cells.add(c)
            stubs[c] = pts

    register((gx, gy, li), [[px, py], [gx * GRID, gy * GRID]])

    x0, y0, x1, y1 = pad_bbox(p)
    for cx in range(max(0, int(math.ceil(x0 / GRID))), min(NX, int(math.floor(x1 / GRID)) + 1)):
        for cy in range(max(0, int(math.ceil(y0 / GRID))), min(NY, int(math.floor(y1 / GRID)) + 1)):
            if not s_trk[li, cx, cy]:
                register((cx, cy, li), [[px, py], [cx * GRID, cy * GRID]])

    nid = NET_ID[p["net"]] if p["net"] else -1
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        ray_cells = []
        valid_ray = True
        escaped = False
        for step in range(1, 9):
            nx, ny = gx + dx * step, gy + dy * step
            if not (0 <= nx < NX and 0 <= ny < NY) or not TRACK_OK[nx, ny]:
                valid_ray = False
                break
            tx, ty = nx * GRID, ny * GRID
            for idx2, p2 in enumerate(PADS):
                if p2["layer"] != p["layer"]:
                    continue
                pn2 = NET_ID[p2["net"]] if p2["net"] else -1
                if pn2 == nid:
                    continue
                bx0, by0, bx1, by1 = PAD_BOXES[idx2]
                ddx = max(0.0, bx0 - tx, tx - bx1)
                ddy = max(0.0, by0 - ty, ty - by1)
                if math.hypot(ddx, ddy) < 7.6:
                    valid_ray = False
                    break
            if not valid_ray:
                break
            ray_cells.append((nx, ny, li))
            if not s_trk[li, nx, ny]:
                escaped = True
                break
        if valid_ray and escaped:
            for c in ray_cells:
                if dx != 0:
                    pts = [[px, py], [px, gy * GRID], [c[0] * GRID, gy * GRID]]
                else:
                    pts = [[px, py], [gx * GRID, py], [gx * GRID, c[1] * GRID]]
                register(c, pts)
    return cells, stubs


def astar(starts, targets, s_trk, s_via, b_trk, b_via, same_copper,
          allow_soft=False, soft_penalty=300.0, allowed_layers=(0, 1, 2), via_cost=6.0, target_penalty=None):
    t_list = list(targets)
    if not t_list:
        return None
    tx_min = min(t[0] for t in t_list)
    tx_max = max(t[0] for t in t_list)
    ty_min = min(t[1] for t in t_list)
    ty_max = max(t[1] for t in t_list)

    def h(gx, gy):
        dx = tx_min - gx if gx < tx_min else (gx - tx_max if gx > tx_max else 0)
        dy = ty_min - gy if gy < ty_min else (gy - ty_max if gy > ty_max else 0)
        return dx + dy

    open_cells = set(starts) | set(targets)
    pq = []
    dist = {}
    parent = {}
    for st in starts:
        dist[st] = 0.0
        heapq.heappush(pq, (h(st[0], st[1]), 0.0, st[0], st[1], st[2], -1))

    DIRS = ((1, 0, 0), (-1, 0, 1), (0, 1, 2), (0, -1, 3))
    exp = 0
    MAX_EXP = 260000
    best_goal = None
    best_goal_g = 1e18

    while pq:
        f, g, gx, gy, li, last_d = heapq.heappop(pq)
        if f >= best_goal_g:
            break
        cur = (gx, gy, li)
        if cur in targets:
            pen = target_penalty.get(cur, 0.0) if target_penalty else 0.0
            if g + pen < best_goal_g:
                best_goal_g = g + pen
                best_goal = cur
            if pen == 0.0:
                break
            continue
        if g > dist.get(cur, 1e18):
            continue
        exp += 1
        if exp > MAX_EXP:
            break

        for dx, dy, d_id in DIRS:
            nx, ny = gx + dx, gy + dy
            if not (0 <= nx < NX and 0 <= ny < NY):
                continue
            nxt = (nx, ny, li)
            if nxt not in open_cells:
                if s_trk[li, nx, ny]:
                    continue
                if b_trk[li, nx, ny] and not allow_soft:
                    continue
            # Orthogonal Manhattan bias: L1=short fanout(1.6), L2=Vertical(1.0/1.3), L16=Horizontal(1.0/1.3)
            if li == 0:
                base_step = 1.6
            elif li == 1:
                base_step = 1.0 if dy != 0 else 1.3
            else:
                base_step = 1.0 if dx != 0 else 1.3
            step = base_step + (0.2 if (last_d != -1 and last_d != d_id) else 0.0)
            if same_copper[li, nx, ny]:
                step = 0.2
            else:
                step += float(HIST_TRK[li, nx, ny])
                if b_trk[li, nx, ny] and nxt not in open_cells:
                    step += soft_penalty
            ng = g + step
            if ng < dist.get(nxt, 1e18):
                dist[nxt] = ng
                parent[nxt] = cur
                heapq.heappush(pq, (ng + h(nx, ny), ng, nx, ny, li, d_id))

        if len(allowed_layers) > 1 and not s_via[gx, gy]:
            if not b_via[gx, gy] or allow_soft:
                vc = via_cost + float(HIST_VIA[gx, gy]) + float(VIP_PENALTY[gx, gy]) + (soft_penalty * 2.0 if b_via[gx, gy] else 0.0)
                for nli in allowed_layers:
                    if nli == li:
                        continue
                    nxt = (gx, gy, nli)
                    if nxt not in open_cells:
                        if s_trk[nli, gx, gy]:
                            continue
                        if b_trk[nli, gx, gy] and not allow_soft:
                            continue
                    ng = g + vc + (soft_penalty if (b_trk[nli, gx, gy] and nxt not in open_cells) else 0.0)
                    if ng < dist.get(nxt, 1e18):
                        dist[nxt] = ng
                        parent[nxt] = cur
                        heapq.heappush(pq, (ng + h(gx, gy), ng, gx, gy, nli, -1))

    if best_goal is None:
        return None
    path = []
    cur = best_goal
    while cur in parent:
        path.append(cur)
        cur = parent[cur]
    path.append(cur)
    path.reverse()
    return path


def commit_path(tid, net, width, path, start_stub, end_stub, b_via_to_update=None):
    if not path:
        return
    runs = []
    cur_li = path[0][2]
    cur_pts = [list(pt) for pt in start_stub] if start_stub else [[path[0][0] * GRID, path[0][1] * GRID]]
    p0x, p0y = path[0][0] * GRID, path[0][1] * GRID
    if math.hypot(cur_pts[-1][0] - p0x, cur_pts[-1][1] - p0y) > 0.05:
        cur_pts.append([p0x, p0y])

    for i in range(1, len(path)):
        gx, gy, li = path[i]
        px, py = gx * GRID, gy * GRID
        if li != cur_li:
            vx, vy = path[i - 1][0] * GRID, path[i - 1][1] * GRID
            if math.hypot(cur_pts[-1][0] - vx, cur_pts[-1][1] - vy) > 0.05:
                cur_pts.append([vx, vy])
            runs.append((cur_li, cur_pts))
            if not any(abs(v["x"] - vx) < 0.1 and abs(v["y"] - vy) < 0.1 for v in task_vias[tid]):
                task_vias[tid].append({"net": net, "x": vx, "y": vy})
                if b_via_to_update is not None:
                    mask_same_via(b_via_to_update, vx, vy)
            cur_li = li
            cur_pts = [[vx, vy]]
        else:
            if math.hypot(cur_pts[-1][0] - px, cur_pts[-1][1] - py) > 0.05:
                cur_pts.append([px, py])

    if end_stub:
        for pt in reversed(end_stub):
            if math.hypot(cur_pts[-1][0] - pt[0], cur_pts[-1][1] - pt[1]) > 0.05:
                cur_pts.append([pt[0], pt[1]])
    runs.append((cur_li, cur_pts))

    for li, pts in runs:
        if len(pts) < 2:
            continue
        simp = [pts[0]]
        for p in pts[1:]:
            if math.hypot(p[0] - simp[-1][0], p[1] - simp[-1][1]) < 0.05:
                continue
            if len(simp) >= 2:
                a, b = simp[-2], simp[-1]
                if (abs(a[0] - b[0]) < 0.05 and abs(b[0] - p[0]) < 0.05) or (abs(a[1] - b[1]) < 0.05 and abs(b[1] - p[1]) < 0.05):
                    simp[-1] = p
                    continue
            simp.append(p)
        if len(simp) >= 2:
            task_tracks[tid].append({
                "net": net, "li": li, "layer": LAYER_IDS[li], "width": width,
                "points": [[round(x, 2), round(y, 2)] for x, y in simp]
            })


def bump_hist_via(gx, gy, val=8.0, rad=4):
    x0, x1 = max(0, gx - rad), min(NX - 1, gx + rad)
    y0, y1 = max(0, gy - rad), min(NY - 1, gy + rad)
    HIST_VIA[x0:x1 + 1, y0:y1 + 1] += val
    HIST_TRK[:, x0:x1 + 1, y0:y1 + 1] += val * 0.6


def bump_hist_trk(li, gx, gy, val=6.0, rad=3):
    x0, x1 = max(0, gx - rad), min(NX - 1, gx + rad)
    y0, y1 = max(0, gy - rad), min(NY - 1, gy + rad)
    HIST_TRK[li, x0:x1 + 1, y0:y1 + 1] += val


def find_all_blockers(path, nid, width, clr_trk=4.4, clr_via=5.8, extra_vias=()):
    blockers = set()
    hw = width / 2.0
    r_vv = VIA_R + VIA_R + 6.2
    path_vias = [(path[i - 1][0] * GRID, path[i - 1][1] * GRID) for i in range(1, len(path)) if path[i][2] != path[i - 1][2]]
    path_vias.extend(extra_vias)
    path_pts_by_li = defaultdict(list)
    for gx, gy, li in path:
        path_pts_by_li[li].append((gx * GRID, gy * GRID))

    for otid, vlist in task_vias.items():
        if not vlist or NET_ID[task_net[otid]] == nid:
            continue
        r_vt = VIA_R + hw + clr_via
        hit = False
        for v in vlist:
            vx, vy = v["x"], v["y"]
            for pvx, pvy in path_vias:
                if math.hypot(vx - pvx, vy - pvy) < r_vv:
                    hit = True
                    bump_hist_via(int(round(pvx / GRID)), int(round(pvy / GRID)), 8.0)
                    break
            if hit:
                break
            for li, pts in path_pts_by_li.items():
                for px, py in pts:
                    if math.hypot(vx - px, vy - py) < r_vt:
                        hit = True
                        bump_hist_trk(li, int(round(px / GRID)), int(round(py / GRID)), 6.0)
                        bump_hist_via(int(round(vx / GRID)), int(round(vy / GRID)), 6.0)
                        break
                if hit:
                    break
            if hit:
                break
        if hit:
            blockers.add(otid)

    for otid, tlist in task_tracks.items():
        if not tlist or NET_ID[task_net[otid]] == nid or otid in blockers:
            continue
        hit = False
        for t in tlist:
            li = t["li"]
            sw = t["width"]
            r_t = sw / 2.0 + hw + clr_trk
            r_v = sw / 2.0 + VIA_R + clr_via
            pts = t["points"]
            for k in range(1, len(pts)):
                x1, y1 = pts[k - 1]
                x2, y2 = pts[k]
                dx, dy = x2 - x1, y2 - y1
                l2 = dx * dx + dy * dy
                for pvx, pvy in path_vias:
                    if l2 < 1e-6:
                        d = math.hypot(pvx - x1, pvy - y1)
                    else:
                        tt = max(0.0, min(1.0, ((pvx - x1) * dx + (pvy - y1) * dy) / l2))
                        d = math.hypot(pvx - (x1 + tt * dx), pvy - (y1 + tt * dy))
                    if d < r_v:
                        hit = True
                        bump_hist_via(int(round(pvx / GRID)), int(round(pvy / GRID)), 8.0)
                        break
                if hit:
                    break
                if li in path_pts_by_li:
                    bx0, bx1 = min(x1, x2) - r_t, max(x1, x2) + r_t
                    by0, by1 = min(y1, y2) - r_t, max(y1, y2) + r_t
                    for px, py in path_pts_by_li[li]:
                        if px < bx0 or px > bx1 or py < by0 or py > by1:
                            continue
                        if l2 < 1e-6:
                            d = math.hypot(px - x1, py - y1)
                        else:
                            tt = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
                            d = math.hypot(px - (x1 + tt * dx), py - (y1 + tt * dy))
                        if d < r_t:
                            hit = True
                            bump_hist_trk(li, int(round(px / GRID)), int(round(py / GRID)), 6.0)
                            break
                if hit:
                    break
            if hit:
                break
        if hit:
            blockers.add(otid)
    return blockers


def clear_task(tid):
    owned_vias = [(v["x"], v["y"]) for v in task_vias[tid]]
    task_tracks[tid].clear()
    task_vias[tid].clear()
    task_parent_via.pop(tid, None)
    orphaned = []
    if owned_vias and task_net[tid] == "GND":
        for otid, pv in list(task_parent_via.items()):
            if any(abs(pv[0] - vx) < 0.1 and abs(pv[1] - vy) < 0.1 for vx, vy in owned_vias):
                orphaned.append(otid)
    return orphaned


def route_gnd_pad(tid, pad_idx, width=5.5, allow_soft=False):
    task_tracks[tid].clear()
    task_vias[tid].clear()
    task_parent_via.pop(tid, None)
    net = "GND"
    nid = NET_ID[net]
    p = PADS[pad_idx]
    li = 0 if p["layer"] == 1 else 1
    px, py = float(p["x"]), float(p["y"])

    s_trk, s_via, b_trk, b_via, same_c, same_vias = build_dynamic_obstacles(nid, width)
    st_cells, st_stubs = pad_entry_with_stubs(p, s_trk)

    targets = set()
    t_pen = {}
    existing_via_cells = set()

    for vx, vy in same_vias:
        if math.hypot(vx - px, vy - py) <= 90.0:
            c = (int(round(vx / GRID)), int(round(vy / GRID)), li)
            if 0 <= c[0] < NX and 0 <= c[1] < NY and not s_trk[li, c[0], c[1]]:
                targets.add(c)
                existing_via_cells.add(c)
                t_pen[c] = 0.0

    pgx, pgy = int(round(px / GRID)), int(round(py / GRID))
    new_cands = []
    for rad in range(0, 65):
        for dx in range(-rad, rad + 1):
            for dy in ((-rad, rad) if abs(dx) < rad else range(-rad, rad + 1)):
                gx, gy = pgx + dx, pgy + dy
                if 0 <= gx < NX and 0 <= gy < NY and not s_via[gx, gy] and (not b_via[gx, gy] or allow_soft) and not s_trk[li, gx, gy]:
                    vx, vy = gx * GRID, gy * GRID
                    if all(math.hypot(vx - mvx, vy - mvy) >= 22.0 for mvx, mvy in same_vias):
                        score = math.hypot(vx - px, vy - py) + float(HIST_VIA[gx, gy]) * 4.0 + float(VIP_PENALTY[gx, gy]) + (120.0 if b_via[gx, gy] else 0.0)
                        new_cands.append((score, gx, gy))
        if len(new_cands) >= 28:
            break
    new_cands.sort()
    new_via_set = {(gx, gy, li) for _, gx, gy in new_cands[:32]}
    for c in new_via_set:
        if c not in existing_via_cells:
            targets.add(c)
            t_pen[c] = 4.0 + float(HIST_VIA[c[0], c[1]]) + float(VIP_PENALTY[c[0], c[1]])

    path = astar(st_cells, targets, s_trk, s_via, b_trk, b_via, same_c,
                 allow_soft=False, allowed_layers=(0, 1, 2), via_cost=10.0, target_penalty=t_pen)
    if not path and allow_soft:
        path = astar(st_cells, targets, s_trk, s_via, b_trk, b_via, same_c,
                     allow_soft=True, allowed_layers=(0, 1, 2), via_cost=10.0, target_penalty=t_pen)
    if not path:
        return 1, set()

    start_cell = path[0]
    end_cell = path[-1]
    ex, ey = end_cell[0] * GRID, end_cell[1] * GRID
    is_new_via = end_cell in new_via_set and end_cell not in existing_via_cells
    blockers = set()
    if allow_soft:
        blockers |= find_all_blockers(path, nid, width, extra_vias=([(ex, ey)] if is_new_via else []))

    commit_path(tid, net, width, path, st_stubs[start_cell], None, b_via_to_update=b_via)
    if is_new_via:
        if not any(abs(v["x"] - ex) < 0.1 and abs(v["y"] - ey) < 0.1 for v in task_vias[tid]):
            task_vias[tid].append({"net": net, "x": ex, "y": ey})
    else:
        task_parent_via[tid] = (ex, ey)
    return 0, blockers


def route_edge(tid, net, pad_a_idx, pad_b_idx, width=5.0, allow_soft=False):
    task_tracks[tid].clear()
    task_vias[tid].clear()
    nid = NET_ID[net]
    pa, pb = PADS[pad_a_idx], PADS[pad_b_idx]
    s_trk, s_via, b_trk, b_via, same_c, _ = build_dynamic_obstacles(nid, width)
    st_cells, st_stubs = pad_entry_with_stubs(pa, s_trk)
    tg_cells, tg_stubs = pad_entry_with_stubs(pb, s_trk)

    path = astar(st_cells, tg_cells, s_trk, s_via, b_trk, b_via, same_c,
                 allow_soft=False, allowed_layers=(0, 1, 2), via_cost=6.0)
    if not path and allow_soft:
        path = astar(st_cells, tg_cells, s_trk, s_via, b_trk, b_via, same_c,
                     allow_soft=True, allowed_layers=(0, 1, 2), via_cost=6.0)
    if not path:
        return 1, set()

    blockers = find_all_blockers(path, nid, width) if allow_soft else set()
    commit_path(tid, net, width, path, st_stubs[path[0]], tg_stubs[path[-1]], b_via_to_update=b_via)
    return 0, blockers


def net_width(n):
    if n in ("VBAT", "MOTOR_LOW"):
        return 6.0
    if n in ("5V_IN", "GND", "VDD_3V3"):
        return 5.5
    return 4.5


def route_task(tid, allow_soft=False):
    spec = task_spec[tid]
    if spec[0] == "GND":
        return route_gnd_pad(tid, spec[1], width=net_width("GND"), allow_soft=allow_soft)
    _, net, a, b = spec
    return route_edge(tid, net, a, b, width=net_width(net), allow_soft=allow_soft)


def build_mst_edges(pad_indices):
    if len(pad_indices) < 2:
        return []
    in_tree = {pad_indices[0]}
    rem = set(pad_indices[1:])
    edges = []
    while rem:
        best = min(
            ((math.hypot(PADS[u]["x"] - PADS[v]["x"], PADS[u]["y"] - PADS[v]["y"]), u, v)
             for u in in_tree for v in rem),
            key=lambda x: x[0]
        )
        _, u, v = best
        edges.append((u, v, best[0]))
        in_tree.add(v)
        rem.remove(v)
    return edges


def pt_seg_dist(px, py, x1, y1, x2, y2):
    vx, vy = x2 - x1, y2 - y1
    l2 = vx * vx + vy * vy
    if l2 < 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * vx + (py - y1) * vy) / l2))
    return math.hypot(px - (x1 + t * vx), py - (y1 + t * vy))


def seg_seg_dist(ax, ay, bx, by, cx, cy, dx, dy):
    def ccw(p1x, p1y, p2x, p2y, p3x, p3y):
        return (p3y - p1y) * (p2x - p1x) - (p2y - p1y) * (p3x - p1x)
    d1 = ccw(ax, ay, bx, by, cx, cy)
    d2 = ccw(ax, ay, bx, by, dx, dy)
    d3 = ccw(cx, cy, dx, dy, ax, ay)
    d4 = ccw(cx, cy, dx, dy, bx, by)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
        return 0.0
    return min(
        pt_seg_dist(ax, ay, cx, cy, dx, dy),
        pt_seg_dist(bx, by, cx, cy, dx, dy),
        pt_seg_dist(cx, cy, ax, ay, bx, by),
        pt_seg_dist(dx, dy, ax, ay, bx, by),
    )


def verify_all():
    net_tracks = defaultdict(list)
    net_vias = defaultdict(list)
    # Deduplicate identical same-net vias (multiple MST edges of VDD_3V3 may share a grid via)
    seen_vias = defaultdict(set)
    for tid, tlist in task_tracks.items():
        net_tracks[task_net[tid]].extend(tlist)
    for tid, vlist in task_vias.items():
        n = task_net[tid]
        for v in vlist:
            key = (round(v["x"], 1), round(v["y"], 1))
            if key not in seen_vias[n]:
                seen_vias[n].add(key)
                net_vias[n].append(v)

    segs = []
    for n, tlist in net_tracks.items():
        for t in tlist:
            pts = t["points"]
            for k in range(1, len(pts)):
                segs.append((n, t["layer"], t["width"], pts[k - 1][0], pts[k - 1][1], pts[k][0], pts[k][1]))
    vias = [(n, v["x"], v["y"]) for n, vlist in net_vias.items() for v in vlist]
    viols = []
    for i in range(len(vias)):
        n1, x1, y1 = vias[i]
        for j in range(i + 1, len(vias)):
            n2, x2, y2 = vias[j]
            d_cc = math.hypot(x1 - x2, y1 - y2)
            if n1 == n2 and d_cc < 20.5:
                viols.append(f"same-via-hole {n1} ({x1},{y1}) vs ({x2},{y2}): cc={d_cc:.2f} mil")
            elif n1 != n2 and (d_cc - VIA_DIA) < 6.0:
                viols.append(f"foreign-via {n1} vs {n2}: gap={d_cc - VIA_DIA:.2f} mil")
    for i in range(len(segs)):
        n1, l1, w1, ax, ay, bx, by = segs[i]
        for j in range(i + 1, len(segs)):
            n2, l2, w2, cx, cy, dx, dy = segs[j]
            if l1 != l2 or n1 == n2:
                continue
            if max(ax, bx) + (w1 + w2) / 2 + 5 < min(cx, dx) or max(cx, dx) + (w1 + w2) / 2 + 5 < min(ax, bx):
                continue
            if max(ay, by) + (w1 + w2) / 2 + 5 < min(cy, dy) or max(cy, dy) + (w1 + w2) / 2 + 5 < min(ay, by):
                continue
            d = seg_seg_dist(ax, ay, bx, by, cx, cy, dx, dy) - (w1 + w2) / 2.0
            if d < 4.0:
                viols.append(f"trk-trk L{l1} {n1} vs {n2}: gap={d:.2f} mil")

    disconn = []
    for net in NET_NAMES:
        npads = [p for p in PADS if p["net"] == net]
        if len(npads) < 2:
            continue
        nsegs = [(t["layer"], pts[k - 1][0], pts[k - 1][1], pts[k][0], pts[k][1])
                 for t in net_tracks[net] for pts in [t["points"]] for k in range(1, len(pts))]
        nvias = net_vias[net]
        P, S, V = len(npads), len(nsegs), len(nvias)
        N_tot = P + S + V + (1 if net == "GND" else 0)
        uf = list(range(N_tot))
        def find(x):
            while uf[x] != x:
                uf[x] = uf[uf[x]]
                x = uf[x]
            return x
        def union(a, b):
            ra, rb = find(a), find(b)
            if ra != rb:
                uf[ra] = rb

        for pi, p in enumerate(npads):
            x0, y0, x1, y1 = pad_bbox(p)
            pl = p["layer"]
            for si, (sl, ax, ay, bx, by) in enumerate(nsegs):
                if sl != pl:
                    continue
                if ((x0 - 1 <= ax <= x1 + 1 and y0 - 1 <= ay <= y1 + 1) or
                    (x0 - 1 <= bx <= x1 + 1 and y0 - 1 <= by <= y1 + 1)):
                    union(pi, P + si)
        for i in range(S):
            l1, ax, ay, bx, by = nsegs[i]
            for j in range(i + 1, S):
                l2, cx, cy, dx, dy = nsegs[j]
                if l1 == l2 and seg_seg_dist(ax, ay, bx, by, cx, cy, dx, dy) <= 1.0:
                    union(P + i, P + j)
        for vi, v in enumerate(nvias):
            vx, vy = v["x"], v["y"]
            if net == "GND" and 20 <= vx <= 758 and 20 <= vy <= 806:
                union(P + S + vi, P + S + V)
            for si, (sl, ax, ay, bx, by) in enumerate(nsegs):
                if pt_seg_dist(vx, vy, ax, ay, bx, by) <= 4.0:
                    union(P + S + vi, P + si)
            for pi, p in enumerate(npads):
                x0, y0, x1, y1 = pad_bbox(p)
                if x0 - 4 <= vx <= x1 + 4 and y0 - 4 <= vy <= y1 + 4:
                    union(P + S + vi, pi)
        roots = {find(pi) for pi in range(P)}
        if len(roots) > 1:
            disconn.append((net, len(roots)))

    vip_count = 0
    for n, vx, vy in vias:
        for idx, p in enumerate(PADS):
            x0, y0, x1, y1 = PAD_BOXES[idx]
            if x0 <= vx <= x1 and y0 <= vy <= y1:
                vip_count += 1
                break
    return viols, disconn, vip_count, net_tracks, net_vias


def main():
    print("=== Pathfinder Per-Edge 4-Layer Router (L1=Top, L15=Solid GND, L16=Horiz, L2=Vert) ===")
    # Seed locked TP4057 (U2) 4-via GND thermal heatsink before routing
    task_net["TP4057_THERMAL"] = "GND"
    for vx, vy in TP4057_THERMAL_VIAS:
        task_vias["TP4057_THERMAL"].append({"net": "GND", "x": vx, "y": vy})
    for sw, pts in TP4057_THERMAL_L1_SEGS:
        task_tracks["TP4057_THERMAL"].append({"net": "GND", "li": 0, "layer": 1, "width": sw, "points": pts})

    edge_tasks = []
    priority_first = {"XTAL_32K_1", "XTAL_32K_2", "OPT_INT", "I2C0_SCL", "I2C0_SDA", "IMU_INT1", "VBAT_ADC"}

    for net in NET_NAMES:
        if net == "GND":
            continue
        p_idxs = [i for i, p in enumerate(PADS) if p["net"] == net]
        edges = build_mst_edges(p_idxs)
        for k, (u, v, dist) in enumerate(edges):
            tid = f"{net}@{k}"
            task_spec[tid] = ("EDGE", net, u, v)
            task_net[tid] = net
            prio = 0 if net in priority_first else (2 if net in ("VDD_3V3", "VBAT", "5V_IN", "MOTOR_LOW") else 1)
            edge_tasks.append((prio, dist, tid))
    edge_tasks.sort()

    gnd_tasks = []
    for idx, p in enumerate(PADS):
        if p["net"] == "GND":
            # Skip U2.Pin 2 (666.2, 765.0) — already bonded to 4x thermal stitching vias in TP4057_THERMAL!
            if abs(float(p["x"]) - 666.2) < 1.5 and abs(float(p["y"]) - 765.0) < 1.5 and p["layer"] == 1:
                continue
            tid = f"GND#{idx}"
            task_spec[tid] = ("GND", idx)
            task_net[tid] = "GND"
            gnd_tasks.append(tid)

    all_tasks = [t[2] for t in edge_tasks] + gnd_tasks
    unrouted = []
    for tid in all_tasks:
        f, _ = route_task(tid, allow_soft=False)
        if f > 0:
            unrouted.append(tid)
    print(f"  [Init Pass] unrouted tasks ({len(unrouted)}/{len(all_tasks)}): {unrouted}")

    for it in range(1, 200):
        if not unrouted:
            break
        target = unrouted.pop(0)
        f, _ = route_task(target, allow_soft=False)
        if f == 0:
            print(f"  [Iter {it:3d}] CLEANLY routed {target}! remaining={len(unrouted)}")
            continue
        f_soft, blockers = route_task(target, allow_soft=True)
        blockers.discard(target)
        blockers.discard("TP4057_THERMAL")
        if f_soft > 0 or not blockers:
            print(f"  [Iter {it:3d}] {target} blocked even soft (f_soft={f_soft}, blockers={blockers})")
            unrouted.append(target)
            continue
        to_repair = set(blockers)
        for b in list(blockers):
            orphaned = clear_task(b)
            for o in orphaned:
                clear_task(o)
                to_repair.add(o)
        f2, _ = route_task(target, allow_soft=False)
        if f2 > 0:
            unrouted.append(target)
        for b in sorted(to_repair):
            if b not in unrouted:
                fb, _ = route_task(b, allow_soft=False)
                if fb > 0:
                    unrouted.append(b)
        print(f"  [Iter {it:3d}] Ripped {len(to_repair)} -> {target} (f={f2}) | remaining={len(unrouted)}: {unrouted[:8]}")

    viols, disconn, vip_count, net_tracks, net_vias = verify_all()
    all_tracks = []
    all_vias = []
    for n in NET_NAMES:
        for t in net_tracks[n]:
            all_tracks.append({"net": t["net"], "layer": t["layer"], "width": t["width"], "points": t["points"]})
        all_vias.extend(net_vias[n])

    out = {
        "stackup": {
            "L1": "TOP_SIG_ALL_44_SMD",
            "L15": "INNER1_SOLID_GND_PLANE",
            "L16": "INNER2_HORIZ_PWR_AND_SIG",
            "L2": "BOT_VERT_SIG_PLUS_FLAT_SWD_PADS",
        },
        "plane_bounds_mil": {"x0": 18, "y0": 18, "x1": 762, "y1": 808},
        "unrouted_tasks": unrouted,
        "disconnected_nets": disconn,
        "geo_violations": viols[:20],
        "via_in_pad_count": vip_count,
        "track_chains": len(all_tracks),
        "vias": len(all_vias),
        "gnd_vias": len(net_vias["GND"]),
        "tracks": all_tracks,
        "via_list": all_vias,
    }
    out_path = BASE / "routes_base_main_v3.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\n=== Complete: chains={len(all_tracks)}, vias={len(all_vias)} (GND={len(net_vias['GND'])}, via-in-pad={vip_count}), unrouted={unrouted}, disconn={disconn}, geo_viols={len(viols)} ===")
    if viols:
        print("  Geo viols:", viols[:10])
    if disconn:
        print("  Disconnected:", disconn)
    if unrouted or disconn or viols:
        sys.exit(1)


if __name__ == "__main__":
    main()
