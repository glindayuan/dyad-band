#!/usr/bin/env python3
"""
Dyad Band v2.2 (Architecture 1 · ECR-002) True-to-CAD HLR Exploded View & Mechanism/Dock Blueprint Generator.

Directly projects real OpenCASCADE v2.2 STEP solids (Base v2.2-WHOOP 8.70 mm pure-flat top + integrated baffle,
Screen v2.2 Plan I 2.81 mm shallow lip + 4x D2.0x3.0 plungers, EVT_screen_flat_back_cover,
EVT_screen_desk_stand_45deg, ChargeDock v2.2 55.82 cm3, and all 4 zero-change PCBs) via OCP HLRBRep
into crisp vector SVGs and renders 2x high-DPI PNGs via headless Chrome with Noto Sans CJK SC typography:
  - mechanical/previews/dyad_exploded_blueprint.png (.svg)
  - mechanical/previews/dyad_mechanism_dock_blueprint.png (.svg)
"""

import json
import math
import subprocess
import sys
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_splitband_cad as cad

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


def box_at(cx, cy, z0, lx, ly, lz, fillet_r=0.0):
    wp = cq.Workplane("XY").workplane(offset=z0).center(cx, cy).rect(lx, ly).extrude(lz)
    if fillet_r > 0:
        wp = wp.edges("|Z").fillet(min(fillet_r, min(lx, ly) * 0.45))
    return wp


def cyl_at(cx, cy, z0, dia, h):
    return cq.Workplane("XY").workplane(offset=z0).center(cx, cy).circle(dia / 2.0).extrude(h)


def build_base_main_pcb_3d():
    p = PARAMS["base"]["main_pcb"]
    lx, ly, th = p["len_x"], p["wid_y"], p["thick_z"]
    x0, x1 = p["x_min"], p["x_max"]
    y0, y1 = p["y_min"], p["y_max"]
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    z0, z_top = p["z_min"], p["z_max"]

    board = box_at(cx, cy, z0, lx, ly, th, fillet_r=0.6)
    for sx, sy in PARAMS["base"]["screws_m14"]["centers_xy"]:
        board = board.cut(cyl_at(sx, sy, z0 - 0.5, PARAMS["base"]["screws_m14"]["pcb_keepout_dia"], th + 1.0))

    comp_specs = {
        "U1": None,
        "U2": (2.9, 1.6, 1.05), "U3": (2.9, 1.6, 1.05), "U4": (3.0, 2.5, 0.85),
        "U5": (2.5, 2.0, 0.95), "U6": (4.9, 3.9, 1.50), "U7": (2.9, 1.4, 1.00),
        "J3": (5.5, 3.6, 1.00), "Y1": (3.2, 1.5, 0.80), "D1": (3.5, 1.8, 1.00),
        "D2": (1.7, 1.25, 0.80), "Q1": (2.9, 1.4, 1.00), "LED1": (1.6, 0.8, 0.80),
        "J2": (2.6, 1.6, 0.25),
    }
    solids = [board.val()]
    e73 = PARAMS["base"]["e73_module"]
    ex, ey = e73["center_xy"]
    solids.append(box_at(ex, ey, z_top, e73["len_x"], e73["wid_y"], 0.75).val())
    solids.append(box_at(ex - 2.3, ey, z_top + 0.75, 11.8, 11.2, 2.10, fillet_r=0.35).val())
    solids.append(box_at(ex + 6.4, ey, z_top + 0.75, 3.6, 10.6, 0.45).val())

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
    o = PARAMS["base"]["optical_subboard"]
    lx, ly, th = o["len_x"], o["wid_y"], o["thick_z"]
    x0, y0 = o["x_min"], o["y_min"]
    ocx, ocy = o["center_xy"]
    z0, z_top = o["z_min"], o["z_max"]
    board = box_at(ocx, ocy, z0, lx, ly, th, fillet_r=0.45)
    slot = box_at(ocx, o["thermal_slot_y"], z0 - 0.5, o["thermal_slot_l"], o["thermal_slot_w"], th + 1.0, fillet_r=0.35)
    board = board.cut(slot)
    solids = [board.val()]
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


def build_base_hw_v22():
    m = PARAMS["base"]["motor_0827"]
    motor = cyl_at(m["center_xy"][0], m["center_xy"][1], m["z_min"], m["dia"], m["thick_z"])
    b = PARAMS["base"]["battery_501420"]
    bx, by = b["center_xy"]
    batt_body = box_at(bx, by - 1.25, b["z_min"], b["len_x"], 20.0, b["thick_z"], fillet_r=0.8)
    batt_pcm = box_at(bx, by + 10.0, b["z_min"] + 0.9, b["len_x"] - 1.2, 2.5, 3.2, fillet_r=0.3)
    batt_comp = cq.Compound.makeCompound([batt_body.val(), batt_pcm.val()])

    # Top 4 docking magnets (checkerboard, Z=7.10..8.10)
    mag_cfg = PARAMS["base"]["magnets"]
    mx, my, mz = mag_cfg["size"]
    top_mags = [box_at(cx, cy, mag_cfg["z_min"], mx, my, mz, fillet_r=0.22).val() for cx, cy in mag_cfg["centers_xy"]]

    # Bottom A-4.0 contacts P1/P2/P3 + M1/M2 dipole magnets
    cm_cfg = PARAMS["base"]["charge_magnets_bottom"]
    bot_mags = [box_at(cx, cy, cm_cfg["z_min"], cm_cfg["size"][0], cm_cfg["size"][1], cm_cfg["size"][2], fillet_r=0.22).val() for cx, cy in cm_cfg["centers_xy"]]
    c3 = PARAMS["base"]["contacts_a40"]
    bot_pins = [cyl_at(cx, cy, c3["z_min"], c3["dia"], c3["p1_max_assembly_z"] - c3["z_min"]).val() for cx, cy in c3["centers_xy"]]
    bot_a40_comp = cq.Compound.makeCompound(bot_mags + bot_pins)

    lug = PARAMS["base"]["whoop_lug"]
    whoop_pins = [
        cq.Solid.makeCylinder(
            lug["pin_dia"] / 2.0, lug["pin_len_y"],
            cq.Vector(sx * lug["pin_x"], -lug["pin_len_y"] / 2.0, lug["pin_z"]), cq.Vector(0, 1, 0),
        )
        for sx in (-1.0, +1.0)
    ]
    screws = []
    for sx, sy in PARAMS["base"]["screws_m14"]["centers_xy"]:
        screws.append(cyl_at(sx, sy, -0.5, 2.5, 0.7).val())
        screws.append(cyl_at(sx, sy, 0.2, 1.3, 4.6).val())
    ow = PARAMS["base"]["optical_window"]
    screws.append(cyl_at(ow["center_xy"][0], ow["center_xy"][1], -0.25, ow["lens_dia"], 0.65).val())
    return (
        motor.val(), batt_comp,
        cq.Compound.makeCompound(top_mags), bot_a40_comp,
        cq.Compound.makeCompound(screws), cq.Compound.makeCompound(whoop_pins),
    )


def build_screen_v22_internals_compounds():
    p_base, p_scr, p_dock, p_acc = PARAMS["base"], PARAMS["screen"], PARAMS["dock"], PARAMS["accessories"]
    internals = cad.build_internal_reference_solids(p_base, p_scr, p_dock, p_acc)

    amoled_grp = cq.Compound.makeCompound([
        internals["screen_amoled_185"].val(),
        internals["screen_als_lightpipe"].val(),
    ])
    pcb_grp = cq.Compound.makeCompound([
        internals["screen_pcb"].val(),
        internals["screen_sf32lb52"].val(),
        internals["screen_hall_tmag5273"].val(),
        internals["screen_als_ltr329"].val(),
        internals["screen_mic_spu0410"].val(),
        internals["screen_crown_ec06"].val(),
        internals["screen_side_switch"].val(),
    ])
    power_audio_grp = cq.Compound.makeCompound([
        internals["screen_battery_502030"].val(),
        internals["screen_speaker_1506"].val(),
        internals["screen_motor_0827"].val(),
    ])
    mags_and_hall = cq.Compound.makeCompound([
        internals["screen_magnets"].val(),
        internals["screen_hall_trigger_magnets"].val(),
    ])

    # 4x D2.0x3.0 mm plungers exploded slightly outward along +/-Y at X=0.0, +5.5, Z=7.75 mm
    pl = p_scr["plunger"]
    plungers = []
    for sign in (+1.0, -1.0):
        for px in pl["xs"]:
            y_start = sign * (16.58 + 2.8)
            p_cyl = (
                cq.Workplane("XZ")
                .workplane(offset=y_start)
                .center(px, pl["z_rel_base"])
                .circle(pl["body_dia"] / 2.0)
                .extrude(sign * pl["body_len"])
                .val()
            )
            plungers.append(p_cyl)
    return amoled_grp, pcb_grp, power_audio_grp, mags_and_hall, cq.Compound.makeCompound(plungers), internals


def build_chargedock_pcb_and_magnets_3d():
    dk = PARAMS["dock"]
    z0, z_top = dk["pcb_z_min"], dk["pcb_z_max"]
    solids = [box_at(0, 0, z0, dk["pcb_len_x"], dk["pcb_wid_y"], dk["pcb_thick_z"], fillet_r=1.0).val()]
    solids.append(box_at(0, dk["pcb_wid_y"] / 2.0 - 3.6, z_top, 9.0, 7.3, 3.2, fillet_r=0.8).val())
    solids.append(box_at(0, 2.0, z_top, 2.0, 1.3, 0.8).val())
    solids.append(box_at(0, -1.5, z_top, 3.5, 1.8, 1.0).val())
    for bay_x in (dk["base_bay_pogo_center_xy"][0], dk["screen_bay_center_xy"][0]):
        for dy in (-4.0, 0.0, 4.0):
            solids.append(cyl_at(bay_x, dy, z_top, 2.0, 0.6).val())
            solids.append(cyl_at(bay_x, dy, z_top + 0.6, 1.5, 8.4).val())
            solids.append(cyl_at(bay_x, dy, z_top + 9.0, 0.9, 1.5).val())
    lm = dk["left_bay_magnets"]
    rm = dk["right_bay_magnets"]
    sx_d = dk["screen_bay_center_xy"][0]
    m_solids = [
        box_at(m_xy[0], m_xy[1], lm["z_min"], lm["size"][0], lm["size"][1], lm["size"][2], fillet_r=0.25).val()
        for m_xy in (lm["m1_prime_xy"], lm["m2_prime_xy"])
    ] + [
        box_at(sx_d + ox_m, oy_m, rm["z_min"], rm["size"][0], rm["size"][1], rm["size"][2], fillet_r=0.25).val()
        for ox_m, oy_m in rm["offsets_xy"]
    ]
    return cq.Compound.makeCompound(solids), cq.Compound.makeCompound(m_solids)


class HLRProjector2D:
    def __init__(self, view_dir):
        vd = np.array(view_dir, dtype=float)
        vd = vd / np.linalg.norm(vd)
        up = np.array([0.0, 0.0, 1.0], dtype=float)
        x_axis = np.cross(up, vd)
        x_axis = x_axis / np.linalg.norm(x_axis)
        y_axis = np.cross(vd, x_axis)
        y_axis = y_axis / np.linalg.norm(y_axis)
        self.vd, self.x_axis, self.y_axis = vd, x_axis, y_axis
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
                    discr = GCPnts_QuasiUniformDeflection(curve, 0.05)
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
    return [
        " ".join(f"{'M' if i == 0 else 'L'}{tx + u * scale:.2f},{ty - v * scale:.2f}" for i, (u, v) in enumerate(pts))
        for pts in polylines
    ]


def render_svg_via_chrome(svg_path: Path, png_path: Path, width: int, height: int):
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
        "google-chrome", "--headless=new", "--disable-gpu", "--no-sandbox",
        "--hide-scrollbars", f"--window-size={width},{height}",
        "--force-device-scale-factor=2", f"--screenshot={png_path}", html_path.as_uri(),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    html_path.unlink(missing_ok=True)


def generate_exploded_blueprint():
    print("[1/2] Loading Arch 1 v2.2 STEP solids for HLR Exploded Blueprint...")
    s_bot = cq.importers.importStep(str(STEP_DIR / "EVT_base_bottom_shell.step")).val()
    s_top = cq.importers.importStep(str(STEP_DIR / "EVT_base_top_shell.step")).val()
    s_sback = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_back_shell.step")).val()
    s_sbez = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_front_bezel.step")).val()
    s_crown = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_crown_cap.step")).val()
    s_btn = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_side_button.step")).val()
    s_cover = cq.importers.importStep(str(STEP_DIR / "EVT_screen_flat_back_cover.step")).val()
    s_stand = cq.importers.importStep(str(STEP_DIR / "EVT_screen_desk_stand_45deg.step")).val()

    base_main = build_base_main_pcb_3d()
    optsub = build_optsub_pcb_3d()
    motor, batt, top_mags, bot_a40, fasteners, whoop_pins = build_base_hw_v22()
    amoled_grp, scr_pcb_grp, scr_pa_grp, scr_mags_hall, scr_plungers, internals = build_screen_v22_internals_compounds()

    s_sback_full = cq.Compound.makeCompound([s_sback, s_crown, s_btn, scr_plungers])
    s_top_full = cq.Compound.makeCompound([s_top, whoop_pins])
    s_opt_mot = cq.Compound.makeCompound([optsub, motor])
    s_bot_full = cq.Compound.makeCompound([s_bot, translate_shape(fasteners, 0, 0, -10.0)])

    layers = [
        ("screen_bezel", s_sbez, 206.0, (24.5, 0.0, 17.5), "right",
         "Screen v2.2 前框 · 12点 ALS 导光孔 & 拾音通道",
         "49.8×40.0 mm PA12 · 1.80 mm 沉装槽（0.10 mm 防刮唇）· -X/-Y 无金属暗扣", "#1F2937"),
        ("amoled", amoled_grp, 185.0, (-20.7, 0.0, 17.0), "left",
         "1.85\" AMOLED（ZC-A1D85W-010）+ Ø1.5 PMMA 导光柱",
         "41.5×35.1×1.70 mm · 390×450 322PPI · (-22.2,0) 采光柱直通 ALS 漏斗", "#0F766E"),
        ("screen_pcb", scr_pcb_grp, 158.0, (-18.0, -8.0, 14.0), "left",
         "【零改动 PCB】Screen v2 L 型 4 层主板 + SF32 + EC06",
         "45.3×35.8×0.80 mm DXF 字节零变 · -Y 蓝牙净空 · TMAG5273 + 硅麦 + ALS", "#1D4ED8"),
        ("screen_pa", scr_pa_grp, 134.0, (18.0, 0.0, 13.5), "right",
         "502030 250 mAh 全深电池 + 1506 喇叭 + 0827 马达",
         "5.2×21×32.5 mm 电池 + 6 点 3.5 mm 密封音腔 1506 喇叭 + (-18.6,+14) 马达", "#7C3AED"),
        ("screen_back", s_sback_full, 106.0, (22.0, 16.0, 11.0), "right",
         "Screen v2.2 极浅肩轨背壳（2.81 mm 去拱桥 -61%）+ 4× 波珠",
         "4× Ø2.0×3.0 波珠（Ø1.96 孔 @ X=0/+5.5 避 -Y BLE）· 唇底 Z=5.97 (+0.82 露 LED1)", "#1F2937"),
        ("screen_hw", scr_mags_hall, 82.0, (-10.5, -8.5, 9.5), "left",
         "4× 5×3×1.5 mm 棋盘磁 + 新增 2× 3×2×1.0 mm 霍尔触发磁",
         "180° 棋盘极性（S@--/++, N@-+/-+）+ (0,±8.5) 双 N↓ 磁（距电池 ≥0.55 mm）", "#B45309"),
        # --- Detachable shoulder rail interface gap ---
        ("base_top_mags", top_mags, 50.0, (-10.5, -8.5, 7.6), "left",
         "底座顶面 4× 5×3×1.0 mm 棋盘合体磁（Z = 7.10~8.10 mm）",
         "顶部保留 0.60 mm 实壁 · 距上肩滑槽根部 1.91 mm · 180° 轴对称棋盘极性", "#B45309"),
        ("base_top", s_top_full, 30.0, (24.0, -12.0, 6.0), "right",
         "Base v2.2-WHOOP 纯平顶上壳（H = 8.70 mm）+ 一体表耳",
         "100% 封闭纯平顶（E73 顶壁 0.82 mm）· Z=6.5~7.8 上肩槽（深 1.0/壁 1.91）· 3 坑 0/±5.5", "#1F2937"),
        ("base_main", base_main, 9.0, (19.5, 0.0, 5.0), "right",
         "【零改动 PCB】+X 区：Base_Main v3 单面四层主板",
         "25.0×21.0×0.80 mm DXF 字节零变 · E73 + LED1(+5.5,+9.5) + M1.4×5 盲孔至 Z=6.30", "#047857"),
        ("battery", batt, -10.0, (-19.6, 0.0, 3.2), "left",
         "-X 全深电池仓：501420+PCM（顶距磁铁 1.15 mm）",
         "5.0×14×22.5 mm（95–135 mAh）· 限高 Z≤6.02 完整让出上肩 1.91 mm 实壁", "#4338CA"),
        ("opt_mot", s_opt_mot, -30.0, (9.75, -4.8, 2.4), "right",
         "【零改动 PCB】Base_OptSub v3 + 0827 马达新位 (+9.75,-4.80)",
         "10.2×14.0 mm 沉金子板（字节零变）· 0827/0820 Ø8.20 mm 槽避开底充 M2/BLE", "#047857"),
        ("bot_a40", bot_a40, -50.0, (7.8, 5.2, 1.0), "left",
         "底面 A-4.0 镀金触点 (+3.8/+7.8/+11.8,+5.2) + M1/M2 双磁",
         "4.00 mm 精确间距（0.15 mm 沉台 · P1≤1.65 / P2,P3 4.05 净空）· M1 N↓/M2 S↓ (0.45mm)", "#D97706"),
        ("base_bot", s_bot_full, -72.0, (0.0, 0.0, 1.96), "right",
         "亲肤底壳（一体融合 EM7028 遮光挡墙 comp=1）+ 4×M1.4×5",
         "Ø7.50 融合挡墙（芯片隙 0.40 / 最薄壁 0.98 mm）· Ø2.80×1.00 平底沉台 · TMP117 窗", "#1F2937"),
    ]

    proj = HLRProjector2D((-1.20, -1.75, 1.02))
    translated, all_u, all_v, layer_polys = [], [], [], {}
    for key, shp, dz, anc, side, t1, t2, col in layers:
        tshp = translate_shape(shp, 0, 0, dz)
        translated.append((key, tshp, dz, (anc[0], anc[1], anc[2] + dz), side, t1, t2, col))
        print(f"  HLR projecting {key}...")
        polys = proj.project_compound(tshp)
        layer_polys[key] = polys
        for pts in polys:
            for u, v in pts:
                all_u.append(u); all_v.append(v)

    # Also HLR project the 2 new ME-HC-1 accessories for sleek bottom ecosystem cards!
    print("  HLR projecting ME-HC-1 accessories (flat back cover + 45-deg desk stand)...")
    cover_comp = cq.Compound.makeCompound([s_cover, translate_shape(internals["flat_cover_magnets_2x"].val(), 0, 0, 6.0)])
    stand_comp = cq.Compound.makeCompound([s_stand, internals["desk_stand_magnets_2x"].val()])
    proj_acc = HLRProjector2D((-1.15, -1.70, 1.05))
    cover_polys = proj_acc.project_compound(cover_comp)
    stand_polys = proj_acc.project_compound(stand_comp)

    u_min, u_max, v_min, v_max = min(all_u), max(all_u), min(all_v), max(all_v)
    u_mid, v_mid = (u_min + u_max) / 2.0, (v_min + v_max) / 2.0
    W, H = 1760, 2460
    margin_top, margin_bot = 175, 315  # reserve bottom 240px for 2 crisp ME-HC-1 accessory inset cards!
    avail_h = H - margin_top - margin_bot
    scale = min(avail_h / (v_max - v_min), 560.0 / (u_max - u_min))
    tx = W * 0.50 - u_mid * scale
    ty = margin_top + avail_h / 2.0 + v_mid * scale

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        '<defs><style>',
        '  .title { font-family: "Noto Sans CJK SC", sans-serif; font-size: 35px; font-weight: 700; fill: #18181B; }',
        '  .subtitle { font-family: "Noto Sans CJK SC", sans-serif; font-size: 15.5px; fill: #71717A; }',
        '  .badge { font-family: "Noto Sans Mono CJK SC", monospace; font-size: 12.5px; font-weight: 600; fill: #0F766E; }',
        '  .lbl-main { font-family: "Noto Sans CJK SC", sans-serif; font-size: 15.2px; font-weight: 600; fill: #18181B; }',
        '  .lbl-sub { font-family: "Noto Sans CJK SC", sans-serif; font-size: 12.0px; fill: #52525B; }',
        '  .zone-txt { font-family: "Noto Sans CJK SC", sans-serif; font-size: 13.5px; font-weight: 600; fill: #B45309; }',
        '  .card-t { font-family: "Noto Sans CJK SC", sans-serif; font-size: 16.5px; font-weight: 700; fill: #0F172A; }',
        '  .card-s { font-family: "Noto Sans CJK SC", sans-serif; font-size: 12.8px; fill: #475569; }',
        '  .footer { font-family: "Noto Sans CJK SC", sans-serif; font-size: 13px; fill: #71717A; }',
        '</style></defs>',
        f'<rect width="{W}" height="{H}" fill="#FAF8F4"/>',
        '<text x="64" y="68" class="title">Dyad Band v2.2（架构 1 · ECR-002）全层级 1:1 爆炸分解工程蓝图</text>',
        '<text x="64" y="100" class="subtitle">WHOOP 8.70 mm 纯平顶底座 + 底充 A-4.0 + 方案 I 2.81 mm 去拱桥浅唇 Screen v2.2 + 双 ME-HC-1 配件（215/215 全绿 · 4 PCB DXF 零变动）</text>',
        '<rect x="64" y="116" width="668" height="24" rx="4" fill="#CCFBF1"/>',
        '<text x="76" y="133" class="badge">ARCH 1 v2.2: BASE 8.70 mm + SCREEN 9.40 mm (H_drop 2.81 mm) = 18.18 mm DOCKED</text>',
        f'<line x1="64" y1="154" x2="{W - 64}" y2="154" stroke="#E4E0D8" stroke-width="1.2"/>',
    ]

    u0, v_top = proj.project_point((0, 0, 228))
    _, v_bot = proj.project_point((0, 0, -88))
    ax_x = tx + u0 * scale
    svg_lines.append(
        f'<line x1="{ax_x:.1f}" y1="{ty - v_top * scale:.1f}" x2="{ax_x:.1f}" y2="{ty - v_bot * scale:.1f}" '
        f'stroke="#D6D3CD" stroke-width="1.1" stroke-dasharray="5,6"/>'
    )

    _, v_sep = proj.project_point((0, 0, 74.0))
    y_sep = ty - v_sep * scale
    svg_lines.append(f'<line x1="76" y1="{y_sep:.1f}" x2="{W - 76}" y2="{y_sep:.1f}" stroke="#D97706" stroke-width="1.3" stroke-dasharray="8,6" opacity="0.7"/>')
    svg_lines.append(f'<rect x="{W * 0.50 - 305:.1f}" y="{y_sep - 13:.1f}" width="610" height="26" rx="13" fill="#FEF3C7" stroke="#F59E0B" stroke-width="1"/>')
    svg_lines.append(f'<text x="{W * 0.50:.1f}" y="{y_sep + 5:.1f}" text-anchor="middle" class="zone-txt">▲ Screen v2.2（2.81 mm 浅唇 · 4×Ø2.0×3.0 波珠）· 90° 上肩滑轨界面 · WHOOP 纯平底座 (8.70 mm) ▼</text>')

    for key, tshp, dz, anc3, side, t1, t2, col in reversed(translated):
        paths = polylines_to_svg_paths(layer_polys[key], tx, ty, scale)
        sw = "1.25" if key in ("base_top", "base_bot", "screen_back", "screen_bezel") else "1.05"
        svg_lines.append(f'<g id="part-{key}" fill="none" stroke="{col}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">')
        for d in paths:
            svg_lines.append(f'  <path d="{d}"/>')
        svg_lines.append('</g>')

    left_items, right_items = [], []
    for key, tshp, dz, anc3, side, t1, t2, col in translated:
        au, av = proj.project_point(anc3)
        item = {"key": key, "px": tx + au * scale, "py": ty - av * scale, "ly": ty - av * scale, "t1": t1, "t2": t2, "col": col}
        (left_items if side == "left" else right_items).append(item)

    def relax_y(items, min_gap=112.0, y_min=200.0, y_max=H - 340.0):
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

    relax_y(left_items, min_gap=112.0)
    relax_y(right_items, min_gap=112.0)
    for group in (left_items, right_items):
        for it in group:
            if abs(it["ly"] - y_sep) < 34:
                it["ly"] = y_sep - 38 if it["ly"] < y_sep else y_sep + 38

    left_x_end, right_x_start = 548.0, 1212.0
    for it in left_items:
        px, py, ly = it["px"], it["py"], it["ly"]
        svg_lines.append(f'<polyline points="{px:.1f},{py:.1f} {left_x_end + 26:.1f},{ly:.1f} {left_x_end:.1f},{ly:.1f}" fill="none" stroke="#9CA3AF" stroke-width="1.15"/>')
        svg_lines.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="{it["col"]}" stroke="#FAF8F4" stroke-width="1.2"/>')
        svg_lines.append(f'<text x="{left_x_end - 12:.1f}" y="{ly - 4:.1f}" text-anchor="end" class="lbl-main">{it["t1"]}</text>')
        svg_lines.append(f'<text x="{left_x_end - 12:.1f}" y="{ly + 16:.1f}" text-anchor="end" class="lbl-sub">{it["t2"]}</text>')
    for it in right_items:
        px, py, ly = it["px"], it["py"], it["ly"]
        svg_lines.append(f'<polyline points="{px:.1f},{py:.1f} {right_x_start - 26:.1f},{ly:.1f} {right_x_start:.1f},{ly:.1f}" fill="none" stroke="#9CA3AF" stroke-width="1.15"/>')
        svg_lines.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="{it["col"]}" stroke="#FAF8F4" stroke-width="1.2"/>')
        svg_lines.append(f'<text x="{right_x_start + 12:.1f}" y="{ly - 4:.1f}" text-anchor="start" class="lbl-main">{it["t1"]}</text>')
        svg_lines.append(f'<text x="{right_x_start + 12:.1f}" y="{ly + 16:.1f}" text-anchor="start" class="lbl-sub">{it["t2"]}</text>')

    # Bottom 2 ME-HC-1 Ecosystem Accessory Blueprint Cards
    card_y = H - 285
    card_h = 205
    card_w = 795
    # Left Card: Flat Back Cover
    svg_lines.append(f'<rect x="64" y="{card_y}" width="{card_w}" height="{card_h}" rx="12" fill="#FFFFFF" stroke="#D6D3CD" stroke-width="1.4"/>')
    cu = [u for pts in cover_polys for u, _ in pts]
    cv = [v for pts in cover_polys for _, v in pts]
    cs = min(210.0 / (max(cu) - min(cu)), 140.0 / (max(cv) - min(cv)))
    ctx = 195.0 - ((min(cu) + max(cu)) / 2.0) * cs
    cty = card_y + 106.0 + ((min(cv) + max(cv)) / 2.0) * cs
    svg_lines.append('<g fill="none" stroke="#0F766E" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(cover_polys, ctx, cty, cs):
        svg_lines.append(f'  <path d="{d}"/>')
    svg_lines.append('</g>')
    svg_lines.append(f'<text x="335" y="{card_y + 44}" class="card-t">配套件 1：屏幕磁吸平底盖（EVT_screen_flat_back_cover）</text>')
    svg_lines.append(f'<text x="335" y="{card_y + 76}" class="card-s">• 外廓 42.0 × 24.0 × 2.75 mm（2.70 cm³）· 一吸齐平 Screen v2.2 背面 2.81 mm 浅台阶</text>')
    svg_lines.append(f'<text x="335" y="{card_y + 104}" class="card-s">• ME-HC-1 防误触铁律：仅在 (-10.5,-8.5) 与 (+10.5,+8.5) 放 2 颗 5×3×1.5 mm N52</text>')
    svg_lines.append(f'<text x="335" y="{card_y + 132}" class="card-s">• (-10.5,+8.5) 与 (+10.5,-8.5) 100% 纯塑胶留空 → TMAG5273A1 |ΔBz| ≤ 0.60 mT</text>')
    svg_lines.append(f'<text x="335" y="{card_y + 160}" class="card-s">• 外面 100% 封闭无孔（1.15 mm 实壁）+ 端侧隐形起盖槽，揣兜/把玩如鹅卵石般顺滑</text>')

    # Right Card: 45-deg Desk Stand
    rx = W - 64 - card_w
    svg_lines.append(f'<rect x="{rx}" y="{card_y}" width="{card_w}" height="{card_h}" rx="12" fill="#FFFFFF" stroke="#D6D3CD" stroke-width="1.4"/>')
    su = [u for pts in stand_polys for u, _ in pts]
    sv = [v for pts in stand_polys for _, v in pts]
    ss = min(200.0 / (max(su) - min(su)), 155.0 / (max(sv) - min(sv)))
    stx = rx + 132.0 - ((min(su) + max(su)) / 2.0) * ss
    sty = card_y + 105.0 + ((min(sv) + max(sv)) / 2.0) * ss
    svg_lines.append('<g fill="none" stroke="#1D4ED8" stroke-width="1.15" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(stand_polys, stx, sty, ss):
        svg_lines.append(f'  <path d="{d}"/>')
    svg_lines.append('</g>')
    svg_lines.append(f'<text x="{rx + 265}" y="{card_y + 44}" class="card-t">配套件 2：45° 桌面时钟 / AI 语音迷你斜座</text>')
    svg_lines.append(f'<text x="{rx + 265}" y="{card_y + 76}" class="card-s">• 外廓 42.0 × 46.0 × 36.5 mm（23.54 cm³）· 壁厚 ≥ 2.5 mm · 底部 Ø26×4.5 mm 配重槽</text>')
    svg_lines.append(f'<text x="{rx + 265}" y="{card_y + 104}" class="card-s">• 45° 定位岛直入屏幕 2.81 mm 浅背腔 · 严守 ME-HC-1 仅留 2 颗对角磁（零误触）</text>')
    svg_lines.append(f'<text x="{rx + 265}" y="{card_y + 132}" class="card-s">• 右侧 EC06 表冠/侧键 100% 悬空无遮 · 屏幕 6 点 1506 喇叭距桌面 +4.52 mm 畅通出音</text>')
    svg_lines.append(f'<text x="{rx + 265}" y="{card_y + 160}" class="card-s">• 后伸防倾踵部（Y_back=+29.5 mm），触屏/旋按表冠稳如磐石不后仰</text>')

    svg_lines.append(f'<line x1="64" y1="{H - 58}" x2="{W - 64}" y2="{H - 58}" stroke="#E4E0D8" stroke-width="1.2"/>')
    svg_lines.append(f'<text x="64" y="{H - 28}" class="footer">Base v2.2-WHOOP：42.4×26.0×8.70 mm（纯平顶 + 底充 A-4.0 + 一体挡墙） | Screen v2.2：49.8×40.0×9.40 mm（H_drop=2.81 mm） | 合体总厚：18.18 mm</text>')
    svg_lines.append(f'<text x="{W - 64}" y="{H - 28}" text-anchor="end" class="footer">Dyad-Forge · CPL-01-v2.2-Arch1-WHOOP</text>')
    svg_lines.append('</svg>')

    svg_path = OUT_DIR / "dyad_exploded_blueprint.svg"
    png_path = OUT_DIR / "dyad_exploded_blueprint.png"
    svg_path.write_text("\n".join(svg_lines), encoding="utf-8")
    render_svg_via_chrome(svg_path, png_path, W, H)
    print(f"Saved {svg_path} & {png_path}")


def generate_mechanism_and_dock_blueprint():
    print("[2/2] Generating Arch 1 v2.2 Shoulder-Rail + ChargeDock v2.2 HLR Blueprint...")
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    s_bot = cq.importers.importStep(str(STEP_DIR / "EVT_base_bottom_shell.step")).val()
    s_top = cq.importers.importStep(str(STEP_DIR / "EVT_base_top_shell.step")).val()
    s_sback = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_back_shell.step")).val()
    s_sbez = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_front_bezel.step")).val()
    s_crown = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_crown_cap.step")).val()
    s_btn = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_side_button.step")).val()
    s_dock = cq.importers.importStep(str(STEP_DIR / "EVT_charging_dock_dual_v22.step")).val()
    dock_pcb, dock_mags = build_chargedock_pcb_and_magnets_3d()
    internals = cad.build_internal_reference_solids(p_base, p_scr, p_dock)
    s_amoled = internals["screen_amoled_185"].val()

    base_asm = cq.Compound.makeCompound([s_bot, s_top])
    screen_asm = cq.Compound.makeCompound([s_sback, s_sbez, s_crown, s_btn, s_amoled])
    watch_asm = cq.Compound.makeCompound([s_bot, s_top, s_sback, s_sbez, s_crown, s_btn, s_amoled])

    W, H = 1860, 1140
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
        '<text x="64" y="66" class="title">Dyad Band v2.2 · 方案 I 2.81 mm 上肩滑轨对接 &amp; ChargeDock v2.2 正面直充座</text>',
        '<text x="64" y="96" class="sub">1:1 OpenCASCADE HLR 工程投影 — 90° 上肩隐形肩轨 + 4×Ø2.0×3.0 波珠 + ChargeDock v2.2（55.82 cm³ &lt; 70 cm³ · 0 改板复用）</text>',
        f'<line x1="64" y1="118" x2="{W - 64}" y2="118" stroke="#E4E0D8" stroke-width="1.2"/>',
        f'<line x1="{W // 2}" y1="142" x2="{W // 2}" y2="{H - 52}" stroke="#E4E0D8" stroke-width="1.2" stroke-dasharray="6,6"/>',
    ]

    # Panel A (Left): Sliding Screen v2.2 onto Base v2.2-WHOOP
    proj1 = HLRProjector2D((-1.25, 1.75, 1.05))
    scr_slide = translate_shape(screen_asm, dx=-70.0, dy=0.0, dz=0.0)
    slide_base_p = proj1.project_compound(base_asm)
    slide_scr_p = proj1.project_compound(scr_slide)
    docked_p = proj1.project_compound(watch_asm)

    svg.append('<text x="64" y="166" class="panel-t">A. 方案 I 极浅上肩滑轨拆装（H_drop = 2.81 mm · -61% 去拱桥）</text>')
    svg.append('<text x="64" y="192" class="panel-s">底座 Z=6.50~7.80 上肩槽（深 1.00 / 后壁 1.91 mm）+ 4×Ø2.0×3.0 波珠（X=0/+5.5）+ 3 坑双向盲滑</text>')

    sc1 = 4.75
    tx1, ty1 = 318.0, 420.0
    svg.append('<g fill="none" stroke="#1F2937" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(slide_base_p, tx1, ty1, sc1):
        svg.append(f'  <path d="{d}"/>')
    svg.append('</g>')
    svg.append('<g fill="none" stroke="#0F766E" stroke-width="1.22" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(slide_scr_p, tx1, ty1, sc1):
        svg.append(f'  <path d="{d}"/>')
    svg.append('</g>')

    p_a1 = proj1.project_point((-62.0, 0.0, 27.0))
    p_a2 = proj1.project_point((-10.0, 0.0, 27.0))
    ax1, ay1 = tx1 + p_a1[0] * sc1, ty1 - p_a1[1] * sc1
    ax2, ay2 = tx1 + p_a2[0] * sc1, ty1 - p_a2[1] * sc1
    svg.append(f'<line x1="{ax1:.1f}" y1="{ay1:.1f}" x2="{ax2:.1f}" y2="{ay2:.1f}" stroke="#D97706" stroke-width="2.4" marker-end="url(#arr)"/>')
    svg.append(f'<text x="{(ax1 + ax2) / 2.0:.1f}" y="{min(ay1, ay2) - 14:.1f}" text-anchor="middle" class="note">沿 90° 上肩平轨顺滑入位（4 珠全锁）</text>')
    svg.append('<text x="68" y="564" class="lbl">① 分离态：8.70 mm WHOOP 纯平无屏底座 + 2.81 mm 浅背 Screen v2.2</text>')
    svg.append('<text x="68" y="586" class="lbl2">10G 甩臂安全系数 5.99×（32g）· 波珠全落 X≥0 安全区（距 -Y BLE 水平 +4.40 / 3D 5.67 mm）</text>')

    tx2, ty2 = 460.0, 835.0
    svg.append('<g fill="none" stroke="#18181B" stroke-width="1.22" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(docked_p, tx2, ty2, 6.2):
        svg.append(f'  <path d="{d}"/>')
    svg.append('</g>')
    svg.append('<text x="68" y="1012" class="lbl">② 合体态：总厚 18.18 mm（较旧版直薄 -0.70 mm）· 唇底 Z=5.97 mm 留 +0.82 mm 露 LED1</text>')
    svg.append('<text x="68" y="1034" class="lbl2">浅唇底高于 WHOOP 表耳（5.97 &gt; 5.35 mm），纵横双向零干涉 · 棋盘磁吸 + 2× 霍尔磁 0°/180° 盲合</text>')

    # Panel B (Right): ChargeDock v2.2 Face-Up Left Bay (Docked Watch Direct Charge!) + Right Bay Exploded
    svg.append(f'<text x="{W // 2 + 46}" y="166" class="panel-t">B. ChargeDock v2.2 正面直充双位座（55.82 cm³ &lt; 70 cm³）</text>')
    svg.append(f'<text x="{W // 2 + 46}" y="192" class="panel-s">左槽正面朝上 -90° 支持「合体不拆屏直充底座」+ ME-HC-2 镜片沉窝 · 右槽备屏净空 5.91 mm</text>')

    proj2 = HLRProjector2D((-1.15, -1.85, 1.15))
    bx, by = p_dock["base_origin_in_dock_xy"]
    watch_hover = (
        cq.Shape(watch_asm.wrapped)
        .rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), -90.0)
        .translate(cq.Vector(bx, by, 48.0))
    )
    scr_hover = (
        cq.Shape(screen_asm.wrapped)
        .rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), -90.0)
        .translate(cq.Vector(21.5, 0.0, 44.0))
    )
    dock_shell_p = proj2.project_compound(s_dock)
    p_whover = proj2.project_compound(watch_hover)
    p_shover = proj2.project_compound(scr_hover)
    p_dmags = proj2.project_compound(translate_shape(dock_mags, 0, 0, -32.0))
    p_dpcb = proj2.project_compound(translate_shape(dock_pcb, 0, 0, -66.0))

    sc2 = 3.65
    tx3, ty3 = W * 0.678, 608.0
    for polys, col, sw in (
        (p_dpcb, "#047857", "1.15"),
        (p_dmags, "#B45309", "1.20"),
        (dock_shell_p, "#1F2937", "1.25"),
        (p_whover, "#1D4ED8", "1.12"),
        (p_shover, "#0F766E", "1.12"),
    ):
        svg.append(f'<g fill="none" stroke="{col}" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round">')
        for d in polylines_to_svg_paths(polys, tx3, ty3, sc2):
            svg.append(f'  <path d="{d}"/>')
        svg.append('</g>')

    for bx_a, z_start in ((-21.5, 44), (21.5, 48)):
        g1 = proj2.project_point((bx_a, 0, z_start))
        g2 = proj2.project_point((bx_a, 0, 17))
        svg.append(
            f'<line x1="{tx3 + g1[0]*sc2:.1f}" y1="{ty3 - g1[1]*sc2:.1f}" '
            f'x2="{tx3 + g2[0]*sc2:.1f}" y2="{ty3 - g2[1]*sc2:.1f}" '
            f'stroke="#D97706" stroke-width="1.5" stroke-dasharray="4,4" marker-end="url(#arr)"/>'
        )

    dock_callouts = [
        ((-26.0, 6.0, 62.0), (W // 2 + 46, 252), "start", "below", "左槽：底座/合体表正面朝上 -90° 直充", "P1/P2/P3 对准 J2 顶针 · ME-HC-2 镜片沉窝防刮 · LED1 露 +3.55 mm", "#1D4ED8"),
        ((30.0, 12.0, 56.0), (W - 46, 252), "end", "below", "右槽：独立备屏盲放（最劣双充净空 5.91 mm）", "2.81 mm 浅唇落入 Z=9.00 浅槽 · 棋盘 4 磁自动居中", "#0F766E"),
        ((48.0, -14.0, 8.0), (W - 46, 570), "end", "left_of_text", "ChargeDock v2.2 外壳（94×52.8×16 mm）", "实测体积 55.82 cm³ < 70 cm³（稳保免费打印券！）", "#1F2937"),
        ((30.0, -10.5, -22.0), (W - 46, 775), "end", "left_of_text", "左 2× M1'/M2' (0.45mm) + 右 4× 棋盘 N52", "5×3×3.0 mm 强磁配对（左槽 4.01 N · 右槽 ~1.00 kgf）", "#B45309"),
        ((-40.0, -10.0, -64.0), (W // 2 + 46, 1048), "start", "above", "【零改动 PCB】ChargeDock v2 主板（80×26×1.6 mm · SHA256 字节零变）", "6P Type-C + 500 mA PPTC + 双路 4.00 mm 间距 YTC1P 顶针（工作高 10.50 mm）", "#047857"),
    ]
    for pt3, (lx, ly), anchor, style, t1, t2, col in dock_callouts:
        u, v = proj2.project_point(pt3)
        px, py = tx3 + u * sc2, ty3 - v * sc2
        if style == "left_of_text":
            text_left = lx - 355.0
            svg.append(f'<polyline points="{px:.1f},{py:.1f} {text_left - 22:.1f},{ly:.1f} {text_left:.1f},{ly:.1f}" fill="none" stroke="#9CA3AF" stroke-width="1.15"/>')
            svg.append(f'<text x="{lx:.1f}" y="{ly - 4:.1f}" text-anchor="end" class="lbl">{t1}</text>')
            svg.append(f'<text x="{lx:.1f}" y="{ly + 15:.1f}" text-anchor="end" class="lbl2">{t2}</text>')
        elif style == "below":
            shelf_y = ly + 22.0
            shelf_x = lx + 90.0 if anchor == "start" else lx - 90.0
            svg.append(f'<polyline points="{px:.1f},{py:.1f} {shelf_x:.1f},{shelf_y:.1f} {lx:.1f},{shelf_y:.1f}" fill="none" stroke="#9CA3AF" stroke-width="1.15"/>')
            svg.append(f'<text x="{lx:.1f}" y="{ly - 6:.1f}" text-anchor="{anchor}" class="lbl">{t1}</text>')
            svg.append(f'<text x="{lx:.1f}" y="{ly + 13:.1f}" text-anchor="{anchor}" class="lbl2">{t2}</text>')
        else:
            shelf_y = ly - 26.0
            svg.append(f'<polyline points="{px:.1f},{py:.1f} {lx + 110:.1f},{shelf_y:.1f} {lx:.1f},{shelf_y:.1f}" fill="none" stroke="#9CA3AF" stroke-width="1.15"/>')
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
    print("ALL v2.2 ARCH 1 HLR BLUEPRINTS COMPLETE!")
