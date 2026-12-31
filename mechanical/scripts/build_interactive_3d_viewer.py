#!/usr/bin/env python3
"""
Generate a self-contained interactive Three.js WebGL 3D Explorer embedding the ACTUAL OpenCASCADE
v2.2 (Architecture 1 · ECR-002) STEP meshes:
  - Base v2.2-WHOOP (8.70 mm pure-flat top + upper shoulder rail + bottom A-4.0 + integrated baffle)
  - Screen v2.2 Plan I (2.81 mm ultra-shallow lip + 4x D2.0x3.0 plungers + 2x Hall trigger magnets)
  - EVT_screen_flat_back_cover (ME-HC-1 snap-on flush flat back cover)
  - EVT_screen_desk_stand_45deg (ME-HC-1 45-deg desktop clock & AI voice mini stand)
  - ChargeDock v2.2 (55.82 cm3 < 70 cm3, face-up Base/Docked-Watch Left Bay + Right Bay)
  - All 4 zero-change PCBs (Base_Main v3, Base_OptSub v3, Screen v2 L-PCB, ChargeDock v2 PCB)
"""

import base64
import json
import struct
import sys
import zlib
from pathlib import Path

import cadquery as cq
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_splitband_cad as cad

MECH_ROOT = Path(__file__).resolve().parent.parent
PROJ_ROOT = MECH_ROOT.parent
STEP_DIR = MECH_ROOT / "exports" / "step"
PARAMS = json.loads((MECH_ROOT / "params.json").read_text(encoding="utf-8"))
PLACEMENT_MAIN_V3 = json.loads(
    (PROJ_ROOT / "hardware" / "base-main" / "placement_v3_verified.json").read_text(encoding="utf-8")
)
PLACEMENT_OPT_V3 = json.loads(
    (PROJ_ROOT / "hardware" / "base-optsub" / "placement_v3_verified.json").read_text(encoding="utf-8")
)

PREVIEW_OUT = MECH_ROOT / "previews" / "dyad_3d_interactive.html"


def box_at(cx, cy, z0, lx, ly, lz, fillet_r=0.0):
    wp = cq.Workplane("XY").workplane(offset=z0).center(cx, cy).rect(lx, ly).extrude(lz)
    if fillet_r > 0:
        wp = wp.edges("|Z").fillet(min(fillet_r, min(lx, ly) * 0.45))
    return wp


def cyl_at(cx, cy, z0, dia, h):
    return cq.Workplane("XY").workplane(offset=z0).center(cx, cy).circle(dia / 2.0).extrude(h)


def encode_shape_deflate(shape_val, tol=0.12, ang=0.38):
    verts, tris = shape_val.tessellate(tol, ang)
    v_arr = np.round(np.array([(v.x, v.y, v.z) for v in verts]) * 100.0).astype("<i2")
    t_arr = np.array(tris, dtype="<u2")
    raw = struct.pack("<II", len(v_arr), len(t_arr)) + v_arr.tobytes() + t_arr.tobytes()
    return base64.b64encode(zlib.compress(raw, 9)).decode("ascii")


def build_base_main_board_bare():
    p = PARAMS["base"]["main_pcb"]
    x0, x1 = p["x_min"], p["x_max"]
    y0, y1 = p["y_min"], p["y_max"]
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    th, z0 = p["thick_z"], p["z_min"]
    board = box_at(cx, cy, z0, p["len_x"], p["wid_y"], th, fillet_r=0.6)
    for sx, sy in PARAMS["base"]["screws_m14"]["centers_xy"]:
        board = board.cut(cyl_at(sx, sy, z0 - 0.5, PARAMS["base"]["screws_m14"]["pcb_keepout_dia"], th + 1.0))
    return board.val()


def build_optsub_board_bare():
    o = PARAMS["base"]["optical_subboard"]
    ocx, ocy = o["center_xy"]
    board = box_at(ocx, ocy, o["z_min"], o["len_x"], o["wid_y"], o["thick_z"], fillet_r=0.45)
    slot = box_at(ocx, o["thermal_slot_y"], o["z_min"] - 0.5, o["thermal_slot_l"], o["thermal_slot_w"], o["thick_z"] + 1.0, fillet_r=0.35)
    return board.cut(slot).val()


def collect_base_main_components():
    p = PARAMS["base"]["main_pcb"]
    x0, x1 = p["x_min"], p["x_max"]
    y0, y1 = p["y_min"], p["y_max"]
    comp_specs = {
        "U2": (2.9, 1.6, 1.05, "ic"), "U3": (2.9, 1.6, 1.05, "ic"),
        "U4": (3.0, 2.5, 0.85, "ic"), "U5": (2.5, 2.0, 0.95, "metal"),
        "U6": (4.9, 3.9, 1.50, "ic"), "U7": (2.9, 1.4, 1.00, "ic"),
        "J3": (5.5, 3.6, 1.00, "fpc"), "Y1": (3.2, 1.5, 0.80, "xtal"),
        "D1": (3.5, 1.8, 1.00, "ic"), "D2": (1.7, 1.25, 0.80, "ic"),
        "Q1": (2.9, 1.4, 1.00, "ic"), "LED1": (1.6, 0.8, 0.80, "led"),
        "J2": (2.6, 1.6, 0.16, "gold"), "J1": (4.2, 1.6, 0.08, "gold"),
        "J4": (2.6, 1.4, 0.08, "gold"), "J5": (6.6, 1.5, 0.08, "gold"),
        "J6": (2.6, 1.5, 0.08, "gold"),
    }
    out = []
    for ref, (layer, x_mil, y_mil, rot) in PLACEMENT_MAIN_V3.items():
        if ref == "U1":
            continue
        xm = x0 + x_mil * 0.0254
        ym = y0 + y_mil * 0.0254
        if ref in comp_specs:
            clx, cly, clz, kind = comp_specs[ref]
        elif ref.startswith("C"):
            clx, cly, clz, kind = (1.05, 0.55, 0.48, "cap")
        elif ref.startswith("R"):
            clx, cly, clz, kind = (1.05, 0.55, 0.42, "res")
        else:
            continue
        if rot % 180 == 90:
            clx, cly = cly, clx
        xm = max(x0 + clx / 2.0 + 0.12, min(x1 - clx / 2.0 - 0.12, xm))
        ym = max(y0 + cly / 2.0 + 0.12, min(y1 - cly / 2.0 - 0.12, ym))
        out.append([ref, int(layer), round(xm, 2), round(ym, 2), round(clx, 2), round(cly, 2), round(clz, 2), kind])
    return out


def collect_optsub_components():
    o = PARAMS["base"]["optical_subboard"]
    x0, y0 = o["x_min"], o["y_min"]
    out = []
    for ref, (layer, x_mil, y_mil, rot) in PLACEMENT_OPT_V3.items():
        xm = x0 + x_mil * 0.0254
        ym = y0 + y_mil * 0.0254
        if ref == "U1":
            clx, cly, clz, kind = (*o["em7028_size"], "ic")
        elif ref == "U2":
            clx, cly, clz, kind = (*o["tmp117_size"], "ic")
        elif ref == "J1":
            clx, cly, clz, kind = (o["fpc_size_xy"][0], o["fpc_size_xy"][1], 1.00, "fpc")
        elif ref.startswith(("C", "R")):
            clx, cly, clz, kind = (1.05, 0.55, 0.45, "cap" if ref.startswith("C") else "res")
            if rot % 180 == 90:
                clx, cly = cly, clx
        else:
            continue
        out.append([ref, int(layer), round(xm, 2), round(ym, 2), round(clx, 2), round(cly, 2), round(clz, 2), kind])
    return out


def main():
    print("Encoding real OpenCASCADE v2.2 (Arch 1) STEP meshes...")
    p_base, p_scr, p_acc, p_dock = PARAMS["base"], PARAMS["screen"], PARAMS["accessories"], PARAMS["dock"]
    meshes = {
        "base_bot": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_base_bottom_shell.step")).val(), 0.13, 0.40),
        "base_top": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_base_top_shell.step")).val(), 0.13, 0.40),
        "scr_back": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_back_shell.step")).val(), 0.13, 0.40),
        "scr_bezel": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_front_bezel.step")).val(), 0.13, 0.40),
        "scr_crown": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_crown_cap.step")).val(), 0.08, 0.32),
        "scr_btn": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_side_button.step")).val(), 0.08, 0.32),
        "scr_pcb": encode_shape_deflate(cad.build_screen_v2_pcb_solid(p_base, p_scr).val(), 0.09, 0.32),
        "flat_cover": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_flat_back_cover.step")).val(), 0.10, 0.35),
        "desk_stand": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_desk_stand_45deg.step")).val(), 0.12, 0.38),
        "dock": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_charging_dock_dual_v22.step")).val(), 0.15, 0.42),
        "dock_cover": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_charging_dock_bottom_cover.step")).val(), 0.14, 0.40),
        "dock_retainer": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_charging_dock_magnet_retainer.step")).val(), 0.12, 0.36),
        "pcb_main": encode_shape_deflate(build_base_main_board_bare(), 0.09, 0.32),
        "pcb_opt": encode_shape_deflate(build_optsub_board_bare(), 0.09, 0.32),
    }
    main_comps = collect_base_main_components()
    opt_comps = collect_optsub_components()
    total_mesh_kb = sum(len(v) for v in meshes.values()) / 1024.0
    print(f"Total compressed real v2.2 CAD mesh payload: {total_mesh_kb:.1f} KB")

    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 8.78
    z_seat = z_deck - p_scr["anti_rock_feet"]["protrusion_z"]  # 8.73
    bay_z = p_dock["bay_floor_z"]  # 12.90
    bx, by = p_dock["base_origin_in_dock_xy"]  # -26.70, 7.80
    ds_yc, ds_zc = p_acc["desk_stand_45deg"]["cradle_center_yz"]

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Dyad Band v2.2.1（架构 1 红队 P0 精修版 · 弹簧耳杆 + 台阶波珠零假锁 + 充电座底盖/顶柱）交互式 3D 浏览器</title>
<style>
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0; padding: 0; background: #0f131a; color: #f1f5f9;
    font-family: "Noto Sans CJK SC", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    font-size: 13px; line-height: 1.45;
  }}
  .toolbar {{
    display: flex; flex-wrap: wrap; align-items: center; gap: 8px;
    padding: 10px 14px; background: #161b24; border-bottom: 1px solid #263042;
  }}
  .seg {{ display: inline-flex; flex-wrap: wrap; gap: 4px; background: #0f131a; padding: 3px; border-radius: 8px; }}
  .btn {{
    appearance: none; border: 1px solid transparent; background: transparent; color: #cbd5e1;
    padding: 5px 10px; border-radius: 6px; font-size: 12px; font-weight: 500; cursor: pointer;
  }}
  .btn:hover {{ background: #1e293b; color: #ffffff; }}
  .btn.active {{ background: #0f766e; color: #ffffff; }}
  .btn.outline {{ border-color: #334155; background: #1e293b; }}
  .btn.outline.active {{ background: #0f766e; border-color: transparent; color: #ffffff; }}
  .slider-wrap {{ display: flex; align-items: center; gap: 8px; flex: 1; min-width: 170px; padding: 0 6px; }}
  .slider-wrap label {{ font-size: 12px; font-weight: 600; color: #94a3b8; white-space: nowrap; }}
  .slider-wrap input[type=range] {{ flex: 1; accent-color: #14b8a6; cursor: pointer; }}
  .val-pill {{ font-family: monospace; font-size: 11px; min-width: 38px; text-align: right; color: #5eead4; font-weight: 600; }}
  .stage-wrap {{ position: relative; width: 100%; height: calc(100vh - 58px); min-height: 540px; background: radial-gradient(circle at 50% 35%, #232936 0%, #10141c 100%); }}
  #c3d {{ width: 100%; height: 100%; display: block; cursor: grab; }}
  #c3d:active {{ cursor: grabbing; }}
  .hud-top {{ position: absolute; top: 12px; left: 12px; right: 12px; display: flex; justify-content: space-between; pointer-events: none; gap: 10px; }}
  .chip {{ background: rgba(15, 18, 24, 0.78); backdrop-filter: blur(8px); border: 1px solid rgba(255,255,255,0.12); color: #f1f5f9; padding: 6px 10px; border-radius: 8px; font-size: 11.5px; pointer-events: auto; }}
  .chip b {{ color: #2dd4bf; }}
  .legend {{ position: absolute; bottom: 12px; left: 12px; right: 12px; display: flex; flex-wrap: wrap; gap: 6px; justify-content: space-between; pointer-events: none; }}
  .legend-pills {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .pill {{ display: inline-flex; align-items: center; gap: 5px; background: rgba(15, 18, 24, 0.78); border: 1px solid rgba(255,255,255,0.10); color: #e2e8f0; padding: 3px 8px; border-radius: 999px; font-size: 11px; }}
  .dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; }}
  .hover-tip {{ position: absolute; pointer-events: none; display: none; background: rgba(15, 23, 42, 0.94); color: #f8fafc; border: 1px solid rgba(45, 212, 191, 0.55); padding: 6px 10px; border-radius: 8px; font-size: 11.5px; max-width: 310px; z-index: 5; }}
  .hover-tip .ht-t {{ font-weight: 700; color: #5eead4; margin-bottom: 2px; }}
  .hover-tip .ht-s {{ color: #cbd5e1; font-size: 11px; }}
  .loading {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; color: #cbd5e1; background: rgba(15,18,24,0.88); z-index: 10; }}
</style>
<script type="importmap">
{{
  "imports": {{
    "three": "https://cdn.jsdelivr.net/npm/three@0.169.0/build/three.module.js",
    "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.169.0/examples/jsm/"
  }}
}}
</script>
</head>
<body>
  <div class="toolbar">
    <div class="seg" id="modeBtns">
      <button class="btn active" data-mode="assembly">整机合体 / 拆解</button>
      <button class="btn" data-mode="whoop">无屏 WHOOP 纯平</button>
      <button class="btn" data-mode="cover">屏幕 + 磁吸平底盖</button>
      <button class="btn" data-mode="stand">45° 桌面时钟斜座</button>
      <button class="btn" data-mode="slide">2.81mm 上肩滑轨</button>
      <button class="btn" data-mode="dock">ChargeDock v2.2 双充</button>
    </div>
    <div class="slider-wrap">
      <label for="expSlider" id="sliderLbl">爆炸展开</label>
      <input id="expSlider" type="range" min="0" max="100" value="38" />
      <span class="val-pill" id="expVal">38%</span>
    </div>
    <button class="btn outline" id="xrayBtn">外壳透视</button>
    <button class="btn outline" id="spinBtn">自动旋转</button>
    <button class="btn outline" id="resetBtn">重置视角</button>
  </div>

  <div class="stage-wrap">
    <canvas id="c3d"></canvas>
    <div class="loading" id="loading">正在解压真实 OpenCASCADE v2.2.1 CAD 实体（14 个结构/配件/底盖/PCB 网格）...</div>
    <div class="hud-top">
      <div class="chip"><b>Dyad Band v2.2.1</b> · 架构 1 红队 P0 精修 · 左键旋转 / 滚轮缩放 / 悬停查件</div>
      <div class="chip" id="specChip">合体：49.8×40.0×18.30 mm · 0 假锁波珠 · 4 PCB DXF 零改动</div>
    </div>
    <div class="hover-tip" id="hoverTip"><div class="ht-t"></div><div class="ht-s"></div></div>
    <div class="legend">
      <div class="legend-pills">
        <span class="pill"><i class="dot" style="background:#374151"></i>WHOOP 8.7mm 纯平底座 / 2.81mm 浅唇</span>
        <span class="pill"><i class="dot" style="background:#059669"></i>4 块零改动 PCB</span>
        <span class="pill"><i class="dot" style="background:#eab308"></i>底充 A-4.0 / EC06 表冠 / 电池</span>
        <span class="pill"><i class="dot" style="background:#38bdf8"></i>ME-HC-1 平底盖 / 45° 桌面座</span>
        <span class="pill"><i class="dot" style="background:#ef4444"></i>4×Ø2.0×3.0 波珠（避 -Y BLE）</span>
      </div>
      <div class="pill">CPL-01-v2.2.1-Arch1-WHOOP-RedTeamFix · 1:1 mm</div>
    </div>
  </div>

<script type="module">
import * as THREE from 'three';
import {{ OrbitControls }} from 'three/addons/controls/OrbitControls.js';

const MESH_DATA = {json.dumps(meshes)};
const MAIN_COMPS = {json.dumps(main_comps)};
const OPT_COMPS = {json.dumps(opt_comps)};
const Z_DECK = {z_deck:.2f};
const Z_SEAT = {z_seat:.2f};
const BAY_Z = {bay_z:.2f};
const DOCK_BX = {bx:.2f}, DOCK_BY = {by:.2f};
const DS_YC = {ds_yc:.2f}, DS_ZC = {ds_zc:.2f};

async function decodeMesh(b64) {{
  const bin = atob(b64);
  const u8 = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
  const ds = new DecompressionStream('deflate');
  const buf = await new Response(new Response(u8).body.pipeThrough(ds)).arrayBuffer();
  const dv = new DataView(buf);
  const nv = dv.getUint32(0, true);
  const nf = dv.getUint32(4, true);
  const vRaw = new Int16Array(buf, 8, nv * 3);
  const fRaw = new Uint16Array(buf, 8 + nv * 6, nf * 3);
  const pos = new Float32Array(nv * 3);
  for (let i = 0; i < nv; i++) {{
    pos[i * 3]     =  vRaw[i * 3] / 100.0;
    pos[i * 3 + 1] =  vRaw[i * 3 + 2] / 100.0;
    pos[i * 3 + 2] = -vRaw[i * 3 + 1] / 100.0;
  }}
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setIndex(new THREE.BufferAttribute(fRaw, 1));
  geo.computeVertexNormals();
  return geo;
}}

function cadBox(cx, cy, z0, lx, ly, lz, mat, info) {{
  const m = new THREE.Mesh(new THREE.BoxGeometry(lx, lz, ly), mat);
  m.position.set(cx, z0 + lz / 2, -cy);
  if (info) m.userData.info = info;
  return m;
}}
function cadCyl(cx, cy, z0, dia, h, mat, info) {{
  const m = new THREE.Mesh(new THREE.CylinderGeometry(dia / 2, dia / 2, h, 28), mat);
  m.position.set(cx, z0 + h / 2, -cy);
  if (info) m.userData.info = info;
  return m;
}}

function makeWatchTexture(subtitle = 'DYAD BAND · v2.2 ARCH 1') {{
  const c = document.createElement('canvas');
  c.width = 450; c.height = 390;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#06090f'; ctx.fillRect(0, 0, 450, 390);
  const g = ctx.createRadialGradient(225, 195, 20, 225, 195, 220);
  g.addColorStop(0, 'rgba(20,184,166,0.25)'); g.addColorStop(1, 'rgba(6,9,15,0)');
  ctx.fillStyle = g; ctx.fillRect(0, 0, 450, 390);
  ctx.fillStyle = '#94a3b8'; ctx.font = '600 20px system-ui,sans-serif';
  ctx.fillText(subtitle, 24, 44);
  ctx.fillStyle = '#34d399'; ctx.textAlign = 'right'; ctx.fillText('250 mAh · 98%', 426, 44);
  ctx.textAlign = 'left'; ctx.fillStyle = '#f8fafc'; ctx.font = '700 112px system-ui,sans-serif';
  ctx.fillText('10:09', 24, 176);
  ctx.fillStyle = '#2dd4bf'; ctx.font = '600 26px system-ui,sans-serif';
  ctx.fillText('72 BPM · 36.4°C · VOICE AI', 24, 232);
  ctx.strokeStyle = '#2dd4bf'; ctx.lineWidth = 4.5; ctx.beginPath();
  [0,0,6,-14,52,-26,8,0,0,5,-12,48,-24,6,0,0,6,-15,50,-22,7,0].forEach((v, i) => {{
    const x = 26 + i * 19, y = 324 - v * 0.9;
    i === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
  }});
  ctx.stroke();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}}

const canvas = document.getElementById('c3d');
const renderer = new THREE.WebGLRenderer({{ canvas, antialias: true, powerPreference: 'high-performance' }});
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.22;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(35, 1, 0.5, 900);
camera.position.set(82, 66, -96);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true; controls.dampingFactor = 0.07; controls.target.set(0, 12, 0);

scene.add(new THREE.HemisphereLight(0xf0f9ff, 0x334155, 1.4));
const keyL = new THREE.DirectionalLight(0xfffbeb, 2.4); keyL.position.set(60, 90, -65); scene.add(keyL);
const rimL = new THREE.DirectionalLight(0x67e8f9, 1.5); rimL.position.set(-70, 50, 65); scene.add(rimL);
const fillL = new THREE.DirectionalLight(0xe2e8f0, 1.0); fillL.position.set(-30, -40, -50); scene.add(fillL);
const grid = new THREE.GridHelper(210, 42, 0x334155, 0x1e293b); grid.position.y = -32; scene.add(grid);

const matPA12 = new THREE.MeshStandardMaterial({{ color: 0x3b414e, roughness: 0.58, metalness: 0.14 }});
const matPA12Dark = new THREE.MeshStandardMaterial({{ color: 0x242933, roughness: 0.62, metalness: 0.12 }});
const matCover = new THREE.MeshStandardMaterial({{ color: 0x4b5c6e, roughness: 0.45, metalness: 0.24 }});
const matStand = new THREE.MeshStandardMaterial({{ color: 0x333c4a, roughness: 0.52, metalness: 0.18 }});
const matPCB = new THREE.MeshStandardMaterial({{ color: 0x0f5c3a, roughness: 0.40, metalness: 0.18 }});
const matMetal = new THREE.MeshStandardMaterial({{ color: 0xcbd5e1, roughness: 0.26, metalness: 0.88 }});
const matGold = new THREE.MeshStandardMaterial({{ color: 0xd99628, roughness: 0.24, metalness: 0.88 }});
const matIC = new THREE.MeshStandardMaterial({{ color: 0x18181b, roughness: 0.45, metalness: 0.15 }});
const matCap = new THREE.MeshStandardMaterial({{ color: 0xb47b44, roughness: 0.5, metalness: 0.2 }});
const matFPC = new THREE.MeshStandardMaterial({{ color: 0xe2e8f0, roughness: 0.5, metalness: 0.1 }});
const matBatt = new THREE.MeshStandardMaterial({{ color: 0xeab308, roughness: 0.35, metalness: 0.45 }});
const matSpk = new THREE.MeshStandardMaterial({{ color: 0x7c3aed, roughness: 0.42, metalness: 0.25 }});
const matMot = new THREE.MeshStandardMaterial({{ color: 0xc084fc, roughness: 0.32, metalness: 0.72 }});
const matHall = new THREE.MeshStandardMaterial({{ color: 0xec4899, roughness: 0.38, metalness: 0.20 }});
const matAls = new THREE.MeshStandardMaterial({{ color: 0x38bdf8, roughness: 0.18, metalness: 0.10 }});
const matMic = new THREE.MeshStandardMaterial({{ color: 0x14b8a6, roughness: 0.35, metalness: 0.40 }});
const matPlung = new THREE.MeshStandardMaterial({{ color: 0xef4444, roughness: 0.28, metalness: 0.70 }});
const matGlass = new THREE.MeshPhysicalMaterial({{ color: 0x090d14, roughness: 0.08, metalness: 0.1, clearcoat: 1.0 }});
const matAmoled = new THREE.MeshStandardMaterial({{ map: makeWatchTexture(), roughness: 0.12, metalness: 0.05, emissive: 0xffffff, emissiveMap: makeWatchTexture(), emissiveIntensity: 0.78 }});
const shellMats = [matPA12, matPA12Dark, matCover, matStand];
const kindMat = {{ ic: matIC, metal: matMetal, fpc: matFPC, xtal: matGold, led: matGold, gold: matGold, cap: matCap, res: matIC }};

const geos = {{}};
for (const [k, b64] of Object.entries(MESH_DATA)) geos[k] = await decodeMesh(b64);
document.getElementById('loading').style.display = 'none';

const wearableRoot = new THREE.Group();
const coverRoot = new THREE.Group(); coverRoot.visible = false;
const standRoot = new THREE.Group(); standRoot.visible = false;
const dockRoot = new THREE.Group(); dockRoot.visible = false;
scene.add(wearableRoot, coverRoot, standRoot, dockRoot);

const layers = [];
function makeLayer(name, explodeY, isScreen, title, desc) {{
  const g = new THREE.Group(); g.userData.info = {{ title, desc }};
  wearableRoot.add(g); layers.push({{ name, group: g, explodeY, isScreen }}); return g;
}}
function tagAll(grp, title, desc) {{
  grp.traverse(o => {{ if (o.isMesh && !o.userData.info) o.userData.info = {{ title, desc }}; }});
}}

// --- BASE v2.2-WHOOP LAYERS ---
const lBot = makeLayer('base_bot', -18, false, 'Base v2.2 亲肤底壳（一体挡墙 + 底充 A-4.0）', '一体融合 EM7028 挡墙 + A-4.0 (+3.8/+7.8/+11.8,+5.2) + M1/M2 (0.45mm 蒙皮) + M1.4 平底沉台');
lBot.add(new THREE.Mesh(geos.base_bot, matPA12));
[3.8, 7.8, 11.8].forEach(px => lBot.add(cadCyl(px, 5.2, 0.15, 1.80, 1.50, matGold, {{ title: '底充 A-4.0 镀金触点', desc: '4.00mm 精确间距，0.15mm 贴肤微沉台' }})));
[[8.5, 9.1], [8.5, 1.5]].forEach(([mx,my]) => lBot.add(cadBox(mx, my, 0.45, 5.0, 3.0, 1.0, matMetal, {{ title: '底充 M1/M2 对消双磁', desc: 'M1(+8.5,+9.1) N↓ / M2(+8.5,+1.5) S↓，0.45mm 蒙皮 4.01 N' }})));
tagAll(lBot, 'Base v2.2 亲肤底壳', '一体融合 EM7028 遮光挡墙 + A-4.0 底充');

const lOpt = makeLayer('optsub', -9, false, '【零改动 PCB】Base_OptSub v3 + 0827 新位', '10.2×14.0mm 沉金子板 + 0827 马达 (+9.75,-4.80)');
lOpt.add(new THREE.Mesh(geos.pcb_opt, matPCB));
lOpt.add(cadCyl(9.75, -4.80, 0.85, 8.0, 2.70, matMot, {{ title: '0827 马达新位 (+9.75,-4.80)', desc: 'Ø8.20mm 圆槽兼顾 0827/0820，彻底避让 M2 与 BLE' }}));
OPT_COMPS.forEach(([ref, layer, xm, ym, clx, cly, clz, kind]) => {{
  lOpt.add(cadBox(xm, ym, layer === 1 ? 2.81 : 2.01 - clz, clx, cly, clz, kindMat[kind] || matIC));
}});
tagAll(lOpt, 'Base_OptSub v3 + 0827 马达', 'PCB 100% 零改动');

const lBaseInt = makeLayer('base_int', 2, false, '【零改动 PCB】Base_Main v3 + 501420', '25.0×21.0mm 主板 + E73 + 501420 电池');
lBaseInt.add(new THREE.Mesh(geos.pcb_main, matPCB));
lBaseInt.add(cadBox(10.8, 0, 4.85, 18.0, 13.0, 2.92, matMetal));
lBaseInt.add(cadBox(-12.65, 0, 0.95, 14.0, 22.5, 5.0, matBatt));
MAIN_COMPS.forEach(([ref, layer, xm, ym, clx, cly, clz, kind]) => {{
  lBaseInt.add(cadBox(xm, ym, layer === 1 ? 4.85 : 4.05 - clz, clx, cly, clz, kindMat[kind] || matIC));
}});
tagAll(lBaseInt, 'Base_Main v3 + 501420', 'PCB 100% 零改动');

const lTop = makeLayer('base_top', 12, false, 'Base v2.2-WHOOP 纯平顶上壳（H=8.70 mm）', '100% 封闭光滑纯平顶（E73 顶壁 0.82mm）+ 上肩 Z=6.5~7.8 隐形槽（壁 1.91mm）+ 4×棋盘顶磁');
lTop.add(new THREE.Mesh(geos.base_top, matPA12));
[[-10.5,-8.5],[-10.5,8.5],[10.5,-8.5],[10.5,8.5]].forEach(([mx,my]) => lTop.add(cadBox(mx, my, 7.10, 5.0, 3.0, 1.0, matMetal)));
tagAll(lTop, 'Base v2.2-WHOOP 纯平顶上壳', '8.70 mm 极简纯平顶 + 3 坑上肩槽');

// --- SCREEN v2.2 PLAN I LAYERS ---
const lSBack = makeLayer('scr_back', 26, true, 'Screen v2.2 极浅肩轨背壳（H_drop=2.81 mm）', '-61% 去拱桥 + 4×Ø2.0×3.0 波珠 (X=0/+5.5 避 -Y BLE) + 2×霍尔触发磁');
lSBack.add(new THREE.Mesh(geos.scr_back, matPA12));
lSBack.add(new THREE.Mesh(geos.scr_crown, matGold));
lSBack.add(new THREE.Mesh(geos.scr_btn, matMetal));
[[-10.5,-8.5],[-10.5,8.5],[10.5,-8.5],[10.5,8.5]].forEach(([mx,my]) => lSBack.add(cadBox(mx, my, Z_DECK + 0.40, 5.0, 3.0, 1.5, matMetal)));
[[0, -8.5], [0, 8.5]].forEach(([mx,my]) => lSBack.add(cadBox(mx, my, Z_DECK + 0.40, 3.0, 2.0, 1.0, matHall, {{ title: '2× 3×2×1.0 mm 霍尔触发磁', desc: '(0,±8.50) 同极 N↓，+0.30 mm MJF 放宽磁槽' }})));
[[1, [0.0, 7.2]], [-1, [2.0, 5.6]]].forEach(([s, pxs]) => pxs.forEach(px => {{
  const c = new THREE.Mesh(new THREE.CylinderGeometry(1.0, 1.0, 3.0, 20), matPlung);
  c.rotation.x = Math.PI / 2;
  c.position.set(px, 8.15, -s * 14.66);
  c.userData.info = {{ title: '4× Ø2.0×3.0 台阶盲孔波珠（Z=8.15 mm）', desc: 'Golomb 不等距 P+=[0,+7.2] / P-=[+2.0,+5.6]：压平面防磨棱，+0.075 mm 预紧 0 旷量，0 错位假锁' }};
  lSBack.add(c);
}}));
tagAll(lSBack, 'Screen v2.2 极浅背壳', '2.81 mm 浅台阶 + 4×波珠 + 2×霍尔磁');

const lSPA = makeLayer('scr_pa', 38, true, '502030 电池 + 1506 喇叭 + 0827 马达', '250 mAh + 3.5mm 深音腔 + 马达');
lSPA.add(cadBox(6.40, -1.65, Z_DECK + 2.05, 21.0, 32.5, 5.20, matBatt));
lSPA.add(cadBox(20.60, 0.0, Z_DECK + 2.05, 6.0, 15.0, 2.50, matSpk));
lSPA.add(cadCyl(-18.60, 14.00, Z_DECK + 2.05, 8.0, 2.70, matMot));
tagAll(lSPA, '502030 / 1506 / 0827', '100% 沿用 Screen v2 冻结内部坐标');

const lSPCB = makeLayer('scr_pcb', 50, true, '【零改动 PCB】Screen v2 L 型主板 + SF32 + 传感器', '45.3×35.8×0.80 mm DXF 字节零变动');
lSPCB.add(new THREE.Mesh(geos.scr_pcb, matPCB));
lSPCB.add(cadBox(-13.80, -4.05, Z_DECK + 2.55, 18.0, 27.9, 2.30, matMetal));
lSPCB.add(cadBox(-9.50, 15.50, Z_DECK + 2.40, 5.0, 5.0, 2.80, matGold));
lSPCB.add(cadBox(3.50, 16.60, Z_DECK + 3.05, 4.6, 2.0, 1.80, matIC));
lSPCB.add(cadBox(-10.50, 8.50, Z_DECK + 5.65, 2.9, 2.8, 1.15, matHall));
lSPCB.add(cadBox(-21.40, 0.0, Z_DECK + 5.65, 1.9, 1.9, 0.70, matAls));
lSPCB.add(cadBox(-20.80, 5.50, Z_DECK + 5.65, 3.76, 2.95, 1.10, matMic));
tagAll(lSPCB, 'Screen v2 L-PCB 总成', '100% 零改动');

const lSBez = makeLayer('scr_bezel', 62, true, '1.85" AMOLED + 前框 + ALS 导光柱', '合体总厚 18.18 mm（较旧版薄 -0.70 mm）');
lSBez.add(new THREE.Mesh(geos.scr_bezel, matPA12Dark));
lSBez.add(cadBox(0, 0, Z_DECK + 7.60, 41.5, 35.1, 1.70, [matGlass, matGlass, matAmoled, matGlass, matGlass, matGlass]));
lSBez.add(cadCyl(-22.2, 0, Z_DECK + 6.50, 1.46, 2.90, matAls));
tagAll(lSBez, '1.85" AMOLED + 前框', '合体总厚 18.18 mm');

function buildFullScreenGroup() {{
  const g = new THREE.Group();
  g.add(new THREE.Mesh(geos.scr_back, matPA12));
  g.add(new THREE.Mesh(geos.scr_bezel, matPA12Dark));
  g.add(new THREE.Mesh(geos.scr_crown, matGold));
  g.add(new THREE.Mesh(geos.scr_btn, matMetal));
  g.add(cadBox(0, 0, Z_DECK + 7.60, 41.5, 35.1, 1.70, [matGlass, matGlass, matAmoled, matGlass, matGlass, matGlass]));
  return g;
}}

// --- MODE 3: SCREEN + FLAT BACK COVER (ME-HC-1) ---
const coverScrGrp = buildFullScreenGroup();
coverRoot.add(coverScrGrp);
const flatCoverGrp = new THREE.Group();
flatCoverGrp.add(new THREE.Mesh(geos.flat_cover, matCover));
[[-10.5,-8.5],[10.5,8.5]].forEach(([mx,my]) => flatCoverGrp.add(cadBox(mx, my, 1.20, 5.0, 3.0, 1.5, matMetal, {{ title: 'ME-HC-1 仅双对角磁', desc: '仅 (-10.5,-8.5) & (+10.5,+8.5) 放磁铁，另两角纯塑胶留空防误触' }})));
flatCoverGrp.position.y = 5.97;
tagAll(flatCoverGrp, 'EVT_screen_flat_back_cover（磁吸平底盖）', '42.0×24.0×2.75 mm · 啪一声吸上全平 · ME-HC-1 零误触');
coverRoot.add(flatCoverGrp);

// --- MODE 4: 45-DEG DESK CLOCK STAND (ME-HC-1) ---
const standBaseGrp = new THREE.Group();
standBaseGrp.add(new THREE.Mesh(geos.desk_stand, matStand));
tagAll(standBaseGrp, 'EVT_screen_desk_stand_45deg（45° 桌面时钟斜座）', '42.0×46.0×36.5 mm · 壁厚 ≥2.5mm · ME-HC-1 仅双对角磁');
standRoot.add(standBaseGrp);
const standScrPivot = new THREE.Group();
const standScrInner = buildFullScreenGroup();
standScrInner.position.set(0, -Z_DECK, 0);
standScrPivot.add(standScrInner);
// Match CAD transform: rotZ(-90) then rotX(+45) -> in Three.js (X, Y=Z_cad, Z=-Y_cad): rotY(-90) then rotX(-45)!
const qZ = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), -Math.PI / 2);
const qX = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(1, 0, 0), -Math.PI / 4);
standScrPivot.quaternion.multiplyQuaternions(qX, qZ);
standScrPivot.position.set(0, DS_ZC, -DS_YC);
tagAll(standScrPivot, 'Screen v2.2 桌面时钟 / AI 语音态', '右侧表冠/侧键 & 底部 1506 喇叭 100% 无遮挡');
standRoot.add(standScrPivot);

// --- MODE 6: CHARGEDOCK v2.2.1 (FACE-UP DOCKED WATCH LEFT + SPARE SCREEN RIGHT + BOTTOM COVER + MAGNET RETAINER) ---
const dockShellGrp = new THREE.Group();
dockShellGrp.add(new THREE.Mesh(geos.dock, matPA12));
tagAll(dockShellGrp, 'ChargeDock v2.2.1（56.65 cm³ < 70 cm³）', '94×52.8×16 mm · PCB Z=0.40..2.00 半行程直充 · 删 front_stop 零顶表带');
dockRoot.add(dockShellGrp);

const dockMagGrp = new THREE.Group();
[[-17.6,-0.7],[-25.2,-0.7]].forEach(([mx,my]) => dockMagGrp.add(cadBox(mx, my, 9.40, 3.0, 5.0, 3.0, matMetal, {{ title: "左槽 M1'/M2' (0.45mm 蒙皮)", desc: '吸力 4.01 N，由一体 6 柱限位架顶死防掉井' }})));
[[-8.5,-10.5],[-8.5,10.5],[8.5,-10.5],[8.5,10.5]].forEach(([ox,oy]) => dockMagGrp.add(cadBox(21.5+ox, oy, 9.35, 3.0, 5.0, 3.0, matMetal)));
dockRoot.add(dockMagGrp);

const dockRetGrp = new THREE.Group();
dockRetGrp.add(new THREE.Mesh(geos.dock_retainer, matCover));
tagAll(dockRetGrp, 'EVT_charging_dock_magnet_retainer（一体 6 柱防掉顶架）', '位于 PCB 顶面 Z=2.04 mm 与 6 颗磁铁底面之间，机械顶死绝不掉落');
dockRoot.add(dockRetGrp);

const dockPcbGrp = new THREE.Group();
dockPcbGrp.add(cadBox(0, 0, 0.40, 80.0, 26.0, 1.6, matPCB, {{ title: '【零改动 PCB】ChargeDock v2 (Z=0.40..2.00)', desc: '80×26×1.6 mm DXF 字节零变，YTC1P 压缩 0.50/0.49 mm 黄金半行程' }}));
[-21.5, 21.5].forEach(bx => [-4, 0, 4].forEach(dy => dockPcbGrp.add(cadCyl(bx, dy, 2.00, 1.5, 11.5, matGold))));
dockRoot.add(dockPcbGrp);

const dockCoverGrp = new THREE.Group();
dockCoverGrp.add(new THREE.Mesh(geos.dock_cover, matPA12Dark));
tagAll(dockCoverGrp, 'EVT_charging_dock_bottom_cover（4×M2 压紧底盖）', '89×44×1.78 mm 刚性压紧 PCB 至 Z=0.40..2.00 mm，杜绝下沉断触');
dockRoot.add(dockCoverGrp);

const dockWatchLeft = new THREE.Group();
dockWatchLeft.add(new THREE.Mesh(geos.base_bot, matPA12));
dockWatchLeft.add(new THREE.Mesh(geos.base_top, matPA12));
dockWatchLeft.add(buildFullScreenGroup());
dockWatchLeft.rotation.set(0, -Math.PI / 2, 0);
dockWatchLeft.position.set(DOCK_BX, BAY_Z, -DOCK_BY);
tagAll(dockWatchLeft, '左槽：合体腕表正面朝上直充底座', '无需拆屏直充，ME-HC-2 镜片沉窝保护，LED1 外露');
dockRoot.add(dockWatchLeft);

const dockScrRight = buildFullScreenGroup();
dockScrRight.rotation.set(0, -Math.PI / 2, 0);
dockScrRight.position.set(21.5, BAY_Z - Z_SEAT, 0);
tagAll(dockScrRight, '右槽：备屏同步快充', '与左槽合体表最劣 3D 净空 5.91 mm ≥ 3.0 mm');
dockRoot.add(dockScrRight);

let mode = 'assembly', sliderVal = 38, xray = false, autoSpin = false;
const expSlider = document.getElementById('expSlider'), expVal = document.getElementById('expVal');
const sliderLbl = document.getElementById('sliderLbl'), specChip = document.getElementById('specChip');

function applyLayout() {{
  const t = sliderVal / 100.0;
  expVal.textContent = Math.round(sliderVal) + '%';
  wearableRoot.visible = (mode === 'assembly' || mode === 'whoop' || mode === 'slide');
  coverRoot.visible = (mode === 'cover');
  standRoot.visible = (mode === 'stand');
  dockRoot.visible = (mode === 'dock');

  if (mode === 'dock') {{
    dockMagGrp.position.y = -t * 10.0;
    dockRetGrp.position.y = -t * 18.0;
    dockPcbGrp.position.y = -t * 28.0;
    dockCoverGrp.position.y = -t * 38.0;
    dockWatchLeft.position.y = BAY_Z + t * 20.0;
    dockScrRight.position.y = BAY_Z - Z_SEAT + t * 20.0;
    return;
  }}
  if (mode === 'cover') {{
    flatCoverGrp.position.y = 5.97 - t * 18.0;
    return;
  }}
  if (mode === 'stand') {{
    standScrPivot.position.set(0, DS_ZC + t * 16.0, -DS_YC + t * 16.0);
    return;
  }}
  layers.forEach(L => {{
    if (mode === 'whoop') {{
      L.group.visible = !L.isScreen;
      L.group.position.set(0, L.explodeY * t, 0);
    }} else if (mode === 'slide') {{
      L.group.visible = true;
      L.group.position.set(L.isScreen ? -t * 58.0 : 0, 0, 0);
    }} else {{
      L.group.visible = true;
      L.group.position.set(0, L.explodeY * t, 0);
    }}
  }});
}}

function setCameraForMode(m) {{
  if (m === 'dock') {{
    camera.position.set(-48, 74, 108); controls.target.set(0, 12, 0);
    sliderLbl.textContent = '充电座拆解';
    specChip.textContent = 'ChargeDock v2.2.1：56.65 cm³ (<70) · 底盖压紧 PCB + 6 柱防掉顶架 + 0.50/0.49mm 半行程';
  }} else if (m === 'whoop') {{
    camera.position.set(52, 42, -58); controls.target.set(0, 4, 0);
    sliderLbl.textContent = '底座展开';
    specChip.textContent = 'Base v2.2.1-WHOOP：8.70 mm 纯平顶 · 弹簧耳杆盲孔 · R2.0 亲肤下棱 · P1 走线槽';
  }} else if (m === 'cover') {{
    camera.position.set(46, -48, -62); controls.target.set(0, 9, 0);
    sliderLbl.textContent = '平底盖吸附';
    specChip.textContent = '磁吸平底盖：42×24×2.72 mm · 避让 0.16mm 防晃支脚 · ME-HC-1 仅双对角磁';
  }} else if (m === 'stand') {{
    camera.position.set(58, 48, 86); controls.target.set(0, 22, 0);
    sliderLbl.textContent = '斜座取放';
    specChip.textContent = '45° 桌面时钟斜座：42×46×36.5 mm · 表冠/喇叭 100% 无遮 · ME-HC-1';
  }} else if (m === 'slide') {{
    camera.position.set(58, 36, -74); controls.target.set(-14, 9, 0);
    sliderLbl.textContent = '滑轨抽出';
    specChip.textContent = '2.93mm 浅唇 + 4×台阶盲孔波珠 (Z=8.15 压平面, +0.075mm 预紧, 0 假锁)';
  }} else {{
    camera.position.set(82, 66, -96); controls.target.set(0, 12, 0);
    sliderLbl.textContent = '爆炸展开';
    specChip.textContent = '合体：49.8×40.0×18.30 mm · 0 假锁波珠 · 4 PCB DXF 零改动';
  }}
  controls.update();
}}

document.querySelectorAll('#modeBtns .btn').forEach(btn => btn.addEventListener('click', () => {{
  document.querySelectorAll('#modeBtns .btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active'); mode = btn.dataset.mode;
  sliderVal = mode === 'slide' ? 58 : (mode === 'dock' || mode === 'stand' ? 0 : (mode === 'cover' ? 35 : (mode === 'whoop' ? 0 : 38)));
  expSlider.value = sliderVal; setCameraForMode(mode); applyLayout();
}}));
expSlider.addEventListener('input', () => {{ sliderVal = parseFloat(expSlider.value); applyLayout(); }});
document.getElementById('xrayBtn').addEventListener('click', e => {{
  xray = !xray; e.target.classList.toggle('active', xray);
  shellMats.forEach(m => {{ m.transparent = xray; m.opacity = xray ? 0.28 : 1.0; m.depthWrite = !xray; m.needsUpdate = true; }});
}});
document.getElementById('spinBtn').addEventListener('click', e => {{
  autoSpin = !autoSpin; e.target.classList.toggle('active', autoSpin);
  controls.autoRotate = autoSpin; controls.autoRotateSpeed = 1.6;
}});
document.getElementById('resetBtn').addEventListener('click', () => setCameraForMode(mode));

const raycaster = new THREE.Raycaster(), pointer = new THREE.Vector2(), tip = document.getElementById('hoverTip');
canvas.addEventListener('pointermove', ev => {{
  const r = canvas.parentElement.getBoundingClientRect();
  pointer.x = ((ev.clientX - r.left) / r.width) * 2 - 1;
  pointer.y = -((ev.clientY - r.top) / r.height) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const activeRoot = mode === 'dock' ? dockRoot : (mode === 'cover' ? coverRoot : (mode === 'stand' ? standRoot : wearableRoot));
  const hits = raycaster.intersectObjects(activeRoot.children, true).filter(h => h.object.visible);
  if (hits.length && hits[0].object.userData.info) {{
    const inf = hits[0].object.userData.info;
    tip.querySelector('.ht-t').textContent = inf.title;
    tip.querySelector('.ht-s').textContent = inf.desc;
    tip.style.display = 'block';
    tip.style.left = Math.min(r.width - 315, Math.max(12, ev.clientX - r.left + 14)) + 'px';
    tip.style.top = Math.min(r.height - 70, Math.max(52, ev.clientY - r.top - 12)) + 'px';
  }} else tip.style.display = 'none';
}});
canvas.addEventListener('pointerleave', () => tip.style.display = 'none');
function resize() {{
  const r = canvas.parentElement.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false); camera.aspect = r.width / r.height; camera.updateProjectionMatrix();
}}
new ResizeObserver(resize).observe(canvas.parentElement); resize(); applyLayout();
(function tick() {{ requestAnimationFrame(tick); controls.update(); renderer.render(scene, camera); }})();
</script>
</body>
</html>
"""
    PREVIEW_OUT.write_text(html, encoding="utf-8")
    sz_kb = PREVIEW_OUT.stat().st_size / 1024.0
    print(f"Wrote interactive 3D explorer: {PREVIEW_OUT} ({sz_kb:.1f} KB)")


if __name__ == "__main__":
    main()
