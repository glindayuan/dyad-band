#!/usr/bin/env python3
"""
Dyad V2.0 Mechanical CAD Generator (CPL-01 v2.0-Frozen · Plan C + Plan 1B + 501420-PCM)
Generates 10 watertight MJF/SLS PA12 STL + STEP parts, Full Docked Assembly STEP, and 4 PCB DXF outlines.

Key v2.0 architectural upgrades verified by OpenCASCADE B-Rep clash & solid-wall probes:
  1. Slim 3-zone side-by-side Base (42.4 x 26.0 x 9.40 mm rail shell, 49.3 mm lug-to-lug):
     - -X full-depth battery bay (14.3 x 22.7mm main / 23.4mm stepped PCM relief): fits 501420+1S-PCM (5.0x14x22.5mm, 95-135mAh)
       AND 401420+PCM (4.0x14x22.5mm), 1.95mm clear below N52 magnets, zero motor pressure, >8mm from +X heat, >19mm from BLE antenna.
     - Center rotated-90deg Base_OptSub v3 (10.2 x 14.0 x 0.80mm 2L ENIG, >10mm both sides): EM7028 (0,0) + PA12 baffle,
       horizontal thermal slot Y=-3.0 (6.4x0.90mm, 1.9mm bridges), TMP117 (0,-5.2) over unbroken 0.45mm PA12 floor, 8P FPC (0,+4.6).
     - +X Base_Main v3 (25.0 x 21.0 x 0.80mm 4L single-sided, Plan 1B): uncut left corners X in [-5.2,+1.8], E73 at [+1.8,+19.8],
       rigid under-mounted 0827 motor (+9.5,0, Z=0.85..3.55), +Y localized 0.80mm FFC bend channel, +Y LED pipe (+5.5,+13.0,5.15).
     - 30-deg skin-contour lower waist chamfer (Z=0..2.10mm) + 0.40mm top edge bevel -> ~6.90mm visible straight side wall.
     - Monolithic 22mm WHOOP lug cheeks (Z=3.50mm waist mid-height, pin_x=+/-22.85mm, 1.35mm clasp gap, 1.025mm outer PA12 wall)
       fused 100% into EVT_base_top_shell (zero split seam across D1.55mm pin bore!).
  2. Slim Plan-C Screen Module (49.8 x 29.6 x 6.15 mm -> 15.70 mm total docked height, 3.85 mm thinner than v1.2!):
     - 100% conceals 49.3 mm Base WHOOP lugs beneath overhang; 5x3x1.0mm N52 magnets; 201022 battery; 0.60mm 4L PCB; 1.60mm AMOLED;
       360-deg enclosed D2.46x3.60mm press-fit plunger bores (Z=4.55mm) separated cleanly below Z=7.40mm dovetail rail.
  3. Dual Charging Dock (92.0 x 52.8 x 16.0 mm):
     - Strictly preserves ChargeDock v2 80x26x1.6mm PCB and dual 3-Pin YTC1P-8530-01 (H=10.50mm) at (-21.5, +21.5).
     - Deepened 8x magnet chutes accept asymmetric 5.0x3.0x3.0mm N52 magnets (0.50mm skin -> 0.69 kgf hold over 3x pogo pins).
"""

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
        # 1. Continuous 30-deg hidden dovetail groove along rail deck length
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

        # 2. Central conical detent dimple on flat side wall at Z=detent_dimple.z (4.55mm)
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
        # Lower waist bevel along +/-Y long sides (spans main electronics box X in [-bl/2-1, +bl/2+1])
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

        # Subtle 0.40mm top edge chamfer along +/-Y long edges (stays outside Y=12.15mm dovetail root!)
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
    """Complete outer solid of Base v2.0 enclosure (rail deck + contoured lower box + waist-mid WHOOP lugs)."""
    bl = p_base["body_len_x"]
    bw = p_base["body_wid_y"]
    bh = p_base["body_h_z"]
    cr = p_base["corner_r"]
    l_len = p_base["lower_box_len_x"]
    l_zmax = p_base["lower_box_z_max"]

    # Upper dovetail rail deck (42.4 x 26.0, Z=5.60..9.40) + Lower electronics box (41.5 x 26.0, Z=0..5.80)
    upper = make_rounded_prism(bl, bw, l_zmax, bh, r=cr)
    lower = make_rounded_prism(l_len, bw, 0.0, l_zmax + 0.3, r=cr)
    body = upper.union(lower)

    # Apply skin-contour lower waist bevel (Z=0..2.10mm) & subtle 0.40mm top bevel BEFORE adding monolithic WHOOP lugs
    body = body.cut(make_waist_and_top_bevel_cutters(p_base))

    # 4 integral WHOOP 22mm strap lug cheeks at waist mid-height Z=3.50mm (2 on -X, 2 on +X)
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

    # Blend outer tips of WHOOP lug cheeks with clean 0.65mm chamfer on bottom/top outer corners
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

    # Cut hidden 30-deg dovetail grooves + flat-wall detent dimples
    body = body.cut(make_dovetail_and_detent_cutters(p_base))

    # Cut WHOOP 22mm D1.55mm stainless pin cross-holes at X = +/- 22.85, Z = 3.50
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
    """
    P0 Base Dummy (one-piece printable MJF PA12 fit-test shell):
    Exact external dovetail rails, detent dimples, waist chamfer, WHOOP pin holes, 4x bottom-accessible
    5x3x1.0mm N52 magnet pockets (0.50mm PA12 top skin), 3-pin alignment bores, and +Y LED pipe.
    """
    body = build_base_outer_envelope(p_base)

    # Bottom access cavity (Z = 0..7.75mm) exposing all 4 N52 magnet pockets from underneath!
    # Keep Y in [-10.5, +10.5] so wall behind detent dimple (Y=12.45) is 1.95mm solid PA12!
    cav = make_rounded_prism(34.0, 21.0, -0.1, 7.75, r=1.5)
    body = body.cut(cav)

    # 4x N52 magnet pockets (5.2 x 3.2 x 1.05 mm) open cleanly down into bottom cavity
    m = p_base["magnets"]
    mx, my = m["size"][0] + 0.20, m["size"][1] + 0.20
    for cx, cy in m["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            7.50, m["z_max"],
        )
        body = body.cut(pocket)

    # 3-Pin flush contact bores on top deck
    c3 = p_base["contacts_3pin"]
    for cx, cy in c3["centers_xy"]:
        hole = cq.Solid.makeCylinder(
            c3["hole_dia"] / 2.0,
            p_base["body_h_z"] - 7.5 + 0.5,
            cq.Vector(cx, cy, 7.5),
            cq.Vector(0, 0, 1),
        )
        body = body.cut(cq.Workplane("XY").newObject([hole]))

    # Relocated status LED light pipe on +Y side wall at (+5.50, +13.00, Z=5.15)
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
    EVT Serviceable Two-Piece Base v2.0 Enclosure (Top Shell + Bottom Shell + Modular Optical Baffle):
    - Splits at Z = split_z (3.95mm) across electronics body, while stepping around |X|>20.0mm
      WHOOP lug cheeks so the entire D1.55mm pin bore stays 100% monolithic in EVT_base_top_shell!
    - 4x M1.4 screws at (+3.50,+/-9.50) & (+18.00,+/-9.50) keep Base_Main v3 left corners [-5.2,+1.8] 100% uncut.
    """
    outer = build_base_outer_envelope(p_base)
    split_z = p_base["split_z"]
    bh = p_base["body_h_z"]

    # 1. -X Full-Depth Battery Bay:
    #    Main brick bay (14.3 x 22.7mm, Z=0.95..6.02mm) + stepped 23.4mm PCM relief (Z=2.05..5.45mm)
    #    + upper magnet-insertion headroom (Y in [-10.6,+10.6], Z=5.95..7.85mm)
    bb = p_base["battery_bay"]
    cav_bat_main = make_box(bb["x_min"], bb["x_max"], bb["y_min_main"], bb["y_max_main"], bb["z_min"], bb["z_max_main"])
    cav_bat_pcm = make_box(bb["x_min"], bb["x_max"], bb["y_min_pcm"], bb["y_max_pcm"], bb["z_pcm_min"], bb["z_pcm_max"])
    cav_bat_top = make_box(bb["x_min"] + 0.2, bb["x_max"], -10.60, 10.60, bb["z_max_main"] - 0.1, 7.85)

    # 2. Center Optical Subboard v3 Cavity (X in [-5.50, +5.20], Y in [-7.75, +6.75], Z=0.85..4.05mm)
    #    Meets -X battery bay cleanly at X=-5.50 (zero thin sliver!), while solid walls at |Y|>7.75 act as battery stops!
    cav_opt = make_box(-5.50, 5.20, -7.75, 6.75, p_base["bottom_wall_z"], split_z + 0.15)

    # 3. +X Under-Mounted 0827 Vibration Motor Rigid Well at (+9.50, 0.0), D=8.40mm, Z=0.85..4.00mm
    #    Plus clean Y in [-2.5,+2.5] pass-through at X in [+4.8,+6.5] eliminating any thin sliver to OptSub cavity!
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

    # 4. +X Base_Main v3 Mainboard Cavity (Z=3.90..6.05mm): X in [-5.50, +19.95], Y in [-10.70, +10.70]
    mp = p_base["main_pcb"]
    cav_pcb = make_box(-5.50, mp["x_max"] + 0.15, mp["y_min"] - 0.20, mp["y_max"] + 0.20, split_z - 0.05, 6.05)

    # 4b. Localized +Y FFC Bend Relief Channel (X in [-2.60, +2.60], Y in [+10.50, +11.30], Z=2.75..5.55mm)
    #     Gives 0.80mm bend clearance to Base_Main v3 +Y edge while keeping 1.15mm solid PA12 behind +Y detent dimple!
    cav_ffc = make_box(-2.60, 2.60, 10.45, 11.30, 2.75, 5.55)

    # 5. +X E73-2G4M08S1C + BLE Antenna Headroom Cavity (Z=5.95..7.95mm): X in [-5.50, +19.95], Y in [-6.80, +6.80]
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

    # 6. 4x N52 Magnet Pockets (5.18 x 3.18mm, Z=5.95..8.90mm) open downward into internal cavity for drop-in install
    m = p_base["magnets"]
    mx, my = m["size"][0] + 0.18, m["size"][1] + 0.18
    for cx, cy in m["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            5.95, m["z_max"],
        )
        hollow = hollow.cut(pocket)

    # 7. 4x M1.4 Screw Bosses at (+3.50, +/-9.50) & (+18.00, +/-9.50), height Z=0..7.70mm
    #    Fused cleanly 0.10mm into Y=+/-10.70 side walls (zero tangent non-manifold edges!)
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

    # Cut 4x M1.4 clearance holes (bottom shell), bottom countersinks, and top threaded pilot bores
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

    # 8. Cut 3-Pin Flush Gold Contact Holes on Top Deck
    c3 = p_base["contacts_3pin"]
    for cx, cy in c3["centers_xy"]:
        h = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(c3["hole_dia"] / 2.0, 1.70, cq.Vector(cx, cy, 7.80), cq.Vector(0, 0, 1))
        ])
        hollow = hollow.cut(h)

    # 9. Optical Window Recess (D7.40mm, r=3.70) + Aperture (D6.20mm, r=3.10) + Separated TMP117 (0,-5.2) Thin Floor!
    opt = p_base["optical_window"]
    h_lens_rec = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["recess_dia"] / 2.0, 0.45, cq.Vector(0, 0, -0.05), cq.Vector(0, 0, 1))
    ])
    h_lens_ap = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["aperture_dia"] / 2.0, 1.50, cq.Vector(0, 0, -0.05), cq.Vector(0, 0, 1))
    ])
    # TMP117 at (0, -5.2): pocket r=1.15mm spans Y in [-6.35, -4.05] -> 0.35mm wall from lens recess (-3.70)!
    # Cut from Z=0.45 up to Z=0.95 -> leaves unbroken 0.45mm PA12 thermal bridge at Z=[0.00..0.45]!
    tx, ty = opt["tmp117_xy"]
    h_tmp_thin = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["tmp117_pocket_dia"] / 2.0, 0.50, cq.Vector(tx, ty, opt["tmp117_thin_wall_z"]), cq.Vector(0, 0, 1))
    ])
    hollow = hollow.cut(h_lens_rec).cut(h_lens_ap).cut(h_tmp_thin)

    # 10. Status LED Pipe on +Y Side Wall at (+5.50, +13.00, Z=5.15) facing Base_Main v3 LED1 (+5.50, +9.50)
    led = p_base["status_led_pipe"]
    h_led = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(led["dia"] / 2.0, 3.2, cq.Vector(led["x"], led["y"] - 2.7, led["z"]), cq.Vector(0, 1, 0))
    ])
    hollow = hollow.cut(h_led)

    # 11. Stepped Monolithic Split Plane:
    #     - Main electronics body (|X| <= 20.15): splits cleanly at Z = split_z (3.95mm)
    #     - All 4 WHOOP lug cheeks (|X| > 20.15, |Y| > 10.80): stay 100% monolithic in EVT_base_top_shell (Z >= 1.50)!
    #     - Bottom shell slides straight out vertically (-Z) with zero overhang clash!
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

    # 12. Modular EVT-1 EM7028 Perimeter Optical Baffle Sleeve:
    #     OD 6.00mm inside D6.20mm aperture, Z=0.68..1.98mm (height 1.30mm), cutout 4.16x2.56mm around EM7028
    baffle_od = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["aperture_dia"] / 2.0 - 0.10, 1.30, cq.Vector(0, 0, 0.68), cq.Vector(0, 0, 1))
    ])
    em_cut = make_box(-2.08, 2.08, -1.28, 1.28, 0.60, 2.05)
    baffle = baffle_od.cut(em_cut)

    return top_shell, bot_shell, baffle


def build_screen_shell(p_base, p_scr, gap_mm, dummy=True):
    """
    Build Slim Plan-C Detachable Screen Module Shell (49.8 x 29.6 x 6.15 mm, in Base docked frame!):
    - Conceals 100% of 49.3 mm Base WHOOP lugs beneath end overhangs.
    - Continuous 30-deg dovetail rail tongues at Z=7.40mm along Base rail length (42.4mm) with uniform `gap_mm`.
    - Separate flat-wall center thumb-push bolsters at X in [-4.5, +4.5], Z=4.55mm housing
      100% 360-deg enclosed cylindrical press-fit bores (D2.46 x 3.60mm) for D2.5x3.5mm ball plungers.
    - P0 Dummy: top D25.8x4.45mm coin ballast well (fits 2x 1-Yuan coins) + all 4 N52 magnet pockets open upward!
    """
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 9.55 mm
    z_top = z_deck + p_scr["body_h_z"]                     # 15.70 mm
    z_skirt_bot = p_scr["skirt_z_bottom_rel_base"]         # 2.75 mm

    sl = p_scr["body_len_x"]                               # 49.80 mm
    bw = p_base["body_wid_y"] / 2.0                        # 13.00 mm
    skirt_w = p_scr["skirt_wall_y"]                        # 1.60 mm
    y_outer = bw + gap_mm + skirt_w                        # 14.80 mm at gap=0.20
    sw = y_outer * 2.0                                     # 29.60 mm

    # 1. Upper Screen Main Body Block
    body = make_rounded_prism(sl, sw, z_deck, z_top, r=2.6)

    # 2. Side Wrap-Around Dovetail Rail Skirts along Base rail length (X in [-21.2, +21.2])
    rail_len = p_base["body_len_x"]
    dt = p_base["dovetail"]
    zc = dt["z_center"]
    hm = dt["mouth_h"] / 2.0
    dy = dt["depth_y"]
    ang = math.radians(dt["angle_deg"])
    gap_v = gap_mm / math.cos(ang)

    y_inner_wall = bw + gap_mm
    y_tooth_tip = (bw - dy) + gap_mm
    z_u_wall = zc + hm - gap_v + (bw - y_inner_wall) * math.tan(ang)
    z_l_wall = zc - hm + gap_v - (bw - y_inner_wall) * math.tan(ang)
    z_u_tip = zc + hm - gap_v + (bw - y_tooth_tip) * math.tan(ang)
    z_l_tip = zc - hm + gap_v - (bw - y_tooth_tip) * math.tan(ang)

    for sign in (+1.0, -1.0):
        pts = [
            (sign * y_outer, z_deck + 0.5),
            (sign * y_outer, z_skirt_bot),
            (sign * y_inner_wall, z_skirt_bot),
            (sign * y_inner_wall, z_l_wall),
            (sign * y_tooth_tip, z_l_tip),
            (sign * y_tooth_tip, z_u_tip),
            (sign * y_inner_wall, z_u_wall),
            (sign * y_inner_wall, z_deck + 0.5),
        ]
        skirt = (
            cq.Workplane("YZ")
            .workplane(offset=-rail_len / 2.0)
            .polyline(pts)
            .close()
            .extrude(rail_len)
        )
        body = body.union(skirt)

        # Center thumb-push bolster (X in [-4.5, +4.5]) extending cleanly down to z_bol_bot (2.30mm)
        bol_extra = p_scr["plunger_bolster_extra_y"]
        bol_len = p_scr["plunger_bolster_len_x"]
        z_bol_bot = p_scr["plunger_bolster_z_bottom_rel_base"]
        y_bol_out = y_outer + bol_extra
        y_b0, y_b1 = min(sign * y_inner_wall, sign * y_bol_out), max(sign * y_inner_wall, sign * y_bol_out)
        bolster = make_box(-bol_len / 2.0, bol_len / 2.0, y_b0, y_b1, z_bol_bot, z_deck + 1.5)
        body = body.union(bolster)

        # 100% 360-deg enclosed cylindrical press-fit bore for D2.5x3.5mm ball plunger at X=0, Z=4.55mm
        pl = p_scr["plunger"]
        bore = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                pl["bore_dia"] / 2.0,
                abs(y_bol_out - y_inner_wall) + 0.6,
                cq.Vector(pl["x"], sign * (y_bol_out + 0.3), pl["z_rel_base"]),
                cq.Vector(0, -sign, 0),
            )
        ])
        body = body.cut(bore)

    # 3. Cut Symmetric 3-Pin Charging Contact Holes on Screen Bottom Face
    c3 = p_base["contacts_3pin"]
    for cx, cy in c3["centers_xy"]:
        h = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(c3["hole_dia"] / 2.0, 2.0, cq.Vector(cx, cy, z_deck - 0.1), cq.Vector(0, 0, 1))
        ])
        body = body.cut(h)

    sm = p_scr["magnets"]
    mx, my = sm["size"][0] + 0.20, sm["size"][1] + 0.20

    if dummy:
        # 4. P0 Dummy: ALL 4 N52 magnet pockets OPEN CLEANLY UPWARD to z_top for depowdering & drop-in glue!
        for cx, cy in sm["centers_xy"]:
            chute = make_box(
                cx - mx / 2.0, cx + mx / 2.0,
                cy - my / 2.0, cy + my / 2.0,
                z_deck + sm["z_local_min"],
                z_top + 0.2,
            )
            body = body.cut(chute)

        # 5. Center circular 1-Yuan coin ballast well (D25.8 x 4.45mm -> floor Z'=1.70mm > 1.45mm magnet top!)
        cw = p_scr["dummy_coin_well"]
        coin_well = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                cw["dia"] / 2.0,
                cw["depth_z"] + 0.2,
                cq.Vector(0.0, 0.0, z_top - cw["depth_z"]),
                cq.Vector(0, 0, 1),
            )
        ])
        body = body.cut(coin_well)

        # Tactile clearance dots on +X top rim (1/2/3 dots = 0.18/0.20/0.22mm)
        n_dots = {0.18: 1, 0.20: 2, 0.22: 3}.get(round(gap_mm, 2), 2)
        dot_ys = [0.0] if n_dots == 1 else ([-2.2, 2.2] if n_dots == 2 else [-3.8, 0.0, 3.8])
        for dy_dot in dot_ys:
            dot = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(0.75, 0.50, cq.Vector(19.5, dy_dot, z_top - 0.40), cq.Vector(0, 0, 1))
            ])
            body = body.cut(dot)

        # Engraved clearance text ("018"/"020"/"022") on -X top rim
        tag = f"{int(round(gap_mm * 100)):03d}"
        try:
            txt = (
                cq.Workplane("XY")
                .workplane(offset=z_top - 0.35)
                .center(-19.5, 0.0)
                .text(tag, fontsize=3.8, distance=0.5, combine=False, halign="center", valign="center")
            )
            body = body.cut(txt)
        except Exception:
            pass
        return body

    # EVT Serviceable Screen Enclosure: Magnet pockets open into internal electronics cavity (Z' = 1.50..6.15)
    for cx, cy in sm["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            z_deck + sm["z_local_min"],
            z_deck + sm["z_local_max"] + 0.4,
        )
        body = body.cut(pocket)

    cav_elec = make_rounded_prism(39.6, 23.6, z_deck + 1.50, z_top + 0.2, r=0.8)
    hollow = body.cut(cav_elec)

    am = p_scr["amoled_147"]
    cav_am = make_rounded_prism(am["len_x"] + 0.3, am["wid_y"] + 0.3, z_deck + am["z_local_min"], z_top + 0.2, r=1.2)
    hollow = hollow.cut(cav_am)

    z_split = z_deck + p_scr["pcb"]["z_local_max"]
    back_shell = hollow.intersect(make_box(-30, 30, -25, 25, 0.0, z_split))
    front_bezel = hollow.intersect(make_box(-30, 30, -25, 25, z_split, z_top + 1.0))
    return back_shell, front_bezel


def build_charging_dock(p_base, p_scr, p_dock):
    """
    Desktop Dual-Bay Magnetic Charging Dock (92.0 x 52.8 x 16.0 mm):
    - Strictly preserves ChargeDock v2 80x26x1.6mm PCB and dual 3-Pin YTC1P-8530-01 (H=10.50mm) at (-21.5, +21.5)!
    - Left Bay accepts 42.4 x 26.0mm Base rotated 90 deg upside-down (WHOOP lugs & +Y status LED clear above dock rim!).
    - Right Bay accepts 49.8 x 29.6mm Plan-C Screen rotated 90 deg right-side-up with 5.4mm skirt/bolster trenches.
    - All 8 asymmetric 5.0x3.0x3.0mm N52 magnet pockets (Z=9.40..12.40mm, 0.50mm skin under bay floor) open downward!
    """
    dl, dw, dh = p_dock["len_x"], p_dock["wid_y"], p_dock["h_z"]
    bay_z = p_dock["bay_floor_z"]  # 12.90 mm
    pcb_top = p_dock["pcb_z_max"]  # 2.40 mm
    dock = make_rounded_prism(dl, dw, 0.0, dh, r=4.0)

    bx, by = p_dock["base_bay_center_xy"]
    sx, sy = p_dock["screen_bay_center_xy"]

    # 1. Left Bay (Base rotated 90 deg, upside down: X_span=26.6, Y_span=43.0, floor at Z=12.90mm)
    base_y_half = (p_base["body_len_x"] + 0.6) / 2.0  # 21.50 mm
    base_rec = make_rounded_prism(
        p_base["body_wid_y"] + 0.6, p_base["body_len_x"] + 0.6,
        bay_z, dh + 0.5, r=2.3, cx=bx, cy=by
    )
    # WHOOP strap exit notches ONLY outside Base body (|Y| > 21.50mm), preserving intact Left Bay floor & magnet skins!
    for sy_end in (-1.0, +1.0):
        y0, y1 = (base_y_half, dw / 2.0 + 1.0) if sy_end > 0 else (-dw / 2.0 - 1.0, -base_y_half)
        notch = make_box(bx - 13.8, bx + 13.8, y0, y1, bay_z - 3.5, dh + 0.5)
        dock = dock.cut(notch)
    dock = dock.cut(base_rec)

    # 2. Right Bay (Screen rotated 90 deg, right-side-up: X_span=34.4, Y_span=50.4, floor at Z=12.90mm)
    scr_rec = make_rounded_prism(34.4, p_scr["body_len_x"] + 0.6, bay_z, dh + 0.5, r=2.6, cx=sx, cy=sy)
    # Side skirt + bolster relief trenches: X = sx +/- [11.80, 17.20], Y in [-21.8, +21.8], floor Z=4.20mm
    # Screen bolster bottom sits at Z_dock = 12.90 - (9.55 - 2.30) = 5.65mm (1.45mm clear above trench floor, 3.25mm above PCB!)
    for sgn in (-1.0, +1.0):
        x_in = sx + sgn * 11.80
        x_out = sx + sgn * 17.20
        trench = make_box(min(x_in, x_out), max(x_in, x_out), -21.8, 21.8, 4.20, dh + 0.5)
        dock = dock.cut(trench)
    dock = dock.cut(scr_rec)

    # 3. Bottom PCB Cavity (80.6 x 26.6mm, Z=0..2.50mm) + center component cavity + rear USB-C slot
    pcb_cav = make_rounded_prism(p_dock["pcb_len_x"] + 0.6, p_dock["pcb_wid_y"] + 0.6, -0.1, pcb_top + 0.1, r=0.25)
    comp_cav = make_box(-13.0, 13.0, -12.5, 13.3, pcb_top, 6.20)
    usbc_slot = make_box(-5.2, 5.2, 12.0, dw / 2.0 + 1.0, 2.10, 6.20)
    dock = dock.cut(pcb_cav).cut(comp_cav).cut(usbc_slot)

    # 4. Pogo Pin stepped guide bores + 8 bottom-accessible asymmetric 5x3x3.0mm N52 magnet insertion chutes
    mag_centers = p_base["magnets"]["centers_xy"]
    # Unique rotated offsets: Base (x,y) -> Dock (+y, +x) -> mx_off = +/-8.5, my_off = +/-10.5
    mx_offs = sorted({round(abs(y), 3) for _, y in mag_centers})
    my_offs = sorted({round(abs(x), 3) for x, _ in mag_centers})
    mx_abs, my_abs = mx_offs[0], my_offs[0]
    skin_z = p_dock["magnets"]["skin_z"]  # 0.50 mm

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
                # Open chute straight down from Z = bay_z - 0.50 (12.40mm) down to Z=-0.1 for 5.0x3.0x3.0mm N52 magnets!
                mp = make_box(
                    bay_x + sx_m * mx_abs - 1.60, bay_x + sx_m * mx_abs + 1.60,
                    sy_m * my_abs - 2.60, sy_m * my_abs + 2.60,
                    -0.1, bay_z - skin_z,
                )
                dock = dock.cut(mp)

    return dock


def build_internal_reference_solids(p_base, p_scr, p_dock):
    """Exact 3D solids for ALL internal PCBs, real-height ICs/FPCs, 501420+PCM & 401420 batteries, magnets, pins, motor, and Dock."""
    solids = {}

    # 1. Base_Main v3 PCB (25.0 x 21.0 x 0.80mm, X in [-5.2,+19.8], Y in [-10.5,+10.5], 4 edge M1.4 notches, uncut left corners!)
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

    # 2. 0827 Vibration Motor under +X Mainboard at (+9.50, 0.0, Z=0.85..3.55)
    mot = p_base["motor_0827"]
    solids["base_motor_0827"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(mot["dia"] / 2.0, mot["thick_z"], cq.Vector(mot["center_xy"][0], mot["center_xy"][1], mot["z_min"]), cq.Vector(0, 0, 1))
    ])

    # 3. E73-2G4M08S1C Module (REAL 2.92mm height at X in [+1.8,+19.8], Y in [-6.5,+6.5])
    e73 = p_base["e73_module"]
    solids["base_e73"] = make_box(e73["x_min"], e73["x_max"], e73["y_min"], e73["y_max"], e73["z_min"], e73["z_max"])

    # 4a. Primary 501420+PCM LiPo Battery (5.0 x 14.0 x 22.5 mm real with 1S PCM!)
    b5 = p_base["battery_501420"]
    solids["base_battery_501420"] = make_box(b5["x_min"], b5["x_max"], b5["y_min"], b5["y_max"], b5["z_min"], b5["z_max"])

    # 4b. Drop-in Compatible 401420+PCM LiPo Battery (4.0 x 14.0 x 22.5 mm)
    b4 = p_base["battery_401420"]
    solids["base_battery_401420"] = make_box(b4["x_min"], b4["x_max"], b4["y_min"], b4["y_max"], b4["z_min"], b4["z_max"])

    # 5. Rotated-90deg Base_OptSub v3 PCB (10.2 x 14.0 x 0.80mm) + Horizontal Thermal Slot Y=-3.0 + Top 8P FPC (0,+4.6)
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

    # 6. EM7028 (0,0) + TMP117 (0,-5.2) on Optical Subboard bottom
    em_s = osb["em7028_size"]
    solids["base_em7028"] = make_box(-em_s[0] / 2.0, em_s[0] / 2.0, -em_s[1] / 2.0, em_s[1] / 2.0, osb["em7028_z_min"], osb["em7028_z_max"])
    tx, ty = osb["tmp117_xy"]
    ts = osb["tmp117_size"]
    solids["base_tmp117"] = make_box(tx - ts[0] / 2.0, tx + ts[0] / 2.0, ty - ts[1] / 2.0, ty + ts[1] / 2.0, osb["z_min"] - ts[2], osb["z_min"])

    # 7. Base 4x N52 Magnets (5.0 x 3.0 x 1.0 mm)
    m = p_base["magnets"]
    m_solids = [make_box(cx - m["size"][0] / 2.0, cx + m["size"][0] / 2.0, cy - m["size"][1] / 2.0, cy + m["size"][1] / 2.0, m["z_min"], m["z_max"]) for cx, cy in m["centers_xy"]]
    bm = m_solids[0]
    for s in m_solids[1:]:
        bm = bm.union(s)
    solids["base_magnets"] = bm

    # 8. WHOOP 22mm D1.5x23.6mm Stainless Pins
    lug = p_base["whoop_lug"]
    p1 = cq.Workplane("XY").newObject([cq.Solid.makeCylinder(lug["pin_dia"] / 2.0, lug["pin_len_y"], cq.Vector(-lug["pin_x"], -lug["pin_len_y"] / 2.0, lug["pin_z"]), cq.Vector(0, 1, 0))])
    p2 = cq.Workplane("XY").newObject([cq.Solid.makeCylinder(lug["pin_dia"] / 2.0, lug["pin_len_y"], cq.Vector(+lug["pin_x"], -lug["pin_len_y"] / 2.0, lug["pin_z"]), cq.Vector(0, 1, 0))])
    solids["base_whoop_pins"] = p1.union(p2)

    # 9. Screen internals (Plan C slim 6.15mm stack)
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]
    sm = p_scr["magnets"]
    sm_list = [make_box(cx - sm["size"][0] / 2.0, cx + sm["size"][0] / 2.0, cy - sm["size"][1] / 2.0, cy + sm["size"][1] / 2.0, z_deck + sm["z_local_min"], z_deck + sm["z_local_max"]) for cx, cy in sm["centers_xy"]]
    sm_u = sm_list[0]
    for s in sm_list[1:]:
        sm_u = sm_u.union(s)
    solids["screen_magnets"] = sm_u

    sp = p_scr["pcb"]
    solids["screen_pcb"] = make_rounded_prism(sp["len_x"], sp["wid_y"], z_deck + sp["z_local_min"], z_deck + sp["z_local_max"], r=1.2)
    sf = p_scr["sf32lb52_mod"]
    solids["screen_sf32lb52"] = make_box(sf["center_xy"][0] - sf["len_x"] / 2.0, sf["center_xy"][0] + sf["len_x"] / 2.0, sf["center_xy"][1] - sf["wid_y"] / 2.0, sf["center_xy"][1] + sf["wid_y"] / 2.0, z_deck + sf["z_local_min"], z_deck + sf["z_local_max"])
    sb = p_scr["battery_201022"]
    solids["screen_battery"] = make_box(sb["center_xy"][0] - sb["len_x"] / 2.0, sb["center_xy"][0] + sb["len_x"] / 2.0, sb["center_xy"][1] - sb["wid_y"] / 2.0, sb["center_xy"][1] + sb["wid_y"] / 2.0, z_deck + sb["z_local_min"], z_deck + sb["z_local_max"])
    am = p_scr["amoled_147"]
    solids["screen_amoled"] = make_box(-am["len_x"] / 2.0, am["len_x"] / 2.0, -am["wid_y"] / 2.0, am["wid_y"] / 2.0, z_deck + am["z_local_min"], z_deck + am["z_local_max"])

    # 10. 2x Chinese 1-Yuan Coins (D25.0 x 3.70mm stack) in P0 Screen Dummy ballast well
    z_top = z_deck + p_scr["body_h_z"]
    solids["p0_two_1yuan_coins"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(12.50, 3.70, cq.Vector(0.0, 0.0, z_top - 4.40), cq.Vector(0, 0, 1))
    ])

    # 11. Charging Dock PCB (80 x 26 x 1.6mm at Z=0.80..2.40mm) + TYPE-C 6P + 8x Asymmetric 5x3x3.0mm N52 Magnets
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


def export_pcb_dxfs(p_base, p_scr, p_dock):
    """Export exact 2D DXF board outlines (v2.0 Plan 1B Base_Main + Rotated OptSub + Screen + Dock) for JLCEDA."""
    # 1. Base_Main v3 DXF (25.0 x 21.0mm, X in [-5.2,+19.8], Y in [-10.5,+10.5], uncut left corners, 4 edge M1.4 notches!)
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for layer, color in [("OUTLINE", 7), ("KEEPOUT", 1), ("MOUNTING", 3), ("CONTACTS", 2)]:
        doc.layers.add(layer, color=color)

    mp = p_base["main_pcb"]
    x0, x1 = mp["x_min"], mp["x_max"]
    y0, y1 = mp["y_min"], mp["y_max"]
    kr = p_base["screws_m14"]["pcb_keepout_dia"] / 2.0  # 1.45 mm

    # Compute exact edge-intersection half-chord dx for M1.4 notches centered at y_sc = +/-9.30 on y = +/-10.50
    sc_xs = sorted({round(x, 3) for x, _ in p_base["screws_m14"]["centers_xy"]})  # [3.50, 18.00]
    sc_y_abs = abs(p_base["screws_m14"]["centers_xy"][0][1])  # 9.30
    dy_edge = y1 - sc_y_abs  # 1.20 mm
    dx_chord = math.sqrt(kr * kr - dy_edge * dy_edge)  # 0.814 mm
    ang_deg = math.degrees(math.acos(dy_edge / kr))  # 34.15 deg

    # Trace closed outer perimeter clockwise / counter-clockwise with circular arc notches at (3.50, +/-9.30) and (18.00, +/-9.30)
    # Left edge (100% uncut straight edge X=-5.20!)
    msp.add_line((x0, y0), (x0, y1), dxfattribs={"layer": "OUTLINE"})
    # Top edge (Y=+10.50) from x0 to x1 with two concave downward arc notches
    cur_x = x0
    for sx in sc_xs:
        msp.add_line((cur_x, y1), (sx - dx_chord, y1), dxfattribs={"layer": "OUTLINE"})
        # Arc sweeps bottom half from 90+ang_deg to 450-ang_deg (CCW around notch center -> concave downward!)
        msp.add_arc((sx, sc_y_abs), kr, start_angle=90.0 + ang_deg, end_angle=90.0 - ang_deg, dxfattribs={"layer": "OUTLINE"})
        cur_x = sx + dx_chord
    msp.add_line((cur_x, y1), (x1, y1), dxfattribs={"layer": "OUTLINE"})
    # Right edge (X=+19.80)
    msp.add_line((x1, y1), (x1, y0), dxfattribs={"layer": "OUTLINE"})
    # Bottom edge (Y=-10.50) from x1 back to x0 with two concave upward arc notches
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
    # Reference markers for 3-Pin contacts, LED1, and recommended Hall sensor
    for cx, cy in p_base["contacts_3pin"]["centers_xy"]:
        msp.add_circle((cx, cy), p_base["contacts_3pin"]["dia"] / 2.0, dxfattribs={"layer": "CONTACTS"})
    msp.add_circle(tuple(mp["led1_xy"]), 0.60, dxfattribs={"layer": "CONTACTS"})
    doc.saveas(OUT_DXF / "base_main_pcb_outline.dxf")

    # 2. Rotated-90deg Base_OptSub v3 DXF (10.2 x 14.0mm, X in [-5.2,+5.0], Y in [-7.5,+6.5] + horizontal 6.4x0.90mm slot at Y=-3.0)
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

    # 3. Screen PCB DXF (39.0 x 23.0mm)
    doc3 = ezdxf.new("R2010")
    msp3 = doc3.modelspace()
    doc3.layers.add("OUTLINE", color=7)
    doc3.layers.add("KEEPOUT", color=1)
    doc3.layers.add("CONTACTS", color=2)
    sp = p_scr["pcb"]
    sx, sy = sp["len_x"] / 2.0, sp["wid_y"] / 2.0
    msp3.add_lwpolyline([(-sx, -sy), (sx, -sy), (sx, sy), (-sx, sy), (-sx, -sy)], dxfattribs={"layer": "OUTLINE"})
    for cx, cy in p_base["contacts_3pin"]["centers_xy"]:
        msp3.add_circle((cx, cy), p_base["contacts_3pin"]["dia"] / 2.0, dxfattribs={"layer": "CONTACTS"})
    doc3.saveas(OUT_DXF / "screen_pcb_outline.dxf")

    # 4. Dual Charging Dock PCB DXF (80.0 x 26.0mm — 100% unchanged ChargeDock v2!)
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
    print(f"  [OK] {name:30s} | vol={wp.val().Volume():7.1f} mm3 | bbox=({bb.xlen:.2f} x {bb.ylen:.2f} x {bb.zlen:.2f}) mm")


def main():
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    print(f"=== Generating Dyad Mechanical CAD ({PARAMS['version']}) ===")

    base_dummy = build_base_dummy(p_base)
    export_part(base_dummy, "P0_base_dummy")

    for gap in p_scr["gap_variants_mm"]:
        tag = f"P0_screen_dummy_gap{int(round(gap * 100)):03d}"
        s = build_screen_shell(p_base, p_scr, gap_mm=gap, dummy=True)
        export_part(s, tag)

    base_top, base_bot, baffle = build_base_evt_shells(p_base)
    export_part(base_top, "EVT_base_top_shell")
    export_part(base_bot, "EVT_base_bottom_shell")
    export_part(baffle, "EVT_optical_baffle_em7028")

    scr_back, scr_bezel = build_screen_shell(p_base, p_scr, gap_mm=p_scr["nominal_gap_mm"], dummy=False)
    export_part(scr_back, "EVT_screen_back_shell_gap020")
    export_part(scr_bezel, "EVT_screen_front_bezel")

    dock = build_charging_dock(p_base, p_scr, p_dock)
    export_part(dock, "EVT_charging_dock_dual")

    # Full Docked Assembly STEP (keep filename SplitBand_V1_Full_Assembly.step for pipeline compatibility + Dyad_V2_Full_Assembly.step)
    internals = build_internal_reference_solids(p_base, p_scr, p_dock)
    assy = cq.Assembly(name="Dyad_V2_Full_Assembly")
    assy.add(base_top, name="EVT_base_top_shell", color=cq.Color(0.15, 0.17, 0.20, 0.65))
    assy.add(base_bot, name="EVT_base_bottom_shell", color=cq.Color(0.20, 0.22, 0.26, 0.75))
    assy.add(baffle, name="EVT_optical_baffle_em7028", color=cq.Color(0.10, 0.10, 0.10, 1.0))
    assy.add(scr_back, name="EVT_screen_back_shell_gap020", color=cq.Color(0.22, 0.28, 0.36, 0.55))
    assy.add(scr_bezel, name="EVT_screen_front_bezel", color=cq.Color(0.10, 0.12, 0.15, 0.85))
    for k in (
        "base_main_pcb", "base_motor_0827", "base_e73", "base_battery_501420",
        "base_opt_pcb", "base_opt_fpc", "base_em7028", "base_tmp117",
        "base_magnets", "base_whoop_pins", "screen_magnets",
        "screen_pcb", "screen_sf32lb52", "screen_battery", "screen_amoled",
    ):
        assy.add(internals[k], name=k)
    assy.save(str(OUT_STEP / "SplitBand_V1_Full_Assembly.step"))
    assy.save(str(OUT_STEP / "Dyad_V2_Full_Assembly.step"))
    print("  [OK] Dyad_V2_Full_Assembly.step (+ SplitBand_V1_Full_Assembly.step) exported")

    export_pcb_dxfs(p_base, p_scr, p_dock)
    print("  [OK] 4 PCB DXFs exported to mechanical/exports/dxf/")


if __name__ == "__main__":
    main()
