#!/usr/bin/env python3
"""
Dyad Band v2.2 (Architecture 1 · ECR-002) Industrial Studio Renderer & Engineering Cross-Section Generator.

Generates:
  1. mechanical/previews/arch1_v22_hero_renders.png
     (6-panel 2x3 high-DPI VTK studio Phong render with 2x supersampling, textured 1.85" AMOLED UI,
      conceptual 22 mm woven WHOOP strap, soft 3-point studio lighting & crisp Chinese callouts):
       - Panel 1: WHOOP pure-flat strapless/band mode (8.70 mm smooth closed top + upper shoulder waistline)
       - Panel 2: Base bottom A-4.0 skin-side charging closeup (EM7028 integrated baffle + P1/P2/P3 + M1/M2 + 0827)
       - Panel 3: Standalone Screen v2.2 2.81 mm shallow step back + ME-HC-1 snap-on Flat Back Cover
       - Panel 4: 45-deg Desktop Clock & AI Voice Mini Stand (with glowing AMOLED UI, open crown & 1506 speaker)
       - Panel 5: Docked Watch (18.18 mm) & real OpenCASCADE 3D YZ cutaway (X=0.00 mm, 90-deg rail + 4x plungers)
       - Panel 6: ChargeDock v2.2 (55.82 cm3 < 70 cm3) Single-Set Dual-Charging (Screenless WHOOP Base Left + Single Screen v2.2 Right)!
  2. mechanical/previews/arch1_v22_cross_sections.png (+ updated mechanical_cross_sections.png)
     (4-panel 2x2 precision engineering section & floorplan sheet with exact mm dimension callouts).

Run via:
  xvfb-run -a python3 -B mechanical/scripts/render_arch1_v22_visuals.py
"""

import argparse
import json
import math
import sys
from pathlib import Path

import cadquery as cq
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib import font_manager
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import vtk
from vtk.util import numpy_support

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_splitband_cad as cad

MECH_ROOT = Path(__file__).resolve().parent.parent
PARAMS = json.loads((MECH_ROOT / "params.json").read_text(encoding="utf-8"))
PREVIEWS = MECH_ROOT / "previews"
PREVIEWS.mkdir(parents=True, exist_ok=True)


def find_cjk_font_path(bold: bool = False):
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return None


def get_font(size: int, bold: bool = False):
    fp = find_cjk_font_path(bold=bold)
    if fp:
        try:
            return ImageFont.truetype(fp, size)
        except Exception:
            pass
    return ImageFont.load_default()


def setup_matplotlib_cjk():
    fp = find_cjk_font_path(bold=False)
    fp_b = find_cjk_font_path(bold=True)
    for f in (fp, fp_b):
        if f:
            try:
                font_manager.fontManager.addfont(f)
            except Exception:
                pass
    plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "WenQuanYi Zen Hei", "WenQuanYi Micro Hei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False


def shape_to_vtk_polydata(shape_obj, tol=0.03, ang=0.15):
    val = shape_obj.val() if hasattr(shape_obj, "val") else shape_obj
    verts, tris = val.tessellate(tol, ang)
    pts = vtk.vtkPoints()
    v_np = np.array([(v.x, v.y, v.z) for v in verts], dtype=np.float32)
    pts.SetData(numpy_support.numpy_to_vtk(v_np, deep=True))

    cells = vtk.vtkCellArray()
    t_np = np.array(tris, dtype=np.int64)
    cell_data = np.hstack([np.full((len(t_np), 1), 3, dtype=np.int64), t_np]).ravel()
    cells.SetCells(len(t_np), numpy_support.numpy_to_vtkIdTypeArray(cell_data, deep=True))

    pd = vtk.vtkPolyData()
    pd.SetPoints(pts)
    pd.SetPolys(cells)

    nf = vtk.vtkPolyDataNormals()
    nf.SetInputData(pd)
    nf.ComputePointNormalsOn()
    nf.ComputeCellNormalsOn()
    nf.SplittingOn()
    nf.SetFeatureAngle(34.0)
    nf.ConsistencyOn()
    nf.Update()
    return nf.GetOutput()


def transform_polydata(pd, rot_x=0.0, rot_y=0.0, rot_z=0.0, trans=(0.0, 0.0, 0.0), pre_trans=(0.0, 0.0, 0.0)):
    tf = vtk.vtkTransform()
    tf.PostMultiply()
    if any(pre_trans):
        tf.Translate(*pre_trans)
    if rot_z:
        tf.RotateZ(rot_z)
    if rot_x:
        tf.RotateX(rot_x)
    if rot_y:
        tf.RotateY(rot_y)
    if any(trans):
        tf.Translate(*trans)
    flt = vtk.vtkTransformPolyDataFilter()
    flt.SetInputData(pd)
    flt.SetTransform(tf)
    flt.Update()
    return flt.GetOutput()


def make_amoled_texture_actor(len_x, wid_y, z_face, mode="clock"):
    """Build a crisp textured 3D AMOLED glass quad sitting flush on Screen v2.2 front display."""
    w, h = 560, 650
    img = Image.new("RGB", (w, h), (7, 11, 18))
    yy, xx = np.mgrid[0:h, 0:w]
    dist = np.sqrt(((xx - w * 0.5) / (w * 0.64)) ** 2 + ((yy - h * 0.46) / (h * 0.54)) ** 2)
    aura = np.clip(1.0 - dist, 0.0, 1.0) ** 1.8
    arr = np.array(img, dtype=np.float32)
    if mode == "charging":
        arr[:, :, 0] += aura * 10.0
        arr[:, :, 1] += aura * 56.0
        arr[:, :, 2] += aura * 38.0
    else:
        arr[:, :, 0] += aura * 12.0
        arr[:, :, 1] += aura * 44.0
        arr[:, :, 2] += aura * 54.0
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    dr = ImageDraw.Draw(img)

    f_sm = get_font(26, bold=True)
    f_big = get_font(152, bold=True)
    f_med = get_font(33, bold=True)
    f_sub = get_font(26, bold=False)

    dr.rounded_rectangle([(14, 14), (w - 14, h - 14)], radius=46, outline=(36, 56, 74), width=4)

    if mode == "charging":
        dr.text((40, 40), "DYAD SCREEN · v2.2", fill=(148, 163, 184), font=f_sm)
        dr.text((w - 142, 40), "5V IN", fill=(52, 211, 153), font=f_sm)

        # Glowing emerald charging progress ring at center-top
        cx, cy, r_out = w // 2, 224, 118
        dr.ellipse([(cx - r_out, cy - r_out), (cx + r_out, cy + r_out)], outline=(24, 52, 46), width=18)
        dr.arc([(cx - r_out, cy - r_out), (cx + r_out, cy + r_out)], start=-90, end=224, fill=(34, 211, 153), width=18)
        # Lightning bolt + percentage cleanly separated inside ring with generous padding
        bolt = [(cx + 4, cy - 82), (cx - 18, cy - 34), (cx - 1, cy - 34), (cx - 8, cy - 2), (cx + 18, cy - 44), (cx + 1, cy - 44)]
        dr.polygon(bolt, fill=(52, 211, 153))
        f_pct = get_font(46, bold=True)
        tw_p = dr.textlength("88%", font=f_pct)
        dr.text((cx - tw_p / 2, cy + 8), "88%", fill=(248, 250, 252), font=f_pct)

        f_tm = get_font(96, bold=True)
        tw_tm = dr.textlength("10:09", font=f_tm)
        dr.text((cx - tw_tm / 2, 376), "10:09", fill=(248, 250, 252), font=f_tm)
        dr.rounded_rectangle([(42, 504), (w - 42, 580)], radius=18, fill=(10, 42, 34), outline=(16, 185, 129), width=3)
        tw_ch = dr.textlength("CHARGING  ·  12 min left", font=f_med)
        dr.text((cx - tw_ch / 2, 522), "CHARGING  ·  12 min left", fill=(52, 211, 153), font=f_med)
    else:
        header = "DYAD AI · DESK CLOCK" if mode == "clock" else "DYAD BAND · v2.2"
        dr.text((40, 42), header, fill=(148, 163, 184), font=f_sm)
        dr.text((w - 134, 42), "98%", fill=(52, 211, 153), font=f_sm)

        dr.text((46, 118), "10:09", fill=(248, 250, 252), font=f_big)
        dr.text((48, 304), "TUE  DEC 30  ·  22°C", fill=(148, 163, 184), font=f_sub)

        dr.rounded_rectangle([(40, 366), (w - 40, 444)], radius=18, fill=(15, 34, 48), outline=(20, 184, 166), width=3)
        if mode == "clock":
            dr.text((70, 386), "AI VOICE READY  ·  45°", fill=(45, 212, 191), font=f_med)
        else:
            dr.text((64, 386), "72 BPM · 36.4°C · SYNC", fill=(45, 212, 191), font=f_med)

        bars = [20, 36, 66, 94, 56, 112, 78, 42, 88, 118, 68, 38, 82, 54, 30, 22]
        bx0 = 52
        for i, bh in enumerate(bars):
            x = bx0 + i * 29
            y0 = 548 - bh // 2
            y1 = 548 + bh // 2
            col = (45, 212, 191) if i % 2 == 0 else (56, 189, 248)
            dr.rounded_rectangle([(x, y0), (x + 15, y1)], radius=6, fill=col)

    # Subtle diagonal sapphire-glass reflection highlight
    arr_final = np.array(img, dtype=np.float32)
    diag = (xx / float(w)) * 0.72 + (yy / float(h)) * 0.55
    sheen = np.exp(-((diag - 0.34) / 0.14) ** 2) * 22.0
    arr_final += sheen[:, :, None]
    arr_rgb = np.flipud(np.clip(arr_final, 0, 255).astype(np.uint8))

    v_img = vtk.vtkImageData()
    v_img.SetDimensions(w, h, 1)
    vtk_arr = numpy_support.numpy_to_vtk(arr_rgb.reshape(-1, 3), deep=True, array_type=vtk.VTK_UNSIGNED_CHAR)
    vtk_arr.SetNumberOfComponents(3)
    v_img.GetPointData().SetScalars(vtk_arr)

    tex = vtk.vtkTexture()
    tex.SetInputData(v_img)
    tex.InterpolateOn()
    tex.EdgeClampOn()

    # Plane in Screen coords: -X = 12 o'clock (top of UI, v=1), +X = 6 o'clock (bottom, v=0),
    # -Y = 9 o'clock (left, u=0), +Y = 3 o'clock (right, u=1)!
    plane = vtk.vtkPlaneSource()
    hx, hy = len_x / 2.0 - 0.8, wid_y / 2.0 - 0.8
    plane.SetOrigin(+hx, -hy, z_face)    # (u=0, v=0) = bottom-left (+X, -Y)
    plane.SetPoint1(+hx, +hy, z_face)    # (u=1, v=0) = bottom-right (+X, +Y)
    plane.SetPoint2(-hx, -hy, z_face)    # (u=0, v=1) = top-left (-X, -Y)
    plane.Update()
    return plane.GetOutput(), tex


def build_led1_glow_solids(p_base):
    """Build glowing emerald-green +Y LED1 light-pipe core + soft breathing aura halo."""
    led = p_base["status_led_pipe"]
    lx, ly, lz, ld = led["x"], led["y"], led["z"], led["dia"]
    pipe = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(ld * 0.48, 2.2, cq.Vector(lx, ly - 2.15, lz), cq.Vector(0, 1, 0))
    ])
    dome = cq.Workplane("XY").newObject([
        cq.Solid.makeSphere(ld * 0.48, cq.Vector(lx, ly + 0.02, lz))
    ])
    core = pipe.union(dome)
    halo = cq.Workplane("XY").newObject([
        cq.Solid.makeCylinder(ld * 1.35, 0.12, cq.Vector(lx, ly + 0.06, lz), cq.Vector(0, 1, 0))
    ])
    return core, halo


def build_conceptual_whoop_strap(p_base):
    """Build sleek curved 22 mm woven textile strap wings & metallic C-clasp accents for WHOOP hero shot."""
    lug = p_base["whoop_lug"]
    px = lug["pin_x"]       # 22.85
    pz = lug["pin_z"]       # 3.50
    strap_w = 21.8          # fits cleanly inside 22.4 mm lug clearance

    strap_parts = []
    clasp_parts = []
    for sx in (-1.0, +1.0):
        # Smooth curved strap sweeping downward like a real wrist loop
        pts_top = []
        pts_bot = []
        th = 2.0
        n_seg = 14
        for i in range(n_seg + 1):
            t = i / n_seg
            dx = 0.0 + t * 28.0
            # Curve gently downward as it wraps around wrist radius ~42 mm
            z_mid = pz - 0.014 * (dx ** 2) - 0.05 * dx
            slope = -0.028 * dx - 0.05
            ang = math.atan(slope)
            nx = -math.sin(ang) * (th / 2.0)
            nz = math.cos(ang) * (th / 2.0)
            x_c = sx * (px + dx)
            pts_top.append((x_c + sx * nx, z_mid + nz))
            pts_bot.append((x_c - sx * nx, z_mid - nz))
        poly = pts_top + list(reversed(pts_bot))
        wing = (
            cq.Workplane("XZ")
            .workplane(offset=-strap_w / 2.0)
            .polyline(poly)
            .close()
            .extrude(strap_w)
        )
        strap_parts.append(wing)

        # Brushed titanium C-clasp sleeve wrapping around the WHOOP pin
        clasp = cad.make_box(
            min(sx * (px - 1.15), sx * (px + 2.60)),
            max(sx * (px - 1.15), sx * (px + 2.60)),
            -strap_w / 2.0 - 0.15,
            strap_w / 2.0 + 0.15,
            pz - 1.35,
            pz + 1.35,
        )
        clasp_parts.append(clasp)

    strap_u = strap_parts[0].union(strap_parts[1])
    clasp_u = clasp_parts[0].union(clasp_parts[1])
    return strap_u, clasp_u


def make_actor(pd, rgb, opacity=1.0, ambient=0.24, diffuse=0.72, specular=0.30, spec_power=28.0, tex=None):
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputData(pd)
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    prop = actor.GetProperty()
    if tex is not None:
        actor.SetTexture(tex)
        prop.SetColor(1.0, 1.0, 1.0)
        prop.SetAmbient(0.88)
        prop.SetDiffuse(0.18)
        prop.SetSpecular(0.25)
        prop.SetSpecularPower(60.0)
    else:
        prop.SetColor(*rgb)
        prop.SetOpacity(opacity)
        prop.SetAmbient(ambient)
        prop.SetDiffuse(diffuse)
        prop.SetSpecular(specular)
        prop.SetSpecularPower(spec_power)
        prop.SetInterpolationToPhong()
    return actor


def add_feature_edges_actor(pd, rgb=(0.08, 0.10, 0.14), line_w=1.0, angle=34.0):
    fe = vtk.vtkFeatureEdges()
    fe.SetInputData(pd)
    fe.BoundaryEdgesOn()
    fe.FeatureEdgesOn()
    fe.ManifoldEdgesOff()
    fe.NonManifoldEdgesOff()
    fe.SetFeatureAngle(angle)
    fe.Update()
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(fe.GetOutputPort())
    mapper.ScalarVisibilityOff()
    actor = vtk.vtkActor()
    actor.SetMapper(mapper)
    actor.GetProperty().SetColor(*rgb)
    actor.GetProperty().SetLineWidth(line_w)
    return actor


def render_vtk_panel(
    items, cam_pos, focal_pt, view_up=(0, 0, 1), size=(1160, 820),
    bg_bot=(0.91, 0.93, 0.96), bg_top=(0.985, 0.99, 1.0), zoom=1.12, parallel=False,
    return_projector=False,
):
    ss = 2
    rw = vtk.vtkRenderWindow()
    rw.SetOffScreenRendering(1)
    rw.SetSize(size[0] * ss, size[1] * ss)
    rw.SetMultiSamples(4)

    ren = vtk.vtkRenderer()
    ren.GradientBackgroundOn()
    ren.SetBackground(*bg_bot)
    ren.SetBackground2(*bg_top)
    ren.UseDepthPeelingOn()
    ren.SetMaximumNumberOfPeels(8)
    ren.SetOcclusionRatio(0.05)
    rw.AddRenderer(ren)

    ren.AutomaticLightCreationOff()
    for pos, col, inten in (
        ((130, 150, 195), (1.0, 0.99, 0.96), 0.98),
        ((-150, -95, 130), (0.86, 0.93, 1.0), 0.58),
        ((20, -160, -90), (0.92, 0.95, 1.0), 0.36),
        ((-90, 140, -110), (1.0, 0.96, 0.90), 0.32),
    ):
        light = vtk.vtkLight()
        light.SetPosition(*pos)
        light.SetFocalPoint(*focal_pt)
        light.SetColor(*col)
        light.SetIntensity(inten)
        ren.AddLight(light)

    for it in items:
        pd = it["pd"]
        tex = it.get("tex", None)
        actor = make_actor(
            pd,
            it.get("rgb", (0.3, 0.3, 0.3)),
            opacity=it.get("opacity", 1.0),
            ambient=it.get("ambient", 0.24),
            diffuse=it.get("diffuse", 0.72),
            specular=it.get("specular", 0.30),
            spec_power=it.get("spec_power", 28.0),
            tex=tex,
        )
        ren.AddActor(actor)
        if it.get("feature_edges", tex is None):
            ren.AddActor(add_feature_edges_actor(
                pd,
                rgb=it.get("edge_rgb", (0.09, 0.11, 0.15)),
                line_w=it.get("edge_w", 0.95) * ss * 0.60,
                angle=it.get("edge_angle", 34.0),
            ))

    cam = ren.GetActiveCamera()
    cam.SetPosition(*cam_pos)
    cam.SetFocalPoint(*focal_pt)
    cam.SetViewUp(*view_up)
    if parallel:
        cam.ParallelProjectionOn()
    cam.SetViewAngle(26.0)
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
    proj_pts = {}
    if return_projector:
        # Capture world->pixel projection helper (pre-compute for arbitrary points via callback dict)
        w_full, h_full = size[0] * ss, size[1] * ss
        def project(wx, wy, wz):
            ren.SetWorldPoint(wx, wy, wz, 1.0)
            ren.WorldToDisplay()
            dx, dy, _ = ren.GetDisplayPoint()
            return (dx / ss, (h_full - dy) / ss)
        proj_pts["project"] = project

    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(rw)
    w2i.SetInputBufferTypeToRGB()
    w2i.ReadFrontBufferOff()
    w2i.Update()

    vimg = w2i.GetOutput()
    w, h, _ = vimg.GetDimensions()
    arr = numpy_support.vtk_to_numpy(vimg.GetPointData().GetScalars()).reshape(h, w, 3)
    arr = np.flipud(arr)
    img = Image.fromarray(arr).resize(size, Image.Resampling.LANCZOS)
    if return_projector:
        # Note: caller must finalize or we capture matrix first; store composite matrix safely!
        mat = cam.GetCompositeProjectionTransformMatrix(ren.GetTiledAspectRatio(), -1.0, 1.0)
        m_np = np.array([[mat.GetElement(r, c) for c in range(4)] for r in range(4)], dtype=np.float64)
        rw.Finalize()
        def proj_matrix(wx, wy, wz):
            v = m_np @ np.array([wx, wy, wz, 1.0], dtype=np.float64)
            ndc_x, ndc_y = v[0] / v[3], v[1] / v[3]
            px = (ndc_x * 0.5 + 0.5) * size[0]
            py = (1.0 - (ndc_y * 0.5 + 0.5)) * size[1]
            return (px, py)
        return img, proj_matrix
    rw.Finalize()
    return img


def compose_grid_sheet(out_path: Path, main_title: str, subtitle: str, panels, ncols: int, footer: str):
    pw, ph = panels[0][0].size
    nrows = math.ceil(len(panels) / ncols)
    pad = 28
    header_h = 118
    cap_h = 74
    footer_h = 48
    W = pw * ncols + pad * (ncols + 1)
    H = header_h + (ph + cap_h) * nrows + pad * (nrows + 1) + footer_h

    canvas = Image.new("RGB", (W, H), (245, 247, 250))
    draw = ImageDraw.Draw(canvas)
    f_title = get_font(38, bold=True)
    f_sub = get_font(19, bold=False)
    f_badge = get_font(16, bold=True)
    f_ptitle = get_font(23, bold=True)
    f_pcap = get_font(16, bold=False)
    f_foot = get_font(16, bold=False)

    draw.text((pad, 20), main_title, fill=(15, 23, 42), font=f_title)
    draw.text((pad, 72), subtitle, fill=(71, 85, 105), font=f_sub)
    # Right badge
    badge_txt = "ECR-002 FROZEN  ·  215/215 PASS  ·  4 PCB DXF ZERO CHANGE"
    bw_px = 540
    draw.rounded_rectangle([(W - pad - bw_px, 28), (W - pad, 62)], radius=8, fill=(204, 251, 241), outline=(20, 184, 166), width=2)
    draw.text((W - pad - bw_px + 18, 35), badge_txt, fill=(15, 118, 110), font=f_badge)
    draw.line([(pad, header_h - 6), (W - pad, header_h - 6)], fill=(203, 213, 225), width=2)

    for idx, (pimg, pt, pc) in enumerate(panels):
        row, col = divmod(idx, ncols)
        x0 = pad + col * (pw + pad)
        y0 = header_h + pad + row * (ph + cap_h + pad)
        draw.rounded_rectangle([(x0 - 2, y0 - 2), (x0 + pw + 2, y0 + ph + cap_h + 2)], radius=12, fill=(255, 255, 255), outline=(203, 213, 225), width=2)
        canvas.paste(pimg, (x0, y0))
        draw.line([(x0, y0 + ph), (x0 + pw, y0 + ph)], fill=(226, 232, 240), width=1)
        draw.text((x0 + 18, y0 + ph + 10), pt, fill=(15, 23, 42), font=f_ptitle)
        draw.text((x0 + 18, y0 + ph + 44), pc, fill=(71, 85, 105), font=f_pcap)

    draw.line([(pad, H - footer_h), (W - pad, H - footer_h)], fill=(203, 213, 225), width=1)
    draw.text((pad, H - footer_h + 13), footer, fill=(100, 116, 139), font=f_foot)
    canvas.save(out_path, optimize=True)
    print(f"  [OK] Saved {out_path} ({W}x{H})")


def generate_hero_renders():
    print("\n=== [1/2] Rendering 6-Panel Studio Hero Sheet: arch1_v22_hero_renders.png ===")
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
    strap_wp, clasp_wp = build_conceptual_whoop_strap(p_base)
    led1_core_wp, led1_halo_wp = build_led1_glow_solids(p_base)

    # Extra visual details: Screen 3-Pin gold contacts & 4x ball plunger protruding balls
    sc3_list = [
        cq.Workplane("XY").newObject([
            cq.Solid.makeCylinder(0.90, 0.70, cq.Vector(cx, cy, z_deck), cq.Vector(0, 0, 1))
        ])
        for cx, cy in p_scr["contacts_3pin"]["centers_xy"]
    ]
    scr_pins_wp = sc3_list[0].union(sc3_list[1]).union(sc3_list[2])

    pl = p_scr["plunger"]
    pl_balls = []
    for sgn in (-1.0, 1.0):
        for px in pl["xs"]:
            b = cq.Workplane("XY").newObject([cq.Solid.makeSphere(0.55, cq.Vector(px, sgn * 13.05, pl["z_rel_base"]))])
            pl_balls.append(b)
    pl_full = internals["screen_plungers_4x"]
    for b in pl_balls:
        pl_full = pl_full.union(b)

    # Tessellate to VTK
    pd = {
        "base_top": shape_to_vtk_polydata(base_top),
        "base_bot": shape_to_vtk_polydata(base_bot),
        "whoop_pins": shape_to_vtk_polydata(internals["base_whoop_pins"]),
        "strap": shape_to_vtk_polydata(strap_wp, tol=0.04, ang=0.18),
        "clasp": shape_to_vtk_polydata(clasp_wp),
        "base_lens": shape_to_vtk_polydata(internals["base_optical_lens"]),
        "base_contacts": shape_to_vtk_polydata(internals["base_contacts_a40"]),
        "base_mags_top": shape_to_vtk_polydata(internals["base_magnets"]),
        "base_mags_bot": shape_to_vtk_polydata(internals["base_charge_magnets"]),
        "base_mot": shape_to_vtk_polydata(internals["base_motor_0827"]),
        "base_em": shape_to_vtk_polydata(internals["base_em7028"]),
        "base_tmp": shape_to_vtk_polydata(internals["base_tmp117"]),
        "base_screws": shape_to_vtk_polydata(internals["base_screws_m14"]),
        "scr_back": shape_to_vtk_polydata(scr_back),
        "scr_bezel": shape_to_vtk_polydata(scr_bezel),
        "crown_cap": shape_to_vtk_polydata(crown_cap, tol=0.02, ang=0.12),
        "side_btn": shape_to_vtk_polydata(side_btn, tol=0.02, ang=0.12),
        "scr_amoled": shape_to_vtk_polydata(internals["screen_amoled_185"]),
        "scr_pipe": shape_to_vtk_polydata(internals["screen_als_lightpipe"], tol=0.02, ang=0.12),
        "scr_pins": shape_to_vtk_polydata(scr_pins_wp, tol=0.02, ang=0.12),
        "scr_plungers": shape_to_vtk_polydata(pl_full, tol=0.02, ang=0.12),
        "flat_cover": shape_to_vtk_polydata(flat_cover),
        "fc_mags": shape_to_vtk_polydata(internals["flat_cover_magnets_2x"]),
        "desk_stand": shape_to_vtk_polydata(desk_stand),
        "ds_mags": shape_to_vtk_polydata(internals["desk_stand_magnets_2x"]),
        "dock": shape_to_vtk_polydata(dock),
        "led1_core": shape_to_vtk_polydata(led1_core_wp, tol=0.015, ang=0.10),
        "led1_halo": shape_to_vtk_polydata(led1_halo_wp, tol=0.015, ang=0.10),
    }

    am = p_scr["amoled_185"]
    ui_watch_pd, ui_watch_tex = make_amoled_texture_actor(am["len_x"], am["wid_y"], z_deck + am["z_local_max"] + 0.04, mode="watch")
    ui_clock_pd, ui_clock_tex = make_amoled_texture_actor(am["len_x"], am["wid_y"], z_deck + am["z_local_max"] + 0.04, mode="clock")
    ui_charge_pd, ui_charge_tex = make_amoled_texture_actor(am["len_x"], am["wid_y"], z_deck + am["z_local_max"] + 0.04, mode="charging")

    # Refined industrial studio palette
    C_CHARCOAL = (0.21, 0.24, 0.29)
    C_SLATE = (0.31, 0.36, 0.42)
    C_STRAP = (0.15, 0.17, 0.20)
    C_CLASP = (0.64, 0.68, 0.74)
    C_SCR_BACK = (0.28, 0.33, 0.40)
    C_SCR_BEZ = (0.13, 0.16, 0.21)
    C_COVER = (0.48, 0.55, 0.63)
    C_STAND = (0.27, 0.31, 0.38)
    C_GOLD = (0.86, 0.67, 0.22)
    C_CROWN = (0.82, 0.60, 0.22)
    C_TITAN = (0.72, 0.76, 0.81)
    C_LENS = (0.16, 0.46, 0.58)
    C_MAG_N = (0.20, 0.52, 0.90)
    C_MOT = (0.72, 0.36, 0.78)
    C_PCB = (0.09, 0.46, 0.27)
    C_BAT = (0.92, 0.74, 0.18)
    C_DOCK = (0.27, 0.31, 0.37)

    # --- Panel 1: WHOOP Pure-Flat Strapless/Band Form ---
    print("  [1/6] Panel 1: WHOOP Pure-Flat 8.70 mm Band Mode...")
    p1_items = [
        {"pd": pd["base_bot"], "rgb": C_SLATE},
        {"pd": pd["base_top"], "rgb": C_CHARCOAL, "specular": 0.38, "spec_power": 36.0},
        {"pd": pd["whoop_pins"], "rgb": C_TITAN, "specular": 0.75},
        {"pd": pd["led1_core"], "rgb": (0.14, 0.98, 0.50), "ambient": 0.95, "diffuse": 0.15, "feature_edges": False},
        {"pd": pd["led1_halo"], "rgb": (0.18, 1.00, 0.56), "opacity": 0.38, "ambient": 1.0, "diffuse": 0.0, "feature_edges": False},
        {"pd": pd["strap"], "rgb": C_STRAP, "specular": 0.10, "diffuse": 0.78, "feature_edges": False},
        {"pd": pd["clasp"], "rgb": C_CLASP, "specular": 0.65, "spec_power": 50.0},
    ]
    img1 = render_vtk_panel(p1_items, cam_pos=(62, 68, 44), focal_pt=(0, 0, 2.0), zoom=1.18)

    # --- Panel 2: Base Bottom A-4.0 Skin-Side Exterior (Left) + Open Bottom Shell Interior (Right) ---
    print("  [2/6] Panel 2: Base Bottom A-4.0 Exterior + Open Interior (100% Opaque Studio)...")
    # Left (-26, 0, 0): Skin-side exterior flipped upside-down (rot_x=180) facing camera cleanly!
    # Right (+26, 0, 0): Open EVT_base_bottom_shell interior facing camera showing integrated baffle, M1/M2, P1/P2/P3, 0827!
    p2_items = [
        # Left: Opaque Base Skin-Side Exterior (rot_x=180 so bottom Z=0 faces +Z upward to studio key light!)
        {"pd": transform_polydata(pd["base_top"], rot_x=180, trans=(-27.0, 0.0, 8.7)), "rgb": C_CHARCOAL},
        {"pd": transform_polydata(pd["base_bot"], rot_x=180, trans=(-27.0, 0.0, 8.7)), "rgb": C_SLATE},
        {"pd": transform_polydata(pd["base_lens"], rot_x=180, trans=(-27.0, 0.0, 8.7)), "rgb": (0.14, 0.56, 0.72), "specular": 0.90, "spec_power": 95.0},
        {"pd": transform_polydata(pd["base_contacts"], rot_x=180, trans=(-27.0, 0.0, 8.7)), "rgb": C_GOLD, "specular": 0.88, "spec_power": 70.0},
        {"pd": transform_polydata(pd["whoop_pins"], rot_x=180, trans=(-27.0, 0.0, 8.7)), "rgb": C_TITAN, "specular": 0.78},
        # Right: Opaque Open EVT_base_bottom_shell Interior (Z=0..3.95 facing +Z upward!)
        {"pd": transform_polydata(pd["base_bot"], trans=(+25.0, 0.0, 2.0)), "rgb": (0.34, 0.39, 0.46)},
        {"pd": transform_polydata(pd["base_em"], trans=(+25.0, 0.0, 2.0)), "rgb": (0.94, 0.40, 0.12)},
        {"pd": transform_polydata(pd["base_tmp"], trans=(+25.0, 0.0, 2.0)), "rgb": (0.06, 0.76, 0.78)},
        {"pd": transform_polydata(pd["base_contacts"], trans=(+25.0, 0.0, 2.0)), "rgb": C_GOLD, "specular": 0.88, "spec_power": 70.0},
        {"pd": transform_polydata(pd["base_mags_bot"], trans=(+25.0, 0.0, 2.0)), "rgb": (0.18, 0.56, 0.96), "specular": 0.55},
        {"pd": transform_polydata(pd["base_mot"], trans=(+25.0, 0.0, 2.0)), "rgb": (0.76, 0.38, 0.86), "specular": 0.50},
    ]
    img2 = render_vtk_panel(p2_items, cam_pos=(0, -64, 96), focal_pt=(-1.0, 0.0, 4.5), zoom=1.22)

    # --- Panel 3: Standalone Screen v2.2 2.81 mm Shallow Back + Snap-On Flat Back Cover ---
    print("  [3/6] Panel 3: Screen v2.2 2.81 mm Shallow Step Back + ME-HC-1 Flat Back Cover...")
    def scr_unit_at(dx, dy, dz, with_cover=False, explode_cover=0.0):
        t = (dx, dy, dz)
        lst = [
            {"pd": transform_polydata(pd["scr_back"], trans=t), "rgb": C_SCR_BACK},
            {"pd": transform_polydata(pd["scr_bezel"], trans=t), "rgb": C_SCR_BEZ},
            {"pd": transform_polydata(pd["crown_cap"], trans=t), "rgb": C_CROWN, "specular": 0.68},
            {"pd": transform_polydata(pd["side_btn"], trans=t), "rgb": C_TITAN, "specular": 0.50},
            {"pd": transform_polydata(pd["scr_pins"], trans=t), "rgb": C_GOLD, "specular": 0.80},
            {"pd": transform_polydata(pd["scr_plungers"], trans=t), "rgb": C_TITAN, "specular": 0.75},
        ]
        if with_cover:
            ct = (dx, dy, dz + p_acc["flat_back_cover"]["seat_z_rel_base"] - explode_cover)
            lst.append({"pd": transform_polydata(pd["flat_cover"], trans=ct), "rgb": C_COVER, "specular": 0.35})
            if explode_cover > 0.5:
                lst.append({"pd": transform_polydata(pd["fc_mags"], trans=ct), "rgb": C_MAG_N})
        return lst

    p3_items = (
        scr_unit_at(-29.0, 0.0, 0.0, with_cover=False)
        + scr_unit_at(+29.0, 0.0, 0.0, with_cover=True, explode_cover=0.0)
    )
    img3 = render_vtk_panel(p3_items, cam_pos=(8, 66, -74), focal_pt=(0, 0, 9.5), view_up=(0, 0, -1), zoom=1.22)

    # --- Panel 4: 45-deg Desk Clock & AI Voice Mini Stand ---
    print("  [4/6] Panel 4: 45-deg Desk Clock & AI Voice Stand (with Glowing AMOLED UI)...")
    ds = p_acc["desk_stand_45deg"]
    yc, zc = ds["cradle_center_yz"]
    tilt = ds["tilt_deg"]
    def to_stand(poly):
        return transform_polydata(poly, pre_trans=(0, 0, -z_deck), rot_z=-90.0, rot_x=tilt, trans=(0.0, yc, zc))

    p4_items = [
        {"pd": pd["desk_stand"], "rgb": C_STAND, "specular": 0.32},
        {"pd": to_stand(pd["scr_back"]), "rgb": C_SCR_BACK},
        {"pd": to_stand(pd["scr_bezel"]), "rgb": C_SCR_BEZ},
        {"pd": to_stand(pd["scr_amoled"]), "rgb": (0.04, 0.08, 0.12), "specular": 0.80, "spec_power": 90.0},
        {"pd": to_stand(ui_clock_pd), "tex": ui_clock_tex, "feature_edges": False},
        {"pd": to_stand(pd["scr_pipe"]), "rgb": (0.55, 0.88, 1.0)},
        {"pd": to_stand(pd["crown_cap"]), "rgb": C_CROWN, "specular": 0.72, "spec_power": 50.0},
        {"pd": to_stand(pd["side_btn"]), "rgb": C_TITAN, "specular": 0.55},
    ]
    img4 = render_vtk_panel(p4_items, cam_pos=(56, -78, 48), focal_pt=(0, 2, 22.0), zoom=1.22)

    # --- Panel 5: Docked Watch (18.18 mm) Real 3D Cutaway at X = 0.00 mm (Plungers + 90-deg Shoulder Rail!) ---
    print("  [5/6] Panel 5: Docked Watch (18.18 mm) + Real 3D YZ Cutaway at X = 0.00 mm...")
    clip_x0 = cad.make_box(-40.0, 0.0, -30.0, 30.0, -3.0, 28.0)
    p5_items = []
    for wp_part, col, spec in (
        (base_bot, C_SLATE, 0.28),
        (base_top, C_CHARCOAL, 0.32),
        (internals["base_optical_lens"], C_LENS, 0.75),
        (internals["base_opt_pcb"], C_PCB, 0.30),
        (internals["base_main_pcb"], C_PCB, 0.30),
        (internals["base_battery_501420"], C_BAT, 0.35),
        (internals["base_magnets"], C_MAG_N, 0.50),
        (scr_back, (0.16, 0.44, 0.64), 0.32),
        (scr_bezel, C_SCR_BEZ, 0.30),
        (internals["screen_magnets"], (0.14, 0.62, 0.94), 0.50),
        (internals["screen_hall_trigger_magnets"], (0.92, 0.32, 0.52), 0.50),
        (internals["screen_battery_502030"], (0.95, 0.78, 0.22), 0.35),
        (internals["screen_sf32lb52"], (0.58, 0.63, 0.70), 0.45),
        (internals["screen_pcb"], C_PCB, 0.30),
        (internals["screen_amoled_185"], (0.04, 0.10, 0.14), 0.75),
        (crown_cap, C_CROWN, 0.70),
        (pl_full, (0.85, 0.88, 0.92), 0.80),
    ):
        cut_s = wp_part.intersect(clip_x0)
        if cut_s.solids().vals():
            p5_items.append({"pd": shape_to_vtk_polydata(cut_s, tol=0.02, ang=0.12), "rgb": col, "specular": spec})
    img5 = render_vtk_panel(p5_items, cam_pos=(66, 26, 24), focal_pt=(-5, 0, 9.2), zoom=1.24)

    # --- Panel 6: ChargeDock v2.2 Single-Set Daily Dual-Charging (Screenless WHOOP Base Left + Single Screen Right!) ---
    print("  [6/6] Panel 6: ChargeDock v2.2 Single-Set Daily Dual-Charging (Screenless Base Left + Single Screen Right)...")
    bay_z = p_dock["bay_floor_z"]
    bx, by = p_dock["base_origin_in_dock_xy"]  # (-26.70, +7.80)
    sx = p_dock["screen_bay_center_xy"][0]     # +21.50
    z_seat = z_deck - p_scr["anti_rock_feet"]["protrusion_z"]

    def to_left(poly):
        return transform_polydata(poly, rot_z=-90.0, trans=(bx, by, bay_z))

    def to_right(poly, rz=-90.0):
        return transform_polydata(poly, rot_z=rz, trans=(sx, 0.0, bay_z - z_seat))

    p6_items = [
        {"pd": pd["dock"], "rgb": C_DOCK, "specular": 0.28},
        # Left Bay: Single Screenless WHOOP Pure-Flat Base Face-Up (pure flat top up, +Y glowing green LED1 exposed!)
        {"pd": to_left(pd["base_bot"]), "rgb": C_SLATE},
        {"pd": to_left(pd["base_top"]), "rgb": C_CHARCOAL, "specular": 0.42, "spec_power": 38.0},
        {"pd": to_left(pd["base_lens"]), "rgb": C_LENS, "specular": 0.85},
        {"pd": to_left(pd["whoop_pins"]), "rgb": C_TITAN, "specular": 0.78},
        {"pd": to_left(pd["led1_core"]), "rgb": (0.12, 0.99, 0.48), "ambient": 0.98, "diffuse": 0.12, "feature_edges": False},
        {"pd": to_left(pd["led1_halo"]), "rgb": (0.16, 1.00, 0.56), "opacity": 0.48, "ambient": 1.0, "diffuse": 0.0, "feature_edges": False},
        # Right Bay: The ONLY 1 Screen v2.2 (1.85" AMOLED glowing with charging/time UI!)
        {"pd": to_right(pd["scr_back"], -90.0), "rgb": C_SCR_BACK},
        {"pd": to_right(pd["scr_bezel"], -90.0), "rgb": C_SCR_BEZ},
        {"pd": to_right(pd["scr_amoled"], -90.0), "rgb": (0.04, 0.08, 0.12), "specular": 0.82},
        {"pd": to_right(ui_charge_pd, -90.0), "tex": ui_charge_tex, "feature_edges": False},
        {"pd": to_right(pd["scr_pipe"], -90.0), "rgb": (0.55, 0.88, 1.0)},
        {"pd": to_right(pd["crown_cap"], -90.0), "rgb": C_CROWN, "specular": 0.72, "spec_power": 50.0},
        {"pd": to_right(pd["side_btn"], -90.0), "rgb": C_TITAN, "specular": 0.55},
    ]
    img6, proj6 = render_vtk_panel(
        p6_items, cam_pos=(20, -112, 74), focal_pt=(0, 3, 13.0), zoom=1.24, return_projector=True,
    )
    # Crisp precision callouts directly anchored to 3D B-Rep features on Panel 6!
    dr6 = ImageDraw.Draw(img6)
    f_c6_b = get_font(18, bold=True)
    f_c6_s = get_font(15, bold=False)

    # 1. Left Bay Screenless WHOOP Pure-Flat Top callout
    p_base_top = proj6(-26.70, +10.0, bay_z + 8.70)
    b1 = (32, 30, 392, 94)
    dr6.rounded_rectangle(b1, radius=10, fill=(255, 255, 255), outline=(51, 65, 85), width=2)
    dr6.text((b1[0] + 14, b1[1] + 9), "左槽：无屏 WHOOP 纯平底座", fill=(15, 23, 42), font=f_c6_b)
    dr6.text((b1[0] + 14, b1[1] + 36), "纯平无孔顶面朝上 · 底面光学窗对准沉窝", fill=(71, 85, 105), font=f_c6_s)
    dr6.line([(b1[0] + 200, b1[3]), (p_base_top[0], p_base_top[1])], fill=(51, 65, 85), width=2)
    dr6.ellipse([(p_base_top[0] - 5, p_base_top[1] - 5), (p_base_top[0] + 5, p_base_top[1] + 5)], fill=(51, 65, 85), outline=(255, 255, 255), width=2)

    # 2. Glowing Green +Y LED1 callout — placed in clean upper-center sky gap so leader never crosses body!
    p_led = proj6(-13.64, +2.30, bay_z + 5.15)
    b2 = (412, 30, 756, 94)
    dr6.rounded_rectangle(b2, radius=10, fill=(236, 253, 245), outline=(16, 185, 129), width=2)
    dr6.text((b2[0] + 14, b2[1] + 9), "+Y 绿色 LED1 呼吸指示灯", fill=(6, 95, 70), font=f_c6_b)
    dr6.text((b2[0] + 14, b2[1] + 36), "正面朝上清晰外露（高出座顶 +2.05 mm）", fill=(4, 120, 87), font=f_c6_s)
    dr6.line([(b2[0] + 126, b2[3]), (p_led[0], p_led[1])], fill=(16, 185, 129), width=3)
    dr6.ellipse([(p_led[0] - 9, p_led[1] - 9), (p_led[0] + 9, p_led[1] + 9)], outline=(16, 185, 129), width=3)

    # 3. Right Bay Single Screen v2.2 callout
    p_scr_top = proj6(+22.0, +10.0, bay_z + 9.40)
    b3 = (776, 30, 1130, 94)
    dr6.rounded_rectangle(b3, radius=10, fill=(255, 255, 255), outline=(2, 132, 199), width=2)
    dr6.text((b3[0] + 14, b3[1] + 9), "右槽：唯一 1 块 1.85\" 无线屏", fill=(12, 74, 110), font=f_c6_b)
    dr6.text((b3[0] + 14, b3[1] + 36), "磁吸对位直充 · 亮起充电与时间界面", fill=(3, 105, 161), font=f_c6_s)
    dr6.line([(b3[0] + 140, b3[3]), (p_scr_top[0], p_scr_top[1])], fill=(2, 132, 199), width=2)
    dr6.ellipse([(p_scr_top[0] - 5, p_scr_top[1] - 5), (p_scr_top[0] + 5, p_scr_top[1] + 5)], fill=(2, 132, 199), outline=(255, 255, 255), width=2)

    compose_grid_sheet(
        PREVIEWS / "arch1_v22_hero_renders.png",
        "Dyad Band v2.2（架构 1 · ECR-002）全形态工业级多视角渲染图",
        "WHOOP 8.70 mm 纯平顶面 + 底面 A-4.0 贴肤充 + 方案 I 2.81 mm 极浅肩轨 + 磁吸平底盖 + 45° 桌面时钟小斜座 + ChargeDock v2.2",
        [
            (img1, "1. 无屏 WHOOP 纯平腕带形态（H = 8.70 mm）", "100% 封闭光滑纯平顶面（取消顶触点/燕尾）· 上肩 Z=6.5~7.8 隐形腰线 · 22 mm WHOOP 表耳"),
            (img2, "2. 底座底面 A-4.0 外观（左）& 底壳内构实装（右）", "左：镜片 + 西移镀金触点 (+3.8/+7.8/+11.8,+5.2) + 平底沉台 | 右：一体挡墙 + EM7028/TMP117 + M1/M2 + 0827 新位"),
            (img3, "3. 单拿屏幕 2.81 mm 去拱桥浅背 & 磁吸平底盖", "左：-61% 极浅阶梯背 + 4×Ø2.0×3.0 波珠（X=0/+5.5） | 右：平底盖一吸即平（ME-HC-1 双对角磁）"),
            (img4, "4. 45° 桌面时钟 / AI 语音迷你斜座（ME-HC-1）", "42×46×36.5 mm 稳重防倾底座 + 底部配重槽 · 右侧表冠/侧键 & 6点 1506 喇叭出音口 100% 无遮挡"),
            (img5, "5. 合体腕表（18.18 mm）& X=0 真实 3D 剖切", "90° 上肩平直咬合（1.00mm 槽 / 1.91mm 实壁）+ Ø2.0×3.0 波珠锁止 + E73 0.82mm 实顶壁 + LED1 外露"),
            (img6, "6. ChargeDock v2.2 单套日常双充（55.82 cm³ < 70 cm³）", "左槽充无屏纯平底座（正面朝上露 LED1）+ 右槽充 1.85\" 屏幕；亦支持不拆屏把合体手表直接放左槽单充底座"),
        ],
        ncols=3,
        footer="True OpenCASCADE B-Rep -> VTK 2x Supersampled Studio Phong Render  |  ChargeDock v2.2 = 55.82 cm3 (< 70 cm3 freePrint)  |  CPL-01-v2.2-Arch1-WHOOP",
    )


def generate_cross_sections():
    print("\n=== [2/2] Rendering Precision Annotated Engineering Cross-Sections: arch1_v22_cross_sections.png ===")
    setup_matplotlib_cjk()
    p_base, p_scr, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["dock"]
    prof = cad.compute_screen_v22_rail_profile(p_base, p_scr, delta_mm=0.0)

    fig, axes = plt.subplots(2, 2, figsize=(19, 13.5), dpi=180)
    fig.patch.set_facecolor("#F8FAFC")
    fig.suptitle(
        "Dyad Band v2.2（架构 1 · ECR-002）关键工程纵横剖面与硬契约尺寸核验图",
        fontsize=16, fontweight="bold", color="#0F172A", y=0.985,
    )

    bw = p_base["body_wid_y"] / 2.0  # 13.00
    bh = p_base["body_h_z"]          # 8.70
    wc = p_base["waist_chamfer"]
    zh, tuck, tc = wc["z_height"], wc["tuck_y"], wc["top_edge_chamfer"]
    sr = p_base["shoulder_rail"]
    z_deck = bh + p_scr["dock_air_gap_z"]  # 8.78
    z_top = z_deck + p_scr["body_h_z"]     # 18.18
    sw_half = p_scr["body_wid_y"] / 2.0    # 20.00

    # =========================================================================
    # PANEL A: YZ Cross-Section at X = +5.50 / 0.00 mm
    # =========================================================================
    ax = axes[0, 0]
    ax.set_title("A. YZ 横剖面（上肩 1.00mm 槽 / 1.91mm 实壁 / E73 0.82mm 顶壁 / 2.81mm 浅唇 / Ø2.0×3.0 波珠）", fontsize=10.5, fontweight="bold", pad=10)
    sr_y = bw - sr["depth_y"]  # 12.00
    base_yz = [
        (-(bw - tuck), 0), (bw - tuck, 0), (bw, zh),
        (bw, sr["z_min"]), (sr_y, sr["z_min"]), (sr_y, sr["z_max"]), (bw, sr["z_max"]),
        (bw, bh - tc), (bw - tc, bh), (-(bw - tc), bh), (-bw, bh - tc),
        (-bw, sr["z_max"]), (-sr_y, sr["z_max"]), (-sr_y, sr["z_min"]), (-bw, sr["z_min"]),
        (-bw, zh), (-(bw - tuck), 0),
    ]
    ax.add_patch(patches.Polygon(base_yz, closed=True, facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.6, label="Base v2.2-WHOOP（H=8.70mm）"))
    # Base internals: Main PCB, E73 (Z=4.85..7.77), Top Magnets (Z=7.10..8.10), M1/M2 (Z=0.45..1.45), 0827 motor
    mp = p_base["main_pcb"]
    ax.add_patch(patches.Rectangle((mp["y_min"], mp["z_min"]), mp["wid_y"], mp["thick_z"], facecolor="#16A34A", edgecolor="#14532D", label="Base_Main v3（零改动）"))
    e73 = p_base["e73_module"]
    ax.add_patch(patches.Rectangle((e73["y_min"], e73["z_min"]), e73["wid_y"], e73["thick_z"], facecolor="#64748B", edgecolor="#1E293B", label="E73（Z=4.85..7.77 · 顶壁0.82mm）"))
    for sy in (-8.5, 8.5):
        ax.add_patch(patches.Rectangle((sy - 1.5, 7.10), 3.0, 1.00, facecolor="#2563EB", edgecolor="#1E3A8A", label="底座顶磁 5×3×1.0（Z=7.1~8.1）" if sy < 0 else None))
        ax.add_patch(patches.Rectangle((sy - 1.5, z_deck + 0.40), 3.0, 1.50, facecolor="#0284C7", edgecolor="#0C4A6E", label="屏幕磁 5×3×1.5（棋盘极性）" if sy < 0 else None))
    # Bottom M1/M2 & P2/P3 & LED1 projection
    ax.add_patch(patches.Rectangle((9.10 - 1.5, 0.45), 3.0, 1.00, facecolor="#3B82F6", alpha=0.8, edgecolor="#1D4ED8", label="底充 M1/M2（0.45mm 蒙皮）"))
    ax.add_patch(patches.Rectangle((1.50 - 1.5, 0.45), 3.0, 1.00, facecolor="#3B82F6", alpha=0.8, edgecolor="#1D4ED8"))
    ax.add_patch(patches.Rectangle((5.20 - 0.90, 0.15), 1.80, 1.50, facecolor="#F59E0B", edgecolor="#92400E", label="底充 A-4.0 镀金触点"))
    ax.add_patch(patches.Circle((12.80, 5.15), 0.60, facecolor="#22C55E", edgecolor="#14532D", lw=1.4, label="LED1（+Y Z=5.15mm）"))

    # Screen v2.2 2.81 mm shallow lip + 90-deg rail tongue + 4x D2.0x3.0 plungers
    y_in, y_out, y_tip = prof["y_inner_wall"], prof["y_outer_lip"], prof["y_tooth_tip"]
    zt0, zt1 = prof["z_t_bot"], prof["z_t_top"]
    zb = p_scr["shoulder_lip"]["z_bottom_rel_base"]  # 5.97
    scr_yz = [
        (-sw_half, z_deck), (-y_out, z_deck), (-y_out, zb), (-y_in, zb),
        (-y_in, zt0), (-y_tip, zt0), (-y_tip, zt1), (-y_in, zt1), (-y_in, z_deck),
        (y_in, z_deck), (y_in, zt1), (y_tip, zt1), (y_tip, zt0), (y_in, zt0),
        (y_in, zb), (y_out, zb), (y_out, z_deck), (sw_half, z_deck),
        (sw_half, z_top), (-sw_half, z_top),
    ]
    ax.add_patch(patches.Polygon(scr_yz, closed=True, facecolor="#94A3B8", alpha=0.35, edgecolor="#0F172A", lw=1.6, label="Screen v2.2（H_drop=2.81mm）"))
    # Plungers (D2.0x3.0 @ Z=7.75, |Y|=13.18..16.18)
    for sgn in (-1, 1):
        y0p = sgn * y_in if sgn > 0 else -y_in - 3.0
        ax.add_patch(patches.Rectangle((y0p, 7.75 - 1.0), 3.0, 2.0, facecolor="#E2E8F0", edgecolor="#DC2626", lw=1.5, ls="--", label="Ø2.0×3.0 波珠（Ø1.96孔）" if sgn > 0 else None))
        ax.add_patch(patches.Circle((sgn * 13.02, 7.75), 0.55, facecolor="#EF4444", edgecolor="#7F1D1D"))
    # 502030 battery & AMOLED inside Screen
    bat = p_scr["battery_502030"]
    ax.add_patch(patches.Rectangle((bat["y_min"], z_deck + bat["z_local_min"]), bat["wid_y"], bat["thick_z"], facecolor="#FACC15", alpha=0.75, edgecolor="#B45309", label="502030 电池"))
    am = p_scr["amoled_185"]
    ax.add_patch(patches.Rectangle((-am["wid_y"] / 2, z_deck + am["z_local_min"]), am["wid_y"], am["thick_z"], facecolor="#0F766E", edgecolor="#134E4A", label="1.85\" AMOLED"))

    # Key Dimension Annotations
    ax.annotate("E73 实顶壁 0.82mm\n(≥0.80mm 红线)", xy=(0.0, 8.30), xytext=(0.0, 12.0),
                ha="center", fontsize=8, fontweight="bold", color="#B91C1C",
                arrowprops=dict(arrowstyle="->", color="#B91C1C", lw=1.3),
                bbox=dict(boxstyle="round,pad=0.2", fc="#FEF2F2", ec="#DC2626", lw=0.8))
    ax.annotate("上肩槽 1.00mm 深\n后背实壁 1.91mm", xy=(-11.1, 7.3), xytext=(-18.5, 2.6),
                ha="center", fontsize=8, fontweight="bold", color="#1D4ED8",
                arrowprops=dict(arrowstyle="->", color="#1D4ED8", lw=1.3),
                bbox=dict(boxstyle="round,pad=0.2", fc="#EFF6FF", ec="#2563EB", lw=0.8))
    ax.annotate("唇底 Z=5.97\n距 LED1 +0.82mm", xy=(13.2, 5.60), xytext=(18.5, 2.2),
                ha="center", fontsize=8, fontweight="bold", color="#15803D",
                arrowprops=dict(arrowstyle="->", color="#15803D", lw=1.3),
                bbox=dict(boxstyle="round,pad=0.2", fc="#F0FDF4", ec="#16A34A", lw=0.8))
    ax.annotate("", xy=(21.8, 0.0), xytext=(21.8, z_top), arrowprops=dict(arrowstyle="<->", color="#0F172A", lw=1.5))
    ax.text(22.2, z_top / 2, "合体总厚\n18.18mm", fontsize=8, fontweight="bold", va="center", color="#0F172A")
    ax.set_xlim(-23.5, 26.5); ax.set_ylim(-1.2, 20.8); ax.set_aspect("equal"); ax.grid(True, alpha=0.28)
    ax.set_xlabel("Y (mm)  [-Y = 9点 BLE | +Y = 3点表冠 / LED1]"); ax.set_ylabel("Z (mm)")
    ax.legend(loc="upper left", fontsize=6.5, ncol=2, framealpha=0.92)

    # =========================================================================
    # PANEL B: XZ Longitudinal Section along Y = +5.20 mm (A-4.0 Contacts!)
    # =========================================================================
    ax = axes[0, 1]
    ax.set_title("B. XZ 纵剖面（Y = +5.20 mm A-4.0 触点线）：P1 ≤1.65 避 OptSub / T666 @ P2,P3 4.05mm 净空", fontsize=10.5, fontweight="bold", pad=10)
    bl, ll = p_base["body_len_x"], p_base["lower_box_len_x"]
    ax.add_patch(patches.Rectangle((-bl / 2, p_base["lower_box_z_max"]), bl, bh - p_base["lower_box_z_max"], facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.5, label="Base v2.2 壳体（8.70mm）"))
    ax.add_patch(patches.Rectangle((-ll / 2, 0.0), ll, p_base["lower_box_z_max"], facecolor="#CBD5E1", edgecolor="#1E293B", lw=1.5))
    # Internal cavities in Base at Y=+5.20
    ax.add_patch(patches.Rectangle((-19.8, 0.95), 14.3, 5.07, facecolor="#FFFFFF", edgecolor="#94A3B8", ls=":"))
    ax.add_patch(patches.Rectangle((-5.5, 0.85), 18.9, 3.20, facecolor="#FFFFFF", edgecolor="#94A3B8", ls=":"))
    ax.add_patch(patches.Rectangle((-5.5, 4.05), 25.45, 3.83, facecolor="#FFFFFF", edgecolor="#94A3B8", ls=":"))
    # Base internals
    b5 = p_base["battery_501420"]
    ax.add_patch(patches.Rectangle((b5["x_min"], b5["z_min"]), b5["len_x"], b5["thick_z"], facecolor="#FDE047", alpha=0.85, edgecolor="#A16207", label="501420+PCM 电池"))
    osb = p_base["optical_subboard"]
    ax.add_patch(patches.Rectangle((osb["x_min"], osb["z_min"]), osb["len_x"], osb["thick_z"], facecolor="#10B981", edgecolor="#065F46", lw=1.5, label="Base_OptSub v3（Z=2.01..2.81）"))
    ax.add_patch(patches.Rectangle((-2.75, 2.81), 5.50, 1.00, facecolor="#E2E8F0", edgecolor="#475569", label="FH34SRJ 8P FPC（Z=2.81..3.81）"))
    ax.add_patch(patches.Rectangle((mp["x_min"], mp["z_min"]), mp["len_x"], mp["thick_z"], facecolor="#16A34A", edgecolor="#14532D", lw=1.5, label="Base_Main v3（Z=4.05..4.85）"))
    ax.add_patch(patches.Rectangle((e73["x_min"], e73["z_min"]), e73["len_x"], e73["thick_z"], facecolor="#64748B", edgecolor="#1E293B", label="E73 模组（Z_max=7.77）"))
    # BLE keepout zone X in [14.3, 19.8]
    ax.add_patch(patches.Rectangle((14.30, 0.0), 5.50, 8.70, facecolor="#FCA5A5", alpha=0.35, edgecolor="#DC2626", ls="--", lw=1.3, label="+X BLE 天线净空（X≥14.30）"))
    # A-4.0 Contacts P1(+3.80), P2(+7.80), P3(+11.80)
    for idx_p, (px, nm) in enumerate([(3.80, "P1\nGND"), (7.80, "P2\n5V"), (11.80, "P3\nGND")]):
        # 0.15 mm micro-recess
        ax.add_patch(patches.Rectangle((px - 1.075, 0.0), 2.15, 0.15, facecolor="#FFFFFF", edgecolor="#B45309", lw=0.8))
        # Contact pin
        ax.add_patch(patches.Rectangle((px - 0.90, 0.15), 1.80, 1.50, facecolor="#F59E0B", edgecolor="#78350F", lw=1.4, label="A-4.0 触点（0.15mm微沉台）" if idx_p == 0 else None))
        # Headroom arrow for P2/P3 (T666 up to Z=4.05)
        if idx_p >= 1:
            ax.add_patch(patches.Rectangle((px - 0.90, 1.65), 1.80, 2.40, facecolor="#FEF3C7", alpha=0.55, edgecolor="#D97706", ls=":"))
        ax.text(px, -0.75, nm, fontsize=7.5, fontweight="bold", ha="center", va="top", color="#92400E")

    # WHOOP pins
    for sx_p in (-1, 1):
        ax.add_patch(patches.Circle((sx_p * p_base["whoop_lug"]["pin_x"], p_base["whoop_lug"]["pin_z"]), 0.75, facecolor="#CBD5E1", edgecolor="#0F172A"))

    # Annotations
    ax.annotate("P1 限高 Z≤1.65\n距 OptSub +0.36mm", xy=(3.80, 1.83), xytext=(-5.2, -4.1),
                ha="center", fontsize=8, fontweight="bold", color="#047857",
                arrowprops=dict(arrowstyle="->", color="#047857", lw=1.3),
                bbox=dict(boxstyle="round,pad=0.22", fc="#ECFDF5", ec="#10B981", lw=0.9))
    ax.annotate("T666 @ P2/P3\n4.05mm 全净空直抵主板", xy=(9.80, 2.90), xytext=(9.2, -4.2),
                ha="center", fontsize=8, fontweight="bold", color="#B45309",
                arrowprops=dict(arrowstyle="->", color="#B45309", lw=1.3),
                bbox=dict(boxstyle="round,pad=0.22", fc="#FFFBEB", ec="#D97706", lw=0.9))
    ax.annotate("P3 距 BLE\n+1.58mm", xy=(13.5, 1.2), xytext=(20.2, -4.0),
                ha="center", fontsize=8, fontweight="bold", color="#DC2626",
                arrowprops=dict(arrowstyle="->", color="#DC2626", lw=1.3),
                bbox=dict(boxstyle="round,pad=0.22", fc="#FEF2F2", ec="#DC2626", lw=0.9))
    ax.annotate("E73 上方纯平实顶壁 0.82mm (≥0.80mm)", xy=(10.8, 8.28), xytext=(-4.0, 10.6),
                ha="center", fontsize=8.5, fontweight="bold", color="#0F172A",
                arrowprops=dict(arrowstyle="->", color="#0F172A", lw=1.3),
                bbox=dict(boxstyle="round,pad=0.25", fc="#F1F5F9", ec="#475569", lw=0.9))
    ax.set_xlim(-26, 26); ax.set_ylim(-6.0, 12.4); ax.set_aspect("equal"); ax.grid(True, alpha=0.28)
    ax.set_xlabel("X (mm)  [-X 电池仓 | 居中 OptSub | +X 主板/A-4.0/BLE]"); ax.set_ylabel("Z (mm)")
    ax.legend(loc="upper right", fontsize=6.5, ncol=2, framealpha=0.92)

    # =========================================================================
    # PANEL C: XY Coupling Map (Base Bottom A-4.0 + Screen 4x Plungers vs -Y BLE!)
    # =========================================================================
    ax = axes[1, 0]
    ax.set_title("C. XY 核心接口平面图：底座底面 A-4.0 + M1/M2 + 0827 新位 & 屏幕 4×波珠避让 -Y BLE 净空", fontsize=10.5, fontweight="bold", pad=10)
    # Screen outer outline (dashed)
    ax.add_patch(patches.Rectangle((-24.9, -20.0), 49.8, 40.0, facecolor="#F8FAFC", edgecolor="#64748B", lw=1.2, ls="--", label="Screen v2.2 外廓（49.8×40.0）"))
    # Screen -Y BLE antenna keepout
    ax.add_patch(patches.Rectangle((-22.8, -18.0), 18.4, 6.8, facecolor="#FCA5A5", alpha=0.45, edgecolor="#DC2626", lw=1.5, ls="--", label="屏 -Y BLE 禁金属区（X∈[-22.8,-4.4]）"))
    # Base outline
    ax.add_patch(patches.Rectangle((-21.2, -13.0), 42.4, 26.0, facecolor="#E2E8F0", alpha=0.75, edgecolor="#1E293B", lw=1.8, label="Base v2.2 外廓（42.4×26.0）"))
    # Base +X BLE keepout
    ax.add_patch(patches.Rectangle((14.3, -10.5), 5.5, 21.0, facecolor="#FECACA", alpha=0.45, edgecolor="#B91C1C", ls=":", lw=1.2, label="底座 +X BLE 净空（X≥14.3）"))
    # Integrated baffle & EM7028 & TMP117
    ax.add_patch(patches.Circle((0, 0), 3.75, facecolor="#94A3B8", edgecolor="#0F172A", lw=1.4, label="一体遮光挡墙（Ø7.50）"))
    ax.add_patch(patches.Rectangle((-2.0, -1.2), 4.0, 2.4, facecolor="#EA580C", edgecolor="#7C2D12"))
    ax.add_patch(patches.Circle((0, -5.2), 1.15, facecolor="#06B6D4", edgecolor="#164E63", label="TMP117（0,-5.2）"))
    # Relocated 0827 motor (+9.75, -4.80)
    ax.add_patch(patches.Circle((9.75, -4.80), 4.10, facecolor="#DDD6FE", edgecolor="#7C3AED", lw=1.6, label="0827 新位（+9.75,-4.80 · Ø8.2）"))
    # Bottom A-4.0 contacts P1/P2/P3
    for i, (px, py) in enumerate(p_base["contacts_a40"]["centers_xy"]):
        ax.add_patch(patches.Circle((px, py), 0.925, facecolor="#F59E0B", edgecolor="#78350F", lw=1.4, label="底充 P1/P2/P3（4.0mm 间距）" if i == 0 else None))
    # Bottom M1/M2 dipole
    ax.add_patch(patches.Rectangle((8.5 - 2.5, 9.1 - 1.5), 5.0, 3.0, facecolor="#2563EB", alpha=0.80, edgecolor="#1E3A8A", label="M1(+8.5,+9.1) N↓ / M2(+8.5,+1.5) S↓"))
    ax.add_patch(patches.Rectangle((8.5 - 2.5, 1.5 - 1.5), 5.0, 3.0, facecolor="#60A5FA", alpha=0.80, edgecolor="#1E3A8A"))
    ax.text(8.5, 9.1, "M1 N↓", fontsize=6.5, color="white", fontweight="bold", ha="center", va="center")
    ax.text(8.5, 1.5, "M2 S↓", fontsize=6.5, color="#0F172A", fontweight="bold", ha="center", va="center")
    # 4x Top/Screen Checkerboard Magnets
    for i, (mx, my) in enumerate(p_base["magnets"]["centers_xy"]):
        pol = "N" if (mx * my > 0) else "S"
        ax.add_patch(patches.Rectangle((mx - 2.5, my - 1.5), 5.0, 3.0, facecolor="none", edgecolor="#0284C7", lw=1.3, ls="-.", label="4×棋盘合体磁（±10.5,±8.5）" if i == 0 else None))
        tx_m = mx + (1.7 if mx > 0 else 0.0)
        ty_m = my + (-0.9 if (mx > 0 and my < 0) else (-0.8 if (mx > 0 and my > 0) else 0.0))
        ax.text(tx_m, ty_m, f"顶{pol}", fontsize=6.5, color="#0369A1", fontweight="bold", ha="center", va="center")
    # 2x Screen Hall Trigger Magnets (0, +/-8.5)
    for i, (hx, hy) in enumerate(p_scr["hall_trigger_magnets"]["centers_xy"]):
        ax.add_patch(patches.Rectangle((hx - 1.5, hy - 1.0), 3.0, 2.0, facecolor="#EC4899", alpha=0.8, edgecolor="#831843", label="2×霍尔磁 (0,±8.5) N↓" if i == 0 else None))
    # 4x D2.0x3.0 Plungers (X=0.0, +5.5 on +/-Y) + 3 Base Dimples (-5.5, 0.0, +5.5)
    for sgn in (-1, 1):
        for dx_d in (-5.5, 0.0, 5.5):
            ax.add_patch(patches.Circle((dx_d, sgn * 12.85), 0.55, facecolor="#0F172A"))
        for idx_pl, px_pl in enumerate((0.0, 5.5)):
            y0p = sgn * 13.18 if sgn > 0 else -16.18
            ax.add_patch(patches.Rectangle((px_pl - 1.0, y0p), 2.0, 3.0, facecolor="#EF4444", edgecolor="#7F1D1D", lw=1.3, label="4× Ø2.0×3.0 波珠（X=0/+5.5）" if (sgn < 0 and idx_pl == 0) else None))
    # BLE clearance arrow
    ax.annotate("", xy=(0.0, -14.7), xytext=(-4.40, -14.7), arrowprops=dict(arrowstyle="<->", color="#DC2626", lw=1.6))
    ax.text(-2.2, -17.3, "+4.40mm 水平\n(3D 5.67mm)", fontsize=7.5, fontweight="bold", color="#DC2626", ha="center",
            bbox=dict(boxstyle="round,pad=0.18", fc="#FEF2F2", ec="#DC2626", lw=0.8))
    ax.set_xlim(-27, 27); ax.set_ylim(-25.5, 22.5); ax.set_aspect("equal"); ax.grid(True, alpha=0.28)
    ax.set_xlabel("X (mm)"); ax.set_ylabel("Y (mm)")
    ax.legend(loc="lower center", fontsize=6.0, ncol=3, framealpha=0.94)

    # =========================================================================
    # PANEL D: ChargeDock v2.2 Dual-Charge & Docked Watch Face-Up Plan
    # =========================================================================
    ax = axes[1, 1]
    ax.set_title("D. ChargeDock v2.2（94×52.8×16mm · 55.82cm³ < 70cm³）：左槽合体正面直充 + 右槽备屏", fontsize=10.5, fontweight="bold", pad=10)
    ax.add_patch(patches.Rectangle((-46.0, -26.4), 94.0, 52.8, facecolor="#E2E8F0", edgecolor="#1E293B", lw=1.8, label="ChargeDock v2.2 外壳（55.82 cm³）"))
    ax.add_patch(patches.Rectangle((-40.0, -13.0), 80.0, 26.0, facecolor="#DCFCE7", alpha=0.55, edgecolor="#15803D", ls="--", label="ChargeDock v2 PCB（80×26 零改动）"))
    # Left Bay optical recess & M1'/M2' & J2 pogo
    ax.add_patch(patches.Circle((-26.70, 7.80), 4.00, facecolor="#CFFAFE", edgecolor="#0891B2", lw=1.5, label="ME-HC-2 镜片沉窝（Ø8.0×0.50）"))
    for idx_lm, (mx, my, lbl) in enumerate([(-17.60, -0.70, "M1' S↑"), (-25.20, -0.70, "M2' N↑")]):
        ax.add_patch(patches.Rectangle((mx - 1.5, my - 2.5), 3.0, 5.0, facecolor="#2563EB", alpha=0.80, edgecolor="#1E3A8A", label="左槽 M1'/M2'（0.45mm 蒙皮）" if idx_lm == 0 else None))
    for py in (-4.0, 0.0, 4.0):
        ax.add_patch(patches.Circle((-21.5, py), 0.9, facecolor="#F59E0B", edgecolor="#78350F"))
        ax.add_patch(patches.Circle((+21.5, py), 0.9, facecolor="#F59E0B", edgecolor="#78350F"))
    # Base face-up (-90 deg, X in [-39.7,-13.7], Y in [-13.4,+29.0])
    ax.add_patch(patches.Rectangle((-39.70, -13.40), 26.0, 42.4, facecolor="#334155", alpha=0.45, edgecolor="#0F172A", lw=1.5, label="左槽 Base 正面朝上（-90°）"))
    # Docked Screen on Left Bay (X in [-46.7,-6.7], Y in [-17.1,+32.7])
    ax.add_patch(patches.Rectangle((-46.70, -17.10), 40.0, 49.8, facecolor="#0EA5E9", alpha=0.22, edgecolor="#0284C7", lw=1.8, ls="-.", label="左槽合体 1.85\" 屏直充包络"))
    # Left Watch crown worst case facing Right Bay (+X): X in [-6.7, -4.3], Y in [14.5, 20.1]
    ax.add_patch(patches.Rectangle((-6.70, 14.50), 2.40, 5.60, facecolor="#F59E0B", edgecolor="#92400E"))
    # Right Bay Screen v2.2 (X in [+1.5, +41.5], Y in [-24.9, +24.9]) + worst case +90 crown facing left
    ax.add_patch(patches.Rectangle((1.50, -24.90), 40.0, 49.8, facecolor="#0EA5E9", alpha=0.35, edgecolor="#0369A1", lw=1.8, label="右槽独立 Screen v2.2"))
    ax.add_patch(patches.Rectangle((-0.90, -12.30), 2.40, 5.60, facecolor="#F59E0B", edgecolor="#92400E", label="最劣双表冠对向实测净空 5.91mm"))

    # Clearance arrows
    ax.annotate("", xy=(1.50, -20.5), xytext=(-6.70, -20.5), arrowprops=dict(arrowstyle="<->", color="#DC2626", lw=1.8))
    ax.text(-2.6, -24.5, "机身净空\n8.20mm", fontsize=7.5, fontweight="bold", color="#DC2626", ha="center")
    ax.annotate("", xy=(-0.90, 4.0), xytext=(-6.70, 4.0), arrowprops=dict(arrowstyle="<->", color="#047857", lw=1.6))
    ax.text(-3.8, 7.2, "最劣 3D\n5.91mm\n(≥3.0)", fontsize=7.5, fontweight="bold", color="#047857", ha="center",
            bbox=dict(boxstyle="round,pad=0.18", fc="#ECFDF5", ec="#10B981", lw=0.8))

    ax.set_xlim(-52, 52); ax.set_ylim(-31, 37); ax.set_aspect("equal"); ax.grid(True, alpha=0.28)
    ax.set_xlabel("Dock X (mm)"); ax.set_ylabel("Dock Y (mm)")
    ax.legend(loc="lower right", fontsize=6.0, ncol=2, framealpha=0.94)

    plt.tight_layout(rect=[0, 0, 1, 0.96], pad=1.8)
    out1 = PREVIEWS / "arch1_v22_cross_sections.png"
    out2 = PREVIEWS / "mechanical_cross_sections.png"
    plt.savefig(out1, dpi=180, bbox_inches="tight", pad_inches=0.25)
    plt.savefig(out2, dpi=180, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    print(f"  [OK] Saved {out1} & {out2}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Dyad Band v2.2 Arch 1 Studio Renderer")
    ap.add_argument("--only-hero", action="store_true", help="Only render arch1_v22_hero_renders.png")
    args = ap.parse_args()
    generate_hero_renders()
    if not args.only_hero:
        generate_cross_sections()
    print("\n=== ALL ARCH 1 v2.2 STUDIO RENDERS COMPLETE! ===")
