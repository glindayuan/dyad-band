#!/usr/bin/env python3
"""
Dyad Band v2.2 (Architecture 1 · ECR-002) Studio Hero Panorama & 3D Docking Sequence Renderer.

100% built directly from the frozen OpenCASCADE B-Rep solids in generate_splitband_cad.py + params.json
(ZERO geometry / STL / STEP / DXF modifications!):
  1. mechanical/previews/dyad_v22_panorama_4mode.jpg (2400x1350, 16:9 high-DPI 4-mode VTK panorama poster;
     kept separate from the photoreal README cover mechanical/previews/dyad_render_hero_split.jpg):
     Seamless Apple-style pearl-silver studio cyclorama with soft grounded contact shadows showcasing
     Dyad Band v2.2's "One Device, Three Modes" + ChargeDock v2.2 Single-Set Dual Charging:
       (1) Screenless WHOOP pure-flat band (8.70 mm, full ergonomic 22 mm woven strap, glowing green LED1)
       (2) 1-Second Side-Slide Docked 1.85" AMOLED Smartwatch (18.18 mm, champagne-gold knurled crown)
       (3) Standalone 45-deg Desktop AI Voice Clock Stand + Magnetic Snap-On Flat Back Cover
       (4) ChargeDock v2.2 Single-Set Daily Dual Charging (Left: screenless pure-flat Base + LED1; Right: 1x Screen)
  2. mechanical/previews/arch1_v22_docking_sequence.png (2800x1920, 2x2 step-by-step 3D docking explainer):
       - Panel A: Aligned Ready to Slide (1.00 mm upper shoulder groove + 3 hidden dimples vs 2.81 mm shallow lip + 4x golden plungers, plus underside detail inset)
       - Panel B: Halfway Docked (dx = -14 mm, camera hot-shoe shoulder hug, 22 mm WHOOP strap never removed!)
       - Panel C: Fully Locked (dx = 0 mm, 4x golden plungers snapped into dimples, 18.18 mm flush fit)
       - Panel D: Real 3D YZ B-Rep Cutaway at X = +8.50 mm (90-deg flat 0.84/~0.85 mm horizontal bite blocking vertical pull-out + 1.91 mm solid backing wall!)

Run via:
  xvfb-run -a python3 -B mechanical/scripts/render_v22_readme_and_docking.py
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cadquery as cq
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import vtk
from vtk.util import numpy_support

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_splitband_cad as cad
import render_arch1_v22_visuals as rv

MECH_ROOT = Path(__file__).resolve().parent.parent
PARAMS = json.loads((MECH_ROOT / "params.json").read_text(encoding="utf-8"))
PREVIEWS = MECH_ROOT / "previews"
PREVIEWS.mkdir(parents=True, exist_ok=True)


# =============================================================================
# SHARED STUDIO 3D GEOMETRY & VTK RGBA RENDERER
# =============================================================================

def build_whoop_full_loop_strap(p_base):
    """
    Build a realistic full ergonomic closed-loop 22 mm WHOOP woven knit strap wrapping cleanly
    around both pin axes (+/-22.85, Z=3.50) with brushed titanium C-clasp sleeves.
    Strictly clears Base bottom (Z>=0), lug cheeks (|Y|>=11.20), and Screen shallow lip (Z>=5.97)!
    """
    lug = p_base["whoop_lug"]
    px = lug["pin_x"]       # 22.85
    pz = lug["pin_z"]       # 3.50
    strap_w = 21.4          # comfortably inside 22.4 mm lug gap

    # Smooth ergonomic wrist oval arc from +X pin (+43.5 deg) around bottom (-90 deg) to -X pin (-223.5 deg)
    cx_e, cz_e = 0.0, -10.0
    rx, rz = 31.50, 19.60
    ang_start = math.radians(43.5)
    ang_end = math.radians(-223.5)
    n_pts = 72
    half_th = 1.05          # 2.10 mm thick woven knit band

    outer_pts = []
    inner_pts = []
    for i in range(n_pts + 1):
        t = i / n_pts
        a = ang_start + t * (ang_end - ang_start)
        x = cx_e + rx * math.cos(a)
        z = cz_e + rz * math.sin(a)
        # Outward normal of ellipse: (cos(a)/rx, sin(a)/rz)
        nx = math.cos(a) / rx
        nz = math.sin(a) / rz
        nl = math.hypot(nx, nz)
        nx, nz = nx / nl, nz / nl
        outer_pts.append((x + nx * half_th, z + nz * half_th))
        inner_pts.append((x - nx * half_th, z - nz * half_th))

    poly = outer_pts + list(reversed(inner_pts))
    strap_loop = (
        cq.Workplane("XZ")
        .workplane(offset=-strap_w / 2.0)
        .polyline(poly)
        .close()
        .extrude(strap_w)
    )

    # Subtle edge stitching accent rails on strap +/-Y edges for woven tactile depth
    ribs = []
    for sy in (-strap_w / 2.0 + 0.6, strap_w / 2.0 - 0.6):
        rib = (
            cq.Workplane("XZ")
            .workplane(offset=sy - 0.25)
            .polyline(outer_pts + list(reversed([(p[0] * 0.992, p[1] * 0.992 - 0.08) for p in outer_pts])))
            .close()
            .extrude(0.50)
        )
        ribs.append(rib)

    # Brushed titanium C-clasp sleeves wrapping around both WHOOP pins (Z_max = 4.65 << 5.97 Screen lip!)
    clasps = []
    for sx in (-1.0, +1.0):
        x0 = min(sx * (px - 1.05), sx * (px + 2.35))
        x1 = max(sx * (px - 1.05), sx * (px + 2.35))
        clasp = cad.make_rounded_prism(x1 - x0, strap_w + 0.30, pz - 1.15, pz + 1.15, r=0.55, cx=(x0 + x1) / 2.0, cy=0.0)
        clasps.append(clasp)
    clasp_u = clasps[0].union(clasps[1])
    return strap_loop, clasp_u


def build_golden_plungers_full(p_base, p_scr, internals):
    """Build all 4 stainless ball plungers (cylinder body + protruding spherical ball) in golden finish."""
    pl = p_scr["plunger"]
    y_in = p_base["body_wid_y"] / 2.0 + p_scr["rail_tongue"]["g_wall"]  # 13.18
    sol = internals["screen_plungers_4x"]
    for sgn in (-1.0, 1.0):
        for px in pl["xs"]:
            # Protruding golden steel ball peeking inward past y_in=13.18 toward base dimple (|Y|=12.82..13.18)
            ball = cq.Workplane("XY").newObject([
                cq.Solid.makeSphere(pl["ball_dia"] / 2.0, cq.Vector(px, sgn * (y_in - 0.14), pl["z_rel_base"]))
            ])
            sol = sol.union(ball)
    return sol


def build_dimple_highlight_rings(p_base):
    """Thin luminous coral-amber accent rings sitting cleanly at the 3 base dimple mouths on both +/-Y sides."""
    bw = p_base["body_wid_y"] / 2.0
    dimp = p_base["detent_dimples"]
    r_out = dimp["mouth_dia"] / 2.0 + 0.24
    r_in = dimp["mouth_dia"] / 2.0 - 0.04
    rings = []
    for sgn in (-1.0, +1.0):
        for dx in dimp["xs"]:
            c_out = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(r_out, 0.14, cq.Vector(dx, sgn * (bw - 0.06), dimp["z"]), cq.Vector(0, sgn, 0))
            ])
            c_in = cq.Workplane("XY").newObject([
                cq.Solid.makeCylinder(r_in, 0.30, cq.Vector(dx, sgn * (bw - 0.12), dimp["z"]), cq.Vector(0, sgn, 0))
            ])
            rings.append(c_out.cut(c_in))
    u = rings[0]
    for r in rings[1:]:
        u = u.union(r)
    return u


def build_shoulder_groove_accent(p_base):
    """Ultra-thin anodized teal accent ribbon lining the inner root of Base's 1.00 mm upper shoulder groove."""
    bl = p_base["body_len_x"] - 3.6
    sr = p_base["shoulder_rail"]
    y_root = sr["root_abs_y"]  # 12.00
    parts = []
    for sgn in (-1.0, +1.0):
        y0 = min(sgn * y_root, sgn * (y_root + 0.08))
        y1 = max(sgn * y_root, sgn * (y_root + 0.08))
        parts.append(cad.make_box(-bl / 2.0, bl / 2.0, y0, y1, sr["z_min"] + 0.05, sr["z_max"] - 0.05))
    return parts[0].union(parts[1])


def render_vtk_rgba(
    items,
    cam_pos,
    focal_pt,
    view_up=(0, 0, 1),
    size=(1200, 900),
    zoom=1.15,
    parallel=False,
    studio_rig="hero",
    bg_rgba=None,
    return_projector=False,
):
    """
    2x supersampled VTK 9.3 offscreen renderer supporting true transparent RGBA output
    (or soft gradient studio background) + exact World->Pixel projection matrix!
    """
    ss = 2
    rw = vtk.vtkRenderWindow()
    rw.SetOffScreenRendering(1)
    rw.SetSize(size[0] * ss, size[1] * ss)
    rw.SetMultiSamples(4)
    if bg_rgba is None:
        rw.SetAlphaBitPlanes(1)

    ren = vtk.vtkRenderer()
    if bg_rgba is None:
        ren.SetBackground(0.0, 0.0, 0.0)
        ren.SetBackgroundAlpha(0.0)
    else:
        ren.GradientBackgroundOn()
        ren.SetBackground(*bg_rgba[0])
        ren.SetBackground2(*bg_rgba[1])
    ren.UseDepthPeelingOn()
    ren.SetMaximumNumberOfPeels(8)
    ren.SetOcclusionRatio(0.04)
    rw.AddRenderer(ren)

    ren.AutomaticLightCreationOff()
    if studio_rig == "hero":
        # 5-point Apple-style studio softbox lighting (warm key upper-left, cool fill, crisp rim, floor bounce)
        lights = (
            ((-135, -140, 210), (1.00, 0.99, 0.96), 1.05),   # Key softbox
            ((165, -70, 130), (0.88, 0.94, 1.00), 0.62),     # Cool sky fill
            ((40, 175, 135), (1.00, 0.98, 0.95), 0.56),      # Crisp rim edge highlight
            ((0, -40, -165), (0.90, 0.93, 0.97), 0.34),      # Tabletop bounce light
            ((145, 95, 45), (1.00, 0.95, 0.86), 0.32),       # Warm gold-crown kicker
        )
    else:
        # High-clarity technical studio lighting for docking & cutaway diagrams
        lights = (
            ((140, 145, 195), (1.00, 0.99, 0.96), 1.00),
            ((-150, -90, 135), (0.88, 0.94, 1.00), 0.60),
            ((10, -160, 70), (0.96, 0.98, 1.00), 0.44),
            ((-80, 130, -110), (0.94, 0.96, 1.00), 0.34),
        )
    for pos, col, inten in lights:
        lt = vtk.vtkLight()
        lt.SetPosition(*pos)
        lt.SetFocalPoint(*focal_pt)
        lt.SetColor(*col)
        lt.SetIntensity(inten)
        ren.AddLight(lt)

    for it in items:
        pd = it["pd"]
        tex = it.get("tex", None)
        actor = rv.make_actor(
            pd,
            it.get("rgb", (0.3, 0.3, 0.3)),
            opacity=it.get("opacity", 1.0),
            ambient=it.get("ambient", 0.24),
            diffuse=it.get("diffuse", 0.74),
            specular=it.get("specular", 0.34),
            spec_power=it.get("spec_power", 34.0),
            tex=tex,
        )
        ren.AddActor(actor)
        if it.get("feature_edges", False):
            ren.AddActor(rv.add_feature_edges_actor(
                pd,
                rgb=it.get("edge_rgb", (0.10, 0.13, 0.18)),
                line_w=it.get("edge_w", 0.85) * ss * 0.58,
                angle=it.get("edge_angle", 36.0),
            ))

    cam = ren.GetActiveCamera()
    cam.SetPosition(*cam_pos)
    cam.SetFocalPoint(*focal_pt)
    cam.SetViewUp(*view_up)
    if parallel:
        cam.ParallelProjectionOn()
    cam.SetViewAngle(24.0)
    ren.ResetCamera()
    dist = cam.GetDistance()
    vdir = np.array(cam_pos, dtype=float) - np.array(focal_pt, dtype=float)
    vdir = vdir / np.linalg.norm(vdir)
    cam.SetFocalPoint(*focal_pt)
    cam.SetPosition(*(np.array(focal_pt, dtype=float) + vdir * dist))
    cam.SetViewUp(*view_up)
    cam.Zoom(zoom)
    ren.ResetCameraClippingRange()

    rw.Render()
    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(rw)
    if bg_rgba is None:
        w2i.SetInputBufferTypeToRGBA()
    else:
        w2i.SetInputBufferTypeToRGB()
    w2i.ReadFrontBufferOff()
    w2i.Update()

    vimg = w2i.GetOutput()
    w, h, _ = vimg.GetDimensions()
    nc = 4 if bg_rgba is None else 3
    arr = numpy_support.vtk_to_numpy(vimg.GetPointData().GetScalars()).reshape(h, w, nc)
    arr = np.flipud(arr)
    img = Image.fromarray(arr, mode="RGBA" if nc == 4 else "RGB").resize(size, Image.Resampling.LANCZOS)

    if return_projector:
        mat = cam.GetCompositeProjectionTransformMatrix(ren.GetTiledAspectRatio(), -1.0, 1.0)
        m_np = np.array([[mat.GetElement(r, c) for c in range(4)] for r in range(4)], dtype=np.float64)
        rw.Finalize()
        def proj(wx, wy, wz):
            v = m_np @ np.array([wx, wy, wz, 1.0], dtype=np.float64)
            ndc_x, ndc_y = v[0] / v[3], v[1] / v[3]
            px = (ndc_x * 0.5 + 0.5) * size[0]
            py = (1.0 - (ndc_y * 0.5 + 0.5)) * size[1]
            return (px, py)
        return img, proj

    rw.Finalize()
    return img


def composite_with_studio_shadow(canvas_rgba: Image.Image, obj_rgba: Image.Image, dest_cx: int, ground_y: int, scale: float = 1.0):
    """
    Trim RGBA object tightly, resize to scale, synthesize dual-layer photographic studio contact
    + directional cast shadows at ground_y, and alpha-composite seamlessly onto the cyclorama canvas!
    """
    bbox = obj_rgba.getbbox()
    if bbox is None:
        return (dest_cx, ground_y, dest_cx, ground_y)
    crop = obj_rgba.crop(bbox)
    cw, ch = crop.size
    nw, nh = max(1, int(round(cw * scale))), max(1, int(round(ch * scale)))
    crop = crop.resize((nw, nh), Image.Resampling.LANCZOS)

    x0 = int(round(dest_cx - nw / 2.0))
    y0 = int(round(ground_y - nh))

    # Build dual-layer ground shadow from object silhouette projected onto studio tabletop!
    alpha = crop.split()[3]
    # Layer 1: Wide soft directional cast shadow (key light upper-left -> shadow shifts gently bottom-right)
    sh_w = int(nw * 1.06)
    sh_h = max(24, int(nh * 0.24))
    a_wide = alpha.resize((sh_w, sh_h), Image.Resampling.BILINEAR)
    pad_w = 72
    wide_mask = Image.new("L", (sh_w + pad_w * 2, sh_h + pad_w * 2), 0)
    wide_mask.paste(a_wide, (pad_w, pad_w))
    wide_mask = wide_mask.filter(ImageFilter.GaussianBlur(radius=28))
    wide_arr = (np.array(wide_mask, dtype=np.float32) * 0.22).clip(0, 255).astype(np.uint8)
    wide_rgba = Image.new("RGBA", wide_mask.size, (18, 28, 44, 0))
    wide_rgba.putalpha(Image.fromarray(wide_arr, mode="L"))
    canvas_rgba.alpha_composite(
        wide_rgba,
        dest=(int(dest_cx - sh_w / 2.0 - pad_w + 18), int(ground_y - sh_h * 0.56 - pad_w + 6)),
    )

    # Layer 2: Tight crisp ambient-occlusion contact shadow right under footprint
    ao_w = int(nw * 0.84)
    ao_h = max(14, int(nh * 0.11))
    # Weight lower 35% of silhouette for crisp contact footprint!
    low_band = alpha.crop((0, int(nh * 0.62), nw, nh)).resize((ao_w, ao_h), Image.Resampling.BILINEAR)
    pad_a = 28
    ao_mask = Image.new("L", (ao_w + pad_a * 2, ao_h + pad_a * 2), 0)
    ao_mask.paste(low_band, (pad_a, pad_a))
    ao_mask = ao_mask.filter(ImageFilter.GaussianBlur(radius=10))
    ao_arr = (np.array(ao_mask, dtype=np.float32) * 0.34).clip(0, 255).astype(np.uint8)
    ao_rgba = Image.new("RGBA", ao_mask.size, (12, 18, 30, 0))
    ao_rgba.putalpha(Image.fromarray(ao_arr, mode="L"))
    canvas_rgba.alpha_composite(
        ao_rgba,
        dest=(int(dest_cx - ao_w / 2.0 - pad_a + 4), int(ground_y - ao_h * 0.55 - pad_a + 2)),
    )

    # Composite sharp hardware object on top!
    canvas_rgba.alpha_composite(crop, dest=(x0, y0))
    return (x0, y0, x0 + nw, y0 + nh)


def draw_arrow_head(draw: ImageDraw.ImageDraw, p0, p1, color, width=3, head_len=14, head_w=8):
    """Draw a crisp anti-aliased-look vector line with filled arrowhead pointing at p1."""
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 1e-3:
        return
    ux, uy = dx / L, dy / L
    px, py = -uy, ux
    # Stop shaft slightly before tip so arrowhead stays razor sharp
    sx, sy = x1 - ux * (head_len * 0.72), y1 - uy * (head_len * 0.72)
    draw.line([(x0, y0), (sx, sy)], fill=color, width=width)
    tip = (x1, y1)
    left = (x1 - ux * head_len + px * head_w, y1 - uy * head_len + py * head_w)
    right = (x1 - ux * head_len - px * head_w, y1 - uy * head_len - py * head_w)
    draw.polygon([tip, left, right], fill=color)


def draw_callout_card(draw: ImageDraw.ImageDraw, box, title, sub, border_rgb, bg_rgb=(255, 255, 255), title_rgb=(15, 23, 42), sub_rgb=(71, 85, 105), f_title=None, f_sub=None):
    x0, y0, x1, y1 = box
    draw.rounded_rectangle([(x0, y0), (x1, y1)], radius=12, fill=bg_rgb, outline=border_rgb, width=3)
    draw.text((x0 + 16, y0 + 11), title, fill=title_rgb, font=f_title)
    if sub:
        draw.text((x0 + 16, y0 + 42), sub, fill=sub_rgb, font=f_sub)


def build_all_v22_polydata():
    """Build & finely tessellate all frozen v2.2 OpenCASCADE B-Rep solids once."""
    p_base, p_scr, p_acc, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["accessories"], PARAMS["dock"]
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 8.78

    base_top, base_bot = cad.build_base_evt_shells(p_base)
    scr_back, scr_bezel = cad.build_screen_v2_shell(p_base, p_scr, delta_mm=0.0, dummy=False)
    crown_cap = cad.build_screen_v2_crown_cap(p_base, p_scr)
    side_btn = cad.build_screen_v2_side_button(p_base, p_scr)
    flat_cover = cad.build_screen_flat_back_cover(p_acc)
    desk_stand = cad.build_screen_desk_stand_45deg(p_base, p_scr, p_acc)
    dock = cad.build_charging_dock(p_base, p_scr, p_dock)
    internals = cad.build_internal_reference_solids(p_base, p_scr, p_dock, p_acc)

    strap_loop, clasp_u = build_whoop_full_loop_strap(p_base)
    led1_core, led1_halo = rv.build_led1_glow_solids(p_base)
    plungers_full = build_golden_plungers_full(p_base, p_scr, internals)
    dimple_rings = build_dimple_highlight_rings(p_base)
    groove_accent = build_shoulder_groove_accent(p_base)

    # Screen 3-Pin gold contacts
    sc3_list = [
        cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(0.90, 0.70, cq.Vector(cx, cy, z_deck), cq.Vector(0, 0, 1))
        ])
        for cx, cy in p_scr["contacts_3pin"]["centers_xy"]
    ]
    scr_pins_wp = sc3_list[0].union(sc3_list[1]).union(sc3_list[2])

    solids = {
        "base_top": base_top,
        "base_bot": base_bot,
        "scr_back": scr_back,
        "scr_bezel": scr_bezel,
        "crown_cap": crown_cap,
        "side_btn": side_btn,
        "flat_cover": flat_cover,
        "desk_stand": desk_stand,
        "dock": dock,
        "internals": internals,
        "strap_loop": strap_loop,
        "clasp_u": clasp_u,
        "led1_core": led1_core,
        "led1_halo": led1_halo,
        "plungers_full": plungers_full,
        "dimple_rings": dimple_rings,
        "groove_accent": groove_accent,
        "scr_pins_wp": scr_pins_wp,
    }

    pd = {
        "base_top": rv.shape_to_vtk_polydata(base_top, tol=0.015, ang=0.09),
        "base_bot": rv.shape_to_vtk_polydata(base_bot, tol=0.015, ang=0.09),
        "whoop_pins": rv.shape_to_vtk_polydata(internals["base_whoop_pins"], tol=0.015, ang=0.10),
        "base_lens": rv.shape_to_vtk_polydata(internals["base_optical_lens"], tol=0.015, ang=0.10),
        "strap_loop": rv.shape_to_vtk_polydata(strap_loop, tol=0.025, ang=0.12),
        "clasp_u": rv.shape_to_vtk_polydata(clasp_u, tol=0.015, ang=0.10),
        "led1_core": rv.shape_to_vtk_polydata(led1_core, tol=0.012, ang=0.09),
        "led1_halo": rv.shape_to_vtk_polydata(led1_halo, tol=0.012, ang=0.09),
        "scr_back": rv.shape_to_vtk_polydata(scr_back, tol=0.015, ang=0.09),
        "scr_bezel": rv.shape_to_vtk_polydata(scr_bezel, tol=0.015, ang=0.09),
        "crown_cap": rv.shape_to_vtk_polydata(crown_cap, tol=0.012, ang=0.08),
        "side_btn": rv.shape_to_vtk_polydata(side_btn, tol=0.012, ang=0.09),
        "scr_amoled": rv.shape_to_vtk_polydata(internals["screen_amoled_185"], tol=0.015, ang=0.10),
        "scr_pipe": rv.shape_to_vtk_polydata(internals["screen_als_lightpipe"], tol=0.012, ang=0.09),
        "scr_pins": rv.shape_to_vtk_polydata(scr_pins_wp, tol=0.012, ang=0.10),
        "plungers_full": rv.shape_to_vtk_polydata(plungers_full, tol=0.012, ang=0.09),
        "dimple_rings": rv.shape_to_vtk_polydata(dimple_rings, tol=0.012, ang=0.10),
        "groove_accent": rv.shape_to_vtk_polydata(groove_accent, tol=0.015, ang=0.12),
        "flat_cover": rv.shape_to_vtk_polydata(flat_cover, tol=0.015, ang=0.09),
        "fc_mags": rv.shape_to_vtk_polydata(internals["flat_cover_magnets_2x"], tol=0.015, ang=0.12),
        "desk_stand": rv.shape_to_vtk_polydata(desk_stand, tol=0.018, ang=0.10),
        "dock": rv.shape_to_vtk_polydata(dock, tol=0.018, ang=0.10),
    }

    am = p_scr["amoled_185"]
    z_ui = z_deck + am["z_local_max"] + 0.04
    pd["ui_watch_pd"], pd["ui_watch_tex"] = rv.make_amoled_texture_actor(am["len_x"], am["wid_y"], z_ui, mode="watch")
    pd["ui_clock_pd"], pd["ui_clock_tex"] = rv.make_amoled_texture_actor(am["len_x"], am["wid_y"], z_ui, mode="clock")
    pd["ui_charge_pd"], pd["ui_charge_tex"] = rv.make_amoled_texture_actor(am["len_x"], am["wid_y"], z_ui, mode="charging")
    return solids, pd


# =============================================================================
# DELIVERABLE 2: 4-MODE STUDIO PANORAMA POSTER (dyad_v22_panorama_4mode.jpg)
# =============================================================================

def generate_readme_hero_poster(pd):
    print("\n=== [1/2] Rendering 4-Mode Studio Panorama Poster: dyad_v22_panorama_4mode.jpg ===")
    p_base, p_scr, p_acc, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["accessories"], PARAMS["dock"]
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 8.78

    # Studio luxury material palette (subtle matte PA12 / titanium / brushed champagne-gold)
    C_BASE_TOP = (0.20, 0.23, 0.28)
    C_BASE_BOT = (0.31, 0.36, 0.43)
    C_STRAP = (0.14, 0.16, 0.19)
    C_CLASP = (0.70, 0.74, 0.80)
    C_TITAN = (0.76, 0.80, 0.85)
    C_SCR_BACK = (0.26, 0.31, 0.38)
    C_SCR_BEZ = (0.12, 0.15, 0.20)
    C_CROWN = (0.85, 0.65, 0.24)
    C_COVER = (0.50, 0.56, 0.64)
    C_STAND = (0.25, 0.29, 0.36)
    C_DOCK = (0.26, 0.30, 0.37)
    C_LED = (0.12, 0.99, 0.50)
    C_LED_H = (0.18, 1.00, 0.56)
    C_MAG = (0.34, 0.54, 0.82)

    # --- Hero 1: Mode (1) Screenless WHOOP Pure-Flat Band (8.70 mm) ---
    print("  [1/4] Hero 1: Screenless WHOOP Pure-Flat Band (8.70 mm)...")
    def r1(poly):
        # rot_z = -124 deg angles the full ergonomic oval woven strap in a sculptural 3/4 side silhouette
        # while turning the +Y flank (glowing green LED1 & upper shoulder waistline) straight toward the camera!
        return rv.transform_polydata(poly, rot_z=-124.0)
    h1_items = [
        {"pd": r1(pd["base_bot"]), "rgb": C_BASE_BOT, "specular": 0.34, "spec_power": 36.0},
        {"pd": r1(pd["base_top"]), "rgb": C_BASE_TOP, "specular": 0.48, "spec_power": 44.0},
        {"pd": r1(pd["whoop_pins"]), "rgb": C_TITAN, "specular": 0.80, "spec_power": 60.0},
        {"pd": r1(pd["led1_core"]), "rgb": C_LED, "ambient": 0.98, "diffuse": 0.12},
        {"pd": r1(pd["led1_halo"]), "rgb": C_LED_H, "opacity": 0.50, "ambient": 1.0, "diffuse": 0.0},
        {"pd": r1(pd["strap_loop"]), "rgb": C_STRAP, "specular": 0.08, "diffuse": 0.82, "ambient": 0.22},
        {"pd": r1(pd["clasp_u"]), "rgb": C_CLASP, "specular": 0.72, "spec_power": 56.0},
    ]
    h1_rgba = render_vtk_rgba(h1_items, cam_pos=(52, -76, 48), focal_pt=(0, 0, -9.5), size=(980, 980), zoom=1.20)

    # --- Hero 2: Mode (2) 1-Second Docked 1.85" AMOLED Smartwatch (18.18 mm, Center Featured!) ---
    print("  [2/4] Hero 2: 1-Second Docked 1.85\" AMOLED Smartwatch (18.18 mm)...")
    def r2(poly):
        # rot_z = -90 puts 12 o'clock (-X) to +Y (top), 6 o'clock (+X) to -Y (bottom), 3 o'clock crown (+Y) to +X (right)!
        return rv.transform_polydata(poly, rot_z=-90.0)
    h2_items = [
        {"pd": r2(pd["base_bot"]), "rgb": C_BASE_BOT, "specular": 0.34},
        {"pd": r2(pd["base_top"]), "rgb": C_BASE_TOP, "specular": 0.42},
        {"pd": r2(pd["whoop_pins"]), "rgb": C_TITAN, "specular": 0.80},
        {"pd": r2(pd["led1_core"]), "rgb": C_LED, "ambient": 0.98, "diffuse": 0.12},
        {"pd": r2(pd["led1_halo"]), "rgb": C_LED_H, "opacity": 0.45, "ambient": 1.0, "diffuse": 0.0},
        {"pd": r2(pd["strap_loop"]), "rgb": C_STRAP, "specular": 0.08, "diffuse": 0.82, "ambient": 0.22},
        {"pd": r2(pd["clasp_u"]), "rgb": C_CLASP, "specular": 0.72, "spec_power": 56.0},
        {"pd": r2(pd["scr_back"]), "rgb": C_SCR_BACK, "specular": 0.42, "spec_power": 42.0},
        {"pd": r2(pd["scr_bezel"]), "rgb": C_SCR_BEZ, "specular": 0.54, "spec_power": 52.0},
        {"pd": r2(pd["scr_amoled"]), "rgb": (0.04, 0.07, 0.11), "specular": 0.92, "spec_power": 96.0},
        {"pd": r2(pd["ui_watch_pd"]), "tex": pd["ui_watch_tex"]},
        {"pd": r2(pd["scr_pipe"]), "rgb": (0.58, 0.88, 1.0), "specular": 0.80},
        {"pd": r2(pd["crown_cap"]), "rgb": C_CROWN, "specular": 0.86, "spec_power": 68.0},
        {"pd": r2(pd["side_btn"]), "rgb": C_TITAN, "specular": 0.72, "spec_power": 56.0},
        {"pd": r2(pd["plungers_full"]), "rgb": (0.86, 0.70, 0.26), "specular": 0.80},
    ]
    h2_rgba = render_vtk_rgba(h2_items, cam_pos=(54, -76, 62), focal_pt=(0, 0, -4.5), size=(1060, 1060), zoom=1.18)

    # --- Hero 3: Mode (3) 45-deg Desk Clock / AI Voice Stand + Magnetic Flat Back Cover ---
    print("  [3/4] Hero 3: 45-deg Desktop AI Clock Stand + Magnetic Flat Back Cover...")
    ds = p_acc["desk_stand_45deg"]
    yc, zc = ds["cradle_center_yz"]
    tilt = ds["tilt_deg"]
    def to_stand(poly):
        return rv.transform_polydata(poly, pre_trans=(0, 0, -z_deck), rot_z=-90.0, rot_x=tilt, trans=(0.0, yc, zc))
    # Stage the magnetic snap-on Flat Back Cover cleanly beside the stand on tabletop (Z=0, generous clearance!)
    def to_cover_beside(poly):
        return rv.transform_polydata(poly, rot_z=-70.0, trans=(-39.5, -8.5, 0.0))

    h3_items = [
        {"pd": pd["desk_stand"], "rgb": C_STAND, "specular": 0.36, "spec_power": 38.0},
        {"pd": to_stand(pd["scr_back"]), "rgb": C_SCR_BACK, "specular": 0.42},
        {"pd": to_stand(pd["scr_bezel"]), "rgb": C_SCR_BEZ, "specular": 0.54},
        {"pd": to_stand(pd["scr_amoled"]), "rgb": (0.04, 0.07, 0.11), "specular": 0.90, "spec_power": 92.0},
        {"pd": to_stand(pd["ui_clock_pd"]), "tex": pd["ui_clock_tex"]},
        {"pd": to_stand(pd["scr_pipe"]), "rgb": (0.58, 0.88, 1.0)},
        {"pd": to_stand(pd["crown_cap"]), "rgb": C_CROWN, "specular": 0.86, "spec_power": 68.0},
        {"pd": to_stand(pd["side_btn"]), "rgb": C_TITAN, "specular": 0.72},
        # Flat Back Cover staged cleanly beside pedestal showing its 2 diagonal ME-HC-1 magnets!
        {"pd": to_cover_beside(pd["flat_cover"]), "rgb": C_COVER, "specular": 0.44, "spec_power": 42.0},
        {"pd": to_cover_beside(pd["fc_mags"]), "rgb": C_MAG, "specular": 0.75, "spec_power": 64.0},
    ]
    h3_rgba = render_vtk_rgba(h3_items, cam_pos=(46, -96, 52), focal_pt=(-14.0, -2.0, 17.5), size=(1080, 940), zoom=1.22)

    # --- Hero 4: ChargeDock v2.2 Single-Set Daily Dual Charging (Screenless Base Left + 1x Screen Right!) ---
    print("  [4/4] Hero 4: ChargeDock v2.2 Single-Set Daily Dual Charging...")
    bay_z = p_dock["bay_floor_z"]
    bx, by = p_dock["base_origin_in_dock_xy"]
    sx = p_dock["screen_bay_center_xy"][0]
    z_seat = z_deck - p_scr["anti_rock_feet"]["protrusion_z"]

    def to_left(poly):
        return rv.transform_polydata(poly, rot_z=-90.0, trans=(bx, by, bay_z))
    def to_right(poly):
        return rv.transform_polydata(poly, rot_z=-90.0, trans=(sx, 0.0, bay_z - z_seat))

    h4_items = [
        {"pd": pd["dock"], "rgb": C_DOCK, "specular": 0.36, "spec_power": 38.0},
        # Left Bay: Screenless WHOOP pure-flat Base face-up + glowing emerald LED1!
        {"pd": to_left(pd["base_bot"]), "rgb": C_BASE_BOT},
        {"pd": to_left(pd["base_top"]), "rgb": C_BASE_TOP, "specular": 0.48, "spec_power": 44.0},
        {"pd": to_left(pd["base_lens"]), "rgb": (0.14, 0.56, 0.72), "specular": 0.85},
        {"pd": to_left(pd["whoop_pins"]), "rgb": C_TITAN, "specular": 0.80},
        {"pd": to_left(pd["led1_core"]), "rgb": C_LED, "ambient": 0.98, "diffuse": 0.12},
        {"pd": to_left(pd["led1_halo"]), "rgb": C_LED_H, "opacity": 0.50, "ambient": 1.0, "diffuse": 0.0},
        # Right Bay: The ONLY 1 Screen v2.2 glowing with emerald charging UI!
        {"pd": to_right(pd["scr_back"]), "rgb": C_SCR_BACK},
        {"pd": to_right(pd["scr_bezel"]), "rgb": C_SCR_BEZ, "specular": 0.52},
        {"pd": to_right(pd["scr_amoled"]), "rgb": (0.04, 0.07, 0.11), "specular": 0.90},
        {"pd": to_right(pd["ui_charge_pd"]), "tex": pd["ui_charge_tex"]},
        {"pd": to_right(pd["scr_pipe"]), "rgb": (0.58, 0.88, 1.0)},
        {"pd": to_right(pd["crown_cap"]), "rgb": C_CROWN, "specular": 0.86, "spec_power": 68.0},
        {"pd": to_right(pd["side_btn"]), "rgb": C_TITAN, "specular": 0.72},
    ]
    h4_rgba = render_vtk_rgba(h4_items, cam_pos=(26, -110, 68), focal_pt=(0, 3, 12.5), size=(1020, 880), zoom=1.22)

    # =========================================================================
    # COMPOSE 2400x1350 (16:9) PEARL-SILVER STUDIO CYCLORAMA POSTER
    # =========================================================================
    W, H = 2400, 1350
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    # Smooth architectural cyclorama gradient: bright top wall -> soft horizon -> light studio floor
    horizon = 845.0
    bg = np.zeros((H, W, 3), dtype=np.float32)
    t_wall = np.clip(yy / horizon, 0.0, 1.0)
    t_floor = np.clip((yy - horizon) / (H - horizon), 0.0, 1.0)

    wall_top = np.array([247.0, 249.0, 252.0])
    wall_hor = np.array([232.0, 237.0, 244.0])
    floor_top = np.array([236.0, 240.0, 246.0])
    floor_bot = np.array([225.0, 231.0, 239.0])

    mask_wall = (yy <= horizon)[:, :, None]
    bg_wall = wall_top * (1.0 - t_wall[:, :, None] ** 1.35) + wall_hor * (t_wall[:, :, None] ** 1.35)
    bg_floor = floor_top * (1.0 - t_floor[:, :, None]) + floor_bot * t_floor[:, :, None]
    bg = np.where(mask_wall, bg_wall, bg_floor)

    # Soft studio softbox radial spotlight centered gently behind the hero lineup
    rad = np.sqrt(((xx - W * 0.48) / (W * 0.56)) ** 2 + ((yy - H * 0.46) / (H * 0.52)) ** 2)
    spot = np.clip(1.0 - rad, 0.0, 1.0) ** 1.7
    bg += spot[:, :, None] * np.array([10.0, 11.0, 13.0])

    # Subtle soft horizon blend band so cyclorama curve feels seamless like a real photo sweep
    h_band = np.exp(-((yy - horizon) / 48.0) ** 2)
    bg -= h_band[:, :, None] * np.array([5.5, 5.0, 4.0])

    canvas = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")

    # Stage all 4 heroes along the unified studio tabletop ground line with balanced flagship stature & breathing room!
    ground_y = 972
    b1 = composite_with_studio_shadow(canvas, h1_rgba, dest_cx=310, ground_y=ground_y - 4, scale=0.66)
    b2 = composite_with_studio_shadow(canvas, h2_rgba, dest_cx=868, ground_y=ground_y + 12, scale=0.69)
    b3 = composite_with_studio_shadow(canvas, h3_rgba, dest_cx=1450, ground_y=ground_y - 4, scale=0.66)
    b4 = composite_with_studio_shadow(canvas, h4_rgba, dest_cx=2088, ground_y=ground_y - 16, scale=0.63)

    # Crisp editorial minimalist typography overlay
    dr = ImageDraw.Draw(canvas)
    f_brand = rv.get_font(54, bold=True)
    f_tag = rv.get_font(22, bold=True)
    f_sub = rv.get_font(22, bold=False)
    f_spec = rv.get_font(18, bold=True)
    f_card_num = rv.get_font(20, bold=True)
    f_card_t = rv.get_font(26, bold=True)
    f_card_s = rv.get_font(19, bold=False)
    f_flow = rv.get_font(18, bold=True)
    f_foot = rv.get_font(17, bold=False)

    # Top Masthead with dynamic pill width (zero text clipping!)
    dr.text((76, 48), "DYAD BAND v2.2", fill=(15, 23, 42), font=f_brand)
    tag_txt = "一机三态 · 开源分体穿戴"
    tw_tag = dr.textlength(tag_txt, font=f_tag)
    tx_tag = 528
    dr.rounded_rectangle([(tx_tag, 60), (tx_tag + int(tw_tag) + 46, 104)], radius=22, fill=(13, 148, 136))
    dr.text((tx_tag + 23, 68), tag_txt, fill=(255, 255, 255), font=f_tag)
    dr.text(
        (78, 120),
        "WHOOP 8.70 mm 纯平无屏腕带  ×  1 秒侧肩滑入 1.85\" 智能手表  ×  45° 桌面 AI 语音座  ×  单套双位充电座",
        fill=(71, 85, 105),
        font=f_sub,
    )

    # Right-top understated engineering proof pills
    specs = [
        ("ARCH 1 · ECR-002", (241, 245, 249), (51, 65, 85)),
        ("215/215 B-Rep 零干涉", (204, 251, 241), (15, 118, 110)),
        ("4× PCB 字节级零改动", (224, 242, 254), (3, 105, 161)),
    ]
    sx_cur = W - 76
    for txt, bg_c, fg_c in reversed(specs):
        tw = dr.textlength(txt, font=f_spec)
        pw_p = int(tw) + 34
        dr.rounded_rectangle([(sx_cur - pw_p, 60), (sx_cur, 100)], radius=20, fill=bg_c)
        dr.text((sx_cur - pw_p + 17, 69), txt, fill=fg_c, font=f_spec)
        sx_cur -= pw_p + 14

    dr.line([(76, 168), (W - 76, 168)], fill=(210, 218, 229), width=2)

    # Whisper-clean directional mode-flow pills floating neatly between stages
    flow_y = 250
    for fx, ftxt, fcol in (
        (590, "1 秒侧肩滑入 →", (15, 118, 110)),
        (1195, "单拆立变桌搭 →", (3, 105, 161)),
        (1785, "回座单套双充 →", (71, 85, 105)),
    ):
        tw = dr.textlength(ftxt, font=f_flow)
        pw_f = int(tw) + 38
        dr.rounded_rectangle([(fx - pw_f // 2, flow_y), (fx + pw_f // 2, flow_y + 40)], radius=20, fill=(255, 255, 255, 232), outline=(203, 213, 225), width=2)
        dr.text((fx - tw / 2, flow_y + 8), ftxt, fill=fcol, font=f_flow)

    # Subtle pinpoint micro-labels with dynamic widths & hairline leader lines (zero overlap over hardware!)
    f_micro = rv.get_font(17, bold=True)
    def draw_pill_centered(cx_p, y_p, text, bg_rgba, fg_rgb, out_rgb, font):
        tw = dr.textlength(text, font=font)
        pw_c = int(tw) + 32
        x0_p = int(cx_p - pw_c / 2)
        dr.rounded_rectangle([(x0_p, y_p), (x0_p + pw_c, y_p + 36)], radius=18, fill=bg_rgba, outline=out_rgb, width=2)
        dr.text((x0_p + 16, y_p + 7), text, fill=fg_rgb, font=font)
        return (x0_p, y_p, x0_p + pw_c, y_p + 36)

    # Hero 1 micro-callout anchored directly to the pure-flat deck + glowing green LED1
    pb1 = draw_pill_centered(310, 456, "8.70 mm 纯平无孔 + 绿 LED1", (236, 253, 245, 238), (6, 95, 70), (16, 185, 129), f_micro)
    dr.line([(310, pb1[3]), (310, 566)], fill=(16, 185, 129, 200), width=2)
    dr.ellipse([(306, 562), (314, 570)], fill=(16, 185, 129))

    # Hero 3 micro-callout above Flat Back Cover (completely clear of the cover itself!)
    pb3 = draw_pill_centered(1248, 690, "磁吸平底盖 (2.75 mm)", (255, 255, 255, 240), (30, 41, 59), (100, 116, 139), rv.get_font(16, bold=True))
    dr.line([(1248, pb3[3]), (1248, 818)], fill=(100, 116, 139, 195), width=2)
    dr.ellipse([(1244, 814), (1252, 822)], fill=(71, 85, 105))

    # Hero 4 micro-callouts with crisp hairline ticks anchored to Left Base + LED1 & Right 1x Screen
    pb4l = draw_pill_centered(1934, 520, "左槽：无屏底座 + 绿 LED1", (236, 253, 245, 240), (6, 95, 70), (16, 185, 129), f_micro)
    dr.line([(1958, pb4l[3]), (1978, 646)], fill=(16, 185, 129, 200), width=2)
    dr.ellipse([(1974, 642), (1982, 650)], fill=(16, 185, 129))
    pb4r = draw_pill_centered(2212, 520, "右槽：唯一 1 块 1.85\" 屏", (240, 249, 255, 240), (12, 74, 110), (2, 132, 199), f_micro)
    dr.line([(2212, pb4r[3]), (2202, 642)], fill=(2, 132, 199, 200), width=2)
    dr.ellipse([(2198, 638), (2206, 646)], fill=(2, 132, 199))

    # Bottom 4 Minimalist Editorial Spec Cards (perfectly aligned under each studio hero!)
    cards = [
        (315, "态 ①", (15, 118, 110), "无屏 WHOOP 纯平腕带", "8.70 mm 极简纯平无孔 · 22 mm 编织表带", "24h 无感心率 / 医疗级皮温 / 绿色 LED1"),
        (875, "态 ②", (2, 132, 199), "1.85\" AMOLED 智能手表", "18.18 mm · 1 秒侧肩滑入 + 4× 波珠锁死", "香槟金滚花表冠 · 表带全程无需拆卸"),
        (1485, "态 ③", (79, 70, 229), "45° 桌面 AI 座 & 平底盖", "表冠/喇叭 100% 畅通 · 桌面时钟与语音", "单拿一吸即平（ME-HC-1 防误触霍尔）"),
        (2065, "双充", (51, 65, 85), "ChargeDock v2.2 单套双充", "左槽无屏纯平底座 + 右槽 1.85\" 无线屏", "55.82 cm³ 享免费打样 · 亦支持合体直充"),
    ]
    cy0 = 1046
    cw_card = 534
    ch_card = 196
    for cx_c, badge, bcol, title, line1, line2 in cards:
        x0 = cx_c - cw_card // 2
        x1 = cx_c + cw_card // 2
        # Soft clean frosted white card
        dr.rounded_rectangle([(x0, cy0), (x1, cy0 + ch_card)], radius=18, fill=(255, 255, 255, 228), outline=(216, 224, 234), width=2)
        # Colored top accent strip
        dr.rounded_rectangle([(x0 + 22, cy0 + 22), (x0 + 86, cy0 + 54)], radius=16, fill=bcol)
        tw_b = dr.textlength(badge, font=f_card_num)
        dr.text((x0 + 54 - tw_b / 2, cy0 + 26), badge, fill=(255, 255, 255), font=f_card_num)
        dr.text((x0 + 102, cy0 + 22), title, fill=(15, 23, 42), font=f_card_t)
        dr.line([(x0 + 22, cy0 + 74), (x1 - 22, cy0 + 74)], fill=(226, 232, 240), width=1)
        dr.text((x0 + 24, cy0 + 92), line1, fill=(30, 41, 59), font=f_card_s)
        dr.text((x0 + 24, cy0 + 132), line2, fill=(100, 116, 139), font=f_card_s)

    # Bottom clean footer
    dr.line([(76, H - 62), (W - 76, H - 62)], fill=(208, 217, 228), width=1)
    dr.text(
        (76, H - 46),
        "Dyad Band v2.2 (CPL-01-v2.2-Arch1-WHOOP)  ·  100% True OpenCASCADE B-Rep -> VTK 2x Supersampled Studio Render  ·  MIT Open-Source Hardware",
        fill=(100, 116, 139),
        font=f_foot,
    )
    dr.text((W - 392, H - 46), "Dyad-Forge Multi-AI Hardware Workflow", fill=(100, 116, 139), font=f_foot)

    out_path = PREVIEWS / "dyad_v22_panorama_4mode.jpg"
    canvas.convert("RGB").save(out_path, format="JPEG", quality=95, subsampling=0, dpi=(300, 300), optimize=True)
    print(f"  [OK] Saved {out_path} ({W}x{H}, JPEG q=95)")


# =============================================================================
# DELIVERABLE 3: 3D STEP-BY-STEP DOCKING SEQUENCE (arch1_v22_docking_sequence.png)
# =============================================================================

def generate_docking_sequence(solids, pd):
    print("\n=== [2/2] Rendering 3D Step-by-Step Docking Guide: arch1_v22_docking_sequence.png ===")
    p_base, p_scr = PARAMS["base"], PARAMS["screen"]
    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 8.78

    # High-contrast educational studio colors so every mechanical interlock pops instantaneously!
    C_BASE_TOP = (0.60, 0.65, 0.72)      # Satin light titanium-slate (high contrast for 1.00 mm groove!)
    C_BASE_BOT = (0.34, 0.39, 0.46)      # Darker slate lower shell
    C_SCR_BACK = (0.14, 0.46, 0.72)      # Signature deep cobalt-blue (2.81 mm shallow lip & 90-deg hook!)
    C_SCR_BEZ = (0.13, 0.16, 0.21)       # Obsidian front bezel
    C_PLUNGER = (0.96, 0.74, 0.14)       # Gleaming golden-yellow stainless ball plungers!
    C_GROOVE = (0.06, 0.72, 0.78)        # Anodized teal groove root accent
    C_DIMPLE = (0.95, 0.32, 0.22)        # Bright coral-orange dimple mouth rings
    C_CROWN = (0.86, 0.65, 0.22)
    C_TITAN = (0.76, 0.80, 0.86)
    C_STRAP = (0.16, 0.18, 0.22)
    C_CLASP = (0.68, 0.72, 0.78)
    C_LED = (0.12, 0.99, 0.48)
    C_LED_H = (0.16, 1.00, 0.56)

    BG_PANEL = ((0.92, 0.94, 0.97), (0.99, 0.995, 1.0))
    PW, PH = 1320, 790

    def scr_at(dx=0.0, dy=0.0, dz=0.0, with_ui=True, feature_edges=True):
        t = (dx, dy, dz)
        lst = [
            {"pd": rv.transform_polydata(pd["scr_back"], trans=t), "rgb": C_SCR_BACK, "specular": 0.38, "feature_edges": feature_edges},
            {"pd": rv.transform_polydata(pd["scr_bezel"], trans=t), "rgb": C_SCR_BEZ, "specular": 0.44, "feature_edges": feature_edges},
            {"pd": rv.transform_polydata(pd["scr_amoled"], trans=t), "rgb": (0.04, 0.08, 0.12), "specular": 0.85},
            {"pd": rv.transform_polydata(pd["scr_pipe"], trans=t), "rgb": (0.58, 0.88, 1.0)},
            {"pd": rv.transform_polydata(pd["crown_cap"], trans=t), "rgb": C_CROWN, "specular": 0.82, "feature_edges": feature_edges},
            {"pd": rv.transform_polydata(pd["side_btn"], trans=t), "rgb": C_TITAN, "specular": 0.65, "feature_edges": feature_edges},
            {"pd": rv.transform_polydata(pd["plungers_full"], trans=t), "rgb": C_PLUNGER, "specular": 0.90, "spec_power": 72.0, "feature_edges": False},
        ]
        if with_ui:
            lst.append({"pd": rv.transform_polydata(pd["ui_watch_pd"], trans=t), "tex": pd["ui_watch_tex"]})
        return lst

    def base_std(with_highlights=False, with_strap=True):
        lst = [
            {"pd": pd["base_bot"], "rgb": C_BASE_BOT, "specular": 0.30, "feature_edges": True},
            {"pd": pd["base_top"], "rgb": C_BASE_TOP, "specular": 0.38, "feature_edges": True},
            {"pd": pd["whoop_pins"], "rgb": C_TITAN, "specular": 0.78, "feature_edges": False},
            {"pd": pd["led1_core"], "rgb": C_LED, "ambient": 0.98, "diffuse": 0.12},
            {"pd": pd["led1_halo"], "rgb": C_LED_H, "opacity": 0.45, "ambient": 1.0, "diffuse": 0.0},
        ]
        if with_highlights:
            lst.append({"pd": pd["groove_accent"], "rgb": C_GROOVE, "ambient": 0.55, "diffuse": 0.50, "feature_edges": False})
            lst.append({"pd": pd["dimple_rings"], "rgb": C_DIMPLE, "ambient": 0.70, "diffuse": 0.40, "feature_edges": False})
        if with_strap:
            lst.append({"pd": pd["strap_loop"], "rgb": C_STRAP, "specular": 0.08, "diffuse": 0.80, "feature_edges": False})
            lst.append({"pd": pd["clasp_u"], "rgb": C_CLASP, "specular": 0.68, "feature_edges": True})
        return lst

    f_ct = rv.get_font(20, bold=True)
    f_cs = rv.get_font(16, bold=False)
    f_tag = rv.get_font(18, bold=True)

    # =========================================================================
    # PANEL A: Ready to Slide — Screen on LEFT (+X), Base on RIGHT (0), sliding LEFT -> RIGHT (->)!
    # Plus crisp Underside Hook & 4x Golden Plungers Loupe in Bottom-Left right below Screen!
    # =========================================================================
    print("  [1/4] Panel A: Aligned Ready to Slide (Left -> Right) + Screen Underside Hook & 4x Golden Plungers Inset...")
    # Viewing from +Y side (cam_y > 0) puts +X on the LEFT and -X on the RIGHT!
    # Placing Screen at dx = +48 mm puts Screen cleanly on the LEFT ready to slide LEFT -> RIGHT into Base!
    dx_a = +48.0
    pA_items = base_std(with_highlights=True, with_strap=True) + scr_at(dx=dx_a, dz=0.0, with_ui=True)
    imgA, projA = render_vtk_rgba(
        pA_items,
        cam_pos=(-26, 128, 56),
        focal_pt=(+24.0, 0.0, 1.5),
        size=(PW, PH),
        zoom=1.22,
        studio_rig="tech",
        bg_rgba=BG_PANEL,
        return_projector=True,
    )

    # Render crisp zoomed underside-3/4 loupe of Screen v2.2 showing BOTH 2.81 mm shallow hook lips & ALL 4 golden ball plungers!
    loupe_items = [
        {"pd": pd["scr_back"], "rgb": C_SCR_BACK, "specular": 0.42, "feature_edges": True},
        {"pd": pd["scr_bezel"], "rgb": C_SCR_BEZ, "specular": 0.44, "feature_edges": True},
        {"pd": pd["crown_cap"], "rgb": C_CROWN, "specular": 0.82, "feature_edges": True},
        {"pd": pd["side_btn"], "rgb": C_TITAN, "specular": 0.65, "feature_edges": True},
        {"pd": pd["scr_pins"], "rgb": (0.90, 0.72, 0.24), "specular": 0.85, "feature_edges": False},
        {"pd": pd["plungers_full"], "rgb": C_PLUNGER, "specular": 0.94, "spec_power": 80.0, "feature_edges": False},
    ]
    lw, lh = 440, 272
    loupe_img, projL = render_vtk_rgba(
        loupe_items,
        cam_pos=(-40, 56, -64),
        focal_pt=(0.0, 0.0, 9.5),
        view_up=(0, 0, -1),
        size=(lw, lh),
        zoom=1.18,
        studio_rig="tech",
        bg_rgba=((0.95, 0.97, 0.995), (1.0, 1.0, 1.0)),
        return_projector=True,
    )

    drA = ImageDraw.Draw(imgA)
    # Place Screen Underside Loupe in clean bottom-LEFT corner directly beneath Screen!
    lx0, ly0 = 26, PH - lh - 24
    drA.rounded_rectangle([(lx0 - 4, ly0 - 38), (lx0 + lw + 4, ly0 + lh + 4)], radius=14, fill=(255, 255, 255), outline=(2, 132, 199), width=3)
    drA.rounded_rectangle([(lx0 - 4, ly0 - 38), (lx0 + lw + 4, ly0 + 2)], radius=12, fill=(224, 242, 254))
    drA.text((lx0 + 14, ly0 - 31), "屏幕背面仰视放大：2.81 mm 浅勾唇 + 4 颗金黄波珠", fill=(12, 74, 110), font=rv.get_font(16, bold=True))
    imgA.paste(loupe_img, (lx0, ly0))

    # Draw crisp internal loupe callouts (with clear margins so nothing touches Screen edges!)
    pL_pl1 = projL(5.5, 13.1, 7.75)
    pL_pl2 = projL(0.0, -13.1, 7.75)
    pL_lip = projL(-12.0, 12.6, 7.15)
    draw_arrow_head(drA, (lx0 + 96, ly0 + 44), (lx0 + pL_lip[0], ly0 + pL_lip[1]), (2, 132, 199), width=2, head_len=10, head_w=6)
    drA.rounded_rectangle([(lx0 + 10, ly0 + 10), (lx0 + 198, ly0 + 42)], radius=7, fill=(240, 249, 255), outline=(2, 132, 199), width=2)
    drA.text((lx0 + 18, ly0 + 15), "2.81 mm 内收小勾唇", fill=(12, 74, 110), font=rv.get_font(15, bold=True))

    draw_arrow_head(drA, (lx0 + 296, ly0 + 230), (lx0 + pL_pl1[0], ly0 + pL_pl1[1]), (202, 138, 4), width=2, head_len=10, head_w=6)
    draw_arrow_head(drA, (lx0 + 236, ly0 + 230), (lx0 + pL_pl2[0], ly0 + pL_pl2[1]), (202, 138, 4), width=2, head_len=10, head_w=6)
    drA.rounded_rectangle([(lx0 + 178, ly0 + 230), (lx0 + 430, ly0 + 262)], radius=7, fill=(254, 252, 232), outline=(202, 138, 4), width=2)
    drA.text((lx0 + 190, ly0 + 235), "4 颗金黄不锈钢波珠 (左右各 2)", fill=(133, 77, 14), font=rv.get_font(15, bold=True))

    # Big vibrant teal LEFT -> RIGHT slide-in arrow floating cleanly in the upper sky gap (zero screen overlap!)
    p_arr0 = projA(dx_a - 21.0, 14.5, 16.5)
    p_arr1 = projA(+16.0, 14.5, 16.5)
    arr_y = min(p_arr0[1], p_arr1[1]) - 94
    draw_arrow_head(drA, (p_arr0[0] + 4, arr_y), (p_arr1[0] + 24, arr_y), (13, 148, 136), width=6, head_len=20, head_w=11)
    mid_ax = (p_arr0[0] + p_arr1[0]) / 2.0 + 18
    pill_txt_a = "沿 X 轴水平对齐滑入 →"
    tw_pa = drA.textlength(pill_txt_a, font=f_tag)
    drA.rounded_rectangle([(mid_ax - tw_pa / 2 - 20, arr_y - 44), (mid_ax + tw_pa / 2 + 20, arr_y - 8)], radius=18, fill=(13, 148, 136))
    drA.text((mid_ax - tw_pa / 2, arr_y - 38), pill_txt_a, fill=(255, 255, 255), font=f_tag)

    # Callout A1 (Top-Left -> points cleanly down to Screen's cobalt-blue lip & golden plunger on LEFT!)
    p_slip = projA(dx_a - 16.0, +16.4, 6.8)
    p_spl = projA(dx_a + 5.5, +16.4, 7.75)
    bA1 = (26, 22, 566, 100)
    draw_callout_card(drA, bA1, "屏幕背面：2.81 mm 内收小勾唇 + 4 颗金黄波珠", "取消 7.18 mm 大拱桥 · 左右两侧各嵌 2 颗 Ø2.0×3.0 波珠", (2, 132, 199), (240, 249, 255), (12, 74, 110), (3, 105, 161), f_ct, f_cs)
    draw_arrow_head(drA, (bA1[0] + 340, bA1[3]), p_slip, (2, 132, 199), width=3, head_len=13, head_w=7)
    draw_arrow_head(drA, (bA1[0] + 190, bA1[3]), p_spl, (202, 138, 4), width=3, head_len=13, head_w=7)

    # Callout A2 (Top-Right -> points cleanly down to Base on RIGHT!)
    p_grv = projA(-11.0, +12.5, 7.15)
    p_dmp = projA(0.0, +13.0, 7.75)
    bA2 = (754, 22, 1294, 100)
    draw_callout_card(drA, bA2, "底座左右：1.00 mm 上肩凹槽 + 3 个隐形圆坑", "凹槽深 1.00 mm (Z=6.5~7.8) · 红圈为 3 处对称锁止圆坑", (13, 148, 136), (240, 253, 250), (15, 118, 110), (17, 94, 89), f_ct, f_cs)
    draw_arrow_head(drA, (bA2[0] + 340, bA2[3]), p_grv, (13, 148, 136), width=3, head_len=13, head_w=7)
    draw_arrow_head(drA, (bA2[0] + 200, bA2[3]), p_dmp, (220, 38, 38), width=3, head_len=13, head_w=7)

    # Callout A3 (Bottom-Right -> points cleanly up to Base strap on RIGHT!)
    p_stpA = projA(-24.0, +11.0, 1.5)
    bA3 = (882, 686, 1294, 762)
    draw_callout_card(drA, bA3, "22 mm WHOOP 表带全程不拆", "屏幕浅唇底 Z=5.97 > 表耳 Z=5.35，零干涉", (71, 85, 105), (255, 255, 255), (15, 23, 42), (71, 85, 105), f_ct, f_cs)
    draw_arrow_head(drA, (bA3[0] + 190, bA3[1]), p_stpA, (71, 85, 105), width=3, head_len=12, head_w=7)

    # =========================================================================
    # PANEL B: Halfway Slid In (14 mm offset · Screen sliding LEFT -> RIGHT like a Camera Hot-Shoe!)
    # =========================================================================
    print("  [2/4] Panel B: Halfway Docked (14 mm offset · Camera Hot-Shoe Hug Left -> Right)...")
    dx_b = +14.0
    pB_items = base_std(with_highlights=True, with_strap=True) + scr_at(dx=dx_b, dz=0.0, with_ui=True)
    imgB, projB = render_vtk_rgba(
        pB_items,
        cam_pos=(-68, 62, 34),
        focal_pt=(+6.0, 0.0, 0.0),
        size=(PW, PH),
        zoom=1.22,
        studio_rig="tech",
        bg_rgba=BG_PANEL,
        return_projector=True,
    )
    drB = ImageDraw.Draw(imgB)

    # Bright directional LEFT -> RIGHT push-forward arrow placed cleanly in top-right sky (ZERO crossing with B1!)
    p_m0 = projB(dx_b - 10.0, 12.0, 22.0)
    p_m1 = projB(dx_b - 34.0, 12.0, 22.0)
    draw_arrow_head(drB, (p_m0[0] + 42, p_m0[1] - 6), (p_m1[0] + 42, p_m1[1] - 6), (13, 148, 136), width=6, head_len=20, head_w=11)
    pill_txt_b = "继续向右推到位（错开 14 mm）→"
    tw_pb = drB.textlength(pill_txt_b, font=f_tag)
    pill_cx = (p_m0[0] + p_m1[0]) / 2.0 + 96
    pill_y = 44
    drB.rounded_rectangle([(pill_cx - tw_pb / 2 - 20, pill_y), (pill_cx + tw_pb / 2 + 20, pill_y + 40)], radius=20, fill=(13, 148, 136))
    drB.text((pill_cx - tw_pb / 2, pill_y + 8), pill_txt_b, fill=(255, 255, 255), font=f_tag)

    # Callout B1 (Top-Left): Hot-shoe hug engagement (clean straight leader with zero crossings!)
    p_hug = projB(dx_b - 20.5, +14.8, 7.1)
    bB1 = (26, 22, 540, 100)
    draw_callout_card(drB, bB1, "像“相机热靴”一样抱住底座上肩向前推进", "蓝色 2.81 mm 浅勾唇内嵌进底座 1.00 mm 上肩凹槽导轨", (2, 132, 199), (240, 249, 255), (12, 74, 110), (3, 105, 161), f_ct, f_cs)
    draw_arrow_head(drB, (bB1[0] + 420, bB1[3]), p_hug, (2, 132, 199), width=3, head_len=13, head_w=7)

    # Callout B2 (Bottom-Right): Exposed forward base rail ahead of screen + strap stays on!
    p_railB = projB(-16.0, +12.5, 7.15)
    bB2 = (804, 684, 1294, 762)
    draw_callout_card(drB, bB2, "底座前段 1.00 mm 凹槽精准导向（零晃动）", "表带仍扣在底座表耳上，合体全程完全不用拆表带！", (13, 148, 136), (240, 253, 250), (15, 118, 110), (17, 94, 89), f_ct, f_cs)
    draw_arrow_head(drB, (bB2[0] + 190, bB2[1]), p_railB, (13, 148, 136), width=3, head_len=13, head_w=7)

    # Callout B3 (Bottom-Left): Golden plungers gliding toward dimples + green LED1 visible underneath
    p_plB = projB(dx_b + 0.0, +16.4, 7.75)
    p_ledB = projB(+5.5, +13.1, 5.15)
    bB3 = (26, 684, 514, 762)
    draw_callout_card(drB, bB3, "金黄波珠贴槽滑行 + 绿色 LED1 全程外露", "波珠到位自动弹入凹坑 · 唇底高出 LED1 +0.82 mm", (202, 138, 4), (254, 252, 232), (133, 77, 14), (113, 63, 18), f_ct, f_cs)
    draw_arrow_head(drB, (bB3[0] + 220, bB3[1]), p_plB, (202, 138, 4), width=3, head_len=13, head_w=7)
    draw_arrow_head(drB, (bB3[0] + 380, bB3[1]), p_ledB, (16, 185, 129), width=3, head_len=12, head_w=7)

    # =========================================================================
    # PANEL C: Fully Locked (dx = 0 mm · Click-Locked Complete 18.18 mm Smartwatch!)
    # Consistent viewing direction with Panels A & B (cam_x < 0, cam_y > 0) for seamless movie continuity!
    # =========================================================================
    print("  [3/4] Panel C: Fully Locked (dx = 0 mm · 4x Plungers Click-Locked)...")
    pC_items = base_std(with_highlights=False, with_strap=True) + scr_at(dx=0.0, dz=0.0, with_ui=True)
    imgC, projC = render_vtk_rgba(
        pC_items,
        cam_pos=(-62, 60, 40),
        focal_pt=(0.0, 0.0, -1.0),
        size=(PW, PH),
        zoom=1.24,
        studio_rig="tech",
        bg_rgba=BG_PANEL,
        return_projector=True,
    )
    drC = ImageDraw.Draw(imgC)

    # Callout C1 (Top-Left): 4x Plungers click-locked into dimples!
    p_plC1 = projC(0.0, +16.4, 7.75)
    p_plC2 = projC(5.5, +16.4, 7.75)
    bC1 = (26, 22, 560, 100)
    draw_callout_card(drC, bC1, "推到位！4 颗金黄波珠弹入圆坑“咔哒”锁死", "10G 剧烈甩动抗冲击安全系数 5.99× · 支持 0°/180° 正反装", (202, 138, 4), (254, 252, 232), (133, 77, 14), (113, 63, 18), f_ct, f_cs)
    draw_arrow_head(drC, (bC1[0] + 380, bC1[3]), p_plC1, (202, 138, 4), width=3, head_len=13, head_w=7)
    draw_arrow_head(drC, (bC1[0] + 290, bC1[3]), p_plC2, (202, 138, 4), width=3, head_len=13, head_w=7)

    # Callout C2 (Top-Right): 18.18 mm watch + automatic magnetic/Hall alignment
    p_topC = projC(-16.0, +14.0, 18.18)
    bC2 = (786, 22, 1294, 100)
    draw_callout_card(drC, bC2, "合体总厚 18.18 mm · 磁吸 + 霍尔自动联动", "4× 棋盘强磁助推吸合 + 2× 霍尔磁铁自动切换手表模式", (2, 132, 199), (240, 249, 255), (12, 74, 110), (3, 105, 161), f_ct, f_cs)
    draw_arrow_head(drC, (bC2[0] + 180, bC2[3]), p_topC, (2, 132, 199), width=3, head_len=13, head_w=7)

    # Callout C3 (Bottom-Left): Green LED1 clearly exposed beneath 2.81 mm shallow lip
    p_ledC = projC(5.5, +13.1, 5.15)
    bC3 = (26, 684, 514, 762)
    draw_callout_card(drC, bC3, "合体状态 +Y 绿色 LED1 依然清晰可见", "2.81 mm 浅唇底部 Z=5.97 mm，给 LED1 留 +0.82 mm 净空", (16, 185, 129), (236, 253, 245), (6, 95, 70), (4, 120, 87), f_ct, f_cs)
    draw_arrow_head(drC, (bC3[0] + 350, bC3[1]), p_ledC, (16, 185, 129), width=3, head_len=13, head_w=7)

    # =========================================================================
    # PANEL D: Enlarged Real 3D YZ B-Rep Cutaway at X = +8.50 mm + 3.5x Right-Shoulder Magnifier Inset!
    # Shows FULL 90-deg flat horizontal bite (0.84 / ~0.85 mm -> blocks vertical pull-out!)
    # AND exact 1.91 mm solid PA12 backing wall between shoulder groove & top N52 magnet!
    # =========================================================================
    print("  [4/4] Panel D: Enlarged Real 3D YZ Cutaway at X = +8.50 mm + 3.5x Interlock Magnifier Inset...")
    clip_cut = cad.make_box(-40.0, 8.50, -30.0, 30.0, -2.0, 28.0)
    internals = solids["internals"]
    cut_specs = (
        (solids["base_bot"], C_BASE_BOT, 0.28),
        (solids["base_top"], C_BASE_TOP, 0.36),
        (internals["base_main_pcb"], (0.10, 0.54, 0.30), 0.30),
        (internals["base_e73"], (0.42, 0.47, 0.54), 0.40),
        (internals["base_magnets"], (0.16, 0.54, 0.96), 0.55),
        (internals["base_charge_magnets"], (0.28, 0.62, 0.96), 0.50),
        (internals["base_motor_0827"], (0.68, 0.36, 0.80), 0.45),
        (solids["scr_back"], C_SCR_BACK, 0.38),
        (solids["scr_bezel"], C_SCR_BEZ, 0.34),
        (internals["screen_magnets"], (0.08, 0.66, 0.92), 0.55),
        (internals["screen_battery_502030"], (0.94, 0.76, 0.20), 0.36),
        (internals["screen_pcb"], (0.10, 0.54, 0.30), 0.30),
        (internals["screen_amoled_185"], (0.04, 0.09, 0.14), 0.80),
        (solids["plungers_full"], C_PLUNGER, 0.88),
        (solids["crown_cap"], C_CROWN, 0.78),
    )
    pD_items = []
    for wp_part, col, spec in cut_specs:
        cut_s = wp_part.intersect(clip_cut)
        if cut_s.solids().vals():
            pD_items.append({
                "pd": rv.shape_to_vtk_polydata(cut_s, tol=0.014, ang=0.09),
                "rgb": col,
                "specular": spec,
                "feature_edges": True,
                "edge_w": 0.90,
            })

    # Place full cutaway cleanly in the LEFT HALF of Panel D (shifting focal_pt to +Y moves model cleanly left!)
    # so the RIGHT HALF hosts the HUGE 3.5x orthographic macro cutaway with ZERO overlap!
    imgD, projD = render_vtk_rgba(
        pD_items,
        cam_pos=(82.0, 26.0, 11.5),
        focal_pt=(5.0, +16.5, 8.2),
        size=(PW, PH),
        zoom=1.08,
        studio_rig="tech",
        bg_rgba=BG_PANEL,
        return_projector=True,
    )

    # Render HUGE 3.4x Real 3D Orthographic Macro Cutaway of the +Y Shoulder Interlock (Y in [6.5, 17.5], Z in [4.2, 11.2])!
    mw, mh = 496, 424
    macro_img, projM = render_vtk_rgba(
        pD_items,
        cam_pos=(46.0, 12.2, 7.6),
        focal_pt=(8.5, 12.2, 7.6),
        size=(mw, mh),
        zoom=3.35,
        parallel=True,
        studio_rig="tech",
        bg_rgba=((0.96, 0.975, 0.995), (1.0, 1.0, 1.0)),
        return_projector=True,
    )

    drD = ImageDraw.Draw(imgD)
    # Draw red dashed zoom-source box on the full cutaway's +Y shoulder (100% visible, zero occlusion!)
    z_p0 = projD(8.50, 8.40, 10.00)
    z_p1 = projD(8.50, 16.90, 5.10)
    zx0, zy0 = min(z_p0[0], z_p1[0]), min(z_p0[1], z_p1[1])
    zx1, zy1 = max(z_p0[0], z_p1[0]), max(z_p0[1], z_p1[1])
    drD.rounded_rectangle([(zx0 - 6, zy0 - 6), (zx1 + 6, zy1 + 6)], radius=8, outline=(220, 38, 38), width=3)

    # Paste 3.5x Macro Cutaway Box cleanly on the Right-Center of Panel D!
    mx0, my0 = PW - mw - 26, 152
    drD.line([(zx1 + 6, zy0 + 8), (mx0 - 4, my0 + 14)], fill=(220, 38, 38), width=2)
    drD.line([(zx1 + 6, zy1 - 8), (mx0 - 4, my0 + mh - 14)], fill=(220, 38, 38), width=2)
    drD.rounded_rectangle([(mx0 - 4, my0 - 40), (mx0 + mw + 4, my0 + mh + 4)], radius=14, fill=(255, 255, 255), outline=(220, 38, 38), width=3)
    drD.rounded_rectangle([(mx0 - 4, my0 - 40), (mx0 + mw + 4, my0 + 2)], radius=12, fill=(254, 226, 226))
    drD.text((mx0 + 14, my0 - 32), "3.5× 局部端面实切放大（X = +8.50 mm 正投影）", fill=(153, 27, 27), font=rv.get_font(17, bold=True))
    imgD.paste(macro_img, (mx0, my0))

    # Draw RAZOR-SHARP engineering dimension brackets directly on the 3.5x Macro Cutaway!
    def pm(wy, wz):
        px, py = projM(8.50, wy, wz)
        return (mx0 + px, my0 + py)

    # 1. 90-deg flat horizontal bite (Y = 12.16..13.00 at Z = 7.64..7.80) + RED STOP BAR & UPWARD BLOCKED ARROW!
    p_bi_in = pm(12.16, 7.72)
    p_bi_out = pm(13.00, 7.72)
    drD.line([p_bi_in, p_bi_out], fill=(220, 38, 38), width=6)
    p_up_start = pm(12.58, 6.10)
    p_up_hit = pm(12.58, 7.78)
    draw_arrow_head(drD, p_up_start, p_up_hit, (220, 38, 38), width=4, head_len=13, head_w=8)
    # Crisp vector red STOP BAR across the 90-deg roof!
    drD.line([(p_bi_in[0] - 8, p_up_hit[1] - 4), (p_bi_out[0] + 8, p_up_hit[1] - 4)], fill=(185, 28, 28), width=5)
    f_m_b = rv.get_font(16, bold=True)
    drD.rounded_rectangle([(mx0 + 188, my0 + 14), (mx0 + 478, my0 + 74)], radius=9, fill=(254, 242, 242), outline=(220, 38, 38), width=2)
    drD.text((mx0 + 200, my0 + 21), "90° 平直咬合 0.85 mm (0.84)", fill=(185, 28, 28), font=f_m_b)
    drD.text((mx0 + 200, my0 + 46), "往上硬拔直接顶死，绝不脱出！", fill=(153, 27, 27), font=rv.get_font(14, bold=False))
    draw_arrow_head(drD, (mx0 + 292, my0 + 74), ((p_bi_in[0] + p_bi_out[0]) / 2, p_up_hit[1] - 8), (220, 38, 38), width=3, head_len=11, head_w=6)

    # 2. 1.91 mm solid PA12 backing wall (Y = 10.09..12.00 at Z = 7.35) — HUGE visible solid gray pillar!
    p_w0 = pm(10.09, 7.35)
    p_w1 = pm(12.00, 7.35)
    drD.line([p_w0, p_w1], fill=(37, 99, 235), width=6)
    drD.line([(p_w0[0], p_w0[1] - 12), (p_w0[0], p_w0[1] + 12)], fill=(37, 99, 235), width=3)
    drD.line([(p_w1[0], p_w1[1] - 12), (p_w1[0], p_w1[1] + 12)], fill=(37, 99, 235), width=3)
    drD.rounded_rectangle([(mx0 + 14, my0 + 336), (mx0 + 266, my0 + 408)], radius=9, fill=(239, 246, 255), outline=(37, 99, 235), width=2)
    drD.text((mx0 + 26, my0 + 344), "1.91 mm 实壁支撑", fill=(29, 78, 216), font=f_m_b)
    drD.text((mx0 + 26, my0 + 370), "凹槽根部 ↔ 顶磁槽 (≥1.80 mm)", fill=(30, 64, 175), font=rv.get_font(14, bold=False))
    draw_arrow_head(drD, (mx0 + 144, my0 + 336), ((p_w0[0] + p_w1[0]) / 2, p_w0[1] + 10), (37, 99, 235), width=3, head_len=11, head_w=6)

    # 3. 2.81 mm shallow lip label inside Macro!
    p_lip_m = pm(14.80, 6.10)
    drD.rounded_rectangle([(mx0 + 280, my0 + 336), (mx0 + 482, my0 + 408)], radius=9, fill=(240, 249, 255), outline=(2, 132, 199), width=2)
    drD.text((mx0 + 292, my0 + 344), "2.81 mm 极浅勾唇", fill=(12, 74, 110), font=f_m_b)
    drD.text((mx0 + 292, my0 + 370), "高于 LED1 +0.82 mm", fill=(3, 105, 161), font=rv.get_font(14, bold=False))
    draw_arrow_head(drD, (mx0 + 374, my0 + 336), (p_lip_m[0], p_lip_m[1] + 6), (2, 132, 199), width=3, head_len=11, head_w=6)

    # Top-Left Callout on full cutaway: Left symmetric bite + E73 roof wall
    p_left_bite = projD(8.50, -12.58, 7.15)
    p_e73_roof = projD(8.50, 0.0, 8.28)
    bD3 = (24, 22, 540, 102)
    draw_callout_card(
        drD, bD3,
        "左右对称 90° 平直咬合 + E73 纯平顶壁 0.82 mm",
        "双侧导轨均衡受力 · 底座顶面 100% 封闭无孔",
        (13, 148, 136), (240, 253, 250), (15, 118, 110), (17, 94, 89), f_ct, f_cs,
    )
    draw_arrow_head(drD, (bD3[0] + 150, bD3[3]), p_left_bite, (13, 148, 136), width=3, head_len=13, head_w=7)
    draw_arrow_head(drD, (bD3[0] + 390, bD3[3]), p_e73_roof, (71, 85, 105), width=3, head_len=12, head_w=7)

    # Top-Right Header Card (zero missing Unicode glyph!)
    bD1 = (734, 22, 1294, 102)
    draw_callout_card(
        drD, bD1,
        "【防拔脱核心】90° 平直咬合 0.85 mm + 1.91 mm 实壁",
        "往上硬拔直接顶死底座 0.90 mm 实心上唇 · 仅允许沿 X 轴滑出",
        (220, 38, 38), (254, 242, 242), (185, 28, 28), (153, 27, 27), f_ct, f_cs,
    )

    # Bottom-Left Callout pointing cleanly UP to Left shoulder shallow lip (zero body crossing!)
    p_lip_left = projD(8.50, -14.80, 6.00)
    bD4 = (24, 682, 540, 762)
    draw_callout_card(
        drD, bD4,
        "蓝色：2.81 mm 极浅内收勾唇（-61% 去拱桥）",
        "切面位置 X = +8.50 mm（同时实切 90° 实心轨舌 + 顶磁槽）",
        (2, 132, 199), (240, 249, 255), (12, 74, 110), (3, 105, 161), f_ct, f_cs,
    )
    draw_arrow_head(drD, (bD4[0] + 220, bD4[1]), p_lip_left, (2, 132, 199), width=3, head_len=13, head_w=7)

    # Bottom-Right Summary Pill under Macro
    bD2 = (784, 682, 1294, 762)
    draw_callout_card(
        drD, bD2,
        "顶磁槽后背 1.91 mm 厚实壁 · 绝不薄脆开裂",
        "凹槽位于电池/主板层之上 (Z=6.5~7.8)，结构冗余充裕",
        (37, 99, 235), (239, 246, 255), (29, 78, 216), (30, 64, 175), f_ct, f_cs,
    )

    # Compose 2x2 High-DPI Sheet!
    rv.compose_grid_sheet(
        PREVIEWS / "arch1_v22_docking_sequence.png",
        "Dyad Band v2.2（架构 1）侧肩滑入合体 3D 实景分步图解",
        "表带全程不用拆 · 像相机热靴一样沿 X 轴水平滑入 · 90° 水平平直咬合防拔脱 + 4 颗金黄不锈钢波珠“咔哒”锁死",
        [
            (imgA, "A. 准备滑入：底座与屏幕沿 X 轴水平对齐（附屏幕背面放大）", "清晰展示屏幕背面 2.81 mm 内收小勾唇 + 4 颗金黄不锈钢波珠，以及底座左右 1.00 mm 上肩凹槽 + 3 个隐形圆坑"),
            (imgB, "B. 滑入一半（错开 14 mm · 半合体实景）", "斜 3/4 实景视角：屏幕浅勾唇像“相机热靴”抱住底座上肩向右滑进，22 mm WHOOP 表带完全无需拆卸"),
            (imgC, "C. 完全锁死（dx = 0 mm · 18.18 mm 智能手表）", "推到位后 4 颗金黄波珠同步弹入底座凹坑“咔哒”锁死（10G SF=5.99×），+Y 绿色 LED1 清晰外露无遮挡"),
            (imgD, "D. 端面 YZ 真实 3D 剖切特写（X = +8.50 mm + 3.5× 局部放大）", "直观标出 90° 水平平直咬合 0.85 mm（B-Rep 0.84 mm，往上硬拔直接顶死）与 1.91 mm 实壁支撑"),
        ],
        ncols=2,
        footer="True OpenCASCADE B-Rep -> VTK 2x Supersampled Studio Render  |  H_drop = 2.81 mm (-61%)  |  Backing Wall = 1.91 mm  |  10G SF = 5.99x  |  CPL-01-v2.2-Arch1-WHOOP",
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Dyad Band v2.2 README Hero & 3D Docking Sequence Renderer")
    ap.add_argument("--only", choices=("all", "readme", "docking"), default="all")
    args = ap.parse_args()

    solids, pd = build_all_v22_polydata()
    if args.only in ("all", "readme"):
        generate_readme_hero_poster(pd)
    if args.only in ("all", "docking"):
        generate_docking_sequence(solids, pd)
    print("\n=== ALL v2.2 README HERO & DOCKING SEQUENCE RENDERS COMPLETE! ===")
