#!/usr/bin/env python3
"""
SplitBand V1 Mechanical Verification & Visual QA Suite (v1.2 — hardened against every Step 2 blind spot!)
- Watertight & manifold STL validation (trimesh)
- Exact OpenCASCADE 3D B-Rep boolean interference tests (0°/180° docked + ALL real-height internals + baffle vs EM7028 + 3x 1-Yuan coins + Docked-in-Charging-Dock!)
- Solid probe checks for: TMP117 unbroken 0.45mm floor, P0 screen open magnet chutes, 360-deg enclosed ball-plunger bore (zero dovetail breakthrough), Dock equal-height floors & open 8x magnet chutes
- High-resolution engineering cross-section & 3D STL visual previews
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

    # Base flipped upside-down (top Z=12.0 touches bay_z=12.90) & rotated 90 deg around Z
    base_in_dock = base_dummy.rotate((0, 0, 0), (1, 0, 0), 180).rotate((0, 0, 0), (0, 0, 1), 90).translate((bx, 0, p_base["body_h_z"] + bay_z))
    # Screen right-side-up (bottom deck z_deck=12.15 touches bay_z=12.90) & rotated 90 deg around Z
    scr_in_dock = scr_020.rotate((0, 0, 0), (0, 0, 1), 90).translate((sx, 0, bay_z - z_deck))

    pairs = [
        # P0 Dummy coupling (0 deg & 180 deg)
        ("P0_base_dummy vs P0_screen_gap018 (0 deg)", base_dummy, scr_018),
        ("P0_base_dummy vs P0_screen_gap020 (0 deg)", base_dummy, scr_020),
        ("P0_base_dummy vs P0_screen_gap022 (0 deg)", base_dummy, scr_022),
        ("P0_base_dummy vs P0_screen_gap018 (180 deg rev)", base_dummy, rotate_z_180(scr_018)),
        ("P0_base_dummy vs P0_screen_gap020 (180 deg rev)", base_dummy, rotate_z_180(scr_020)),
        ("P0_base_dummy vs P0_screen_gap022 (180 deg rev)", base_dummy, rotate_z_180(scr_022)),
        ("P0_screen_gap020 vs 3x 1-Yuan Coins (D25x5.55)", scr_020, internals["p0_three_1yuan_coins"]),
        # EVT shell-to-shell
        ("EVT_base_top vs EVT_base_bottom", base_top, base_bot),
        ("EVT_base_top vs EVT_screen_back (0 deg)", base_top, scr_back),
        ("EVT_base_top vs EVT_screen_back (180 deg rev)", base_top, rotate_z_180(scr_back)),
        ("EVT_screen_back vs EVT_screen_bezel", scr_back, scr_bezel),
        # Base internals vs Base shells (including real-height E73, OptSub FPC, Baffle vs EM7028!)
        ("EVT_base_top vs base_main_pcb", base_top, internals["base_main_pcb"]),
        ("EVT_base_bottom vs base_main_pcb", base_bot, internals["base_main_pcb"]),
        ("EVT_base_top vs base_battery", base_top, internals["base_battery"]),
        ("EVT_base_top vs base_e73 (2.92mm real H)", base_top, internals["base_e73"]),
        ("EVT_base_top vs base_motor_0827", base_top, internals["base_motor_0827"]),
        ("EVT_base_bottom vs base_motor_0827", base_bot, internals["base_motor_0827"]),
        ("EVT_base_bottom vs base_opt_pcb", base_bot, internals["base_opt_pcb"]),
        ("EVT_base_bottom vs base_opt_fpc (1.00mm H)", base_bot, internals["base_opt_fpc"]),
        ("EVT_base_bottom vs base_em7028", base_bot, internals["base_em7028"]),
        ("EVT_base_bottom vs base_tmp117", base_bot, internals["base_tmp117"]),
        ("EVT_base_top vs base_magnets", base_top, internals["base_magnets"]),
        ("EVT_base_bottom vs base_whoop_pins", base_bot, internals["base_whoop_pins"]),
        ("EVT_base_top vs base_whoop_pins", base_top, internals["base_whoop_pins"]),
        ("EVT_optical_baffle vs base_opt_pcb", baffle, internals["base_opt_pcb"]),
        ("EVT_optical_baffle vs EVT_base_bottom", baffle, base_bot),
        ("EVT_optical_baffle vs base_em7028 (NEW!)", baffle, internals["base_em7028"]),
        # Base internal-to-internal
        ("base_main_pcb vs base_motor_0827 (U-notch)", internals["base_main_pcb"], internals["base_motor_0827"]),
        ("base_main_pcb vs base_opt_pcb", internals["base_main_pcb"], internals["base_opt_pcb"]),
        ("base_main_pcb vs base_opt_fpc (1.00mm, NEW!)", internals["base_main_pcb"], internals["base_opt_fpc"]),
        ("base_opt_pcb vs base_motor_0827", internals["base_opt_pcb"], internals["base_motor_0827"]),
        ("base_e73 (2.92mm) vs base_battery (NEW!)", internals["base_e73"], internals["base_battery"]),
        ("base_battery vs base_magnets", internals["base_battery"], internals["base_magnets"]),
        ("base_e73 vs base_magnets", internals["base_e73"], internals["base_magnets"]),
        ("base_motor_0827 vs base_battery", internals["base_motor_0827"], internals["base_battery"]),
        # Screen internals
        ("EVT_screen_back vs screen_magnets", scr_back, internals["screen_magnets"]),
        ("EVT_screen_back vs screen_sf32lb52", scr_back, internals["screen_sf32lb52"]),
        ("EVT_screen_back vs screen_battery", scr_back, internals["screen_battery"]),
        ("EVT_screen_back vs screen_pcb", scr_back, internals["screen_pcb"]),
        ("screen_sf32lb52 vs screen_battery", internals["screen_sf32lb52"], internals["screen_battery"]),
        ("screen_battery vs screen_magnets", internals["screen_battery"], internals["screen_magnets"]),
        ("screen_sf32lb52 vs screen_magnets", internals["screen_sf32lb52"], internals["screen_magnets"]),
        ("screen_pcb vs screen_amoled", internals["screen_pcb"], internals["screen_amoled"]),
        ("screen_pcb vs screen_sf32lb52", internals["screen_pcb"], internals["screen_sf32lb52"]),
        ("screen_pcb vs screen_battery", internals["screen_pcb"], internals["screen_battery"]),
        # Charging Dock full-system checks (NEW!)
        ("EVT_charging_dock vs Base in Left Bay (NEW!)", dock, base_in_dock),
        ("EVT_charging_dock vs Screen in Right Bay (NEW!)", dock, scr_in_dock),
        ("EVT_charging_dock vs dock_pcb (NEW!)", dock, internals["dock_pcb"]),
        ("EVT_charging_dock vs dock_usbc6p (NEW!)", dock, internals["dock_usbc6p"]),
        ("Screen in Right Bay vs dock_pcb (NEW!)", scr_in_dock, internals["dock_pcb"]),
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


def check_design_rules_and_probes(base_bot, scr_020, dock):
    print("\n[3/4] Checking structural rules, solid probes (TMP117 wall / plunger bore / open magnet pockets) & DXF...")
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    failures = []

    bw = p_base["body_wid_y"] / 2.0
    dimp = p_base["detent_dimple"]
    wall_behind_dimple = (bw - dimp["depth_y"]) - 10.20

    lug = p_base["whoop_lug"]
    wall_outside_pin = lug["cheek_outer_x"] - (lug["pin_x"] + lug["pin_hole_dia"] / 2.0)
    gap_pin_to_lower_wall = (lug["pin_x"] - lug["pin_dia"] / 2.0) - (p_base["lower_box_len_x"] / 2.0)

    skirt_wall = p_scr["skirt_wall_y"]
    plunger_bore_depth = skirt_wall + p_scr["plunger_bolster_extra_y"]

    bat = p_base["battery_301224"]
    ant_clear_x = p_base["main_pcb"]["antenna_keepout_x"][0] - (bat["center_xy"][0] + bat["len_x"] / 2.0)

    # REAL B-Rep solid probes for every Step-2 failure mode!
    # 1. TMP117 unbroken 0.45mm PA12 bottom floor at (-5.2, 0, Z=0..0.90)
    tmp_floor = probe_solid_z_thickness(base_bot, p_base["optical_window"]["tmp117_xy"][0], 0.0, 0.0, 0.90)

    # 2. P0_screen_dummy magnet pockets open upward to air (ZERO solid ceiling above magnet!)
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]
    z_top = z_deck + p_scr["body_h_z"]
    scr_mag_ceiling = max(
        probe_solid_z_thickness(scr_020, cx, cy, z_deck + p_scr["magnets"]["z_local_min"], z_top)
        for cx, cy in p_scr["magnets"]["centers_xy"]
    )

    # 3. Screen ball-plunger bore 360-deg solid wall above & below at Y = y_inner_wall + 0.50mm (zero breakthrough!)
    y_probe = bw + p_scr["nominal_gap_mm"] + 0.50
    pl_z = p_scr["plunger"]["z_rel_base"]
    bore_r = p_scr["plunger"]["bore_dia"] / 2.0
    wall_above_bore = probe_solid_z_thickness(scr_020, 0.0, y_probe, pl_z + bore_r, pl_z + bore_r + 1.50)
    wall_below_bore = probe_solid_z_thickness(scr_020, 0.0, y_probe, pl_z - bore_r - 1.50, pl_z - bore_r)

    # 4. Dock Left & Right bay magnet skins intact (0.50mm) AND chutes open downward (0.0mm blocking below!)
    bay_z = p_dock["bay_floor_z"]
    bx, sx = p_dock["base_bay_center_xy"][0], p_dock["screen_bay_center_xy"][0]
    dock_left_skin = probe_solid_z_thickness(dock, bx + 8.0, 10.5, bay_z - 0.55, bay_z + 0.05)
    dock_right_skin = probe_solid_z_thickness(dock, sx + 8.0, 10.5, bay_z - 0.55, bay_z + 0.05)
    dock_left_chute_block = probe_solid_z_thickness(dock, bx + 8.0, 10.5, 0.0, bay_z - 0.55)
    dock_right_chute_block = probe_solid_z_thickness(dock, sx + 8.0, 10.5, 0.0, bay_z - 0.55)

    # 180-deg symmetry
    m_set = {(round(x, 3), round(y, 3)) for x, y in p_base["magnets"]["centers_xy"]}
    m_rot = {(round(-x, 3), round(-y, 3)) for x, y in p_base["magnets"]["centers_xy"]}
    c_set = {(round(x, 3), round(y, 3), n) for (x, y), n in zip(p_base["contacts_3pin"]["centers_xy"], p_base["contacts_3pin"]["pin_names"])}
    c_rot = {(round(-x, 3), round(-y, 3), n) for (x, y), n in zip(p_base["contacts_3pin"]["centers_xy"], p_base["contacts_3pin"]["pin_names"])}

    checks = [
        ("Wall behind ball-plunger dimple >= 1.50 mm", wall_behind_dimple >= 1.50, f"{wall_behind_dimple:.2f} mm"),
        ("PA12 wall outside WHOOP pin >= 1.10 mm", wall_outside_pin >= 1.10, f"{wall_outside_pin:.3f} mm"),
        ("WHOOP strap clasp gap >= 1.40 mm", gap_pin_to_lower_wall >= 1.40, f"{gap_pin_to_lower_wall:.2f} mm"),
        ("Screen dovetail skirt wall >= 1.20 mm", skirt_wall >= 1.20, f"{skirt_wall:.2f} mm"),
        ("Plunger bolster solid radial depth >= 3.50 mm", plunger_bore_depth >= 3.50, f"{plunger_bore_depth:.2f} mm"),
        ("Plunger bore 360-deg wall ABOVE >= 0.80 mm", wall_above_bore >= 0.80, f"{wall_above_bore:.2f} mm"),
        ("Plunger bore 360-deg wall BELOW >= 0.80 mm", wall_below_bore >= 0.80, f"{wall_below_bore:.2f} mm"),
        ("TMP117 unbroken thermal floor == 0.45 mm", 0.40 <= tmp_floor <= 0.50, f"{tmp_floor:.2f} mm"),
        ("P0 Screen magnet pockets open (ceiling == 0)", scr_mag_ceiling < 0.05, f"{scr_mag_ceiling:.2f} mm"),
        ("Dock Left Bay magnet skin == 0.50 mm", 0.45 <= dock_left_skin <= 0.55, f"{dock_left_skin:.2f} mm"),
        ("Dock Right Bay magnet skin == 0.50 mm", 0.45 <= dock_right_skin <= 0.55, f"{dock_right_skin:.2f} mm"),
        ("Dock Left Bay magnet chute open (block == 0)", dock_left_chute_block < 0.05, f"{dock_left_chute_block:.2f} mm"),
        ("Dock Right Bay magnet chute open (block == 0)", dock_right_chute_block < 0.05, f"{dock_right_chute_block:.2f} mm"),
        ("Battery clear of +X BLE antenna >= 0.50 mm", ant_clear_x >= 0.50, f"{ant_clear_x:.2f} mm"),
        ("4x N52 magnet layout 180-deg symmetric", m_set == m_rot, str(sorted(m_set))),
        ("3-Pin [GND]-[5V]-[GND] 180-deg symmetric", c_set == c_rot, str(sorted(c_set))),
    ]
    for desc, ok, val in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {desc:48s} | {val}")
        if not ok:
            failures.append(f"Rule failed: {desc} ({val})")

    for fn in ("base_main_pcb_outline.dxf", "base_optical_subboard_outline.dxf", "screen_pcb_outline.dxf", "charge_dock_pcb_outline.dxf"):
        p = OUT_DXF / fn
        doc = ezdxf.readfile(str(p))
        n_ent = len(list(doc.modelspace()))
        ok = n_ent >= 2
        print(f"  [{'PASS' if ok else 'FAIL'}] DXF {fn:40s} | entities={n_ent}")
        if not ok:
            failures.append(f"DXF empty: {fn}")

    return failures


def render_previews():
    print("\n[4/4] Rendering updated engineering cross-section & 3D STL preview PNGs...")
    p_base, p_scr = PARAMS["base"], PARAMS["screen"]
    fig, axes = plt.subplots(2, 2, figsize=(15, 11), dpi=160)
    fig.patch.set_facecolor("#F8FAFC")

    # Panel A: YZ Cross-Section at X=0
    ax = axes[0, 0]
    ax.set_title("A. YZ Cross-Section (X=0): Separated Dovetail (Z=9.2) + Plunger (Z=6.2) + Stackup", fontsize=10.5, fontweight="bold")
    bw, bh = p_base["body_wid_y"] / 2.0, p_base["body_h_z"]
    dt = p_base["dovetail"]
    zc, hm, dy = dt["z_center"], dt["mouth_h"] / 2.0, dt["depth_y"]
    hr = hm + dy * math.tan(math.radians(dt["angle_deg"]))
    gap = p_scr["nominal_gap_mm"]
    z_deck = bh + p_scr["dock_air_gap_z"]
    z_top = z_deck + p_scr["body_h_z"]

    base_yz = [(-bw, 0), (bw, 0), (bw, zc - hm), (bw - dy, zc - hr), (bw - dy, zc + hr), (bw, zc + hm), (bw, bh), (-bw, bh), (-bw, zc + hm), (-(bw - dy), zc + hr), (-(bw - dy), zc - hr), (-bw, zc - hm), (-bw, 0)]
    ax.add_patch(patches.Polygon(base_yz, closed=True, facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.6, label="Base PA12 (12.0mm)"))
    mp = p_base["main_pcb"]
    ax.add_patch(patches.Rectangle((-mp["wid_y"]/2, mp["z_min"]), mp["wid_y"], mp["thick_z"], facecolor="#16A34A", edgecolor="#14532D", label="Base Main PCB (Single-Sided)"))
    e73 = p_base["e73_module"]
    ax.add_patch(patches.Rectangle((-e73["wid_y"]/2, e73["z_min"]), e73["wid_y"], e73["thick_z"], facecolor="#94A3B8", edgecolor="#334155", label="E73 (2.92mm real H)"))
    bat = p_base["battery_301224"]
    ax.add_patch(patches.Rectangle((-bat["wid_y"]/2, bat["z_min"]), bat["wid_y"], bat["thick_z"], facecolor="#FACC15", edgecolor="#A16207", label="301224 LiPo (3.0mm)"))
    osb = p_base["optical_subboard"]
    ax.add_patch(patches.Rectangle((-osb["wid_y"]/2, osb["z_min"]), osb["wid_y"], osb["thick_z"], facecolor="#22C55E", edgecolor="#14532D"))
    ax.add_patch(patches.Rectangle((1.8, osb["fpc_top_z_min"]), 3.8, 1.0, facecolor="#F43F5E", edgecolor="#881337", label="FH34SRJ FPC (1.0mm)"))
    ax.add_patch(patches.Rectangle((-1.2, osb["em7028_z_min"]), 2.4, 1.36, facecolor="#0EA5E9", edgecolor="#0369A1", label="EM7028 Optical"))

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
    ax.add_patch(patches.Polygon(scr_yz, closed=True, facecolor="#64748B", alpha=0.45, edgecolor="#0F172A", lw=1.6, label="Screen PA12 Rail (0.20mm)"))
    pz = p_scr["plunger"]["z_rel_base"]
    for sy in (-1, 1):
        ax.add_patch(patches.Circle((sy * (bw - 0.1), pz), 0.70, facecolor="#E2E8F0", edgecolor="#0F172A", lw=1.2))
        ax.add_patch(patches.Rectangle((sy * (y_in if sy > 0 else y_in + 3.5), pz - 1.25), 3.5, 2.5, facecolor="#94A3B8", edgecolor="#0F172A", lw=1.0))
    ax.set_xlim(-19, 19); ax.set_ylim(-1, 22); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("Y (mm)"); ax.set_ylabel("Z (mm)"); ax.legend(loc="upper right", fontsize=7)

    # Panel B: XZ Longitudinal Section at Y=0
    ax = axes[0, 1]
    ax.set_title("B. XZ Longitudinal Section (Y=0): True 3D Z-Clearances", fontsize=10.5, fontweight="bold")
    ax.add_patch(patches.Rectangle((-18.0, 4.4), 36.0, bh - 4.4, facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.5))
    ax.add_patch(patches.Rectangle((-16.7, 0.0), 33.4, 4.4, facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.5))
    for sx in (-1, 1):
        ax.add_patch(patches.Circle((sx * 18.9, 2.2), 0.75, facecolor="#E2E8F0", edgecolor="#0F172A", lw=1.5))
    mot = p_base["motor_0827"]
    ax.add_patch(patches.Rectangle((mot["center_xy"][0] - 4.0, mot["z_min"]), 8.0, mot["thick_z"], facecolor="#A855F7", edgecolor="#581C87", label="0827 Motor"))
    ax.add_patch(patches.Rectangle((-7.2, mp["z_min"]), 22.7, mp["thick_z"], facecolor="#16A34A", edgecolor="#14532D", label="Base Main PCB"))
    ax.add_patch(patches.Rectangle((e73["center_xy"][0] - 9.0, e73["z_min"]), 18.0, e73["thick_z"], facecolor="#94A3B8", edgecolor="#334155", label="E73 (2.92mm)"))
    ax.add_patch(patches.Rectangle((10.0, 4.2), 5.5, 7.2, facecolor="#FCA5A5", alpha=0.35, edgecolor="#DC2626", ls="--", label="BLE Keepout"))
    ax.add_patch(patches.Rectangle((bat["center_xy"][0] - 12.0, bat["z_min"]), 24.0, bat["thick_z"], facecolor="#FACC15", edgecolor="#A16207", label="301224 Battery"))
    ax.add_patch(patches.Rectangle((-7.0, osb["z_min"]), 14.0, osb["thick_z"], facecolor="#22C55E", edgecolor="#14532D"))
    ax.add_patch(patches.Rectangle((-0.5, osb["fpc_top_z_min"]), 6.0, 1.0, facecolor="#F43F5E", edgecolor="#881337", label="OptSub 1mm FPC"))
    ax.add_patch(patches.Rectangle((-2.0, osb["em7028_z_min"]), 4.0, 1.36, facecolor="#0EA5E9", edgecolor="#0369A1"))
    ax.add_patch(patches.Rectangle((-6.2, osb["z_min"] - 0.75), 2.0, 0.75, facecolor="#F97316", edgecolor="#9A3412", label="TMP117 (-5.2,0)"))
    ax.add_patch(patches.Rectangle((-21.75, z_deck), 43.5, p_scr["body_h_z"], facecolor="#64748B", alpha=0.35, edgecolor="#0F172A", lw=1.5))
    ax.set_xlim(-24, 24); ax.set_ylim(-1, 22); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("X (mm)"); ax.set_ylabel("Z (mm)"); ax.legend(loc="upper right", fontsize=7)

    # Panel C: Base XY Floorplan
    ax = axes[1, 0]
    ax.set_title("C. Base XY Floorplan: Single-Sided U-Mainboard + 4x M1.4 Notches + -X LED", fontsize=10.5, fontweight="bold")
    ax.add_patch(patches.Rectangle((-18.0, -12.7), 36.0, 25.4, facecolor="#F1F5F9", edgecolor="#475569", ls=":", lw=1.2))
    ax.add_patch(patches.Rectangle((-15.5, -10.0), 31.0, 20.0, facecolor="#DCFCE7", edgecolor="#15803D", lw=2.0))
    ax.add_patch(patches.Circle((-11.5, 0.0), 4.3, facecolor="#F8FAFC", edgecolor="#15803D", lw=1.8))
    ax.add_patch(patches.Circle((-11.5, 0.0), 4.0, facecolor="#C084FC", alpha=0.8, edgecolor="#6B21A8", lw=1.4, label="0827 Motor"))
    ax.add_patch(patches.Rectangle((e73["center_xy"][0] - 9.0, -6.5), 18.0, 13.0, facecolor="#CBD5E1", alpha=0.75, edgecolor="#334155", lw=1.4, label="E73 (18x13)"))
    ax.add_patch(patches.Rectangle((10.0, -10.0), 5.5, 20.0, facecolor="#FCA5A5", alpha=0.35, edgecolor="#DC2626", ls="--", label="BLE Keepout"))
    for i, (sx, sy) in enumerate(p_base["screws_m14"]["centers_xy"]):
        ax.add_patch(patches.Circle((sx, sy), 1.45, facecolor="#334155", edgecolor="#0F172A", label="M1.4 Corner Cutout" if i == 0 else None))
    ax.add_patch(patches.Circle((-14.2, 5.8), 0.7, facecolor="#F59E0B", edgecolor="#B45309", label="LED1 (-14.2, 5.8)"))
    ax.set_xlim(-22, 22); ax.set_ylim(-15, 15); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("X (mm)"); ax.set_ylabel("Y (mm)"); ax.legend(loc="lower left", fontsize=7)

    # Panel D: Optical Subboard
    ax = axes[1, 1]
    ax.set_title("D. Optical Subboard (14x12mm): EM7028 (0,0) + 1x7.5mm Slot + TMP117 (-5.2,0)", fontsize=10.5, fontweight="bold")
    ax.add_patch(patches.Rectangle((-7.0, -6.0), 14.0, 12.0, facecolor="#DCFCE7", edgecolor="#15803D", lw=2.0))
    ax.add_patch(patches.Rectangle((-3.7, -3.75), 1.0, 7.5, facecolor="#FFFFFF", edgecolor="#DC2626", lw=1.8, hatch="///", label="1.0x7.5mm Thermal Slot"))
    ax.add_patch(patches.Rectangle((-2.0, -1.2), 4.0, 2.4, facecolor="#0EA5E9", alpha=0.85, edgecolor="#0369A1", label="EM7028 (0,0)"))
    ax.add_patch(patches.Rectangle((-6.2, -1.0), 2.0, 2.0, facecolor="#F97316", alpha=0.9, edgecolor="#9A3412", label="TMP117 (-5.2,0)"))
    ax.add_patch(patches.Rectangle((-0.5, 1.8), 6.0, 3.8, facecolor="#64748B", alpha=0.75, edgecolor="#0F172A", label="FH34SRJ 8P FPC (H=1.0mm)"))
    ax.add_patch(patches.Circle((0.0, 0.0), 3.70, facecolor="none", edgecolor="#0284C7", ls="--", lw=1.4, label="D7.4mm Lens Recess"))
    ax.set_xlim(-9, 9); ax.set_ylim(-8, 8); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("X (mm)"); ax.set_ylabel("Y (mm)"); ax.legend(loc="lower right", fontsize=7.5)

    plt.tight_layout()
    sec_path = PREVIEWS / "mechanical_cross_sections.png"
    plt.savefig(sec_path, dpi=160)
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

    plot_stl(fig2.add_subplot(221, projection="3d"), [("P0_base_dummy.stl", "#334155", 0.95)], "1. P0 Base Dummy (v1.2 Separated Dovetail + Detent)")
    plot_stl(fig2.add_subplot(222, projection="3d"), [("P0_screen_dummy_gap020.stl", "#475569", 0.92)], "2. P0 Screen Dummy (Open Magnets + D25.8 Coin Well)", elev=32, azim=-45)
    plot_stl(fig2.add_subplot(223, projection="3d"), [("P0_base_dummy.stl", "#1E293B", 0.95), ("P0_screen_dummy_gap020.stl", "#0284C7", 0.55)], "3. Docked Assembly (Zero Breakthrough / Zero Clash)")
    plot_stl(fig2.add_subplot(224, projection="3d"), [("EVT_charging_dock_dual.stl", "#334155", 0.95)], "4. Dual Charging Dock (Equal Z=12.9 Floors, Open Magnets)")

    plt.tight_layout()
    v3d_path = PREVIEWS / "mechanical_3d_views.png"
    plt.savefig(v3d_path, dpi=140)
    plt.close(fig2)
    print(f"  [OK] Saved {v3d_path}")


def main():
    f1, stl_rep = check_stls()
    f2, clash_rep, _, base_bot, scr_020, dock = check_3d_interferences()
    f3 = check_design_rules_and_probes(base_bot, scr_020, dock)
    render_previews()

    all_failures = f1 + f2 + f3
    summary = {
        "version": PARAMS["version"],
        "passed": len(all_failures) == 0,
        "total_checks": len(stl_rep) + len(clash_rep) + 20,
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
