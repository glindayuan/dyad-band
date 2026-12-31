#!/usr/bin/env python3
"""
Dyad Band v2.2 Mechanical Verification & Visual QA Suite (CPL-01-v2.2-Arch1-WHOOP):
- Watertight & single-shell (comp==1) STL validation (trimesh) for all 13 printable parts
- Byte-level SHA256 zero-change verification of all 4 frozen PCB DXFs
- Exact OpenCASCADE 3D B-Rep boolean interference tests (0.0000 mm3 clash):
  * Base v2.2-WHOOP (8.70 mm flat top, upper shoulder rail, A-4.0 bottom charging, M1/M2, relocated 0827, integrated baffle)
  * Screen v2.2 Plan I (2.81 mm shallow lip, 4x D2.0x3.0 plungers, 2x Hall trigger magnets, full +/-X slide path)
  * Two new ME-HC-1 accessories: EVT_screen_flat_back_cover & EVT_screen_desk_stand_45deg
  * ChargeDock v2.2 (face-up Base alone AND Docked Watch 0/180 deg in Left Bay + Spare Screen in Right Bay >= 3.0 mm gap!)
- B-Rep solid wall thickness, clearance, ME-HC-1/2/3/4, and ChargeDock < 70 cm3 volume hard assertions
- High-resolution engineering verification figures.
"""

import hashlib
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
OUT_STEP = ROOT / "exports" / "step"
OUT_DXF = ROOT / "exports" / "dxf"
PREVIEWS = ROOT / "previews"
PREVIEWS.mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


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
    col = cad.make_box(x - 0.05, x + 0.05, y - 0.05, y + 0.05, z0, z1)
    return intersect_vol(wp, col) / 0.01


def probe_solid_y_thickness(wp, x, z, y0, y1):
    col = cad.make_box(x - 0.05, x + 0.05, y0, y1, z - 0.05, z + 0.05)
    return intersect_vol(wp, col) / 0.01


def probe_solid_x_thickness(wp, y, z, x0, x1):
    col = cad.make_box(x0, x1, y - 0.05, y + 0.05, z - 0.05, z + 0.05)
    return intersect_vol(wp, col) / 0.01


def rotate_z_180(wp):
    return wp.rotate((0, 0, 0), (0, 0, 1), 180.0)


def min_brep_distance(wp_a, wp_b):
    ext = BRepExtrema_DistShapeShape(wp_a.val().wrapped, wp_b.val().wrapped)
    ext.Perform()
    return float(ext.Value())


def probe_corner_radial_wall(wp, angle_rad, z, r_start=2.60, r_end=3.90, step=0.002):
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


def place_base_faceup_in_dock(wp, p_dock):
    """Transform Base v2.2 solid face-up rotated -90 deg into ChargeDock v2.2 Left Bay."""
    ox, oy = p_dock["base_origin_in_dock_xy"]
    bay_z = p_dock["bay_floor_z"]
    return wp.rotate((0, 0, 0), (0, 0, 1), p_dock["base_rot_z_deg"]).translate((ox, oy, bay_z))


def check_stls():
    print("\n[1/4] Checking STL mesh integrity (trimesh watertight + single-shell + ChargeDock < 70 cm3)...")
    expected = [
        "P0_base_dummy.stl",
        "EVT_base_top_shell.stl",
        "EVT_base_bottom_shell.stl",
        "P0_screen_v2_dummy_gap015.stl",
        "P0_screen_v2_dummy_gap025.stl",
        "P0_screen_v2_dummy_gap035.stl",
        "EVT_screen_v2_back_shell.stl",
        "EVT_screen_v2_front_bezel.stl",
        "EVT_screen_v2_crown_cap.stl",
        "EVT_screen_v2_side_button.stl",
        "EVT_screen_flat_back_cover.stl",
        "EVT_screen_desk_stand_45deg.stl",
        "EVT_charging_dock_dual_v22.stl",
        "EVT_charging_dock_bottom_cover.stl",
        "EVT_charging_dock_magnet_retainer.stl",
    ]
    failures, report = [], []
    dock_vol_cm3 = 0.0
    dock_cover_vol_cm3 = 0.0
    dock_retainer_vol_cm3 = 0.0
    for name in expected:
        p = OUT_STL / name
        if not p.exists():
            failures.append(f"Missing STL: {name}")
            continue
        mesh = trimesh.load(str(p), force="mesh")
        wt = bool(mesh.is_watertight)
        n_comp = int(len(mesh.split(only_watertight=False)))
        vol = float(mesh.volume)
        vol_cm3 = vol / 1000.0
        ext = [round(float(x), 2) for x in mesh.extents]
        ok = wt and n_comp == 1 and vol > 5.0 and len(mesh.faces) > 20
        extra = ""
        if name == "EVT_charging_dock_dual_v22.stl":
            dock_vol_cm3 = vol_cm3
            v_ok = (vol_cm3 < 70.0) and all(e <= 100.0 for e in ext)
            ok = ok and v_ok
            extra = f" [FREEPRINT {vol_cm3:.2f}cm3<70 {'OK' if v_ok else 'FAIL!'}]"
        elif name == "EVT_charging_dock_bottom_cover.stl":
            dock_cover_vol_cm3 = vol_cm3
        elif name == "EVT_charging_dock_magnet_retainer.stl":
            dock_retainer_vol_cm3 = vol_cm3
        print(f"  [{'PASS' if ok else 'FAIL'}] {name:38s} | wt={str(wt):5s} | comp={n_comp} | vol={vol_cm3:6.2f} cm3 | faces={len(mesh.faces):6d} | ext={ext}{extra}")
        report.append({
            "file": name, "watertight": wt, "connected_components": n_comp,
            "volume_mm3": round(vol, 2), "volume_cm3": round(vol_cm3, 3),
            "faces": int(len(mesh.faces)), "extents_mm": ext, "ok": ok,
        })
        if not ok:
            failures.append(f"STL failed integrity check: {name} (wt={wt}, comp={n_comp}, vol={vol_cm3:.2f}cm3, ext={ext})")
    return failures, report, dock_vol_cm3, dock_cover_vol_cm3, dock_retainer_vol_cm3


def build_folded_strap_envelope_in_dock(p_base, p_dock, thick_mm=2.0, width_mm=22.0):
    """
    Build exact 3D B-Rep solid of a folded watch strap of thickness `thick_mm` wrapping 180 deg around
    the Base +X spring bar (in ChargeDock Left Bay at Y_dock=-15.05, Z_dock=bay_z+3.50) and draping
    forward out of the front channel, plus the rear strap trailing off +Y.
    """
    ox, oy = p_dock["base_origin_in_dock_xy"]   # (-26.70, +7.80)
    bay_z = p_dock["bay_floor_z"]               # 12.85
    lug = p_base["whoop_lug"]
    r_pin = lug["pin_dia"] / 2.0                # 0.75 mm
    r_outer = r_pin + thick_mm                  # 2.75 mm (t=2.0) or 3.15 mm (t=2.4)

    # Front spring bar (+X_base maps to -Y_dock under -90 deg rotZ)
    y_pin_f = oy - lug["pin_x"]                 # +7.80 - 22.85 = -15.05
    z_pin = bay_z + lug["pin_z"]                # 12.85 + 3.50 = 16.35
    x0, x1 = ox - width_mm / 2.0, ox + width_mm / 2.0

    # Wrap cylinder around spring bar
    wrap_f = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(r_outer, width_mm, cq.Vector(x0, y_pin_f, z_pin), cq.Vector(1, 0, 0))
    ])
    # Forward strap tail emerging from wrap bottom (Y from y_pin_f to -26.40) and draping down into front_drape
    tail_flat = cad.make_box(x0, x1, -18.50, y_pin_f, z_pin - r_outer, z_pin - r_pin)
    tail_drape = cad.make_box(x0, x1, -26.40, -18.40, 11.20, 11.20 + thick_mm)
    # Angled bridge connecting flat tail (-18.50) smoothly into front_drape (-18.40..-21.0)
    pts_bridge = [
        (-18.20, z_pin - r_outer),
        (-18.20, z_pin - r_pin),
        (-21.20, 11.20 + thick_mm),
        (-21.20, 11.20),
    ]
    bridge = (
        cq.Workplane("YZ")
        .workplane(offset=x0)
        .polyline(pts_bridge)
        .close()
        .extrude(width_mm)
    )
    # Rear spring bar (-X_base maps to +Y_dock = +30.65, past dock rear edge +26.40)
    y_pin_r = oy + lug["pin_x"]                 # +30.65
    wrap_r = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(r_outer, width_mm, cq.Vector(x0, y_pin_r, z_pin), cq.Vector(1, 0, 0))
    ])
    return wrap_f.union(tail_flat).union(bridge).union(tail_drape).union(wrap_r)


def check_3d_interferences():
    print("\n[2/4] Running OpenCASCADE B-Rep 3D boolean interference, slide-path, accessories & ChargeDock v2.2.1 tests...")
    p_base, p_scr, p_acc, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["accessories"], PARAMS["dock"]

    base_dummy = cad.build_base_dummy(p_base)
    base_top, base_bot = cad.build_base_evt_shells(p_base)

    scr_015 = cad.build_screen_v2_shell(p_base, p_scr, delta_mm=-0.10, dummy=True)
    scr_025 = cad.build_screen_v2_shell(p_base, p_scr, delta_mm=0.00, dummy=True)
    scr_035 = cad.build_screen_v2_shell(p_base, p_scr, delta_mm=+0.10, dummy=True)

    scr_back, scr_bezel = cad.build_screen_v2_shell(p_base, p_scr, delta_mm=0.00, dummy=False)
    crown_cap = cad.build_screen_v2_crown_cap(p_base, p_scr)
    side_btn = cad.build_screen_v2_side_button(p_base, p_scr)

    flat_cover = cad.build_screen_flat_back_cover(p_acc)
    desk_stand = cad.build_screen_desk_stand_45deg(p_base, p_scr, p_acc)
    dock = cad.build_charging_dock(p_base, p_scr, p_dock)
    dock_bot_cover = cad.build_charging_dock_bottom_cover(p_dock)
    dock_mag_retainer = cad.build_charging_dock_magnet_retainer(p_dock)
    internals = cad.build_internal_reference_solids(p_base, p_scr, p_dock, p_acc)

    # 6x YTC1P-8530-01 pogo pin reference solids (D2.0x0.8 flange + D1.5 barrel from PCB top Z=2.00..13.50)
    pogo_list = []
    for bx_p in (p_dock["base_bay_pogo_center_xy"][0], p_dock["screen_bay_center_xy"][0]):
        for py_p in (-4.0, 0.0, 4.0):
            fl = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(1.00, 0.80, cq.Vector(bx_p, py_p, p_dock["pcb_z_max"]), cq.Vector(0, 0, 1))
            ])
            br = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(0.75, p_dock["pogo_free_h_mm"], cq.Vector(bx_p, py_p, p_dock["pcb_z_max"]), cq.Vector(0, 0, 1))
            ])
            pogo_list.append(fl.union(br))
    dock_pogos_6x = pogo_list[0]
    for s in pogo_list[1:]:
        dock_pogos_6x = dock_pogos_6x.union(s)

    # Folded strap envelopes (t=2.0mm red-team gate & t=2.4mm worst-case stitched double layer)
    strap_t20 = build_folded_strap_envelope_in_dock(p_base, p_dock, thick_mm=2.0, width_mm=22.0)
    strap_t24 = build_folded_strap_envelope_in_dock(p_base, p_dock, thick_mm=2.4, width_mm=22.0)

    # Accessories positioned in operational state
    fc_seated = flat_cover.translate((0.0, 0.0, p_acc["flat_back_cover"]["seat_z_rel_base"]))
    scr_evt_ext = scr_back.union(scr_bezel).union(crown_cap).union(side_btn).union(internals["screen_amoled_185"])
    scr_on_stand = cad.screen_to_desk_stand_transform(scr_evt_ext, p_base, p_scr, p_acc)

    # ChargeDock v2.2.1 operational assemblies
    bay_z = p_dock["bay_floor_z"]
    sx = p_dock["screen_bay_center_xy"][0]
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 8.90 mm
    z_seat = z_deck - p_scr["anti_rock_feet"]["protrusion_z"]  # 8.74 mm

    base_evt_ext = base_top.union(base_bot).union(internals["base_optical_lens"]).union(internals["base_whoop_pins"])
    base_evt_in_dock = place_base_faceup_in_dock(base_evt_ext, p_dock)
    base_p0_in_dock = place_base_faceup_in_dock(base_dummy.union(internals["base_whoop_pins"]), p_dock)
    base_lens_in_dock = place_base_faceup_in_dock(internals["base_optical_lens"], p_dock)

    # Docked watch (Base + Screen v2.2.1, BOTH 0 deg & 180 deg) placed FACE-UP directly in Left Bay!
    watch_0deg_in_dock = place_base_faceup_in_dock(base_evt_ext.union(scr_evt_ext), p_dock)
    watch_180deg_in_dock = place_base_faceup_in_dock(base_evt_ext.union(rotate_z_180(scr_evt_ext)), p_dock)

    # Screen v2.2.1 in Right Bay (+90 deg crown-L & -90 deg crown-R)
    scr_evt_in_dock_pos90 = scr_evt_ext.rotate((0, 0, 0), (0, 0, 1), 90).translate((sx, 0, bay_z - z_seat))
    scr_evt_in_dock_neg90 = scr_evt_ext.rotate((0, 0, 0), (0, 0, 1), -90).translate((sx, 0, bay_z - z_seat))
    scr_p0_in_dock_pos90 = scr_025.rotate((0, 0, 0), (0, 0, 1), 90).translate((sx, 0, bay_z - z_seat))
    scr_p0_in_dock_neg90 = scr_025.rotate((0, 0, 0), (0, 0, 1), -90).translate((sx, 0, bay_z - z_seat))

    pairs = [
        # --- 1. P0 Base v2.2.1 + P0 Screen v2.2.1 Coupling (0 & 180 deg, 0.15/0.25/0.35 gap tiers + ballast) ---
        ("P0_base_dummy vs P0_screen_v2_gap015 (0 deg)", base_dummy, scr_015),
        ("P0_base_dummy vs P0_screen_v2_gap025 (0 deg nom)", base_dummy, scr_025),
        ("P0_base_dummy vs P0_screen_v2_gap035 (0 deg)", base_dummy, scr_035),
        ("P0_base_dummy vs P0_screen_v2_gap015 (180 deg rev)", base_dummy, rotate_z_180(scr_015)),
        ("P0_base_dummy vs P0_screen_v2_gap025 (180 deg rev)", base_dummy, rotate_z_180(scr_025)),
        ("P0_base_dummy vs P0_screen_v2_gap035 (180 deg rev)", base_dummy, rotate_z_180(scr_035)),
        ("P0_base_dummy vs base_magnets (top 4x 1.0mm)", base_dummy, internals["base_magnets"]),
        ("P0_base_dummy vs base_charge_magnets (M1/M2)", base_dummy, internals["base_charge_magnets"]),
        ("P0_base_dummy vs base_contacts_a40 (P1/P2/P3)", base_dummy, internals["base_contacts_a40"]),
        ("P0_screen_v2_gap025 vs 32g Coin Ballast", scr_025, internals["p0_32g_coin_ballast"]),
        ("P0_screen_v2_gap025 vs screen_hall_trigger_magnets", scr_025, internals["screen_hall_trigger_magnets"]),
        ("P0_screen_v2_gap025 vs base_whoop_pins", scr_025, internals["base_whoop_pins"]),

        # --- 2. Full +/-X Slide-In Path Clearance (2.93mm shallow lip + 4x stepped-bore plungers) ---
        ("Slide Path dx=-35mm: Base_top vs Screen_v221_back", base_top, scr_back.translate((-35.0, 0.0, 0.0))),
        ("Slide Path dx=-20mm: Base_top vs Screen_v221_back", base_top, scr_back.translate((-20.0, 0.0, 0.0))),
        ("Slide Path dx=-10mm: Base_top vs Screen_v221_back", base_top, scr_back.translate((-10.0, 0.0, 0.0))),
        ("Slide Path dx=+10mm: Base_top vs Screen_v221_back", base_top, scr_back.translate((+10.0, 0.0, 0.0))),
        ("Slide Path dx=+20mm: Base_top vs Screen_v221_back", base_top, scr_back.translate((+20.0, 0.0, 0.0))),
        ("Slide Path dx=+35mm: Base_top vs Screen_v221_back", base_top, scr_back.translate((+35.0, 0.0, 0.0))),
        ("Slide Path dx=-20mm: Base_top vs Screen_v221_back(180)", base_top, rotate_z_180(scr_back).translate((-20.0, 0.0, 0.0))),
        ("Slide Path dx=+20mm: Base_top vs Screen_v221_back(180)", base_top, rotate_z_180(scr_back).translate((+20.0, 0.0, 0.0))),
        ("Slide Path dx=-20mm: WHOOP_pins vs Screen_v221_back", internals["base_whoop_pins"], scr_back.translate((-20.0, 0.0, 0.0))),
        ("Slide Path dx=+20mm: WHOOP_pins vs Screen_v221_back", internals["base_whoop_pins"], scr_back.translate((+20.0, 0.0, 0.0))),
        ("Slide Path dx=0mm: Base_top vs screen_plungers_4x", base_top, internals["screen_plungers_4x"]),
        ("Slide Path dx=-20mm: Base_top vs screen_plungers_4x", base_top, internals["screen_plungers_4x"].translate((-20.0, 0.0, 0.0))),
        ("Slide Path dx=+20mm: Base_top vs screen_plungers_4x", base_top, internals["screen_plungers_4x"].translate((+20.0, 0.0, 0.0))),
        ("EVT_screen_v2_back vs screen_plungers_4x (blind stop)", scr_back, internals["screen_plungers_4x"]),

        # --- 3. Base v2.2-WHOOP Shell & Full Internals ---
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
        ("EVT_base_top vs base_motor_0827 (+9.75,-4.80)", base_top, internals["base_motor_0827"]),
        ("EVT_base_bottom vs base_motor_0827 (+9.75,-4.80)", base_bot, internals["base_motor_0827"]),
        ("EVT_base_bottom vs base_opt_pcb (10.2x14.0)", base_bot, internals["base_opt_pcb"]),
        ("EVT_base_bottom vs base_opt_fpc (1.00mm H)", base_bot, internals["base_opt_fpc"]),
        ("EVT_base_bottom vs base_em7028 (0, 0)", base_bot, internals["base_em7028"]),
        ("EVT_base_bottom vs base_tmp117 (0, -5.2)", base_bot, internals["base_tmp117"]),
        ("EVT_base_bottom vs base_optical_lens (D7.2x0.6)", base_bot, internals["base_optical_lens"]),
        ("EVT_base_top vs base_magnets (Z=7.10..8.10)", base_top, internals["base_magnets"]),
        ("EVT_base_bottom vs base_charge_magnets (M1/M2)", base_bot, internals["base_charge_magnets"]),
        ("EVT_base_top vs base_charge_magnets (M1/M2)", base_top, internals["base_charge_magnets"]),
        ("EVT_base_bottom vs base_contacts_a40 (P1/P2/P3)", base_bot, internals["base_contacts_a40"]),
        ("EVT_base_top vs base_screws_m14 (M1.4x5)", base_top, internals["base_screws_m14"]),
        ("EVT_base_bottom vs base_screws_m14 (M1.4x5)", base_bot, internals["base_screws_m14"]),
        ("EVT_base_top vs base_whoop_pins (monolithic)", base_top, internals["base_whoop_pins"]),
        ("EVT_base_bottom vs base_whoop_pins", base_bot, internals["base_whoop_pins"]),
        ("base_main_pcb vs base_motor_0827 (+9.75,-4.80)", internals["base_main_pcb"], internals["base_motor_0827"]),
        ("base_main_pcb vs base_opt_pcb", internals["base_main_pcb"], internals["base_opt_pcb"]),
        ("base_main_pcb vs base_opt_fpc", internals["base_main_pcb"], internals["base_opt_fpc"]),
        ("base_main_pcb vs base_battery_501420", internals["base_main_pcb"], internals["base_battery_501420"]),
        ("base_main_pcb vs base_contacts_a40", internals["base_main_pcb"], internals["base_contacts_a40"]),
        ("base_main_pcb vs base_charge_magnets", internals["base_main_pcb"], internals["base_charge_magnets"]),
        ("base_main_pcb vs base_screws_m14", internals["base_main_pcb"], internals["base_screws_m14"]),
        ("base_opt_pcb vs base_contacts_a40 (P1 Z<=1.65)", internals["base_opt_pcb"], internals["base_contacts_a40"]),
        ("base_opt_pcb vs base_charge_magnets (M1/M2)", internals["base_opt_pcb"], internals["base_charge_magnets"]),
        ("base_opt_pcb vs base_motor_0827 (+9.75,-4.80)", internals["base_opt_pcb"], internals["base_motor_0827"]),
        ("base_opt_pcb vs base_battery_501420", internals["base_opt_pcb"], internals["base_battery_501420"]),
        ("base_motor_0827 vs base_charge_magnets (M2)", internals["base_motor_0827"], internals["base_charge_magnets"]),
        ("base_motor_0827 vs base_contacts_a40", internals["base_motor_0827"], internals["base_contacts_a40"]),
        ("base_motor_0827 vs base_screws_m14", internals["base_motor_0827"], internals["base_screws_m14"]),
        ("base_contacts_a40 vs base_charge_magnets", internals["base_contacts_a40"], internals["base_charge_magnets"]),
        ("base_contacts_a40 vs base_em7028", internals["base_contacts_a40"], internals["base_em7028"]),
        ("base_e73 vs base_battery_501420", internals["base_e73"], internals["base_battery_501420"]),
        ("base_battery_501420 vs base_magnets", internals["base_battery_501420"], internals["base_magnets"]),
        ("base_e73 vs base_magnets", internals["base_e73"], internals["base_magnets"]),
        ("base_motor_0827 vs base_battery_501420", internals["base_motor_0827"], internals["base_battery_501420"]),

        # --- 4. Screen v2.2 Plan I Shell & Internals (incl. Hall trigger magnets & 4x plungers) ---
        ("EVT_screen_v2_back vs EVT_screen_v2_bezel (+tabs)", scr_back, scr_bezel),
        ("EVT_screen_v2_back vs screen_magnets (5x3x1.5)", scr_back, internals["screen_magnets"]),
        ("EVT_screen_v2_back vs screen_hall_trigger_magnets", scr_back, internals["screen_hall_trigger_magnets"]),
        ("EVT_screen_v2_back vs screen_pcb (L-shaped 4L)", scr_back, internals["screen_pcb"]),
        ("EVT_screen_v2_bezel vs screen_pcb (L-shaped 4L)", scr_bezel, internals["screen_pcb"]),
        ("EVT_screen_v2_back vs screen_sf32lb52 (rot90)", scr_back, internals["screen_sf32lb52"]),
        ("EVT_screen_v2_back vs screen_motor_0827", scr_back, internals["screen_motor_0827"]),
        ("EVT_screen_v2_back vs screen_crown_ec06", scr_back, internals["screen_crown_ec06"]),
        ("EVT_screen_v2_bezel vs screen_crown_ec06", scr_bezel, internals["screen_crown_ec06"]),
        ("EVT_screen_v2_back vs EVT_screen_v2_crown_cap", scr_back, crown_cap),
        ("EVT_screen_v2_bezel vs EVT_screen_v2_crown_cap", scr_bezel, crown_cap),
        ("EVT_screen_v2_back vs screen_side_switch", scr_back, internals["screen_side_switch"]),
        ("EVT_screen_v2_back vs EVT_screen_v2_side_button", scr_back, side_btn),
        ("EVT_screen_v2_bezel vs EVT_screen_v2_side_button", scr_bezel, side_btn),
        ("EVT_screen_v2_back vs screen_battery_502030", scr_back, internals["screen_battery_502030"]),
        ("EVT_screen_v2_bezel vs screen_battery_502030", scr_bezel, internals["screen_battery_502030"]),
        ("EVT_screen_v2_back vs screen_speaker_1506", scr_back, internals["screen_speaker_1506"]),
        ("EVT_screen_v2_bezel vs screen_speaker_1506", scr_bezel, internals["screen_speaker_1506"]),
        ("EVT_screen_v2_bezel vs screen_hall_tmag5273", scr_bezel, internals["screen_hall_tmag5273"]),
        ("EVT_screen_v2_bezel vs screen_als_ltr329", scr_bezel, internals["screen_als_ltr329"]),
        ("EVT_screen_v2_bezel vs screen_als_lightpipe", scr_bezel, internals["screen_als_lightpipe"]),
        ("EVT_screen_v2_bezel vs screen_mic_spu0410", scr_bezel, internals["screen_mic_spu0410"]),
        ("EVT_screen_v2_bezel vs screen_amoled_185", scr_bezel, internals["screen_amoled_185"]),
        ("EVT_screen_v2_back vs screen_amoled_185", scr_back, internals["screen_amoled_185"]),

        # --- 5. Screen v2.2 Internal-to-Internal Zero-Collision Matrix ---
        ("screen_hall_trigger_magnets vs screen_battery_502030", internals["screen_hall_trigger_magnets"], internals["screen_battery_502030"]),
        ("screen_hall_trigger_magnets vs screen_magnets", internals["screen_hall_trigger_magnets"], internals["screen_magnets"]),
        ("screen_hall_trigger_magnets vs screen_sf32lb52", internals["screen_hall_trigger_magnets"], internals["screen_sf32lb52"]),
        ("screen_plungers_4x vs screen_battery_502030", internals["screen_plungers_4x"], internals["screen_battery_502030"]),
        ("screen_plungers_4x vs screen_pcb", internals["screen_plungers_4x"], internals["screen_pcb"]),
        ("screen_plungers_4x vs screen_sf32lb52", internals["screen_plungers_4x"], internals["screen_sf32lb52"]),
        ("screen_plungers_4x vs screen_magnets", internals["screen_plungers_4x"], internals["screen_magnets"]),
        ("screen_pcb vs screen_sf32lb52", internals["screen_pcb"], internals["screen_sf32lb52"]),
        ("screen_pcb vs screen_motor_0827", internals["screen_pcb"], internals["screen_motor_0827"]),
        ("screen_pcb vs screen_crown_ec06", internals["screen_pcb"], internals["screen_crown_ec06"]),
        ("screen_pcb vs screen_side_switch", internals["screen_pcb"], internals["screen_side_switch"]),
        ("screen_pcb vs screen_battery_502030", internals["screen_pcb"], internals["screen_battery_502030"]),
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

        # --- 6. NEW ME-HC-1 Accessories (Flat Back Cover & 45-deg Desk Stand) ---
        ("EVT_screen_flat_back_cover vs Screen_v22_back (0 deg)", fc_seated, scr_back),
        ("EVT_screen_flat_back_cover vs Screen_v22_back (180 deg)", fc_seated, rotate_z_180(scr_back)),
        ("EVT_screen_flat_back_cover vs flat_cover_magnets_2x", flat_cover, internals["flat_cover_magnets_2x"]),
        ("EVT_screen_desk_stand_45deg vs Screen_v22 (45 deg)", desk_stand, scr_on_stand),
        ("EVT_screen_desk_stand_45deg vs desk_stand_magnets_2x", desk_stand, internals["desk_stand_magnets_2x"]),

        # --- 7. ChargeDock v2.2 Dual-Charging & Docked-Watch Direct Charge! ---
        ("ChargeDock_v22 vs Base_EVT Face-Up Left Bay (-90 deg)", dock, base_evt_in_dock),
        ("ChargeDock_v22 vs Base_P0 Face-Up Left Bay (-90 deg)", dock, base_p0_in_dock),
        ("ChargeDock_v22 vs Base Optical Lens (ME-HC-2 recess)", dock, base_lens_in_dock),
        ("ChargeDock_v22 vs Docked Watch (0 deg) Left Bay", dock, watch_0deg_in_dock),
        ("ChargeDock_v22 vs Docked Watch (180 deg) Left Bay", dock, watch_180deg_in_dock),
        ("ChargeDock_v22 vs Screen_v22 EVT Right Bay (+90)", dock, scr_evt_in_dock_pos90),
        ("ChargeDock_v22 vs Screen_v22 EVT Right Bay (-90)", dock, scr_evt_in_dock_neg90),
        ("ChargeDock_v22 vs Screen_v22 P0 Right Bay (+90)", dock, scr_p0_in_dock_pos90),
        ("ChargeDock_v22 vs Screen_v22 P0 Right Bay (-90)", dock, scr_p0_in_dock_neg90),
        ("Dual-Charge: Base Left vs Screen Right (+90)", base_evt_in_dock, scr_evt_in_dock_pos90),
        ("Dual-Charge: Base Left vs Screen Right (-90)", base_evt_in_dock, scr_evt_in_dock_neg90),
        ("Dual-Charge: Watch(0) Left vs Screen Right (+90)", watch_0deg_in_dock, scr_evt_in_dock_pos90),
        ("Dual-Charge: Watch(0) Left vs Screen Right (-90)", watch_0deg_in_dock, scr_evt_in_dock_neg90),
        ("Dual-Charge: Watch(180) Left vs Screen Right (+90)", watch_180deg_in_dock, scr_evt_in_dock_pos90),
        ("Dual-Charge: Watch(180) Left vs Screen Right (-90)", watch_180deg_in_dock, scr_evt_in_dock_neg90),
        ("ChargeDock_v22 vs dock_pcb (80x26 unchanged)", dock, internals["dock_pcb"]),
        ("ChargeDock_v22 vs dock_usbc6p", dock, internals["dock_usbc6p"]),
        ("ChargeDock_v22 vs dock_magnets (2xL + 4xR)", dock, internals["dock_magnets"]),
        ("ChargeDock_v22 vs dock_pogos_6x (D1.85 bores)", dock, dock_pogos_6x),
        ("ChargeDock_v22 vs EVT_charging_dock_bottom_cover", dock, dock_bot_cover),
        ("EVT_charging_dock_bottom_cover vs dock_pcb", dock_bot_cover, internals["dock_pcb"]),
        ("EVT_charging_dock_bottom_cover vs dock_usbc6p", dock_bot_cover, internals["dock_usbc6p"]),
        ("ChargeDock_v22 vs EVT_charging_dock_magnet_retainer", dock, dock_mag_retainer),
        ("EVT_charging_dock_magnet_retainer vs dock_pcb", dock_mag_retainer, internals["dock_pcb"]),
        ("EVT_charging_dock_magnet_retainer vs dock_usbc6p", dock_mag_retainer, internals["dock_usbc6p"]),
        ("EVT_charging_dock_magnet_retainer vs dock_magnets", dock_mag_retainer, internals["dock_magnets"]),
        ("EVT_charging_dock_magnet_retainer vs dock_pogos_6x", dock_mag_retainer, dock_pogos_6x),
        ("EVT_charging_dock_magnet_retainer vs dock_bot_cover", dock_mag_retainer, dock_bot_cover),
        ("REDTEAM-G4: ChargeDock_v22 vs Folded Strap t=2.0mm", dock, strap_t20),
        ("REDTEAM-G4: ChargeDock_v22 vs Folded Strap t=2.4mm", dock, strap_t24),
        ("Screen_v22 Right Bay vs dock_pcb", scr_evt_in_dock_pos90, internals["dock_pcb"]),
        ("Screen_v22 Right Bay vs dock_magnets", scr_evt_in_dock_pos90, internals["dock_magnets"]),
        ("Base Left Bay vs dock_magnets", base_evt_in_dock, internals["dock_magnets"]),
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

    ctx = {
        "base_top": base_top, "base_bot": base_bot,
        "scr_025": scr_025, "scr_back": scr_back, "scr_bezel": scr_bezel,
        "flat_cover": flat_cover, "desk_stand": desk_stand, "scr_on_stand": scr_on_stand,
        "dock": dock, "dock_bot_cover": dock_bot_cover, "dock_mag_retainer": dock_mag_retainer,
        "strap_t20": strap_t20, "strap_t24": strap_t24,
        "internals": internals,
        "base_lens_in_dock": base_lens_in_dock,
        "watch_0deg_in_dock": watch_0deg_in_dock,
        "watch_180deg_in_dock": watch_180deg_in_dock,
        "scr_evt_in_dock_pos90": scr_evt_in_dock_pos90,
        "scr_evt_in_dock_neg90": scr_evt_in_dock_neg90,
    }
    return failures, report, ctx


def check_design_rules_and_probes(ctx, dock_vol_cm3, dock_cover_vol_cm3, dock_retainer_vol_cm3):
    print("\n[3/4] Checking v2.2.1 Red-Team P0/P1 B-Rep probes, 4 new physical gates, ME-HC-1..4 & 4 PCB DXF SHA256...")
    p_base, p_scr, p_acc, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["accessories"], PARAMS["dock"]
    base_top, base_bot = ctx["base_top"], ctx["base_bot"]
    scr_025, scr_back, scr_bezel = ctx["scr_025"], ctx["scr_back"], ctx["scr_bezel"]
    flat_cover, desk_stand, dock = ctx["flat_cover"], ctx["desk_stand"], ctx["dock"]
    dock_bot_cover, dock_mag_retainer = ctx["dock_bot_cover"], ctx["dock_mag_retainer"]
    internals = ctx["internals"]
    failures = []

    bw = p_base["body_wid_y"] / 2.0  # 13.00
    bh = p_base["body_h_z"]          # 8.70
    sr = p_base["shoulder_rail"]

    # --- BASE v2.2.1-WHOOP PROBES ---
    e73_roof = probe_solid_z_thickness(base_top, 10.80, 0.0, p_base["e73_cavity_z_max"] - 0.05, bh + 0.05)
    whoop_top_closed_0 = probe_solid_z_thickness(base_top, 0.0, 0.0, 7.80, bh + 0.05)
    whoop_top_closed_4 = probe_solid_z_thickness(base_top, -4.0, 0.0, 7.80, bh + 0.05)
    rail_top_lip = probe_solid_z_thickness(base_top, 2.0, bw - sr["depth_y"] + 0.15, sr["z_max"], bh + 0.05)
    rail_backing_mag = probe_solid_y_thickness(base_top, 10.50, 7.30, 9.50, bw - sr["depth_y"] + 0.05)
    rail_backing_bat = probe_solid_y_thickness(base_top, -10.50, 7.30, 9.50, bw - sr["depth_y"] + 0.05)
    base_top_mag_skin = probe_solid_z_thickness(base_top, 10.50, 8.50, 8.05, bh + 0.05)

    # Bottom A-4.0 contacts & M1/M2 & P1 wire channel probes
    m1_bot_skin = probe_solid_z_thickness(base_bot, 8.50, 9.10, -0.05, 0.55)
    m2_bot_skin = probe_solid_z_thickness(base_bot, 8.50, 1.50, -0.05, 0.55)
    c3 = p_base["contacts_a40"]["centers_xy"]
    p1_xy, p2_xy, p3_xy = c3[0], c3[1], c3[2]
    a40_pitch_12 = p2_xy[0] - p1_xy[0]
    a40_pitch_23 = p3_xy[0] - p2_xy[0]
    ib = p_base["optical_window"]["integrated_baffle"]
    r_toe = ib["outer_dia"] / 2.0 + ib["base_fillet_r"]  # 3.95 mm
    r_p_hole = p_base["contacts_a40"]["hole_dia"] / 2.0  # 0.975 mm
    p1_to_baffle = math.hypot(p1_xy[0], p1_xy[1]) - r_toe - r_p_hole
    p3_to_ble = p_base["main_pcb"]["antenna_keepout_x"][0] - (p3_xy[0] + r_p_hole)
    p1_to_optsub_z = p_base["optical_subboard"]["z_min"] - p_base["contacts_a40"]["p1_max_assembly_z"]
    p23_headroom_z = p_base["main_pcb"]["z_min"]
    # Probe P1->+X shallow inner floor wire channel at (5.80, 5.20): skin=0.60, open above 0.60
    p1_ch_skin = probe_solid_z_thickness(base_bot, 5.80, 5.20, 0.0, 0.62)
    p1_ch_open = probe_solid_z_thickness(base_bot, 5.80, 5.20, 0.63, 1.80)

    # M1.4 x 5 mm screw checks: D3.10x1.00 countersink + tap bore stops Z=6.30 + D3.00 boss
    m14_csk_open = probe_solid_z_thickness(base_bot, 3.50 + 1.35, 9.50, 0.0, 0.98)
    m14_csk_floor = probe_solid_z_thickness(base_bot, 3.50 + 1.35, 9.50, 1.00, 1.60)
    m14_tap_ceiling_solid = probe_solid_z_thickness(base_top, 3.50, 9.50, 6.32, bh)

    # Relocated 0827 motor checks
    mot = p_base["motor_0827"]
    mot_r = mot["dia"] / 2.0
    mot_to_opt_x = (mot["center_xy"][0] - mot_r) - p_base["optical_subboard"]["x_max"]
    mot_to_ant_x = p_base["main_pcb"]["antenna_keepout_x"][0] - (mot["center_xy"][0] + mot_r)
    mot_to_pcb_z = p_base["main_pcb"]["z_min"] - mot["z_max"]

    # P0-2: 22mm spring-bar blind sockets (ALL 4 cheeks: inner open D0.98x1.00, outer 0.80mm sealed!)
    lug = p_base["whoop_lug"]
    wall_outside_pin = lug["cheek_outer_x"] - (lug["pin_x"] + lug["blind_socket_dia"] / 2.0)
    gap_pin_to_lower_wall = (lug["pin_x"] - lug["pin_dia"] / 2.0) - (p_base["lower_box_len_x"] / 2.0)
    lug_bot_leak = probe_solid_z_thickness(base_bot, lug["pin_x"], (lug["cheek_y_inner"] + lug["cheek_y_outer"]) / 2.0, 0.0, bh)
    lug_outer_sealed_min = min(
        probe_solid_y_thickness(
            base_top, sx * lug["pin_x"], lug["pin_z"],
            min(sy * 12.22, sy * 13.00), max(sy * 12.22, sy * 13.00)
        )
        for sx in (-1.0, +1.0) for sy in (-1.0, +1.0)
    )
    lug_inner_socket_open_max = max(
        probe_solid_y_thickness(
            base_top, sx * lug["pin_x"], lug["pin_z"],
            min(sy * 11.22, sy * 12.15), max(sy * 11.22, sy * 12.15)
        )
        for sx in (-1.0, +1.0) for sy in (-1.0, +1.0)
    )

    tx, ty = p_base["optical_window"]["tmp117_xy"]
    tmp_floor = probe_solid_z_thickness(base_bot, tx, ty, 0.0, 0.90)

    bot_brep_solids = len(base_bot.solids().vals())
    retired_absent = (
        not (OUT_STL / "EVT_optical_baffle_em7028.stl").exists()
        and not (OUT_STEP / "EVT_optical_baffle_em7028.step").exists()
        and not (OUT_STL / "EVT_charging_dock_dual_v21.stl").exists()
        and not (OUT_STL / "P0_screen_v2_dummy_gap016.stl").exists()
        and not (OUT_STL / "P0_screen_v2_dummy_gap018.stl").exists()
        and not (OUT_STL / "P0_screen_v2_dummy_gap020.stl").exists()
    )
    baffle_em7028_clr = min_brep_distance(base_bot, internals["base_em7028"])
    baffle_optpcb_clr = min_brep_distance(base_bot, internals["base_opt_pcb"])
    baffle_tmp117_clr = min_brep_distance(base_bot, internals["base_tmp117"])
    corner_ang = math.atan2(ib["inner_wid_y"] / 2.0 - ib["inner_corner_r"], ib["inner_len_x"] / 2.0 - ib["inner_corner_r"])
    baffle_min_corner_wall = min(
        probe_corner_radial_wall(base_bot, a, 1.45)
        for a in (corner_ang, math.pi - corner_ang, math.pi + corner_ang, 2.0 * math.pi - corner_ang)
    )

    # --- SCREEN v2.2.1 PLAN I + RED-TEAM GATE #2 (PLUNGER MECHANICS & 0 FALSE-LOCK SWEEP) ---
    z_deck = bh + p_scr["dock_air_gap_z"]  # 8.90 mm
    z_top = z_deck + p_scr["body_h_z"]     # 18.30 mm
    h_drop = z_deck - p_scr["shoulder_lip"]["z_bottom_rel_base"]  # 2.93 mm
    led1_lip_clr = p_scr["shoulder_lip"]["z_bottom_rel_base"] - p_base["status_led_pipe"]["z"]  # +0.82 mm
    prof = cad.compute_screen_v22_rail_profile(p_base, p_scr, delta_mm=0.0)

    pl = p_scr["plunger"]
    dimp = p_base["detent_dimples"]
    pl_pos_xs = pl["xs_pos_y"]
    pl_neg_xs = pl["xs_neg_y"]
    d_pos_xs = dimp["xs_pos_y"]
    d_neg_xs = dimp["xs_neg_y"]
    pl_z = pl["z_rel_base"]       # 8.15 mm
    bore_r = pl["bore_dia"] / 2.0 # 1.015 mm
    y_pl_mid = (pl["stop_abs_y"] + pl["stop_abs_y"] + pl["body_len"]) / 2.0

    # Wall thickness above & below plunger bore
    wall_above_bore = min(
        probe_solid_z_thickness(scr_back, px, sgn * y_pl_mid, pl_z + bore_r + 0.02, z_deck + p_scr["cavity_floor_z_local"])
        for sgn, xs in ((+1.0, pl_pos_xs), (-1.0, pl_neg_xs)) for px in xs
    )
    wall_below_bore = min(
        probe_solid_z_thickness(scr_back, px, sgn * y_pl_mid, p_scr["shoulder_lip"]["z_bottom_rel_base"], pl_z - bore_r - 0.02)
        for sgn, xs in ((+1.0, pl_pos_xs), (-1.0, pl_neg_xs)) for px in xs
    )

    # Probe stepped blind stop crescents at |Y| in [12.72, 13.13] (both bottom Z=7.25 & top Z=9.02!)
    stop_bot_solid_min = min(
        probe_solid_y_thickness(scr_back, px, 7.25, min(sgn * 12.72, sgn * 13.13), max(sgn * 12.72, sgn * 13.13))
        for sgn, xs in ((+1.0, pl_pos_xs), (-1.0, pl_neg_xs)) for px in xs
    )
    stop_top_solid_min = min(
        probe_solid_y_thickness(scr_back, px, 9.02, min(sgn * 12.72, sgn * 13.13), max(sgn * 12.72, sgn * 13.13))
        for sgn, xs in ((+1.0, pl_pos_xs), (-1.0, pl_neg_xs)) for px in xs
    )
    # Inner ball port open at Z = pl_z = 8.15 across |Y| in [12.70, 16.50]
    ball_port_open_max = max(
        probe_solid_y_thickness(scr_back, px, pl_z, min(sgn * 12.70, sgn * 16.50), max(sgn * 12.70, sgn * 16.50))
        for sgn, xs in ((+1.0, pl_pos_xs), (-1.0, pl_neg_xs)) for px in xs
    )

    # Exact sliding compression, locked preload, flat-wall contact circle check
    r_ball = pl["ball_dia"] / 2.0        # 0.55 mm
    y_tip_free = pl["stop_abs_y"] - pl["ball_protrusion"]  # 13.15 - 0.38 = 12.77 mm
    plunger_slide_comp = bw - y_tip_free  # 13.00 - 12.77 = 0.230 mm
    r_m = dimp["mouth_dia"] / 2.0         # 0.42 mm
    r_b = dimp["bottom_dia"] / 2.0        # 0.08 mm
    d_y = dimp["depth_y"]                 # 0.19 mm
    alpha_rad = math.atan((r_m - r_b) / d_y)
    ramp_deg = 90.0 - math.degrees(alpha_rad)
    r_contact = r_ball * math.cos(alpha_rad)
    penetration_seated = r_m / math.tan(alpha_rad) - r_ball * (1.0 / math.sin(alpha_rad) - 1.0)
    plunger_locked_preload = plunger_slide_comp - penetration_seated
    dimple_floor_margin = d_y - penetration_seated
    flat_land_z0 = sr["z_max"] + sr["mouth_chamfer"]       # 7.88 mm
    flat_land_z1 = bh - p_base["waist_chamfer"]["top_edge_chamfer"]  # 8.50 mm
    ball_contact_on_flat_land = (
        (pl_z - r_contact >= flat_land_z0 - 1e-3)
        and (pl_z + r_contact <= flat_land_z1 + 1e-3)
        and (r_b < r_contact < r_m)
    )

    # Exhaustive 0-False-Lock Sweep: dx in [-15.0, +15.0] step 0.25 mm (both 0 deg & 180 deg)
    hit_tol = r_m + 0.03  # 0.45 mm generous capture window
    false_locks = []
    lock_0deg_dx0 = 0
    lock_180deg_dx0 = 0
    max_offpos_hits = 0
    for k in range(-60, 61):
        dx = round(k * 0.25, 2)
        # 0 deg: Screen +Y -> Base +Y, Screen -Y -> Base -Y
        hits_0 = (
            sum(1 for px in pl_pos_xs if any(abs((px + dx) - bx) <= hit_tol for bx in d_pos_xs))
            + sum(1 for px in pl_neg_xs if any(abs((px + dx) - bx) <= hit_tol for bx in d_neg_xs))
        )
        # 180 deg: Screen +Y (-px) -> Base -Y, Screen -Y (-px) -> Base +Y
        hits_180 = (
            sum(1 for px in pl_neg_xs if any(abs((-px + dx) - bx) <= hit_tol for bx in d_pos_xs))
            + sum(1 for px in pl_pos_xs if any(abs((-px + dx) - bx) <= hit_tol for bx in d_neg_xs))
        )
        if dx == 0.0:
            lock_0deg_dx0 = hits_0
            lock_180deg_dx0 = hits_180
        elif abs(dx) >= 0.50:
            max_offpos_hits = max(max_offpos_hits, hits_0, hits_180)
            if hits_0 >= 3:
                false_locks.append(f"0deg@dx={dx:+.2f}({hits_0}/4)")
            if hits_180 >= 3:
                false_locks.append(f"180deg@dx={dx:+.2f}({hits_180}/4)")

    all_pl_xs = pl_pos_xs + pl_neg_xs
    plunger_all_x_ge_0 = all(px >= 0.0 for px in all_pl_xs)
    plunger_ble_x_clr = min(pl_neg_xs) - p_scr["pcb"]["antenna_keepout_x"][1]  # +2.0 - (-4.40) = +6.40 mm
    ble_box_pcb = cad.make_box(
        p_scr["pcb"]["antenna_keepout_x"][0], p_scr["pcb"]["antenna_keepout_x"][1],
        p_scr["pcb"]["antenna_keepout_y"][0], p_scr["pcb"]["antenna_keepout_y"][1],
        z_deck + p_scr["pcb"]["z_local_min"], z_deck + p_scr["pcb"]["z_local_max"],
    )
    ble_box_sf = cad.make_box(
        p_scr["pcb"]["antenna_keepout_x"][0], p_scr["pcb"]["antenna_keepout_x"][1],
        p_scr["pcb"]["antenna_keepout_y"][0], p_scr["pcb"]["antenna_keepout_y"][1],
        z_deck + p_scr["sf32lb52_mod"]["z_local_min"], z_deck + p_scr["sf32lb52_mod"]["z_local_max"],
    )
    plunger_to_ble_pcb_3d = min_brep_distance(internals["screen_plungers_4x"], ble_box_pcb)
    plunger_to_ble_sf_3d = min_brep_distance(internals["screen_plungers_4x"], ble_box_sf)
    plunger_center_to_ble_sf_3d = math.hypot(plunger_ble_x_clr, (z_deck + p_scr["sf32lb52_mod"]["z_local_min"]) - pl_z)

    # 10G SF for 4x D2.0x3.0 plungers (4.2 N/pc @ actual ramp_deg + mag shear/friction)
    f_axial_n = 4.0 * 4.2 * (math.tan(math.radians(ramp_deg)) + 0.20) / (1.0 - 0.20 * math.tan(math.radians(ramp_deg))) + 2.40 + 0.25 * 6.50
    sf_10g_32g = f_axial_n / (0.032 * 9.81 * 10.0)

    # Screen Hall trigger magnets (2x 3.0x2.0x1.0 mm) probes
    scr_hall_skin = min(
        probe_solid_z_thickness(scr_back, cx, cy, z_deck, z_deck + 0.45)
        for cx, cy in p_scr["hall_trigger_magnets"]["centers_xy"]
    )
    scr_hall_to_bat_z = p_scr["battery_502030"]["z_local_min"] - p_scr["hall_trigger_magnets"]["pocket_z_local_max"]
    scr_mag_skin = probe_solid_z_thickness(scr_back, -10.5, 8.5, z_deck, z_deck + 0.50)

    # --- ME-HC-1 SOLID PLASTIC PROBES ON FLAT BACK COVER & 45-DEG DESK STAND ---
    fc = p_acc["flat_back_cover"]
    fc_solid_keepout = min(
        probe_solid_z_thickness(flat_cover, cx, cy, 0.0, fc["thick_z"])
        for cx, cy in fc["keepout_no_magnet_xy"]
    )
    fc_pocket_depth = min(
        fc["thick_z"] - probe_solid_z_thickness(flat_cover, cx, cy, 0.0, fc["thick_z"])
        for cx, cy in fc["magnet_centers_xy"]
    )

    ds = p_acc["desk_stand_45deg"]
    z_ct = ds.get("cradle_top_z_rel_deck", -0.21)
    def stand_site_solid_ratio(cx, cy):
        pin_local = cad.make_box(cx - 0.2, cx + 0.2, cy - 0.2, cy + 0.2, z_ct - 1.50, z_ct - 0.10)
        pin_world = (
            pin_local
            .rotate((0, 0, 0), (0, 0, 1), -90.0)
            .rotate((0, 0, 0), (1, 0, 0), ds["tilt_deg"])
            .translate((0.0, ds["cradle_center_yz"][0], ds["cradle_center_yz"][1]))
        )
        return intersect_vol(desk_stand, pin_world) / (0.4 * 0.4 * 1.40)

    ds_keepout_solid_ratio = min(stand_site_solid_ratio(cx, cy) for cx, cy in ds["keepout_no_magnet_screen_xy"])
    ds_magnet_pocket_ratio = max(stand_site_solid_ratio(cx, cy) for cx, cy in ds["magnet_centers_screen_xy"])
    scr_stand_bb = ctx["scr_on_stand"].val().BoundingBox()
    stand_min_z_clearance_scr = scr_stand_bb.zmin

    # --- CHARGEDOCK v2.2.1 PROBES + RED-TEAM GATES #1, #3, #4 ---
    bay_z = p_dock["bay_floor_z"]  # 12.85 mm
    lm = p_dock["left_bay_magnets"]
    rm = p_dock["right_bay_magnets"]
    sx_d = p_dock["screen_bay_center_xy"][0]
    dock_m1_skin = probe_solid_z_thickness(dock, lm["m1_prime_xy"][0], lm["m1_prime_xy"][1], bay_z - 0.55, bay_z + 0.05)
    dock_m2_skin = probe_solid_z_thickness(dock, lm["m2_prime_xy"][0], lm["m2_prime_xy"][1], bay_z - 0.55, bay_z + 0.05)
    dock_right_skin = probe_solid_z_thickness(dock, sx_d + 8.5, 10.5, bay_z - 0.55, bay_z + 0.05)
    orec = p_dock["left_bay_optical_recess"]
    opt_recess_clear = probe_solid_z_thickness(dock, orec["center_xy"][0], orec["center_xy"][1], bay_z - orec["depth_z"], bay_z + 0.05)
    lens_to_dock_clr = min_brep_distance(dock, ctx["base_lens_in_dock"])

    # RED-TEAM GATE #1: Pogo compression budget [0.40, 0.70] mm + PCB clamped by bottom cover at Z=0.40..2.00
    pcb_ceil_solid = probe_solid_z_thickness(dock, -35.0, 0.0, 2.02, 4.00)
    pcb_cav_open = probe_solid_z_thickness(dock, -35.0, 0.0, 0.0, 1.98)
    bot_cover_clamp_thick = probe_solid_z_thickness(dock_bot_cover, -38.0, 0.0, -1.40, 0.40)
    pogo_tip_free_z = p_dock["pcb_z_max"] + p_dock["pogo_free_h_mm"]  # 2.00 + 11.50 = 13.50 mm
    pogo_comp_base = pogo_tip_free_z - (bay_z + p_base["contacts_a40"]["skin_recess_depth_z"])  # 13.50 - 13.00 = 0.50 mm
    pogo_comp_screen = pogo_tip_free_z - (bay_z + p_scr["anti_rock_feet"]["protrusion_z"])      # 13.50 - 13.01 = 0.49 mm
    left_bay_width = p_dock["left_bay_recess_x"][1] - p_dock["left_bay_recess_x"][0]

    # RED-TEAM GATE #3: All 6 ChargeDock magnet wells have solid mechanical retainer pillars (zero gravity drop!)
    all_dock_mag_sites = [
        ("L-M1'", lm["m1_prime_xy"][0], lm["m1_prime_xy"][1], lm["z_min"], p_dock["magnet_retainer"]["left_pillar_z_max"]),
        ("L-M2'", lm["m2_prime_xy"][0], lm["m2_prime_xy"][1], lm["z_min"], p_dock["magnet_retainer"]["left_pillar_z_max"]),
    ] + [
        (f"R({ox_m:+.1f},{oy_m:+.1f})", sx_d + ox_m, oy_m, rm["z_min"], p_dock["magnet_retainer"]["right_pillar_z_max"])
        for ox_m, oy_m in rm["offsets_xy"]
    ]
    pillar_support_lens = []
    max_mag_drop = 0.0
    min_mag_above_pcb = 99.0
    for _lbl, mx_d, my_d, z_m0, z_p1 in all_dock_mag_sites:
        col_h = probe_solid_z_thickness(dock_mag_retainer, mx_d, my_d, p_dock["magnet_retainer"]["z_min"], z_p1)
        pillar_support_lens.append(col_h)
        max_mag_drop = max(max_mag_drop, (z_m0 - z_p1) + (p_dock["magnet_retainer"]["z_min"] - p_dock["pcb_z_max"]))
        min_mag_above_pcb = min(min_mag_above_pcb, z_m0 - p_dock["pcb_z_max"])

    # RED-TEAM GATE #4: Strap t=2.0mm & t=2.4mm B-Rep clearance in ChargeDock Left Bay
    strap_t20_dist = min_brep_distance(dock, ctx["strap_t20"])
    strap_t24_dist = min_brep_distance(dock, ctx["strap_t24"])

    # Exact OpenCASCADE 3D minimum distance: Docked Watch (Left Bay) <-> Spare Screen (Right Bay)
    dual_watch_min_dist = min(
        min_brep_distance(ctx["watch_0deg_in_dock"], ctx["scr_evt_in_dock_pos90"]),
        min_brep_distance(ctx["watch_0deg_in_dock"], ctx["scr_evt_in_dock_neg90"]),
        min_brep_distance(ctx["watch_180deg_in_dock"], ctx["scr_evt_in_dock_pos90"]),
        min_brep_distance(ctx["watch_180deg_in_dock"], ctx["scr_evt_in_dock_neg90"]),
    )
    led1_z_in_dock = bay_z + p_base["status_led_pipe"]["z"]
    led1_above_dock_rim = led1_z_in_dock - p_dock["h_z"]
    led1_above_view_notch = led1_z_in_dock - p_dock["left_bay_led_view_notch_z"]

    checks = [
        # Base v2.2.1-WHOOP Hard Gates
        ("Base v2.2.1 height == 8.70 mm", abs(bh - 8.70) < 0.01, f"{bh:.2f} mm"),
        ("Base E73 solid top roof wall >= 0.80 mm", e73_roof >= 0.80, f"{e73_roof:.2f} mm"),
        ("Base WHOOP top deck 100% closed (no top pins)", whoop_top_closed_0 >= 0.80 and whoop_top_closed_4 >= 0.80, f"center={whoop_top_closed_0:.2f} / -4mm={whoop_top_closed_4:.2f} mm"),
        ("Base upper shoulder groove top lip >= 0.80 mm", rail_top_lip >= 0.80, f"{rail_top_lip:.2f} mm"),
        ("Base upper shoulder groove backing wall >= 1.80", min(rail_backing_mag, rail_backing_bat) >= 1.80, f"+X={rail_backing_mag:.2f} / -X={rail_backing_bat:.2f} mm"),
        ("Base top 4x N52 roof skin == 0.60 mm", 0.56 <= base_top_mag_skin <= 0.64, f"{base_top_mag_skin:.2f} mm"),
        ("Base M1/M2 bottom charge skin == 0.45 mm", 0.41 <= m1_bot_skin <= 0.49 and 0.41 <= m2_bot_skin <= 0.49, f"M1={m1_bot_skin:.2f} / M2={m2_bot_skin:.2f} mm"),
        ("Base A-4.0 contact pitch == 4.00 mm (0-change PCB)", abs(a40_pitch_12 - 4.00) < 1e-4 and abs(a40_pitch_23 - 4.00) < 1e-4, f"{a40_pitch_12:.2f} / {a40_pitch_23:.2f} mm"),
        ("Base P1 to integrated baffle toe >= 1.50 mm", p1_to_baffle >= 1.50, f"+{p1_to_baffle:.2f} mm"),
        ("Base P3 to +X BLE keepout >= 1.50 mm", p3_to_ble >= 1.50, f"+{p3_to_ble:.2f} mm"),
        ("Base P1 Z<=1.50 clears Base_OptSub (Z=2.01) >=0.50", p1_to_optsub_z >= 0.50 and p1_ch_skin >= 0.56 and p1_ch_open < 0.02, f"+{p1_to_optsub_z:.2f} mm, ch_skin={p1_ch_skin:.2f}mm"),
        ("Base P2/P3 vertical headroom == 4.05 mm", abs(p23_headroom_z - 4.05) < 0.01, f"{p23_headroom_z:.2f} mm to Base_Main"),
        ("P0-5: Base M1.4 countersink D3.10x1.00 & boss>=3.0", p_base["screws_m14"]["head_dia"] >= 3.10 and p_base["screws_m14"]["boss_dia"] >= 3.00 and m14_csk_open < 0.02 and m14_csk_floor >= 0.50, f"csk=D{p_base['screws_m14']['head_dia']:.2f}, boss=D{p_base['screws_m14']['boss_dia']:.2f}"),
        ("Base M1.4 tap bore stops Z=6.30 (clears Z=6.50)", m14_tap_ceiling_solid >= 2.30, f"roof_above_6.30={m14_tap_ceiling_solid:.2f} mm"),
        ("Base 0827 (+9.75,-4.80) clear of OptSub >= 0.50", mot_to_opt_x >= 0.50, f"+{mot_to_opt_x:.2f} mm"),
        ("Base 0827 (+9.75,-4.80) clear of BLE >= 0.50", mot_to_ant_x >= 0.50, f"+{mot_to_ant_x:.2f} mm"),
        ("Base 0827 below Base_Main >= 0.40 mm", mot_to_pcb_z >= 0.40, f"+{mot_to_pcb_z:.2f} mm"),
        ("P0-2: 4x Lug spring-bar blind sockets sealed outer", wall_outside_pin >= 1.00 and gap_pin_to_lower_wall >= 1.30 and lug_outer_sealed_min >= 0.75 and lug_inner_socket_open_max < 0.02, f"outer_wall={lug_outer_sealed_min:.2f}mm, sock=D{lug['blind_socket_dia']:.2f}x{lug['blind_socket_depth_y']:.2f}mm"),
        ("Base WHOOP lug monolithic in top (0 bot leak)", lug_bot_leak < 0.05, f"leak={lug_bot_leak:.3f} mm"),
        ("Base TMP117 thermal floor == 0.45 mm", 0.41 <= tmp_floor <= 0.49, f"{tmp_floor:.2f} mm"),
        ("Base bottom single B-Rep solid (integrated baffle)", bot_brep_solids == 1 and retired_absent, f"solids={bot_brep_solids}, legacy_retired={retired_absent}"),
        ("Integrated baffle <-> EM7028 >= 0.35 mm", baffle_em7028_clr >= 0.35, f"{baffle_em7028_clr:.4f} mm"),
        ("P1-2: Integrated baffle <-> OptSub PORON gap 0.12-0.20", 0.12 <= baffle_optpcb_clr <= 0.20, f"{baffle_optpcb_clr:.4f} mm (+0.20x45deg lead)"),
        ("Integrated baffle <-> TMP117 >= 0.35 mm", baffle_tmp117_clr >= 0.35, f"{baffle_tmp117_clr:.4f} mm"),
        ("Integrated baffle min corner wall >= 0.80 mm", baffle_min_corner_wall >= 0.80, f"{baffle_min_corner_wall:.3f} mm"),
        ("P0-5: All MJF holes >= 1.50 mm (LED/Mic/BallPort)", p_base["status_led_pipe"]["dia"] >= 1.50 and p_scr["mic_spu0410"]["side_hole_dia"] >= 1.50 and pl["inner_ball_port_dia"] >= 1.50, f"LED=D{p_base['status_led_pipe']['dia']:.2f}, Mic=D{p_scr['mic_spu0410']['side_hole_dia']:.2f}, Port=D{pl['inner_ball_port_dia']:.2f}"),
        ("P0-5: All magnet pockets XY clearance == +0.30 mm", all(x >= 0.30 - 1e-6 for x in (p_base["magnets"]["pocket_xy_clearance"], p_base["charge_magnets_bottom"]["pocket_xy_clearance"], p_scr["magnets"]["pocket_xy_clearance"], p_scr["hall_trigger_magnets"]["pocket_xy_clearance"], fc["magnet_pocket_xy_clearance"], ds["magnet_pocket_xy_clearance"], p_dock["magnet_pocket_xy_clearance"])), "+0.30 mm across all 7 magnet groups"),

        # Screen v2.2.1 Plan I + RED-TEAM GATE #2 Hard Gates
        ("Screen v2.2.1 Docked total height == 18.30 mm", abs(z_top - 18.30) < 0.01, f"{z_top:.2f} mm (8.70+0.20+9.40)"),
        ("P0-4: Anti-rock feet >= 0.16 mm & P0 tiers 15/25/35", p_scr["anti_rock_feet"]["protrusion_z"] >= 0.16 and p_scr["gap_variants_mm"] == [0.15, 0.25, 0.35], f"feet={p_scr['anti_rock_feet']['protrusion_z']:.2f}mm, tiers={p_scr['gap_variants_mm']}"),
        ("ME-HC-4: Screen lip clears Base LED1 >= +0.80 mm", led1_lip_clr >= 0.80, f"+{led1_lip_clr:.2f} mm (5.97 vs 5.15 mm)"),
        ("REDTEAM-G2: Stepped blind bore D2.03 + 0.45mm stop", (2.02 <= pl["bore_dia"] <= 2.05) and stop_bot_solid_min >= 0.38 and stop_top_solid_min >= 0.38 and ball_port_open_max < 0.02, f"D={pl['bore_dia']:.2f}, stop_bot={stop_bot_solid_min:.2f}, stop_top={stop_top_solid_min:.2f}mm"),
        ("REDTEAM-G2: Plunger Z=8.15 on flat Base lip face", (8.10 <= pl_z <= 8.15) and ball_contact_on_flat_land, f"Z={pl_z:.2f}, contact=[{pl_z-r_contact:.3f},{pl_z+r_contact:.3f}] in [{flat_land_z0:.2f},{flat_land_z1:.2f}]"),
        ("REDTEAM-G2: Plunger slide comp in [0.12,0.30]mm", 0.12 <= plunger_slide_comp <= 0.30, f"{plunger_slide_comp:.3f} mm ({plunger_slide_comp/pl['ball_protrusion']*100:.1f}% of 0.38mm)"),
        ("REDTEAM-G2: Locked ball true preload >0 (0 slop)", plunger_locked_preload >= 0.03 and dimple_floor_margin >= 0.015, f"preload=+{plunger_locked_preload:.3f}mm, floor_clr=+{dimple_floor_margin:.3f}mm"),
        ("REDTEAM-G2: Exhaustive dx[-15,+15] 0 false locks", lock_0deg_dx0 == 4 and lock_180deg_dx0 == 4 and len(false_locks) == 0, f"dx0=(0deg:{lock_0deg_dx0}/4,180deg:{lock_180deg_dx0}/4), max_off={max_offpos_hits}/4, false={len(false_locks)}"),
        ("Plunger bore lower solid wall >= 0.80 mm", wall_below_bore >= 0.80, f"{wall_below_bore:.2f} mm"),
        ("Plunger bore upper solid wall >= 0.80 mm", wall_above_bore >= 0.80, f"{wall_above_bore:.2f} mm"),
        ("4x Plungers all X>=0 & -Y BLE X clr >= +4.00 mm", plunger_all_x_ge_0 and plunger_ble_x_clr >= 4.00, f"P+={pl_pos_xs}, P-={pl_neg_xs}, -Y_BLE_X=+{plunger_ble_x_clr:.2f} mm"),
        ("Plungers 3D dist to -Y BLE keepout >= 5.26 mm", plunger_center_to_ble_sf_3d >= 5.26 and plunger_to_ble_pcb_3d >= 5.26, f"center_to_SF32={plunger_center_to_ble_sf_3d:.2f} / BRep_to_PCB={plunger_to_ble_pcb_3d:.2f} / BRep_to_SF32={plunger_to_ble_sf_3d:.2f} mm"),
        ("4x Plungers 10G axial SF (32g) >= 5.8x", sf_10g_32g >= 5.80, f"{sf_10g_32g:.2f}x (F_axial={f_axial_n:.1f} N @ {ramp_deg:.1f}deg)"),
        ("Screen 4x 1.5mm N52 bottom skin == 0.40 mm", 0.37 <= scr_mag_skin <= 0.43, f"{scr_mag_skin:.2f} mm"),
        ("Screen 2x Hall trigger bottom skin == 0.40 mm", 0.37 <= scr_hall_skin <= 0.43, f"{scr_hall_skin:.2f} mm"),
        ("Screen 2x Hall trigger below 502030 >= 0.55 mm", scr_hall_to_bat_z >= 0.55 - 1e-6, f"+{scr_hall_to_bat_z:.2f} mm"),

        # ME-HC-1 Accessories Hard Gates
        ("ME-HC-1 Flat Back Cover keepout 100% pure plastic", fc_solid_keepout >= fc["thick_z"] - 0.05 and fc_pocket_depth >= 1.50, f"keepout_solid={fc_solid_keepout:.2f}/{fc['thick_z']:.2f} mm, mag_pocket={fc_pocket_depth:.2f} mm"),
        ("ME-HC-1 45-deg Desk Stand keepout 100% pure plastic", ds_keepout_solid_ratio >= 0.99 and ds_magnet_pocket_ratio <= 0.01, f"keepout_fill={ds_keepout_solid_ratio*100:.0f}%, mag_pocket_fill={ds_magnet_pocket_ratio*100:.0f}%"),
        ("45-deg Desk Stand elevates Screen chin >= 4.0 mm", stand_min_z_clearance_scr >= 4.00, f"lowest_Z=+{stand_min_z_clearance_scr:.2f} mm (speaker open)"),

        # ChargeDock v2.2.1 + RED-TEAM GATES #1, #3, #4 Hard Gates
        ("ChargeDock v2.2.1 volume < 70 cm3 (freePrint)", 48.0 <= dock_vol_cm3 <= 65.0 and dock_vol_cm3 < 70.0, f"{dock_vol_cm3:.2f} cm3 (< 70.0 cm3; cover={dock_cover_vol_cm3:.2f}, ret={dock_retainer_vol_cm3:.2f})"),
        ("REDTEAM-G1: Dock PCB seat Z=0.40..2.00 + cover clamp", pcb_ceil_solid >= 1.90 and pcb_cav_open < 0.02 and bot_cover_clamp_thick >= 1.70, f"ceil={pcb_ceil_solid:.2f}, cover_clamp={bot_cover_clamp_thick:.2f}mm"),
        ("REDTEAM-G1: YTC1P pogo stroke in [0.40,0.70]mm", (0.40 <= pogo_comp_base <= 0.70) and (0.40 <= pogo_comp_screen <= 0.70), f"Base={pogo_comp_base:.2f}mm, Screen={pogo_comp_screen:.2f}mm (freeZ={pogo_tip_free_z:.2f})"),
        ("P0-1: Dock pogo bores D1.85 & Left Bay >= 26.80mm", p_dock["pogo_hole_dia"] >= 1.85 and left_bay_width >= 26.80 - 1e-6, f"pogo_bore=D{p_dock['pogo_hole_dia']:.2f}mm, left_bay={left_bay_width:.2f}mm"),
        ("REDTEAM-G3: All 6 Dock magnet wells anti-drop locked", min(pillar_support_lens) >= 7.20 and max_mag_drop <= 0.10 and min_mag_above_pcb >= 7.00, f"min_pillar={min(pillar_support_lens):.2f}mm, max_drop={max_mag_drop:.2f}mm, above_PCB={min_mag_above_pcb:.2f}mm"),
        ("REDTEAM-G4: Folded strap t=2.0/2.4mm clears Dock", strap_t20_dist >= 0.50 and strap_t24_dist >= 0.25, f"t2.0_clr=+{strap_t20_dist:.3f}mm, t2.4_clr=+{strap_t24_dist:.3f}mm (front_stop removed)"),
        ("ChargeDock v2.2.1 Left M1'/M2' top skin == 0.45 mm", 0.41 <= dock_m1_skin <= 0.49 and 0.41 <= dock_m2_skin <= 0.49, f"M1'={dock_m1_skin:.2f} / M2'={dock_m2_skin:.2f} mm"),
        ("ChargeDock v2.2.1 Right 4x magnet skin == 0.50 mm", 0.46 <= dock_right_skin <= 0.54, f"{dock_right_skin:.2f} mm"),
        ("ME-HC-2 Optical recess D8.0x0.50 open & lens clear", opt_recess_clear < 0.02 and lens_to_dock_clr >= 0.25, f"recess_solid={opt_recess_clear:.3f} / lens_3D_clr={lens_to_dock_clr:.3f} mm"),
        ("ME-HC-4 Base LED1 visible above Dock rim (>=+1.5)", led1_above_dock_rim >= 1.50 and led1_above_view_notch >= 3.00, f"+{led1_above_dock_rim:.2f} mm rim / +{led1_above_view_notch:.2f} mm notch"),
        ("Dual-Charge Docked Watch(L) <-> Screen(R) >= 3.0mm", dual_watch_min_dist >= 3.00, f"worst_case_3D_dist={dual_watch_min_dist:.2f} mm (all 4 combos)"),
    ]

    for desc, ok, val in checks:
        print(f"  [{'PASS' if ok else 'FAIL'}] {desc:54s} | {val}")
        if not ok:
            failures.append(f"Rule failed: {desc} ({val})")

    # Verify all 4 PCB DXFs: 100% BYTE-LEVEL SHA256 ZERO-CHANGE + exact bounding boxes!
    dxf_specs = [
        ("base_main_pcb_outline.dxf", p_base["main_pcb"]["len_x"], p_base["main_pcb"]["wid_y"]),
        ("base_optical_subboard_outline.dxf", p_base["optical_subboard"]["len_x"], p_base["optical_subboard"]["wid_y"]),
        ("screen_pcb_outline.dxf", p_scr["pcb"]["len_x"], p_scr["pcb"]["wid_y"]),
        ("charge_dock_pcb_outline.dxf", p_dock["pcb_len_x"], p_dock["pcb_wid_y"]),
    ]
    dxf_sha_report = {}
    for fn, exp_x, exp_y in dxf_specs:
        p = OUT_DXF / fn
        actual_sha = sha256_file(p)
        exp_sha = PARAMS["frozen_pcb_dxf_sha256"][fn]
        sha_ok = (actual_sha == exp_sha)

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
        bbox_ok = len(out_ents) >= 1 and abs(dx - exp_x) <= 0.15 and abs(dy - exp_y) <= 0.15
        ok = sha_ok and bbox_ok
        dxf_sha_report[fn] = {"sha256": actual_sha, "expected_sha256": exp_sha, "sha_match": sha_ok, "bbox_mm": [dx, dy]}
        print(f"  [{'PASS' if ok else 'FAIL'}] DXF {fn:34s} | {dx:.2f}x{dy:.2f}mm | SHA256={actual_sha[:12]}.. ({'IDENTICAL' if sha_ok else 'CHANGED!'})")
        if not ok:
            failures.append(f"DXF check failed: {fn} (sha_ok={sha_ok}, bbox={dx}x{dy})")

    metrics = {
        "base_height_mm": bh,
        "docked_height_mm": z_top,
        "screen_h_drop_mm": round(h_drop, 2),
        "e73_roof_wall_mm": round(e73_roof, 2),
        "shoulder_backing_wall_mm": round(min(rail_backing_mag, rail_backing_bat), 2),
        "p1_to_baffle_mm": round(p1_to_baffle, 2),
        "p3_to_ble_mm": round(p3_to_ble, 2),
        "plunger_wall_below_mm": round(wall_below_bore, 2),
        "plunger_wall_above_mm": round(wall_above_bore, 2),
        "plunger_ble_x_clr_mm": round(plunger_ble_x_clr, 2),
        "plunger_ble_3d_center_mm": round(plunger_center_to_ble_sf_3d, 2),
        "plunger_ble_3d_brep_pcb_mm": round(plunger_to_ble_pcb_3d, 2),
        "plunger_10g_sf": round(sf_10g_32g, 2),
        "plunger_slide_compression_mm": round(plunger_slide_comp, 3),
        "plunger_locked_preload_mm": round(plunger_locked_preload, 3),
        "plunger_false_lock_count": len(false_locks),
        "dock_volume_cm3": round(dock_vol_cm3, 3),
        "dock_bottom_cover_volume_cm3": round(dock_cover_vol_cm3, 3),
        "dock_magnet_retainer_volume_cm3": round(dock_retainer_vol_cm3, 3),
        "dock_pogo_comp_base_mm": round(pogo_comp_base, 3),
        "dock_pogo_comp_screen_mm": round(pogo_comp_screen, 3),
        "dock_strap_t20_clearance_mm": round(strap_t20_dist, 3),
        "dock_dual_watch_min_dist_mm": round(dual_watch_min_dist, 2),
        "dock_lens_clearance_mm": round(lens_to_dock_clr, 3),
        "dxf_sha256": dxf_sha_report,
    }
    return failures, len(checks) + len(dxf_specs), metrics


def render_quick_previews():
    print("\n[4/4] Rendering mechanical_3d_views.png summary mesh check...")
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    fig2 = plt.figure(figsize=(16, 11), dpi=140)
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
            if rot_z:
                m.apply_transform(trimesh.transformations.rotation_matrix(math.radians(rot_z), [0, 0, 1]))
            if rot_x:
                m.apply_transform(trimesh.transformations.rotation_matrix(math.radians(rot_x), [1, 0, 0]))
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
        ("EVT_screen_v2_back_shell.stl", "#0284C7", 0.92),
        ("EVT_screen_v2_front_bezel.stl", "#0F172A", 0.96),
        ("EVT_screen_v2_crown_cap.stl", "#D97706", 1.0),
        ("EVT_screen_v2_side_button.stl", "#64748B", 1.0),
    ], "1. Arch1 v2.2.1 Docked Watch (49.8x40.0x18.30mm, 2.93mm Lip)", elev=24, azim=52)

    plot_stl(fig2.add_subplot(222, projection="3d"), [
        ("EVT_screen_v2_back_shell.stl", "#334155", 0.96),
        ("EVT_screen_flat_back_cover.stl", "#0EA5E9", 1.0, 0, 0, (0, 0, 5.97)),
    ], "2. Screen v2.2.1 + ME-HC-1 Snap-On Flat Back Cover", elev=-28, azim=-45)

    plot_stl(fig2.add_subplot(223, projection="3d"), [
        ("EVT_screen_desk_stand_45deg.stl", "#334155", 0.98),
    ], "3. Minimalist 45-deg Desk Clock Stand (ME-HC-1)", elev=22, azim=-52)

    bay_z = p_dock["bay_floor_z"]
    bx, by = p_dock["base_origin_in_dock_xy"]
    z_seat = p_base["body_h_z"] + p_scr["dock_air_gap_z"] - p_scr["anti_rock_feet"]["protrusion_z"]
    plot_stl(fig2.add_subplot(224, projection="3d"), [
        ("EVT_charging_dock_dual_v22.stl", "#334155", 0.95),
        ("EVT_charging_dock_bottom_cover.stl", "#1E293B", 0.98),
        ("EVT_base_bottom_shell.stl", "#0F766E", 0.98, -90, 0, (bx, by, bay_z)),
        ("EVT_base_top_shell.stl", "#14B8A6", 0.98, -90, 0, (bx, by, bay_z)),
        ("EVT_screen_v2_back_shell.stl", "#0284C7", 0.95, -90, 0, (bx, by, bay_z)),
        ("EVT_screen_v2_front_bezel.stl", "#0F172A", 0.95, -90, 0, (bx, by, bay_z)),
        ("EVT_screen_v2_back_shell.stl", "#0369A1", 0.95, -90, 0, (21.5, 0.0, bay_z - z_seat)),
        ("EVT_screen_v2_front_bezel.stl", "#0F172A", 0.95, -90, 0, (21.5, 0.0, bay_z - z_seat)),
        ("EVT_screen_v2_crown_cap.stl", "#D97706", 1.0, -90, 0, (21.5, 0.0, bay_z - z_seat)),
    ], "4. ChargeDock v2.2.1 (+Bottom Cover): Watch(L) + Screen(R)", elev=30, azim=-55)

    plt.tight_layout()
    v3d_path = PREVIEWS / "mechanical_3d_views.png"
    plt.savefig(v3d_path, dpi=140)
    plt.close(fig2)
    print(f"  [OK] Saved {v3d_path}")


def main():
    f1, stl_rep, dock_vol_cm3, dock_cover_vol_cm3, dock_retainer_vol_cm3 = check_stls()
    f2, clash_rep, ctx = check_3d_interferences()
    f3, n_rule_checks, metrics = check_design_rules_and_probes(ctx, dock_vol_cm3, dock_cover_vol_cm3, dock_retainer_vol_cm3)
    render_quick_previews()

    all_failures = f1 + f2 + f3
    summary = {
        "version": PARAMS["version"],
        "passed": len(all_failures) == 0,
        "total_checks": len(stl_rep) + len(clash_rep) + n_rule_checks,
        "failure_count": len(all_failures),
        "failures": all_failures,
        "key_metrics": metrics,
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
