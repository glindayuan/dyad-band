#!/usr/bin/env python3
"""
Dyad V2.1 Mechanical CAD Generator (CPL-01-v2.1-ScreenV2-PlanB · 9.40mm Full-Voice Watch Screen + ChargeDock v2.1)

STRICT ZERO-CHANGE GUARANTEE:
  - Wrist Base (42.4 x 26.0 x 9.40 mm, 49.3 mm WHOOP lugs, dovetail groove, detent dimples, 4x 5x3x1.0mm N52,
    Base_Main v3 & Base_OptSub v3): 100% IDENTICAL geometry & byte-level zero regression!
  - ChargeDock v2 PCB (80 x 26 x 1.6 mm), 8x 5x3x3.0mm N52 magnets, 6x YTC1P pogo pins, and Left Bay (Base slot):
    100% ZERO CHANGE!

NEW IN SCREEN v2 (Plan B · 9.40 mm Long-Battery Full-Voice Smartwatch) & ChargeDock v2.1:
  1. Screen v2 Shell (49.80 x 40.00 x 9.40 mm, Plan-C conceals lugs, docked total 18.88 mm <= 18.90 mm):
     - 5 Pure Screen-Side Reinforcements (zero Base modification):
       (1) Full-length 3.40 mm thickened streamlined skirt (|Y| in [13.18, 16.58], X in [-21.2,+21.2], Z_base in [2.30,9.48]),
           strictly |Y|>=13.18 for Z_base<5.55 to clear WHOOP lugs, fully concealing D2.5x3.5mm plungers inside;
       (2) Optimized non-uniform dovetail tooth (g_wall=0.18, g_norm=0.15, g_tip=0.12mm -> neck 0.846mm, undercut 0.248mm);
       (3) Tightened 0.08 mm Z air gap + 4x 0.05 mm anti-rocking micro-feet at (+/-18.0, +/-11.5);
       (4) Thickened 4x 5.0x3.0x1.5 mm N52 magnets (0.40 mm bottom skin);
       (5) Upgraded 6-9 N/pc ball plungers + 32g ballast P0 dummy validation kit (gap016 / gap018 / gap020).
     - Internal 9.40 mm precision stackup (100% synced with hw-bot):
       * Z' in [0.00, 1.95]: bottom floor + 4x 5x3x1.5mm N52 + 3-Pin flush contacts + Y=0 wire channel
       * Z' in [2.05, 4.85]: SF32LB52-MOD rot90 (18x27.9x2.3mm, -Y antenna) + 0827 motor (-18.6,+14.0)
         + 2 o'clock EC06 mechanical crown (-9.5,+20.0,Z'=3.8) + 4 o'clock captive side button (+3.5,+20.0,Z'=3.8)
       * Z' in [4.85, 5.65]: L-shaped 4L 0.80mm PCB (45.3x35.8mm bbox) + 3x PCB M1.4 screws (+21.0,+16.5),
         (-5.2,+16.5), (-13.2,+11.8) + 1x enclosure screw (+21.0,-16.5) + 2x metal-free PA12 snap tabs (-X/-Y)
       * Z' in [5.65, 7.20]: Top L1 (TMAG5273A1 3D Hall @ (-10.5,+8.5), LTR-329ALS-01 @ (-21.4,0.0) under
         12 o'clock D1.50mm flush PMMA light pipe @ (-22.2,0.0), SPU0410HR5H mic @ (-20.8,+5.5) w/ 12 o'clock port)
       * +X PCB-cutout full-depth battery bay (X in [-4.2,+17.0], Z' in [2.05,7.60]): 502030+1S PCM (250mAh) + 0.35mm foam
       * +X 6 o'clock 1506 speaker (X in [+17.6,+23.6], Z' in [2.05,5.55] 3.5mm sealed back chamber + 3x side slots)
       * Z' in [7.60, 9.40]: 1.85" AMOLED ZC-A1D85W-010 (41.5x35.1x1.70mm) in 1.80mm recess (0.10mm protective lip)
  2. ChargeDock v2.1 Expanded Shell (94.0 x 52.8 x 16.0 mm):
     - Right bay widened 34.4 -> 40.8 mm (X in [+1.1, +41.9]) with symmetric 0/180-deg crown notches,
       +2 mm right outer wall expansion (X_max=+48.0), 10.00 mm dual-charging gap to Left Bay Base (>=9.5mm).
"""

import argparse
import json
import math
from pathlib import Path

import cadquery as cq
import ezdxf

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


# =============================================================================
# FROZEN BASE GEOMETRY (100% UNCHANGED FROM CPL-01-v2.0-Frozen!)
# =============================================================================

def make_dovetail_and_detent_cutters(p_base):
    """
    Build symmetric 30-deg hidden dovetail groove cutters at Z=7.40mm AND separate conical
    ball-plunger detent dimples on the flat vertical side wall at Z=4.55mm (Y=+/-13.0mm).
    """
    bw = p_base["body_wid_y"] / 2.0
    bl = p_base["body_len_x"]
    dt = p_base["dovetail"]
    zc = dt["z_center"]
    hm = dt["mouth_h"] / 2.0
    dy = dt["depth_y"]
    ang = math.radians(dt["angle_deg"])
    hr = hm + dy * math.tan(ang)

    dimp = p_base["detent_dimple"]

    cutters = []
    for sign in (+1.0, -1.0):
        y_out = sign * (bw + 0.5)
        y_mouth = sign * bw
        y_root = sign * (bw - dy)
        pts = [
            (y_out, zc - hm),
            (y_mouth, zc - hm),
            (y_root, zc - hr),
            (y_root, zc + hr),
            (y_mouth, zc + hm),
            (y_out, zc + hm),
        ]
        groove = (
            cq.Workplane("YZ")
            .workplane(offset=-(bl / 2.0 + 0.6))
            .polyline(pts)
            .close()
            .extrude(bl + 1.2)
        )
        cutters.append(groove)

        r_dimp = dimp["dia"] / 2.0
        d_dimp = dimp["depth_y"]
        dir_inward = cq.Vector(0, -sign, 0)
        base_pt = cq.Vector(dimp["x"], sign * (bw + 0.15), dimp["z"])
        cone_solid = cq.Solid.makeCone(
            r_dimp + 0.10, 0.20, d_dimp + 0.15, base_pt, dir_inward
        )
        cutters.append(cq.Workplane("XY").newObject([cone_solid]))

    res = cutters[0]
    for c in cutters[1:]:
        res = res.union(c)
    return res


def make_waist_and_top_bevel_cutters(p_base):
    """
    Skin-contour lower waist chamfer along +/-Y long edges (Z=0..2.10mm, 30 deg from vertical, tuck 1.212mm)
    plus crisp 0.40mm top edge bevel -> ~6.90mm visible straight vertical side wall!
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
            pts_top = [
                (sign * (bw + 1.0), bh + 0.5),
                (sign * (bw - tc), bh + 0.5),
                (sign * (bw - tc), bh),
                (sign * bw, bh - tc),
                (sign * (bw + 1.0), bh - tc),
            ]
            c_top = (
                cq.Workplane("YZ")
                .workplane(offset=-(bl / 2.0 + 1.0))
                .polyline(pts_top)
                .close()
                .extrude(bl + 2.0)
            )
            cutters.append(c_top)

    res = cutters[0]
    for c in cutters[1:]:
        res = res.union(c)
    return res


def build_base_outer_envelope(p_base):
    """Complete outer solid of Base v2.0 enclosure (100% FROZEN)."""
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

    body = body.cut(make_dovetail_and_detent_cutters(p_base))

    for sx in (-1.0, +1.0):
        pin_hole = cq.Solid.makeCylinder(
            lug["pin_hole_dia"] / 2.0,
            bw + 2.0,
            cq.Vector(sx * lug["pin_x"], -(bw / 2.0 + 1.0), lug["pin_z"]),
            cq.Vector(0, 1, 0),
        )
        body = body.cut(cq.Workplane("XY").newObject([pin_hole]))

    return body


def build_base_dummy(p_base):
    """P0 Base Dummy (100% FROZEN)."""
    body = build_base_outer_envelope(p_base)

    cav = make_rounded_prism(34.0, 21.0, -0.1, 7.75, r=1.5)
    body = body.cut(cav)

    m = p_base["magnets"]
    mx, my = m["size"][0] + 0.20, m["size"][1] + 0.20
    for cx, cy in m["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            7.50, m["z_max"],
        )
        body = body.cut(pocket)

    c3 = p_base["contacts_3pin"]
    for cx, cy in c3["centers_xy"]:
        hole = cq.Solid.makeCylinder(
            c3["hole_dia"] / 2.0,
            p_base["body_h_z"] - 7.5 + 0.5,
            cq.Vector(cx, cy, 7.5),
            cq.Vector(0, 0, 1),
        )
        body = body.cut(cq.Workplane("XY").newObject([hole]))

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
    EVT Serviceable Two-Piece Base v2.0 Enclosure (clean 2-part kit):
      - EVT_base_top_shell: 100% FROZEN (byte-identical zero regression).
      - EVT_base_bottom_shell: seamlessly integrates the EM7028 optical light-blocking baffle
        monolithically via B-Rep union (single watertight shell, connected_components==1)
        to eliminate JLC 3D mini-part rejection of the retired standalone baffle.
    """
    outer = build_base_outer_envelope(p_base)
    split_z = p_base["split_z"]
    bh = p_base["body_h_z"]

    bb = p_base["battery_bay"]
    cav_bat_main = make_box(bb["x_min"], bb["x_max"], bb["y_min_main"], bb["y_max_main"], bb["z_min"], bb["z_max_main"])
    cav_bat_pcm = make_box(bb["x_min"], bb["x_max"], bb["y_min_pcm"], bb["y_max_pcm"], bb["z_pcm_min"], bb["z_pcm_max"])
    cav_bat_top = make_box(bb["x_min"] + 0.2, bb["x_max"], -10.60, 10.60, bb["z_max_main"] - 0.1, 7.85)

    cav_opt = make_box(-5.50, 5.20, -7.75, 6.75, p_base["bottom_wall_z"], split_z + 0.15)

    mot = p_base["motor_0827"]
    cav_mot = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            (mot["dia"] + 0.40) / 2.0,
            split_z - p_base["bottom_wall_z"] + 0.15,
            cq.Vector(mot["center_xy"][0], mot["center_xy"][1], p_base["bottom_wall_z"]),
            cq.Vector(0, 0, 1),
        )
    ])
    cav_mot_wire = make_box(4.80, 6.50, -2.50, 2.50, p_base["bottom_wall_z"], split_z + 0.15)

    mp = p_base["main_pcb"]
    cav_pcb = make_box(-5.50, mp["x_max"] + 0.15, mp["y_min"] - 0.20, mp["y_max"] + 0.20, split_z - 0.05, 6.05)
    cav_ffc = make_box(-2.60, 2.60, 10.45, 11.30, 2.75, 5.55)
    cav_e73 = make_box(-5.50, mp["x_max"] + 0.15, -6.80, 6.80, 5.95, 7.95)

    hollow = (
        outer
        .cut(cav_bat_main)
        .cut(cav_bat_pcm)
        .cut(cav_bat_top)
        .cut(cav_opt)
        .cut(cav_mot)
        .cut(cav_mot_wire)
        .cut(cav_pcb)
        .cut(cav_ffc)
        .cut(cav_e73)
    )

    m = p_base["magnets"]
    mx, my = m["size"][0] + 0.18, m["size"][1] + 0.18
    for cx, cy in m["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            5.95, m["z_max"],
        )
        hollow = hollow.cut(pocket)

    sc = p_base["screws_m14"]
    for cx, cy in sc["centers_xy"]:
        boss = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                sc["boss_dia"] / 2.0,
                7.70,
                cq.Vector(cx, cy, 0.0),
                cq.Vector(0, 0, 1),
            )
        ])
        hollow = hollow.union(boss)

    for cx, cy in sc["centers_xy"]:
        h_clr = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(sc["clearance_dia"] / 2.0, split_z + 0.1, cq.Vector(cx, cy, -0.05), cq.Vector(0, 0, 1))
        ])
        h_csk = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(sc["head_dia"] / 2.0, 1.05, cq.Vector(cx, cy, -0.05), cq.Vector(0, 0, 1))
        ])
        h_tap = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(0.62, 3.60, cq.Vector(cx, cy, split_z - 0.05), cq.Vector(0, 0, 1))
        ])
        hollow = hollow.cut(h_clr).cut(h_csk).cut(h_tap)

    c3 = p_base["contacts_3pin"]
    for cx, cy in c3["centers_xy"]:
        h = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(c3["hole_dia"] / 2.0, 1.70, cq.Vector(cx, cy, 7.80), cq.Vector(0, 0, 1))
        ])
        hollow = hollow.cut(h)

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

    led = p_base["status_led_pipe"]
    h_led = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(led["dia"] / 2.0, 3.2, cq.Vector(led["x"], led["y"] - 2.7, led["z"]), cq.Vector(0, 1, 0))
    ])
    hollow = hollow.cut(h_led)

    top_clip = make_box(-30, 30, -25, 25, split_z, bh + 1.0)
    for sx in (-1.0, +1.0):
        for sy in (-1.0, +1.0):
            x0, x1 = (20.15, 26.0) if sx > 0 else (-26.0, -20.15)
            y0, y1 = (10.80, 15.0) if sy > 0 else (-15.0, -10.80)
            top_clip = top_clip.union(make_box(x0, x1, y0, y1, 1.50, split_z + 0.5))

    full_box = make_box(-30, 30, -25, 25, -1.0, bh + 1.0)
    bot_clip = full_box.cut(top_clip)

    # Top shell is split from untouched frozen hollow -> 100% byte-identical SHA256!
    top_shell = hollow.intersect(top_clip)
    bot_shell = hollow.intersect(bot_clip)

    # Monolithically fuse integrated EM7028 optical baffle turret directly into bot_shell
    # (single watertight shell, connected_components==1, zero floating islands)
    ib = opt["integrated_baffle"]
    r_out = ib["outer_dia"] / 2.0       # 3.75 mm (OD 7.50 mm)
    r_fil = ib["base_fillet_r"]         # 0.20 mm C1 tangent fillet into Z=0.85 floor
    r_toe = r_out + r_fil               # 3.95 mm (0.10 mm clear of TMP117 pocket at Y=-4.05)
    z_floor = p_base["bottom_wall_z"]   # 0.85 mm
    z_baf_min = ib["z_min"]             # 0.40 mm (flush with D7.40 lens recess ceiling)
    z_baf_max = ib["z_max"]             # 1.96 mm (0.05 mm clear below Base_OptSub v3 Z=2.01)

    mid_r = r_toe - r_fil * math.sqrt(0.5)
    mid_z = (z_floor + r_fil) - r_fil * math.sqrt(0.5)

    # Revolved solid starts 0.05 mm below z_baf_min and is trimmed crisp by h_lens_rec to avoid coplanar B-Rep artifacts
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
    bot_shell = (
        bot_shell
        .union(baffle_turret)
        .cut(h_lens_rec)
        .cut(h_baffle_cavity)
        .cut(h_tmp_thin)
    )

    return top_shell, bot_shell


# =============================================================================
# SCREEN v2 (PLAN B · 9.40 mm LONG-BATTERY FULL-VOICE SMARTWATCH)
# =============================================================================

def compute_screen_v2_dovetail_profile(p_base, p_scr, delta_mm=0.0):
    """Return exact YZ geometry metrics for the Screen v2 optimized non-uniform dovetail tooth."""
    bw = p_base["body_wid_y"] / 2.0
    dt = p_base["dovetail"]
    st = p_scr["dovetail_tooth"]
    sk = p_scr["skirt"]

    g_wall = st["g_wall"] + delta_mm
    g_norm = st["g_norm"] + delta_mm
    g_tip = st["g_tip"] + delta_mm

    zc = dt["z_center"]
    hm = dt["mouth_h"] / 2.0
    dy = dt["depth_y"]
    ang = math.radians(dt["angle_deg"])
    gap_v = g_norm / math.cos(ang)

    y_inner_wall = bw + g_wall
    y_outer_skirt = y_inner_wall + sk["wall_y"]
    y_tooth_tip = (bw - dy) + g_tip

    z_u_wall = zc + hm - gap_v + (bw - y_inner_wall) * math.tan(ang)
    z_l_wall = zc - hm + gap_v - (bw - y_inner_wall) * math.tan(ang)
    z_u_tip = zc + hm - gap_v + (bw - y_tooth_tip) * math.tan(ang)
    z_l_tip = zc - hm + gap_v - (bw - y_tooth_tip) * math.tan(ang)

    neck_mm = z_u_wall - z_l_wall
    undercut_mm = z_u_tip - (zc + hm)

    return {
        "g_wall": g_wall,
        "g_norm": g_norm,
        "g_tip": g_tip,
        "y_inner_wall": y_inner_wall,
        "y_outer_skirt": y_outer_skirt,
        "y_tooth_tip": y_tooth_tip,
        "z_u_wall": z_u_wall,
        "z_l_wall": z_l_wall,
        "z_u_tip": z_u_tip,
        "z_l_tip": z_l_tip,
        "neck_mm": neck_mm,
        "undercut_mm": undercut_mm,
    }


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


def build_screen_v2_outer_with_skirt(p_base, p_scr, delta_mm=0.0):
    """
    Build Screen v2 Plan-B outer watch body (49.80 x 40.00 x 9.40 mm) +
    full-length 3.40 mm thickened streamlined skirt + optimized dovetail teeth +
    360-deg enclosed plunger bores + 4x 0.05 mm anti-rocking micro-feet + 3-Pin contact holes.
    """
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 9.48 mm
    z_top = z_deck + p_scr["body_h_z"]                     # 18.88 mm

    sl = p_scr["body_len_x"]       # 49.80 mm
    sw = p_scr["body_wid_y"]       # 40.00 mm
    cr = p_scr["corner_r"]         # 3.50 mm
    bev_bot = p_scr["bottom_edge_bevel"]
    bev_top = p_scr["top_edge_bevel"]

    # 1. Watch main body with crisp ergonomic bottom (1.00mm) and top (0.45mm) perimeter chamfers
    body = make_rounded_prism(sl, sw, z_deck, z_top, r=cr)
    if bev_bot > 0:
        body = body.faces("<Z").chamfer(bev_bot)
    if bev_top > 0:
        body = body.faces(">Z").chamfer(bev_top)

    # 2. Full-length 3.40 mm thickened streamlined skirts (X in [-21.2, +21.2], Z_base in [2.30, 9.48])
    sk = p_scr["skirt"]
    z_skirt_bot = sk["z_bottom_rel_base"]  # 2.30 mm
    rail_len = sk["len_x"]                 # 42.40 mm
    end_ch = sk["end_chamfer"]             # 0.80 mm
    prof = compute_screen_v2_dovetail_profile(p_base, p_scr, delta_mm=delta_mm)

    y_in = prof["y_inner_wall"]
    y_out = prof["y_outer_skirt"]
    y_tip = prof["y_tooth_tip"]
    z_u_w, z_l_w = prof["z_u_wall"], prof["z_l_wall"]
    z_u_t, z_l_t = prof["z_u_tip"], prof["z_l_tip"]
    bot_ch = 0.65  # sleek outer bottom bevel on 3.40mm skirt (stays well outside plunger bore!)

    for sign in (+1.0, -1.0):
        pts = [
            (sign * y_out, z_deck + 0.80),
            (sign * y_out, z_skirt_bot + bot_ch),
            (sign * (y_out - bot_ch), z_skirt_bot),
            (sign * y_in, z_skirt_bot),
            (sign * y_in, z_l_w),
            (sign * y_tip, z_l_t),
            (sign * y_tip, z_u_t),
            (sign * y_in, z_u_w),
            (sign * y_in, z_deck + 0.80),
        ]
        skirt = (
            cq.Workplane("YZ")
            .workplane(offset=-rail_len / 2.0)
            .polyline(pts)
            .close()
            .extrude(rail_len)
        )
        # Tapered +/-X lead-in chamfers on outer corners of skirt for smooth blind entry & sleek profile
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
                    .workplane(offset=z_skirt_bot - 0.5)
                    .polyline(c_pts)
                    .close()
                    .extrude(z_deck - z_skirt_bot + 1.5)
                )
                skirt = skirt.cut(end_cut)
        body = body.union(skirt)

        # 360-deg enclosed cylindrical press-fit bore for D2.5x3.5mm (6-9N) ball plunger at X=0, Z_base=4.55mm
        pl = p_scr["plunger"]
        bore = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                pl["bore_dia"] / 2.0,
                abs(y_out - y_in) + 0.8,
                cq.Vector(pl["x"], sign * (y_out + 0.4), pl["z_rel_base"]),
                cq.Vector(0, -sign, 0),
            )
        ])
        body = body.cut(bore)

    # 3. 4x Anti-rocking 0.05mm micro-standoff feet at (+/-18.0, +/-11.5) on Screen underside (Reinforcement #3)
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
    """Build printable/machinable knurled mechanical crown cap for EC06 at (-9.5, +20.0, Z'=3.80)."""
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]
    cr = p_scr["crown_ec06"]
    cx = cr["center_x"]
    wy = cr["wall_y"]
    zc = z_deck + cr["z_local_center"]
    cap_r = cr["cap_dia"] / 2.0
    cap_len = cr["cap_protrusion_y"] - 0.20  # sits Y in [20.20, 22.40] (0.20mm clear of shell wall!)

    # Outer cylindrical crown head + 12 tactile flutes + internal coupler shaft (D2.40 inside D3.00 bore)
    head = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(cap_r, cap_len, cq.Vector(cx, wy + 0.20, zc), cq.Vector(0, 1, 0))
    ])
    # Subtle outer dome/bevel ring
    bevel_top = cq.Workplane("XY").newObject([
        cq.Solid.makeCone(cap_r, cap_r - 0.35, 0.35, cq.Vector(cx, wy + 0.20 + cap_len - 0.35, zc), cq.Vector(0, 1, 0))
    ])
    # Cut outer ring beyond cone
    outer_cyl = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(cap_r + 0.5, 0.40, cq.Vector(cx, wy + 0.20 + cap_len - 0.35, zc), cq.Vector(0, 1, 0))
    ])
    head = head.cut(outer_cyl.cut(bevel_top))

    # 12 shallow grip flutes around circumference
    for i in range(12):
        ang = 2.0 * math.pi * i / 12.0
        fx = cx + (cap_r + 0.12) * math.cos(ang)
        fz = zc + (cap_r + 0.12) * math.sin(ang)
        flute = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(0.28, cap_len - 0.35, cq.Vector(fx, wy + 0.25, fz), cq.Vector(0, 1, 0))
        ])
        head = head.cut(flute)

    # Coupler shaft reaching EC06 encoder body (Y in [18.20, 20.25], D=2.40mm -> 0.30mm radial gap in D3.00 bore!)
    shaft = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(1.20, 2.15, cq.Vector(cx, wy - 1.80, zc), cq.Vector(0, 1, 0))
    ])
    cap = head.union(shaft)
    # D-shaft engagement socket on inner end for EC06 stem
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

    # Outer pill keycap (10.0 x 2.2 mm, Y in [18.60, 20.60] -> protrudes 0.60 mm past Y=+20.00!)
    pill = make_pill_x_extrude(cx, wy - 1.40, wy + sb["cap_protrusion_y"], zc, sb["cap_len_x"], sb["cap_height_z"])
    # Inner captive anti-pop-out retention flange (11.8 x 3.0 x 0.60 mm, Y in [18.00, 18.60])
    flange = make_pill_x_extrude(cx, wy - 2.00, wy - 1.40, zc, sb["cap_len_x"] + 1.80, sb["cap_height_z"] + 0.80)
    # Central tact-switch actuator nub (3.0 x 1.6 x 0.30 mm, Y in [17.70, 18.00] -> 0.10mm pre-travel to switch Y=17.60)
    nub = make_box(cx - 1.50, cx + 1.50, wy - 2.30, wy - 1.95, zc - 0.80, zc + 0.80)
    return pill.union(flange).union(nub)


def build_screen_v2_shell(p_base, p_scr, delta_mm=0.0, dummy=True):
    """
    Build Screen v2 (Plan B · 9.40 mm):
      - dummy=True: P0 32g ballast fit-test shell with open magnet chutes, 3-coin ballast well,
        external crown/button dock-fit stubs, and tactile gap markings (016/018/020).
      - dummy=False: EVT serviceable 2-piece watch enclosure (back_shell + front_bezel) split at Z'=5.65mm
        with full internal layout (SF32LB52-MOD, 0827 motor, EC06 crown, captive side button, L-shaped 4L PCB,
        502030+PCM full-depth battery bay, 1506 speaker + 3.5mm sealed back chamber + 3x side slots,
        12 o'clock flush ALS PMMA light pipe + collector funnel, 12 o'clock dust-protected mic L-channel,
        4x M1.4 top-down screw bosses + 2x metal-free PA12 snap tabs).
    """
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 9.48 mm
    z_top = z_deck + p_scr["body_h_z"]                     # 18.88 mm
    body = build_screen_v2_outer_with_skirt(p_base, p_scr, delta_mm=delta_mm)

    sm = p_scr["magnets"]
    mx, my = sm["size"][0] + 0.20, sm["size"][1] + 0.20

    if dummy:
        # 1. All 4x 5x3x1.5mm N52 magnet pockets OPEN CLEANLY UPWARD to z_top for MJF depowdering & drop-in install
        for cx, cy in sm["centers_xy"]:
            chute = make_box(
                cx - mx / 2.0, cx + mx / 2.0,
                cy - my / 2.0, cy + my / 2.0,
                z_deck + sm["z_local_min"],
                z_top + 0.20,
            )
            body = body.cut(chute)

        # 2. Center 32g ballast coin well (D25.8 x 7.05mm -> floor Z'=2.35mm cleanly above Z'=1.90mm magnets!)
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

        # 3. Integral external crown & side-button silhouette stubs on +Y wall to test ChargeDock v2.1 & cuff clearance!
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

        # 4. Tactile clearance dots on +X top rim (1/2/3 dots = 016 tight / 018 nominal / 020 loose)
        g_wall = round(p_scr["dovetail_tooth"]["g_wall"] + delta_mm, 2)
        n_dots = {0.16: 1, 0.18: 2, 0.20: 3}.get(g_wall, 2)
        dot_ys = [0.0] if n_dots == 1 else ([-2.5, 2.5] if n_dots == 2 else [-4.5, 0.0, 4.5])
        for dy_dot in dot_ys:
            dot = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(0.80, 0.55, cq.Vector(20.5, dy_dot, z_top - 0.45), cq.Vector(0, 0, 1))
            ])
            body = body.cut(dot)

        # 5. Engraved gap code ("016"/"018"/"020") on -X top rim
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
    # EVT SERVICEABLE TWO-PIECE SCREEN v2 ENCLOSURE (Back Shell + Front Bezel)
    # -------------------------------------------------------------------------
    z_floor = z_deck + p_scr["cavity_floor_z_local"]   # 11.53 mm (Z'=2.05)
    z_pcb_bot = z_deck + p_scr["pcb"]["z_local_min"]   # 14.33 mm (Z'=4.85)
    z_split = z_deck + p_scr["split_z_local"]          # 15.13 mm (Z'=5.65)
    z_am_bot = z_deck + p_scr["amoled_185"]["z_local_min"]  # 17.08 mm (Z'=7.60)

    hollow = body

    # 1. 4x 5.0x3.0x1.5mm N52 magnet pockets opening upward into Z'=2.05 floor (0.40mm bottom skin)
    for cx, cy in sm["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            z_deck + sm["z_local_min"],
            z_floor + 0.15,
        )
        hollow = hollow.cut(pocket)

    # 2. Y=0 3-Pin contact wire routing groove into -X PCB J1
    c3 = p_scr["contacts_3pin"]
    w_ch = make_box(
        c3["wire_channel_x"][0], c3["wire_channel_x"][1],
        c3["wire_channel_y"][0], c3["wire_channel_y"][1],
        z_deck + c3["wire_channel_z_local"][0], z_floor + 0.15,
    )
    hollow = hollow.cut(w_ch)

    # 3. -X Bottom L2 Electronics Cavity (Z'=2.05..4.85): SF32LB52-MOD + 0827 motor well + EC06 crown pocket + button switch bay
    cav_sf = make_box(-23.00, -4.25, -18.15, 10.20, z_floor, z_pcb_bot + 0.15)
    mot = p_scr["motor_0827"]
    cav_mot = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            (mot["dia"] + 0.30) / 2.0,
            (z_pcb_bot - z_floor) + 0.15,
            cq.Vector(mot["center_xy"][0], mot["center_xy"][1], z_floor),
            cq.Vector(0, 0, 1),
        )
    ])
    # Motor lead exit pass-through toward PCB
    cav_mot_lead = make_box(-16.00, -14.20, 9.50, 13.50, z_floor, z_pcb_bot + 0.15)
    # EC06 crown encoder pocket (clears (-13.2,+11.8) & (-5.2,+16.5) M1.4 bosses!)
    cr = p_scr["crown_ec06"]
    cav_ec06 = make_box(-12.15, -6.85, 12.90, 18.20, z_floor, z_split + 0.25)
    # Side button tact switch cavity beneath +Y PCB bridge (X in [-3.0,+10.0], Y in [+15.1,+18.2], Z'=2.65..4.85)
    cav_btn_sw = make_box(-3.00, 10.00, 15.10, 18.20, z_deck + 2.65, z_pcb_bot + 0.15)

    # 4. +X Full-Depth PCB-Cutout 502030+1S PCM Battery Bay (X in [-4.2,+17.0], Y in [-18.05,+14.75], Z'=2.05..7.60!)
    bb = p_scr["battery_bay"]
    cav_bat = make_box(bb["x_min"], bb["x_max"], bb["y_min"], bb["y_max"], z_floor, z_am_bot + 0.15)

    # 5. +X 6 o'clock 1506 Speaker & 3.50mm Deep Sealed Back Chamber (X in [+17.6,+23.6], Y in [-14.0,+14.0], Z'=2.05..5.65!)
    #    Leaves 0.60mm solid PA12 acoustic partition wall X in [+17.0,+17.6] to battery bay!
    spk = p_scr["speaker_1506"]
    cav_spk = make_box(
        spk["chamber_x_range"][0], spk["chamber_x_range"][1],
        spk["chamber_y_range"][0], spk["chamber_y_range"][1],
        z_floor, z_split + 0.05,
    )
    # Small speaker wire pass-through notch from chamber to SPK+/- pads (+18.3, +16.2) on +Y PCB bridge
    cav_spk_wire = make_box(17.75, 19.25, 13.80, 15.20, z_pcb_bot, z_split + 0.05)

    # 6. L-Shaped 4L 0.80mm PCB Pocket (Z'=4.85..5.65)
    pcb = p_scr["pcb"]
    mw, br = pcb["main_wing"], pcb["side_bridge"]
    cav_pcb_main = make_box(mw["x_min"] - 0.15, mw["x_max"] + 0.15, mw["y_min"] - 0.15, mw["y_max"] + 0.15, z_pcb_bot, z_split + 0.10)
    cav_pcb_br = make_box(br["x_min"] - 0.10, br["x_max"] + 0.15, br["y_min"] - 0.15, br["y_max"] + 0.15, z_pcb_bot, z_split + 0.10)

    # 7. Top L1 Component Headroom (Z'=5.65..7.20 over center, Z'=5.65..6.80 under AMOLED perimeter shelves!)
    #    Supports AMOLED on 4 edges (-X full, +X full, +Y full, -Y ends) with 0.80mm solid PA12 ledges!
    cav_top_main = make_box(-22.80, -4.15, -16.10, 15.70, z_split - 0.05, z_deck + pcb["top_l1_max_z_local"])
    cav_top_perim_l = make_box(-22.80, -19.30, -17.90, 17.85, z_split - 0.05, z_deck + 6.80)
    cav_top_perim_r = make_box(-22.80, -4.15, -17.90, -16.00, z_split - 0.05, z_deck + 6.80)
    cav_top_br = make_box(-4.40, 22.60, 14.85, 17.85, z_split - 0.05, z_deck + 6.80)
    # Central AMOLED FPC & component window opening straight up to AMOLED bottom Z'=7.60
    cav_am_win = make_box(-19.40, 17.20, -16.10, 15.70, z_deck + 6.75, z_am_bot + 0.15)

    # 8. 1.85" AMOLED Recessed Seat (41.80 x 35.40 x 1.80 mm -> 0.10 mm protective lip above 1.70mm glass)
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

    # 9. Union 4x M1.4 Screw Bosses (100% synced with hw-bot!) BEFORE drilling screw/pilot bores:
    #    - (-13.2,+11.8): PCB screw into back_shell boss (Z'=0.20..4.85), no front bezel boss (open AMOLED window)
    #    - (-5.2,+16.5) & (+21.0,+16.5): full stack bosses in back_shell (0.20..4.85) + front_bezel (5.65..7.60)
    #    - (+21.0,-16.5): enclosure-only corner boss in back_shell (0.20..5.65) + front_bezel (5.65..7.60)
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
        # Tie peripheral bosses solidly into +/-Y outer wall so zero narrow gap exists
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

    # Drill 4x M1.4 top-down screw features (pilot in back_shell, clearance + flush countersink at Z'=7.60 in front_bezel)
    for sx, sy in sc["all_centers_xy"]:
        is_enc_only = [sx, sy] in sc["enclosure_only_centers_xy"]
        is_internal_pcb = (round(sx, 1) == -13.2 and round(sy, 1) == 11.8)
        z_back_top = z_split if is_enc_only else z_pcb_bot
        # M1.4 self-tapping pilot bore (D=1.24mm, R=0.62mm) in back_shell (stops at Z'=1.00 -> 1.00mm solid bottom!)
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

    # 10. 2 o'clock Mechanical Crown Bore (+Y outer wall, monolithic in back_shell!)
    h_crown = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            cr["shaft_bore_dia"] / 2.0,
            2.60,
            cq.Vector(cr["center_x"], cr["wall_y"] - 2.30, z_deck + cr["z_local_center"]),
            cq.Vector(0, 1, 0),
        )
    ])
    hollow = hollow.cut(h_crown)

    # 11. 4 o'clock Side Button Outer Slot & Captive Retention Pocket (+Y outer wall, monolithic in back_shell!)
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

    # 12. 6 o'clock 1506 Speaker 3x Side Acoustic Slots (+X outer wall, monolithic in back_shell!)
    for sy_slot in spk["sound_slots_y"]:
        slot = make_pill_y_extrude(
            23.30, 25.20, sy_slot, z_deck + spk["sound_slot_z_center"],
            spk["sound_slot_w_y"], spk["sound_slot_h_z"],
        )
        hollow = hollow.cut(slot)

    # 13. 12 o'clock ALS D1.50mm Vertical Flush PMMA Light-Pipe Bore @ (-22.2, 0.0) + Lower Optical Collector Funnel -> (-21.4, 0.0)!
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
    # Lower optical collector funnel below AMOLED Z'=7.60 coupling (-22.2, 0.0) rod to (-21.4, 0.0) LTR-329ALS-01!
    h_als_funnel = make_box(
        als["funnel_x_range"][0], als["funnel_x_range"][1],
        als["funnel_y_range"][0], als["funnel_y_range"][1],
        z_deck + als["funnel_z_local_range"][0], z_deck + als["funnel_z_local_range"][1],
    )
    hollow = hollow.cut(h_als_top).cut(h_als_funnel)

    # 14. 12 o'clock Top-Port MEMS Mic Dust-Protected L-Channel (opposite end from 6 o'clock speaker!)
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
            0.60,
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

    # 15. Clean Split at Z'_local = 5.65mm (PCB top face) into Back Shell + Front Bezel
    back_shell = hollow.intersect(make_box(-30, 30, -25, 25, 0.0, z_split))
    front_bezel = hollow.intersect(make_box(-30, 30, -25, 25, z_split, z_top + 1.0))

    # 16. Add 2x Metal-Free PA12 Interlocking Snap-Tabs along -X & -Y BLE Antenna Side (0.15mm clearance sockets!)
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
# CHARGEDOCK v2.1 EXPANDED SHELL (PCB, 8 MAGNETS, 6 POGO, LEFT BAY 100% UNCHANGED!)
# =============================================================================

def build_charging_dock(p_base, p_scr, p_dock):
    """
    Desktop Dual-Bay Magnetic Charging Dock v2.1 (94.0 x 52.8 x 16.0 mm):
    - ChargeDock v2 PCB (80x26x1.6mm), 8x 5x3x3.0mm N52 magnets, 6x YTC1P pogo pins, and Left Bay (Base) 100% UNCHANGED!
    - Right Bay top recess widened 34.4 -> 40.8 mm (X in [+1.10, +41.90]) for 40.0 mm Screen v2!
    - Symmetric 0/180-deg crown & side-button relief notches on both sides of Right Bay (Y in [-14,+14], Z>=13.0)!
    - +2.0 mm right outer expansion (X in [-46.0, +48.0]) preserves sturdy outer wall while keeping PCB/bays centered!
    """
    dw, dh = p_dock["wid_y"], p_dock["h_z"]
    bay_z = p_dock["bay_floor_z"]  # 12.90 mm
    pcb_top = p_dock["pcb_z_max"]  # 2.40 mm
    x_min_d, x_max_d = p_dock["x_min"], p_dock["x_max"]  # -46.0, +48.0
    dl = x_max_d - x_min_d                               # 94.0 mm
    cx_d = (x_min_d + x_max_d) / 2.0                     # +1.00 mm

    dock = make_rounded_prism(dl, dw, 0.0, dh, r=4.0, cx=cx_d, cy=0.0)

    bx, by = p_dock["base_bay_center_xy"]    # (-21.5, 0.0) UNCHANGED
    sx, sy = p_dock["screen_bay_center_xy"]  # (+21.5, 0.0) UNCHANGED

    # 1. Left Bay (Base rotated 90 deg, upside down — 100% IDENTICAL TO v2.0!)
    base_y_half = (p_base["body_len_x"] + 0.6) / 2.0  # 21.50 mm
    base_rec = make_rounded_prism(
        p_base["body_wid_y"] + 0.6, p_base["body_len_x"] + 0.6,
        bay_z, dh + 0.5, r=2.3, cx=bx, cy=by
    )
    for sy_end in (-1.0, +1.0):
        y0, y1 = (base_y_half, dw / 2.0 + 1.0) if sy_end > 0 else (-dw / 2.0 - 1.0, -base_y_half)
        notch = make_box(bx - 13.8, bx + 13.8, y0, y1, bay_z - 3.5, dh + 0.5)
        dock = dock.cut(notch)
    dock = dock.cut(base_rec)

    # 2. Right Bay v2.1 (Screen v2 rotated 90 deg: X_span=40.80mm, Y_span=50.40mm, symmetric crown notches!)
    scr_rec = make_rounded_prism(
        p_dock["right_bay_recess_w_x"], p_dock["right_bay_recess_l_y"],
        bay_z, dh + 0.5, r=p_dock["right_bay_recess_corner_r"], cx=sx, cy=sy
    )
    # Symmetric 0/180-deg crown & side-button relief notches on BOTH left and right sides of Right Bay
    ny0, ny1 = p_dock["right_bay_crown_notch_y"]
    nz0 = p_dock["right_bay_crown_notch_z_min"]
    nl0, nl1 = p_dock["right_bay_crown_notch_left_x"]
    nr0, nr1 = p_dock["right_bay_crown_notch_right_x"]
    notch_l = make_box(nl0, nl1, ny0, ny1, nz0, dh + 0.5)
    notch_r = make_box(nr0, nr1, ny0, ny1, nz0, dh + 0.5)

    # Side skirt relief trenches (unchanged 11.80..17.20 -> cleanly accepts Screen v2 3.40mm skirt 13.18..16.58!)
    t_in, t_out = p_dock["right_bay_skirt_trench_abs_x"]
    ty0, ty1 = p_dock["right_bay_skirt_trench_y"]
    tz0 = p_dock["right_bay_skirt_trench_floor_z"]
    for sgn in (-1.0, +1.0):
        x_in = sx + sgn * t_in
        x_out = sx + sgn * t_out
        trench = make_box(min(x_in, x_out), max(x_in, x_out), ty0, ty1, tz0, dh + 0.5)
        dock = dock.cut(trench)
    dock = dock.cut(scr_rec).cut(notch_l).cut(notch_r)

    # 3. Bottom PCB Cavity (80.6 x 26.6mm, centered at (0,0) — 100% UNCHANGED!) + comp cavity + rear USB-C slot
    pcb_cav = make_rounded_prism(p_dock["pcb_len_x"] + 0.6, p_dock["pcb_wid_y"] + 0.6, -0.1, pcb_top + 0.1, r=0.25)
    comp_cav = make_box(-13.0, 13.0, -12.5, 13.3, pcb_top, 6.20)
    usbc_slot = make_box(-5.2, 5.2, 12.0, dw / 2.0 + 1.0, 2.10, 6.20)
    dock = dock.cut(pcb_cav).cut(comp_cav).cut(usbc_slot)

    # 4. 6x Pogo bores + 8x asymmetric 5x3x3.0mm N52 magnet chutes (100% UNCHANGED!)
    mag_centers = p_base["magnets"]["centers_xy"]
    mx_offs = sorted({round(abs(y), 3) for _, y in mag_centers})
    my_offs = sorted({round(abs(x), 3) for x, _ in mag_centers})
    mx_abs, my_abs = mx_offs[0], my_offs[0]
    skin_z = p_dock["magnets"]["skin_z"]

    for bay_x in (bx, sx):
        for py in (-4.0, 0.0, 4.0):
            guide = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(p_dock["pogo_hole_dia"] / 2.0, dh + 1.0, cq.Vector(bay_x, py, 0.0), cq.Vector(0, 0, 1))
            ])
            flange = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(p_dock["pogo_flange_hole_dia"] / 2.0, 2.2, cq.Vector(bay_x, py, 2.0), cq.Vector(0, 0, 1))
            ])
            dock = dock.cut(guide).cut(flange)

        for sx_m in (-1.0, +1.0):
            for sy_m in (-1.0, +1.0):
                mp = make_box(
                    bay_x + sx_m * mx_abs - 1.60, bay_x + sx_m * mx_abs + 1.60,
                    sy_m * my_abs - 2.60, sy_m * my_abs + 2.60,
                    -0.1, bay_z - skin_z,
                )
                dock = dock.cut(mp)

    return dock


# =============================================================================
# INTERNAL REFERENCE SOLIDS (BASE FROZEN + FULL SCREEN v2 PLAN-B + DOCK v2.1)
# =============================================================================

def build_screen_v2_pcb_solid(p_base, p_scr):
    """Exact L-shaped 4-layer 0.80mm Screen v2 PCB solid with EC06 cutout & 3x M1.4 screw holes."""
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]
    pcb = p_scr["pcb"]
    mw, br, ec = pcb["main_wing"], pcb["side_bridge"], pcb["ec06_cutout"]
    z0, z1 = z_deck + pcb["z_local_min"], z_deck + pcb["z_local_max"]

    wing = make_box(mw["x_min"], mw["x_max"], mw["y_min"], mw["y_max"], z0, z1)
    bridge = make_box(br["x_min"], br["x_max"], br["y_min"], br["y_max"], z0, z1)
    board = wing.union(bridge)

    # EC06 crown recessed sink cutout
    cut_ec = make_box(ec["x_min"], ec["x_max"], ec["y_min"], ec["y_max"] + 0.5, z0 - 0.2, z1 + 0.2)
    board = board.cut(cut_ec)

    # 3x PCB M1.4 mounting clearance holes (+21.0,+16.5), (-5.2,+16.5), (-13.2,+11.8)
    sc = p_scr["screws_m14"]
    for sx, sy in sc["pcb_centers_xy"]:
        nh = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(sc["clearance_dia"] / 2.0, pcb["thick_z"] + 0.4, cq.Vector(sx, sy, z0 - 0.2), cq.Vector(0, 0, 1))
        ])
        board = board.cut(nh)
    return board


def build_internal_reference_solids(p_base, p_scr, p_dock):
    """Exact 3D solids for ALL Base (frozen), Screen v2 (Plan B), and ChargeDock v2.1 internal components."""
    solids = {}

    # --- BASE INTERNALS (100% FROZEN) ---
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

    m = p_base["magnets"]
    m_solids = [make_box(cx - m["size"][0] / 2.0, cx + m["size"][0] / 2.0, cy - m["size"][1] / 2.0, cy + m["size"][1] / 2.0, m["z_min"], m["z_max"]) for cx, cy in m["centers_xy"]]
    bm = m_solids[0]
    for s in m_solids[1:]:
        bm = bm.union(s)
    solids["base_magnets"] = bm

    lug = p_base["whoop_lug"]
    p1 = cq.Workplane("XY").newObject([cq.Solid.makeCylinder(lug["pin_dia"] / 2.0, lug["pin_len_y"], cq.Vector(-lug["pin_x"], -lug["pin_len_y"] / 2.0, lug["pin_z"]), cq.Vector(0, 1, 0))])
    p2 = cq.Workplane("XY").newObject([cq.Solid.makeCylinder(lug["pin_dia"] / 2.0, lug["pin_len_y"], cq.Vector(+lug["pin_x"], -lug["pin_len_y"] / 2.0, lug["pin_z"]), cq.Vector(0, 1, 0))])
    solids["base_whoop_pins"] = p1.union(p2)

    # --- SCREEN v2 PLAN-B INTERNALS (9.40 mm LONG-BATTERY FULL-VOICE) ---
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 9.48 mm

    # 1. 4x 5.0x3.0x1.5mm N52 Magnets
    sm = p_scr["magnets"]
    sm_list = [make_box(cx - sm["size"][0] / 2.0, cx + sm["size"][0] / 2.0, cy - sm["size"][1] / 2.0, cy + sm["size"][1] / 2.0, z_deck + sm["z_local_min"], z_deck + sm["z_local_max"]) for cx, cy in sm["centers_xy"]]
    sm_u = sm_list[0]
    for s in sm_list[1:]:
        sm_u = sm_u.union(s)
    solids["screen_magnets"] = sm_u

    # 2. L-shaped 4L 0.80mm PCB
    solids["screen_pcb"] = build_screen_v2_pcb_solid(p_base, p_scr)

    # 3. SF32LB52-MOD (rotated 90 deg, 18.0 x 27.9 x 2.30 mm, Bottom L2)
    sf = p_scr["sf32lb52_mod"]
    solids["screen_sf32lb52"] = make_box(sf["x_min"], sf["x_max"], sf["y_min"], sf["y_max"], z_deck + sf["z_local_min"], z_deck + sf["z_local_max"])

    # 4. 0827 Vibration Motor in -X/+Y corner (D8.0 x 2.70 mm, Z'=2.05..4.75)
    smot = p_scr["motor_0827"]
    solids["screen_motor_0827"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(smot["dia"] / 2.0, smot["thick_z"], cq.Vector(smot["center_xy"][0], smot["center_xy"][1], z_deck + smot["z_local_min"]), cq.Vector(0, 0, 1))
    ])

    # 5. EC06 / EC0601S Mechanical Crown Encoder Body (5x5x2.8mm) + Knurled Crown Cap
    cr = p_scr["crown_ec06"]
    solids["screen_crown_ec06"] = make_box(
        cr["body_x_range"][0], cr["body_x_range"][1],
        cr["body_y_range"][0], cr["body_y_range"][1],
        z_deck + cr["body_z_local_range"][0], z_deck + cr["body_z_local_range"][1],
    )
    solids["screen_crown_cap"] = build_screen_v2_crown_cap(p_base, p_scr)

    # 6. 4 o'clock Side Tact Switch + Captive Pill Side Button
    sb = p_scr["side_button"]
    solids["screen_side_switch"] = make_box(
        sb["switch_x_range"][0], sb["switch_x_range"][1],
        sb["switch_y_range"][0], sb["switch_y_range"][1],
        z_deck + sb["switch_z_local_range"][0], z_deck + sb["switch_z_local_range"][1],
    )
    solids["screen_side_button"] = build_screen_v2_side_button(p_base, p_scr)

    # 7. 502030 + 1S PCM Full-Depth Battery (5.2 x 21.0 x 32.5 mm, 250 mAh)
    bat = p_scr["battery_502030"]
    solids["screen_battery_502030"] = make_box(bat["x_min"], bat["x_max"], bat["y_min"], bat["y_max"], z_deck + bat["z_local_min"], z_deck + bat["z_local_max"])

    # 8. 1506 Ultra-Thin Speaker (6.0 x 15.0 x 2.50 mm) at +X 6 o'clock
    spk = p_scr["speaker_1506"]
    solids["screen_speaker_1506"] = make_box(spk["x_min"], spk["x_max"], spk["y_min"], spk["y_max"], z_deck + spk["z_local_min"], z_deck + spk["z_local_max"])

    # 9. Top L1 Key Sensors: TMAG5273A1 3D Hall, LTR-329ALS-01 + PMMA Light Pipe, SPU0410HR5H Mic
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

    # 10. 1.85" AMOLED Display Module (ZC-A1D85W-010: 41.50 x 35.10 x 1.70 mm)
    am = p_scr["amoled_185"]
    solids["screen_amoled_185"] = make_rounded_prism(am["len_x"], am["wid_y"], z_deck + am["z_local_min"], z_deck + am["z_local_max"], r=2.8)

    # 11. 3x Chinese 1-Yuan Coins + Steel Washer Ballast Stack (D25.0 x 6.50mm -> 32g target!) in P0 Dummy
    bw_well = p_scr["dummy_ballast_well"]
    solids["p0_32g_coin_ballast"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(12.50, 6.50, cq.Vector(0.0, 0.0, z_deck + bw_well["floor_z_local"] + 0.05), cq.Vector(0, 0, 1))
    ])

    # --- CHARGING DOCK INTERNALS (100% UNCHANGED ChargeDock v2 PCB + 8x 3.0mm N52 Magnets!) ---
    solids["dock_pcb"] = make_box(-p_dock["pcb_len_x"] / 2.0, p_dock["pcb_len_x"] / 2.0, -p_dock["pcb_wid_y"] / 2.0, p_dock["pcb_wid_y"] / 2.0, p_dock["pcb_z_min"], p_dock["pcb_z_max"])
    solids["dock_usbc6p"] = make_box(-4.47, 4.47, 6.2, 13.0, p_dock["pcb_z_max"], p_dock["pcb_z_max"] + 3.26)

    dm = p_dock["magnets"]
    dm_list = []
    for bay_x in (p_dock["base_bay_center_xy"][0], p_dock["screen_bay_center_xy"][0]):
        for sx_m in (-8.5, +8.5):
            for sy_m in (-10.5, +10.5):
                dm_list.append(make_box(
                    bay_x + sx_m - dm["size"][0] / 2.0, bay_x + sx_m + dm["size"][0] / 2.0,
                    sy_m - dm["size"][1] / 2.0, sy_m + dm["size"][1] / 2.0,
                    dm["z_min"], dm["z_max"],
                ))
    dm_u = dm_list[0]
    for s in dm_list[1:]:
        dm_u = dm_u.union(s)
    solids["dock_magnets"] = dm_u

    return solids


# =============================================================================
# 2D PCB DXF EXPORTERS (BASE & DOCK 100% FROZEN; SCREEN v2 L-SHAPED 4L PCB!)
# =============================================================================

def export_pcb_dxfs(p_base, p_scr, p_dock):
    """Export exact 2D DXF outlines: Base_Main v3, Base_OptSub v3, ChargeDock v2 (frozen) + Screen v2 L-shaped PCB!"""
    # 1. Base_Main v3 DXF (100% FROZEN)
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for layer, color in [("OUTLINE", 7), ("KEEPOUT", 1), ("MOUNTING", 3), ("CONTACTS", 2)]:
        doc.layers.add(layer, color=color)

    mp = p_base["main_pcb"]
    x0, x1 = mp["x_min"], mp["x_max"]
    y0, y1 = mp["y_min"], mp["y_max"]
    kr = p_base["screws_m14"]["pcb_keepout_dia"] / 2.0

    sc_xs = sorted({round(x, 3) for x, _ in p_base["screws_m14"]["centers_xy"]})
    sc_y_abs = abs(p_base["screws_m14"]["centers_xy"][0][1])
    dy_edge = y1 - sc_y_abs
    dx_chord = math.sqrt(kr * kr - dy_edge * dy_edge)
    ang_deg = math.degrees(math.acos(dy_edge / kr))

    msp.add_line((x0, y0), (x0, y1), dxfattribs={"layer": "OUTLINE"})
    cur_x = x0
    for sx in sc_xs:
        msp.add_line((cur_x, y1), (sx - dx_chord, y1), dxfattribs={"layer": "OUTLINE"})
        msp.add_arc((sx, sc_y_abs), kr, start_angle=90.0 + ang_deg, end_angle=90.0 - ang_deg, dxfattribs={"layer": "OUTLINE"})
        cur_x = sx + dx_chord
    msp.add_line((cur_x, y1), (x1, y1), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((x1, y1), (x1, y0), dxfattribs={"layer": "OUTLINE"})
    cur_x = x1
    for sx in reversed(sc_xs):
        msp.add_line((cur_x, y0), (sx + dx_chord, y0), dxfattribs={"layer": "OUTLINE"})
        msp.add_arc((sx, -sc_y_abs), kr, start_angle=270.0 + ang_deg, end_angle=270.0 - ang_deg, dxfattribs={"layer": "OUTLINE"})
        cur_x = sx - dx_chord
    msp.add_line((cur_x, y0), (x0, y0), dxfattribs={"layer": "OUTLINE"})

    for sx, sy in p_base["screws_m14"]["centers_xy"]:
        msp.add_circle((sx, sy), kr, dxfattribs={"layer": "MOUNTING"})
    ax0, ax1 = mp["antenna_keepout_x"]
    ay0, ay1 = mp["antenna_keepout_y"]
    msp.add_lwpolyline([(ax0, ay0), (ax1, ay0), (ax1, ay1), (ax0, ay1), (ax0, ay0)], dxfattribs={"layer": "KEEPOUT"})
    for cx, cy in p_base["contacts_3pin"]["centers_xy"]:
        msp.add_circle((cx, cy), p_base["contacts_3pin"]["dia"] / 2.0, dxfattribs={"layer": "CONTACTS"})
    msp.add_circle(tuple(mp["led1_xy"]), 0.60, dxfattribs={"layer": "CONTACTS"})
    doc.saveas(OUT_DXF / "base_main_pcb_outline.dxf")

    # 2. Rotated-90deg Base_OptSub v3 DXF (100% FROZEN)
    doc2 = ezdxf.new("R2010")
    msp2 = doc2.modelspace()
    for layer, color in [("OUTLINE", 7), ("CUTOUT", 1), ("SENSORS", 3)]:
        doc2.layers.add(layer, color=color)
    osb = p_base["optical_subboard"]
    ox0, ox1 = osb["x_min"], osb["x_max"]
    oy0, oy1 = osb["y_min"], osb["y_max"]
    msp2.add_lwpolyline([(ox0, oy0), (ox1, oy0), (ox1, oy1), (ox0, oy1), (ox0, oy0)], dxfattribs={"layer": "OUTLINE"})
    sx0 = osb["center_xy"][0] - osb["thermal_slot_l"] / 2.0
    sx1 = osb["center_xy"][0] + osb["thermal_slot_l"] / 2.0
    sy0 = osb["thermal_slot_y"] - osb["thermal_slot_w"] / 2.0
    sy1 = osb["thermal_slot_y"] + osb["thermal_slot_w"] / 2.0
    msp2.add_lwpolyline([(sx0, sy0), (sx1, sy0), (sx1, sy1), (sx0, sy1), (sx0, sy0)], dxfattribs={"layer": "CUTOUT"})
    msp2.add_circle(tuple(osb["em7028_xy"]), 1.2, dxfattribs={"layer": "SENSORS"})
    msp2.add_circle(tuple(osb["tmp117_xy"]), 1.0, dxfattribs={"layer": "SENSORS"})
    fx, fy = osb["fpc_center_xy"]
    fsx, fsy = osb["fpc_size_xy"]
    msp2.add_lwpolyline([
        (fx - fsx / 2, fy - fsy / 2), (fx + fsx / 2, fy - fsy / 2),
        (fx + fsx / 2, fy + fsy / 2), (fx - fsx / 2, fy + fsy / 2),
        (fx - fsx / 2, fy - fsy / 2),
    ], dxfattribs={"layer": "SENSORS"})
    doc2.saveas(OUT_DXF / "base_optical_subboard_outline.dxf")

    # 3. Screen v2 L-Shaped 4L PCB DXF (45.30 x 35.80 mm bbox, EC06 cutout, 3x M1.4, -Y BLE keepout, synced hw-bot coords!)
    doc3 = ezdxf.new("R2010")
    msp3 = doc3.modelspace()
    for layer, color in [("OUTLINE", 7), ("KEEPOUT", 1), ("MOUNTING", 3), ("CONTACTS", 2), ("SENSORS", 5)]:
        doc3.layers.add(layer, color=color)

    pcb = p_scr["pcb"]
    mw, br, ec = pcb["main_wing"], pcb["side_bridge"], pcb["ec06_cutout"]
    # Closed L-shaped outer contour with recessed EC06 crown notch along +Y edge
    l_outline = [
        (mw["x_min"], mw["y_min"]),   # (-22.80, -18.00)
        (mw["x_max"], mw["y_min"]),   # (-4.40,  -18.00)
        (mw["x_max"], br["y_min"]),   # (-4.40,  +15.00)
        (br["x_max"], br["y_min"]),   # (+22.50, +15.00)
        (br["x_max"], br["y_max"]),   # (+22.50, +17.80)
        (ec["x_max"], mw["y_max"]),   # (-6.90,  +17.80)
        (ec["x_max"], ec["y_min"]),   # (-6.90,  +13.00)
        (ec["x_min"], ec["y_min"]),   # (-12.10, +13.00)
        (ec["x_min"], mw["y_max"]),   # (-12.10, +17.80)
        (mw["x_min"], mw["y_max"]),   # (-22.80, +17.80)
        (mw["x_min"], mw["y_min"]),   # close
    ]
    msp3.add_lwpolyline(l_outline, dxfattribs={"layer": "OUTLINE"})

    # -Y BLE Antenna 4L Full Keepout (Y in [-18.0, -11.2]) + Bottom L2 0827 motor keepout circle
    akx0, akx1 = pcb["antenna_keepout_x"]
    aky0, aky1 = pcb["antenna_keepout_y"]
    msp3.add_lwpolyline([(akx0, aky0), (akx1, aky0), (akx1, aky1), (akx0, aky1), (akx0, aky0)], dxfattribs={"layer": "KEEPOUT"})
    smot = p_scr["motor_0827"]
    msp3.add_circle(tuple(smot["center_xy"]), smot["dia"] / 2.0 + 0.20, dxfattribs={"layer": "KEEPOUT"})

    # 3x PCB M1.4 Mounting Holes (D=1.60mm bore + D=2.90mm keepout)
    sc = p_scr["screws_m14"]
    for sx, sy in sc["pcb_centers_xy"]:
        msp3.add_circle((sx, sy), sc["clearance_dia"] / 2.0, dxfattribs={"layer": "MOUNTING"})
        msp3.add_circle((sx, sy), sc["pcb_keepout_dia"] / 2.0, dxfattribs={"layer": "MOUNTING"})

    # Key wire/sensor markers (synced with hw-bot!)
    msp3.add_circle(tuple(pcb["j1_charge_pads_xy"]), 1.00, dxfattribs={"layer": "CONTACTS"})
    msp3.add_circle(tuple(pcb["j2_battery_pads_xy"]), 1.00, dxfattribs={"layer": "CONTACTS"})
    msp3.add_circle(tuple(pcb["spk_pads_xy"]), 0.90, dxfattribs={"layer": "CONTACTS"})
    msp3.add_circle(tuple(p_scr["hall_3d_tmag5273"]["center_xy"]), 1.40, dxfattribs={"layer": "SENSORS"})
    msp3.add_circle(tuple(p_scr["als_ltr329"]["sensor_xy"]), 0.95, dxfattribs={"layer": "SENSORS"})
    msp3.add_circle(tuple(p_scr["mic_spu0410"]["sensor_xy"]), 1.50, dxfattribs={"layer": "SENSORS"})
    doc3.saveas(OUT_DXF / "screen_pcb_outline.dxf")

    # 4. Dual Charging Dock PCB DXF (80.0 x 26.0 mm — 100% FROZEN!)
    doc4 = ezdxf.new("R2010")
    msp4 = doc4.modelspace()
    doc4.layers.add("OUTLINE", color=7)
    doc4.layers.add("CONTACTS", color=2)
    dx, dy = p_dock["pcb_len_x"] / 2.0, p_dock["pcb_wid_y"] / 2.0
    msp4.add_lwpolyline([(-dx, -dy), (dx, -dy), (dx, dy), (-dx, dy), (-dx, -dy)], dxfattribs={"layer": "OUTLINE"})
    for bay_x in (p_dock["base_bay_center_xy"][0], p_dock["screen_bay_center_xy"][0]):
        for py in (-4.0, 0.0, 4.0):
            msp4.add_circle((bay_x, py), 1.10, dxfattribs={"layer": "CONTACTS"})
    doc4.saveas(OUT_DXF / "charge_dock_pcb_outline.dxf")


def export_part(wp, name):
    stl_path = OUT_STL / f"{name}.stl"
    step_path = OUT_STEP / f"{name}.step"
    cq.exporters.export(wp, str(stl_path), exportType="STL", tolerance=0.02, angularTolerance=0.1)
    cq.exporters.export(wp, str(step_path), exportType="STEP")
    bb = wp.val().BoundingBox()
    print(f"  [OK] {name:34s} | vol={wp.val().Volume():8.1f} mm3 | bbox=({bb.xlen:.2f} x {bb.ylen:.2f} x {bb.zlen:.2f}) mm")


def main():
    parser = argparse.ArgumentParser(description="Generate Dyad Mechanical CAD STL/STEP/DXF exports.")
    parser.add_argument(
        "--base-bottom-only",
        action="store_true",
        help="Rebuild only EVT_base_bottom_shell (integrated baffle) and full assembly STEPs, keeping all frozen STLs/STEPs/DXFs untouched byte-for-byte.",
    )
    args = parser.parse_args()

    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    print(f"=== Generating Dyad Mechanical CAD ({PARAMS['version']}) ===")

    # Retire legacy standalone EVT_optical_baffle_em7028 exports (now monolithically integrated into EVT_base_bottom_shell)
    for retired in (OUT_STL / "EVT_optical_baffle_em7028.stl", OUT_STEP / "EVT_optical_baffle_em7028.step"):
        if retired.exists():
            retired.unlink()
            print(f"  [RETIRED] Removed standalone {retired.name} (integrated into EVT_base_bottom_shell)")

    # 1. Base Parts (P0_base_dummy & EVT_base_top_shell 100% frozen; EVT_base_bottom_shell integrates EM7028 optical baffle)
    base_top, base_bot = build_base_evt_shells(p_base)
    if not args.base_bottom_only:
        base_dummy = build_base_dummy(p_base)
        export_part(base_dummy, "P0_base_dummy")
        export_part(base_top, "EVT_base_top_shell")
    export_part(base_bot, "EVT_base_bottom_shell")

    # 2. Screen v2 (Plan B · 9.40mm) P0 32g Ballast Dummies & EVT Shell + Crown + Side Button
    scr_back, scr_bezel = build_screen_v2_shell(p_base, p_scr, delta_mm=0.0, dummy=False)
    crown_cap = build_screen_v2_crown_cap(p_base, p_scr)
    side_btn = build_screen_v2_side_button(p_base, p_scr)
    if not args.base_bottom_only:
        for delta in p_scr["dovetail_tooth"]["p0_delta_variants_mm"]:
            g_wall = round(p_scr["dovetail_tooth"]["g_wall"] + delta, 2)
            tag = f"P0_screen_v2_dummy_gap{int(round(g_wall * 100)):03d}"
            s = build_screen_v2_shell(p_base, p_scr, delta_mm=delta, dummy=True)
            export_part(s, tag)

        export_part(scr_back, "EVT_screen_v2_back_shell")
        export_part(scr_bezel, "EVT_screen_v2_front_bezel")
        export_part(crown_cap, "EVT_screen_v2_crown_cap")
        export_part(side_btn, "EVT_screen_v2_side_button")

        # 4. ChargeDock v2.1 Expanded Shell (94.0 x 52.8 x 16.0 mm)
        dock = build_charging_dock(p_base, p_scr, p_dock)
        export_part(dock, "EVT_charging_dock_dual_v21")

    # 5. Full Docked Assembly STEP (Base v2.0 w/ Integrated Optical Baffle + Screen v2 Plan B Full Internals!)
    internals = build_internal_reference_solids(p_base, p_scr, p_dock)
    assy = cq.Assembly(name="Dyad_V2_1_ScreenV2_Full_Assembly")
    assy.add(base_top, name="EVT_base_top_shell", color=cq.Color(0.15, 0.17, 0.20, 0.65))
    assy.add(base_bot, name="EVT_base_bottom_shell", color=cq.Color(0.20, 0.22, 0.26, 0.75))
    assy.add(scr_back, name="EVT_screen_v2_back_shell", color=cq.Color(0.22, 0.28, 0.36, 0.55))
    assy.add(scr_bezel, name="EVT_screen_v2_front_bezel", color=cq.Color(0.10, 0.12, 0.15, 0.85))
    assy.add(crown_cap, name="EVT_screen_v2_crown_cap", color=cq.Color(0.75, 0.77, 0.80, 1.0))
    assy.add(side_btn, name="EVT_screen_v2_side_button", color=cq.Color(0.18, 0.20, 0.24, 1.0))
    for k in (
        "base_main_pcb", "base_motor_0827", "base_e73", "base_battery_501420",
        "base_opt_pcb", "base_opt_fpc", "base_em7028", "base_tmp117", "base_optical_lens",
        "base_magnets", "base_whoop_pins",
        "screen_magnets", "screen_pcb", "screen_sf32lb52", "screen_motor_0827",
        "screen_crown_ec06", "screen_side_switch", "screen_battery_502030",
        "screen_speaker_1506", "screen_hall_tmag5273", "screen_als_ltr329",
        "screen_als_lightpipe", "screen_mic_spu0410", "screen_amoled_185",
    ):
        assy.add(internals[k], name=k)
    assy.save(str(OUT_STEP / "Dyad_V2_1_ScreenV2_Full_Assembly.step"))
    assy.save(str(OUT_STEP / "Dyad_V2_Full_Assembly.step"))
    print("  [OK] Dyad_V2_1_ScreenV2_Full_Assembly.step (+ Dyad_V2_Full_Assembly.step) exported")

    if not args.base_bottom_only:
        export_pcb_dxfs(p_base, p_scr, p_dock)
        print("  [OK] 4 PCB DXFs exported to mechanical/exports/dxf/")


if __name__ == "__main__":
    main()
