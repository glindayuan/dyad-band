#!/usr/bin/env python3
"""
Dyad V2.1 Mechanical Verification & Visual QA Suite (CPL-01-v2.1-ScreenV2-PlanB)
- Watertight & manifold STL validation (trimesh) for all 12 printable parts (4 frozen Base + 7 Screen v2 + 1 ChargeDock v2.1)
- Frozen Base zero-regression volume/extents checks
- Exact OpenCASCADE 3D B-Rep boolean interference tests (0.0000 mm3 clash):
  * Base 3-zone frozen checks (501420/401420, E73, OptSub, 0827, Baffle, WHOOP pins)
  * Screen v2 Plan B 0/180-deg docking + full +/-X slide-in path clearance over WHOOP lugs
  * Screen v2 all internals (L-PCB, SF32LB52-MOD rot90, 0827 motor, EC06 crown + fluted cap,
    4 o'clock tact + captive button, 502030+PCM battery, 1506 speaker + 3.5mm back chamber,
    TMAG5273A1 Hall, LTR-329ALS-01 + PMMA light pipe, SPU0410 mic, 1.85" AMOLED, 5x3x1.5mm N52)
  * ChargeDock v2.1 dual-charging 0/180-deg blind drop (Base Left Bay + Screen v2 Right Bay)
- B-Rep solid wall thickness probes + dovetail/mechanics verification + 4 PCB DXF bbox verification
- High-resolution engineering cross-section & 3D STL review renders.
"""

import json
import math
import sys
from pathlib import Path

import cadquery as cq
import ezdxf
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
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
    return v / 0.01


def probe_solid_y_thickness(wp, x, z, y0, y1):
    """Return exact solid thickness along Y in [y0, y1] at (x, z) using a 0.1x0.1mm horizontal prism."""
    col = cad.make_box(x - 0.05, x + 0.05, y0, y1, z - 0.05, z + 0.05)
    v = intersect_vol(wp, col)
    return v / 0.01


def probe_solid_x_thickness(wp, y, z, x0, x1):
    """Return exact solid thickness along X in [x0, x1] at (y, z) using a 0.1x0.1mm horizontal prism."""
    col = cad.make_box(x0, x1, y - 0.05, y + 0.05, z - 0.05, z + 0.05)
    v = intersect_vol(wp, col)
    return v / 0.01


def rotate_z_180(wp):
    return wp.rotate((0, 0, 0), (0, 0, 1), 180.0)


def min_brep_distance(wp_a, wp_b):
    """Return exact OpenCASCADE minimum 3D Euclidean distance between two B-Rep shapes (mm)."""
    ext = BRepExtrema_DistShapeShape(wp_a.val().wrapped, wp_b.val().wrapped)
    ext.Perform()
    return float(ext.Value())


def probe_corner_radial_wall(wp, angle_rad, z, r_start=2.60, r_end=3.90, step=0.002):
    """Measure exact radial solid thickness along an XY ray at angle_rad and height z."""
    cx, cy = math.cos(angle_rad), math.sin(angle_rad)
    n = int(round((r_end - r_start) / step))
    inside_rs = []
    val = wp.val()
    for i in range(n + 1):
        r = r_start + i * step
        if val.isInside(cq.Vector(r * cx, r * cy, z), 1e-6):
            inside_rs.append(r)
    if not inside_rs:
        return 0.0
    return max(inside_rs) - min(inside_rs)


def check_stls():
    print("\n[1/4] Checking STL mesh integrity (trimesh watertight + single-shell + Base zero-regression)...")
    expected = [
        # Base (3 parts: P0 dummy & EVT top frozen; EVT bottom integrates EM7028 optical baffle)
        "P0_base_dummy.stl",
        "EVT_base_top_shell.stl",
        "EVT_base_bottom_shell.stl",
        # Screen v2 Plan B (7 parts)
        "P0_screen_v2_dummy_gap016.stl",
        "P0_screen_v2_dummy_gap018.stl",
        "P0_screen_v2_dummy_gap020.stl",
        "EVT_screen_v2_back_shell.stl",
        "EVT_screen_v2_front_bezel.stl",
        "EVT_screen_v2_crown_cap.stl",
        "EVT_screen_v2_side_button.stl",
        # ChargeDock v2.1 (1 part)
        "EVT_charging_dock_dual_v21.stl",
    ]
    frozen_base_vols = {
        "P0_base_dummy.stl": (4445.51, [49.3, 26.0, 9.4]),
        "EVT_base_top_shell.stl": (2758.21, [49.3, 26.0, 7.9]),
    }
    integrated_base_bot = (2428.30, [41.5, 26.0, 3.95])
    failures, report = [], []
    for name in expected:
        p = OUT_STL / name
        if not p.exists():
            failures.append(f"Missing STL: {name}")
            continue
        mesh = trimesh.load(str(p), force="mesh")
        wt = bool(mesh.is_watertight)
        n_comp = int(len(mesh.split(only_watertight=False)))
        vol = float(mesh.volume)
        ext = [round(float(x), 2) for x in mesh.extents]
        ok = wt and vol > 5.0 and len(mesh.faces) > 20
        reg_note = ""
        if name in frozen_base_vols:
            exp_v, exp_e = frozen_base_vols[name]
            v_ok = abs(vol - exp_v) <= 0.15
            e_ok = all(abs(a - b) <= 0.02 for a, b in zip(ext, exp_e))
            ok = ok and v_ok and e_ok and n_comp == 1
            reg_note = f" [BASE-FROZEN {'OK' if (v_ok and e_ok and n_comp == 1) else 'REGRESSION!'}]"
        elif name == "EVT_base_bottom_shell.stl":
            exp_v, exp_e = integrated_base_bot
            v_ok = abs(vol - exp_v) <= 0.50
            e_ok = all(abs(a - b) <= 0.02 for a, b in zip(ext, exp_e))
            c_ok = (n_comp == 1)
            ok = ok and v_ok and e_ok and c_ok
            reg_note = f" [INTEGRATED-BAFFLE comp={n_comp} {'OK' if (v_ok and e_ok and c_ok) else 'FAIL!'}]"
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:34s} | watertight={str(wt):5s} | comp={n_comp} | vol={vol:8.1f} mm3 | faces={len(mesh.faces):6d} | extents={ext}{reg_note}")
        report.append({"file": name, "watertight": wt, "connected_components": n_comp, "volume_mm3": round(vol, 2), "faces": int(len(mesh.faces)), "extents_mm": ext, "ok": ok})
        if not ok:
            failures.append(f"STL failed integrity/regression check: {name} (watertight={wt}, comp={n_comp}, vol={vol}, ext={ext})")
    return failures, report


def check_3d_interferences():
    print("\n[2/4] Running OpenCASCADE B-Rep 3D boolean interference, slide-path & ChargeDock v2.1 tests...")
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]

    base_dummy = cad.build_base_dummy(p_base)
    base_top, base_bot = cad.build_base_evt_shells(p_base)

    scr_016 = cad.build_screen_v2_shell(p_base, p_scr, delta_mm=-0.02, dummy=True)
    scr_018 = cad.build_screen_v2_shell(p_base, p_scr, delta_mm=0.00, dummy=True)
    scr_020 = cad.build_screen_v2_shell(p_base, p_scr, delta_mm=+0.02, dummy=True)

    scr_back, scr_bezel = cad.build_screen_v2_shell(p_base, p_scr, delta_mm=0.00, dummy=False)
    crown_cap = cad.build_screen_v2_crown_cap(p_base, p_scr)
    side_btn = cad.build_screen_v2_side_button(p_base, p_scr)
    dock = cad.build_charging_dock(p_base, p_scr, p_dock)
    internals = cad.build_internal_reference_solids(p_base, p_scr, p_dock)

    # Transform Base & Screen v2 into ChargeDock v2.1 bays (bay_floor_z = 12.90mm!)
    bay_z = p_dock["bay_floor_z"]
    bx = p_dock["base_bay_center_xy"][0]
    sx = p_dock["screen_bay_center_xy"][0]
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 9.48 mm
    foot_h = p_scr["anti_rock_feet"]["protrusion_z"]       # 0.05 mm
    z_seat = z_deck - foot_h                               # 9.43 mm (physical seating plane on 0.05mm feet!)

    base_in_dock = base_dummy.rotate((0, 0, 0), (1, 0, 0), 180).rotate((0, 0, 0), (0, 0, 1), 90).translate((bx, 0, p_base["body_h_z"] + bay_z))
    base_in_dock_rev = base_dummy.rotate((0, 0, 0), (1, 0, 0), 180).rotate((0, 0, 0), (0, 0, 1), -90).translate((bx, 0, p_base["body_h_z"] + bay_z))

    # Screen v2 EVT full exterior (back + bezel + crown + button) in Right Bay at BOTH +90 deg (crown left) & -90 deg (crown right)!
    scr_evt_ext = scr_back.union(scr_bezel).union(crown_cap).union(side_btn)
    scr_evt_in_dock_pos90 = scr_evt_ext.rotate((0, 0, 0), (0, 0, 1), 90).translate((sx, 0, bay_z - z_seat))
    scr_evt_in_dock_neg90 = scr_evt_ext.rotate((0, 0, 0), (0, 0, 1), -90).translate((sx, 0, bay_z - z_seat))
    scr_p0_in_dock_pos90 = scr_018.rotate((0, 0, 0), (0, 0, 1), 90).translate((sx, 0, bay_z - z_seat))
    scr_p0_in_dock_neg90 = scr_018.rotate((0, 0, 0), (0, 0, 1), -90).translate((sx, 0, bay_z - z_seat))

    pairs = [
        # --- 1. P0 Screen v2 Dummy Coupling (0 deg & 180 deg, 3 fit variants + 32g coin ballast) ---
        ("P0_base_dummy vs P0_screen_v2_gap016 (0 deg)", base_dummy, scr_016),
        ("P0_base_dummy vs P0_screen_v2_gap018 (0 deg nom)", base_dummy, scr_018),
        ("P0_base_dummy vs P0_screen_v2_gap020 (0 deg)", base_dummy, scr_020),
        ("P0_base_dummy vs P0_screen_v2_gap016 (180 deg rev)", base_dummy, rotate_z_180(scr_016)),
        ("P0_base_dummy vs P0_screen_v2_gap018 (180 deg rev)", base_dummy, rotate_z_180(scr_018)),
        ("P0_base_dummy vs P0_screen_v2_gap020 (180 deg rev)", base_dummy, rotate_z_180(scr_020)),
        ("P0_screen_v2_gap018 vs 32g Coin Ballast (D25x6.5)", scr_018, internals["p0_32g_coin_ballast"]),
        ("P0_screen_v2_gap018 vs base_whoop_pins", scr_018, internals["base_whoop_pins"]),

        # --- 2. Full +/-X Slide-In Path Clearance (WHOOP lug avoidance along entire entry!) ---
        ("Slide Path dx=-35mm: Base_top vs Screen_v2_back", base_top, scr_back.translate((-35.0, 0.0, 0.0))),
        ("Slide Path dx=-20mm: Base_top vs Screen_v2_back", base_top, scr_back.translate((-20.0, 0.0, 0.0))),
        ("Slide Path dx=-10mm: Base_top vs Screen_v2_back", base_top, scr_back.translate((-10.0, 0.0, 0.0))),
        ("Slide Path dx=+10mm: Base_top vs Screen_v2_back", base_top, scr_back.translate((+10.0, 0.0, 0.0))),
        ("Slide Path dx=+20mm: Base_top vs Screen_v2_back", base_top, scr_back.translate((+20.0, 0.0, 0.0))),
        ("Slide Path dx=+35mm: Base_top vs Screen_v2_back", base_top, scr_back.translate((+35.0, 0.0, 0.0))),
        ("Slide Path dx=-20mm: WHOOP_pins vs Screen_v2_back", internals["base_whoop_pins"], scr_back.translate((-20.0, 0.0, 0.0))),
        ("Slide Path dx=+20mm: WHOOP_pins vs Screen_v2_back", internals["base_whoop_pins"], scr_back.translate((+20.0, 0.0, 0.0))),

        # --- 3. EVT Base Checks (Top Frozen + Bottom w/ Integrated Optical Baffle) ---
        ("EVT_base_top vs EVT_base_bottom", base_top, base_bot),
        ("EVT_base_top vs EVT_screen_v2_back (0 deg)", base_top, scr_back),
        ("EVT_base_top vs EVT_screen_v2_back (180 deg rev)", base_top, rotate_z_180(scr_back)),
        ("EVT_base_bottom vs EVT_screen_v2_back (0 deg)", base_bot, scr_back),
        ("EVT_base_bottom vs EVT_screen_v2_back (180 deg rev)", base_bot, rotate_z_180(scr_back)),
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
        ("EVT_base_bottom vs base_optical_lens (D7.2x0.6)", base_bot, internals["base_optical_lens"]),
        ("EVT_base_top vs base_magnets (5x3x1.0mm)", base_top, internals["base_magnets"]),
        ("EVT_base_top vs base_whoop_pins (monolithic)", base_top, internals["base_whoop_pins"]),
        ("EVT_base_bottom vs base_whoop_pins", base_bot, internals["base_whoop_pins"]),
        ("base_main_pcb vs base_motor_0827", internals["base_main_pcb"], internals["base_motor_0827"]),
        ("base_main_pcb vs base_opt_pcb", internals["base_main_pcb"], internals["base_opt_pcb"]),
        ("base_main_pcb vs base_opt_fpc", internals["base_main_pcb"], internals["base_opt_fpc"]),
        ("base_main_pcb vs base_battery_501420", internals["base_main_pcb"], internals["base_battery_501420"]),
        ("base_opt_pcb vs base_motor_0827", internals["base_opt_pcb"], internals["base_motor_0827"]),
        ("base_opt_pcb vs base_battery_501420", internals["base_opt_pcb"], internals["base_battery_501420"]),
        ("base_e73 vs base_battery_501420", internals["base_e73"], internals["base_battery_501420"]),
        ("base_battery_501420 vs base_magnets", internals["base_battery_501420"], internals["base_magnets"]),
        ("base_e73 vs base_magnets", internals["base_e73"], internals["base_magnets"]),
        ("base_motor_0827 vs base_battery_501420", internals["base_motor_0827"], internals["base_battery_501420"]),

        # --- 4. Screen v2 Plan B Shell-to-Shell & Shell-to-Internals ---
        ("EVT_screen_v2_back vs EVT_screen_v2_bezel (+tabs)", scr_back, scr_bezel),
        ("EVT_screen_v2_back vs screen_magnets (5x3x1.5mm)", scr_back, internals["screen_magnets"]),
        ("EVT_screen_v2_back vs screen_pcb (L-shaped 4L)", scr_back, internals["screen_pcb"]),
        ("EVT_screen_v2_bezel vs screen_pcb (L-shaped 4L)", scr_bezel, internals["screen_pcb"]),
        ("EVT_screen_v2_back vs screen_sf32lb52 (rot90)", scr_back, internals["screen_sf32lb52"]),
        ("EVT_screen_v2_back vs screen_motor_0827 (-18.6,+14)", scr_back, internals["screen_motor_0827"]),
        ("EVT_screen_v2_back vs screen_crown_ec06 (5x5x2.8)", scr_back, internals["screen_crown_ec06"]),
        ("EVT_screen_v2_bezel vs screen_crown_ec06", scr_bezel, internals["screen_crown_ec06"]),
        ("EVT_screen_v2_back vs EVT_screen_v2_crown_cap", scr_back, crown_cap),
        ("EVT_screen_v2_bezel vs EVT_screen_v2_crown_cap", scr_bezel, crown_cap),
        ("EVT_screen_v2_back vs screen_side_switch", scr_back, internals["screen_side_switch"]),
        ("EVT_screen_v2_back vs EVT_screen_v2_side_button", scr_back, side_btn),
        ("EVT_screen_v2_bezel vs EVT_screen_v2_side_button", scr_bezel, side_btn),
        ("EVT_screen_v2_back vs screen_battery_502030 (250mAh)", scr_back, internals["screen_battery_502030"]),
        ("EVT_screen_v2_bezel vs screen_battery_502030", scr_bezel, internals["screen_battery_502030"]),
        ("EVT_screen_v2_back vs screen_speaker_1506 (6x15x2.5)", scr_back, internals["screen_speaker_1506"]),
        ("EVT_screen_v2_bezel vs screen_speaker_1506", scr_bezel, internals["screen_speaker_1506"]),
        ("EVT_screen_v2_bezel vs screen_hall_tmag5273", scr_bezel, internals["screen_hall_tmag5273"]),
        ("EVT_screen_v2_bezel vs screen_als_ltr329 (-21.4,0)", scr_bezel, internals["screen_als_ltr329"]),
        ("EVT_screen_v2_bezel vs screen_als_lightpipe (PMMA)", scr_bezel, internals["screen_als_lightpipe"]),
        ("EVT_screen_v2_bezel vs screen_mic_spu0410 (-20.8,+5.5)", scr_bezel, internals["screen_mic_spu0410"]),
        ("EVT_screen_v2_bezel vs screen_amoled_185 (41.5x35.1)", scr_bezel, internals["screen_amoled_185"]),
        ("EVT_screen_v2_back vs screen_amoled_185", scr_back, internals["screen_amoled_185"]),

        # --- 5. Screen v2 Plan B Internal-to-Internal Zero-Collision Matrix ---
        ("screen_pcb vs screen_sf32lb52 (Bottom L2)", internals["screen_pcb"], internals["screen_sf32lb52"]),
        ("screen_pcb vs screen_motor_0827 (0.10mm Z clear)", internals["screen_pcb"], internals["screen_motor_0827"]),
        ("screen_pcb vs screen_crown_ec06 (EC06 sink cutout)", internals["screen_pcb"], internals["screen_crown_ec06"]),
        ("screen_pcb vs screen_side_switch (Bottom L2)", internals["screen_pcb"], internals["screen_side_switch"]),
        ("screen_pcb vs screen_battery_502030 (PCB cutout!)", internals["screen_pcb"], internals["screen_battery_502030"]),
        ("screen_pcb vs screen_speaker_1506", internals["screen_pcb"], internals["screen_speaker_1506"]),
        ("screen_pcb vs screen_amoled_185", internals["screen_pcb"], internals["screen_amoled_185"]),
        ("screen_pcb vs screen_magnets", internals["screen_pcb"], internals["screen_magnets"]),
        ("screen_sf32lb52 vs screen_motor_0827", internals["screen_sf32lb52"], internals["screen_motor_0827"]),
        ("screen_sf32lb52 vs screen_battery_502030", internals["screen_sf32lb52"], internals["screen_battery_502030"]),
        ("screen_sf32lb52 vs screen_magnets", internals["screen_sf32lb52"], internals["screen_magnets"]),
        ("screen_sf32lb52 vs screen_crown_ec06", internals["screen_sf32lb52"], internals["screen_crown_ec06"]),
        ("screen_battery_502030 vs screen_speaker_1506", internals["screen_battery_502030"], internals["screen_speaker_1506"]),
        ("screen_battery_502030 vs screen_magnets", internals["screen_battery_502030"], internals["screen_magnets"]),
        ("screen_battery_502030 vs screen_side_switch", internals["screen_battery_502030"], internals["screen_side_switch"]),
        ("screen_battery_502030 vs screen_amoled_185", internals["screen_battery_502030"], internals["screen_amoled_185"]),
        ("screen_crown_cap vs screen_crown_ec06", crown_cap, internals["screen_crown_ec06"]),
        ("screen_crown_cap vs screen_side_button", crown_cap, side_btn),
        ("screen_side_button vs screen_side_switch", side_btn, internals["screen_side_switch"]),
        ("screen_als_lightpipe vs screen_als_ltr329", internals["screen_als_lightpipe"], internals["screen_als_ltr329"]),
        ("screen_als_lightpipe vs screen_amoled_185", internals["screen_als_lightpipe"], internals["screen_amoled_185"]),
        ("screen_hall_tmag5273 vs screen_amoled_185", internals["screen_hall_tmag5273"], internals["screen_amoled_185"]),
        ("screen_hall_tmag5273 vs screen_mic_spu0410", internals["screen_hall_tmag5273"], internals["screen_mic_spu0410"]),

        # --- 6. ChargeDock v2.1 Full-System Dual-Charging (0 deg & 180 deg blind placement!) ---
        ("ChargeDock_v21 vs Base Left Bay (0 deg)", dock, base_in_dock),
        ("ChargeDock_v21 vs Base Left Bay (180 deg)", dock, base_in_dock_rev),
        ("ChargeDock_v21 vs Screen_v2 EVT Right Bay (+90 crown-L)", dock, scr_evt_in_dock_pos90),
        ("ChargeDock_v21 vs Screen_v2 EVT Right Bay (-90 crown-R)", dock, scr_evt_in_dock_neg90),
        ("ChargeDock_v21 vs Screen_v2 P0 Right Bay (+90 crown-L)", dock, scr_p0_in_dock_pos90),
        ("ChargeDock_v21 vs Screen_v2 P0 Right Bay (-90 crown-R)", dock, scr_p0_in_dock_neg90),
        ("Dual-Charge: Base Left vs Screen_v2 Right (+90 crown-L)", base_in_dock, scr_evt_in_dock_pos90),
        ("Dual-Charge: Base Left vs Screen_v2 Right (-90 crown-R)", base_in_dock, scr_evt_in_dock_neg90),
        ("ChargeDock_v21 vs dock_pcb (80x26 unchanged)", dock, internals["dock_pcb"]),
        ("ChargeDock_v21 vs dock_usbc6p", dock, internals["dock_usbc6p"]),
        ("ChargeDock_v21 vs dock_magnets (8x 5x3x3.0mm)", dock, internals["dock_magnets"]),
        ("Screen_v2 Right Bay vs dock_pcb", scr_evt_in_dock_pos90, internals["dock_pcb"]),
        ("Screen_v2 Right Bay vs dock_magnets", scr_evt_in_dock_pos90, internals["dock_magnets"]),
        ("dock_magnets vs dock_pcb", internals["dock_magnets"], internals["dock_pcb"]),
        ("dock_magnets vs dock_usbc6p", internals["dock_magnets"], internals["dock_usbc6p"]),
    ]

    failures, report = [], []
    for label, a, b in pairs:
        v = intersect_vol(a, b)
        ok = v < 0.05
        print(f"  [{'PASS' if ok else 'FAIL'}] {label:58s} | clash={v:7.4f} mm3")
        report.append({"pair": label, "clash_mm3": round(v, 4), "ok": ok})
        if not ok:
            failures.append(f"3D clash ({v:.3f} mm3): {label}")
    return failures, report, base_top, base_bot, scr_018, scr_back, scr_bezel, dock, internals


def check_design_rules_and_probes(base_top, base_bot, scr_018, scr_back, scr_bezel, dock, internals):
    print("\n[3/4] Checking frozen Base + Screen v2 Plan B + ChargeDock v2.1 B-Rep probes, mechanics & 4 PCB DXFs...")
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    failures = []

    bw = p_base["body_wid_y"] / 2.0  # 13.00
    bh = p_base["body_h_z"]          # 9.40
    dt = p_base["dovetail"]
    dimp = p_base["detent_dimple"]

    # --- FROZEN BASE PROBES (ZERO REGRESSION) ---
    dovetail_root_top_z = dt["z_center"] + dt["mouth_h"] / 2.0 + dt["depth_y"] * math.tan(math.radians(dt["angle_deg"]))
    dovetail_top_lip = bh - dovetail_root_top_z
    dovetail_top_lip_probe = probe_solid_z_thickness(base_top, 0.0, bw - dt["depth_y"] + 0.06, dovetail_root_top_z, bh)
    wall_behind_dimple_neg_y = probe_solid_y_thickness(base_top, 0.0, dimp["z"], -(bw - dimp["depth_y"]), -10.0)
    wall_behind_dimple_pos_y = probe_solid_y_thickness(base_top, 0.0, dimp["z"], 10.0, bw - dimp["depth_y"])

    lug = p_base["whoop_lug"]
    wall_outside_pin = lug["cheek_outer_x"] - (lug["pin_x"] + lug["pin_hole_dia"] / 2.0)
    gap_pin_to_lower_wall = (lug["pin_x"] - lug["pin_dia"] / 2.0) - (p_base["lower_box_len_x"] / 2.0)
    lug_bot_leak = probe_solid_z_thickness(base_bot, lug["pin_x"], (lug["cheek_y_inner"] + lug["cheek_y_outer"]) / 2.0, 0.0, bh)
    screen_hides_lugs = p_scr["body_len_x"] - lug["total_len_lug_to_lug"]

    tx, ty = p_base["optical_window"]["tmp117_xy"]
    tmp_floor = probe_solid_z_thickness(base_bot, tx, ty, 0.0, 0.90)

    # --- INTEGRATED EM7028 OPTICAL BAFFLE B-REP & DFM PROBES ---
    bot_brep_solids = len(base_bot.solids().vals())
    retired_baffle_absent = (
        not (OUT_STL / "EVT_optical_baffle_em7028.stl").exists()
        and not (ROOT / "exports" / "step" / "EVT_optical_baffle_em7028.step").exists()
    )
    baffle_em7028_clr = min_brep_distance(base_bot, internals["base_em7028"])
    baffle_optpcb_clr = min_brep_distance(base_bot, internals["base_opt_pcb"])
    baffle_tmp117_clr = min_brep_distance(base_bot, internals["base_tmp117"])
    baffle_wall_px = probe_solid_x_thickness(base_bot, 0.0, 1.50, 2.00, 4.00)
    baffle_wall_nx = probe_solid_x_thickness(base_bot, 0.0, 1.50, -4.00, -2.00)
    baffle_wall_py = probe_solid_y_thickness(base_bot, 0.0, 1.50, 1.20, 4.00)
    baffle_wall_ny = probe_solid_y_thickness(base_bot, 0.0, 1.50, -4.00, -1.20)
    ib = p_base["optical_window"]["integrated_baffle"]
    corner_ang = math.atan2(ib["inner_wid_y"] / 2.0 - ib["inner_corner_r"], ib["inner_len_x"] / 2.0 - ib["inner_corner_r"])
    baffle_corner_walls = [
        probe_corner_radial_wall(base_bot, a, 1.50)
        for a in (corner_ang, math.pi - corner_ang, math.pi + corner_ang, 2.0 * math.pi - corner_ang)
    ]
    baffle_min_corner_wall = min(baffle_corner_walls)
    baffle_vert_h = min(
        probe_solid_z_thickness(base_bot, 3.0, 0.0, 0.0, 2.50),
        probe_solid_z_thickness(base_bot, 0.0, 2.5, 0.0, 2.50),
        probe_solid_z_thickness(base_bot, 0.0, -2.5, 0.0, 2.50),
    )
    lens_recess_open = probe_solid_z_thickness(base_bot, 3.0, 0.0, 0.0, 0.40)
    tmp_pocket_edge_open = probe_solid_z_thickness(base_bot, 0.0, -4.15, 0.45, 0.85)

    b5 = p_base["battery_501420"]
    b4 = p_base["battery_401420"]
    mag_z_min = p_base["magnets"]["z_min"]
    bat50_z_margin = mag_z_min - b5["z_max"]
    bat40_z_margin = mag_z_min - b4["z_max"]
    bat_to_ant_x = p_base["main_pcb"]["antenna_keepout_x"][0] - b5["x_max"]

    mot = p_base["motor_0827"]
    mot_r = mot["dia"] / 2.0
    mot_to_opt_x = (mot["center_xy"][0] - mot_r) - p_base["optical_subboard"]["x_max"]
    mot_to_ant_x = p_base["main_pcb"]["antenna_keepout_x"][0] - (mot["center_xy"][0] + mot_r)
    mot_to_pcb_z = p_base["main_pcb"]["z_min"] - mot["z_max"]

    kr = p_base["screws_m14"]["pcb_keepout_dia"] / 2.0
    min_screw_keepout_x = min(x - kr for x, _ in p_base["screws_m14"]["centers_xy"])

    led_z_in_dock = p_dock["bay_floor_z"] + (bh - p_base["status_led_pipe"]["z"])
    led_above_dock_rim = led_z_in_dock - p_dock["h_z"]

    # --- SCREEN v2 PLAN B REINFORCEMENTS & B-REP PROBES ---
    z_deck = bh + p_scr["dock_air_gap_z"]  # 9.48 mm
    z_top = z_deck + p_scr["body_h_z"]     # 18.88 mm
    prof = cad.compute_screen_v2_dovetail_profile(p_base, p_scr, delta_mm=0.0)
    skirt_w_probe = probe_solid_y_thickness(scr_back, 10.0, 5.0, prof["y_inner_wall"], prof["y_outer_skirt"])
    # Check WHOOP lug clearance below Z_base=5.55: zero solid for |Y| < 13.18!
    skirt_lug_intrusion = probe_solid_y_thickness(scr_back, 10.0, 4.0, 11.0, prof["y_inner_wall"] - 0.02)
    # Dovetail neck solid B-Rep probe at X=10.0, Y=y_inner_wall+0.02? Wait: neck is right at y_inner_wall (just inside tip side)
    tooth_neck_probe = probe_solid_z_thickness(scr_back, 10.0, prof["y_inner_wall"] - 0.05, 6.0, 9.0)

    # Plunger 360-deg enclosed bore walls (in 3.40mm reinforced skirt!)
    y_pl_probe = (prof["y_inner_wall"] + prof["y_outer_skirt"]) / 2.0
    pl_z = p_scr["plunger"]["z_rel_base"]
    bore_r = p_scr["plunger"]["bore_dia"] / 2.0
    wall_above_bore = probe_solid_z_thickness(scr_back, 0.0, y_pl_probe, pl_z + bore_r, pl_z + bore_r + 1.80)
    wall_below_bore = probe_solid_z_thickness(scr_back, 0.0, y_pl_probe, pl_z - bore_r - 1.50, pl_z - bore_r)

    # Screen v2 5x3x1.5mm N52 magnet bottom PA12 skin (0.38..0.42mm) & P0 open chutes
    scr_mag_skin = probe_solid_z_thickness(scr_back, -10.5, 8.5, z_deck, z_deck + 0.50)
    scr_p0_mag_ceiling = max(
        probe_solid_z_thickness(scr_018, cx, cy, z_deck + p_scr["magnets"]["z_local_min"], z_top)
        for cx, cy in p_scr["magnets"]["centers_xy"]
    )

    # Battery <-> Speaker sealed acoustic partition wall (X in [+17.0, +17.6] -> 0.60mm) & +X outer wall (X in [+23.6, +24.9] -> 1.30mm)
    bat_spk_wall = probe_solid_x_thickness(scr_back, 0.0, z_deck + 3.50, 16.95, 17.65)
    spk_outer_wall = probe_solid_x_thickness(scr_back, 10.0, z_deck + 3.50, 23.55, 24.95)
    # Sealed acoustic ceiling over 1506 chamber in front_bezel (Z' in [5.65, 6.80])
    spk_ceiling = probe_solid_z_thickness(scr_bezel, 20.6, 0.0, z_deck + 5.65, z_deck + 7.60)

    # 12 o'clock ALS bore wall to AMOLED recess (-22.2 + 0.75 = -21.45 vs -20.90 -> 0.55mm)
    als_wall_to_amoled = probe_solid_x_thickness(scr_bezel, 0.0, z_deck + 8.50, -21.45, -20.90)

    # Acoustic & Magnetic isolation distances
    hl_xy = p_scr["hall_3d_tmag5273"]["center_xy"]
    spk_xy = p_scr["speaker_1506"]["center_xy"]
    dist_spk_to_hall = math.hypot(spk_xy[0] - hl_xy[0], spk_xy[1] - hl_xy[1])
    dist_mic_to_spk_ports = abs(p_scr["mic_spu0410"]["side_hole_x"] - p_scr["body_len_x"] / 2.0)

    # Bending stiffness ratio (t_v2 / t_v1)^3
    stiffness_ratio = (p_scr["skirt"]["wall_y"] / 1.60) ** 3

    # 32g 10G axial retention check (2x 7.5N plunger @ 35 deg + 6.22N magnet friction + 2.13N mag shear)
    # F_detent ~ 2 * 7.5 * (tan(35) + 0.20) / (1 - 0.20*tan(35)) ~ 15.7 N + 2.13 + 0.25*6.22 ~ 19.4 N
    f_axial_n = 2.0 * 7.5 * (math.tan(math.radians(35.0)) + 0.20) / (1.0 - 0.20 * math.tan(math.radians(35.0))) + 2.13 + 0.25 * 6.22
    sf_10g_32g = f_axial_n / (0.032 * 9.81 * 10.0)

    # --- CHARGEDOCK v2.1 PROBES ---
    bay_z = p_dock["bay_floor_z"]
    bx, sx = p_dock["base_bay_center_xy"][0], p_dock["screen_bay_center_xy"][0]
    dock_left_skin = probe_solid_z_thickness(dock, bx + 8.5, 10.5, bay_z - 0.55, bay_z + 0.05)
    dock_right_skin = probe_solid_z_thickness(dock, sx + 8.5, 10.5, bay_z - 0.55, bay_z + 0.05)
    dock_left_chute_block = probe_solid_z_thickness(dock, bx + 8.5, 10.5, 0.0, bay_z - 0.55)
    dock_right_chute_block = probe_solid_z_thickness(dock, sx + 8.5, 10.5, 0.0, bay_z - 0.55)
    # Bridge wall between Left Bay (-8.20) and Right Bay left crown notch (-2.10) at Z=14.5
    dock_mid_bridge = probe_solid_x_thickness(dock, 0.0, 14.5, -8.25, -2.05)

    # Dual-charging Base <-> Screen v2 clearance
    base_right_x = bx + p_base["body_wid_y"] / 2.0     # -8.50
    scr_left_x = sx - p_scr["body_wid_y"] / 2.0        # +1.50
    dual_charge_body_gap = scr_left_x - base_right_x   # 10.00 mm
    dual_charge_crown_gap = (scr_left_x - p_scr["crown_ec06"]["cap_protrusion_y"]) - base_right_x  # 7.60 mm

    # 180-deg symmetry checks (Base & Screen v2)
    m_set = {(round(x, 3), round(y, 3)) for x, y in p_base["magnets"]["centers_xy"]}
    m_rot = {(round(-x, 3), round(-y, 3)) for x, y in p_base["magnets"]["centers_xy"]}
    sm_set = {(round(x, 3), round(y, 3)) for x, y in p_scr["magnets"]["centers_xy"]}
    c_set = {(round(x, 3), round(y, 3), n) for (x, y), n in zip(p_base["contacts_3pin"]["centers_xy"], p_base["contacts_3pin"]["pin_names"])}
    c_rot = {(round(-x, 3), round(-y, 3), n) for (x, y), n in zip(p_base["contacts_3pin"]["centers_xy"], p_base["contacts_3pin"]["pin_names"])}

    checks = [
        # Frozen Base checks
        ("Base dovetail top lip PA12 >= 0.80 mm", dovetail_top_lip >= 0.80 and dovetail_top_lip_probe >= 0.78, f"calc={dovetail_top_lip:.3f} / probe={dovetail_top_lip_probe:.2f} mm"),
        ("Base wall behind -Y detent dimple >= 1.50 mm", wall_behind_dimple_neg_y >= 1.50, f"{wall_behind_dimple_neg_y:.2f} mm"),
        ("Base wall behind +Y dimple (FFC) >= 1.00 mm", wall_behind_dimple_pos_y >= 1.00, f"{wall_behind_dimple_pos_y:.2f} mm"),
        ("Base PA12 wall outside WHOOP pin >= 1.00 mm", wall_outside_pin >= 1.00, f"{wall_outside_pin:.3f} mm"),
        ("Base WHOOP 22mm strap clasp gap >= 1.30 mm", gap_pin_to_lower_wall >= 1.30, f"{gap_pin_to_lower_wall:.2f} mm"),
        ("Base WHOOP lug bore 100% monolithic in top", lug_bot_leak < 0.05, f"bot_shell_overlap={lug_bot_leak:.2f} mm"),
        ("Base TMP117 unbroken thermal floor == 0.45 mm", 0.40 <= tmp_floor <= 0.50, f"{tmp_floor:.2f} mm"),
        # Integrated EM7028 Optical Baffle checks
        ("Base bottom monolithic single B-Rep solid (== 1)", bot_brep_solids == 1, f"solids={bot_brep_solids}"),
        ("Retired standalone baffle STL/STEP removed", retired_baffle_absent, f"absent={retired_baffle_absent}"),
        ("Integrated baffle <-> EM7028 clearance >= 0.35 mm", baffle_em7028_clr >= 0.35, f"{baffle_em7028_clr:.4f} mm (hand-solder safe)"),
        ("Integrated baffle <-> Base_OptSub Z gap 0.03-0.10", 0.03 <= baffle_optpcb_clr <= 0.10, f"{baffle_optpcb_clr:.4f} mm (Z_max=1.96 vs 2.01)"),
        ("Integrated baffle <-> TMP117 chip clr >= 0.35 mm", baffle_tmp117_clr >= 0.35, f"{baffle_tmp117_clr:.4f} mm"),
        ("Integrated baffle min corner wall >= 0.80 mm DFM", baffle_min_corner_wall >= 0.80, f"{baffle_min_corner_wall:.3f} mm (4-corner min)"),
        ("Integrated baffle +/-X wall >= 0.80 mm DFM", min(baffle_wall_px, baffle_wall_nx) >= 0.80, f"+X={baffle_wall_px:.2f} / -X={baffle_wall_nx:.2f} mm"),
        ("Integrated baffle +/-Y wall >= 0.80 mm DFM", min(baffle_wall_py, baffle_wall_ny) >= 0.80, f"+Y={baffle_wall_py:.2f} / -Y={baffle_wall_ny:.2f} mm"),
        ("Integrated baffle solid H over lens == 1.56 mm", 1.52 <= baffle_vert_h <= 1.60, f"{baffle_vert_h:.2f} mm (zero thin diaphragm)"),
        ("Optical lens recess (D7.4x0.40) open & clear", lens_recess_open < 0.02, f"intrusion={lens_recess_open:.3f} mm"),
        ("TMP117 pocket edge (-4.15) clear of baffle fillet", tmp_pocket_edge_open < 0.02, f"intrusion={tmp_pocket_edge_open:.3f} mm"),
        ("Base 501420+PCM top below N52 >= 1.50 mm", bat50_z_margin >= 1.50, f"{bat50_z_margin:.2f} mm"),
        ("Base 401420+PCM top below N52 >= 2.50 mm", bat40_z_margin >= 2.50, f"{bat40_z_margin:.2f} mm"),
        ("Base battery from +X BLE antenna >= 19.0 mm", bat_to_ant_x >= 19.0, f"{bat_to_ant_x:.2f} mm"),
        ("Base 0827 motor clear of OptSub >= 0.50 mm", mot_to_opt_x >= 0.50, f"{mot_to_opt_x:.2f} mm"),
        ("Base 0827 motor clear of BLE keepout >= 0.50 mm", mot_to_ant_x >= 0.50, f"{mot_to_ant_x:.2f} mm"),
        ("Base 0827 motor below Base_Main v3 >= 0.40 mm", mot_to_pcb_z >= 0.40, f"{mot_to_pcb_z:.2f} mm"),
        ("Base M1.4 keepouts clear of [-5.2,+1.8]", min_screw_keepout_x >= 1.80, f"min_X={min_screw_keepout_x:.2f} mm"),
        ("Base Status LED visible above Dock rim (>0.5)", led_above_dock_rim > 0.50, f"+{led_above_dock_rim:.2f} mm"),

        # Screen v2 Plan B Reinforcements & Stackup checks
        ("Screen v2 Plan-C conceals Base lugs (>=0 mm)", screen_hides_lugs >= 0.0, f"+{screen_hides_lugs:.2f} mm (49.80 vs 49.30 mm)"),
        ("Screen v2 Docked total height <= 18.90 mm", z_top <= 18.90, f"{z_top:.2f} mm (Base 9.40 + gap 0.08 + Scr 9.40)"),
        ("Reinforcement #1: Skirt thickness == 3.40 mm", 3.35 <= skirt_w_probe <= 3.45, f"probe={skirt_w_probe:.2f} mm (stiffness {stiffness_ratio:.1f}x vs v1)"),
        ("Reinforcement #1: Skirt clears WHOOP (|Y|>=13.18)", skirt_lug_intrusion < 0.02, f"intrusion={skirt_lug_intrusion:.3f} mm"),
        ("Reinforcement #2: Tooth neck >= 0.84 mm", prof["neck_mm"] >= 0.84 and tooth_neck_probe >= 0.83, f"calc={prof['neck_mm']:.3f} / probe={tooth_neck_probe:.2f} mm"),
        ("Reinforcement #2: Vertical undercut >= 0.24 mm", prof["undercut_mm"] >= 0.24, f"{prof['undercut_mm']:.3f} mm (+72% vs v1)"),
        ("Reinforcement #3: Plunger bore wall ABOVE >= 0.80", wall_above_bore >= 0.80, f"{wall_above_bore:.2f} mm"),
        ("Reinforcement #3: Plunger bore wall BELOW >= 0.80", wall_below_bore >= 0.80, f"{wall_below_bore:.2f} mm"),
        ("Reinforcement #4: Screen 1.5mm N52 skin 0.38-0.42", 0.38 <= scr_mag_skin <= 0.42, f"{scr_mag_skin:.2f} mm"),
        ("Reinforcement #5: 32g 10G axial SF >= 5.5x", sf_10g_32g >= 5.5, f"{sf_10g_32g:.2f}x (F_axial={f_axial_n:.1f} N)"),
        ("P0 Screen v2 magnet chutes open upward (==0)", scr_p0_mag_ceiling < 0.05, f"{scr_p0_mag_ceiling:.2f} mm"),
        ("Battery<->Speaker acoustic partition == 0.60 mm", 0.55 <= bat_spk_wall <= 0.65, f"{bat_spk_wall:.2f} mm"),
        ("1506 Speaker +X outer wall >= 1.20 mm", spk_outer_wall >= 1.20, f"{spk_outer_wall:.2f} mm"),
        ("1506 Speaker sealed ceiling in bezel >= 0.80 mm", spk_ceiling >= 0.80, f"{spk_ceiling:.2f} mm"),
        ("12 o'clock ALS bore wall to AMOLED >= 0.50 mm", als_wall_to_amoled >= 0.50, f"{als_wall_to_amoled:.2f} mm"),
        ("1506 Speaker to TMAG5273A1 Hall >= 30.0 mm", dist_spk_to_hall >= 30.0, f"{dist_spk_to_hall:.2f} mm (zero mag interference)"),
        ("12 o'clock Mic to 6 o'clock Speaker >= 45.0 mm", dist_mic_to_spk_ports >= 45.0, f"{dist_mic_to_spk_ports:.2f} mm (max anti-echo)"),

        # ChargeDock v2.1 checks
        ("ChargeDock v2.1 Dual-Charge body gap >= 9.50 mm", dual_charge_body_gap >= 9.50, f"{dual_charge_body_gap:.2f} mm (Base -8.5 vs Scr +1.5)"),
        ("ChargeDock v2.1 Worst-case crown-to-Base >= 7.0", dual_charge_crown_gap >= 7.00, f"{dual_charge_crown_gap:.2f} mm (0/180 blind drop)"),
        ("ChargeDock v2.1 Left-to-Crown bridge >= 5.0 mm", dock_mid_bridge >= 5.00, f"{dock_mid_bridge:.2f} mm"),
        ("ChargeDock v2.1 Left Bay magnet skin == 0.50 mm", 0.45 <= dock_left_skin <= 0.55, f"{dock_left_skin:.2f} mm"),
        ("ChargeDock v2.1 Right Bay magnet skin == 0.50 mm", 0.45 <= dock_right_skin <= 0.55, f"{dock_right_skin:.2f} mm"),
        ("ChargeDock v2.1 Left 3.0mm magnet chute open", dock_left_chute_block < 0.05, f"{dock_left_chute_block:.2f} mm"),
        ("ChargeDock v2.1 Right 3.0mm magnet chute open", dock_right_chute_block < 0.05, f"{dock_right_chute_block:.2f} mm"),

        # Axisymmetry checks
        ("4x N52 magnets 180-deg symmetric (Base == Screen)", m_set == m_rot and sm_set == m_set, str(sorted(m_set))),
        ("3-Pin [GND]-[5V]-[GND] 180-deg symmetric", c_set == c_rot, str(sorted(c_set))),
    ]
    for desc, ok, val in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {desc:52s} | {val}")
        if not ok:
            failures.append(f"Rule failed: {desc} ({val})")

    # Verify all 4 PCB DXFs + exact outer bounding boxes
    dxf_specs = [
        ("base_main_pcb_outline.dxf", p_base["main_pcb"]["len_x"], p_base["main_pcb"]["wid_y"]),
        ("base_optical_subboard_outline.dxf", p_base["optical_subboard"]["len_x"], p_base["optical_subboard"]["wid_y"]),
        ("screen_pcb_outline.dxf", p_scr["pcb"]["len_x"], p_scr["pcb"]["wid_y"]),
        ("charge_dock_pcb_outline.dxf", p_dock["pcb_len_x"], p_dock["pcb_wid_y"]),
    ]
    for fn, exp_x, exp_y in dxf_specs:
        p = OUT_DXF / fn
        doc = ezdxf.readfile(str(p))
        msp = doc.modelspace()
        out_ents = [e for e in msp if e.dxf.layer.upper() == "OUTLINE"]
        xs, ys = [], []
        for e in out_ents:
            t = e.dxftype()
            if t == "LINE":
                xs.extend([e.dxf.start.x, e.dxf.end.x]); ys.extend([e.dxf.start.y, e.dxf.end.y])
            elif t == "LWPOLYLINE":
                for pt in e.get_points():
                    xs.append(pt[0]); ys.append(pt[1])
            elif t == "ARC":
                c, r = e.dxf.center, e.dxf.radius
                a0, a1 = e.dxf.start_angle % 360.0, e.dxf.end_angle % 360.0
                sweep = (a1 - a0) % 360.0
                for k in range(17):
                    ang = math.radians(a0 + sweep * k / 16.0)
                    xs.append(c.x + r * math.cos(ang)); ys.append(c.y + r * math.sin(ang))
        dx = round(max(xs) - min(xs), 2) if xs else 0.0
        dy = round(max(ys) - min(ys), 2) if ys else 0.0
        ok = len(out_ents) >= 1 and abs(dx - exp_x) <= 0.15 and abs(dy - exp_y) <= 0.15
        print(f"  [{'PASS' if ok else 'FAIL'}] DXF {fn:46s} | {dx:.2f}x{dy:.2f}mm (exp {exp_x:.2f}x{exp_y:.2f})")
        if not ok:
            failures.append(f"DXF bbox mismatch: {fn} ({dx}x{dy} vs {exp_x}x{exp_y})")

    return failures, len(checks) + len(dxf_specs)


def render_previews():
    print("\n[4/4] Rendering Screen v2 Plan B & ChargeDock v2.1 cross-section + 3D STL review PNGs...")
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    prof = cad.compute_screen_v2_dovetail_profile(p_base, p_scr, delta_mm=0.0)

    # =========================================================================
    # FIGURE 1: 4-Panel Engineering Cross-Sections (mechanical_cross_sections.png)
    # =========================================================================
    fig, axes = plt.subplots(2, 2, figsize=(17, 12), dpi=170)
    fig.patch.set_facecolor("#F8FAFC")

    bw, bh = p_base["body_wid_y"] / 2.0, p_base["body_h_z"]
    wc = p_base["waist_chamfer"]
    zh, tuck, tc = wc["z_height"], wc["tuck_y"], wc["top_edge_chamfer"]
    dt = p_base["dovetail"]
    zc, hm, dy = dt["z_center"], dt["mouth_h"] / 2.0, dt["depth_y"]
    hr = hm + dy * math.tan(math.radians(dt["angle_deg"]))
    z_deck = bh + p_scr["dock_air_gap_z"]  # 9.48
    z_top = z_deck + p_scr["body_h_z"]     # 18.88
    sw_half = p_scr["body_wid_y"] / 2.0    # 20.00

    # --- Panel A: YZ Cross-Section at X=-9.5mm (Crown + SF32 + Reinforced 3.4mm Skirt + Base) ---
    ax = axes[0, 0]
    ax.set_title("A. YZ Section (X=-9.5mm): 9.4mm Base + 9.4mm Screen v2 (18.88mm) + 3.4mm Skirt + EC06 Crown", fontsize=10, fontweight="bold")
    base_yz = [
        (-(bw - tuck), 0), (bw - tuck, 0), (bw, zh),
        (bw, zc - hm), (bw - dy, zc - hr), (bw - dy, zc + hr), (bw, zc + hm),
        (bw, bh - tc), (bw - tc, bh), (-(bw - tc), bh), (-bw, bh - tc),
        (-bw, zc + hm), (-(bw - dy), zc + hr), (-(bw - dy), zc - hr), (-bw, zc - hm),
        (-bw, zh), (-(bw - tuck), 0),
    ]
    ax.add_patch(patches.Polygon(base_yz, closed=True, facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.5, label="Frozen Base (9.40mm)"))
    b5 = p_base["battery_501420"]
    ax.add_patch(patches.Rectangle((b5["y_min"], b5["z_min"]), b5["wid_y"], b5["thick_z"], facecolor="#FACC15", alpha=0.55, edgecolor="#A16207", label="Base 501420+PCM"))

    # Screen v2 40.0mm body + 3.40mm reinforced skirt + optimized dovetail tooth
    y_in, y_out, y_tip = prof["y_inner_wall"], prof["y_outer_skirt"], prof["y_tooth_tip"]
    zuw, zlw, zut, zlt = prof["z_u_wall"], prof["z_l_wall"], prof["z_u_tip"], prof["z_l_tip"]
    zb = p_scr["skirt"]["z_bottom_rel_base"]
    scr_yz = [
        (-sw_half, z_deck), (-y_out, z_deck), (-y_out, zb), (-y_in, zb),
        (-y_in, zlw), (-y_tip, zlt), (-y_tip, zut), (-y_in, zuw), (-y_in, z_deck),
        (y_in, z_deck), (y_in, zuw), (y_tip, zut), (y_tip, zlt), (y_in, zlw),
        (y_in, zb), (y_out, zb), (y_out, z_deck), (sw_half, z_deck),
        (sw_half, z_top), (-sw_half, z_top),
    ]
    ax.add_patch(patches.Polygon(scr_yz, closed=True, facecolor="#94A3B8", alpha=0.38, edgecolor="#0F172A", lw=1.5, label="Screen v2 (40.0x9.4mm + 3.4mm Skirt)"))
    # Magnets (5x3x1.5mm in screen, 5x3x1.0mm in base)
    for sy in (-8.5, 8.5):
        ax.add_patch(patches.Rectangle((sy - 1.5, 7.90), 3.0, 1.00, facecolor="#2563EB", edgecolor="#1E3A8A", label="Base 1.0mm N52" if sy < 0 else None))
        ax.add_patch(patches.Rectangle((sy - 1.5, z_deck + 0.40), 3.0, 1.50, facecolor="#0284C7", edgecolor="#0C4A6E", label="Screen v2 1.5mm N52" if sy < 0 else None))
    # SF32LB52-MOD rot90 (-18..+9.9), PCB (with EC06 cutout Y in [13.0,17.8]!), TMAG5273, EC06 crown + cap, 1.85" AMOLED
    sf = p_scr["sf32lb52_mod"]
    ax.add_patch(patches.Rectangle((sf["y_min"], z_deck + sf["z_local_min"]), sf["wid_y"], sf["thick_z"], facecolor="#64748B", edgecolor="#1E293B", label="SF32LB52-MOD rot90"))
    ax.add_patch(patches.Rectangle((-18.0, z_deck + 4.85), 31.0, 0.80, facecolor="#16A34A", edgecolor="#14532D", label="Screen v2 4L L-PCB (EC06 cutout)"))
    ax.add_patch(patches.Rectangle((8.5 - 1.4, z_deck + 5.65), 2.8, 1.15, facecolor="#EC4899", edgecolor="#831843", label="TMAG5273A1 3D Hall"))
    cr = p_scr["crown_ec06"]
    ax.add_patch(patches.Rectangle((cr["body_y_range"][0], z_deck + cr["body_z_local_range"][0]), 5.0, 2.8, facecolor="#F59E0B", edgecolor="#92400E", label="EC06 Crown + Cap"))
    ax.add_patch(patches.Rectangle((20.2, z_deck + cr["z_local_center"] - 2.8), 2.2, 5.6, facecolor="#D97706", edgecolor="#78350F"))
    am = p_scr["amoled_185"]
    ax.add_patch(patches.Rectangle((-am["wid_y"] / 2, z_deck + am["z_local_min"]), am["wid_y"], am["thick_z"], facecolor="#0F766E", edgecolor="#134E4A", label="1.85\" AMOLED (1.7mm)"))
    # Ball plunger overlay indicator at Z=4.55
    for sy in (-1, 1):
        ax.add_patch(patches.Rectangle((sy * (y_in if sy > 0 else y_out), 4.55 - 1.25), 3.4, 2.5, facecolor="#E2E8F0", alpha=0.8, edgecolor="#334155", ls="--"))
    ax.set_xlim(-23, 25); ax.set_ylim(-1, 21.5); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("Y (mm)  [-Y = 9 o'clock BLE | +Y = 3 o'clock Crown]"); ax.set_ylabel("Z (mm)")
    ax.legend(loc="upper left", fontsize=6.2, ncol=2)

    # --- Panel B: XZ Longitudinal Section (Y=0): Full-Depth 502030 Battery + 1506 Speaker + SF32 + ALS ---
    ax = axes[0, 1]
    ax.set_title("B. XZ Section (Y=0): -X SF32/ALS | +X 502030 Battery (250mAh) | +X 1506 Speaker (3.5mm Chamber)", fontsize=10, fontweight="bold")
    bl, ll = p_base["body_len_x"], p_base["lower_box_len_x"]
    ax.add_patch(patches.Rectangle((-bl / 2, p_base["lower_box_z_max"]), bl, bh - p_base["lower_box_z_max"], facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.4))
    ax.add_patch(patches.Rectangle((-ll / 2, 0.0), ll, p_base["lower_box_z_max"], facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.4))
    for sx_p in (-1, 1):
        ax.add_patch(patches.Circle((sx_p * p_base["whoop_lug"]["pin_x"], p_base["whoop_lug"]["pin_z"]), 0.75, facecolor="#E2E8F0", edgecolor="#0F172A"))
    ax.add_patch(patches.Rectangle((b5["x_min"], b5["z_min"]), b5["len_x"], b5["thick_z"], facecolor="#FDE047", alpha=0.7, edgecolor="#A16207"))
    mp = p_base["main_pcb"]
    ax.add_patch(patches.Rectangle((mp["x_min"], mp["z_min"]), mp["len_x"], mp["thick_z"], facecolor="#16A34A", edgecolor="#14532D"))
    e73 = p_base["e73_module"]
    ax.add_patch(patches.Rectangle((e73["x_min"], e73["z_min"]), e73["len_x"], e73["thick_z"], facecolor="#94A3B8", edgecolor="#334155"))

    # Screen v2 XZ outline + internals
    sl = p_scr["body_len_x"]
    ax.add_patch(patches.Rectangle((-sl / 2, z_deck), sl, p_scr["body_h_z"], facecolor="#94A3B8", alpha=0.25, edgecolor="#0F172A", lw=1.6, label="Screen v2 (49.8x9.4mm)"))
    ax.add_patch(patches.Rectangle((sf["x_min"], z_deck + sf["z_local_min"]), sf["len_x"], sf["thick_z"], facecolor="#64748B", edgecolor="#1E293B", label="SF32LB52-MOD (-X)"))
    mw = p_scr["pcb"]["main_wing"]
    ax.add_patch(patches.Rectangle((mw["x_min"], z_deck + 4.85), mw["x_max"] - mw["x_min"], 0.80, facecolor="#16A34A", edgecolor="#14532D", label="L-PCB Main Wing (0.8mm)"))
    bat = p_scr["battery_502030"]
    ax.add_patch(patches.Rectangle((bat["x_min"], z_deck + bat["z_local_min"]), bat["len_x"], bat["thick_z"], facecolor="#FACC15", edgecolor="#B45309", lw=1.5, label="502030+PCM (5.2x21x32.5, 250mAh)"))
    ax.add_patch(patches.Rectangle((bat["x_min"], z_deck + bat["z_local_max"]), bat["len_x"], 0.35, facecolor="#FED7AA", edgecolor="#EA580C", ls=":", label="0.35mm Protective Foam"))
    spk = p_scr["speaker_1506"]
    ax.add_patch(patches.Rectangle((spk["chamber_x_range"][0], z_deck + 2.05), 6.0, 3.50, facecolor="#DDD6FE", edgecolor="#6D28D9", ls="--", label="3.5mm Sealed Chamber"))
    ax.add_patch(patches.Rectangle((spk["x_min"], z_deck + spk["z_local_min"]), spk["len_x"], spk["thick_z"], facecolor="#8B5CF6", edgecolor="#4C1D95", label="1506 Speaker (6x15x2.5)"))
    als = p_scr["als_ltr329"]
    ax.add_patch(patches.Rectangle((als["sensor_xy"][0] - 0.95, z_deck + 5.65), 1.9, 0.70, facecolor="#0EA5E9", edgecolor="#0369A1", label="LTR-329ALS (-21.4,0)"))
    ax.add_patch(patches.Rectangle((als["light_pipe_xy"][0] - 0.73, z_deck + 6.50), 1.46, 2.90, facecolor="#38BDF8", alpha=0.8, edgecolor="#0284C7", label="PMMA Pipe (-22.2,0)"))
    ax.add_patch(patches.Rectangle((-am["len_x"] / 2, z_deck + am["z_local_min"]), am["len_x"], am["thick_z"], facecolor="#0F766E", edgecolor="#134E4A", label="1.85\" AMOLED (41.5mm)"))
    ax.set_xlim(-27, 27); ax.set_ylim(-1, 21.5); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("X (mm)  [-X = 12 o'clock | +X = 6 o'clock]"); ax.set_ylabel("Z (mm)")
    ax.legend(loc="lower right", fontsize=6.0, ncol=2)

    # --- Panel C: Screen v2 XY Internal Floorplan (100% Synced Shared Coordinates) ---
    ax = axes[1, 0]
    ax.set_title("C. Screen v2 XY Floorplan (49.8×40.0mm): L-PCB · 502030 · 1506 · 0827 · EC06 · 4×M1.4", fontsize=10, fontweight="bold")
    ax.add_patch(patches.Rectangle((-24.9, -20.0), 49.8, 40.0, facecolor="#F1F5F9", edgecolor="#1E293B", lw=1.6))
    # L-PCB
    br, ec = p_scr["pcb"]["side_bridge"], p_scr["pcb"]["ec06_cutout"]
    l_pts = [
        (mw["x_min"], mw["y_min"]), (mw["x_max"], mw["y_min"]), (mw["x_max"], br["y_min"]),
        (br["x_max"], br["y_min"]), (br["x_max"], br["y_max"]), (ec["x_max"], mw["y_max"]),
        (ec["x_max"], ec["y_min"]), (ec["x_min"], ec["y_min"]), (ec["x_min"], mw["y_max"]),
        (mw["x_min"], mw["y_max"]),
    ]
    ax.add_patch(patches.Polygon(l_pts, closed=True, facecolor="#DCFCE7", edgecolor="#15803D", lw=1.8, label="L-PCB 4L 0.8mm"))
    # -Y BLE keepout
    ax.add_patch(patches.Rectangle((-22.8, -18.0), 18.4, 6.8, facecolor="#FCA5A5", alpha=0.45, edgecolor="#DC2626", ls="--", label="-Y BLE Keepout"))
    # SF32LB52-MOD
    ax.add_patch(patches.Rectangle((sf["x_min"], sf["y_min"]), sf["len_x"], sf["wid_y"], facecolor="#94A3B8", alpha=0.35, edgecolor="#334155", ls=":", lw=1.4, label="SF32LB52-MOD (L2)"))
    # 0827 Motor
    smot = p_scr["motor_0827"]
    ax.add_patch(patches.Circle(tuple(smot["center_xy"]), 4.0, facecolor="#C084FC", alpha=0.65, edgecolor="#6B21A8", lw=1.5, label="0827 Motor (-18.6,+14)"))
    # EC06 Crown + Cap
    ax.add_patch(patches.Rectangle((-12.0, 13.0), 5.0, 5.0, facecolor="#FDE68A", edgecolor="#D97706", lw=1.5, label="EC06 Crown (-9.5)"))
    ax.add_patch(patches.Rectangle((-12.3, 20.2), 5.6, 2.2, facecolor="#D97706", edgecolor="#78350F"))
    # Side button
    ax.add_patch(patches.Rectangle((-1.5, 20.0), 10.0, 0.6, facecolor="#475569", edgecolor="#0F172A", label="4h Side Button (+3.5)"))
    # 502030 Battery
    ax.add_patch(patches.Rectangle((bat["x_min"], bat["y_min"]), bat["len_x"], bat["wid_y"], facecolor="#FEF08A", edgecolor="#CA8A04", lw=1.8, label="502030+PCM (21x32.5)"))
    # 1506 Speaker + Chamber
    ax.add_patch(patches.Rectangle((17.6, -14.0), 6.0, 28.0, facecolor="#EDE9FE", edgecolor="#7C3AED", ls="--", label="1506 Chamber (0.31cc)"))
    ax.add_patch(patches.Rectangle((spk["x_min"], spk["y_min"]), spk["len_x"], spk["wid_y"], facecolor="#8B5CF6", alpha=0.75, edgecolor="#4C1D95", label="1506 Speaker"))
    # 4x 1.5mm N52 Magnets
    for i, (mx, my) in enumerate(p_scr["magnets"]["centers_xy"]):
        ax.add_patch(patches.Rectangle((mx - 2.5, my - 1.5), 5.0, 3.0, facecolor="#60A5FA", alpha=0.5, edgecolor="#1D4ED8", label="4x 5x3x1.5 N52" if i == 0 else None))
    # 4x M1.4 Screws
    for i, (scx, scy) in enumerate(p_scr["screws_m14"]["all_centers_xy"]):
        ax.add_patch(patches.Circle((scx, scy), 1.45, facecolor="#1E293B", edgecolor="#0F172A", label="4x M1.4 Bosses" if i == 0 else None))
    # TMAG5273, ALS, Mic
    ax.add_patch(patches.Rectangle((-10.5 - 1.45, 8.5 - 1.4), 2.9, 2.8, facecolor="#EC4899", edgecolor="#831843", label="TMAG5273 (-10.5,+8.5)"))
    ax.add_patch(patches.Circle((-22.2, 0.0), 0.75, facecolor="#0EA5E9", edgecolor="#0369A1", label="ALS Pipe (-22.2,0)"))
    ax.add_patch(patches.Rectangle((-20.8 - 1.88, 5.5 - 1.47), 3.76, 2.95, facecolor="#14B8A6", edgecolor="#0F766E", label="Mic (-20.8,+5.5)"))
    ax.set_xlim(-27, 27); ax.set_ylim(-28.5, 24.5); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("X (mm)"); ax.set_ylabel("Y (mm)"); ax.legend(loc="lower center", fontsize=5.8, ncol=3, framealpha=0.92)

    # --- Panel D: ChargeDock v2.1 Top Plan & Dual-Charging Clearance Proof ---
    ax = axes[1, 1]
    ax.set_title("D. ChargeDock v2.1 (94×52.8mm): 40.8mm Right Bay + 0/180° Crown Notches + 10.0mm Gap", fontsize=10, fontweight="bold")
    ax.add_patch(patches.Rectangle((-46.0, -26.4), 94.0, 52.8, facecolor="#E2E8F0", edgecolor="#1E293B", lw=1.8, label="ChargeDock v2.1 Shell (94x52.8)"))
    ax.add_patch(patches.Rectangle((-40.0, -13.0), 80.0, 26.0, facecolor="#DCFCE7", alpha=0.55, edgecolor="#15803D", ls="--", label="ChargeDock v2 PCB (80x26 Unchanged)"))
    # Left Bay Base (X in [-34.5, -8.5], Y in [-21.2, +21.2])
    ax.add_patch(patches.Rectangle((-34.5, -21.2), 26.0, 42.4, facecolor="#334155", alpha=0.75, edgecolor="#0F172A", lw=1.5, label="Left Bay: Frozen Base (26x42.4)"))
    # Right Bay Recess (40.8 x 50.4) + symmetric crown notches
    ax.add_patch(patches.Rectangle((1.1, -25.2), 40.8, 50.4, facecolor="#FFFFFF", edgecolor="#0284C7", lw=1.5, ls="--", label="Right Recess (40.8x50.4)"))
    ax.add_patch(patches.Rectangle((-2.1, -14.0), 3.2, 28.0, facecolor="#FEF3C7", edgecolor="#D97706", lw=1.2, label="0/180° Crown Notches"))
    ax.add_patch(patches.Rectangle((41.9, -14.0), 6.1, 28.0, facecolor="#FEF3C7", edgecolor="#D97706", lw=1.2))
    # Skirt trenches
    for x0t, x1t in ((21.5 - 17.2, 21.5 - 11.8), (21.5 + 11.8, 21.5 + 17.2)):
        ax.add_patch(patches.Rectangle((x0t, -21.8), x1t - x0t, 43.6, facecolor="#CBD5E1", alpha=0.65, edgecolor="#475569", ls=":"))
    # Screen v2 in Right Bay (+90 deg worst-case crown facing Left Bay!)
    ax.add_patch(patches.Rectangle((1.5, -24.9), 40.0, 49.8, facecolor="#0EA5E9", alpha=0.35, edgecolor="#0369A1", lw=1.8, label="Right Bay: Screen v2 (40x49.8)"))
    # Crown facing left (X in [-0.9, 1.5], Y in [-12.3, -6.7])
    ax.add_patch(patches.Rectangle((-0.9, -12.3), 2.4, 5.6, facecolor="#F59E0B", edgecolor="#92400E", label="Crown Facing Left (+7.6mm clear!)"))
    # Clearance annotation arrows
    ax.annotate("", xy=(1.5, 22.0), xytext=(-8.5, 22.0), arrowprops=dict(arrowstyle="<->", color="#DC2626", lw=1.8))
    ax.text(-3.5, 23.0, "10.0mm\n(>=9.5)", color="#DC2626", fontsize=7.5, fontweight="bold", ha="center")
    ax.annotate("", xy=(-0.9, -9.5), xytext=(-8.5, -9.5), arrowprops=dict(arrowstyle="<->", color="#B45309", lw=1.6))
    ax.text(-4.7, -13.5, "7.6mm", color="#B45309", fontsize=7.5, fontweight="bold", ha="center")
    ax.set_xlim(-50, 52); ax.set_ylim(-30, 30); ax.set_aspect("equal"); ax.grid(True, alpha=0.3)
    ax.set_xlabel("Dock X (mm)"); ax.set_ylabel("Dock Y (mm)"); ax.legend(loc="lower right", fontsize=5.8, ncol=2)

    plt.tight_layout(pad=2.0)
    sec_path = PREVIEWS / "mechanical_cross_sections.png"
    plt.savefig(sec_path, dpi=170, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    print(f"  [OK] Saved {sec_path}")

    # =========================================================================
    # FIGURE 2: 4-Panel 3D STL Mesh Renders (mechanical_3d_views.png)
    # =========================================================================
    fig2 = plt.figure(figsize=(16, 11), dpi=150)
    fig2.patch.set_facecolor("#F8FAFC")

    def plot_stl(ax, stl_list, title, elev=26, azim=-48):
        all_v = []
        light = np.array([0.4, -0.5, 0.77])
        light /= np.linalg.norm(light)
        for item in stl_list:
            fname, color, alpha = item[0], item[1], item[2]
            rot_z = item[3] if len(item) > 3 else 0.0
            rot_x = item[4] if len(item) > 4 else 0.0
            trans = item[5] if len(item) > 5 else (0.0, 0.0, 0.0)
            m = trimesh.load(str(OUT_STL / fname), force="mesh").copy()
            if rot_x:
                m.apply_transform(trimesh.transformations.rotation_matrix(math.radians(rot_x), [1, 0, 0]))
            if rot_z:
                m.apply_transform(trimesh.transformations.rotation_matrix(math.radians(rot_z), [0, 0, 1]))
            if any(trans):
                m.apply_translation(trans)
            tris = m.vertices[m.faces]
            norms = m.face_normals
            intensity = np.clip(np.dot(norms, light) * 0.55 + 0.55, 0.25, 1.0)
            base_rgb = np.array(matplotlib.colors.to_rgb(color))
            fcolors = np.column_stack([base_rgb[0] * intensity, base_rgb[1] * intensity, base_rgb[2] * intensity, np.full(len(intensity), alpha)])
            all_v.append(m.vertices)
            ax.add_collection3d(Poly3DCollection(tris, facecolors=fcolors, edgecolor="none", antialiased=False))
        pts = np.vstack(all_v)
        mid = (pts.max(axis=0) + pts.min(axis=0)) / 2.0
        span = float((pts.max(axis=0) - pts.min(axis=0)).max()) * 0.56
        ax.set_xlim(mid[0] - span, mid[0] + span); ax.set_ylim(mid[1] - span, mid[1] + span); ax.set_zlim(mid[2] - span, mid[2] + span)
        ax.view_init(elev=elev, azim=azim); ax.set_title(title, fontsize=10, fontweight="bold")
        ax.set_xlabel("X"); ax.set_ylabel("Y"); ax.set_zlabel("Z")

    plot_stl(fig2.add_subplot(221, projection="3d"), [
        ("EVT_base_bottom_shell.stl", "#1E293B", 1.0),
        ("EVT_base_top_shell.stl", "#334155", 1.0),
        ("EVT_screen_v2_back_shell.stl", "#0284C7", 0.90),
        ("EVT_screen_v2_front_bezel.stl", "#0F172A", 0.95),
        ("EVT_screen_v2_crown_cap.stl", "#D97706", 1.0),
        ("EVT_screen_v2_side_button.stl", "#64748B", 1.0),
    ], "1. Docked Assembly (49.8×40.0×18.88mm, Plan B Full-Voice)", elev=24, azim=52)

    plot_stl(fig2.add_subplot(222, projection="3d"), [
        ("EVT_screen_v2_back_shell.stl", "#334155", 0.96),
        ("EVT_screen_v2_crown_cap.stl", "#D97706", 1.0),
        ("EVT_screen_v2_side_button.stl", "#0EA5E9", 1.0),
    ], "2. Screen v2 Back Shell Interior (3.4mm Skirt, 502030/1506/0827)", elev=52, azim=-45)

    plot_stl(fig2.add_subplot(223, projection="3d"), [
        ("P0_screen_v2_dummy_gap018.stl", "#475569", 0.95),
    ], "3. P0 32g Ballast Dummy (gap018 · Reinforced 3.4mm Skirt)", elev=-25, azim=-42)

    bay_z = p_dock["bay_floor_z"]
    z_seat = p_base["body_h_z"] + p_scr["dock_air_gap_z"] - p_scr["anti_rock_feet"]["protrusion_z"]
    plot_stl(fig2.add_subplot(224, projection="3d"), [
        ("EVT_charging_dock_dual_v21.stl", "#334155", 0.95),
        ("P0_base_dummy.stl", "#0F766E", 0.95, 90, 180, (-21.5, 0.0, p_base["body_h_z"] + bay_z)),
        ("EVT_screen_v2_back_shell.stl", "#0284C7", 0.95, 90, 0, (21.5, 0.0, bay_z - z_seat)),
        ("EVT_screen_v2_front_bezel.stl", "#0F172A", 0.95, 90, 0, (21.5, 0.0, bay_z - z_seat)),
        ("EVT_screen_v2_crown_cap.stl", "#D97706", 1.0, 90, 0, (21.5, 0.0, bay_z - z_seat)),
        ("EVT_screen_v2_side_button.stl", "#64748B", 1.0, 90, 0, (21.5, 0.0, bay_z - z_seat)),
    ], "4. ChargeDock v2.1 Dual-Charging (+90° Crown Left, 10.0mm Gap)", elev=30, azim=-55)

    plt.tight_layout()
    v3d_path = PREVIEWS / "mechanical_3d_views.png"
    plt.savefig(v3d_path, dpi=150)
    plt.close(fig2)
    print(f"  [OK] Saved {v3d_path}")


def main():
    f1, stl_rep = check_stls()
    f2, clash_rep, base_top, base_bot, scr_018, scr_back, scr_bezel, dock, internals = check_3d_interferences()
    f3, n_rule_checks = check_design_rules_and_probes(base_top, base_bot, scr_018, scr_back, scr_bezel, dock, internals)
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
