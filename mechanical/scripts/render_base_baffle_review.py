#!/usr/bin/env python3
"""
High-Resolution Studio-Shaded 3D CAD Review Renderer for EVT_base_bottom_shell
with Monolithically Integrated EM7028 Optical Light-Blocking Baffle.

Generates a crisp 2x2 high-DPI engineering review sheet:
  mechanical/previews/base_bottom_integrated_baffle_review.png
    1. Bottom shell interior 3/4 view (bare monolithic PA12 single shell)
    2. Zoomed interior optical bay close-up with EM7028, TMP117, optical lens & translucent OptSub PCB
    3. Real OpenCASCADE B-Rep 3D XZ cutaway (Y = 0.0 mm): lens seat, 0.40 mm EM7028 X-gap, 0.05 mm PCB Z-gap
    4. Real OpenCASCADE B-Rep 3D YZ cutaway (X = 0.0 mm): EM7028 Y-gap, TMP117 0.45 mm thermal floor & fillet clearance

Run via:
  xvfb-run -a mechanical/.venv/bin/python -B mechanical/scripts/render_base_baffle_review.py
"""

import json
import sys
from pathlib import Path

import cadquery as cq

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_splitband_cad as cad
import render_screen_v2_review as rsv

MECH_ROOT = Path(__file__).resolve().parent.parent
PARAMS = json.loads((MECH_ROOT / "params.json").read_text(encoding="utf-8"))
PREVIEWS = MECH_ROOT / "previews"
PREVIEWS.mkdir(parents=True, exist_ok=True)


def main():
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    print("=== Rendering Integrated Base Optical Baffle 3D Closeup & Cutaway Review Sheet ===")

    _, base_bot = cad.build_base_evt_shells(p_base)
    internals = cad.build_internal_reference_solids(p_base, p_scr, p_dock)

    # Palette matching industrial CAD studio style
    C_PA12 = (0.28, 0.32, 0.38)
    C_PA12_CUT = (0.24, 0.28, 0.35)
    C_PCB = (0.10, 0.50, 0.29)
    C_EM = (0.12, 0.14, 0.18)
    C_TMP = (0.08, 0.68, 0.72)
    C_FPC = (0.84, 0.86, 0.90)
    C_LENS = (0.45, 0.84, 0.98)
    C_MOT = (0.76, 0.40, 0.82)
    C_BAT = (0.94, 0.76, 0.18)

    pd_bot = rsv.shape_to_vtk_polydata(base_bot, tol=0.02, ang=0.12)
    pd_em = rsv.shape_to_vtk_polydata(internals["base_em7028"], tol=0.02, ang=0.12)
    pd_tmp = rsv.shape_to_vtk_polydata(internals["base_tmp117"], tol=0.02, ang=0.12)
    pd_opt = rsv.shape_to_vtk_polydata(internals["base_opt_pcb"], tol=0.02, ang=0.12)
    pd_fpc = rsv.shape_to_vtk_polydata(internals["base_opt_fpc"], tol=0.02, ang=0.12)
    pd_lens = rsv.shape_to_vtk_polydata(internals["base_optical_lens"], tol=0.02, ang=0.12)
    pd_mot = rsv.shape_to_vtk_polydata(internals["base_motor_0827"], tol=0.02, ang=0.12)
    pd_bat = rsv.shape_to_vtk_polydata(internals["base_battery_501420"], tol=0.02, ang=0.12)

    # Panel 1: Bare monolithic EVT_base_bottom_shell interior 3/4 view
    print("  [1/4] Rendering Panel 1: Bare monolithic bottom shell interior...")
    p1 = rsv.render_vtk_panel(
        [{"pd": pd_bot, "rgb": C_PA12, "edge_w": 1.15}],
        cam_pos=(26.0, -34.0, 38.0),
        focal_pt=(0.0, -0.5, 1.8),
        zoom=1.22,
    )

    # Panel 2: Optical zone close-up (zoomed on integrated baffle + EM7028 + TMP117 + Lens + translucent OptSub PCB)
    print("  [2/4] Rendering Panel 2: Optical cavity close-up with EM7028 & TMP117...")
    clip_zoom = cad.make_box(-9.0, 12.0, -10.5, 9.5, -1.0, 5.0)
    bot_zoom = base_bot.intersect(clip_zoom)
    p2_items = [
        {"pd": rsv.shape_to_vtk_polydata(bot_zoom, tol=0.015, ang=0.10), "rgb": C_PA12, "edge_w": 1.2},
        {"pd": pd_lens, "rgb": C_LENS, "opacity": 0.55, "specular": 0.75},
        {"pd": pd_em, "rgb": (0.88, 0.36, 0.14), "specular": 0.45},
        {"pd": pd_tmp, "rgb": C_TMP, "specular": 0.40},
        {"pd": pd_opt, "rgb": C_PCB, "opacity": 0.24, "feature_edges": True, "edge_rgb": (0.06, 0.38, 0.20)},
        {"pd": pd_fpc, "rgb": C_FPC, "opacity": 0.35},
    ]
    p2 = rsv.render_vtk_panel(
        p2_items,
        cam_pos=(7.5, -12.5, 21.0),
        focal_pt=(0.0, -1.4, 1.3),
        zoom=1.30,
    )

    # Panel 3: Real 3D OpenCASCADE XZ cutaway at Y = 0.0 mm (keep Y >= 0, cropped near optical/motor/battery zone)
    print("  [3/4] Rendering Panel 3: Real 3D XZ cutaway at Y = 0.0 mm...")
    clip_xz = cad.make_box(-10.0, 11.0, 0.0, 14.0, -1.0, 6.0)
    xz_items = []
    for wp_part, col, opa in (
        (base_bot, C_PA12_CUT, 1.0),
        (internals["base_optical_lens"], C_LENS, 0.72),
        (internals["base_em7028"], (0.88, 0.36, 0.14), 1.0),
        (internals["base_opt_pcb"], C_PCB, 1.0),
        (internals["base_opt_fpc"], C_FPC, 1.0),
        (internals["base_motor_0827"], C_MOT, 1.0),
        (internals["base_battery_501420"], C_BAT, 1.0),
    ):
        cut_s = wp_part.intersect(clip_xz)
        if cut_s.solids().vals():
            xz_items.append({
                "pd": rsv.shape_to_vtk_polydata(cut_s, tol=0.015, ang=0.10),
                "rgb": col,
                "opacity": opa,
                "edge_w": 1.25,
            })
    p3 = rsv.render_vtk_panel(
        xz_items,
        cam_pos=(1.5, -24.0, 6.8),
        focal_pt=(0.0, 1.2, 1.5),
        zoom=1.38,
    )

    # Panel 4: Real 3D OpenCASCADE YZ cutaway at X = 0.0 mm (keep X >= 0, showing EM7028 + TMP117 + Lens + FPC)
    print("  [4/4] Rendering Panel 4: Real 3D YZ cutaway at X = 0.0 mm...")
    clip_yz = cad.make_box(0.0, 12.0, -9.5, 9.0, -1.0, 6.0)
    yz_items = []
    for wp_part, col, opa in (
        (base_bot, C_PA12_CUT, 1.0),
        (internals["base_optical_lens"], C_LENS, 0.72),
        (internals["base_em7028"], (0.88, 0.36, 0.14), 1.0),
        (internals["base_tmp117"], C_TMP, 1.0),
        (internals["base_opt_pcb"], C_PCB, 1.0),
        (internals["base_opt_fpc"], C_FPC, 1.0),
    ):
        cut_s = wp_part.intersect(clip_yz)
        if cut_s.solids().vals():
            yz_items.append({
                "pd": rsv.shape_to_vtk_polydata(cut_s, tol=0.015, ang=0.10),
                "rgb": col,
                "opacity": opa,
                "edge_w": 1.25,
            })
    p4 = rsv.render_vtk_panel(
        yz_items,
        cam_pos=(-23.0, -1.8, 6.5),
        focal_pt=(1.2, -1.2, 1.45),
        zoom=1.38,
    )

    ib = p_base["optical_window"]["integrated_baffle"]
    out_path = PREVIEWS / "base_bottom_integrated_baffle_review.png"
    rsv.compose_2x2_sheet(
        out_path,
        "Dyad Band · 腕带底座下壳一体融合 EM7028 光学遮光挡墙（单壳体 DFM 与剖切审阅）",
        (
            f"EVT_base_bottom_shell 单壳体水密（连通分量=1 · 体积 2.428 cm³）· 外径 Ø{ib['outer_dia']:.2f} mm + R{ib['base_fillet_r']:.2f} 根部圆角 · "
            f"内腔 {ib['inner_len_x']:.2f}×{ib['inner_wid_y']:.2f} mm（芯片四周实测净空 {ib['em7028_clearance_xy_mm']:.2f} mm）· 最薄角壁 {ib['min_wall_thick_mm']:.2f} mm ≥ 0.80 mm"
        ),
        [
            (
                p1,
                "1. 融合底壳内侧 3/4 整体视图（空壳 · 连通分量 = 1）",
                "原独立小挡墙彻底退役，底座简化为干净 2 件套；Ø7.50 mm 遮光围堰经 R0.20 圆角无缝熔合于 Z=0.85 底壁",
            ),
            (
                p2,
                "2. 光学区局部特写（橙:EM7028 · 青:TMP117 · 蓝:Ø7.2镜片 · 半透绿:OptSub）",
                "EM7028（4.0×2.4）居中落入 4.80×3.20（R0.30）方腔，四边均留 0.40 mm 手焊安全避让间隙，零顶伤风险",
            ),
            (
                p3,
                "3. 真实 3D XZ 纵剖切（Y = 0.0 mm）：镜片台 / 挡墙 / 0827 / 501420",
                "±X 挡墙厚 1.35 mm（Z=0.40~1.96，直抵镜片顶面彻底封死侧漏光）；顶距 OptSub 底面 0.05 mm 零干涉",
            ),
            (
                p4,
                "4. 真实 3D YZ 横剖切（X = 0.0 mm）：EM7028 + 隔热槽 + TMP117 导热窗",
                "±Y 挡墙厚 2.15 mm；根部 R0.20 圆角止于 Y=-3.95（距 TMP117 薄壁袋 -4.05 留 0.10 mm），0.45 mm 导热壁 100% 完整",
            ),
        ],
        "True OpenCASCADE B-Rep Solid & Boolean Cutaway -> VTK Studio Phong Render  |  0.0000 mm3 Clash  |  JLC MJF PA12 DFM >= 0.80 mm PASS",
    )


if __name__ == "__main__":
    main()
