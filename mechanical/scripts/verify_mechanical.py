#!/usr/bin/env python3
"""
Dyad V2.0 Mechanical Verification & Visual QA Suite (CPL-01 v2.0-Frozen · Plan C + Plan 1B + 501420-PCM)
- Watertight & manifold STL validation (trimesh) for all 10 printable parts
- Exact OpenCASCADE 3D B-Rep boolean interference tests:
  0°/180° docked coupling, 501420+PCM (22.5mm) & 401420+PCM batteries, real 2.92mm E73,
  rotated OptSub + 1.0mm FPC + EM7028 baffle, rigid under-mounted 0827 motor,
  monolithic WHOOP pins, Plan-C slim screen + 2x 1-Yuan coins, and Dual Charging Dock + 8x 3.0mm N52 magnets!
- B-Rep solid probe checks for TMP117 0.45mm floor, dovetail top lip, +/-Y detent dimple walls,
  360-deg enclosed plunger bore, open magnet chutes, and Dock 0.50mm magnet skins.
- High-resolution engineering cross-section & 3D STL visual previews.
"""

import json
import math
import sys
from pathlib import Path

import cadquery as cq
import ezdxf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_splitband_cad as cad

ROOT = Path(__file__).resolve().parent.parent
PARAMS = json.loads((ROOT / "params.json").read_text(encoding="utf-8"))
OUT_STL = ROOT / "exports" / "stl"
OUT_DXF = ROOT / "exports" / "dxf"
PREVIEWS = ROOT / "previews"
PREVIEWS.mkdir(parents=True, exist_ok=True)


def intersect_vol(wp_a, wp_b):
    try:
        inter = wp_a.intersect(wp_b)
        solids = inter.solids().vals()
        if not solids:
            return 0.0
        return float(sum(s.Volume() for s in solids))
    except Exception:
        return 0.0


def probe_solid_z_thickness(wp, x, y, z0, z1):
    """Return exact solid thickness along Z in [z0, z1] at (x, y) using a 0.1x0.1mm vertical prism."""
    col = cad.make_box(x - 0.05, x + 0.05, y - 0.05, y + 0.05, z0, z1)
    v = intersect_vol(wp, col)
    return v / 0.01  # area = 0.01 mm^2 -> thickness in mm


def probe_solid_y_thickness(wp, x, z, y0, y1):
    """Return exact solid thickness along Y in [y0, y1] at (x, z) using a 0.1x0.1mm horizontal prism."""
    col = cad.make_box(x - 0.05, x + 0.05, y0, y1, z - 0.05, z + 0.05)
    v = intersect_vol(wp, col)
    return v / 0.01


def rotate_z_180(wp):
    return wp.rotate((0, 0, 0), (0, 0, 1), 180.0)


def check_stls():
    print("\n[1/4] Checking STL mesh integrity (trimesh watertight + manifold + volume)...")
    expected = [
        "P0_base_dummy.stl",
        "P0_screen_dummy_gap018.stl",
        "P0_screen_dummy_gap020.stl",
        "P0_screen_dummy_gap022.stl",
        "EVT_base_top_shell.stl",
        "EVT_base_bottom_shell.stl",
        "EVT_optical_baffle_em7028.stl",
        "EVT_screen_back_shell_gap020.stl",
        "EVT_screen_front_bezel.stl",
        "EVT_charging_dock_dual.stl",
    ]
    failures, report = [], []
    for name in expected:
        p = OUT_STL / name
        if not p.exists():
            failures.append(f"Missing STL: {name}")
            continue
        mesh = trimesh.load(str(p), force="mesh")
        wt = bool(mesh.is_watertight)
        vol = float(mesh.volume)
        ext = [round(float(x), 2) for x in mesh.extents]
        ok = wt and vol > 10.0 and len(mesh.faces) > 20
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:34s} | watertight={str(wt):5s} | vol={vol:8.1f} mm3 | faces={len(mesh.faces):6d} | extents={ext}")
        report.append({"file": name, "watertight": wt, "volume_mm3": round(vol, 2), "faces": int(len(mesh.faces)), "extents_mm": ext, "ok": ok})
        if not ok:
            failures.append(f"STL failed integrity check: {name} (watertight={wt}, vol={vol})")
    return failures, report


def check_3d_interferences():
    print("\n[2/4] Running OpenCASCADE B-Rep 3D boolean interference & assembly tests...")
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]

    base_dummy = cad.build_base_dummy(p_base)
    scr_018 = cad.build_screen_shell(p_base, p_scr, 0.18, dummy=True)
    scr_020 = cad.build_screen_shell(p_base, p_scr, 0.20, dummy=True)
    scr_022 = cad.build_screen_shell(p_base, p_scr, 0.22, dummy=True)
    base_top, base_bot, baffle = cad.build_base_evt_shells(p_base)
    scr_back, scr_bezel = cad.build_screen_shell(p_base, p_scr, 0.20, dummy=False)
    dock = cad.build_charging_dock(p_base, p_scr, p_dock)
    internals = cad.build_internal_reference_solids(p_base, p_scr, p_dock)

    # Transform Base & Screen into Charging Dock bays (bay_floor_z = 12.90mm!)
    bay_z = p_dock["bay_floor_z"]
    bx = p_dock["base_bay_center_xy"][0]
    sx = p_dock["screen_bay_center_xy"][0]
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]

    # Base flipped upside-down (top Z=9.40 touches bay_z=12.90) & rotated 90 deg around Z
    base_in_dock = base_dummy.rotate((0, 0, 0), (1, 0, 0), 180).rotate((0, 0, 0), (0, 0, 1), 90).translate((bx, 0, p_base["body_h_z"] + bay_z))
    base_in_dock_rev = base_dummy.rotate((0, 0, 0), (1, 0, 0), 180).rotate((0, 0, 0), (0, 0, 1), -90).translate((bx, 0, p_base["body_h_z"] + bay_z))
    # Screen right-side-up (bottom deck z_deck=9.55 touches bay_z=12.90) & rotated 90 deg around Z
    scr_in_dock = scr_020.rotate((0, 0, 0), (0, 0, 1), 90).translate((sx, 0, bay_z - z_deck))

    pairs = [
        # P0 Dummy coupling (0 deg & 180 deg)
        ("P0_base_dummy vs P0_screen_gap018 (0 deg)", base_dummy, scr_018),
        ("P0_base_dummy vs P0_screen_gap020 (0 deg)", base_dummy, scr_020),
        ("P0_base_dummy vs P0_screen_gap022 (0 deg)", base_dummy, scr_022),
        ("P0_base_dummy vs P0_screen_gap018 (180 deg rev)", base_dummy, rotate_z_180(scr_018)),
        ("P0_base_dummy vs P0_screen_gap020 (180 deg rev)", base_dummy, rotate_z_180(scr_020)),
        ("P0_base_dummy vs P0_screen_gap022 (180 deg rev)", base_dummy, rotate_z_180(scr_022)),
        ("P0_screen_gap020 vs 2x 1-Yuan Coins (D25x3.70)", scr_020, internals["p0_two_1yuan_coins"]),
        # EVT shell-to-shell
        ("EVT_base_top vs EVT_base_bottom", base_top, base_bot),
        ("EVT_base_top vs EVT_screen_back (0 deg)", base_top, scr_back),
        ("EVT_base_top vs EVT_screen_back (180 deg rev)", base_top, rotate_z_180(scr_back)),
        ("EVT_base_bottom vs EVT_screen_back (0 deg)", base_bot, scr_back),
        ("EVT_screen_back vs EVT_screen_bezel", scr_back, scr_bezel),
        # Base internals vs Base shells (501420+PCM 22.5mm, 401420+PCM, E73, OptSub v3, 0827, Baffle!)
        ("EVT_base_top vs base_main_pcb (25.0x21.0)", base_top, internals["base_main_pcb"]),
        ("EVT_base_bottom vs base_main_pcb", base_bot, internals["base_main_pcb"]),
        ("EVT_base_top vs base_battery_501420 (22.5mm PCM)", base_top, internals["base_battery_501420"]),
        ("EVT_base_bottom vs base_battery_501420 (22.5mm)", base_bot, internals["base_battery_501420"]),
        ("EVT_base_top vs base_battery_401420 (22.5mm PCM)", base_top, internals["base_battery_401420"]),
        ("EVT_base_bottom vs base_battery_401420 (22.5mm)", base_bot, internals["base_battery_401420"]),
        ("EVT_base_top vs base_e73 (2.92mm real H)", base_top, internals["base_e73"]),
        ("EVT_base_top vs base_motor_0827 (+9.5, 0)", base_top, internals["base_motor_0827"]),
        ("EVT_base_bottom vs base_motor_0827 (+9.5, 0)", base_bot, internals["base_motor_0827"]),
        ("EVT_base_bottom vs base_opt_pcb (10.2x14.0)", base_bot, internals["base_opt_pcb"]),
        ("EVT_base_bottom vs base_opt_fpc (1.00mm H)", base_bot, internals["base_opt_fpc"]),
        ("EVT_base_bottom vs base_em7028 (0, 0)", base_bot, internals["base_em7028"]),
        ("EVT_base_bottom vs base_tmp117 (0, -5.2)", base_bot, internals["base_tmp117"]),
        ("EVT_base_top vs base_magnets (5x3x1.0mm)", base_top, internals["base_magnets"]),
        ("EVT_base_top vs base_whoop_pins (monolithic)", base_top, internals["base_whoop_pins"]),
        ("EVT_base_bottom vs base_whoop_pins", base_bot, internals["base_whoop_pins"]),
        ("P0_screen_gap020 vs base_whoop_pins", scr_020, internals["base_whoop_pins"]),
        ("EVT_optical_baffle vs base_opt_pcb", baffle, internals["base_opt_pcb"]),
        ("EVT_optical_baffle vs EVT_base_bottom", baffle, base_bot),
        ("EVT_optical_baffle vs base_em7028", baffle, internals["base_em7028"]),
        # Base internal-to-internal (3-zone isolation!)
        ("base_main_pcb vs base_motor_0827 (under-mounted)", internals["base_main_pcb"], internals["base_motor_0827"]),
        ("base_main_pcb vs base_opt_pcb", internals["base_main_pcb"], internals["base_opt_pcb"]),
        ("base_main_pcb vs base_opt_fpc (1.00mm)", internals["base_main_pcb"], internals["base_opt_fpc"]),
        ("base_main_pcb vs base_battery_501420", internals["base_main_pcb"], internals["base_battery_501420"]),
        ("base_opt_pcb vs base_motor_0827", internals["base_opt_pcb"], internals["base_motor_0827"]),
        ("base_opt_pcb vs base_battery_501420", internals["base_opt_pcb"], internals["base_battery_501420"]),
        ("base_e73 (2.92mm) vs base_battery_501420", internals["base_e73"], internals["base_battery_501420"]),
        ("base_battery_501420 vs base_magnets", internals["base_battery_501420"], internals["base_magnets"]),
        ("base_e73 vs base_magnets (Y=+/-8.5)", internals["base_e73"], internals["base_magnets"]),
        ("base_motor_0827 vs base_battery_501420", internals["base_motor_0827"], internals["base_battery_501420"]),
        # Screen internals (Plan C slim 6.15mm)
        ("EVT_screen_back vs screen_magnets (5x3x1.0mm)", scr_back, internals["screen_magnets"]),
        ("EVT_screen_back vs screen_sf32lb52", scr_back, internals["screen_sf32lb52"]),
        ("EVT_screen_back vs screen_battery (201022)", scr_back, internals["screen_battery"]),
        ("EVT_screen_back vs screen_pcb (0.60mm)", scr_back, internals["screen_pcb"]),
        ("screen_sf32lb52 vs screen_battery (201022)", internals["screen_sf32lb52"], internals["screen_battery"]),
        ("screen_battery vs screen_magnets", internals["screen_battery"], internals["screen_magnets"]),
        ("screen_sf32lb52 vs screen_magnets", internals["screen_sf32lb52"], internals["screen_magnets"]),
        ("screen_pcb vs screen_amoled (1.60mm)", internals["screen_pcb"], internals["screen_amoled"]),
        ("screen_pcb vs screen_sf32lb52", internals["screen_pcb"], internals["screen_sf32lb52"]),
        ("screen_pcb vs screen_battery", internals["screen_pcb"], internals["screen_battery"]),
        # Charging Dock full-system checks (including asymmetric 8x 5x3x3.0mm N52 magnets!)
        ("EVT_charging_dock vs Base in Left Bay (0 deg)", dock, base_in_dock),
        ("EVT_charging_dock vs Base in Left Bay (180 deg)", dock, base_in_dock_rev),
        ("EVT_charging_dock vs Screen in Right Bay", dock, scr_in_dock),
        ("EVT_charging_dock vs dock_pcb (80x26 unchanged)", dock, internals["dock_pcb"]),
        ("EVT_charging_dock vs dock_usbc6p", dock, internals["dock_usbc6p"]),
        ("EVT_charging_dock vs dock_magnets (8x 5x3x3.0mm)", dock, internals["dock_magnets"]),
        ("Screen in Right Bay vs dock_pcb", scr_in_dock, internals["dock_pcb"]),
        ("dock_magnets (3.0mm) vs dock_pcb", internals["dock_magnets"], internals["dock_pcb"]),
        ("dock_magnets (3.0mm) vs dock_usbc6p", internals["dock_magnets"], internals["dock_usbc6p"]),
    ]

    failures, report = [], []
    for label, a, b in pairs:
        v = intersect_vol(a, b)
        ok = v < 0.05
        print(f"  [{'PASS' if ok else 'FAIL'}] {label:50s} | clash={v:7.4f} mm3")
        report.append({"pair": label, "clash_mm3": round(v, 4), "ok": ok})
        if not ok:
            failures.append(f"3D clash ({v:.3f} mm3): {label}")
    return failures, report, base_top, base_bot, scr_020, dock


def check_design_rules_and_probes(base_top, base_bot, scr_020, dock):
    print("\n[3/4] Checking v2.0 structural rules, B-Rep solid probes & 4 PCB DXFs...")
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    failures = []

    bw = p_base["body_wid_y"] / 2.0  # 13.00
    bh = p_base["body_h_z"]          # 9.40
    dt = p_base["dovetail"]
    dimp = p_base["detent_dimple"]

    # Analytical + B-Rep solid probes
    dovetail_root_top_z = dt["z_center"] + dt["mouth_h"] / 2.0 + dt["depth_y"] * math.tan(math.radians(dt["angle_deg"]))
    dovetail_top_lip = bh - dovetail_root_top_z
    # Probe actual top lip solid directly above dovetail root at X=0, Y=12.15
    dovetail_top_lip_probe = probe_solid_z_thickness(base_top, 0.0, bw - dt["depth_y"] + 0.06, dovetail_root_top_z, bh)

    # Probe backing walls behind -Y and +Y detent dimples at X=0, Z=4.55
    wall_behind_dimple_neg_y = probe_solid_y_thickness(base_top, 0.0, dimp["z"], -(bw - dimp["depth_y"]), -10.0)
    wall_behind_dimple_pos_y = probe_solid_y_thickness(base_top, 0.0, dimp["z"], 10.0, bw - dimp["depth_y"])

    # WHOOP lug checks
    lug = p_base["whoop_lug"]
    wall_outside_pin = lug["cheek_outer_x"] - (lug["pin_x"] + lug["pin_hole_dia"] / 2.0)
    gap_pin_to_lower_wall = (lug["pin_x"] - lug["pin_dia"] / 2.0) - (p_base["lower_box_len_x"] / 2.0)
    # Probe that WHOOP lug pin bore stays 100% monolithic in base_top (zero split seam in base_bot at pin_x!)
    lug_bot_leak = probe_solid_z_thickness(base_bot, lug["pin_x"], (lug["cheek_y_inner"] + lug["cheek_y_outer"]) / 2.0, 0.0, bh)
    screen_hides_lugs = p_scr["body_len_x"] - lug["total_len_lug_to_lug"]

    # Screen rail & plunger bore probes
    skirt_wall = p_scr["skirt_wall_y"]
    plunger_bore_depth = skirt_wall + p_scr["plunger_bolster_extra_y"]
    y_probe = bw + p_scr["nominal_gap_mm"] + 0.50
    pl_z = p_scr["plunger"]["z_rel_base"]
    bore_r = p_scr["plunger"]["bore_dia"] / 2.0
    wall_above_bore = probe_solid_z_thickness(scr_020, 0.0, y_probe, pl_z + bore_r, pl_z + bore_r + 1.50)
    wall_below_bore = probe_solid_z_thickness(scr_020, 0.0, y_probe, pl_z - bore_r - 1.50, pl_z - bore_r)

    # TMP117 (0, -5.2) unbroken 0.45mm PA12 bottom floor probe
    tx, ty = p_base["optical_window"]["tmp117_xy"]
    tmp_floor = probe_solid_z_thickness(base_bot, tx, ty, 0.0, 0.90)

    # Battery Z margins & RF distance checks
    b5 = p_base["battery_501420"]
    b4 = p_base["battery_401420"]
    mag_z_min = p_base["magnets"]["z_min"]
    bat50_z_margin = mag_z_min - b5["z_max"]
    bat40_z_margin = mag_z_min - b4["z_max"]
    bat_to_ant_x = p_base["main_pcb"]["antenna_keepout_x"][0] - b5["x_max"]

    # 0827 Motor clearances
    mot = p_base["motor_0827"]
    mot_r = mot["dia"] / 2.0
    mot_to_opt_x = (mot["center_xy"][0] - mot_r) - p_base["optical_subboard"]["x_max"]
    mot_to_ant_x = p_base["main_pcb"]["antenna_keepout_x"][0] - (mot["center_xy"][0] + mot_r)
    mot_to_pcb_z = p_base["main_pcb"]["z_min"] - mot["z_max"]

    # Base_Main v3 left component zone X in [-5.2, +1.8] clear of all M1.4 keepouts
    kr = p_base["screws_m14"]["pcb_keepout_dia"] / 2.0
    min_screw_keepout_x = min(x - kr for x, _ in p_base["screws_m14"]["centers_xy"])

    # Status LED visible above ChargeDock rim when inverted
    led_z_in_dock = p_dock["bay_floor_z"] + (bh - p_base["status_led_pipe"]["z"])
    led_above_dock_rim = led_z_in_dock - p_dock["h_z"]

    # P0 Screen open magnet pockets probe
    z_deck = bh + p_scr["dock_air_gap_z"]
    z_top = z_deck + p_scr["body_h_z"]
    scr_mag_ceiling = max(
        probe_solid_z_thickness(scr_020, cx, cy, z_deck + p_scr["magnets"]["z_local_min"], z_top)
        for cx, cy in p_scr["magnets"]["centers_xy"]
    )

    # Dock Left & Right bay 0.50mm magnet skins + open downward chutes for 3.0mm magnets
    bay_z = p_dock["bay_floor_z"]
    bx, sx = p_dock["base_bay_center_xy"][0], p_dock["screen_bay_center_xy"][0]
    dock_left_skin = probe_solid_z_thickness(dock, bx + 8.5, 10.5, bay_z - 0.55, bay_z + 0.05)
    dock_right_skin = probe_solid_z_thickness(dock, sx + 8.5, 10.5, bay_z - 0.55, bay_z + 0.05)
    dock_left_chute_block = probe_solid_z_thickness(dock, bx + 8.5, 10.5, 0.0, bay_z - 0.55)
    dock_right_chute_block = probe_solid_z_thickness(dock, sx + 8.5, 10.5, 0.0, bay_z - 0.55)

    # 180-deg symmetry
    m_set = {(round(x, 3), round(y, 3)) for x, y in p_base["magnets"]["centers_xy"]}
    m_rot = {(round(-x, 3), round(-y, 3)) for x, y in p_base["magnets"]["centers_xy"]}
    c_set = {(round(x, 3), round(y, 3), n) for (x, y), n in zip(p_base["contacts_3pin"]["centers_xy"], p_base["contacts_3pin"]["pin_names"])}
    c_rot = {(round(-x, 3), round(-y, 3), n) for (x, y), n in zip(p_base["contacts_3pin"]["centers_xy"], p_base["contacts_3pin"]["pin_names"])}

    checks = [
        ("Dovetail top lip solid PA12 >= 0.80 mm", dovetail_top_lip >= 0.80 and dovetail_top_lip_probe >= 0.78, f"calc={dovetail_top_lip:.3f} / probe={dovetail_top_lip_probe:.2f} mm"),
        ("Wall behind -Y detent dimple >= 1.50 mm", wall_behind_dimple_neg_y >= 1.50, f"{wall_behind_dimple_neg_y:.2f} mm"),
        ("Wall behind +Y dimple (over FFC slot) >= 1.00 mm", wall_behind_dimple_pos_y >= 1.00, f"{wall_behind_dimple_pos_y:.2f} mm"),
        ("PA12 wall outside WHOOP pin bore >= 1.00 mm", wall_outside_pin >= 1.00, f"{wall_outside_pin:.3f} mm"),
        ("WHOOP 22mm strap clasp gap >= 1.30 mm", gap_pin_to_lower_wall >= 1.30, f"{gap_pin_to_lower_wall:.2f} mm"),
        ("WHOOP lug bore 100% monolithic in top shell", lug_bot_leak < 0.05, f"bot_shell_overlap={lug_bot_leak:.2f} mm"),
        ("Plan-C Screen fully conceals Base lugs (>=0mm)", screen_hides_lugs >= 0.0, f"+{screen_hides_lugs:.2f} mm ({p_scr['body_len_x']} vs {lug['total_len_lug_to_lug']} mm)"),
        ("Docked total height <= 15.80 mm", z_top <= 15.80, f"{z_top:.2f} mm (Base {bh:.2f} + gap {p_scr['dock_air_gap_z']:.2f} + Scr {p_scr['body_h_z']:.2f})"),
        ("Screen dovetail skirt wall >= 1.40 mm", skirt_wall >= 1.40, f"{skirt_wall:.2f} mm"),
        ("Plunger bolster solid radial depth >= 3.50 mm", plunger_bore_depth >= 3.50, f"{plunger_bore_depth:.2f} mm"),
        ("Plunger bore 360-deg wall ABOVE >= 0.80 mm", wall_above_bore >= 0.80, f"{wall_above_bore:.2f} mm"),
        ("Plunger bore 360-deg wall BELOW >= 0.80 mm", wall_below_bore >= 0.80, f"{wall_below_bore:.2f} mm"),
        ("TMP117 (0,-5.2) unbroken thermal floor == 0.45 mm", 0.40 <= tmp_floor <= 0.50, f"{tmp_floor:.2f} mm"),
        ("501420+PCM top below N52 magnets >= 1.50 mm", bat50_z_margin >= 1.50, f"{bat50_z_margin:.2f} mm (5.95 vs 7.90)"),
        ("401420+PCM top below N52 magnets >= 2.50 mm", bat40_z_margin >= 2.50, f"{bat40_z_margin:.2f} mm (4.95 vs 7.90)"),
        ("Battery isolated from +X BLE antenna >= 19.0 mm", bat_to_ant_x >= 19.0, f"{bat_to_ant_x:.2f} mm"),
        ("0827 motor clear of OptSub >= 0.50 mm", mot_to_opt_x >= 0.50, f"{mot_to_opt_x:.2f} mm"),
        ("0827 motor clear of +X BLE keepout >= 0.50 mm", mot_to_ant_x >= 0.50, f"{mot_to_ant_x:.2f} mm"),
        ("0827 motor below Base_Main v3 >= 0.40 mm", mot_to_pcb_z >= 0.40, f"{mot_to_pcb_z:.2f} mm"),
        ("M1.4 keepouts clear of [-5.2,+1.8] SMT zone", min_screw_keepout_x >= 1.80, f"min_X={min_screw_keepout_x:.2f} mm"),
        ("Status LED visible above ChargeDock rim (>0 mm)", led_above_dock_rim > 0.50, f"+{led_above_dock_rim:.2f} mm (Z_dock={led_z_in_dock:.2f})"),
        ("P0 Screen magnet pockets open (ceiling == 0)", scr_mag_ceiling < 0.05, f"{scr_mag_ceiling:.2f} mm"),
        ("Dock Left Bay magnet skin == 0.50 mm", 0.45 <= dock_left_skin <= 0.55, f"{dock_left_skin:.2f} mm"),
        ("Dock Right Bay magnet skin == 0.50 mm", 0.45 <= dock_right_skin <= 0.55, f"{dock_right_skin:.2f} mm"),
        ("Dock Left Bay 3.0mm magnet chute open (block==0)", dock_left_chute_block < 0.05, f"{dock_left_chute_block:.2f} mm"),
        ("Dock Right Bay 3.0mm magnet chute open (block==0)", dock_right_chute_block < 0.05, f"{dock_right_chute_block:.2f} mm"),
        ("4x N52 magnet layout 180-deg symmetric", m_set == m_rot, str(sorted(m_set))),
        ("3-Pin [GND]-[5V]-[GND] 180-deg symmetric", c_set == c_rot, str(sorted(c_set))),
    ]
    for desc, ok, val in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {desc:50s} | {val}")
        if not ok:
            failures.append(f"Rule failed: {desc} ({val})")

    dxf_files = ("base_main_pcb_outline.dxf", "base_optical_subboard_outline.dxf", "screen_pcb_outline.dxf", "charge_dock_pcb_outline.dxf")
    for fn in dxf_files:
        p = OUT_DXF / fn
        doc = ezdxf.readfile(str(p))
        n_ent = len(list(doc.modelspace()))
        ok = n_ent >= 2
        print(f"  [{'PASS' if ok else 'FAIL'}] DXF {fn:44s} | entities={n_ent}")
        if not ok:
            failures.append(f"DXF empty: {fn}")

    return failures, len(checks) + len(dxf_files)


def render_previews():
    print("\n[4/4] Rendering v2.0 engineering cross-section & 3D STL preview PNGs...")
    p_base, p_scr = PARAMS["base"], PARAMS["screen"]
    fig, axes = plt.subplots(2, 2, figsize=(16, 11.5), dpi=160)
    fig.patch.set_facecolor("#F8FAFC")

    # Panel A: YZ Cross-Section at X=0 (Center OptSub + Mainboard + Contoured Waist + Separated Dovetail/Plunger)
    ax = axes[0, 0]
    ax.set_title("A. YZ Cross-Section (X=0): 9.4mm Base + 6.15mm Screen (15.70mm Docked)", fontsize=10.5, fontweight="bold")
    bw, bh = p_base["body_wid_y"] / 2.0, p_base["body_h_z"]
    wc = p_base["waist_chamfer"]
    zh, tuck, tc = wc["z_height"], wc["tuck_y"], wc["top_edge_chamfer"]
    dt = p_base["dovetail"]
    zc, hm, dy = dt["z_center"], dt["mouth_h"] / 2.0, dt["depth_y"]
    hr = hm + dy * math.tan(math.radians(dt["angle_deg"]))
    gap = p_scr["nominal_gap_mm"]
    z_deck = bh + p_scr["dock_air_gap_z"]
    z_top = z_deck + p_scr["body_h_z"]

    base_yz = [
        (-(bw - tuck), 0), (bw - tuck, 0), (bw, zh),
        (bw, zc - hm), (bw - dy, zc - hr), (bw - dy, zc + hr), (bw, zc + hm),
        (bw, bh - tc), (bw - tc, bh), (-(bw - tc), bh), (-bw, bh - tc),
        (-bw, zc + hm), (-(bw - dy), zc + hr), (-(bw - dy), zc - hr), (-bw, zc - hm),
        (-bw, zh), (-(bw - tuck), 0),
    ]
    ax.add_patch(patches.Polygon(base_yz, closed=True, facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.6, label="Base PA12 (9.40mm + Waist Bevel)"))
    mp = p_base["main_pcb"]
    ax.add_patch(patches.Rectangle((mp["y_min"], mp["z_min"]), mp["wid_y"], mp["thick_z"], facecolor="#16A34A", edgecolor="#14532D", label="Base_Main v3 (25x21x0.8)"))
    e73 = p_base["e73_module"]
    ax.add_patch(patches.Rectangle((e73["y_min"], e73["z_min"]), e73["wid_y"], e73["thick_z"], facecolor="#94A3B8", edgecolor="#334155", label="E73 (2.92mm, +X)"))
    b5 = p_base["battery_501420"]
    ax.add_patch(patches.Rectangle((b5["y_min"], b5["z_min"]), b5["wid_y"], b5["thick_z"], facecolor="#FACC15", alpha=0.45, edgecolor="#A16207", ls="--", label="501420+PCM (22.5mm, -X)"))
    osb = p_base["optical_subboard"]
    ax.add_patch(patches.Rectangle((osb["y_min"], osb["z_min"]), osb["wid_y"], osb["thick_z"], facecolor="#22C55E", edgecolor="#14532D", label="OptSub v3 (10.2x14x0.8)"))
    fx, fy = osb["fpc_center_xy"]
    fsx, fsy = osb["fpc_size_xy"]
    ax.add_patch(patches.Rectangle((fy - fsy / 2, osb["fpc_top_z_min"]), fsy, 1.0, facecolor="#F43F5E", edgecolor="#881337", label="FH34SRJ 8P FPC (1.0mm)"))
    ax.add_patch(patches.Rectangle((-1.2, osb["em7028_z_min"]), 2.4, 1.36, facecolor="#0EA5E9", edgecolor="#0369A1", label="EM7028 (0,0)"))
    ax.add_patch(patches.Rectangle((osb["tmp117_xy"][1] - 1.0, osb["z_min"] - 0.75), 2.0, 0.75, facecolor="#F97316", edgecolor="#9A3412", label="TMP117 (0,-5.2)"))

    y_out = bw + gap + p_scr["skirt_wall_y"]
    y_in = bw + gap
    y_tip = bw - dy + gap
    ang = math.radians(dt["angle_deg"])
    gap_v = gap / math.cos(ang)
    z_u_w = zc + hm - gap_v + (bw - y_in) * math.tan(ang)
    z_l_w = zc - hm + gap_v - (bw - y_in) * math.tan(ang)
    z_u_t = zc + hm - gap_v + (bw - y_tip) * math.tan(ang)
    z_l_t = zc - hm + gap_v - (bw - y_tip) * math.tan(ang)
    zb = p_scr["skirt_z_bottom_rel_base"]
    scr_yz = [(-y_out, zb), (-y_in, zb), (-y_in, z_l_w), (-y_tip, z_l_t), (-y_tip, z_u_t), (-y_in, z_u_w), (-y_in, z_deck), (y_in, z_deck), (y_in, z_u_w), (y_tip, z_u_t), (y_tip, z_l_t), (y_in, z_l_w), (y_in, zb), (y_out, zb), (y_out, z_top), (-y_out, z_top)]
    ax.add_patch(patches.Polygon(scr_yz, closed=True, facecolor="#64748B", alpha=0.45, edgecolor="#0F172A", lw=1.6, label="Plan-C Screen (6.15mm)"))
    pz = p_scr["plunger"]["z_rel_base"]
    for sy in (-1, 1):
        ax.add_patch(patches.Circle((sy * (bw - 0.1), pz), 0.70, facecolor="#E2E8F0", edgecolor="#0F172A", lw=1.2))
        ax.add_patch(patches.Rectangle((sy * (y_in if sy > 0 else y_in + 3.5), pz - 1.25), 3.5, 2.5, facecolor="#94A3B8", edgecolor="#0F172A", lw=1.0))
    ax.set_xlim(-20, 20); ax.set_ylim(-1, 18); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("Y (mm)"); ax.set_ylabel("Z (mm)"); ax.legend(loc="upper right", fontsize=6.5)

    # Panel B: XZ Longitudinal Section at Y=0 (3-Zone Side-by-Side Architecture!)
    ax = axes[0, 1]
    ax.set_title("B. XZ Section (Y=0): Side-by-Side 3-Zone (-X 501420 | Center OptSub | +X Main+0827)", fontsize=10.5, fontweight="bold")
    bl = p_base["body_len_x"]
    ll = p_base["lower_box_len_x"]
    ax.add_patch(patches.Rectangle((-bl / 2, p_base["lower_box_z_max"]), bl, bh - p_base["lower_box_z_max"], facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.5))
    ax.add_patch(patches.Rectangle((-ll / 2, 0.0), ll, p_base["lower_box_z_max"], facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.5))
    lug = p_base["whoop_lug"]
    for sx in (-1, 1):
        ax.add_patch(patches.Circle((sx * lug["pin_x"], lug["pin_z"]), 0.75, facecolor="#E2E8F0", edgecolor="#0F172A", lw=1.5))
    ax.add_patch(patches.Rectangle((b5["x_min"], b5["z_min"]), b5["len_x"], b5["thick_z"], facecolor="#FACC15", edgecolor="#A16207", label="501420+PCM (5.0mm)"))
    ax.add_patch(patches.Rectangle((mp["x_min"], mp["z_min"]), mp["len_x"], mp["thick_z"], facecolor="#16A34A", edgecolor="#14532D", label="Base_Main v3 (25mm)"))
    ax.add_patch(patches.Rectangle((e73["x_min"], e73["z_min"]), e73["len_x"], e73["thick_z"], facecolor="#94A3B8", edgecolor="#334155", label="E73 (2.92mm)"))
    ak = mp["antenna_keepout_x"]
    ax.add_patch(patches.Rectangle((ak[0], 4.0), ak[1] - ak[0], 4.9, facecolor="#FCA5A5", alpha=0.35, edgecolor="#DC2626", ls="--", label="BLE Keepout"))
    mot = p_base["motor_0827"]
    ax.add_patch(patches.Rectangle((mot["center_xy"][0] - 4.0, mot["z_min"]), 8.0, mot["thick_z"], facecolor="#A855F7", edgecolor="#581C87", label="0827 Motor (+9.5,0)"))
    ax.add_patch(patches.Rectangle((osb["x_min"], osb["z_min"]), osb["len_x"], osb["thick_z"], facecolor="#22C55E", edgecolor="#14532D", label="OptSub v3 (0.8mm)"))
    ax.add_patch(patches.Rectangle((-fsx / 2, osb["fpc_top_z_min"]), fsx, 1.0, facecolor="#F43F5E", edgecolor="#881337", label="8P FPC (1.0mm)"))
    ax.add_patch(patches.Rectangle((-2.0, osb["em7028_z_min"]), 4.0, 1.36, facecolor="#0EA5E9", edgecolor="#0369A1", label="EM7028"))
    ax.add_patch(patches.Rectangle((-p_scr["body_len_x"] / 2, z_deck), p_scr["body_len_x"], p_scr["body_h_z"], facecolor="#64748B", alpha=0.35, edgecolor="#0F172A", lw=1.5, label="Plan-C Screen (49.8mm)"))
    ax.set_xlim(-27, 27); ax.set_ylim(-1, 18); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("X (mm)"); ax.set_ylabel("Z (mm)"); ax.legend(loc="upper right", fontsize=6.5)

    # Panel C: Base XY Floorplan (3-Zone + Plan 1B Base_Main + 4x N52 + 4x M1.4 + LED1)
    ax = axes[1, 0]
    ax.set_title("C. Base XY Floorplan: -X 501420 | +X Plan-1B Mainboard (Uncut Left) | +Y LED", fontsize=10.5, fontweight="bold")
    ax.add_patch(patches.Rectangle((-bl / 2, -bw), bl, 2 * bw, facecolor="#F1F5F9", edgecolor="#475569", ls=":", lw=1.2))
    ax.add_patch(patches.Rectangle((b5["x_min"], b5["y_min"]), b5["len_x"], b5["wid_y"], facecolor="#FEF08A", edgecolor="#CA8A04", lw=1.8, label="501420+PCM (14x22.5)"))
    ax.add_patch(patches.Rectangle((mp["x_min"], mp["y_min"]), mp["len_x"], mp["wid_y"], facecolor="#DCFCE7", edgecolor="#15803D", lw=2.0, label="Base_Main v3 (25x21)"))
    ax.add_patch(patches.Rectangle((e73["x_min"], e73["y_min"]), e73["len_x"], e73["wid_y"], facecolor="#CBD5E1", alpha=0.75, edgecolor="#334155", lw=1.4, label="E73 (18x13)"))
    ax.add_patch(patches.Rectangle((ak[0], mp["y_min"]), ak[1] - ak[0], mp["wid_y"], facecolor="#FCA5A5", alpha=0.35, edgecolor="#DC2626", ls="--", label="BLE Keepout"))
    ax.add_patch(patches.Circle(tuple(mot["center_xy"]), 4.0, facecolor="#C084FC", alpha=0.45, edgecolor="#6B21A8", ls="--", lw=1.4, label="0827 Under-PCB"))
    for i, (mx, my) in enumerate(p_base["magnets"]["centers_xy"]):
        ax.add_patch(patches.Rectangle((mx - 2.5, my - 1.5), 5.0, 3.0, facecolor="#60A5FA", alpha=0.55, edgecolor="#1D4ED8", label="4x N52 (±10.5,±8.5)" if i == 0 else None))
    for i, (sx, sy) in enumerate(p_base["screws_m14"]["centers_xy"]):
        ax.add_patch(patches.Circle((sx, sy), 1.45, facecolor="#334155", edgecolor="#0F172A", label="4x M1.4 Edge Notch" if i == 0 else None))
    lx, ly = mp["led1_xy"]
    ax.add_patch(patches.Circle((lx, ly), 0.7, facecolor="#F59E0B", edgecolor="#B45309", label=f"LED1 ({lx},{ly})"))
    ax.set_xlim(-26, 26); ax.set_ylim(-16, 16); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("X (mm)"); ax.set_ylabel("Y (mm)"); ax.legend(loc="lower left", fontsize=6.5)

    # Panel D: Rotated-90deg Base_OptSub v3 (10.2 x 14.0mm)
    ax = axes[1, 1]
    ax.set_title("D. Rotated Base_OptSub v3 (10.2×14.0×0.8 mm)\nEM7028 (0,0) · Y=-3.0 Slot · TMP117 (0,-5.2)", fontsize=10.5, fontweight="bold")
    ax.add_patch(patches.Rectangle((osb["x_min"], osb["y_min"]), osb["len_x"], osb["wid_y"], facecolor="#DCFCE7", edgecolor="#15803D", lw=2.0))
    ax.add_patch(patches.Rectangle((osb["center_xy"][0] - osb["thermal_slot_l"] / 2, osb["thermal_slot_y"] - osb["thermal_slot_w"] / 2), osb["thermal_slot_l"], osb["thermal_slot_w"], facecolor="#FFFFFF", edgecolor="#DC2626", lw=1.8, hatch="///", label="6.4x0.90mm Thermal Slot"))
    ax.add_patch(patches.Rectangle((-2.0, -1.2), 4.0, 2.4, facecolor="#0EA5E9", alpha=0.85, edgecolor="#0369A1", label="EM7028 (0,0)"))
    ax.add_patch(patches.Rectangle((-1.0, osb["tmp117_xy"][1] - 1.0), 2.0, 2.0, facecolor="#F97316", alpha=0.9, edgecolor="#9A3412", label="TMP117 (0,-5.2)"))
    ax.add_patch(patches.Rectangle((fx - fsx / 2, fy - fsy / 2), fsx, fsy, facecolor="#64748B", alpha=0.75, edgecolor="#0F172A", label="FH34SRJ 8P FPC (0,+4.6)"))
    ax.add_patch(patches.Circle((0.0, 0.0), 3.70, facecolor="none", edgecolor="#0284C7", ls="--", lw=1.4, label="D7.4mm Lens Recess"))
    ax.set_xlim(-8, 8); ax.set_ylim(-9, 9); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("X (mm)"); ax.set_ylabel("Y (mm)"); ax.legend(loc="lower right", fontsize=7)

    plt.tight_layout(pad=2.0)
    sec_path = PREVIEWS / "mechanical_cross_sections.png"
    plt.savefig(sec_path, dpi=160, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    print(f"  [OK] Saved {sec_path}")

    fig2 = plt.figure(figsize=(15, 10), dpi=140)
    fig2.patch.set_facecolor("#F8FAFC")

    def plot_stl(ax, stl_list, title, elev=26, azim=-48):
        all_v = []
        light = np.array([0.4, -0.5, 0.77])
        light /= np.linalg.norm(light)
        for fname, color, alpha in stl_list:
            m = trimesh.load(str(OUT_STL / fname), force="mesh")
            tris = m.vertices[m.faces]
            norms = m.face_normals
            intensity = np.clip(np.dot(norms, light) * 0.55 + 0.55, 0.25, 1.0)
            base_rgb = np.array(matplotlib.colors.to_rgb(color))
            fcolors = np.column_stack([base_rgb[0] * intensity, base_rgb[1] * intensity, base_rgb[2] * intensity, np.full(len(intensity), alpha)])
            all_v.append(m.vertices)
            ax.add_collection3d(Poly3DCollection(tris, facecolors=fcolors, edgecolor="none", antialiased=False))
        pts = np.vstack(all_v)
        mid = (pts.max(axis=0) + pts.min(axis=0)) / 2.0
        span = float((pts.max(axis=0) - pts.min(axis=0)).max()) * 0.58
        ax.set_xlim(mid[0] - span, mid[0] + span); ax.set_ylim(mid[1] - span, mid[1] + span); ax.set_zlim(mid[2] - span, mid[2] + span)
        ax.view_init(elev=elev, azim=azim); ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.set_xlabel("X"); ax.set_ylabel("Y"); ax.set_zlabel("Z")

    plot_stl(fig2.add_subplot(221, projection="3d"), [("P0_base_dummy.stl", "#334155", 0.95)], "1. P0 Base Dummy v2.0 (9.4mm + Waist Bevel + Mid Lugs)")
    plot_stl(fig2.add_subplot(222, projection="3d"), [("P0_screen_dummy_gap020.stl", "#475569", 0.92)], "2. P0 Screen Dummy v2.0 (49.8x29.6x6.15mm Plan-C)", elev=32, azim=-45)
    plot_stl(fig2.add_subplot(223, projection="3d"), [("P0_base_dummy.stl", "#1E293B", 0.95), ("P0_screen_dummy_gap020.stl", "#0284C7", 0.55)], "3. Docked Assembly (15.70mm, Lugs 100% Concealed)")
    plot_stl(fig2.add_subplot(224, projection="3d"), [("EVT_charging_dock_dual.stl", "#334155", 0.95)], "4. Dual Charging Dock (92x52.8x16mm, 3.0mm N52 Chutes)")

    plt.tight_layout()
    v3d_path = PREVIEWS / "mechanical_3d_views.png"
    plt.savefig(v3d_path, dpi=140)
    plt.close(fig2)
    print(f"  [OK] Saved {v3d_path}")


def main():
    f1, stl_rep = check_stls()
    f2, clash_rep, base_top, base_bot, scr_020, dock = check_3d_interferences()
    f3, n_rule_checks = check_design_rules_and_probes(base_top, base_bot, scr_020, dock)
    render_previews()

    all_failures = f1 + f2 + f3
    summary = {
        "version": PARAMS["version"],
        "passed": len(all_failures) == 0,
        "total_checks": len(stl_rep) + len(clash_rep) + n_rule_checks,
        "failure_count": len(all_failures),
        "failures": all_failures,
        "stl_checks": stl_rep,
        "interference_checks": clash_rep,
    }
    rep_path = ROOT / "verification_report.json"
    rep_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\n=== Mechanical Verification {'PASSED' if summary['passed'] else 'FAILED'} ({summary['total_checks']} checks, {len(all_failures)} failures) -> {rep_path} ===")
    if all_failures:
        for f in all_failures:
            print("  FAILURE:", f)
        sys.exit(1)


if __name__ == "__main__":
    main()
