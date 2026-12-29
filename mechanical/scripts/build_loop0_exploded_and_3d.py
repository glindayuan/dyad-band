#!/usr/bin/env python3
"""
Dyad V2.0 True-to-CAD Exploded View & Mechanism Technical Blueprint Generator (CPL-01 v2.0-Frozen).

Directly projects the frozen OpenCASCADE B-Rep STEP shells + exact v3 single-sided
Base_Main (25.0x21.0mm Plan 1B) / rotated Base_OptSub (10.2x14.0mm) / ChargeDock v2
3D PCBs & real SMD components (from placement_v3_verified.json) via OCP HLRBRep
(hidden-line removal) into crisp vector SVGs (loop0 architectural ink aesthetic),
and renders 2x high-DPI PNGs via headless Chrome with Noto Sans CJK SC typography.
"""

import json
import math
import subprocess
from pathlib import Path

import cadquery as cq
import numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Curve
from OCP.GCPnts import GCPnts_QuasiUniformDeflection
from OCP.gp import gp_Ax2, gp_Dir, gp_Pnt
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.TopAbs import TopAbs_EDGE
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS

MECH_ROOT = Path(__file__).resolve().parent.parent
PROJ_ROOT = MECH_ROOT.parent
PARAMS = json.loads((MECH_ROOT / "params.json").read_text(encoding="utf-8"))
PLACEMENT_MAIN_V3 = json.loads(
    (PROJ_ROOT / "hardware" / "base-main" / "placement_v3_verified.json").read_text(encoding="utf-8")
)
PLACEMENT_OPT_V3 = json.loads(
    (PROJ_ROOT / "hardware" / "base-optsub" / "placement_v3_verified.json").read_text(encoding="utf-8")
)

STEP_DIR = MECH_ROOT / "exports" / "step"
OUT_DIR = MECH_ROOT / "previews"
OUT_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# 1. True-to-Spec v2.0 3D Geometry Builders (grounded 1:1 in params.json & v3 PCBs)
# ---------------------------------------------------------------------------

def box_at(cx, cy, z0, lx, ly, lz, fillet_r=0.0):
    wp = cq.Workplane("XY").workplane(offset=z0).center(cx, cy).rect(lx, ly).extrude(lz)
    if fillet_r > 0:
        wp = wp.edges("|Z").fillet(min(fillet_r, min(lx, ly) * 0.45))
    return wp


def cyl_at(cx, cy, z0, dia, h):
    return cq.Workplane("XY").workplane(offset=z0).center(cx, cy).circle(dia / 2.0).extrude(h)


def build_base_main_pcb_3d():
    """Exact 25.0x21.0x0.8mm Plan-1B 4-layer single-sided Base_Main v3 PCB + ALL real v3 SMD parts."""
    p = PARAMS["base"]["main_pcb"]
    lx, ly, th = p["len_x"], p["wid_y"], p["thick_z"]
    x0, x1 = p["x_min"], p["x_max"]
    y0, y1 = p["y_min"], p["y_max"]
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    z0, z_top = p["z_min"], p["z_max"]

    # Rectangular board (left corners X in [-5.2,+1.8] 100% uncut!) + 4x M1.4 edge circular notches
    board = box_at(cx, cy, z0, lx, ly, th, fillet_r=0.6)
    for sx, sy in PARAMS["base"]["screws_m14"]["centers_xy"]:
        board = board.cut(cyl_at(sx, sy, z0 - 0.5, PARAMS["base"]["screws_m14"]["pcb_keepout_dia"], th + 1.0))

    # Real component packages (length_x, width_y, height_z) in mm before rotation (aligned with CPL-03!)
    comp_specs = {
        "U1": None,                 # detailed E73-2G4M08S1C built from params.json
        "U2": (2.9, 1.6, 1.05),     # TP4057-42 SOT-23-6
        "U3": (2.9, 1.6, 1.05),     # RT9080-33GJ5 SOT-23-5
        "U4": (3.0, 2.5, 0.85),     # BMI270 LGA-14
        "U5": (2.5, 2.0, 0.95),     # SPA06-003 LGA-8
        "U6": (4.9, 3.9, 1.50),     # P25Q64SH-SSH-IR SOP-8 narrow
        "U7": (2.9, 1.4, 1.00),     # DRV5032FADBZR SOT-23-3
        "J3": (5.5, 3.6, 1.00),     # FH34SRJ-8S-0.5SH(50) 8P FPC
        "Y1": (3.2, 1.5, 0.80),     # Q13FC1350000400 32.768kHz XTAL
        "D1": (3.5, 1.8, 1.00),     # SMF5.0A SOD-123FL
        "D2": (1.7, 1.25, 0.80),    # 1N5819WS SOD-323
        "Q1": (2.9, 1.4, 1.00),     # AO3400A SOT-23
        "LED1": (1.6, 0.8, 0.80),   # KT-0603W 0603 LED
        "J2": (2.6, 1.6, 0.25),     # 2P battery solder pads
    }

    solids = [board.val()]

    # Detailed U1 E73-2G4M08S1C module (exact params.json: 18x13x2.92mm at X in [+1.8,+19.8])
    e73 = PARAMS["base"]["e73_module"]
    ex, ey = e73["center_xy"]
    solids.append(box_at(ex, ey, z_top, e73["len_x"], e73["wid_y"], 0.75).val())
    solids.append(box_at(ex - 2.3, ey, z_top + 0.75, 11.8, 11.2, 2.10, fillet_r=0.35).val())
    solids.append(box_at(ex + 6.4, ey, z_top + 0.75, 3.6, 10.6, 0.45).val())

    # Place all other Top L1 real components from placement_v3_verified.json (origin = (x_min, y_min) in mil)
    for ref, (layer, x_mil, y_mil, rot) in PLACEMENT_MAIN_V3.items():
        if layer != 1 or ref == "U1":
            continue
        xm = x0 + x_mil * 0.0254
        ym = y0 + y_mil * 0.0254
        if ref in comp_specs:
            clx, cly, clz = comp_specs[ref]
        elif ref.startswith(("C", "R")):
            clx, cly, clz = (1.05, 0.55, 0.46)
        else:
            continue
        if rot % 180 == 90:
            clx, cly = cly, clx
        xm = max(x0 + clx / 2.0 + 0.12, min(x1 - clx / 2.0 - 0.12, xm))
        ym = max(y0 + cly / 2.0 + 0.12, min(y1 - cly / 2.0 - 0.12, ym))
        solids.append(box_at(xm, ym, z_top, clx, cly, clz).val())

    return cq.Compound.makeCompound(solids)


def build_optsub_pcb_3d():
    """Exact rotated-90deg 10.2x14.0x0.8mm 2L ENIG Base_OptSub v3 with horizontal Y=-3.0 slot & real v3 parts."""
    o = PARAMS["base"]["optical_subboard"]
    lx, ly, th = o["len_x"], o["wid_y"], o["thick_z"]
    x0, y0 = o["x_min"], o["y_min"]
    ocx, ocy = o["center_xy"]
    z0, z_top = o["z_min"], o["z_max"]

    board = box_at(ocx, ocy, z0, lx, ly, th, fillet_r=0.45)
    # Horizontal thermal isolation milled slot at Y = -3.0mm (6.4 x 0.90 mm)
    slot = box_at(ocx, o["thermal_slot_y"], z0 - 0.5, o["thermal_slot_l"], o["thermal_slot_w"], th + 1.0, fillet_r=0.35)
    board = board.cut(slot)

    solids = [board.val()]
    # Exact components from hardware/base-optsub/placement_v3_verified.json
    for ref, (layer, x_mil, y_mil, rot) in PLACEMENT_OPT_V3.items():
        xm = x0 + x_mil * 0.0254
        ym = y0 + y_mil * 0.0254
        if ref == "J1":
            fsx, fsy = o["fpc_size_xy"]
            solids.append(box_at(xm, ym, z_top, fsx, fsy, 1.00).val())
        elif ref == "U1":
            elx, ely, elz = o["em7028_size"]
            solids.append(box_at(xm, ym, z0 - elz, elx, ely, elz).val())
        elif ref == "U2":
            tlx, tly, tlz = o["tmp117_size"]
            solids.append(box_at(xm, ym, z0 - tlz, tlx, tly, tlz).val())
        elif layer == 1 and ref.startswith(("R", "C")):
            clx, cly = (0.55, 1.05) if (rot % 180 == 90) else (1.05, 0.55)
            solids.append(box_at(xm, ym, z_top, clx, cly, 0.45).val())
    return cq.Compound.makeCompound(solids)


def build_motor_and_battery_and_magnets():
    """Real +X under-mounted 0827 motor, -X 501420+PCM (22.5mm) battery, 4x 1.0mm N52 magnets, 3-Pin, M1.4 screws, WHOOP pins."""
    # +X rigid under-mounted 0827 motor at (+9.50, 0.0, Z=0.85..3.55)
    m = PARAMS["base"]["motor_0827"]
    motor = cyl_at(m["center_xy"][0], m["center_xy"][1], m["z_min"], m["dia"], m["thick_z"])
    motor_tab = box_at(m["center_xy"][0] - 4.3, m["center_xy"][1] - 2.0, m["z_min"] + 1.0, 2.0, 2.2, 0.35)
    motor_comp = cq.Compound.makeCompound([motor.val(), motor_tab.val()])

    # -X full-depth 501420+PCM LiPo cell (14.0 x 22.5 x 5.0mm, X in [-19.65, -5.65], Y in [-11.25, +11.25])
    b = PARAMS["base"]["battery_501420"]
    bx, by = b["center_xy"]
    # Cell pouch (14.0 x 20.0 x 5.0mm) + integrated 1S PCM board at +Y end (14.0 x 2.5 x 3.2mm -> total 22.5mm!)
    batt_body = box_at(bx, by - 1.25, b["z_min"], b["len_x"], 20.0, b["thick_z"], fillet_r=0.8)
    batt_pcm = box_at(bx, by + 10.0, b["z_min"] + 0.9, b["len_x"] - 1.2, 2.5, 3.2, fillet_r=0.3)
    batt_comp = cq.Compound.makeCompound([batt_body.val(), batt_pcm.val()])

    # 4x Base N52 magnets (5x3x1.0mm at +/-10.5, +/-8.5) + 3-Pin symmetric gold charging contacts
    mag_cfg = PARAMS["base"]["magnets"]
    mx, my, mz = mag_cfg["size"]
    base_mags = [box_at(cx, cy, mag_cfg["z_min"], mx, my, mz, fillet_r=0.22).val() for cx, cy in mag_cfg["centers_xy"]]
    pins_cfg = PARAMS["base"]["contacts_3pin"]
    base_pins = [cyl_at(cx, cy, pins_cfg["z_min"], pins_cfg["dia"], pins_cfg["z_max"] - pins_cfg["z_min"]).val() for cx, cy in pins_cfg["centers_xy"]]
    base_hw_comp = cq.Compound.makeCompound(base_mags + base_pins)

    # 2x WHOOP 22mm stainless pins (D1.5x23.6mm at X=+/-22.85, Z=3.50) exploded slightly along +/-X
    lug = PARAMS["base"]["whoop_lug"]
    whoop_pins = []
    for sx in (-1.0, +1.0):
        pin = cq.Solid.makeCylinder(
            lug["pin_dia"] / 2.0,
            lug["pin_len_y"],
            cq.Vector(sx * lug["pin_x"], -lug["pin_len_y"] / 2.0, lug["pin_z"]),
            cq.Vector(0, 1, 0),
        )
        whoop_pins.append(pin)

    # 4x M1.4 bottom screws at (+3.50, +/-9.50) & (+18.00, +/-9.50) + D7.2mm optical glass lens
    screws = []
    for sx, sy in PARAMS["base"]["screws_m14"]["centers_xy"]:
        head = cyl_at(sx, sy, -0.5, 2.5, 0.7).val()
        shank = cyl_at(sx, sy, 0.2, 1.4, 3.6).val()
        screws.extend([head, shank])
    ow = PARAMS["base"]["optical_window"]
    lens = cyl_at(ow["center_xy"][0], ow["center_xy"][1], -0.25, ow["lens_dia"], 0.85).val()
    fasteners_comp = cq.Compound.makeCompound(screws + [lens])

    return motor_comp, batt_comp, base_hw_comp, fasteners_comp, cq.Compound.makeCompound(whoop_pins)


def build_screen_internals():
    """Slim Plan-C Screen Pod (49.8x29.6x6.15mm): 1.47\" AMOLED, 0.6mm PCB + SF32LB52 + 201022 cell, 4x 1.0mm N52 + 2x plungers."""
    sc = PARAMS["screen"]
    z_base_top = PARAMS["base"]["body_h_z"] + sc["dock_air_gap_z"]  # 9.55 mm

    am = sc["amoled_147"]
    amoled = box_at(0, 0, z_base_top + am["z_local_min"], am["len_x"], am["wid_y"], am["thick_z"], fillet_r=1.8).val()

    sp = sc["pcb"]
    s_pcb = box_at(0, 0, z_base_top + sp["z_local_min"], sp["len_x"], sp["wid_y"], sp["thick_z"], fillet_r=1.2).val()
    sf = sc["sf32lb52_mod"]
    s_sf = box_at(sf["center_xy"][0], sf["center_xy"][1], z_base_top + sf["z_local_min"], sf["len_x"], sf["wid_y"], sf["thick_z"], fillet_r=0.4).val()
    sb = sc["battery_201022"]
    s_bat = box_at(sb["center_xy"][0], sb["center_xy"][1], z_base_top + sb["z_local_min"], sb["len_x"], sb["wid_y"], sb["thick_z"], fillet_r=0.6).val()
    screen_elec = cq.Compound.makeCompound([s_pcb, s_sf, s_bat])

    sm = sc["magnets"]
    mx, my, mz = sm["size"]
    s_mags = [box_at(cx, cy, z_base_top + sm["z_local_min"], mx, my, mz, fillet_r=0.22).val() for cx, cy in sm["centers_xy"]]
    pl = sc["plunger"]
    plungers = []
    for sign in (+1.0, -1.0):
        # Exploded outward slightly along +/-Y aligned with Z=4.55mm bolster bores
        y_start = sign * (16.8 + 3.0)
        p_cyl = (
            cq.Workplane("XZ")
            .workplane(offset=y_start)
            .center(pl["x"], pl["z_rel_base"])
            .circle(pl["body_dia"] / 2.0)
            .extrude(sign * pl["body_len"])
            .val()
        )
        plungers.append(p_cyl)
    screen_hw = cq.Compound.makeCompound(s_mags)
    screen_plungers = cq.Compound.makeCompound(plungers)

    return amoled, screen_elec, screen_hw, screen_plungers


def build_chargedock_pcb_and_magnets_3d():
    """Exact 80x26x1.6mm ChargeDock v2 PCB (100% unchanged!) + 8x asymmetric 5.0x3.0x3.0mm N52 magnets."""
    dk = PARAMS["dock"]
    z0, z_top = dk["pcb_z_min"], dk["pcb_z_max"]
    board = box_at(0, 0, z0, dk["pcb_len_x"], dk["pcb_wid_y"], dk["pcb_thick_z"], fillet_r=1.0).val()
    solids = [board]
    solids.append(box_at(0, dk["pcb_wid_y"] / 2.0 - 3.6, z_top, 9.0, 7.3, 3.2, fillet_r=0.8).val())
    solids.append(box_at(0, 2.0, z_top, 2.0, 1.3, 0.8).val())
    solids.append(box_at(0, -1.5, z_top, 3.5, 1.8, 1.0).val())
    solids.append(box_at(0, -6.5, z_top, 1.6, 0.8, 0.7).val())
    for bay_x in (dk["base_bay_center_xy"][0], dk["screen_bay_center_xy"][0]):
        for dy in (-4.0, 0.0, 4.0):
            solids.append(cyl_at(bay_x, dy, z_top, 2.0, 0.6).val())
            solids.append(cyl_at(bay_x, dy, z_top + 0.6, 1.5, 8.4).val())
            solids.append(cyl_at(bay_x, dy, z_top + 9.0, 0.9, 1.5).val())

    # 8x Asymmetric 5.0x3.0x3.0mm N52 Dock Magnets (rotated 90 deg: 3.0mm X x 5.0mm Y x 3.0mm Z)
    dm = dk["magnets"]
    m_solids = []
    for bay_x in (dk["base_bay_center_xy"][0], dk["screen_bay_center_xy"][0]):
        for sx_m in (-8.5, +8.5):
            for sy_m in (-10.5, +10.5):
                m_solids.append(box_at(bay_x + sx_m, sy_m, dm["z_min"], dm["size"][0], dm["size"][1], dm["size"][2], fillet_r=0.25).val())

    return cq.Compound.makeCompound(solids), cq.Compound.makeCompound(m_solids)


# ---------------------------------------------------------------------------
# 2. Exact OpenCASCADE HLRBRep Vector Projection Engine
# ---------------------------------------------------------------------------

class HLRProjector2D:
    """Exact orthographic projector matching OpenCASCADE HLRAlgo_Projector(gp_Ax2)."""

    def __init__(self, view_dir):
        vd = np.array(view_dir, dtype=float)
        vd = vd / np.linalg.norm(vd)
        up = np.array([0.0, 0.0, 1.0], dtype=float)
        x_axis = np.cross(up, vd)
        x_axis = x_axis / np.linalg.norm(x_axis)
        y_axis = np.cross(vd, x_axis)
        y_axis = y_axis / np.linalg.norm(y_axis)
        self.vd = vd
        self.x_axis = x_axis
        self.y_axis = y_axis
        self.ax2 = gp_Ax2(
            gp_Pnt(0.0, 0.0, 0.0),
            gp_Dir(float(vd[0]), float(vd[1]), float(vd[2])),
            gp_Dir(float(x_axis[0]), float(x_axis[1]), float(x_axis[2])),
        )
        self.projector = HLRAlgo_Projector(self.ax2)

    def project_point(self, pt3):
        p = np.array(pt3, dtype=float)
        return float(np.dot(p, self.x_axis)), float(np.dot(p, self.y_axis))

    def project_compound(self, shape_obj):
        hlr = HLRBRep_Algo()
        hlr.Add(shape_obj.wrapped if hasattr(shape_obj, "wrapped") else shape_obj)
        hlr.Projector(self.projector)
        hlr.Update()
        hlr.Hide()

        hlr_shapes = HLRBRep_HLRToShape(hlr)
        polylines = []
        for getter in (hlr_shapes.VCompound, hlr_shapes.OutLineVCompound):
            comp = getter()
            if comp.IsNull():
                continue
            exp = TopExp_Explorer(comp, TopAbs_EDGE)
            while exp.More():
                edge = TopoDS.Edge_s(exp.Current())
                try:
                    curve = BRepAdaptor_Curve(edge)
                    discr = GCPnts_QuasiUniformDeflection(curve, 0.04)
                    if discr.IsDone() and discr.NbPoints() >= 2:
                        pts = [(discr.Value(i).X(), discr.Value(i).Y()) for i in range(1, discr.NbPoints() + 1)]
                        polylines.append(pts)
                except Exception:
                    pass
                exp.Next()
        return polylines


def translate_shape(shape, dx=0.0, dy=0.0, dz=0.0):
    s = cq.Shape(shape.wrapped) if hasattr(shape, "wrapped") else cq.Shape(shape)
    return s.translate(cq.Vector(dx, dy, dz))


def polylines_to_svg_paths(polylines, tx, ty, scale):
    parts = []
    for pts in polylines:
        seg = [f"{'M' if i == 0 else 'L'}{tx + u * scale:.2f},{ty - v * scale:.2f}" for i, (u, v) in enumerate(pts)]
        parts.append(" ".join(seg))
    return parts


def render_svg_via_chrome(svg_path: Path, png_path: Path, width: int, height: int):
    """Render SVG to razor-sharp 2x PNG via headless Google Chrome (perfect Noto Sans CJK SC)."""
    html_path = svg_path.with_suffix(".render.html")
    svg_text = svg_path.read_text(encoding="utf-8")
    html_path.write_text(
        f"""<!doctype html>
<html><head><meta charset="utf-8"><style>
html,body{{margin:0;padding:0;width:{width}px;height:{height}px;overflow:hidden;background:#FAF8F4;}}
svg{{display:block;width:{width}px;height:{height}px;}}
</style></head><body>{svg_text}</body></html>""",
        encoding="utf-8",
    )
    cmd = [
        "google-chrome",
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--hide-scrollbars",
        f"--window-size={width},{height}",
        "--force-device-scale-factor=2",
        f"--screenshot={png_path}",
        f"file://{html_path}",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    html_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# 3. Sheet 1: loop0-Style True CAD Exploded Blueprint (v2.0 3-Zone Architecture)
# ---------------------------------------------------------------------------

def generate_exploded_blueprint():
    print("[1/2] Loading frozen v2.0 STEP solids & constructing real v3 3D PCBs...")
    s_bot = cq.importers.importStep(str(STEP_DIR / "EVT_base_bottom_shell.step")).val()
    s_baf = cq.importers.importStep(str(STEP_DIR / "EVT_optical_baffle_em7028.step")).val()
    s_top = cq.importers.importStep(str(STEP_DIR / "EVT_base_top_shell.step")).val()
    s_sback = cq.importers.importStep(str(STEP_DIR / "EVT_screen_back_shell_gap020.step")).val()
    s_sbez = cq.importers.importStep(str(STEP_DIR / "EVT_screen_front_bezel.step")).val()

    base_main = build_base_main_pcb_3d()
    optsub = build_optsub_pcb_3d()
    motor, batt, base_hw, fasteners, whoop_pins = build_motor_and_battery_and_magnets()
    amoled, screen_elec, screen_hw, screen_plungers = build_screen_internals()
    s_sback_with_pl = cq.Compound.makeCompound([s_sback, screen_plungers])
    s_top_with_pins = cq.Compound.makeCompound([s_top, whoop_pins])

    # Generous vertical Z offsets (mm) keeping EVERY part at its 100% TRUE XY side-by-side 3-zone coordinates!
    # Ordered from TOP (+Z) down to BOTTOM (-Z)
    layers = [
        # (key, shape, dz, anchor_local_xyz, side, label_title, label_sub, accent_color)
        ("screen_bezel", s_sbez, 174.0, (24.5, 0.0, 14.9), "right",
         "屏幕子机前框 · Plan-C Front Bezel",
         "PA12 黑色尼龙 · 49.8 × 29.6 mm · 完全遮覆底座表耳", "#1F2937"),
        ("amoled", amoled, 157.0, (-19.2, 0.0, 14.9), "left",
         "1.47\" AMOLED 无线显示屏",
         "38.5 × 21.0 × 1.60 mm · 离体/佩戴均实时刷新", "#0F766E"),
        ("screen_elec", screen_elec, 138.0, (19.5, 0.0, 13.5), "right",
         "子机主板 + SF32LB52 + 201022 薄型电池",
         "0.60 mm 四层板 · 屏幕减薄至 6.15 mm · BLE 5.3 无线同步", "#1D4ED8"),
        ("screen_back", s_sback_with_pl, 118.0, (-24.5, -8.5, 8.5), "left",
         "子机隐藏燕尾背壳 + 双侧钢珠波珠",
         "0.20 mm 滑配间隙 · 360° 包覆 D2.5×3.5 mm 波珠（Z=4.55）", "#1F2937"),
        ("screen_hw", screen_hw, 92.0, (12.0, -8.5, 10.5), "right",
         "子机 4× N52 磁铁（S-S-S-S）",
         "5.0 × 3.0 × 1.0 mm 轴对称（±10.5, ±8.5）· 自动对中", "#B45309"),
        # --- Detachable rail interface gap (separator at Z=84mm) ---
        ("base_hw", base_hw, 60.0, (-10.5, -8.5, 8.5), "left",
         "底座 4× N52 磁铁 + 3-Pin 镀金触点",
         "5×3×1.0 mm + GND / 5V_IN / GND 对称防反接 · 兼容 ChargeDock v2", "#B45309"),
        ("base_top", s_top_with_pins, 41.0, (24.0, -12.0, 6.2), "right",
         "腕带底座上壳 + 一体式腰线 WHOOP 表耳",
         "42.4×26.0×9.4 mm · Z=7.4 燕尾 / Z=4.55 波珠坑 / +Y 导光孔 / Z=3.5 一体销轴", "#1F2937"),
        ("base_main", base_main, 20.0, (19.5, 0.0, 5.2), "right",
         "+X 区：四层单面主板 Base_Main v3（方案 1B）",
         "25.0×21.0×0.8 mm 无 U 缺口 · E73+BMI270+SPA06+Flash · 原生严格 0 DRC", "#047857"),
        ("battery", batt, 4.0, (-19.6, 0.0, 3.5), "left",
         "-X 区：全深独立大电池 501420+PCM（95–135 mAh）",
         "5.0×14×22.5 mm 独立全深仓 · 零马达压迫 / 远离热源 >8 mm / 兼容 401420", "#4338CA"),
        ("motor", motor, -12.0, (13.5, 0.0, 2.2), "right",
         "+X 下置区：0827 扁平振动马达",
         "D8.0×2.7 mm 刚性底壳槽（+9.5, 0）· 位于 E73 屏蔽罩正下方零压电池", "#B91C1C"),
        ("optsub", optsub, -31.0, (-5.2, -3.0, 2.4), "left",
         "居中区：旋转 90° 光学/皮温子板 Base_OptSub v3",
         "10.2×14.0×0.8 mm 沉金 · EM7028(0,0)+Y=-3 横槽+TMP117(0,-5.2)+8P FPC", "#047857"),
        ("baffle", s_baf, -50.0, (3.0, 0.0, 1.3), "right",
         "EM7028 光学遮光挡墙（PA12）",
         "独立环形防串光围堰（Z=0.68~1.98）· 零干涉隔绝 LED 直通杂散光", "#374151"),
        ("base_bot", s_bot, -68.0, (-20.7, 0.0, 1.8), "left",
         "腕带亲肤底壳（30° 收腰倒角 + 刚性电池/马达仓）",
         "Z=0~2.1 mm 亲肤收腰（可视直壁 6.9 mm）· 0.45 mm TMP117 导热薄壁", "#1F2937"),
        ("fasteners", fasteners, -87.0, (18.0, -9.5, 0.5), "right",
         "光学保护镜片 + 4× M1.4 边缘锁壳螺丝",
         "D7.2 mm 透光窗 · 4× M1.4 避让圆弧（+3.5/+18.0, ±9.5）左区零切槽", "#4B5563"),
    ]

    # View from (-X, -Y, +Z): -X Battery goes LEFT, Center OptSub in MIDDLE, +X Mainboard & 0827 go RIGHT!
    proj = HLRProjector2D((-1.20, -1.80, 1.05))

    translated = []
    for key, shp, dz, anc, side, t1, t2, col in layers:
        tshp = translate_shape(shp, 0, 0, dz)
        translated.append((key, tshp, dz, (anc[0], anc[1], anc[2] + dz), side, t1, t2, col))

    all_u, all_v = [], []
    layer_polys = {}
    for key, tshp, dz, anc3, side, t1, t2, col in translated:
        print(f"  HLR projecting {key}...")
        polys = proj.project_compound(tshp)
        layer_polys[key] = polys
        for pts in polys:
            for u, v in pts:
                all_u.append(u)
                all_v.append(v)

    u_min, u_max = min(all_u), max(all_u)
    v_min, v_max = min(all_v), max(all_v)
    u_mid = (u_min + u_max) / 2.0
    v_mid = (v_min + v_max) / 2.0

    W, H = 1660, 2200
    margin_top, margin_bot = 180, 110
    avail_h = H - margin_top - margin_bot
    scale = min(avail_h / (v_max - v_min), 550.0 / (u_max - u_min))
    tx = W * 0.50 - u_mid * scale
    ty = margin_top + avail_h / 2.0 + v_mid * scale

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        '<defs>',
        '<style>',
        '  .title { font-family: "Noto Sans CJK SC", "WenQuanYi Micro Hei", sans-serif; font-size: 38px; font-weight: 700; fill: #18181B; letter-spacing: 0.5px; }',
        '  .subtitle { font-family: "Noto Sans CJK SC", "WenQuanYi Micro Hei", sans-serif; font-size: 16px; font-weight: 400; fill: #71717A; }',
        '  .badge { font-family: "Noto Sans Mono CJK SC", monospace; font-size: 12.5px; font-weight: 600; fill: #0F766E; }',
        '  .lbl-main { font-family: "Noto Sans CJK SC", "WenQuanYi Micro Hei", sans-serif; font-size: 16px; font-weight: 600; fill: #18181B; }',
        '  .lbl-sub { font-family: "Noto Sans CJK SC", "WenQuanYi Micro Hei", sans-serif; font-size: 12.5px; font-weight: 400; fill: #52525B; }',
        '  .zone-txt { font-family: "Noto Sans CJK SC", sans-serif; font-size: 13.5px; font-weight: 600; fill: #B45309; letter-spacing: 0.8px; }',
        '  .footer { font-family: "Noto Sans CJK SC", sans-serif; font-size: 13px; fill: #71717A; }',
        '</style>',
        '</defs>',
        f'<rect width="{W}" height="{H}" fill="#FAF8F4"/>',
        '<text x="64" y="74" class="title">Dyad v2.0 · 轻薄并排三区全层级结构拆解图</text>',
        '<text x="64" y="106" class="subtitle">基于冻结版 OpenCASCADE B-Rep 实体与 EVT-1 v3 实板坐标 1:1 消隐投影（CPL-01 v2.0-Frozen · 103/103 零干涉 · 3 板 0 严格 DRC）</text>',
        '<rect x="64" y="122" width="388" height="24" rx="4" fill="#CCFBF1"/>',
        '<text x="76" y="139" class="badge">TRUE CAD HLR · 9.40 mm BASE + 6.15 mm SCREEN = 15.70 mm</text>',
        f'<line x1="64" y1="160" x2="{W - 64}" y2="160" stroke="#E4E0D8" stroke-width="1.2"/>',
    ]

    # Subtle vertical center axis dotted guide + subtle -X battery & +X motor alignment guides inside Base!
    u0, v_top = proj.project_point((0, 0, 196))
    _, v_bot = proj.project_point((0, 0, -90))
    ax_x = tx + u0 * scale
    svg_lines.append(
        f'<line x1="{ax_x:.1f}" y1="{ty - v_top * scale:.1f}" x2="{ax_x:.1f}" y2="{ty - v_bot * scale:.1f}" '
        f'stroke="#D6D3CD" stroke-width="1.1" stroke-dasharray="5,6"/>'
    )
    # Side-by-side 3-zone vertical drop lines between Base Top Shell (Z~45) and Base Bottom Shell (Z~-67)
    for gx, gcol in ((-12.65, "#6366F1"), (+9.50, "#DC2626")):
        gu, gv1 = proj.project_point((gx, 0, 44))
        _, gv2 = proj.project_point((gx, 0, -66))
        svg_lines.append(
            f'<line x1="{tx + gu * scale:.1f}" y1="{ty - gv1 * scale:.1f}" x2="{tx + gu * scale:.1f}" y2="{ty - gv2 * scale:.1f}" '
            f'stroke="{gcol}" stroke-width="0.9" stroke-dasharray="3,5" opacity="0.40"/>'
        )

    # Dashed separation line between Screen Pod and Wrist Base
    _, v_sep = proj.project_point((0, 0, 84.5))
    y_sep = ty - v_sep * scale
    svg_lines.append(
        f'<line x1="76" y1="{y_sep:.1f}" x2="{W - 76}" y2="{y_sep:.1f}" '
        f'stroke="#D97706" stroke-width="1.3" stroke-dasharray="8,6" opacity="0.7"/>'
    )
    svg_lines.append(
        f'<rect x="{W * 0.50 - 235:.1f}" y="{y_sep - 13:.1f}" width="470" height="26" rx="13" fill="#FEF3C7" stroke="#F59E0B" stroke-width="1"/>'
    )
    svg_lines.append(
        f'<text x="{W * 0.50:.1f}" y="{y_sep + 5:.1f}" text-anchor="middle" class="zone-txt">▲ 方案 C 屏幕子机 (6.15 mm) · 无线分体界面 · 轻薄三区腕带底座 (9.40 mm) ▼</text>'
    )

    # Draw parts bottom-to-top
    for key, tshp, dz, anc3, side, t1, t2, col in reversed(translated):
        polys = layer_polys[key]
        paths = polylines_to_svg_paths(polys, tx, ty, scale)
        sw = "1.25" if key in ("base_top", "base_bot", "screen_back", "screen_bezel") else "1.05"
        svg_lines.append(f'<g id="part-{key}" fill="none" stroke="{col}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">')
        for d in paths:
            svg_lines.append(f'  <path d="{d}"/>')
        svg_lines.append('</g>')

    # Non-overlapping label placement on left & right sides (7 left, 7 right)
    left_items, right_items = [], []
    for key, tshp, dz, anc3, side, t1, t2, col in translated:
        au, av = proj.project_point(anc3)
        px = tx + au * scale
        py = ty - av * scale
        item = {"key": key, "px": px, "py": py, "ly": py, "t1": t1, "t2": t2, "col": col}
        (left_items if side == "left" else right_items).append(item)

    def relax_y(items, min_gap=96.0, y_min=205.0, y_max=H - 125.0):
        items.sort(key=lambda it: it["py"])
        for i in range(1, len(items)):
            if items[i]["ly"] - items[i - 1]["ly"] < min_gap:
                items[i]["ly"] = items[i - 1]["ly"] + min_gap
        if items and items[-1]["ly"] > y_max:
            shift = items[-1]["ly"] - y_max
            for it in items:
                it["ly"] -= shift
        for i in range(len(items) - 2, -1, -1):
            if items[i + 1]["ly"] - items[i]["ly"] < min_gap:
                items[i]["ly"] = items[i + 1]["ly"] - min_gap
        for it in items:
            it["ly"] = max(y_min, min(y_max, it["ly"]))

    relax_y(left_items, min_gap=96.0)
    relax_y(right_items, min_gap=96.0)

    # Keep labels clear of separator badge band [y_sep - 26, y_sep + 26]
    for group in (left_items, right_items):
        for it in group:
            if abs(it["ly"] - y_sep) < 30:
                it["ly"] = y_sep - 34 if it["ly"] < y_sep else y_sep + 34

    left_x_end = 518.0
    right_x_start = 1142.0

    for it in left_items:
        px, py, ly = it["px"], it["py"], it["ly"]
        elbow_x = left_x_end + 26.0
        svg_lines.append(
            f'<polyline points="{px:.1f},{py:.1f} {elbow_x:.1f},{ly:.1f} {left_x_end:.1f},{ly:.1f}" '
            f'fill="none" stroke="#9CA3AF" stroke-width="1.15"/>'
        )
        svg_lines.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="{it["col"]}" stroke="#FAF8F4" stroke-width="1.2"/>')
        svg_lines.append(f'<text x="{left_x_end - 12:.1f}" y="{ly - 4:.1f}" text-anchor="end" class="lbl-main">{it["t1"]}</text>')
        svg_lines.append(f'<text x="{left_x_end - 12:.1f}" y="{ly + 16:.1f}" text-anchor="end" class="lbl-sub">{it["t2"]}</text>')

    for it in right_items:
        px, py, ly = it["px"], it["py"], it["ly"]
        elbow_x = right_x_start - 26.0
        svg_lines.append(
            f'<polyline points="{px:.1f},{py:.1f} {elbow_x:.1f},{ly:.1f} {right_x_start:.1f},{ly:.1f}" '
            f'fill="none" stroke="#9CA3AF" stroke-width="1.15"/>'
        )
        svg_lines.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="{it["col"]}" stroke="#FAF8F4" stroke-width="1.2"/>')
        svg_lines.append(f'<text x="{right_x_start + 12:.1f}" y="{ly - 4:.1f}" text-anchor="start" class="lbl-main">{it["t1"]}</text>')
        svg_lines.append(f'<text x="{right_x_start + 12:.1f}" y="{ly + 16:.1f}" text-anchor="start" class="lbl-sub">{it["t2"]}</text>')

    svg_lines.append(f'<line x1="64" y1="{H - 68}" x2="{W - 64}" y2="{H - 68}" stroke="#E4E0D8" stroke-width="1.2"/>')
    svg_lines.append(
        f'<text x="64" y="{H - 36}" class="footer">腕带主机：42.4 × 26.0 × 9.40 mm（含表耳 49.3 mm · 可视直壁 6.9 mm）  |  屏幕：49.8 × 29.6 × 6.15 mm  |  合体总厚：15.70 mm（比 v1.2 直薄 3.85 mm）</text>'
    )
    svg_lines.append(
        f'<text x="{W - 64}" y="{H - 36}" text-anchor="end" class="footer">Dyad-Forge · CPL-01 v2.0-Frozen</text>'
    )
    svg_lines.append('</svg>')

    svg_path = OUT_DIR / "dyad_exploded_blueprint.svg"
    png_path = OUT_DIR / "dyad_exploded_blueprint.png"
    svg_path.write_text("\n".join(svg_lines), encoding="utf-8")
    render_svg_via_chrome(svg_path, png_path, W, H)
    print(f"Saved {svg_path} & {png_path}")


# ---------------------------------------------------------------------------
# 4. Sheet 2: Slide-Rail Docking + 52.8mm Dual Charging Dock (3.0mm Strong Magnets)
# ---------------------------------------------------------------------------

def generate_mechanism_and_dock_blueprint():
    print("[2/2] Generating v2.0 Slide-Rail Docking + 52.8mm Dual Charging Dock blueprint...")
    s_bot = cq.importers.importStep(str(STEP_DIR / "EVT_base_bottom_shell.step")).val()
    s_top = cq.importers.importStep(str(STEP_DIR / "EVT_base_top_shell.step")).val()
    s_sback = cq.importers.importStep(str(STEP_DIR / "EVT_screen_back_shell_gap020.step")).val()
    s_sbez = cq.importers.importStep(str(STEP_DIR / "EVT_screen_front_bezel.step")).val()
    s_dock = cq.importers.importStep(str(STEP_DIR / "EVT_charging_dock_dual.step")).val()
    dock_pcb, dock_mags = build_chargedock_pcb_and_magnets_3d()

    base_asm = cq.Compound.makeCompound([s_bot, s_top])
    screen_asm = cq.Compound.makeCompound([s_sback, s_sbez])

    W, H = 1840, 1100
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        '<defs><style>',
        '  .title { font-family: "Noto Sans CJK SC", sans-serif; font-size: 34px; font-weight: 700; fill: #18181B; }',
        '  .sub { font-family: "Noto Sans CJK SC", sans-serif; font-size: 15.5px; fill: #71717A; }',
        '  .panel-t { font-family: "Noto Sans CJK SC", sans-serif; font-size: 20.5px; font-weight: 700; fill: #18181B; }',
        '  .panel-s { font-family: "Noto Sans CJK SC", sans-serif; font-size: 14px; fill: #52525B; }',
        '  .note { font-family: "Noto Sans CJK SC", sans-serif; font-size: 14px; font-weight: 600; fill: #B45309; }',
        '  .lbl { font-family: "Noto Sans CJK SC", sans-serif; font-size: 14.5px; font-weight: 600; fill: #18181B; }',
        '  .lbl2 { font-family: "Noto Sans CJK SC", sans-serif; font-size: 12.5px; fill: #52525B; }',
        '</style>',
        '<marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">',
        '  <path d="M 0 1 L 10 5 L 0 9 z" fill="#D97706"/>',
        '</marker></defs>',
        f'<rect width="{W}" height="{H}" fill="#FAF8F4"/>',
        '<text x="64" y="66" class="title">Dyad v2.0 · 隐藏式燕尾滑轨对接 &amp; 52.8 mm 双位磁吸充电座</text>',
        '<text x="64" y="96" class="sub">1:1 OpenCASCADE HLR 工程投影 — 9.40 mm 轻薄底座 + 6.15 mm 方案 C 屏幕（合体 15.70 mm）+ 8× 3.0 mm 非对称强磁充电座（复用 ChargeDock v2）</text>',
        f'<line x1="64" y1="118" x2="{W - 64}" y2="118" stroke="#E4E0D8" stroke-width="1.2"/>',
        f'<line x1="{W // 2}" y1="142" x2="{W // 2}" y2="{H - 52}" stroke="#E4E0D8" stroke-width="1.2" stroke-dasharray="6,6"/>',
    ]

    # --- Panel 1 (Left): Sliding screen onto slim v2.0 wrist base along X rail ---
    proj1 = HLRProjector2D((-1.35, -1.75, 1.05))
    scr_slide = translate_shape(screen_asm, dx=-68.0, dy=0.0, dz=0.0)
    slide_base_p = proj1.project_compound(base_asm)
    slide_scr_p = proj1.project_compound(scr_slide)

    docked_asm = cq.Compound.makeCompound([s_bot, s_top, s_sback, s_sbez])
    docked_p = proj1.project_compound(docked_asm)

    svg.append('<text x="64" y="166" class="panel-t">A. 隐藏式 30° 燕尾滑轨拆装（0.20 mm 滑配 · 方案 C 全遮表耳）</text>')
    svg.append('<text x="64" y="192" class="panel-s">49.8 mm 屏幕沿 42.4 mm 底座滑轨滑入，4× 1.0mm N52 磁铁自动居中，波珠落入 Z=4.55 mm 凹坑咔哒锁止</text>')

    sc1 = 5.05
    tx1, ty1 = 602.0, 412.0
    svg.append('<g fill="none" stroke="#1F2937" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(slide_base_p, tx1, ty1, sc1):
        svg.append(f'  <path d="{d}"/>')
    svg.append('</g>')
    svg.append('<g fill="none" stroke="#0F766E" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(slide_scr_p, tx1, ty1, sc1):
        svg.append(f'  <path d="{d}"/>')
    svg.append('</g>')

    p_a1 = proj1.project_point((-60.0, 0.0, 27.0))
    p_a2 = proj1.project_point((-10.0, 0.0, 27.0))
    ax1, ay1 = tx1 + p_a1[0] * sc1, ty1 - p_a1[1] * sc1
    ax2, ay2 = tx1 + p_a2[0] * sc1, ty1 - p_a2[1] * sc1
    svg.append(
        f'<line x1="{ax1:.1f}" y1="{ay1:.1f}" x2="{ax2:.1f}" y2="{ay2:.1f}" '
        f'stroke="#D97706" stroke-width="2.4" marker-end="url(#arr)"/>'
    )
    svg.append(f'<text x="{(ax1 + ax2) / 2.0:.1f}" y="{min(ay1, ay2) - 14:.1f}" text-anchor="middle" class="note">沿隐藏 30° 燕尾滑轨滑入对接</text>')
    svg.append('<text x="68" y="555" class="lbl">① 分离态：9.40 mm 轻薄三区无屏腕带独立全天候采集</text>')
    svg.append('<text x="68" y="577" class="lbl2">30° 亲肤收腰（可视直壁 6.9 mm）· 501420+PCM 独立电池仓 · +Y 侧壁微光状态灯</text>')

    tx2, ty2 = 455.0, 815.0
    svg.append('<g fill="none" stroke="#18181B" stroke-width="1.25" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(docked_p, tx2, ty2, 6.7):
        svg.append(f'  <path d="{d}"/>')
    svg.append('</g>')
    svg.append('<text x="68" y="982" class="lbl">② 合体态：49.8 mm 屏幕完全遮覆 49.3 mm 底座表耳 · 整机直薄至 15.70 mm</text>')
    svg.append('<text x="68" y="1004" class="lbl2">比 v1.2 薄 3.85 mm，燕尾滑轨隐藏于裙边内侧（外观零外露卡扣），BLE 5.3 实时同步</text>')

    # --- Panel 2 (Right): 52.8mm Dual Charging Dock Exploded (with 8x 3.0mm Asymmetric N52 Magnets!) ---
    svg.append(f'<text x="{W // 2 + 46}" y="166" class="panel-t">B. 52.8 mm 双位磁吸充电座 &amp; ChargeDock v2 零改板复用</text>')
    svg.append(f'<text x="{W // 2 + 46}" y="192" class="panel-s">左工位（9.4mm 底座倒扣，+Y 状态灯露出 +1.15mm）· 右工位（49.8mm 屏幕落槽）· 8× 3.0mm 非对称强磁</text>')

    proj2 = HLRProjector2D((-1.15, -1.85, 1.15))

    # Generous vertical explosion so zero parts touch and all right-margin callouts sit on pure white paper!
    base_oriented = (
        cq.Shape(base_asm.wrapped)
        .rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 180.0)
        .rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 90.0)
        .translate(cq.Vector(-21.5, 0.0, 62.0))
    )
    scr_oriented = (
        cq.Shape(screen_asm.wrapped)
        .rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 90.0)
        .translate(cq.Vector(21.5, 0.0, 46.0))
    )
    dock_shell_p = proj2.project_compound(s_dock)
    dock_mags_exp = translate_shape(dock_mags, dx=0.0, dy=0.0, dz=-32.0)
    dock_pcb_exp = translate_shape(dock_pcb, dx=0.0, dy=0.0, dz=-66.0)

    p_bhover = proj2.project_compound(base_oriented)
    p_shover = proj2.project_compound(scr_oriented)
    p_dmags = proj2.project_compound(dock_mags_exp)
    p_dpcb = proj2.project_compound(dock_pcb_exp)

    sc2 = 3.85
    tx3, ty3 = W * 0.670, 585.0

    for polys, col, sw in (
        (p_dpcb, "#047857", "1.15"),
        (p_dmags, "#B45309", "1.20"),
        (dock_shell_p, "#1F2937", "1.25"),
        (p_bhover, "#334155", "1.15"),
        (p_shover, "#0F766E", "1.15"),
    ):
        svg.append(f'<g fill="none" stroke="{col}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">')
        for d in polylines_to_svg_paths(polys, tx3, ty3, sc2):
            svg.append(f'  <path d="{d}"/>')
        svg.append('</g>')

    for bx, z_start in ((-21.5, 48), (21.5, 47)):
        g1 = proj2.project_point((bx, 0, z_start))
        g2 = proj2.project_point((bx, 0, 17))
        svg.append(
            f'<line x1="{tx3 + g1[0]*sc2:.1f}" y1="{ty3 - g1[1]*sc2:.1f}" '
            f'x2="{tx3 + g2[0]*sc2:.1f}" y2="{ty3 - g2[1]*sc2:.1f}" '
            f'stroke="#D97706" stroke-width="1.5" stroke-dasharray="4,4" marker-end="url(#arr)"/>'
        )

    # All 5 callouts placed cleanly in blank margins with zero text-crossing leader lines!
    dock_callouts = [
        ((-32.0, -5.0, 57.0), (W // 2 + 46, 252), "start", "below", "左工位：9.4mm 底座倒扣磁吸落座", "3-Pin 触点朝下接弹簧针 · +Y 状态灯露于座顶 +1.15mm 可见", "#334155"),
        ((32.0, 12.0, 57.0), (W - 46, 252), "end", "below", "右工位：49.8mm 屏幕正面朝上落槽", "裙边精准落入深槽 · 充电同步显示桌面实时数据", "#0F766E"),
        ((46.0, -14.0, 8.0), (W - 46, 560), "end", "left_of_text", "PA12 双位磁吸充电座外壳", "92.0 × 52.8 × 16.0 mm · 0.50mm 蒙皮 · 工位距 43.0mm", "#1F2937"),
        ((31.0, -10.5, -21.0), (W - 46, 755), "end", "left_of_text", "8× 非对称 5.0×3.0×3.0 mm N52 强磁", "底部直通插入 · 0.69 kgf 吸力稳压弹簧针", "#B45309"),
        ((-40.0, -10.0, -64.0), (W // 2 + 46, 1018), "start", "above", "ChargeDock v2 充电座主板（100% 零改板复用 · 0 DRC）", "80×26×1.6 mm · 后置 6P Type-C + 500mA PPTC + SMF5.0A + 双 3-Pin YTC1P (H=10.5mm)", "#047857"),
    ]
    for pt3, (lx, ly), anchor, style, t1, t2, col in dock_callouts:
        u, v = proj2.project_point(pt3)
        px, py = tx3 + u * sc2, ty3 - v * sc2
        if style == "left_of_text":
            # End leader cleanly to the LEFT of the right-aligned text block (zero line through text!)
            text_left = lx - 332.0
            elbow_x = text_left - 22.0
            svg.append(f'<polyline points="{px:.1f},{py:.1f} {elbow_x:.1f},{ly:.1f} {text_left:.1f},{ly:.1f}" fill="none" stroke="#9CA3AF" stroke-width="1.15"/>')
            svg.append(f'<text x="{lx:.1f}" y="{ly - 4:.1f}" text-anchor="end" class="lbl">{t1}</text>')
            svg.append(f'<text x="{lx:.1f}" y="{ly + 15:.1f}" text-anchor="end" class="lbl2">{t2}</text>')
        elif style == "below":
            # Attach leader cleanly BELOW subtitle with subtle underline shelf
            shelf_y = ly + 22.0
            shelf_x = lx + 90.0 if anchor == "start" else lx - 90.0
            svg.append(f'<polyline points="{px:.1f},{py:.1f} {shelf_x:.1f},{shelf_y:.1f} {lx:.1f},{shelf_y:.1f}" fill="none" stroke="#9CA3AF" stroke-width="1.15"/>')
            svg.append(f'<text x="{lx:.1f}" y="{ly - 6:.1f}" text-anchor="{anchor}" class="lbl">{t1}</text>')
            svg.append(f'<text x="{lx:.1f}" y="{ly + 13:.1f}" text-anchor="{anchor}" class="lbl2">{t2}</text>')
        else:  # "above"
            shelf_y = ly - 26.0
            shelf_x = lx + 110.0
            svg.append(f'<polyline points="{px:.1f},{py:.1f} {shelf_x:.1f},{shelf_y:.1f} {lx:.1f},{shelf_y:.1f}" fill="none" stroke="#9CA3AF" stroke-width="1.15"/>')
            svg.append(f'<text x="{lx:.1f}" y="{ly - 8:.1f}" text-anchor="{anchor}" class="lbl">{t1}</text>')
            svg.append(f'<text x="{lx:.1f}" y="{ly + 12:.1f}" text-anchor="{anchor}" class="lbl2">{t2}</text>')
        svg.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="{col}" stroke="#FAF8F4" stroke-width="1.2"/>')

    svg.append('</svg>')
    svg_path = OUT_DIR / "dyad_mechanism_dock_blueprint.svg"
    png_path = OUT_DIR / "dyad_mechanism_dock_blueprint.png"
    svg_path.write_text("\n".join(svg), encoding="utf-8")
    render_svg_via_chrome(svg_path, png_path, W, H)
    print(f"Saved {svg_path} & {png_path}")


if __name__ == "__main__":
    generate_exploded_blueprint()
    generate_mechanism_and_dock_blueprint()
    print("ALL v2.0 CAD BLUEPRINTS COMPLETE!")
