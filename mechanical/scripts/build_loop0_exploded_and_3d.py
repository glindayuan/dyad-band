#!/usr/bin/env python3
"""
Dyad V2.1 True-to-CAD Exploded View & Mechanism Technical Blueprint Generator (CPL-01-v2.1-ScreenV2-PlanB).

Directly projects the frozen Base v2.0 STEP solids + Screen v2 Plan B (9.40 mm full-voice) STEP solids +
ChargeDock v2.1 expanded shell STEP + exact Base_Main v3 / Base_OptSub v3 / Screen v2 L-shaped 4L PCB
via OCP HLRBRep (hidden-line removal) into crisp vector SVGs (loop0 architectural ink aesthetic),
and renders 2x high-DPI PNGs via headless Chrome with Noto Sans CJK SC typography.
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


def build_base_hw():
    m = PARAMS["base"]["motor_0827"]
    motor = cyl_at(m["center_xy"][0], m["center_xy"][1], m["z_min"], m["dia"], m["thick_z"])
    b = PARAMS["base"]["battery_501420"]
    bx, by = b["center_xy"]
    batt_body = box_at(bx, by - 1.25, b["z_min"], b["len_x"], 20.0, b["thick_z"], fillet_r=0.8)
    batt_pcm = box_at(bx, by + 10.0, b["z_min"] + 0.9, b["len_x"] - 1.2, 2.5, 3.2, fillet_r=0.3)
    batt_comp = cq.Compound.makeCompound([batt_body.val(), batt_pcm.val()])

    mag_cfg = PARAMS["base"]["magnets"]
    mx, my, mz = mag_cfg["size"]
    base_mags = [box_at(cx, cy, mag_cfg["z_min"], mx, my, mz, fillet_r=0.22).val() for cx, cy in mag_cfg["centers_xy"]]
    pins_cfg = PARAMS["base"]["contacts_3pin"]
    base_pins = [cyl_at(cx, cy, pins_cfg["z_min"], pins_cfg["dia"], pins_cfg["z_max"] - pins_cfg["z_min"]).val() for cx, cy in pins_cfg["centers_xy"]]
    base_hw_comp = cq.Compound.makeCompound(base_mags + base_pins)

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
        screws.append(cyl_at(sx, sy, 0.2, 1.4, 3.6).val())
    ow = PARAMS["base"]["optical_window"]
    screws.append(cyl_at(ow["center_xy"][0], ow["center_xy"][1], -0.25, ow["lens_dia"], 0.85).val())
    return motor.val(), batt_comp, base_hw_comp, cq.Compound.makeCompound(screws), cq.Compound.makeCompound(whoop_pins)


def build_screen_v2_internals_compounds():
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    internals = cad.build_internal_reference_solids(p_base, p_scr, p_dock)

    amoled = internals["screen_amoled_185"].val()
    als_pipe = internals["screen_als_lightpipe"].val()
    amoled_grp = cq.Compound.makeCompound([amoled, als_pipe])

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
    mags = internals["screen_magnets"].val()

    # 2x D2.5x3.5mm (6-9N) plungers slightly exploded outward along +/-Y at Z=4.55mm
    pl = p_scr["plunger"]
    plungers = []
    for sign in (+1.0, -1.0):
        y_start = sign * (16.58 + 3.2)
        p_cyl = (
            cq.Workplane("XZ")
            .workplane(offset=y_start)
            .center(pl["x"], pl["z_rel_base"])
            .circle(pl["body_dia"] / 2.0)
            .extrude(sign * pl["body_len"])
            .val()
        )
        plungers.append(p_cyl)
    return amoled_grp, pcb_grp, power_audio_grp, mags, cq.Compound.makeCompound(plungers)


def build_chargedock_pcb_and_magnets_3d():
    dk = PARAMS["dock"]
    z0, z_top = dk["pcb_z_min"], dk["pcb_z_max"]
    solids = [box_at(0, 0, z0, dk["pcb_len_x"], dk["pcb_wid_y"], dk["pcb_thick_z"], fillet_r=1.0).val()]
    solids.append(box_at(0, dk["pcb_wid_y"] / 2.0 - 3.6, z_top, 9.0, 7.3, 3.2, fillet_r=0.8).val())
    solids.append(box_at(0, 2.0, z_top, 2.0, 1.3, 0.8).val())
    solids.append(box_at(0, -1.5, z_top, 3.5, 1.8, 1.0).val())
    for bay_x in (dk["base_bay_center_xy"][0], dk["screen_bay_center_xy"][0]):
        for dy in (-4.0, 0.0, 4.0):
            solids.append(cyl_at(bay_x, dy, z_top, 2.0, 0.6).val())
            solids.append(cyl_at(bay_x, dy, z_top + 0.6, 1.5, 8.4).val())
            solids.append(cyl_at(bay_x, dy, z_top + 9.0, 0.9, 1.5).val())
    dm = dk["magnets"]
    m_solids = [
        box_at(bay_x + sx_m, sy_m, dm["z_min"], dm["size"][0], dm["size"][1], dm["size"][2], fillet_r=0.25).val()
        for bay_x in (dk["base_bay_center_xy"][0], dk["screen_bay_center_xy"][0])
        for sx_m in (-8.5, +8.5)
        for sy_m in (-10.5, +10.5)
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
        "--force-device-scale-factor=2", f"--screenshot={png_path}", f"file://{html_path}",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    html_path.unlink(missing_ok=True)


def generate_exploded_blueprint():
    print("[1/2] Loading frozen Base v2.0 + Screen v2 Plan B STEP solids for HLR Exploded Blueprint...")
    s_bot = cq.importers.importStep(str(STEP_DIR / "EVT_base_bottom_shell.step")).val()
    s_baf = cq.importers.importStep(str(STEP_DIR / "EVT_optical_baffle_em7028.step")).val()
    s_top = cq.importers.importStep(str(STEP_DIR / "EVT_base_top_shell.step")).val()
    s_sback = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_back_shell.step")).val()
    s_sbez = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_front_bezel.step")).val()
    s_crown = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_crown_cap.step")).val()
    s_btn = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_side_button.step")).val()

    base_main = build_base_main_pcb_3d()
    optsub = build_optsub_pcb_3d()
    motor, batt, base_hw, fasteners, whoop_pins = build_base_hw()
    amoled_grp, scr_pcb_grp, scr_pa_grp, scr_mags, scr_plungers = build_screen_v2_internals_compounds()

    s_sback_full = cq.Compound.makeCompound([s_sback, s_crown, s_btn, scr_plungers])
    s_top_full = cq.Compound.makeCompound([s_top, whoop_pins])

    layers = [
        ("screen_bezel", s_sbez, 198.0, (24.5, 0.0, 18.0), "right",
         "Screen v2 前框 · 12点 ALS 导光孔 & 拾音通道",
         "49.8×40.0 mm PA12 · 1.80 mm 沉装槽（0.10 mm 防刮唇）· -X/-Y 塑胶暗扣", "#1F2937"),
        ("amoled", amoled_grp, 178.0, (-20.7, 0.0, 18.0), "left",
         "1.85\" AMOLED（ZC-A1D85W-010）+ Ø1.5 PMMA 导光柱",
         "41.5×35.1×1.70 mm · 390×450 322PPI · (-22.2,0) 齐平导光柱直通 ALS", "#0F766E"),
        ("screen_pcb", scr_pcb_grp, 152.0, (-18.0, -8.0, 14.5), "left",
         "L 型 4 层 0.80 mm 主板 + SF32LB52 + EC06 机械表冠",
         "45.3×35.8 mm 挖空电池区 · -Y 蓝牙净空 · TMAG5273 3D 霍尔 + 硅麦 + ALS", "#1D4ED8"),
        ("screen_pa", scr_pa_grp, 128.0, (18.0, 0.0, 14.5), "right",
         "502030 250 mAh 全深电池 + 1506 喇叭 + 0827 马达",
         "5.2×21×32.5 mm 电池 + 6 点 3.5 mm 深音腔 1506 喇叭 + (-18.6,+14) 马达", "#7C3AED"),
        ("screen_back", s_sback_full, 102.0, (22.0, 16.0, 12.5), "right",
         "Screen v2 加强背壳（3.40 mm 全长裙边 + 表冠/侧键）",
         "优化燕尾齿（齿颈 0.846 / 倒扣 0.248 mm）· 暗藏 6-9N 波珠 · 4×0.05 mm 止口脚", "#1F2937"),
        ("screen_hw", scr_mags, 78.0, (-10.5, -8.5, 10.5), "left",
         "子机 4× 加厚 N52 磁铁（5.0×3.0×1.5 mm · S-S-S-S）",
         "底蒙皮 0.40 mm · 垂直吸力 +44% 至 6.22 N · 轴对称 0°/180° 盲滑", "#B45309"),
        # --- Detachable rail interface gap (separator at Z=68mm) ---
        ("base_hw", base_hw, 48.0, (-10.5, -8.5, 8.5), "left",
         "【零改动】底座 4× N52（1.0 mm）+ 3-Pin 镀金触点",
         "100% 沿用冻结底座接口（±10.5, ±8.5）与 GND/5V/GND 对称触点", "#B45309"),
        ("base_top", s_top_full, 29.0, (24.0, -12.0, 6.2), "right",
         "【零改动】腕带底座上壳 + 一体式腰线 WHOOP 表耳",
         "42.4×26.0×9.40 mm 字节零回归 · Z=7.4 燕尾 / Z=4.55 波珠坑 / +Y 状态灯", "#1F2937"),
        ("base_main", base_main, 9.0, (19.5, 0.0, 5.2), "right",
         "【零改动】+X 区：Base_Main v3 单面四层主板",
         "25.0×21.0×0.80 mm · E73+BMI270+SPA06+Flash · 原生严格 0 DRC", "#047857"),
        ("battery", batt, -9.0, (-19.6, 0.0, 3.5), "left",
         "【零改动】-X 区：501420+PCM 独立全深电池",
         "5.0×14×22.5 mm（95–135 mAh）· 远离热源与 +X 蓝牙天线 19.95 mm", "#4338CA"),
        ("motor", motor, -26.0, (13.5, 0.0, 2.2), "right",
         "【零改动】+X 下置区：0827 扁平振动马达",
         "Ø8.0×2.70 mm 刚性底壳槽（+9.5, 0）· 零压迫软包电池", "#B91C1C"),
        ("optsub", optsub, -45.0, (-5.2, -3.0, 2.4), "left",
         "【零改动】居中区：Base_OptSub v3 光学/皮温子板",
         "10.2×14.0×0.80 mm 沉金 · EM7028(0,0) + Y=-3 隔热槽 + TMP117(0,-5.2)", "#047857"),
        ("baffle", s_baf, -64.0, (3.0, 0.0, 1.3), "right",
         "【零改动】EM7028 光学遮光挡墙（PA12）",
         "独立环形围堰（Z=0.68~1.98 mm）· 零干涉防 LED 直通串光", "#374151"),
        ("base_bot", s_bot, -83.0, (-20.7, 0.0, 1.8), "left",
         "【零改动】腕带亲肤底壳 + 光学镜片 & 4× M1.4 螺丝",
         "30° 亲肤收腰倒角 · 0.45 mm TMP117 超薄导热底壁", "#1F2937"),
    ]
    # Merge fasteners under base_bot for clean 14-layer spacing
    layers[-1] = (
        layers[-1][0],
        cq.Compound.makeCompound([s_bot, translate_shape(fasteners, 0, 0, -10.0)]),
        *layers[-1][2:],
    )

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

    u_min, u_max, v_min, v_max = min(all_u), max(all_u), min(all_v), max(all_v)
    u_mid, v_mid = (u_min + u_max) / 2.0, (v_min + v_max) / 2.0
    W, H = 1700, 2260
    margin_top, margin_bot = 180, 110
    avail_h = H - margin_top - margin_bot
    scale = min(avail_h / (v_max - v_min), 560.0 / (u_max - u_min))
    tx = W * 0.50 - u_mid * scale
    ty = margin_top + avail_h / 2.0 + v_mid * scale

    svg_lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        '<defs><style>',
        '  .title { font-family: "Noto Sans CJK SC", sans-serif; font-size: 36px; font-weight: 700; fill: #18181B; }',
        '  .subtitle { font-family: "Noto Sans CJK SC", sans-serif; font-size: 15.5px; fill: #71717A; }',
        '  .badge { font-family: "Noto Sans Mono CJK SC", monospace; font-size: 12.5px; font-weight: 600; fill: #0F766E; }',
        '  .lbl-main { font-family: "Noto Sans CJK SC", sans-serif; font-size: 15.5px; font-weight: 600; fill: #18181B; }',
        '  .lbl-sub { font-family: "Noto Sans CJK SC", sans-serif; font-size: 12.2px; fill: #52525B; }',
        '  .zone-txt { font-family: "Noto Sans CJK SC", sans-serif; font-size: 13.5px; font-weight: 600; fill: #B45309; }',
        '  .footer { font-family: "Noto Sans CJK SC", sans-serif; font-size: 13px; fill: #71717A; }',
        '</style></defs>',
        f'<rect width="{W}" height="{H}" fill="#FAF8F4"/>',
        '<text x="64" y="72" class="title">Dyad Band v2.1 · Screen v2（方案 B 全语音）× 冻结底座全层级拆解图</text>',
        '<text x="64" y="104" class="subtitle">基于 OpenCASCADE B-Rep 1:1 消隐投影（CPL-01-v2.1-ScreenV2-PlanB · 167/167 全绿零干涉 · 底座 100% 字节零改动）</text>',
        '<rect x="64" y="120" width="540" height="24" rx="4" fill="#CCFBF1"/>',
        '<text x="76" y="137" class="badge">SCREEN v2 PLAN-B: 49.8×40.0×9.40 mm + BASE 9.40 mm = 18.88 mm DOCKED</text>',
        f'<line x1="64" y1="158" x2="{W - 64}" y2="158" stroke="#E4E0D8" stroke-width="1.2"/>',
    ]

    u0, v_top = proj.project_point((0, 0, 222))
    _, v_bot = proj.project_point((0, 0, -96))
    ax_x = tx + u0 * scale
    svg_lines.append(
        f'<line x1="{ax_x:.1f}" y1="{ty - v_top * scale:.1f}" x2="{ax_x:.1f}" y2="{ty - v_bot * scale:.1f}" '
        f'stroke="#D6D3CD" stroke-width="1.1" stroke-dasharray="5,6"/>'
    )

    _, v_sep = proj.project_point((0, 0, 72.0))
    y_sep = ty - v_sep * scale
    svg_lines.append(f'<line x1="76" y1="{y_sep:.1f}" x2="{W - 76}" y2="{y_sep:.1f}" stroke="#D97706" stroke-width="1.3" stroke-dasharray="8,6" opacity="0.7"/>')
    svg_lines.append(f'<rect x="{W * 0.50 - 270:.1f}" y="{y_sep - 13:.1f}" width="540" height="26" rx="13" fill="#FEF3C7" stroke="#F59E0B" stroke-width="1"/>')
    svg_lines.append(f'<text x="{W * 0.50:.1f}" y="{y_sep + 5:.1f}" text-anchor="middle" class="zone-txt">▲ Screen v2 全语音表头 (9.40 mm · 5 项加固) · 零改底座滑轨界面 · 冻结底座 (9.40 mm) ▼</text>')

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

    def relax_y(items, min_gap=108.0, y_min=205.0, y_max=H - 120.0):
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

    relax_y(left_items, min_gap=108.0)
    relax_y(right_items, min_gap=108.0)
    for group in (left_items, right_items):
        for it in group:
            if abs(it["ly"] - y_sep) < 32:
                it["ly"] = y_sep - 36 if it["ly"] < y_sep else y_sep + 36

    left_x_end, right_x_start = 528.0, 1172.0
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

    svg_lines.append(f'<line x1="64" y1="{H - 68}" x2="{W - 64}" y2="{H - 68}" stroke="#E4E0D8" stroke-width="1.2"/>')
    svg_lines.append(f'<text x="64" y="{H - 36}" class="footer">冻结底座：42.4×26.0×9.40 mm（100% 零改动） | Screen v2 方案 B：49.8×40.0×9.40 mm（250 mAh + 1506 音腔 + EC06 表冠） | 合体总厚：18.88 mm</text>')
    svg_lines.append(f'<text x="{W - 64}" y="{H - 36}" text-anchor="end" class="footer">Dyad-Forge · CPL-01 v2.1-ScreenV2-PlanB</text>')
    svg_lines.append('</svg>')

    svg_path = OUT_DIR / "dyad_exploded_blueprint.svg"
    png_path = OUT_DIR / "dyad_exploded_blueprint.png"
    svg_path.write_text("\n".join(svg_lines), encoding="utf-8")
    render_svg_via_chrome(svg_path, png_path, W, H)
    print(f"Saved {svg_path} & {png_path}")


def generate_mechanism_and_dock_blueprint():
    print("[2/2] Generating Screen v2 Slide-Rail Docking + ChargeDock v2.1 HLR Blueprint...")
    s_bot = cq.importers.importStep(str(STEP_DIR / "EVT_base_bottom_shell.step")).val()
    s_top = cq.importers.importStep(str(STEP_DIR / "EVT_base_top_shell.step")).val()
    s_sback = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_back_shell.step")).val()
    s_sbez = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_front_bezel.step")).val()
    s_crown = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_crown_cap.step")).val()
    s_btn = cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_side_button.step")).val()
    s_dock = cq.importers.importStep(str(STEP_DIR / "EVT_charging_dock_dual_v21.step")).val()
    dock_pcb, dock_mags = build_chargedock_pcb_and_magnets_3d()
    internals = cad.build_internal_reference_solids(PARAMS["base"], PARAMS["screen"], PARAMS["dock"])
    s_amoled = internals["screen_amoled_185"].val()

    base_asm = cq.Compound.makeCompound([s_bot, s_top])
    screen_asm = cq.Compound.makeCompound([s_sback, s_sbez, s_crown, s_btn, s_amoled])

    W, H = 1860, 1120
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
        '<text x="64" y="66" class="title">Dyad Band v2.1 · Screen v2 加强滑轨对接 &amp; ChargeDock v2.1 扩口双位充电座</text>',
        '<text x="64" y="96" class="sub">1:1 OpenCASCADE HLR 工程投影 — 纯屏幕侧 5 项零改底座加固（3.4 mm 加强裙边 + 1.5 mm 强磁）+ ChargeDock v2.1（94×52.8 mm · 零改板复用）</text>',
        f'<line x1="64" y1="118" x2="{W - 64}" y2="118" stroke="#E4E0D8" stroke-width="1.2"/>',
        f'<line x1="{W // 2}" y1="142" x2="{W // 2}" y2="{H - 52}" stroke="#E4E0D8" stroke-width="1.2" stroke-dasharray="6,6"/>',
    ]

    # Panel 1 (Left): Sliding Screen v2 onto Frozen Base along X rail (view from +Y/-X to showcase crown + side button!)
    proj1 = HLRProjector2D((-1.25, 1.75, 1.05))
    scr_slide = translate_shape(screen_asm, dx=-70.0, dy=0.0, dz=0.0)
    slide_base_p = proj1.project_compound(base_asm)
    slide_scr_p = proj1.project_compound(scr_slide)
    docked_p = proj1.project_compound(cq.Compound.makeCompound([s_bot, s_top, s_sback, s_sbez, s_crown, s_btn, s_amoled]))

    svg.append('<text x="64" y="166" class="panel-t">A. 纯屏幕侧 5 项加固滑轨拆装（100% 兼容冻结底座）</text>')
    svg.append('<text x="64" y="192" class="panel-s">3.40 mm 全长加强裙边 + 0.846 mm 加强燕尾齿 + 6–9 N 波珠 + 1.5 mm N52 · 沿 ±X 滑入零碰 WHOOP 表耳</text>')

    sc1 = 4.75
    tx1, ty1 = 318.0, 415.0
    svg.append('<g fill="none" stroke="#1F2937" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(slide_base_p, tx1, ty1, sc1):
        svg.append(f'  <path d="{d}"/>')
    svg.append('</g>')
    svg.append('<g fill="none" stroke="#0F766E" stroke-width="1.22" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(slide_scr_p, tx1, ty1, sc1):
        svg.append(f'  <path d="{d}"/>')
    svg.append('</g>')

    p_a1 = proj1.project_point((-62.0, 0.0, 29.0))
    p_a2 = proj1.project_point((-10.0, 0.0, 29.0))
    ax1, ay1 = tx1 + p_a1[0] * sc1, ty1 - p_a1[1] * sc1
    ax2, ay2 = tx1 + p_a2[0] * sc1, ty1 - p_a2[1] * sc1
    svg.append(f'<line x1="{ax1:.1f}" y1="{ay1:.1f}" x2="{ax2:.1f}" y2="{ay2:.1f}" stroke="#D97706" stroke-width="2.4" marker-end="url(#arr)"/>')
    svg.append(f'<text x="{(ax1 + ax2) / 2.0:.1f}" y="{min(ay1, ay2) - 14:.1f}" text-anchor="middle" class="note">沿 30° 燕尾轨顺滑入位（零碰表耳）</text>')
    svg.append('<text x="68" y="558" class="lbl">① 分离态：冻结 9.40 mm 无屏底座（零改动）+ 49.8×40.0 mm 全语音手表屏幕</text>')
    svg.append('<text x="68" y="580" class="lbl2">10G 甩臂安全系数 6.18×（32g）· 边缘抗翘阈值 >10.6 N · 1.85" AMOLED + EC06 表冠 + 1506 喇叭</text>')

    tx2, ty2 = 460.0, 822.0
    svg.append('<g fill="none" stroke="#18181B" stroke-width="1.22" stroke-linecap="round" stroke-linejoin="round">')
    for d in polylines_to_svg_paths(docked_p, tx2, ty2, 6.2):
        svg.append(f'  <path d="{d}"/>')
    svg.append('</g>')
    svg.append('<text x="68" y="996" class="lbl">② 合体态：Plan-C 49.8 mm 完整遮覆 49.3 mm 表耳 · 合体总厚 18.88 mm（≤18.90 mm）</text>')
    svg.append('<text x="68" y="1018" class="lbl2">3.40 mm 加强裙边完全吞没 Ø2.5×3.5 mm 波珠（外观零凸耳），4× 0.05 mm 止口支脚零晃动</text>')

    # Panel 2 (Right): ChargeDock v2.1 Expanded Shell + Dual Charging Exploded
    svg.append(f'<text x="{W // 2 + 46}" y="166" class="panel-t">B. ChargeDock v2.1 扩口双位充电座（PCB/磁铁/顶针 100% 零改动）</text>')
    svg.append(f'<text x="{W // 2 + 46}" y="192" class="panel-s">右工位扩宽 34.4→40.8 mm + 左右对称表冠避让缺口（0°/180° 盲放）· 双充底座↔屏幕净空 10.0 mm</text>')

    proj2 = HLRProjector2D((-1.15, -1.85, 1.15))
    base_oriented = (
        cq.Shape(base_asm.wrapped)
        .rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 180.0)
        .rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 90.0)
        .translate(cq.Vector(-21.5, 0.0, 64.0))
    )
    scr_oriented = (
        cq.Shape(screen_asm.wrapped)
        .rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), 90.0)
        .translate(cq.Vector(21.5, 0.0, 48.0))
    )
    dock_shell_p = proj2.project_compound(s_dock)
    p_bhover = proj2.project_compound(base_oriented)
    p_shover = proj2.project_compound(scr_oriented)
    p_dmags = proj2.project_compound(translate_shape(dock_mags, 0, 0, -32.0))
    p_dpcb = proj2.project_compound(translate_shape(dock_pcb, 0, 0, -66.0))

    sc2 = 3.75
    tx3, ty3 = W * 0.672, 595.0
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

    for bx, z_start in ((-21.5, 50), (21.5, 49)):
        g1 = proj2.project_point((bx, 0, z_start))
        g2 = proj2.project_point((bx, 0, 17))
        svg.append(
            f'<line x1="{tx3 + g1[0]*sc2:.1f}" y1="{ty3 - g1[1]*sc2:.1f}" '
            f'x2="{tx3 + g2[0]*sc2:.1f}" y2="{ty3 - g2[1]*sc2:.1f}" '
            f'stroke="#D97706" stroke-width="1.5" stroke-dasharray="4,4" marker-end="url(#arr)"/>'
        )

    dock_callouts = [
        ((-32.0, -5.0, 59.0), (W // 2 + 46, 252), "start", "below", "左工位（零改动）：9.4 mm 底座倒扣落座", "3-Pin 触点朝下接弹簧针 · +Y 状态灯露于座顶 +1.15 mm", "#334155"),
        ((32.0, 12.0, 59.0), (W - 46, 252), "end", "below", "右工位（40.8 mm 扩口）：Screen v2 盲放", "3.4 mm 加强裙边落入 17.2 mm 深槽 · 双充净空 10.0 mm", "#0F766E"),
        ((48.0, -14.0, 8.0), (W - 46, 565), "end", "left_of_text", "ChargeDock v2.1 扩口外壳（94×52.8×16 mm）", "右端外扩 +2 mm 保厚壁 · 对称表冠缺口支持 0°/180°", "#1F2937"),
        ((31.0, -10.5, -21.0), (W - 46, 765), "end", "left_of_text", "8× 5.0×3.0×3.0 mm N52 强磁（零改动）", "配底座吸力 0.69 kgf · 配 Screen v2 1.5 mm 磁吸力 1.00 kgf", "#B45309"),
        ((-40.0, -10.0, -64.0), (W // 2 + 46, 1032), "start", "above", "ChargeDock v2 主板（80×26×1.6 mm · 100% 零改板复用 · 0 DRC）", "6P Type-C + 500 mA PPTC（双充 ≤302 mA 安全裕量）+ 双 3-Pin YTC1P (H=10.5 mm)", "#047857"),
    ]
    for pt3, (lx, ly), anchor, style, t1, t2, col in dock_callouts:
        u, v = proj2.project_point(pt3)
        px, py = tx3 + u * sc2, ty3 - v * sc2
        if style == "left_of_text":
            text_left = lx - 348.0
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
    print("ALL v2.1 Screen v2 + ChargeDock v2.1 CAD BLUEPRINTS COMPLETE!")
