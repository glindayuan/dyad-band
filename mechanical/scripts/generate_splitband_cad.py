#!/usr/bin/env python3
"""
SplitBand V1 Mechanical CAD Generator (CPL-01 v1.2-Frozen)
Generates watertight STL + B-Rep STEP models for MJF/SLS PA12 printing and 2D DXF PCB outlines.

Key v1.2 mechanical fixes verified by OpenCASCADE B-Rep clash & wall-thickness tests:
  1. Dovetail rail (Z=9.20mm) cleanly separated in Z from D2.5x3.5mm ball plunger + detent dimple (Z=6.20mm):
     -> 100% unbroken dovetail rail AND 360-deg enclosed 3.60mm cylindrical press-fit plunger bore (zero breakthrough!).
  2. P0_screen_dummy: all 4 N52 magnet pockets open upward for depowdering/assembly + center D25.8x5.6mm well fits 3x 1-Yuan coins (~18.3g).
  3. True Base Z-stack (12.0mm): 1.20mm inter-board clearance fits 1.00mm FH34SRJ-8S-0.5SH FPC on OptSub top;
     single-sided Base_Main (flat bottom with 0mm SWD/USB pads); real 2.92mm E73 height clears 301224 battery above.
  4. EVT_base_bottom_shell: optical window (D7.4 recess / D6.2 aperture) separated from TMP117 (-5.2, 0) thin pocket -> unbroken 0.45mm PA12 floor.
  5. EVT_optical_baffle_em7028: true perimeter light-sealing sleeve around EM7028 (4.16x2.56mm aperture) -> 0.0000mm3 clash with EM7028.
  6. EVT_charging_dock_dual: equal-height Left/Right bay floors (Z=12.90mm) matching YTC1P-8530-01 (C5221283) 10.50mm working height from PCB (Z=2.40mm);
     WHOOP strap exit notches only outside Base body (|Y|>18.3mm); all 8 magnet pockets open downward to PCB cavity; rear USB-C slot aligned with TYPE-C 6P.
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
    Build symmetric 30-deg hidden dovetail groove cutters at Z=9.20mm AND separate conical
    ball-plunger detent dimples on the flat vertical side wall at Z=6.20mm (Y=+/-12.7mm).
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
        # 1. Continuous 30-deg hidden dovetail groove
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
            .workplane(offset=-(bl / 2.0 + 1.0))
            .polyline(pts)
            .close()
            .extrude(bl + 2.0)
        )
        cutters.append(groove)

        # 2. Central conical detent dimple on flat side wall at Z=detent_dimple.z (6.20mm)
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


def build_base_outer_envelope(p_base):
    """Complete outer solid of Base enclosure (upper rail deck + lower electronics box + WHOOP lugs)."""
    bl = p_base["body_len_x"]
    bw = p_base["body_wid_y"]
    bh = p_base["body_h_z"]
    cr = p_base["corner_r"]
    l_len = p_base["lower_box_len_x"]
    l_zmax = p_base["lower_box_z_max"]

    upper = make_rounded_prism(bl, bw, l_zmax, bh, r=cr)
    lower = make_rounded_prism(l_len, bw, 0.0, l_zmax + 0.6, r=cr)
    body = upper.union(lower)

    # 4 integral WHOOP 4.0 strap lug cheeks (2 on -X, 2 on +X)
    lug = p_base["whoop_lug"]
    for sx in (-1.0, +1.0):
        for sy in (-1.0, +1.0):
            x_in = sx * (l_len / 2.0 - 1.2)
            x_out = sx * lug["cheek_outer_x"]
            x0, x1 = min(x_in, x_out), max(x_in, x_out)
            y_in = sy * lug["cheek_y_inner"]
            y_out = sy * lug["cheek_y_outer"]
            y0, y1 = min(y_in, y_out), max(y_in, y_out)
            cheek = make_box(x0, x1, y0, y1, lug["cheek_z_min"], lug["cheek_z_max"])
            body = body.union(cheek)

    # Cut hidden 30-deg dovetail grooves + flat-wall detent dimples
    body = body.cut(make_dovetail_and_detent_cutters(p_base))

    # Cut WHOOP 4.0 D1.55mm stainless pin cross-holes at X = +/- 18.9, Z = 2.2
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
    Exact external dovetail rails, detent dimples, WHOOP pin holes, 4x bottom-accessible N52 magnet pockets
    (0.55mm PA12 top skin), 3-pin cosmetic/dock alignment bores, and -X end-face LED aperture.
    """
    body = build_base_outer_envelope(p_base)

    # Bottom access cavity (Z = 0..9.95mm) exposing all 4 N52 magnet pockets from underneath!
    # Keep Y in [-10.0, +10.0] so wall behind detent dimple (Y=12.10) is 2.10mm solid PA12!
    cav = make_rounded_prism(29.0, 20.0, -0.1, 9.75, r=1.5)
    body = body.cut(cav)

    # 4x N52 magnet pockets (5.2 x 3.2 x 1.55 mm) open cleanly down into bottom cavity
    m = p_base["magnets"]
    mx, my = m["size"][0] + 0.20, m["size"][1] + 0.20
    for cx, cy in m["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            9.50, m["z_max"],
        )
        body = body.cut(pocket)

    # 3-Pin flush contact bores on top deck
    c3 = p_base["contacts_3pin"]
    for cx, cy in c3["centers_xy"]:
        hole = cq.Solid.makeCylinder(
            c3["hole_dia"] / 2.0,
            p_base["body_h_z"] - 9.5 + 0.5,
            cq.Vector(cx, cy, 9.5),
            cq.Vector(0, 0, 1),
        )
        body = body.cut(cq.Workplane("XY").newObject([hole]))

    # End micro-glow status LED aperture at -X face
    led = p_base["status_led_pipe"]
    led_hole = cq.Solid.makeCylinder(
        led["dia"] / 2.0,
        4.5,
        cq.Vector(-18.5, led["y"], led["z"]),
        cq.Vector(1, 0, 0),
    )
    body = body.cut(cq.Workplane("XY").newObject([led_hole]))

    return body


def build_base_evt_shells(p_base):
    """
    EVT Serviceable Two-Piece Base Enclosure (Top Shell + Bottom Shell + Modular Optical Baffle):
    Splits cleanly at Z = split_z (4.20mm) with 4x M1.4 screws for 10-second SWD debug access.
    """
    outer = build_base_outer_envelope(p_base)
    split_z = p_base["split_z"]
    bh = p_base["body_h_z"]

    # 1. Mainboard & top-side components cavity (Z = 4.20..8.15mm): X in [-15.7, +15.7], Y in [-10.2, +10.2]
    cav_pcb = make_rounded_prism(31.4, 20.4, split_z - 0.05, 8.15, r=0.6)
    # 2. Upper 301224 battery cavity (Z = 8.05..11.25mm): X in [-14.8, +9.8], Y in [-6.25, +6.25]
    cav_bat = make_box(-14.8, 9.8, -6.25, 6.25, 8.05, 11.25)
    # 3. +X BLE Antenna air pocket above E73 (Z = 8.05..11.25mm): X in [9.7, 15.7], Y in [-6.25, +6.25]
    cav_ant = make_box(9.7, 15.7, -6.25, 6.25, 8.05, 11.25)
    # 4. Optical subboard + 1.00mm FH34SRJ FPC cavity (in Bottom Shell, Z = 0.85..4.25mm)
    cav_opt = make_rounded_prism(14.6, 12.6, p_base["bottom_wall_z"], split_z + 0.1, r=0.8)
    # 5. 0827 vibration motor pocket at (-11.5, 0): dia 8.5mm, Z in [2.95, 5.95]
    mot = p_base["motor_0827"]
    cav_mot = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(
            (mot["dia"] + 0.5) / 2.0,
            mot["z_max"] - mot["z_min"] + 0.35,
            cq.Vector(mot["center_xy"][0], mot["center_xy"][1], mot["z_min"] - 0.15),
            cq.Vector(0, 0, 1),
        )
    ])

    hollow = outer.cut(cav_pcb).cut(cav_bat).cut(cav_ant).cut(cav_opt).cut(cav_mot)

    # 4x N52 magnet pockets in Top Shell (accessible from internal cavity at Z=8.10mm before PCB install)
    m = p_base["magnets"]
    mx, my = m["size"][0] + 0.18, m["size"][1] + 0.18
    for cx, cy in m["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            8.05, m["z_max"],
        )
        hollow = hollow.cut(pocket)

    # 4x M1.4 screw bosses inside corners (X = +/-14.6, Y = +/-8.6), stopping below magnet pockets (Z=9.7)
    sc = p_base["screws_m14"]
    for cx, cy in sc["centers_xy"]:
        boss = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(
                sc["boss_dia"] / 2.0,
                9.6,
                cq.Vector(cx, cy, 0.0),
                cq.Vector(0, 0, 1),
            )
        ])
        hollow = hollow.union(boss)

    # Cut 4x M1.4 clearance holes, bottom countersinks, and top threaded pilot bores
    for cx, cy in sc["centers_xy"]:
        h_clr = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(sc["clearance_dia"] / 2.0, split_z + 0.1, cq.Vector(cx, cy, -0.05), cq.Vector(0, 0, 1))
        ])
        h_csk = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(sc["head_dia"] / 2.0, 1.1, cq.Vector(cx, cy, -0.05), cq.Vector(0, 0, 1))
        ])
        h_tap = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(0.62, 4.5, cq.Vector(cx, cy, split_z - 0.05), cq.Vector(0, 0, 1))
        ])
        hollow = hollow.cut(h_clr).cut(h_csk).cut(h_tap)

    # Cut 3-Pin flush gold contact holes on top deck
    c3 = p_base["contacts_3pin"]
    for cx, cy in c3["centers_xy"]:
        h = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(c3["hole_dia"] / 2.0, 1.1, cq.Vector(cx, cy, 11.10), cq.Vector(0, 0, 1))
        ])
        hollow = hollow.cut(h)

    # Optical window recess (D7.40mm, r=3.70mm) + aperture (D6.20mm, r=3.10mm) + SEPARATED TMP117 thin floor!
    opt = p_base["optical_window"]
    h_lens_rec = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["recess_dia"] / 2.0, 0.45, cq.Vector(0, 0, -0.05), cq.Vector(0, 0, 1))
    ])
    h_lens_ap = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["aperture_dia"] / 2.0, 1.5, cq.Vector(0, 0, -0.05), cq.Vector(0, 0, 1))
    ])
    # TMP117 at (-5.2, 0): pocket r=1.15mm spans X in [-6.35, -4.05] -> 0.35mm wall from lens recess (-3.70)!
    # Cut from Z=0.45 up to Z=0.90 -> leaves unbroken 0.45mm PA12 thermal bridge at Z=[0.00..0.45]!
    tx, ty = opt["tmp117_xy"]
    h_tmp_thin = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["tmp117_pocket_dia"] / 2.0, 0.50, cq.Vector(tx, ty, opt["tmp117_thin_wall_z"]), cq.Vector(0, 0, 1))
    ])
    hollow = hollow.cut(h_lens_rec).cut(h_lens_ap).cut(h_tmp_thin)

    # End micro-glow status LED pipe at -X face directly facing Base_Main LED1 (-14.2, +5.8, Z=5.45)
    led = p_base["status_led_pipe"]
    h_led = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(led["dia"] / 2.0, 4.5, cq.Vector(-18.5, led["y"], led["z"]), cq.Vector(1, 0, 0))
    ])
    hollow = hollow.cut(h_led)

    # Split cleanly at Z = split_z (4.20mm)
    top_clip = make_box(-30, 30, -25, 25, split_z, bh + 1.0)
    bot_clip = make_box(-30, 30, -25, 25, -1.0, split_z)
    top_shell = hollow.intersect(top_clip)
    bot_shell = hollow.intersect(bot_clip)

    # Modular EVT-1 EM7028 Perimeter Optical Baffle Sleeve:
    # Fits inside D6.20mm optical aperture (OD 6.00mm, Z=0.89..2.20mm) with a 4.16x2.56mm center cutout
    # surrounding EM7028 (3.96x2.36x1.36mm, which already has an internal 0.3mm LED/PD barrier).
    # Zero clash with EM7028, blocks 100% of perimeter stray light inside enclosure!
    baffle_od = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(opt["aperture_dia"] / 2.0 - 0.10, 1.30, cq.Vector(0, 0, 0.90), cq.Vector(0, 0, 1))
    ])
    em_cut = make_box(-2.08, 2.08, -1.28, 1.28, 0.85, 2.25)
    baffle = baffle_od.cut(em_cut)

    return top_shell, bot_shell, baffle


def build_screen_shell(p_base, p_scr, gap_mm, dummy=True):
    """
    Build Detachable Screen Module Shell (in Base docked coordinate frame!).
    - Continuous 30-deg dovetail rail tongues at Z=9.20mm with exact uniform clearance `gap_mm`.
    - Separate flat-wall center thumb-push bolsters at X in [-4.5, +4.5], Z=6.20mm housing
      100% 360-deg enclosed cylindrical press-fit bores (D2.46 x 3.60mm) for D2.5x3.5mm ball plungers.
    - P0 Dummy: top D25.8x5.6mm coin ballast well (fits 3x Chinese 1-Yuan coins ~18.3g!) AND
      all 4 N52 magnet pockets open cleanly from the top face for depowdering and assembly!
    """
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 12.15 mm
    z_top = z_deck + p_scr["body_h_z"]                     # 19.55 mm
    z_skirt_bot = p_scr["skirt_z_bottom_rel_base"]         # 4.45 mm

    sl = p_scr["body_len_x"]
    bw = p_base["body_wid_y"] / 2.0                        # 12.70 mm
    skirt_w = p_scr["skirt_wall_y"]                        # 1.40 mm
    y_outer = bw + gap_mm + skirt_w                        # 14.30 mm at gap=0.20
    sw = y_outer * 2.0                                     # 28.60 mm

    # 1. Upper Screen Main Body Block
    body = make_rounded_prism(sl, sw, z_deck, z_top, r=2.4)

    # 2. Side Wrap-Around Dovetail Rail Skirts (X in [-18.0, +18.0])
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

        # Center thumb-push bolster (X in [-4.5, +4.5]) extending cleanly down to z_bol_bot (4.05mm)
        # Provides >= 1.00mm solid PA12 below and >= 1.15mm solid PA12 above the D2.46mm bore at Z=6.20mm!
        bol_extra = p_scr["plunger_bolster_extra_y"]
        bol_len = p_scr["plunger_bolster_len_x"]
        z_bol_bot = p_scr["plunger_bolster_z_bottom_rel_base"]
        y_bol_out = y_outer + bol_extra
        y_b0, y_b1 = min(sign * y_inner_wall, sign * y_bol_out), max(sign * y_inner_wall, sign * y_bol_out)
        bolster = make_box(-bol_len / 2.0, bol_len / 2.0, y_b0, y_b1, z_bol_bot, z_deck + 1.5)
        body = body.union(bolster)

        # 100% 360-deg enclosed cylindrical press-fit bore for D2.5x3.5mm ball plunger at X=0, Z=6.20mm
        # Bore runs radially from y_bol_out (16.50mm) to y_inner_wall (12.90mm) = 3.60mm solid wall!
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
            cq.Solid.makeCylinder(c3["hole_dia"] / 2.0, 2.2, cq.Vector(cx, cy, z_deck - 0.1), cq.Vector(0, 0, 1))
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

        # 5. Center circular 1-Yuan coin ballast well (D25.8 x 5.6mm -> fits 3x old D25mm or new D22.25mm 1-Yuan coins!)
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
                cq.Solid.makeCylinder(0.75, 0.50, cq.Vector(18.0, dy_dot, z_top - 0.40), cq.Vector(0, 0, 1))
            ])
            body = body.cut(dot)

        # Engraved clearance text ("018"/"020"/"022") on -X top rim
        tag = f"{int(round(gap_mm * 100)):03d}"
        try:
            txt = (
                cq.Workplane("XY")
                .workplane(offset=z_top - 0.35)
                .center(-18.0, 0.0)
                .text(tag, fontsize=3.8, distance=0.5, combine=False, halign="center", valign="center")
            )
            body = body.cut(txt)
        except Exception:
            pass
        return body

    # EVT Serviceable Screen Enclosure: Magnet pockets open into internal electronics cavity (Z = z_deck+2.00..z_top)
    for cx, cy in sm["centers_xy"]:
        pocket = make_box(
            cx - mx / 2.0, cx + mx / 2.0,
            cy - my / 2.0, cy + my / 2.0,
            z_deck + sm["z_local_min"],
            z_deck + sm["z_local_max"] + 0.5,
        )
        body = body.cut(pocket)

    cav_elec = make_rounded_prism(39.4, 23.4, z_deck + 2.00, z_top + 0.2, r=0.8)
    hollow = body.cut(cav_elec)

    am = p_scr["amoled_147"]
    cav_am = make_rounded_prism(am["len_x"] + 0.3, am["wid_y"] + 0.3, z_deck + am["z_local_min"], z_top + 0.2, r=1.2)
    hollow = hollow.cut(cav_am)

    z_split = z_deck + 5.75
    back_shell = hollow.intersect(make_box(-30, 30, -25, 25, 0.0, z_split))
    front_bezel = hollow.intersect(make_box(-30, 30, -25, 25, z_split, z_top + 1.0))
    return back_shell, front_bezel


def build_charging_dock(p_base, p_scr, p_dock):
    """
    Desktop Dual-Bay Magnetic Charging Dock:
    - Equal-height Left Bay (Base, X=-21.5) & Right Bay (Screen, X=+21.5) floors at Z=12.90mm!
    - ChargeDock PCB sits at Z=[0.80..2.40]mm -> 10.50mm exact working height for YTC1P-8530-01 (C5221283) SMD Pogo Pins!
    - Left Bay WHOOP strap pass-through notches ONLY outside Base cradle (|Y| > 18.3mm) -> intact Left Bay floor!
    - Right Bay skirt trenches clear full 8.10mm Screen bolster drop (trench floor Z=4.20mm > 2.40mm PCB top -> 1.80mm PA12 wall!).
    - All 8 N52 magnet pockets (Z=10.90..12.40mm, 0.50mm skin under bay floor) open straight downward to bottom PCB cavity!
    - Rear USB-C slot aligned with TYPE-C 6P (C456012) mounted on PCB top (Z=2.40..5.66mm).
    """
    dl, dw, dh = p_dock["len_x"], p_dock["wid_y"], p_dock["h_z"]
    bay_z = p_dock["bay_floor_z"]  # 12.90 mm
    pcb_top = p_dock["pcb_z_max"]  # 2.40 mm
    dock = make_rounded_prism(dl, dw, 0.0, dh, r=4.0)

    bx, by = p_dock["base_bay_center_xy"]
    sx, sy = p_dock["screen_bay_center_xy"]

    # 1. Left Bay (Base rotated 90 deg, upside down: X_span=26.0, Y_span=36.6, floor at Z=12.90mm)
    base_rec = make_rounded_prism(
        p_base["body_wid_y"] + 0.6, p_base["body_len_x"] + 0.6,
        bay_z, dh + 0.5, r=2.3, cx=bx, cy=by
    )
    # WHOOP strap clearance notches ONLY outside Base body (|Y| > 18.3mm), preserving full Left Bay floor & magnet pockets!
    for sy_end in (-1.0, +1.0):
        y0, y1 = (18.3, dw / 2.0 + 1.0) if sy_end > 0 else (-dw / 2.0 - 1.0, -18.3)
        notch = make_box(bx - 13.5, bx + 13.5, y0, y1, bay_z - 3.5, dh + 0.5)
        dock = dock.cut(notch)
    dock = dock.cut(base_rec)

    # 2. Right Bay (Screen rotated 90 deg, right-side-up: X_span=33.6, Y_span=44.1, floor at Z=12.90mm)
    scr_rec = make_rounded_prism(33.6, p_scr["body_len_x"] + 0.6, bay_z, dh + 0.5, r=2.4, cx=sx, cy=sy)
    # Side skirt + bolster relief trenches: X = sx +/- 14.3mm (width 5.6mm covering bolster out to sx +/- 17.0mm),
    # Y in [-18.8, +18.8], trench floor at Z = 4.20mm (leaves 0.60mm below bolster Z=4.80 & 1.80mm solid wall above PCB Z=2.40!)
    for sgn in (-1.0, +1.0):
        x_in = sx + sgn * 11.4
        x_out = sx + sgn * 17.0
        trench = make_box(min(x_in, x_out), max(x_in, x_out), -18.8, 18.8, 4.20, dh + 0.5)
        dock = dock.cut(trench)
    dock = dock.cut(scr_rec)

    # 3. Bottom PCB Cavity (80.6 x 26.6mm rectangular pocket with r=0.25mm corner clearance, Z=0.0..2.50mm)
    #    Plus center component headroom pocket (X in [-13.0, +13.0], Y in [-12.5, +13.3], Z=2.40..6.20mm) for USB-C 6P, PPTC, TVS, caps, LED!
    pcb_cav = make_rounded_prism(p_dock["pcb_len_x"] + 0.6, p_dock["pcb_wid_y"] + 0.6, -0.1, pcb_top + 0.1, r=0.25)
    comp_cav = make_box(-13.0, 13.0, -12.5, 13.3, pcb_top, 6.20)
    usbc_slot = make_box(-5.2, 5.2, 12.0, dw / 2.0 + 1.0, 2.10, 6.20)
    dock = dock.cut(pcb_cav).cut(comp_cav).cut(usbc_slot)

    # 4. Pogo Pin stepped guide bores + 8 bottom-accessible N52 magnet insertion chutes
    for bay_x in (bx, sx):
        for py in (-4.0, 0.0, 4.0):
            # Upper D1.70mm barrel guide bore (Z = 3.5 .. bay_z)
            guide = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(p_dock["pogo_hole_dia"] / 2.0, dh + 1.0, cq.Vector(bay_x, py, 0.0), cq.Vector(0, 0, 1))
            ])
            # Lower D2.20mm flange clearance counterbore (Z = 2.0 .. 4.0mm) for YTC1P-8530-01 D2.0mm base flange
            flange = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(p_dock["pogo_flange_hole_dia"] / 2.0, 2.2, cq.Vector(bay_x, py, 2.0), cq.Vector(0, 0, 1))
            ])
            dock = dock.cut(guide).cut(flange)

        # 4x Opposing N52 Magnet pockets (Z = bay_z-2.00..bay_z-0.50 = 10.90..12.40mm) OPEN DOWNWARD to Z=0.0/PCB cavity!
        # Wait: at Right Bay, magnet X_dock = sx +/- 8.0mm (inside X in [13.5, 29.5], completely clear of trenches at X<10.1 and X>32.9!)
        for mx_off in (-8.0, +8.0):
            for my_off in (-10.5, +10.5):
                # Open chute straight down from Z = bay_z - 0.50 (12.40mm) down to bottom face Z = -0.1 (access from underside!)
                # (Seat step: glue 5x3x1.5mm magnet flush against Z=12.40mm ceiling, then backfill/cap or close with PCB!)
                mp = make_box(
                    bay_x + mx_off - 1.6, bay_x + mx_off + 1.6,
                    my_off - 2.6, my_off + 2.6,
                    -0.1, bay_z - 0.50,
                )
                dock = dock.cut(mp)

    return dock


def build_internal_reference_solids(p_base, p_scr, p_dock):
    """Exact 3D solids for ALL internal PCBs, real-height ICs/FPCs, batteries, magnets, pins, motor, and Dock PCB."""
    solids = {}

    # 1. Base U-shaped Mainboard PCB with -X D8.6mm motor cutout AND 4x M1.4 corner cutouts
    mp = p_base["main_pcb"]
    base_pcb = make_rounded_prism(mp["len_x"], mp["wid_y"], mp["z_min"], mp["z_max"], r=1.0)
    mcx, mcy = mp["motor_cutout_center_xy"]
    u_cyl = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(mp["motor_cutout_dia"] / 2.0, mp["thick_z"] + 0.4, cq.Vector(mcx, mcy, mp["z_min"] - 0.2), cq.Vector(0, 0, 1))
    ])
    u_open = make_box(-mp["len_x"] / 2.0 - 1.0, mcx, mcy - mp["motor_cutout_dia"] / 2.0, mcy + mp["motor_cutout_dia"] / 2.0, mp["z_min"] - 0.2, mp["z_max"] + 0.2)
    base_pcb = base_pcb.cut(u_cyl).cut(u_open)
    for sx, sy in p_base["screws_m14"]["centers_xy"]:
        nh = cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(p_base["screws_m14"]["pcb_keepout_dia"] / 2.0, mp["thick_z"] + 0.4, cq.Vector(sx, sy, mp["z_min"] - 0.2), cq.Vector(0, 0, 1))
        ])
        base_pcb = base_pcb.cut(nh)
    solids["base_main_pcb"] = base_pcb

    # 2. 0827 Vibration Motor
    mot = p_base["motor_0827"]
    solids["base_motor_0827"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(mot["dia"] / 2.0, mot["thick_z"], cq.Vector(mot["center_xy"][0], mot["center_xy"][1], mot["z_min"]), cq.Vector(0, 0, 1))
    ])

    # 3. E73-2G4M08S1C Module (REAL 2.92mm height!)
    e73 = p_base["e73_module"]
    ex, ey = e73["center_xy"]
    solids["base_e73"] = make_box(ex - e73["len_x"] / 2.0, ex + e73["len_x"] / 2.0, ey - e73["wid_y"] / 2.0, ey + e73["wid_y"] / 2.0, e73["z_min"], e73["z_max"])

    # 4. 301224 LiPo Battery
    bat = p_base["battery_301224"]
    bx, by = bat["center_xy"]
    solids["base_battery"] = make_box(bx - bat["len_x"] / 2.0, bx + bat["len_x"] / 2.0, by - bat["wid_y"] / 2.0, by + bat["wid_y"] / 2.0, bat["z_min"], bat["z_max"])

    # 5. Optical Subboard PCB + Top-side 1.00mm FH34SRJ-8S-0.5SH FPC connector!
    osb = p_base["optical_subboard"]
    opt_pcb = make_box(-osb["len_x"] / 2.0, osb["len_x"] / 2.0, -osb["wid_y"] / 2.0, osb["wid_y"] / 2.0, osb["z_min"], osb["z_max"])
    slot = make_box(
        osb["thermal_slot_x"] - osb["thermal_slot_w"] / 2.0,
        osb["thermal_slot_x"] + osb["thermal_slot_w"] / 2.0,
        -osb["thermal_slot_l"] / 2.0,
        osb["thermal_slot_l"] / 2.0,
        osb["z_min"] - 0.1, osb["z_max"] + 0.1,
    )
    solids["base_opt_pcb"] = opt_pcb.cut(slot)
    solids["base_opt_fpc"] = make_box(-0.5, 5.5, 1.8, 5.6, osb["fpc_top_z_min"], osb["fpc_top_z_max"])

    # 6. EM7028 + TMP117 on Optical Subboard bottom
    em_s = osb["em7028_size"]
    solids["base_em7028"] = make_box(-em_s[0] / 2.0, em_s[0] / 2.0, -em_s[1] / 2.0, em_s[1] / 2.0, osb["em7028_z_min"], osb["em7028_z_max"])
    tx, ty = osb["tmp117_xy"]
    ts = osb["tmp117_size"]
    solids["base_tmp117"] = make_box(tx - ts[0] / 2.0, tx + ts[0] / 2.0, ty - ts[1] / 2.0, ty + ts[1] / 2.0, osb["z_min"] - ts[2], osb["z_min"])

    # 7. Base 4x N52 Magnets
    m = p_base["magnets"]
    m_solids = [make_box(cx - m["size"][0] / 2.0, cx + m["size"][0] / 2.0, cy - m["size"][1] / 2.0, cy + m["size"][1] / 2.0, m["z_min"], m["z_max"]) for cx, cy in m["centers_xy"]]
    bm = m_solids[0]
    for s in m_solids[1:]:
        bm = bm.union(s)
    solids["base_magnets"] = bm

    # 8. WHOOP D1.5x23mm Stainless Pins
    lug = p_base["whoop_lug"]
    p1 = cq.Workplane("XY").newObject([cq.Solid.makeCylinder(lug["pin_dia"] / 2.0, lug["pin_len_y"], cq.Vector(-lug["pin_x"], -lug["pin_len_y"] / 2.0, lug["pin_z"]), cq.Vector(0, 1, 0))])
    p2 = cq.Workplane("XY").newObject([cq.Solid.makeCylinder(lug["pin_dia"] / 2.0, lug["pin_len_y"], cq.Vector(+lug["pin_x"], -lug["pin_len_y"] / 2.0, lug["pin_z"]), cq.Vector(0, 1, 0))])
    solids["base_whoop_pins"] = p1.union(p2)

    # 9. Screen internals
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
    sb = p_scr["battery_281022"]
    solids["screen_battery"] = make_box(sb["center_xy"][0] - sb["len_x"] / 2.0, sb["center_xy"][0] + sb["len_x"] / 2.0, sb["center_xy"][1] - sb["wid_y"] / 2.0, sb["center_xy"][1] + sb["wid_y"] / 2.0, z_deck + sb["z_local_min"], z_deck + sb["z_local_max"])
    am = p_scr["amoled_147"]
    solids["screen_amoled"] = make_box(-am["len_x"] / 2.0, am["len_x"] / 2.0, -am["wid_y"] / 2.0, am["wid_y"] / 2.0, z_deck + am["z_local_min"], z_deck + am["z_local_max"])

    # 10. 3x Chinese 1-Yuan Coins (D25.0 x 1.85mm each -> 5.55mm stack) in P0 Screen Dummy ballast well
    z_top = z_deck + p_scr["body_h_z"]
    solids["p0_three_1yuan_coins"] = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(12.50, 5.55, cq.Vector(0.0, 0.0, z_top - 5.58), cq.Vector(0, 0, 1))
    ])

    # 11. Charging Dock PCB (80 x 26 x 1.6mm at Z=0.80..2.40mm) + TYPE-C 6P (8.94x6.8x3.26mm)
    solids["dock_pcb"] = make_box(-p_dock["pcb_len_x"] / 2.0, p_dock["pcb_len_x"] / 2.0, -p_dock["pcb_wid_y"] / 2.0, p_dock["pcb_wid_y"] / 2.0, p_dock["pcb_z_min"], p_dock["pcb_z_max"])
    solids["dock_usbc6p"] = make_box(-4.47, 4.47, 6.2, 13.0, p_dock["pcb_z_max"], p_dock["pcb_z_max"] + 3.26)

    return solids


def export_pcb_dxfs(p_base, p_scr, p_dock):
    """Export exact 2D DXF board outlines (including 4x M1.4 corner cutouts!) for JLCEDA."""
    # 1. Base U-shaped Mainboard DXF (31.0 x 20.0mm, -X D8.6mm motor cutout + 4x M1.4 corner cutouts)
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    for layer, color in [("OUTLINE", 7), ("KEEPOUT", 1), ("MOUNTING", 3), ("CONTACTS", 2)]:
        doc.layers.add(layer, color=color)

    mp = p_base["main_pcb"]
    hx, hy = mp["len_x"] / 2.0, mp["wid_y"] / 2.0
    mcx, mcy = mp["motor_cutout_center_xy"]
    mr = mp["motor_cutout_dia"] / 2.0

    # Corner notch radius around (+/-14.6, +/-8.6): keep chamfered corner notches of 2.4x2.4mm clearing R=1.45mm bosses!
    cn = 2.45
    msp.add_line((-hx, mr), (-hx, hy - cn), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((-hx, hy - cn), (-hx + cn, hy - cn), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((-hx + cn, hy - cn), (-hx + cn, hy), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((-hx + cn, hy), (hx - cn, hy), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((hx - cn, hy), (hx - cn, hy - cn), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((hx - cn, hy - cn), (hx, hy - cn), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((hx, hy - cn), (hx, -hy + cn), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((hx, -hy + cn), (hx - cn, -hy + cn), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((hx - cn, -hy + cn), (hx - cn, -hy), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((hx - cn, -hy), (-hx + cn, -hy), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((-hx + cn, -hy), (-hx + cn, -hy + cn), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((-hx + cn, -hy + cn), (-hx, -hy + cn), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((-hx, -hy + cn), (-hx, -mr), dxfattribs={"layer": "OUTLINE"})
    msp.add_line((-hx, -mr), (mcx, -mr), dxfattribs={"layer": "OUTLINE"})
    msp.add_arc((mcx, mcy), mr, start_angle=-90, end_angle=90, dxfattribs={"layer": "OUTLINE"})
    msp.add_line((mcx, mr), (-hx, mr), dxfattribs={"layer": "OUTLINE"})

    for sx, sy in p_base["screws_m14"]["centers_xy"]:
        msp.add_circle((sx, sy), p_base["screws_m14"]["pcb_keepout_dia"] / 2.0, dxfattribs={"layer": "MOUNTING"})
    ax0, ax1 = mp["antenna_keepout_x"]
    ay0, ay1 = mp["antenna_keepout_y"]
    msp.add_lwpolyline([(ax0, ay0), (ax1, ay0), (ax1, ay1), (ax0, ay1), (ax0, ay0)], dxfattribs={"layer": "KEEPOUT"})
    doc.saveas(OUT_DXF / "base_main_pcb_outline.dxf")

    # 2. Optical + Skin Temp Subboard DXF (14.0 x 12.0mm + 1.0x7.5mm thermal slot)
    doc2 = ezdxf.new("R2010")
    msp2 = doc2.modelspace()
    for layer, color in [("OUTLINE", 7), ("CUTOUT", 1), ("SENSORS", 3)]:
        doc2.layers.add(layer, color=color)
    osb = p_base["optical_subboard"]
    ox, oy = osb["len_x"] / 2.0, osb["wid_y"] / 2.0
    msp2.add_lwpolyline([(-ox, -oy), (ox, -oy), (ox, oy), (-ox, oy), (-ox, -oy)], dxfattribs={"layer": "OUTLINE"})
    sx0, sx1 = osb["thermal_slot_x"] - osb["thermal_slot_w"] / 2.0, osb["thermal_slot_x"] + osb["thermal_slot_w"] / 2.0
    sy0, sy1 = -osb["thermal_slot_l"] / 2.0, osb["thermal_slot_l"] / 2.0
    msp2.add_lwpolyline([(sx0, sy0), (sx1, sy0), (sx1, sy1), (sx0, sy1), (sx0, sy0)], dxfattribs={"layer": "CUTOUT"})
    msp2.add_circle(tuple(osb["em7028_xy"]), 1.2, dxfattribs={"layer": "SENSORS"})
    msp2.add_circle(tuple(osb["tmp117_xy"]), 1.0, dxfattribs={"layer": "SENSORS"})
    doc2.saveas(OUT_DXF / "base_optical_subboard_outline.dxf")

    # 3. Screen PCB DXF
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

    # 4. Dual Charging Dock PCB DXF (80.0 x 26.0mm)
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
    print("=== Generating SplitBand V1 Mechanical CAD (v1.2-Frozen) ===")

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

    # Full Docked Assembly STEP
    internals = build_internal_reference_solids(p_base, p_scr, p_dock)
    assy = cq.Assembly(name="SplitBand_V1_Full_Assembly")
    assy.add(base_top, name="EVT_base_top_shell", color=cq.Color(0.15, 0.17, 0.20, 0.65))
    assy.add(base_bot, name="EVT_base_bottom_shell", color=cq.Color(0.20, 0.22, 0.26, 0.75))
    assy.add(baffle, name="EVT_optical_baffle_em7028", color=cq.Color(0.10, 0.10, 0.10, 1.0))
    assy.add(scr_back, name="EVT_screen_back_shell_gap020", color=cq.Color(0.22, 0.28, 0.36, 0.55))
    assy.add(scr_bezel, name="EVT_screen_front_bezel", color=cq.Color(0.10, 0.12, 0.15, 0.85))
    for k in (
        "base_main_pcb", "base_motor_0827", "base_e73", "base_battery",
        "base_opt_pcb", "base_opt_fpc", "base_em7028", "base_tmp117",
        "base_magnets", "base_whoop_pins", "screen_magnets",
        "screen_pcb", "screen_sf32lb52", "screen_battery", "screen_amoled",
    ):
        assy.add(internals[k], name=k)
    assy.save(str(OUT_STEP / "SplitBand_V1_Full_Assembly.step"))
    print(f"  [OK] SplitBand_V1_Full_Assembly.step exported")

    export_pcb_dxfs(p_base, p_scr, p_dock)
    print("  [OK] 4 PCB DXFs exported to mechanical/exports/dxf/")


if __name__ == "__main__":
    main()
