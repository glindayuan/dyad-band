#!/usr/bin/env python3
"""
Dyad Band v2.2 Mechanical CAD Generator (CPL-01-v2.2-Arch1-WHOOP):
  - Architecture 1 (ECR-002 5-Department Frozen Contract):
    1. Four PCB DXFs 100% BYTE-LEVEL SHA256 ZERO-CHANGE (never overwritten on normal run!).
    2. Base v2.2-WHOOP (42.4 x 26.0 x 8.70 mm, -0.70 mm thinner):
       * 100% closed smooth pure-flat WHOOP top deck (no top contacts, no dovetail);
         E73 roof solid PA12 >= 0.82 mm (>= 0.80 mm gate), metal-free X >= +14.30 mm;
       * Upper shoulder 90-deg flat rail groove Z=6.50..7.80 mm, depth 1.00 mm (|Y|=12.00..13.00),
         >= 1.91 mm solid backing wall, 0.90 mm top lip, 3 symmetric <=30-deg dimples/side at X=-5.5, 0.0, +5.5;
       * Bottom A-4.0 skin-side charging (shifted west -1.00 mm per hw-bot P0-2):
         P1(+3.80,+5.20)=GND, P2(+7.80,+5.20)=5V_IN, P3(+11.80,+5.20)=GND (4.00 mm pitch, D1.85 bore + 0.15 mm micro-recess);
       * Bottom decoupled N52 dipole M1(+8.50,+9.10)=N_down, M2(+8.50,+1.50)=S_down (0.45 mm bottom skin, 4.01 N);
       * Relocated 0827/0820 motor circular well at (+9.75,-4.80), D8.20 mm;
       * Top 4x 5x3x1.0 mm N52 sunk to Z=7.10..8.10 mm (0.60 mm roof skin, 180-deg checkerboard polarity);
       * Monolithically fused EM7028 optical baffle in EVT_base_bottom_shell (single watertight shell, comp=1);
       * M1.4 x 5 mm flat countersink D2.80x1.00 mm + upper blind tap D1.24 mm to Z=6.30 mm (clears Z=6.50 groove).
    3. Screen v2.2 (Arch1 Plan I Ultra-Shallow Shoulder Lip + Zero-Change Screen v2 Internals):
       * H_drop = 2.81 mm (-61% vs old 7.18 mm bridge!), lip bottom Z = 5.97 mm (+0.82 mm above LED1 Z=5.15 mm);
       * Docked total height = 18.18 mm (8.70 + 0.08 + 9.40 mm);
       * 4x D2.0x3.0 mm press-fit ball plungers (D1.96 bore + 0.20x45deg outer chamfer, >=0.80 mm lower/upper walls)
         at X=0.00 & X=+5.50 on both +/-Y (100% clear of -Y BLE keepout X in [-22.8,-4.4], +4.40 mm X / >=5.67 mm 3D);
       * 2x 3.0x2.0x1.0 mm Hall trigger magnet pockets (3.15x2.15 mm) at (0,+/-8.50), Z'=0.40..1.50 mm, both N-down;
       * 4x 5x3x1.5 mm N52 checkerboard magnets + all Screen v2 internals 100% unchanged!
    4. Two New ME-HC-1 Compliant Accessories:
       * EVT_screen_flat_back_cover (42.0 x 24.0 x 2.75 mm): instant snap-on flush back cover;
       * EVT_screen_desk_stand_45deg (42.0 x 46.0 x 35.5 mm): minimalist 45-deg desktop clock & AI voice stand;
       * Both strictly put 2 diagonal magnets ONLY at (-10.5,-8.5) & (+10.5,+8.5), keeping (-10.5,+8.5) & (+10.5,-8.5)
         100% pure solid plastic so TMAG5273A1 |dBz| <= 0.60 mT never false-triggers watch mode!
    5. ChargeDock v2.2 (EVT_charging_dock_dual_v22, 94.0 x 52.8 x 16.0 mm, 50-58 cm3 < 70 cm3):
       * ChargeDock v2 PCB (80x26x1.6 mm) & 6x YTC1P pogo pins 100% ZERO CHANGE;
       * Left Bay rebuilt for Base v2.2 FACE-UP rotated -90 deg (alone OR docked with 1.85" Screen!),
         M1'/M2' 0.45 mm top skin, ME-HC-2 D8.0x0.50 mm optical lens recess, ME-HC-4 LED1 visibility;
       * Right Bay updated for Screen v2.2 2.81 mm shallow lip, >= 3.4 mm clearance to docked watch in Left Bay!
"""

import argparse
import json
import math
from pathlib import Path

import cadquery as cq

ROOT = Path(__file__).resolve().parent.parent
PARAMS = json.loads((ROOT / "params.json").read_text(encoding="utf-8"))

OUT_STL = ROOT / "exports" / "stl"
OUT_STEP = ROOT / "exports" / "step"
OUT_DXF = ROOT / "exports" / "dxf"
for d in (OUT_STL, OUT_STEP, OUT_DXF):
    d.mkdir(parents=True, exist_ok=True)


def make_box(x0, x1, y0, y1, z0, z1):
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    return (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .center(cx, cy)
        .rect(x1 - x0, y1 - y0)
        .extrude(z1 - z0)
    )


def make_rounded_prism(lx, ly, z0, z1, r=2.0, cx=0.0, cy=0.0):
    return (
        cq.Workplane("XY")
        .workplane(offset=z0)
        .center(cx, cy)
        .rect(lx, ly)
        .extrude(z1 - z0)
        .edges("|Z")
        .fillet(r)
    )


def make_pill_x_extrude(cx, y0, y1, zc, len_x, h_z):
    """Build a rounded pill prism along Y with profile in XZ centered at (cx, zc)."""
    r = min(h_z / 2.0 - 0.01, len_x / 2.0 - 0.01)
    return (
        cq.Workplane("XZ")
        .workplane(offset=-y0)
        .center(cx, zc)
        .rect(len_x, h_z)
        .extrude(-(y1 - y0))
        .edges("|Y")
        .fillet(r)
    )


def make_pill_y_extrude(x0, x1, cy, zc, wid_y, h_z):
    """Build a rounded pill prism along X with profile in YZ centered at (cy, zc)."""
    r = min(h_z / 2.0 - 0.01, wid_y / 2.0 - 0.01)
    return (
        cq.Workplane("YZ")
        .workplane(offset=x0)
        .center(cy, zc)
        .rect(wid_y, h_z)
        .extrude(x1 - x0)
        .edges("|X")
        .fillet(r)
    )


# =============================================================================
# BASE v2.2-WHOOP GEOMETRY (8.70 mm PURE-FLAT TOP + UPPER SHOULDER RAIL + A-4.0)
# =============================================================================

def make_shoulder_rail_and_dimple_cutters(p_base):
    """
    Build symmetric 90-deg flat upper shoulder groove cutters at Z=6.50..7.80 mm (depth 1.00 mm,
    subtle 0.10 mm outer mouth bevels) AND 3 symmetric <=30-deg conical ball-plunger detent dimples
    per side at X = -5.50, 0.00, +5.50 mm (Z = 7.75 mm, zero top-deck breakout!).
    """
    bw = p_base["body_wid_y"] / 2.0
    bl = p_base["body_len_x"]
    sr = p_base["shoulder_rail"]
    z0, z1 = sr["z_min"], sr["z_max"]
    dy = sr["depth_y"]
    mc = sr.get("mouth_chamfer", 0.10)

    dimp = p_base["detent_dimples"]
    r_m = dimp["mouth_dia"] / 2.0
    r_b = dimp["bottom_dia"] / 2.0
    d_y = dimp["depth_y"]
    slope_dr_dy = (r_m - r_b) / d_y
    ext_out = 0.06
    xs_pos_y = dimp.get("xs_pos_y", dimp["xs"])
    xs_neg_y = dimp.get("xs_neg_y", dimp["xs"])

    cutters = []
    for sign in (+1.0, -1.0):
        y_out = sign * (bw + 0.6)
        y_mouth = sign * bw
        y_bev = sign * (bw - mc)
        y_root = sign * (bw - dy)
        pts = [
            (y_out, z0 - mc),
            (y_mouth, z0 - mc),
            (y_bev, z0),
            (y_root, z0),
            (y_root, z1),
            (y_bev, z1),
            (y_mouth, z1 + mc),
            (y_out, z1 + mc),
        ]
        groove = (
            cq.Workplane("YZ")
            .workplane(offset=-(bl / 2.0 + 0.6))
            .polyline(pts)
            .close()
            .extrude(bl + 1.2)
        )
        cutters.append(groove)

        dir_inward = cq.Vector(0, -sign, 0)
        side_xs = xs_pos_y if sign > 0 else xs_neg_y
        for dx in side_xs:
            base_pt = cq.Vector(dx, sign * (bw + ext_out), dimp["z"])
            cone_solid = cq.Solid.makeCone(
                r_m + ext_out * slope_dr_dy,
                r_b,
                d_y + ext_out,
                base_pt,
                dir_inward,
            )
            cutters.append(cq.Workplane("XY").newObject([cone_solid]))

    res = cutters[0]
    for c in cutters[1:]:
        res = res.union(c)
    return res


def make_waist_and_top_bevel_cutters(p_base):
    """
    Skin-contour lower waist chamfer along +/-Y long edges (Z=0..2.10 mm, 30 deg from vertical)
    plus subtle 0.20 mm WHOOP top micro-bevel along +/-Y and +/-X edges.
    """
    bw = p_base["body_wid_y"] / 2.0
    bh = p_base["body_h_z"]
    bl = p_base["body_len_x"]
    wc = p_base["waist_chamfer"]
    zh = wc["z_height"]
    tuck = wc["tuck_y"]
    tc = wc["top_edge_chamfer"]

    cutters = []
    for sign in (+1.0, -1.0):
        pts_low = [
            (sign * (bw + 1.0), -0.5),
            (sign * (bw + 1.0), zh),
            (sign * bw, zh),
            (sign * (bw - tuck), 0.0),
            (sign * (bw - tuck), -0.5),
        ]
        c_low = (
            cq.Workplane("YZ")
            .workplane(offset=-(bl / 2.0 + 1.0))
            .polyline(pts_low)
            .close()
            .extrude(bl + 2.0)
        )
        cutters.append(c_low)

        if tc > 0.0:
            pts_top_y = [
                (sign * (bw + 1.0), bh + 0.5),
                (sign * (bw - tc), bh + 0.5),
                (sign * (bw - tc), bh),
                (sign * bw, bh - tc),
                (sign * (bw + 1.0), bh - tc),
            ]
            c_top_y = (
                cq.Workplane("YZ")
                .workplane(offset=-(bl / 2.0 + 1.0))
                .polyline(pts_top_y)
                .close()
                .extrude(bl + 2.0)
            )
            cutters.append(c_top_y)

            pts_top_x = [
                (sign * (bl / 2.0 + 1.0), bh + 0.5),
                (sign * (bl / 2.0 - tc), bh + 0.5),
                (sign * (bl / 2.0 - tc), bh),
                (sign * (bl / 2.0), bh - tc),
                (sign * (bl / 2.0 + 1.0), bh - tc),
            ]
            c_top_x = (
                cq.Workplane("XZ")
                .workplane(offset=-(bw + 1.0))
                .polyline(pts_top_x)
                .close()
                .extrude(2.0 * bw + 2.0)
            )
            cutters.append(c_top_x)

    res = cutters[0]
    for c in cutters[1:]:
        res = res.union(c)
    return res


def build_base_outer_envelope(p_base):
    """Complete outer solid of Base v2.2-WHOOP enclosure (8.70 mm pure-flat top + upper shoulder rail)."""
    bl = p_base["body_len_x"]
    bw = p_base["body_wid_y"]
    bh = p_base["body_h_z"]
    cr = p_base["corner_r"]
    l_len = p_base["lower_box_len_x"]
    l_zmax = p_base["lower_box_z_max"]

    upper = make_rounded_prism(bl, bw, l_zmax, bh, r=cr)
    lower = make_rounded_prism(l_len, bw, 0.0, l_zmax + 0.3, r=cr)
    body = upper.union(lower)

    body = body.cut(make_waist_and_top_bevel_cutters(p_base))

    # v2.2.1 P1 ergonomic +/-X lower skin-contact edge fillet (R2.00 mm along X = +/-l_len/2, Z=0)
    rx_bot = p_base.get("bottom_x_edge_fillet_r", 0.0)
    if rx_bot > 0.0:
        for sx in (-1.0, +1.0):
            x_end = sx * (l_len / 2.0)
            x_c = sx * (l_len / 2.0 - rx_bot)
            # Corner block to remove minus quarter-cylinder of radius rx_bot centered at (x_c, rx_bot)
            x0, x1 = (x_c, x_end + 0.5) if sx > 0 else (x_end - 0.5, x_c)
            corner_blk = make_box(x0, x1, -(bw / 2.0 + 1.0), bw / 2.0 + 1.0, -0.5, rx_bot)
            keep_cyl = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(
                    rx_bot,
                    bw + 3.0,
                    cq.Vector(x_c, -(bw / 2.0 + 1.5), rx_bot),
                    cq.Vector(0, 1, 0),
                )
            ])
            body = body.cut(corner_blk.cut(keep_cyl))

    # Monolithic 22 mm WHOOP 4.0 strap lug cheeks
    lug = p_base["whoop_lug"]
    for sx in (-1.0, +1.0):
        for sy in (-1.0, +1.0):
            x_in = sx * (l_len / 2.0 - 1.5)
            x_out = sx * lug["cheek_outer_x"]
            x0, x1 = min(x_in, x_out), max(x_in, x_out)
            y_in = sy * lug["cheek_y_inner"]
            y_out = sy * lug["cheek_y_outer"]
            y0, y1 = min(y_in, y_out), max(y_in, y_out)
            cheek = make_box(x0, x1, y0, y1, lug["cheek_z_min"], lug["cheek_z_max"])
            body = body.union(cheek)

    for sx in (-1.0, +1.0):
        x_tip = sx * lug["cheek_outer_x"]
        for z_edge, z_dir in ((lug["cheek_z_min"], +1.0), (lug["cheek_z_max"], -1.0)):
            pts = [
                (x_tip + sx * 0.5, z_edge - z_dir * 0.5),
                (x_tip + sx * 0.5, z_edge + z_dir * 0.65),
                (x_tip, z_edge + z_dir * 0.65),
                (x_tip - sx * 0.65, z_edge),
                (x_tip - sx * 0.65, z_edge - z_dir * 0.5),
            ]
            c_lug = (
                cq.Workplane("XZ")
                .workplane(offset=-(bw / 2.0 + 1.0))
                .polyline(pts)
                .close()
                .extrude(bw + 2.0)
            )
            body = body.cut(c_lug)

    body = body.cut(make_shoulder_rail_and_dimple_cutters(p_base))

    # v2.2.1 P0-2 fix: 4x blind spring-bar sockets (D0.98 x 1.00 mm on inner cheek walls; outer walls 100% sealed!)
    sock_r = lug["blind_socket_dia"] / 2.0
    sock_d = lug["blind_socket_depth_y"]
    y_in_ch = lug["cheek_y_inner"]
    for sx in (-1.0, +1.0):
        for sy in (-1.0, +1.0):
            pin_socket = cq.Solid.makeCylinder(
                sock_r,
                sock_d + 0.08,
                cq.Vector(sx * lug["pin_x"], sy * (y_in_ch - 0.08), lug["pin_z"]),
                cq.Vector(0, sy, 0),
            )
            body = body.cut(cq.Workplane("XY").newObject([pin_socket]))

    return body


def build_base_dummy(p_base):
    """
    P0 Base v2.2-WHOOP Dummy:
      - Exact 8.70 mm WHOOP pure-flat top + upper shoulder groove + 3 dimples/side + WHOOP lugs;
      - Internal hollow + L-shaped bottom opening preserving solid +X/+Y A-4.0 deck (with M1/M2
        0.45 mm bottom skins & P1/P2/P3 contact bores) so P0 tests BOTH the new Plan I shoulder rail
        AND ChargeDock v2.2 face-up docking!
    """
    body = build_base_outer_envelope(p_base)

    # Main upper hollow inside dummy (below Z=7.05 so top magnets sit at Z=7.10..8.10 with 0.60 mm roof)
    cav_main = make_box(-18.50, 16.00, -10.30, 10.30, 1.65, 7.05)
    # L-shaped bottom access opening keeping +X/+Y charging deck (X in [+2.0,+16.0], Y in [-1.2,+12.0]) intact!
    open_left = make_box(-18.50, 2.00, -10.30, 10.30, -0.10, 1.80)
    open_south = make_box(1.90, 16.00, -10.30, -1.20, -0.10, 1.80)
    body = body.cut(cav_main).cut(open_left).cut(open_south)

    # 4x top docking magnet pockets (5.0x3.0x1.0 mm, +0.30 mm MJF clearance, Z=7.10..8.10, opening down into cav_main)
    m = p_base["magnets"]
    m_clr = m.get("pocket_xy_clearance", 0.30)
    mx, my = m["size"][0] + m_clr, m["size"][1] + m_clr
    for cx, cy in m["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            6.90, m["z_max"],
        )
        body = body.cut(pocket)

    # 2x bottom charging magnet pockets M1/M2 (5.0x3.0x1.0 mm, +0.30 mm MJF clearance, 0.45 mm skin)
    cm = p_base["charge_magnets_bottom"]
    cm_clr = cm.get("pocket_xy_clearance", 0.30)
    cmx, cmy = cm["size"][0] + cm_clr, cm["size"][1] + cm_clr
    for cx, cy in cm["centers_xy"]:
        pocket = make_box(
            cx - cmx / 2.0, cx + cmx / 2.0,
            cy - cmy / 2.0, cy + cmy / 2.0,
            cm["z_min"], 1.80,
        )
        body = body.cut(pocket)

    # 3x bottom A-4.0 contact holes + 0.15 mm skin-side micro-recess
    c3 = p_base["contacts_a40"]
    for cx, cy in c3["centers_xy"]:
        bore = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(c3["hole_dia"] / 2.0, 2.00, cq.Vector(cx, cy, -0.10), cq.Vector(0, 0, 1))
        ])
        recess = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                c3["skin_recess_dia"] / 2.0,
                c3["skin_recess_depth_z"] + 0.05,
                cq.Vector(cx, cy, -0.05),
                cq.Vector(0, 0, 1),
            )
        ])
        body = body.cut(bore).cut(recess)

    # +Y status LED pipe
    led = p_base["status_led_pipe"]
    led_hole = cq.Solid.makeCylinder(
        led["dia"] / 2.0,
        3.2,
        cq.Vector(led["x"], led["y"] - 2.7, led["z"]),
        cq.Vector(0, 1, 0),
    )
    body = body.cut(cq.Workplane("XY").newObject([led_hole]))
    return body


def build_base_evt_shells(p_base):
    """
    EVT Serviceable Two-Piece Base v2.2-WHOOP Enclosure:
      - EVT_base_top_shell: 8.70 mm WHOOP pure-flat closed top (E73 roof 0.82 mm >= 0.80 mm),
        upper shoulder rail Z=6.50..7.80 mm (>=1.91 mm backing wall), 3 dimples/side,
        4x top N52 pockets Z=7.10..8.10 mm (0.60 mm roof skin), monolithic WHOOP lugs,
        4x M1.4 blind tap holes D1.24 mm to Z=6.30 mm (clear of Z=6.50 groove).
      - EVT_base_bottom_shell: monolithically fused EM7028 optical baffle (comp==1),
        A-4.0 bottom charging contacts P1/P2/P3 (+3.8/+7.8/+11.8, +5.2) w/ 0.15 mm micro-recess,
        M1(+8.5,+9.1) & M2(+8.5,+1.5) bottom charge magnet pockets (0.45 mm skin),
        relocated 0827/0820 motor well at (+9.75,-4.80) D8.20 mm, flat M1.4 countersinks D2.80x1.00 mm.
    """
    outer = build_base_outer_envelope(p_base)
    split_z = p_base["split_z"]
    bh = p_base["body_h_z"]

    # 1. -X Battery bay (Z <= 6.02 mm so Z=6.50..7.80 shoulder rail keeps full >=1.91 mm solid backing!)
    bb = p_base["battery_bay"]
    cav_bat_main = make_box(bb["x_min"], bb["x_max"], bb["y_min_main"], bb["y_max_main"], bb["z_min"], bb["z_max_main"])
    cav_bat_pcm = make_box(bb["x_min"], bb["x_max"], bb["y_min_pcm"], bb["y_max_pcm"], bb["z_pcm_min"], bb["z_pcm_max"])
    # Central wire headroom above battery staying inside Y in [-6.80,+6.80]
    cav_bat_top = make_box(bb["x_min"] + 0.2, bb["x_max"], -6.80, 6.80, bb["z_max_main"] - 0.1, 7.80)

    # 2. Center Optical bay (contains Base_OptSub v3, integrated baffle & P1 (+3.80,+5.20))
    cav_opt = make_box(-5.50, 5.20, -7.75, 6.75, p_base["bottom_wall_z"], split_z + 0.15)

    # 3. +X/+Y A-4.0 Contact & Wire Bay for P2 (+7.80,+5.20) & P3 (+11.80,+5.20)
    #    Y in [3.90, 6.65] keeps 0.86 mm solid wall to M1 (Y>=7.51) and 0.81 mm solid wall to M2 (Y<=3.09)!
    cav_p23 = make_box(5.10, 13.40, 3.90, 6.65, p_base["bottom_wall_z"], split_z + 0.15)

    # 4. +X/-Y Relocated 0827/0820 Motor Circular Well at (+9.75, -4.80), D8.20 mm + wire channel to J4
    mot = p_base["motor_0827"]
    cav_mot = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            mot["well_dia"] / 2.0,
            split_z - p_base["bottom_wall_z"] + 0.15,
            cq.Vector(mot["center_xy"][0], mot["center_xy"][1], p_base["bottom_wall_z"]),
            cq.Vector(0, 0, 1),
        )
    ])
    cav_mot_wire = make_box(4.80, 6.20, -6.30, -3.50, p_base["bottom_wall_z"], split_z + 0.15)

    # 5. +X Main PCB cavity, +Y FFC bend channel, and E73 module bay (ceiling Z=7.88 -> 0.82 mm solid roof!)
    mp = p_base["main_pcb"]
    cav_pcb = make_box(-5.50, mp["x_max"] + 0.15, mp["y_min"] - 0.20, mp["y_max"] + 0.20, split_z - 0.05, 6.05)
    cav_ffc = make_box(-2.60, 2.60, 10.45, 11.30, 2.75, 5.55)
    cav_e73 = make_box(-5.50, mp["x_max"] + 0.15, -6.80, 6.80, 5.95, p_base["e73_cavity_z_max"])

    hollow = (
        outer
        .cut(cav_bat_main)
        .cut(cav_bat_pcm)
        .cut(cav_bat_top)
        .cut(cav_opt)
        .cut(cav_p23)
        .cut(cav_mot)
        .cut(cav_mot_wire)
        .cut(cav_pcb)
        .cut(cav_ffc)
        .cut(cav_e73)
    )

    # 6. Top 4x 5.0x3.0x1.0 mm N52 magnet pockets (+0.30 mm MJF clearance, Z=7.10..8.10, 0.60 mm roof skin)
    m = p_base["magnets"]
    m_clr = m.get("pocket_xy_clearance", 0.30)
    mx, my = m["size"][0] + m_clr, m["size"][1] + m_clr
    for cx, cy in m["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            5.95, m["z_max"],
        )
        hollow = hollow.cut(pocket)

    # 7. Bottom 2x 5.0x3.0x1.0 mm N52 charging magnet pockets M1/M2 (+0.30 mm MJF clearance, 0.45 mm skin!)
    cm = p_base["charge_magnets_bottom"]
    cm_clr = cm.get("pocket_xy_clearance", 0.30)
    cmx, cmy = cm["size"][0] + cm_clr, cm["size"][1] + cm_clr
    for cx, cy in cm["centers_xy"]:
        pocket = make_box(
            cx - cmx / 2.0, cx + cmx / 2.0,
            cy - cmy / 2.0, cy + cmy / 2.0,
            cm["z_min"], split_z + 0.15,
        )
        hollow = hollow.cut(pocket)

    # 8. 4x M1.4 x 5 mm screw bosses (D3.00mm in bottom & upper tap zone, stepped D2.76mm PCB pass-through
    #    across Z=3.95..4.95 so frozen D2.90mm PCB holes stay 0.0000 mm3 clash-free!) + D3.10x1.00 countersink
    sc = p_base["screws_m14"]
    r_boss = sc["boss_dia"] / 2.0
    r_neck = sc.get("pcb_pass_neck_dia", 2.76) / 2.0
    z_pcb_bot = mp["z_min"] - 0.10  # 3.95 (= split_z)
    z_pcb_top = mp["z_max"] + 0.10  # 4.95
    for cx, cy in sc["centers_xy"]:
        boss_low = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(r_boss, z_pcb_bot, cq.Vector(cx, cy, 0.0), cq.Vector(0, 0, 1))
        ])
        boss_neck = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(r_neck, z_pcb_top - z_pcb_bot + 0.10, cq.Vector(cx, cy, z_pcb_bot - 0.05), cq.Vector(0, 0, 1))
        ])
        boss_hi = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(r_boss, 6.80 - z_pcb_top, cq.Vector(cx, cy, z_pcb_top), cq.Vector(0, 0, 1))
        ])
        hollow = hollow.union(boss_low).union(boss_neck).union(boss_hi)

    for cx, cy in sc["centers_xy"]:
        h_clr = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(sc["clearance_dia"] / 2.0, split_z + 0.10, cq.Vector(cx, cy, -0.05), cq.Vector(0, 0, 1))
        ])
        h_csk = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(sc["head_dia"] / 2.0, sc["countersink_depth_z"] + 0.05, cq.Vector(cx, cy, -0.05), cq.Vector(0, 0, 1))
        ])
        h_tap = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                sc["tap_dia"] / 2.0,
                sc["tap_z_max"] - (split_z - 0.05),
                cq.Vector(cx, cy, split_z - 0.05),
                cq.Vector(0, 0, 1),
            )
        ])
        hollow = hollow.cut(h_clr).cut(h_csk).cut(h_tap)

    # 9. Bottom A-4.0 3-Pin Charging Contact Bores (D1.95 through floor + D2.30x0.15 mm micro-recess)
    #    + P1->+X shallow inner floor wire channel (Z=0.60..0.90) ensuring flat-soldered wire <= Z=1.50 mm!
    c3 = p_base["contacts_a40"]
    for cx, cy in c3["centers_xy"]:
        h_bore = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(c3["hole_dia"] / 2.0, 1.20, cq.Vector(cx, cy, -0.05), cq.Vector(0, 0, 1))
        ])
        h_rec = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                c3["skin_recess_dia"] / 2.0,
                c3["skin_recess_depth_z"] + 0.05,
                cq.Vector(cx, cy, -0.05),
                cq.Vector(0, 0, 1),
            )
        ])
        hollow = hollow.cut(h_bore).cut(h_rec)
    if "p1_wire_channel" in c3:
        pwc = c3["p1_wire_channel"]
        ch_p1 = make_box(
            pwc["x_range"][0], pwc["x_range"][1],
            pwc["y_range"][0], pwc["y_range"][1],
            pwc["z_floor"], pwc["z_top"],
        )
        hollow = hollow.cut(ch_p1)

    # 10. Optical window & TMP117 thin thermal floor
    opt = p_base["optical_window"]
    z_rec_top = opt.get("recess_depth_z", 0.40)
    h_lens_rec = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["recess_dia"] / 2.0, z_rec_top + 0.05, cq.Vector(0, 0, -0.05), cq.Vector(0, 0, 1))
    ])
    h_lens_ap = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["aperture_dia"] / 2.0, 1.50, cq.Vector(0, 0, -0.05), cq.Vector(0, 0, 1))
    ])
    tx, ty = opt["tmp117_xy"]
    h_tmp_thin = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["tmp117_pocket_dia"] / 2.0, 0.50, cq.Vector(tx, ty, opt["tmp117_thin_wall_z"]), cq.Vector(0, 0, 1))
    ])
    hollow = hollow.cut(h_lens_rec).cut(h_lens_ap).cut(h_tmp_thin)

    # 11. +Y Status LED light pipe
    led = p_base["status_led_pipe"]
    h_led = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(led["dia"] / 2.0, 3.2, cq.Vector(led["x"], led["y"] - 2.7, led["z"]), cq.Vector(0, 1, 0))
    ])
    hollow = hollow.cut(h_led)

    # 12. Split at Z=3.95 (with monolithic WHOOP lug cheeks belonging 100% to top_shell!)
    top_clip = make_box(-30, 30, -25, 25, split_z, bh + 1.0)
    for sx in (-1.0, +1.0):
        for sy in (-1.0, +1.0):
            x0, x1 = (20.15, 26.0) if sx > 0 else (-26.0, -20.15)
            y0, y1 = (10.80, 15.0) if sy > 0 else (-15.0, -10.80)
            top_clip = top_clip.union(make_box(x0, x1, y0, y1, 1.50, split_z + 0.5))

    full_box = make_box(-30, 30, -25, 25, -1.0, bh + 1.0)
    bot_clip = full_box.cut(top_clip)

    top_shell = hollow.intersect(top_clip)
    bot_shell = hollow.intersect(bot_clip)

    # 13. Monolithically fuse integrated EM7028 optical baffle turret directly into bot_shell (comp==1)
    ib = opt["integrated_baffle"]
    r_out = ib["outer_dia"] / 2.0
    r_fil = ib["base_fillet_r"]
    r_toe = r_out + r_fil
    z_floor = p_base["bottom_wall_z"]
    z_baf_min = ib["z_min"]
    z_baf_max = ib["z_max"]

    mid_r = r_toe - r_fil * math.sqrt(0.5)
    mid_z = (z_floor + r_fil) - r_fil * math.sqrt(0.5)

    baffle_turret = (
        cq.Workplane("XZ")
        .moveTo(0.0, z_baf_min - 0.05)
        .lineTo(r_toe, z_baf_min - 0.05)
        .lineTo(r_toe, z_floor)
        .threePointArc((mid_r, mid_z), (r_out, z_floor + r_fil))
        .lineTo(r_out, z_baf_max)
        .lineTo(0.0, z_baf_max)
        .close()
        .revolve(360, (0, 0, 0), (0, 1, 0))
    )
    h_baffle_cavity = make_rounded_prism(
        ib["inner_len_x"], ib["inner_wid_y"], -0.05, z_baf_max + 0.15, r=ib["inner_corner_r"]
    )
    # v2.2.1 P1-2: 0.20 x 45 deg top inner lead-in chamfer around baffle mouth for blind EM7028 insertion
    ch_b = ib.get("top_inner_lead_chamfer", 0.0)
    if ch_b > 0.0:
        w0x, w0y = ib["inner_len_x"], ib["inner_wid_y"]
        w1x, w1y = w0x + 2.0 * (ch_b + 0.05), w0y + 2.0 * (ch_b + 0.05)
        baffle_lead = (
            cq.Workplane("XY")
            .workplane(offset=z_baf_max - ch_b)
            .rect(w0x, w0y)
            .workplane(offset=ch_b + 0.05)
            .rect(w1x, w1y)
            .loft(combine=True)
        )
        h_baffle_cavity = h_baffle_cavity.union(baffle_lead)

    bot_shell = (
        bot_shell
        .union(baffle_turret)
        .cut(h_lens_rec)
        .cut(h_baffle_cavity)
        .cut(h_tmp_thin)
    )

    return top_shell, bot_shell


# =============================================================================
# SCREEN v2.2 (ARCH 1 PLAN I · 2.81 mm ULTRA-SHALLOW SHOULDER LIP + 4x D2.0x3.0 PLUNGERS)
# =============================================================================

def compute_screen_v22_rail_profile(p_base, p_scr, delta_mm=0.0):
    """Return exact YZ geometry metrics for the Screen v2.2 Arch1 Plan I 90-deg shoulder rail tongue."""
    bw = p_base["body_wid_y"] / 2.0
    sr = p_base["shoulder_rail"]
    rt = p_scr["rail_tongue"]
    lip = p_scr["shoulder_lip"]

    g_wall = rt["g_wall"] + delta_mm
    g_tip = rt["g_tip"] + delta_mm
    g_z = rt["g_z"] + delta_mm

    y_inner_wall = bw + g_wall
    y_outer_lip = y_inner_wall + lip["wall_y"]
    y_tooth_tip = (bw - sr["depth_y"]) + g_tip

    z_t_bot = sr["z_min"] + g_z
    z_t_top = sr["z_max"] - g_z
    thick_z = z_t_top - z_t_bot
    engagement_y = bw - y_tooth_tip

    return {
        "g_wall": g_wall,
        "g_tip": g_tip,
        "g_z": g_z,
        "y_inner_wall": y_inner_wall,
        "y_outer_lip": y_outer_lip,
        "y_tooth_tip": y_tooth_tip,
        "z_t_bot": z_t_bot,
        "z_t_top": z_t_top,
        "thick_z_mm": thick_z,
        "engagement_y_mm": engagement_y,
    }


def build_screen_v2_outer_with_skirt(p_base, p_scr, delta_mm=0.0):
    """
    Build Screen v2.2 outer watch body (49.80 x 40.00 x 9.40 mm, docked total 18.18 mm) +
    Arch1 Plan I ultra-shallow 2.81 mm shoulder lip (Z_lip_bot = 5.97 mm) + 90-deg rail tongues +
    4x D2.0x3.0 mm plunger bores (D1.96 + 0.20x45deg outer chamfer, X=0.00 & +5.50 on +/-Y) +
    4x 0.05 mm anti-rocking micro-feet + 3-Pin bottom contact holes.
    """
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 8.78 mm
    z_top = z_deck + p_scr["body_h_z"]                     # 18.18 mm

    sl = p_scr["body_len_x"]
    sw = p_scr["body_wid_y"]
    cr = p_scr["corner_r"]
    bev_bot = p_scr["bottom_edge_bevel"]
    bev_top = p_scr["top_edge_bevel"]

    # 1. Watch main body
    body = make_rounded_prism(sl, sw, z_deck, z_top, r=cr)
    if bev_bot > 0:
        body = body.faces("<Z").chamfer(bev_bot)
    if bev_top > 0:
        body = body.faces(">Z").chamfer(bev_top)

    # 2. Plan I Ultra-Shallow 2.81 mm Shoulder Lips (X in [-21.2,+21.2], Z_base in [5.97, 8.78])
    lip = p_scr["shoulder_lip"]
    z_lip_bot = lip["z_bottom_rel_base"]      # 5.97 mm
    rail_len = lip["len_x"]                   # 42.40 mm
    end_ch = lip["end_chamfer"]               # 0.80 mm
    bot_ch = lip["bottom_outer_chamfer"]      # 0.35 mm (keeps full 0.80 mm wall under 3.0mm plunger!)
    prof = compute_screen_v22_rail_profile(p_base, p_scr, delta_mm=delta_mm)

    y_in = prof["y_inner_wall"]
    y_out = prof["y_outer_lip"]
    y_tip = prof["y_tooth_tip"]
    zt0, zt1 = prof["z_t_bot"], prof["z_t_top"]
    pl = p_scr["plunger"]
    rel_hx = p_scr["rail_tongue"]["plunger_relief_half_x"]
    xs_pos_y = pl.get("xs_pos_y", pl["xs"])
    xs_neg_y = pl.get("xs_neg_y", pl["xs"])
    y_stop = pl["stop_abs_y"]          # 13.15 mm hard stop plane
    t_stop = pl["stop_wall_thick_y"]   # 0.45 mm thick upper & lower stop crescents
    y_stop_in = y_stop - t_stop        # 12.70 mm (inside Base groove / above Base top!)
    r_bore = pl["bore_dia"] / 2.0      # 1.015 mm (D2.03 mm adhesive bore)
    r_port = pl["inner_ball_port_dia"] / 2.0  # 0.775 mm (D1.55 mm ball port >= 1.50 JLC red line)
    ch_out = pl["outer_lead_chamfer"]
    pl_z = pl["z_rel_base"]            # 8.15 mm (on Base flat upper lip Z in [7.88,8.50])

    for sign in (+1.0, -1.0):
        side_pxs = xs_pos_y if sign > 0 else xs_neg_y

        # Main shallow lip wall (|Y| in [y_in, y_out], Z in [5.97, z_deck+0.80])
        lip_pts = [
            (sign * y_out, z_deck + 0.80),
            (sign * y_out, z_lip_bot + bot_ch),
            (sign * (y_out - bot_ch), z_lip_bot),
            (sign * y_in, z_lip_bot),
            (sign * y_in, z_deck + 0.80),
        ]
        lip_solid = (
            cq.Workplane("YZ")
            .workplane(offset=-rail_len / 2.0)
            .polyline(lip_pts)
            .close()
            .extrude(rail_len)
        )

        # Inward 90-deg flat shoulder rail tongue (|Y| in [y_tip, y_in+0.25], Z in [zt0, zt1])
        # Cleanly relieved +/-1.15 mm around each side's Golomb plunger ports!
        t_pts = [
            (sign * (y_in + 0.25), zt0),
            (sign * y_tip, zt0),
            (sign * y_tip, zt1),
            (sign * (y_in + 0.25), zt1),
        ]
        tongue_solid = (
            cq.Workplane("YZ")
            .workplane(offset=-rail_len / 2.0)
            .polyline(t_pts)
            .close()
            .extrude(rail_len)
        )
        for px in side_pxs:
            t_cut = make_box(
                px - rel_hx, px + rel_hx,
                min(sign * (y_tip - 0.5), sign * y_in),
                max(sign * (y_tip - 0.5), sign * y_in),
                zt0 - 0.5, zt1 + 0.5,
            )
            tongue_solid = tongue_solid.cut(t_cut)

        skirt = lip_solid.union(tongue_solid)

        # v2.2.1 P0-3: Monolithic twin 0.45mm thick upper & lower stop-shoulder crescents at |Y| in [12.70, 13.15]
        # (lower crescent sits cleanly inside Base Z=6.50..7.80 groove; upper crescent sits above Base Z=8.70 top!)
        for px in side_pxs:
            y_s0 = min(sign * y_stop_in, sign * (y_in + 0.30))
            y_s1 = max(sign * y_stop_in, sign * (y_in + 0.30))
            stop_bot = make_box(px - rel_hx, px + rel_hx, y_s0, y_s1, 7.10, 7.62)
            stop_top = make_box(px - rel_hx, px + rel_hx, y_s0, y_s1, 8.76, z_deck + 0.30)
            skirt = skirt.union(stop_bot).union(stop_top)

        # Tapered +/-X lead-in chamfers on outer corners of shallow lip
        if end_ch > 0:
            for sx in (-1.0, +1.0):
                x_e = sx * (rail_len / 2.0)
                c_pts = [
                    (x_e + sx * 0.5, sign * (y_out + 0.5)),
                    (x_e + sx * 0.5, sign * (y_out - end_ch)),
                    (x_e, sign * (y_out - end_ch)),
                    (x_e - sx * end_ch, sign * y_out),
                    (x_e - sx * end_ch, sign * (y_out + 0.5)),
                ]
                end_cut = (
                    cq.Workplane("XY")
                    .workplane(offset=z_lip_bot - 0.5)
                    .polyline(c_pts)
                    .close()
                    .extrude(z_deck - z_lip_bot + 1.5)
                )
                skirt = skirt.cut(end_cut)
        body = body.union(skirt)

        # v2.2.1 P0-3: Stepped blind plunger bores:
        #   - Outer D2.03mm adhesive bore from |Y|=y_out+0.40 stopping dead flat at |Y|=y_stop (13.15 mm)
        #   - Outer 0.20x45deg lead-in chamfer at |Y|=y_out
        #   - Inner D1.55mm ball port through stop crescents (|Y|=12.50..13.20)
        for px in side_pxs:
            outer_depth = (y_out + 0.40) - y_stop
            bore_outer = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(
                    r_bore,
                    outer_depth,
                    cq.Vector(px, sign * (y_out + 0.40), pl_z),
                    cq.Vector(0, -sign, 0),
                )
            ])
            bore_port = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(
                    r_port,
                    (y_stop + 0.15) - (y_stop_in - 0.25),
                    cq.Vector(px, sign * (y_stop + 0.15), pl_z),
                    cq.Vector(0, -sign, 0),
                )
            ])
            lead_cone = cq.Workplane("XY").newObject([
                cq.Solid.makeCone(
                    r_bore + ch_out + 0.15,
                    r_bore,
                    ch_out + 0.15,
                    cq.Vector(px, sign * (y_out + 0.15), pl_z),
                    cq.Vector(0, -sign, 0),
                )
            ])
            body = body.cut(bore_outer).cut(bore_port).cut(lead_cone)

    # 3. 4x Anti-rocking 0.05 mm micro-standoff feet at (+/-18.0, +/-11.5)
    arf = p_scr["anti_rock_feet"]
    for fx, fy in arf["centers_xy"]:
        foot = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                arf["dia"] / 2.0,
                arf["protrusion_z"] + 0.40,
                cq.Vector(fx, fy, z_deck - arf["protrusion_z"]),
                cq.Vector(0, 0, 1),
            )
        ])
        body = body.union(foot)

    # 4. Symmetric 3-Pin Charging Contact Holes on Screen Bottom Face
    c3 = p_scr["contacts_3pin"]
    for cx, cy in c3["centers_xy"]:
        h = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(c3["hole_dia"] / 2.0, 1.80, cq.Vector(cx, cy, z_deck - 0.10), cq.Vector(0, 0, 1))
        ])
        body = body.cut(h)

    return body


def build_screen_v2_crown_cap(p_base, p_scr):
    """Build knurled mechanical crown cap for EC06 at (-9.5, +20.0, Z'=3.80)."""
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]
    cr = p_scr["crown_ec06"]
    cx = cr["center_x"]
    wy = cr["wall_y"]
    zc = z_deck + cr["z_local_center"]
    cap_r = cr["cap_dia"] / 2.0
    cap_len = cr["cap_protrusion_y"] - 0.20

    head = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(cap_r, cap_len, cq.Vector(cx, wy + 0.20, zc), cq.Vector(0, 1, 0))
    ])
    bevel_top = cq.Workplane("XY").newObject([
        cq.Solid.makeCone(cap_r, cap_r - 0.35, 0.35, cq.Vector(cx, wy + 0.20 + cap_len - 0.35, zc), cq.Vector(0, 1, 0))
    ])
    outer_cyl = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(cap_r + 0.5, 0.40, cq.Vector(cx, wy + 0.20 + cap_len - 0.35, zc), cq.Vector(0, 1, 0))
    ])
    head = head.cut(outer_cyl.cut(bevel_top))

    for i in range(12):
        ang = 2.0 * math.pi * i / 12.0
        fx = cx + (cap_r + 0.12) * math.cos(ang)
        fz = zc + (cap_r + 0.12) * math.sin(ang)
        flute = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(0.28, cap_len - 0.35, cq.Vector(fx, wy + 0.25, fz), cq.Vector(0, 1, 0))
        ])
        head = head.cut(flute)

    shaft = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(1.20, 2.15, cq.Vector(cx, wy - 1.80, zc), cq.Vector(0, 1, 0))
    ])
    cap = head.union(shaft)
    stem_hole = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(0.70, 1.30, cq.Vector(cx, wy - 1.85, zc), cq.Vector(0, 1, 0))
    ])
    cap = cap.cut(stem_hole)
    return cap


def build_screen_v2_side_button(p_base, p_scr):
    """Build 4 o'clock captive flanged pill side button (10.0 x 2.2 mm, protruding 0.60 mm)."""
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]
    sb = p_scr["side_button"]
    cx = sb["center_x"]
    wy = sb["wall_y"]
    zc = z_deck + sb["z_local_center"]

    pill = make_pill_x_extrude(cx, wy - 1.40, wy + sb["cap_protrusion_y"], zc, sb["cap_len_x"], sb["cap_height_z"])
    flange = make_pill_x_extrude(cx, wy - 2.00, wy - 1.40, zc, sb["cap_len_x"] + 1.80, sb["cap_height_z"] + 0.80)
    nub = make_box(cx - 1.50, cx + 1.50, wy - 2.30, wy - 1.95, zc - 0.80, zc + 0.80)
    return pill.union(flange).union(nub)


def build_screen_v2_shell(p_base, p_scr, delta_mm=0.0, dummy=True):
    """
    Build Screen v2.2 (Arch1 Plan I · 2.81 mm Ultra-Shallow Shoulder Lip):
      - dummy=True: P0 32g ballast fit-test shell (gap016 / gap018 / gap020) with 4x D1.96 plunger bores,
        open 4x main magnet chutes + 2x Hall trigger pockets (3.15x2.15), coin ballast well, and crown/btn stubs.
      - dummy=False: EVT serviceable 2-piece enclosure (back_shell + front_bezel) preserving 100% of
        Screen v2 internal PCB / 502030 / 1506 / EC06 / U5 light-pipe coordinates + 2x Hall trigger pockets.
    """
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 8.78 mm
    z_top = z_deck + p_scr["body_h_z"]                     # 18.18 mm
    body = build_screen_v2_outer_with_skirt(p_base, p_scr, delta_mm=delta_mm)

    sm = p_scr["magnets"]
    sm_clr = sm.get("pocket_xy_clearance", 0.30)
    mx, my = sm["size"][0] + sm_clr, sm["size"][1] + sm_clr
    hm = p_scr["hall_trigger_magnets"]
    hpx, hpy = hm["pocket_size"][0], hm["pocket_size"][1]

    if dummy:
        for cx, cy in sm["centers_xy"]:
            chute = make_box(
                cx - mx / 2.0, cx + mx / 2.0,
                cy - my / 2.0, cy + my / 2.0,
                z_deck + sm["z_local_min"],
                z_top + 0.20,
            )
            body = body.cut(chute)

        bw_well = p_scr["dummy_ballast_well"]
        coin_well = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                bw_well["dia"] / 2.0,
                bw_well["depth_z"] + 0.30,
                cq.Vector(0.0, 0.0, z_deck + bw_well["floor_z_local"]),
                cq.Vector(0, 0, 1),
            )
        ])
        body = body.cut(coin_well)

        # 2x 3.15x2.15 Hall trigger magnet pockets opening upward into the coin well floor!
        for cx, cy in hm["centers_xy"]:
            hp = make_box(
                cx - hpx / 2.0, cx + hpx / 2.0,
                cy - hpy / 2.0, cy + hpy / 2.0,
                z_deck + hm["z_local_min"],
                z_deck + bw_well["floor_z_local"] + 0.25,
            )
            body = body.cut(hp)

        cr = p_scr["crown_ec06"]
        crown_stub = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                cr["cap_dia"] / 2.0,
                cr["cap_protrusion_y"] + 0.50,
                cq.Vector(cr["center_x"], cr["wall_y"] - 0.50, z_deck + cr["z_local_center"]),
                cq.Vector(0, 1, 0),
            )
        ])
        sb = p_scr["side_button"]
        btn_stub = make_pill_x_extrude(
            sb["center_x"], sb["wall_y"] - 0.50, sb["wall_y"] + sb["cap_protrusion_y"],
            z_deck + sb["z_local_center"], sb["cap_len_x"], sb["cap_height_z"],
        )
        body = body.union(crown_stub).union(btn_stub)

        g_wall = round(p_scr["rail_tongue"]["g_wall"] + delta_mm, 2)
        n_dots = {0.15: 1, 0.25: 2, 0.35: 3}.get(g_wall, 2)
        dot_ys = [0.0] if n_dots == 1 else ([-2.5, 2.5] if n_dots == 2 else [-4.5, 0.0, 4.5])
        for dy_dot in dot_ys:
            dot = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(0.80, 0.55, cq.Vector(20.5, dy_dot, z_top - 0.45), cq.Vector(0, 0, 1))
            ])
            body = body.cut(dot)

        tag = f"{int(round(g_wall * 100)):03d}"
        try:
            txt = (
                cq.Workplane("XY")
                .workplane(offset=z_top - 0.40)
                .center(-19.5, 0.0)
                .text(tag, fontsize=4.2, distance=0.55, combine=False, halign="center", valign="center")
            )
            body = body.cut(txt)
        except Exception:
            pass
        return body

    # -------------------------------------------------------------------------
    # EVT SERVICEABLE TWO-PIECE SCREEN v2.2 ENCLOSURE
    # -------------------------------------------------------------------------
    z_floor = z_deck + p_scr["cavity_floor_z_local"]         # 10.83 mm (Z'=2.05)
    z_pcb_bot = z_deck + p_scr["pcb"]["z_local_min"]         # 13.63 mm (Z'=4.85)
    z_split = z_deck + p_scr["split_z_local"]                # 14.43 mm (Z'=5.65)
    z_am_bot = z_deck + p_scr["amoled_185"]["z_local_min"]   # 16.38 mm (Z'=7.60)

    hollow = body

    # 1. 4x 5.0x3.0x1.5 mm N52 checkerboard magnet pockets (opening up to Z'=2.05 floor)
    for cx, cy in sm["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            z_deck + sm["z_local_min"],
            z_floor + 0.15,
        )
        hollow = hollow.cut(pocket)

    # 1b. NEW: 2x 3.15x2.15 mm Hall trigger magnet pockets at (0, +/-8.50), Z'=0.40..1.50 (opening to Z'=2.05 floor!)
    for cx, cy in hm["centers_xy"]:
        hp = make_box(
            cx - hpx / 2.0, cx + hpx / 2.0,
            cy - hpy / 2.0, cy + hpy / 2.0,
            z_deck + hm["z_local_min"],
            z_floor + 0.15,
        )
        hollow = hollow.cut(hp)

    # 2. Y=0 3-Pin contact wire routing groove into -X PCB J1
    c3 = p_scr["contacts_3pin"]
    w_ch = make_box(
        c3["wire_channel_x"][0], c3["wire_channel_x"][1],
        c3["wire_channel_y"][0], c3["wire_channel_y"][1],
        z_deck + c3["wire_channel_z_local"][0], z_floor + 0.15,
    )
    hollow = hollow.cut(w_ch)

    # 3. Internal electronics cavities (100% ZERO CHANGE from Screen v2!)
    cav_sf = make_box(-23.00, -4.25, -18.15, 10.20, z_floor, z_pcb_bot + 0.15)
    mot = p_scr["motor_0827"]
    cav_mot = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            mot.get("well_dia", mot["dia"] + 0.35) / 2.0,
            (z_pcb_bot - z_floor) + 0.15,
            cq.Vector(mot["center_xy"][0], mot["center_xy"][1], z_floor),
            cq.Vector(0, 0, 1),
        )
    ])
    cav_mot_lead = make_box(-16.00, -14.20, 9.50, 13.50, z_floor, z_pcb_bot + 0.15)
    cr = p_scr["crown_ec06"]
    cav_ec06 = make_box(-12.15, -6.85, 12.90, 18.20, z_floor, z_split + 0.25)
    cav_btn_sw = make_box(-3.00, 10.00, 15.10, 18.20, z_deck + 2.65, z_pcb_bot + 0.15)

    bb = p_scr["battery_bay"]
    cav_bat = make_box(bb["x_min"], bb["x_max"], bb["y_min"], bb["y_max"], z_floor, z_am_bot + 0.15)

    spk = p_scr["speaker_1506"]
    cav_spk = make_box(
        spk["chamber_x_range"][0], spk["chamber_x_range"][1],
        spk["chamber_y_range"][0], spk["chamber_y_range"][1],
        z_floor, z_split + 0.05,
    )
    cav_spk_wire = make_box(17.75, 19.25, 13.80, 15.20, z_pcb_bot, z_split + 0.05)

    pcb = p_scr["pcb"]
    mw, br = pcb["main_wing"], pcb["side_bridge"]
    cav_pcb_main = make_box(mw["x_min"] - 0.15, mw["x_max"] + 0.15, mw["y_min"] - 0.15, mw["y_max"] + 0.15, z_pcb_bot, z_split + 0.10)
    cav_pcb_br = make_box(br["x_min"] - 0.10, br["x_max"] + 0.15, br["y_min"] - 0.15, br["y_max"] + 0.15, z_pcb_bot, z_split + 0.10)

    cav_top_main = make_box(-22.80, -4.15, -16.10, 15.70, z_split - 0.05, z_deck + pcb["top_l1_max_z_local"])
    cav_top_perim_l = make_box(-22.80, -19.30, -17.90, 17.85, z_split - 0.05, z_deck + 6.80)
    cav_top_perim_r = make_box(-22.80, -4.15, -17.90, -16.00, z_split - 0.05, z_deck + 6.80)
    cav_top_br = make_box(-4.40, 22.60, 14.85, 17.85, z_split - 0.05, z_deck + 6.80)
    cav_am_win = make_box(-19.40, 17.20, -16.10, 15.70, z_deck + 6.75, z_am_bot + 0.15)

    am = p_scr["amoled_185"]
    cav_amoled = make_rounded_prism(am["recess_len_x"], am["recess_wid_y"], z_am_bot, z_top + 0.50, r=3.0)

    hollow = (
        hollow
        .cut(cav_sf)
        .cut(cav_mot)
        .cut(cav_mot_lead)
        .cut(cav_ec06)
        .cut(cav_btn_sw)
        .cut(cav_bat)
        .cut(cav_spk)
        .cut(cav_spk_wire)
        .cut(cav_pcb_main)
        .cut(cav_pcb_br)
        .cut(cav_top_main)
        .cut(cav_top_perim_l)
        .cut(cav_top_perim_r)
        .cut(cav_top_br)
        .cut(cav_am_win)
        .cut(cav_amoled)
    )

    # 4. 4x M1.4 top-down screw bosses
    sc = p_scr["screws_m14"]
    r_boss = sc["boss_dia"] / 2.0
    for sx, sy in sc["all_centers_xy"]:
        is_enc_only = [sx, sy] in sc["enclosure_only_centers_xy"]
        is_internal_pcb = (round(sx, 1) == -13.2 and round(sy, 1) == 11.8)
        z_back_top = z_split if is_enc_only else z_pcb_bot
        boss_back = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(r_boss, z_back_top - (z_deck + 0.20), cq.Vector(sx, sy, z_deck + 0.20), cq.Vector(0, 0, 1))
        ])
        hollow = hollow.union(boss_back)
        if abs(sy) > 15.0:
            y_tie0, y_tie1 = (sy, 18.60) if sy > 0 else (-18.60, sy)
            tie_back = make_box(sx - 0.80, sx + 0.80, y_tie0, y_tie1, z_deck + 0.20, z_back_top)
            hollow = hollow.union(tie_back)
        if not is_internal_pcb:
            boss_front = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(r_boss, z_am_bot - z_split, cq.Vector(sx, sy, z_split), cq.Vector(0, 0, 1))
            ])
            hollow = hollow.union(boss_front)
            if abs(sy) > 15.0:
                y_tie0, y_tie1 = (sy, 18.60) if sy > 0 else (-18.60, sy)
                tie_front = make_box(sx - 0.80, sx + 0.80, y_tie0, y_tie1, z_split, z_am_bot)
                hollow = hollow.union(tie_front)

    for sx, sy in sc["all_centers_xy"]:
        is_enc_only = [sx, sy] in sc["enclosure_only_centers_xy"]
        is_internal_pcb = (round(sx, 1) == -13.2 and round(sy, 1) == 11.8)
        z_back_top = z_split if is_enc_only else z_pcb_bot
        h_tap = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(0.62, z_back_top - (z_deck + 1.00) + 0.05, cq.Vector(sx, sy, z_deck + 1.00), cq.Vector(0, 0, 1))
        ])
        hollow = hollow.cut(h_tap)
        if not is_internal_pcb:
            h_clr = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(sc["clearance_dia"] / 2.0, z_am_bot - z_split + 0.20, cq.Vector(sx, sy, z_split - 0.05), cq.Vector(0, 0, 1))
            ])
            h_csk = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(sc["head_dia"] / 2.0, 0.85, cq.Vector(sx, sy, z_am_bot - 0.80), cq.Vector(0, 0, 1))
            ])
            hollow = hollow.cut(h_clr).cut(h_csk)

    # 5. Crown bore, side button slot, 6 o'clock speaker slots, 12 o'clock ALS & mic channels (100% unchanged!)
    h_crown = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            cr["shaft_bore_dia"] / 2.0,
            2.60,
            cq.Vector(cr["center_x"], cr["wall_y"] - 2.30, z_deck + cr["z_local_center"]),
            cq.Vector(0, 1, 0),
        )
    ])
    hollow = hollow.cut(h_crown)

    sb = p_scr["side_button"]
    btn_slot = make_pill_x_extrude(
        sb["center_x"], sb["wall_y"] - 1.35, sb["wall_y"] + 0.40,
        z_deck + sb["z_local_center"], sb["cap_len_x"] + 0.40, sb["cap_height_z"] + 0.30,
    )
    btn_flange_poc = make_pill_x_extrude(
        sb["center_x"], sb["wall_y"] - 2.25, sb["wall_y"] - 1.30,
        z_deck + sb["z_local_center"], sb["cap_len_x"] + 2.40, sb["cap_height_z"] + 1.20,
    )
    hollow = hollow.cut(btn_slot).cut(btn_flange_poc)

    for sy_slot in spk["sound_slots_y"]:
        slot = make_pill_y_extrude(
            23.30, 25.20, sy_slot, z_deck + spk["sound_slot_z_center"],
            spk["sound_slot_w_y"], spk["sound_slot_h_z"],
        )
        hollow = hollow.cut(slot)

    als = p_scr["als_ltr329"]
    ax, ay = als["light_pipe_xy"]
    h_als_top = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            als["light_pipe_hole_dia"] / 2.0,
            z_top - (z_deck + 7.25) + 0.50,
            cq.Vector(ax, ay, z_deck + 7.25),
            cq.Vector(0, 0, 1),
        )
    ])
    h_als_funnel = make_box(
        als["funnel_x_range"][0], als["funnel_x_range"][1],
        als["funnel_y_range"][0], als["funnel_y_range"][1],
        z_deck + als["funnel_z_local_range"][0], z_deck + als["funnel_z_local_range"][1],
    )
    hollow = hollow.cut(h_als_top).cut(h_als_funnel)

    mic = p_scr["mic_spu0410"]
    h_mic_side = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            mic["side_hole_dia"] / 2.0,
            abs(mic["port_xy"][0] - mic["side_hole_x"]) + 0.60,
            cq.Vector(mic["side_hole_x"] - 0.30, mic["side_hole_y"], z_deck + mic["side_hole_z_local"]),
            cq.Vector(1, 0, 0),
        )
    ])
    h_mic_drop = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            mic.get("drop_hole_dia", 1.50) / 2.0,
            (mic["side_hole_z_local"] - mic["sensor_z_local_range"][1]) + 0.25,
            cq.Vector(mic["port_xy"][0], mic["port_xy"][1], z_deck + mic["sensor_z_local_range"][1] - 0.05),
            cq.Vector(0, 0, 1),
        )
    ])
    h_mic_mesh = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            1.10,
            0.35,
            cq.Vector(mic["port_xy"][0], mic["port_xy"][1], z_deck + mic["sensor_z_local_range"][1] - 0.05),
            cq.Vector(0, 0, 1),
        )
    ])
    hollow = hollow.cut(h_mic_side).cut(h_mic_drop).cut(h_mic_mesh)

    back_shell = hollow.intersect(make_box(-30, 30, -25, 25, 0.0, z_split))
    front_bezel = hollow.intersect(make_box(-30, 30, -25, 25, z_split, z_top + 1.0))

    tabs = sc["snap_tabs_ant_side"]
    for tab_key in ("neg_x_tab", "neg_y_tab"):
        t = tabs[tab_key]
        x0, x1 = t["x_range"]
        y0, y1 = t["y_range"]
        z0, z1 = z_deck + t["z_local_range"][0], z_deck + t["z_local_range"][1]
        tongue = make_box(x0, x1, y0, y1, z0, z1 + 0.30)
        socket = make_box(x0 - 0.15, x1 + 0.15, y0 - 0.15, y1 + 0.15, z0 - 0.15, z1 + 0.10)
        front_bezel = front_bezel.union(tongue)
        back_shell = back_shell.cut(socket)

    return back_shell, front_bezel


# =============================================================================
# NEW ARCH 1 ACCESSORIES (STRICT ME-HC-1 COMPLIANCE!)
# =============================================================================

def build_screen_flat_back_cover(p_acc):
    """
    EVT_screen_flat_back_cover (42.0 x 24.0 x 2.75 mm, print-ready flat on Z=0):
      - Instant magnetic vertical snap-on flush back cover filling Screen v2.2's 2.81 mm shallow recess!
      - Smooth seamless outer hand-facing surface at Z=0 with 0.40 mm chamfer;
      - STRICT ME-HC-1: ONLY 2 diagonal N52 magnet pockets at (-10.5,-8.5) & (+10.5,+8.5),
        keeping (-10.5,+8.5) & (+10.5,-8.5) 100% pure solid plastic (TMAG5273A1 |dBz| <= 0.60 mT)!
    """
    fc = p_acc["flat_back_cover"]
    lx, ly, hz = fc["len_x"], fc["wid_y"], fc["thick_z"]
    cover = make_rounded_prism(lx, ly, 0.0, hz, r=fc["corner_r"])
    if fc["bottom_chamfer"] > 0:
        cover = cover.faces("<Z").chamfer(fc["bottom_chamfer"])

    # Subtle fingernail lift notch on +X inner edge (hidden when snapped on)
    pry = make_box(lx / 2.0 - 0.90, lx / 2.0 + 0.50, -3.50, 3.50, hz - 0.70, hz + 0.20)
    cover = cover.cut(pry)

    # ONLY 2 diagonal magnet pockets at (-10.5,-8.5) and (+10.5,+8.5) opening on inner Z=hz face (+0.30mm MJF)!
    ms = fc["magnet_size"]
    f_clr = fc.get("magnet_pocket_xy_clearance", 0.30)
    mx, my = ms[0] + f_clr, ms[1] + f_clr
    p_depth = fc["magnet_pocket_depth_z"]  # 1.60 mm (fits 1.0 or 1.5 mm N52; leaves 1.15 mm solid outer back!)
    for cx, cy in fc["magnet_centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            hz - p_depth, hz + 0.15,
        )
        cover = cover.cut(pocket)
    return cover


def screen_to_desk_stand_transform(wp, p_base, p_scr, p_acc):
    """
    Rigidly place a Screen v2.2 solid (currently in Base-docked coordinates where underside is Z=z_deck)
    upright in portrait on EVT_screen_desk_stand_45deg:
      - 12 o'clock (-X_s) UP-BACK, 6 o'clock (+X_s) DOWN-FRONT, 3 o'clock crown (+Y_s) RIGHT (+X_d),
        AMOLED normal (+Z_s) facing user at 45 deg upward-forward (-Y_d, +Z_d)!
    """
    ds = p_acc["desk_stand_45deg"]
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]
    yc, zc = ds["cradle_center_yz"]
    tilt = ds["tilt_deg"]
    return (
        wp.translate((0.0, 0.0, -z_deck))
        .rotate((0, 0, 0), (0, 0, 1), -90.0)
        .rotate((0, 0, 0), (1, 0, 0), tilt)
        .translate((0.0, yc, zc))
    )


def build_screen_desk_stand_45deg(p_base, p_scr, p_acc):
    """
    EVT_screen_desk_stand_45deg (42.0 x 46.0 x 35.5 mm, wall >= 2.5 mm):
      - Minimalist sculptural 45-deg desktop clock & AI voice mini pedestal;
      - Precision 41.6 x 23.8 x 2.55 mm angled cradle island nesting straight into Screen's 2.81 mm recess;
      - Keeps right-side (+X_d) EC06 crown/side button AND 6 o'clock 1506 speaker ports 100% unobstructed;
      - Bottom D26.0 x 4.5 mm ballast cavity (accepts 2-3x 1-Yuan coins / steel disc + anti-slip pad);
      - STRICT ME-HC-1: ONLY 2 diagonal N52 magnet pockets at Screen (-10.5,-8.5) & (+10.5,+8.5),
        keeping (-10.5,+8.5) & (+10.5,-8.5) 100% pure solid plastic!
    """
    ds = p_acc["desk_stand_45deg"]
    wx = ds["wid_x"]              # 42.0 mm (X_d in [-21, +21])
    yc, zc = ds["cradle_center_yz"]  # (-2.0, 22.5)
    tilt = ds["tilt_deg"]         # 45.0 deg
    s = math.sin(math.radians(tilt))
    c = math.cos(math.radians(tilt))

    # Main 45-deg support plane sits clear of shallow lip (support_plane_offset = -2.97 mm)
    off_face = ds.get("support_plane_offset", -2.97)
    y_front = -16.5
    y_back = y_front + ds["depth_y"]  # +29.5 mm (46.0 mm total depth!)
    z_front_top = zc + (y_front - yc) * (s / c) + off_face / c
    z_peak = ds["height_z"]
    y_peak = yc + (z_peak - zc - off_face / c) * (c / s)

    # Sculpted monolithic wedge silhouette in YZ plane extruded across X in [-21, +21]
    pedestal_pts = [
        (y_front, 0.0),
        (y_front, z_front_top),
        (y_peak, z_peak),
        (y_peak + 5.0, z_peak),
        (y_back, 6.5),
        (y_back, 0.0),
    ]
    body = (
        cq.Workplane("YZ")
        .workplane(offset=-wx / 2.0)
        .polyline(pedestal_pts)
        .close()
        .extrude(wx)
    )
    # Soften vertical outer side edges (Z-parallel) for refined industrial look
    body = body.edges("|Z").fillet(3.0)

    # Minimalist rear hollowed pocket (saves material/print cost while keeping EVERY wall >= 3.2 mm!)
    rear_cav_pts = [
        (y_front + 7.5, 5.5),
        (y_peak + 1.5, z_peak - 5.5),
        (y_peak + 4.5, z_peak - 5.5),
        (y_back - 3.5, 8.0),
        (y_back - 3.5, 5.5),
    ]
    rear_cav = (
        cq.Workplane("YZ")
        .workplane(offset=-(wx / 2.0 - 3.8))
        .polyline(rear_cav_pts)
        .close()
        .extrude(wx - 7.6)
    )
    rear_exit = make_box(-(wx / 2.0 - 5.0), +(wx / 2.0 - 5.0), y_peak + 3.5, y_back + 2.0, 7.5, 22.0)
    body = body.cut(rear_cav).cut(rear_exit)

    # Bottom ballast coin/steel weight cavity (D26.0 x 4.5 mm centered under gravity hub Y_d=+7.0)
    ballast = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            ds["ballast_pocket_dia"] / 2.0,
            ds["ballast_pocket_depth_z"] + 0.10,
            cq.Vector(0.0, 7.0, -0.10),
            cq.Vector(0, 0, 1),
        )
    ])
    body = body.cut(ballast)

    # Precision 45-deg magnetic locating cradle island built in Screen-local frame & transformed cleanly!
    # In Screen-local coords (z=0 is z_deck):
    #   island stops at cradle_top_z_rel_deck (-0.21 mm -> 0.05 mm clear of 0.16 mm anti-rock feet!)
    bl_x = ds["cradle_boss_len_scr_x"]  # 41.60 mm
    bw_y = ds["cradle_boss_wid_scr_y"]  # 23.80 mm
    z_cradle_top = ds.get("cradle_top_z_rel_deck", -0.21)
    cradle_local = make_rounded_prism(bl_x, bw_y, -3.70, z_cradle_top, r=2.0)

    # STRICT ME-HC-1: cut ONLY 2 diagonal 5x3x1.5 mm magnet pockets at (-10.5,-8.5) & (+10.5,+8.5) (+0.30mm MJF)!
    ms = ds["magnet_size"]
    d_clr = ds.get("magnet_pocket_xy_clearance", 0.30)
    mx, my = ms[0] + d_clr, ms[1] + d_clr
    p_cut_local = None
    for cx, cy in ds["magnet_centers_screen_xy"]:
        pkt = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            z_cradle_top - 1.65, z_cradle_top + 0.30,
        )
        p_cut_local = pkt if p_cut_local is None else p_cut_local.union(pkt)

    cradle_world = (
        cradle_local
        .rotate((0, 0, 0), (0, 0, 1), -90.0)
        .rotate((0, 0, 0), (1, 0, 0), tilt)
        .translate((0.0, yc, zc))
    )
    p_cut_world = (
        p_cut_local
        .rotate((0, 0, 0), (0, 0, 1), -90.0)
        .rotate((0, 0, 0), (1, 0, 0), tilt)
        .translate((0.0, yc, zc))
    )

    stand = body.union(cradle_world).cut(p_cut_world)
    # Trim anything below Z=0 just in case
    stand = stand.intersect(make_box(-40.0, 40.0, -40.0, 50.0, 0.0, 60.0))
    return stand


# =============================================================================
# CHARGEDOCK v2.2 (FACE-UP BASE LEFT BAY + DOCKED DIRECT CHARGE + < 70 cm3!)
# =============================================================================

def build_charging_dock(p_base, p_scr, p_dock):
    """
    Desktop Dual-Bay Magnetic Charging Dock v2.2.1 (94.0 x 52.8 x 16.0 mm, < 70 cm3 freePrint!):
      - ChargeDock v2 PCB (80x26x1.6 mm) & 6x YTC1P pogo pins 100% ZERO CHANGE;
      - PCB cavity ceiling lowered to Z=2.00 mm (PCB Z=0.40..2.00 clamped by EVT_charging_dock_bottom_cover
        via 4x M2 screws) -> pogo free tip Z=13.50 mm vs bay_floor_z=12.85 mm -> Base compression 0.50 mm
        & Screen compression 0.49 mm (dead center of [0.40, 0.70] mm golden half-stroke!);
      - front_stop completely removed -> t=2.0 mm folded strap clears dock with 0.0000 mm3 clash;
      - Left Bay widened to 26.80 mm (+/-0.40 mm/side); 6x pogo bores widened to D1.85 mm;
      - 6x +0.30 mm magnet chutes open into recessed carrier channel for monolithic 6-pillar
        EVT_charging_dock_magnet_retainer (mechanically hard-stopping all 6 magnets flush to 0.45/0.50 mm skins).
    """
    dw, dh = p_dock["wid_y"], p_dock["h_z"]
    bay_z = p_dock["bay_floor_z"]  # 12.85 mm
    pcb_top = p_dock["pcb_z_max"]  # 2.00 mm
    x_min_d, x_max_d = p_dock["x_min"], p_dock["x_max"]  # -46.0, +48.0
    dl = x_max_d - x_min_d                               # 94.0 mm
    cx_d = (x_min_d + x_max_d) / 2.0                     # +1.00 mm

    dock = make_rounded_prism(dl, dw, 0.0, dh, r=4.0, cx=cx_d, cy=0.0)

    bx_pogo = p_dock["base_bay_pogo_center_xy"][0]  # -21.50
    sx, sy = p_dock["screen_bay_center_xy"]         # (+21.50, 0.0)

    # 1. Left Bay (widened to 26.80 mm: X in [-40.10,-13.30], Y in [-13.70,+26.40]; front_stop REMOVED!)
    lx0, lx1 = p_dock["left_bay_recess_x"]
    ly0, ly1 = p_dock["left_bay_recess_y"]
    left_rec = make_box(lx0, lx1, ly0, dw / 2.0 + 1.0, bay_z, dh + 0.5)
    front_strap = make_box(lx0 - 0.20, lx1 + 0.20, -dw / 2.0 - 1.0, ly0 + 0.10, bay_z, dh + 0.5)
    front_drape = make_box(lx0 + 1.20, lx1 - 1.20, -dw / 2.0 - 1.0, -17.80, 10.50, bay_z + 0.10)

    # ME-HC-4 LED1 low viewing bevel on +X rim of Left Bay (Y in [-2,+7], Z=14.50..16.50)
    lvy0, lvy1 = p_dock["left_bay_led_view_notch_y"]
    lvz = p_dock["left_bay_led_view_notch_z"]
    led_notch = make_box(lx1 - 0.50, lx1 + 3.20, lvy0, lvy1, lvz, dh + 0.5)

    # ME-HC-2 Anti-scratch optical lens recess (D8.00 x 0.50 mm at (-26.70, +7.80))
    orec = p_dock["left_bay_optical_recess"]
    ox, oy = orec["center_xy"]
    opt_recess = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            orec["dia"] / 2.0,
            orec["depth_z"] + 0.10,
            cq.Vector(ox, oy, bay_z - orec["depth_z"]),
            cq.Vector(0, 0, 1),
        )
    ])

    dock = dock.cut(left_rec).cut(front_strap).cut(front_drape).cut(led_notch).cut(opt_recess)

    # 2. Right Bay v2.2.1 (Screen v2.2.1 rotated +/-90 deg + shallow lip trenches floor Z=9.00)
    scr_rec = make_rounded_prism(
        p_dock["right_bay_recess_w_x"], p_dock["right_bay_recess_l_y"],
        bay_z, dh + 0.5, r=p_dock["right_bay_recess_corner_r"], cx=sx, cy=sy
    )
    ny0, ny1 = p_dock["right_bay_crown_notch_y"]
    nz0 = p_dock["right_bay_crown_notch_z_min"]
    nl0, nl1 = p_dock["right_bay_crown_notch_left_x"]
    nr0, nr1 = p_dock["right_bay_crown_notch_right_x"]
    notch_l = make_box(nl0, nl1, ny0, ny1, nz0, dh + 0.5)
    notch_r = make_box(nr0, nr1, ny0, ny1, nz0, dh + 0.5)

    t_in, t_out = p_dock["right_bay_skirt_trench_abs_x"]
    ty0, ty1 = p_dock["right_bay_skirt_trench_y"]
    tz0 = p_dock["right_bay_skirt_trench_floor_z"]
    for sgn in (-1.0, +1.0):
        x_in = sx + sgn * t_in
        x_out = sx + sgn * t_out
        trench = make_box(min(x_in, x_out), max(x_in, x_out), ty0, ty1, tz0, dh + 0.5)
        dock = dock.cut(trench)
    dock = dock.cut(scr_rec).cut(notch_l).cut(notch_r)

    # 3. Bottom PCB Cavity (ceiling Z=2.00 mm!) + center SMD comp cavity + rear USB-C slot
    pcb_cav = make_rounded_prism(p_dock["pcb_len_x"] + 0.6, p_dock["pcb_wid_y"] + 0.6, -0.1, pcb_top, r=0.25)
    comp_cav = make_box(-10.2, 10.2, -10.0, 13.3, pcb_top - 0.05, 6.00)
    usbc_slot = make_box(-5.2, 5.2, 12.0, dw / 2.0 + 1.0, 1.80, 6.00)
    dock = dock.cut(pcb_cav).cut(comp_cav).cut(usbc_slot)

    # 4. 6x Pogo bores (widened to D1.85 mm for MJF/SLA; flange seat starts at Z=1.80 mm!)
    for bay_x in (bx_pogo, sx):
        for py in (-4.0, 0.0, 4.0):
            guide = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(p_dock["pogo_hole_dia"] / 2.0, dh + 1.0, cq.Vector(bay_x, py, 0.0), cq.Vector(0, 0, 1))
            ])
            flange = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(p_dock["pogo_flange_hole_dia"] / 2.0, 2.40, cq.Vector(bay_x, py, 1.80), cq.Vector(0, 0, 1))
            ])
            dock = dock.cut(guide).cut(flange)

    # 5. Retainer spine & arm recess above PCB (Z=1.95..3.36 mm) + 6x +0.30 mm magnet chutes
    m_clr = p_dock.get("magnet_pocket_xy_clearance", 0.30)
    ret = p_dock["magnet_retainer"]
    rc = ret["dock_recess_xy_clearance"]
    z_ret0 = pcb_top - 0.05
    z_ret1 = ret["spine_z_max"] + 0.12

    # Spine recess along front edge (clear of LED1 at Y=-8.55 and pogos at Y in [-5.1,+5.1])
    sp_rec = make_box(
        ret["spine_x_range"][0] - rc, ret["spine_x_range"][1] + rc,
        ret["spine_y_range"][0] - rc, ret["spine_y_range"][1] + rc,
        z_ret0, z_ret1,
    )
    dock = dock.cut(sp_rec)

    lm = p_dock["left_bay_magnets"]
    lm_skin = lm["skin_z"]
    lmx = lm["size"][0] + m_clr
    lmy = lm["size"][1] + m_clr
    for m_xy in (lm["m1_prime_xy"], lm["m2_prime_xy"]):
        # Arm recess connecting spine to M1'/M2'
        arm_rec = make_box(
            m_xy[0] - lmx / 2.0, m_xy[0] + lmx / 2.0,
            ret["spine_y_range"][0] - rc, m_xy[1] + lmy / 2.0,
            z_ret0, z_ret1,
        )
        mp = make_box(
            m_xy[0] - lmx / 2.0, m_xy[0] + lmx / 2.0,
            m_xy[1] - lmy / 2.0, m_xy[1] + lmy / 2.0,
            z_ret0, bay_z - lm_skin,
        )
        dock = dock.cut(arm_rec).cut(mp)

    rm = p_dock["right_bay_magnets"]
    rm_skin = rm["skin_z"]
    rmx = rm["size"][0] + m_clr
    rmy = rm["size"][1] + m_clr
    # Two right side-arm recesses at X = sx +/- 8.50 running Y in [-13.15, +13.15]
    for ox_arm in (-8.50, +8.50):
        arm_rec = make_box(
            sx + ox_arm - rmx / 2.0, sx + ox_arm + rmx / 2.0,
            -10.50 - rmy / 2.0, 10.50 + rmy / 2.0,
            z_ret0, z_ret1,
        )
        dock = dock.cut(arm_rec)
    for ox_m, oy_m in rm["offsets_xy"]:
        mp = make_box(
            sx + ox_m - rmx / 2.0, sx + ox_m + rmx / 2.0,
            oy_m - rmy / 2.0, oy_m + rmy / 2.0,
            z_ret0, bay_z - rm_skin,
        )
        dock = dock.cut(mp)

    # 6. 4x M2 blind tap holes for EVT_charging_dock_bottom_cover (strictly outside PCB & trenches)
    bc = p_dock["bottom_cover"]
    for scx, scy in bc["screw_centers_xy"]:
        tap = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                bc["dock_tap_dia"] / 2.0,
                bc["dock_tap_depth_z"] + 0.10,
                cq.Vector(scx, scy, -0.10),
                cq.Vector(0, 0, 1),
            )
        ])
        dock = dock.cut(tap)

    return dock


def build_charging_dock_bottom_cover(p_dock):
    """
    EVT_charging_dock_bottom_cover (single watertight shell, comp==1):
      - Stiff 1.40 mm outer plinth plate (89.0 x 44.0 mm, Z=-1.40..-0.02 mm) +
        stepped 0.40 mm PCB clamping pad (79.6 x 25.6 mm, Z=-0.02..+0.38 mm -> 1.78 mm total under PCB rim!)
        with 0.15 mm center bottom-via relief;
      - 4x M2 countersunk screw holes clamping frozen ChargeDock PCB solidly at Z=0.40..2.00 mm.
    """
    bc = p_dock["bottom_cover"]
    plate = make_rounded_prism(
        bc["plate_len_x"], bc["plate_wid_y"],
        bc["plate_z_min"], bc["plate_z_max"],
        r=bc["plate_corner_r"], cx=bc["plate_cx"], cy=bc["plate_cy"],
    )
    clamp = make_rounded_prism(
        bc["pcb_clamp_len_x"], bc["pcb_clamp_wid_y"],
        bc["plate_z_max"] - 0.10, bc["pcb_clamp_z_max"],
        r=0.25, cx=0.0, cy=0.0,
    )
    cover = plate.union(clamp)

    # Center shallow relief keeping full perimeter clamping rail supporting all 4 edges of PCB
    relief = make_box(
        -bc["pcb_center_relief_len_x"] / 2.0, bc["pcb_center_relief_len_x"] / 2.0,
        -bc["pcb_center_relief_wid_y"] / 2.0, bc["pcb_center_relief_wid_y"] / 2.0,
        bc["pcb_clamp_z_max"] - bc["pcb_center_relief_depth_z"],
        bc["pcb_clamp_z_max"] + 0.10,
    )
    cover = cover.cut(relief)

    # 4x M2 clearance bores + flat countersinks from bottom face (Z = plate_z_min)
    for scx, scy in bc["screw_centers_xy"]:
        clr = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                bc["screw_clearance_dia"] / 2.0,
                (bc["plate_z_max"] - bc["plate_z_min"]) + 0.40,
                cq.Vector(scx, scy, bc["plate_z_min"] - 0.20),
                cq.Vector(0, 0, 1),
            )
        ])
        csk = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                bc["screw_head_dia"] / 2.0,
                bc["screw_csk_depth_z"] + 0.10,
                cq.Vector(scx, scy, bc["plate_z_min"] - 0.10),
                cq.Vector(0, 0, 1),
            )
        ])
        cover = cover.cut(clr).cut(csk)

    return cover


def build_charging_dock_magnet_retainer(p_dock):
    """
    EVT_charging_dock_magnet_retainer (monolithic 1-piece 6-pillar carrier, comp==1):
      - Drops into ChargeDock from bottom BEFORE PCB installation;
      - Rests cleanly on frozen PCB top (Z=2.04 mm, 0.04 mm B-Rep clear of Z=2.00 mm PCB) and
        mechanically hard-stops all 6 N52 magnets flush against their 0.45/0.50 mm bay skins
        (Z=9.36 mm Left / Z=9.31 mm Right -> zero possibility of gravity drop into PCB cavity!).
    """
    ret = p_dock["magnet_retainer"]
    lm = p_dock["left_bay_magnets"]
    rm = p_dock["right_bay_magnets"]
    sx = p_dock["screen_bay_center_xy"][0]

    z0 = ret["z_min"]          # 2.04 mm
    z1 = ret["spine_z_max"]    # 3.24 mm
    px, py = ret["pillar_xy"]  # 3.00 x 5.00 mm

    # Front spine bar linking Left and Right bays (clear of LED1 at Y=-8.55 and all pogos)
    frame = make_box(
        ret["spine_x_range"][0], ret["spine_x_range"][1],
        ret["spine_y_range"][0], ret["spine_y_range"][1],
        z0, z1,
    )

    # Left 2x arms + pillars (M1' & M2' to Z=9.36 mm)
    for m_xy in (lm["m1_prime_xy"], lm["m2_prime_xy"]):
        arm = make_box(
            m_xy[0] - px / 2.0, m_xy[0] + px / 2.0,
            ret["spine_y_range"][0], m_xy[1] + py / 2.0,
            z0, z1,
        )
        pillar = make_box(
            m_xy[0] - px / 2.0, m_xy[0] + px / 2.0,
            m_xy[1] - py / 2.0, m_xy[1] + py / 2.0,
            z0, ret["left_pillar_z_max"],
        )
        frame = frame.union(arm).union(pillar)

    # Right 2x side arms + 4x pillars (to Z=9.31 mm)
    for ox_arm in (-8.50, +8.50):
        arm = make_box(
            sx + ox_arm - px / 2.0, sx + ox_arm + px / 2.0,
            -10.50 - py / 2.0, 10.50 + py / 2.0,
            z0, z1,
        )
        frame = frame.union(arm)
    for ox_m, oy_m in rm["offsets_xy"]:
        pillar = make_box(
            sx + ox_m - px / 2.0, sx + ox_m + px / 2.0,
            oy_m - py / 2.0, oy_m + py / 2.0,
            z0, ret["right_pillar_z_max"],
        )
        frame = frame.union(pillar)

    return frame


# =============================================================================
# INTERNAL REFERENCE SOLIDS (BASE v2.2 + SCREEN v2.2 + ACCESSORIES + DOCK v2.2)
# =============================================================================

def build_screen_v2_pcb_solid(p_base, p_scr):
    """Exact L-shaped 4-layer 0.80 mm Screen v2 PCB solid (100% zero-change outline)."""
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]
    pcb = p_scr["pcb"]
    mw, br, ec = pcb["main_wing"], pcb["side_bridge"], pcb["ec06_cutout"]
    z0, z1 = z_deck + pcb["z_local_min"], z_deck + pcb["z_local_max"]

    wing = make_box(mw["x_min"], mw["x_max"], mw["y_min"], mw["y_max"], z0, z1)
    bridge = make_box(br["x_min"], br["x_max"], br["y_min"], br["y_max"], z0, z1)
    board = wing.union(bridge)

    cut_ec = make_box(ec["x_min"], ec["x_max"], ec["y_min"], ec["y_max"] + 0.5, z0 - 0.2, z1 + 0.2)
    board = board.cut(cut_ec)

    sc = p_scr["screws_m14"]
    for sx, sy in sc["pcb_centers_xy"]:
        nh = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(sc["clearance_dia"] / 2.0, pcb["thick_z"] + 0.4, cq.Vector(sx, sy, z0 - 0.2), cq.Vector(0, 0, 1))
        ])
        board = board.cut(nh)
    return board


def build_internal_reference_solids(p_base, p_scr, p_dock, p_acc=None):
    """Exact 3D solids for ALL Base v2.2, Screen v2.2, Accessories, and ChargeDock v2.2 components."""
    solids = {}
    if p_acc is None:
        p_acc = PARAMS["accessories"]

    # --- BASE v2.2 INTERNALS ---
    mp = p_base["main_pcb"]
    base_pcb = make_rounded_prism(
        mp["len_x"], mp["wid_y"], mp["z_min"], mp["z_max"], r=0.8,
        cx=(mp["x_min"] + mp["x_max"]) / 2.0, cy=(mp["y_min"] + mp["y_max"]) / 2.0
    )
    for sx, sy in p_base["screws_m14"]["centers_xy"]:
        nh = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                p_base["screws_m14"]["pcb_keepout_dia"] / 2.0,
                mp["thick_z"] + 0.4,
                cq.Vector(sx, sy, mp["z_min"] - 0.2),
                cq.Vector(0, 0, 1),
            )
        ])
        base_pcb = base_pcb.cut(nh)
    solids["base_main_pcb"] = base_pcb

    mot = p_base["motor_0827"]
    solids["base_motor_0827"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(mot["dia"] / 2.0, mot["thick_z"], cq.Vector(mot["center_xy"][0], mot["center_xy"][1], mot["z_min"]), cq.Vector(0, 0, 1))
    ])

    e73 = p_base["e73_module"]
    solids["base_e73"] = make_box(e73["x_min"], e73["x_max"], e73["y_min"], e73["y_max"], e73["z_min"], e73["z_max"])

    b5 = p_base["battery_501420"]
    solids["base_battery_501420"] = make_box(b5["x_min"], b5["x_max"], b5["y_min"], b5["y_max"], b5["z_min"], b5["z_max"])
    b4 = p_base["battery_401420"]
    solids["base_battery_401420"] = make_box(b4["x_min"], b4["x_max"], b4["y_min"], b4["y_max"], b4["z_min"], b4["z_max"])

    osb = p_base["optical_subboard"]
    opt_pcb = make_box(osb["x_min"], osb["x_max"], osb["y_min"], osb["y_max"], osb["z_min"], osb["z_max"])
    slot = make_box(
        osb["center_xy"][0] - osb["thermal_slot_l"] / 2.0,
        osb["center_xy"][0] + osb["thermal_slot_l"] / 2.0,
        osb["thermal_slot_y"] - osb["thermal_slot_w"] / 2.0,
        osb["thermal_slot_y"] + osb["thermal_slot_w"] / 2.0,
        osb["z_min"] - 0.1, osb["z_max"] + 0.1,
    )
    solids["base_opt_pcb"] = opt_pcb.cut(slot)
    fx, fy = osb["fpc_center_xy"]
    fsx, fsy = osb["fpc_size_xy"]
    solids["base_opt_fpc"] = make_box(
        fx - fsx / 2.0, fx + fsx / 2.0, fy - fsy / 2.0, fy + fsy / 2.0,
        osb["fpc_top_z_min"], osb["fpc_top_z_max"]
    )

    em_s = osb["em7028_size"]
    solids["base_em7028"] = make_box(-em_s[0] / 2.0, em_s[0] / 2.0, -em_s[1] / 2.0, em_s[1] / 2.0, osb["em7028_z_min"], osb["em7028_z_max"])
    tx, ty = osb["tmp117_xy"]
    ts = osb["tmp117_size"]
    solids["base_tmp117"] = make_box(tx - ts[0] / 2.0, tx + ts[0] / 2.0, ty - ts[1] / 2.0, ty + ts[1] / 2.0, osb["z_min"] - ts[2], osb["z_min"])

    opt = p_base["optical_window"]
    lens_z0 = opt.get("lens_z_min", -opt["lens_protrusion_z"])
    lens_z1 = opt.get("lens_z_max", opt.get("recess_depth_z", 0.40))
    solids["base_optical_lens"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            opt["lens_dia"] / 2.0,
            lens_z1 - lens_z0,
            cq.Vector(opt["center_xy"][0], opt["center_xy"][1], lens_z0),
            cq.Vector(0, 0, 1),
        )
    ])

    # Base top 4 docking magnets (Z=7.10..8.10)
    m = p_base["magnets"]
    m_solids = [make_box(cx - m["size"][0] / 2.0, cx + m["size"][0] / 2.0, cy - m["size"][1] / 2.0, cy + m["size"][1] / 2.0, m["z_min"], m["z_max"]) for cx, cy in m["centers_xy"]]
    bm = m_solids[0]
    for s in m_solids[1:]:
        bm = bm.union(s)
    solids["base_magnets"] = bm

    # Base bottom 2 charging magnets M1/M2 (Z=0.45..1.45)
    cm = p_base["charge_magnets_bottom"]
    cm_list = [make_box(cx - cm["size"][0] / 2.0, cx + cm["size"][0] / 2.0, cy - cm["size"][1] / 2.0, cy + cm["size"][1] / 2.0, cm["z_min"], cm["z_max"]) for cx, cy in cm["centers_xy"]]
    bcm = cm_list[0].union(cm_list[1])
    solids["base_charge_magnets"] = bcm

    # Base bottom A-4.0 contacts P1/P2/P3 (Z=0.15..1.65 mm max height so P1 clears OptSub Z=2.01!)
    c3 = p_base["contacts_a40"]
    c3_list = [
        cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                c3["dia"] / 2.0,
                c3["p1_max_assembly_z"] - c3["z_min"],
                cq.Vector(cx, cy, c3["z_min"]),
                cq.Vector(0, 0, 1),
            )
        ])
        for cx, cy in c3["centers_xy"]
    ]
    bc3 = c3_list[0].union(c3_list[1]).union(c3_list[2])
    solids["base_contacts_a40"] = bc3

    # Base M1.4 x 5 mm screws (head Z=0.25..1.00, shaft Z=1.00..6.00)
    sc_b = p_base["screws_m14"]
    b_sc_list = []
    for cx, cy in sc_b["centers_xy"]:
        hd = cq.Workplane("XY").newObject([cq.Solid.makeCylinder(1.30, 0.70, cq.Vector(cx, cy, 0.30), cq.Vector(0, 0, 1))])
        sh = cq.Workplane("XY").newObject([cq.Solid.makeCylinder(0.60, 5.00, cq.Vector(cx, cy, 1.00), cq.Vector(0, 0, 1))])
        b_sc_list.append(hd.union(sh))
    bsc = b_sc_list[0]
    for s in b_sc_list[1:]:
        bsc = bsc.union(s)
    solids["base_screws_m14"] = bsc

    # Standard 22 mm watch spring bars (D1.50 x 21.80 barrel + D0.80 x 24.00 coaxial tips seated in D0.98x1.00 blind sockets!)
    lug = p_base["whoop_lug"]
    bar_len = lug.get("spring_bar_barrel_len_y", 21.80)
    tip_dia = lug.get("spring_bar_tip_dia", 0.80)
    tip_span = lug["cheek_y_inner"] * 2.0 + 2.0 * (lug["blind_socket_depth_y"] - 0.10)  # 24.20 mm (0.10 mm clear of socket floor)
    bars = []
    for sx in (-1.0, +1.0):
        barrel = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(lug["pin_dia"] / 2.0, bar_len, cq.Vector(sx * lug["pin_x"], -bar_len / 2.0, lug["pin_z"]), cq.Vector(0, 1, 0))
        ])
        tips = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(tip_dia / 2.0, tip_span, cq.Vector(sx * lug["pin_x"], -tip_span / 2.0, lug["pin_z"]), cq.Vector(0, 1, 0))
        ])
        bars.append(barrel.union(tips))
    solids["base_whoop_pins"] = bars[0].union(bars[1])

    # --- SCREEN v2.2.1 INTERNALS ---
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 8.90 mm

    sm = p_scr["magnets"]
    sm_list = [make_box(cx - sm["size"][0] / 2.0, cx + sm["size"][0] / 2.0, cy - sm["size"][1] / 2.0, cy + sm["size"][1] / 2.0, z_deck + sm["z_local_min"], z_deck + sm["z_local_max"]) for cx, cy in sm["centers_xy"]]
    sm_u = sm_list[0]
    for s in sm_list[1:]:
        sm_u = sm_u.union(s)
    solids["screen_magnets"] = sm_u

    # 2x 3.0x2.0x1.0 mm Hall trigger magnets at (0, +/-8.50)
    hm = p_scr["hall_trigger_magnets"]
    hm_list = [make_box(cx - hm["size"][0] / 2.0, cx + hm["size"][0] / 2.0, cy - hm["size"][1] / 2.0, cy + hm["size"][1] / 2.0, z_deck + hm["z_local_min"], z_deck + hm["z_local_max"]) for cx, cy in hm["centers_xy"]]
    solids["screen_hall_trigger_magnets"] = hm_list[0].union(hm_list[1])

    # 4x D2.0x3.0 mm adhesive-retained ball plungers (Golomb asymmetric P+=[0,+7.2], P-=[+2.0,+5.6], Z=8.15, |Y| in [13.16, 16.16])
    pl = p_scr["plunger"]
    y_pl_nose = pl["stop_abs_y"] + 0.01  # 13.16 mm (0.01 mm B-Rep clear off 13.15 stop plane)
    pl_list = []
    for sgn, side_pxs in ((+1.0, pl.get("xs_pos_y", pl["xs"])), (-1.0, pl.get("xs_neg_y", pl["xs"]))):
        for px in side_pxs:
            cyl = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(
                    pl["body_dia"] / 2.0,
                    pl["body_len"],
                    cq.Vector(px, sgn * y_pl_nose, pl["z_rel_base"]),
                    cq.Vector(0, sgn, 0),
                )
            ])
            pl_list.append(cyl)
    pl_u = pl_list[0]
    for s in pl_list[1:]:
        pl_u = pl_u.union(s)
    solids["screen_plungers_4x"] = pl_u

    solids["screen_pcb"] = build_screen_v2_pcb_solid(p_base, p_scr)

    sf = p_scr["sf32lb52_mod"]
    solids["screen_sf32lb52"] = make_box(sf["x_min"], sf["x_max"], sf["y_min"], sf["y_max"], z_deck + sf["z_local_min"], z_deck + sf["z_local_max"])

    smot = p_scr["motor_0827"]
    solids["screen_motor_0827"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(smot["dia"] / 2.0, smot["thick_z"], cq.Vector(smot["center_xy"][0], smot["center_xy"][1], z_deck + smot["z_local_min"]), cq.Vector(0, 0, 1))
    ])

    cr = p_scr["crown_ec06"]
    solids["screen_crown_ec06"] = make_box(
        cr["body_x_range"][0], cr["body_x_range"][1],
        cr["body_y_range"][0], cr["body_y_range"][1],
        z_deck + cr["body_z_local_range"][0], z_deck + cr["body_z_local_range"][1],
    )
    solids["screen_crown_cap"] = build_screen_v2_crown_cap(p_base, p_scr)

    sb = p_scr["side_button"]
    solids["screen_side_switch"] = make_box(
        sb["switch_x_range"][0], sb["switch_x_range"][1],
        sb["switch_y_range"][0], sb["switch_y_range"][1],
        z_deck + sb["switch_z_local_range"][0], z_deck + sb["switch_z_local_range"][1],
    )
    solids["screen_side_button"] = build_screen_v2_side_button(p_base, p_scr)

    bat = p_scr["battery_502030"]
    solids["screen_battery_502030"] = make_box(bat["x_min"], bat["x_max"], bat["y_min"], bat["y_max"], z_deck + bat["z_local_min"], z_deck + bat["z_local_max"])

    spk = p_scr["speaker_1506"]
    solids["screen_speaker_1506"] = make_box(spk["x_min"], spk["x_max"], spk["y_min"], spk["y_max"], z_deck + spk["z_local_min"], z_deck + spk["z_local_max"])

    hl = p_scr["hall_3d_tmag5273"]
    solids["screen_hall_tmag5273"] = make_box(
        hl["center_xy"][0] - hl["size"][0] / 2.0, hl["center_xy"][0] + hl["size"][0] / 2.0,
        hl["center_xy"][1] - hl["size"][1] / 2.0, hl["center_xy"][1] + hl["size"][1] / 2.0,
        z_deck + hl["z_local_min"], z_deck + hl["z_local_max"],
    )
    als = p_scr["als_ltr329"]
    solids["screen_als_ltr329"] = make_box(
        als["sensor_xy"][0] - als["sensor_size"][0] / 2.0, als["sensor_xy"][0] + als["sensor_size"][0] / 2.0,
        als["sensor_xy"][1] - als["sensor_size"][1] / 2.0, als["sensor_xy"][1] + als["sensor_size"][1] / 2.0,
        z_deck + als["sensor_z_local_range"][0], z_deck + als["sensor_z_local_range"][1],
    )
    solids["screen_als_lightpipe"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            als["light_pipe_rod_dia"] / 2.0,
            als["light_pipe_z_local_range"][1] - als["light_pipe_z_local_range"][0],
            cq.Vector(als["light_pipe_xy"][0], als["light_pipe_xy"][1], z_deck + als["light_pipe_z_local_range"][0]),
            cq.Vector(0, 0, 1),
        )
    ])
    mic = p_scr["mic_spu0410"]
    solids["screen_mic_spu0410"] = make_box(
        mic["sensor_xy"][0] - mic["sensor_size"][0] / 2.0, mic["sensor_xy"][0] + mic["sensor_size"][0] / 2.0,
        mic["sensor_xy"][1] - mic["sensor_size"][1] / 2.0, mic["sensor_xy"][1] + mic["sensor_size"][1] / 2.0,
        z_deck + mic["sensor_z_local_range"][0], z_deck + mic["sensor_z_local_range"][1],
    )

    am = p_scr["amoled_185"]
    solids["screen_amoled_185"] = make_rounded_prism(am["len_x"], am["wid_y"], z_deck + am["z_local_min"], z_deck + am["z_local_max"], r=2.8)

    bw_well = p_scr["dummy_ballast_well"]
    solids["p0_32g_coin_ballast"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(12.50, 6.50, cq.Vector(0.0, 0.0, z_deck + bw_well["floor_z_local"] + 0.05), cq.Vector(0, 0, 1))
    ])

    # --- ACCESSORY MAGNET SOLIDS (ME-HC-1: ONLY 2 DIAGONAL MAGNETS EACH!) ---
    fc = p_acc["flat_back_cover"]
    fms = fc["magnet_size"]
    fc_mags = [
        make_box(cx - fms[0] / 2.0, cx + fms[0] / 2.0, cy - fms[1] / 2.0, cy + fms[1] / 2.0, fc["thick_z"] - fms[2] - 0.05, fc["thick_z"] - 0.05)
        for cx, cy in fc["magnet_centers_xy"]
    ]
    solids["flat_cover_magnets_2x"] = fc_mags[0].union(fc_mags[1])

    ds = p_acc["desk_stand_45deg"]
    dms = ds["magnet_size"]
    z_ct = ds.get("cradle_top_z_rel_deck", -0.21)
    ds_mags_local = [
        make_box(cx - dms[0] / 2.0, cx + dms[0] / 2.0, cy - dms[1] / 2.0, cy + dms[1] / 2.0, z_ct - dms[2] - 0.05, z_ct - 0.05)
        for cx, cy in ds["magnet_centers_screen_xy"]
    ]
    solids["desk_stand_magnets_2x"] = (
        ds_mags_local[0].union(ds_mags_local[1])
        .rotate((0, 0, 0), (0, 0, 1), -90.0)
        .rotate((0, 0, 0), (1, 0, 0), ds["tilt_deg"])
        .translate((0.0, ds["cradle_center_yz"][0], ds["cradle_center_yz"][1]))
    )

    # --- CHARGEDOCK v2.2 INTERNALS (UNCHANGED 80x26 PCB + 2x LEFT M1'/M2' + 4x RIGHT MAGNETS) ---
    solids["dock_pcb"] = make_box(-p_dock["pcb_len_x"] / 2.0, p_dock["pcb_len_x"] / 2.0, -p_dock["pcb_wid_y"] / 2.0, p_dock["pcb_wid_y"] / 2.0, p_dock["pcb_z_min"], p_dock["pcb_z_max"])
    solids["dock_usbc6p"] = make_box(-4.47, 4.47, 6.2, 13.0, p_dock["pcb_z_max"], p_dock["pcb_z_max"] + 3.26)

    lm = p_dock["left_bay_magnets"]
    rm = p_dock["right_bay_magnets"]
    sx_dock = p_dock["screen_bay_center_xy"][0]
    dm_list = []
    for m_xy in (lm["m1_prime_xy"], lm["m2_prime_xy"]):
        dm_list.append(make_box(
            m_xy[0] - lm["size"][0] / 2.0, m_xy[0] + lm["size"][0] / 2.0,
            m_xy[1] - lm["size"][1] / 2.0, m_xy[1] + lm["size"][1] / 2.0,
            lm["z_min"], lm["z_max"],
        ))
    for ox_m, oy_m in rm["offsets_xy"]:
        dm_list.append(make_box(
            sx_dock + ox_m - rm["size"][0] / 2.0, sx_dock + ox_m + rm["size"][0] / 2.0,
            oy_m - rm["size"][1] / 2.0, oy_m + rm["size"][1] / 2.0,
            rm["z_min"], rm["z_max"],
        ))
    dm_u = dm_list[0]
    for s in dm_list[1:]:
        dm_u = dm_u.union(s)
    solids["dock_magnets"] = dm_u

    return solids


def export_part(wp, name):
    stl_path = OUT_STL / f"{name}.stl"
    step_path = OUT_STEP / f"{name}.step"
    cq.exporters.export(wp, str(stl_path), exportType="STL", tolerance=0.02, angularTolerance=0.1)
    cq.exporters.export(wp, str(step_path), exportType="STEP")
    bb = wp.val().BoundingBox()
    print(f"  [OK] {name:34s} | vol={wp.val().Volume():8.1f} mm3 ({wp.val().Volume()/1000.0:5.2f} cm3) | bbox=({bb.xlen:.2f} x {bb.ylen:.2f} x {bb.zlen:.2f}) mm")


def main():
    parser = argparse.ArgumentParser(description="Generate Dyad Band v2.2 (Arch 1) Mechanical CAD exports.")
    parser.add_argument("--keep-v21-dock", action="store_true", help="Do not remove retired v21 dock STL/STEP.")
    args = parser.parse_args()

    p_base, p_scr, p_acc, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["accessories"], PARAMS["dock"]
    print(f"=== Generating Dyad Band Mechanical CAD ({PARAMS['version']}) ===")
    print("  [PROTECT] 4 PCB DXFs under mechanical/exports/dxf/ are 100% FROZEN and NOT touched!")

    # Cleanly retire legacy v21 dock, standalone baffle & obsolete 016/018/020 P0 gap dummies if present
    retired_list = [
        OUT_STL / "EVT_optical_baffle_em7028.stl",
        OUT_STEP / "EVT_optical_baffle_em7028.step",
        OUT_STL / "P0_screen_v2_dummy_gap016.stl",
        OUT_STEP / "P0_screen_v2_dummy_gap016.step",
        OUT_STL / "P0_screen_v2_dummy_gap018.stl",
        OUT_STEP / "P0_screen_v2_dummy_gap018.step",
        OUT_STL / "P0_screen_v2_dummy_gap020.stl",
        OUT_STEP / "P0_screen_v2_dummy_gap020.step",
    ]
    if not args.keep_v21_dock:
        retired_list.extend([
            OUT_STL / "EVT_charging_dock_dual_v21.stl",
            OUT_STEP / "EVT_charging_dock_dual_v21.step",
        ])
    for retired in retired_list:
        if retired.exists():
            retired.unlink()
            print(f"  [RETIRED] Removed legacy {retired.name}")

    # 1. Base v2.2.1-WHOOP (3 parts: P0 dummy + EVT top + EVT bottom w/ integrated baffle)
    base_dummy = build_base_dummy(p_base)
    base_top, base_bot = build_base_evt_shells(p_base)
    export_part(base_dummy, "P0_base_dummy")
    export_part(base_top, "EVT_base_top_shell")
    export_part(base_bot, "EVT_base_bottom_shell")

    # 2. Screen v2.2.1 Arch1 Plan I (3x P0 dummies: gap015/025/035 + 4x EVT parts)
    for delta in p_scr["rail_tongue"]["p0_delta_variants_mm"]:
        g_wall = round(p_scr["rail_tongue"]["g_wall"] + delta, 2)
        tag = f"P0_screen_v2_dummy_gap{int(round(g_wall * 100)):03d}"
        s = build_screen_v2_shell(p_base, p_scr, delta_mm=delta, dummy=True)
        export_part(s, tag)

    scr_back, scr_bezel = build_screen_v2_shell(p_base, p_scr, delta_mm=0.0, dummy=False)
    crown_cap = build_screen_v2_crown_cap(p_base, p_scr)
    side_btn = build_screen_v2_side_button(p_base, p_scr)
    export_part(scr_back, "EVT_screen_v2_back_shell")
    export_part(scr_bezel, "EVT_screen_v2_front_bezel")
    export_part(crown_cap, "EVT_screen_v2_crown_cap")
    export_part(side_btn, "EVT_screen_v2_side_button")

    # 3. Two ME-HC-1 Compliant Accessories
    flat_cover = build_screen_flat_back_cover(p_acc)
    desk_stand = build_screen_desk_stand_45deg(p_base, p_scr, p_acc)
    export_part(flat_cover, "EVT_screen_flat_back_cover")
    export_part(desk_stand, "EVT_screen_desk_stand_45deg")

    # 4. ChargeDock v2.2.1 (body < 70 cm3 + stiff PCB bottom cover + monolithic 6-pillar magnet retainer)
    dock = build_charging_dock(p_base, p_scr, p_dock)
    dock_bot_cover = build_charging_dock_bottom_cover(p_dock)
    dock_mag_retainer = build_charging_dock_magnet_retainer(p_dock)
    export_part(dock, "EVT_charging_dock_dual_v22")
    export_part(dock_bot_cover, "EVT_charging_dock_bottom_cover")
    export_part(dock_mag_retainer, "EVT_charging_dock_magnet_retainer")

    # 5. Full Docked Assembly STEP
    internals = build_internal_reference_solids(p_base, p_scr, p_dock, p_acc)
    assy = cq.Assembly(name="Dyad_V2_2_Arch1_Full_Assembly")
    assy.add(base_top, name="EVT_base_top_shell", color=cq.Color(0.15, 0.17, 0.20, 0.70))
    assy.add(base_bot, name="EVT_base_bottom_shell", color=cq.Color(0.20, 0.22, 0.26, 0.75))
    assy.add(scr_back, name="EVT_screen_v2_back_shell", color=cq.Color(0.22, 0.28, 0.36, 0.60))
    assy.add(scr_bezel, name="EVT_screen_v2_front_bezel", color=cq.Color(0.10, 0.12, 0.15, 0.85))
    assy.add(crown_cap, name="EVT_screen_v2_crown_cap", color=cq.Color(0.75, 0.77, 0.80, 1.0))
    assy.add(side_btn, name="EVT_screen_v2_side_button", color=cq.Color(0.18, 0.20, 0.24, 1.0))
    for k in (
        "base_main_pcb", "base_motor_0827", "base_e73", "base_battery_501420",
        "base_opt_pcb", "base_opt_fpc", "base_em7028", "base_tmp117", "base_optical_lens",
        "base_magnets", "base_charge_magnets", "base_contacts_a40", "base_screws_m14", "base_whoop_pins",
        "screen_magnets", "screen_hall_trigger_magnets", "screen_plungers_4x",
        "screen_pcb", "screen_sf32lb52", "screen_motor_0827",
        "screen_crown_ec06", "screen_side_switch", "screen_battery_502030",
        "screen_speaker_1506", "screen_hall_tmag5273", "screen_als_ltr329",
        "screen_als_lightpipe", "screen_mic_spu0410", "screen_amoled_185",
    ):
        assy.add(internals[k], name=k)
    assy.save(str(OUT_STEP / "Dyad_V2_2_Arch1_Full_Assembly.step"))
    assy.save(str(OUT_STEP / "Dyad_V2_Full_Assembly.step"))
    # Retire old v2.1 full assembly step if present to keep exports clean
    old_assy = OUT_STEP / "Dyad_V2_1_ScreenV2_Full_Assembly.step"
    if old_assy.exists():
        old_assy.unlink()
    print("  [OK] Dyad_V2_2_Arch1_Full_Assembly.step (+ Dyad_V2_Full_Assembly.step) exported")


if __name__ == "__main__":
    main()
