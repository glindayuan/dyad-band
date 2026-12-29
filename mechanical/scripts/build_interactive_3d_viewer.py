#!/usr/bin/env python3
"""
Generate a self-contained interactive Three.js WebGL 3D Exploded-View & Slide-Dock Explorer
embedding the ACTUAL OpenCASCADE v2.0 STEP meshes (CPL-01 v2.0-Frozen · 9.40mm Base +
6.15mm Plan-C Screen + 52.8mm Dual Charging Dock) and exact v3 PCB layouts from
base-main/placement_v3_verified.json & base-optsub/placement_v3_verified.json.
"""

import base64
import json
import struct
import zlib
from pathlib import Path

import cadquery as cq
import numpy as np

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

SCRATCH_OUT = Path("/home/linda/.config/orca/chat-scratch/299a7be780ce347d0a3caf21a8fd26f9/dyad-3d-explorer-v3.html")
PREVIEW_OUT = MECH_ROOT / "previews" / "dyad_3d_interactive.html"


def box_at(cx, cy, z0, lx, ly, lz, fillet_r=0.0):
    wp = cq.Workplane("XY").workplane(offset=z0).center(cx, cy).rect(lx, ly).extrude(lz)
    if fillet_r > 0:
        wp = wp.edges("|Z").fillet(min(fillet_r, min(lx, ly) * 0.45))
    return wp


def cyl_at(cx, cy, z0, dia, h):
    return cq.Workplane("XY").workplane(offset=z0).center(cx, cy).circle(dia / 2.0).extrude(h)


def encode_shape_deflate(shape_val, tol=0.11, ang=0.36):
    verts, tris = shape_val.tessellate(tol, ang)
    v_arr = np.round(np.array([(v.x, v.y, v.z) for v in verts]) * 100.0).astype("<i2")
    t_arr = np.array(tris, dtype="<u2")
    raw = struct.pack("<II", len(v_arr), len(t_arr)) + v_arr.tobytes() + t_arr.tobytes()
    return base64.b64encode(zlib.compress(raw, 9)).decode("ascii")


def build_base_main_board_bare():
    """Exact 25.0x21.0x0.80mm Base_Main v3 bare board (uncut left corners + 4 edge M1.4 notches)."""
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
    """Exact rotated-90deg 10.2x14.0x0.80mm Base_OptSub v3 bare board with horizontal Y=-3.0 thermal slot."""
    o = PARAMS["base"]["optical_subboard"]
    ocx, ocy = o["center_xy"]
    board = box_at(ocx, ocy, o["z_min"], o["len_x"], o["wid_y"], o["thick_z"], fillet_r=0.45)
    slot = box_at(ocx, o["thermal_slot_y"], o["z_min"] - 0.5, o["thermal_slot_l"], o["thermal_slot_w"], o["thick_z"] + 1.0, fillet_r=0.35)
    return board.cut(slot).val()


def collect_base_main_components():
    """Return compact JSON list of real v3 Base_Main components [ref, layer, x, y, lx, ly, lz, kind]."""
    p = PARAMS["base"]["main_pcb"]
    x0, x1 = p["x_min"], p["x_max"]
    y0, y1 = p["y_min"], p["y_max"]
    comp_specs = {
        "U2": (2.9, 1.6, 1.05, "ic"),      # TP4057-42
        "U3": (2.9, 1.6, 1.05, "ic"),      # RT9080-33GJ5
        "U4": (3.0, 2.5, 0.85, "ic"),      # BMI270
        "U5": (2.5, 2.0, 0.95, "metal"),   # SPA06-003
        "U6": (4.9, 3.9, 1.50, "ic"),      # P25Q64SH SOP-8
        "U7": (2.9, 1.4, 1.00, "ic"),      # DRV5032FA Hall
        "J3": (5.5, 3.6, 1.00, "fpc"),     # FH34SRJ-8S 8P FPC
        "Y1": (3.2, 1.5, 0.80, "xtal"),    # 32.768kHz XTAL
        "D1": (3.5, 1.8, 1.00, "ic"),      # SMF5.0A TVS
        "D2": (1.7, 1.25, 0.80, "ic"),     # 1N5819WS
        "Q1": (2.9, 1.4, 1.00, "ic"),      # AO3400A NMOS
        "LED1": (1.6, 0.8, 0.80, "led"),   # KT-0603W +Y status LED
        "J2": (2.6, 1.6, 0.16, "gold"),    # 2P Battery pads
        "J1": (4.2, 1.6, 0.08, "gold"),    # L2 3P Charge pads
        "J4": (2.6, 1.4, 0.08, "gold"),    # L2 2P Motor pads
        "J5": (6.6, 1.5, 0.08, "gold"),    # L2 6P SWD test pads
        "J6": (2.6, 1.5, 0.08, "gold"),    # L2 2P USB test pads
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
    """Return compact JSON list of real v3 Base_OptSub components [ref, layer, x, y, lx, ly, lz, kind]."""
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
        elif ref.startswith("C"):
            clx, cly, clz, kind = (1.05, 0.55, 0.46, "cap")
            if rot % 180 == 90:
                clx, cly = cly, clx
        elif ref.startswith("R"):
            clx, cly, clz, kind = (1.05, 0.55, 0.42, "res")
            if rot % 180 == 90:
                clx, cly = cly, clx
        else:
            continue
        out.append([ref, int(layer), round(xm, 2), round(ym, 2), round(clx, 2), round(cly, 2), round(clz, 2), kind])
    return out


def main():
    print("Encoding real OpenCASCADE v2.0 STEP shells + v3 PCB solids...")
    meshes = {
        "base_bot": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_base_bottom_shell.step")).val(), 0.11, 0.36),
        "base_top": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_base_top_shell.step")).val(), 0.11, 0.36),
        "baffle": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_optical_baffle_em7028.step")).val(), 0.08, 0.35),
        "scr_back": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_back_shell_gap020.step")).val(), 0.11, 0.36),
        "scr_bezel": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_front_bezel.step")).val(), 0.11, 0.36),
        "dock": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_charging_dock_dual.step")).val(), 0.13, 0.40),
        "pcb_main": encode_shape_deflate(build_base_main_board_bare(), 0.08, 0.30),
        "pcb_opt": encode_shape_deflate(build_optsub_board_bare(), 0.08, 0.30),
    }
    main_comps = collect_base_main_components()
    opt_comps = collect_optsub_components()
    total_mesh_kb = sum(len(v) for v in meshes.values()) / 1024.0
    print(f"Total compressed real v2.0 CAD mesh payload: {total_mesh_kb:.1f} KB ({len(main_comps)} Main v3 + {len(opt_comps)} OptSub v3 parts)")

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Dyad v2.0 交互式 3D 轻薄三区拆解浏览器</title>
<style>
  * {{ box-sizing: border-box; }}
  html, body {{
    margin: 0; padding: 0;
    background: var(--background, #ffffff);
    color: var(--foreground, #171717);
    font-family: var(--font-sans, "Noto Sans CJK SC", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif);
    font-size: 13px;
    line-height: 1.45;
  }}
  .toolbar {{
    display: flex; flex-wrap: wrap; align-items: center; gap: 8px;
    padding: 10px 12px;
    background: var(--card, #f8fafc);
    border: 1px solid var(--border, #e2e8f0);
    border-radius: var(--radius, 10px);
    margin-bottom: 8px;
  }}
  .seg {{
    display: inline-flex; gap: 4px;
    background: var(--muted, #f1f5f9);
    padding: 3px; border-radius: calc(var(--radius, 10px) - 2px);
  }}
  .btn {{
    appearance: none; border: 1px solid transparent;
    background: transparent; color: var(--foreground, #1e293b);
    padding: 5px 10px; border-radius: 6px; font-size: 12px; font-weight: 500;
    cursor: pointer; transition: all .15s ease; white-space: nowrap;
  }}
  .btn:hover {{ background: var(--accent, #e2e8f0); color: var(--accent-foreground, #0f172a); }}
  .btn.active {{
    background: var(--primary, #0f172a); color: var(--primary-foreground, #ffffff);
  }}
  .btn.outline {{
    border-color: var(--border, #cbd5e1);
    background: var(--background, #ffffff);
  }}
  .btn.outline.active {{
    background: var(--primary, #0f172a); color: var(--primary-foreground, #ffffff); border-color: transparent;
  }}
  .slider-wrap {{
    display: flex; align-items: center; gap: 8px; flex: 1; min-width: 190px;
    padding: 0 4px;
  }}
  .slider-wrap label {{ font-size: 12px; font-weight: 600; white-space: nowrap; color: var(--muted-foreground, #64748b); }}
  .slider-wrap input[type=range] {{
    flex: 1; accent-color: var(--primary, #0f766e); cursor: pointer;
  }}
  .val-pill {{
    font-family: var(--font-mono, monospace); font-size: 11px;
    min-width: 38px; text-align: right; color: var(--foreground, #0f172a); font-weight: 600;
  }}
  .stage-wrap {{
    position: relative; width: 100%; height: 520px;
    border-radius: var(--radius, 10px);
    overflow: hidden;
    border: 1px solid var(--border, #e2e8f0);
    background: radial-gradient(circle at 50% 35%, #232730 0%, #13161c 100%);
  }}
  #c3d {{ width: 100%; height: 100%; display: block; cursor: grab; }}
  #c3d:active {{ cursor: grabbing; }}
  .hud-top {{
    position: absolute; top: 12px; left: 12px; right: 12px;
    display: flex; justify-content: space-between; align-items: flex-start;
    pointer-events: none; gap: 10px;
  }}
  .chip {{
    background: rgba(15, 18, 24, 0.72); backdrop-filter: blur(8px);
    border: 1px solid rgba(255,255,255,0.12);
    color: #f1f5f9; padding: 6px 10px; border-radius: 8px;
    font-size: 11.5px; pointer-events: auto;
  }}
  .chip b {{ color: #2dd4bf; }}
  .legend {{
    position: absolute; bottom: 12px; left: 12px; right: 12px;
    display: flex; flex-wrap: wrap; gap: 6px; justify-content: space-between; align-items: center;
    pointer-events: none;
  }}
  .legend-pills {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .pill {{
    display: inline-flex; align-items: center; gap: 5px;
    background: rgba(15, 18, 24, 0.74); backdrop-filter: blur(6px);
    border: 1px solid rgba(255,255,255,0.10);
    color: #e2e8f0; padding: 3px 8px; border-radius: 999px; font-size: 11px;
  }}
  .dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; }}
  .hover-tip {{
    position: absolute; pointer-events: none; display: none;
    background: rgba(15, 23, 42, 0.92); color: #f8fafc;
    border: 1px solid rgba(45, 212, 191, 0.55);
    padding: 6px 10px; border-radius: 8px; font-size: 11.5px;
    max-width: 280px; box-shadow: 0 8px 24px rgba(0,0,0,0.4); z-index: 5;
  }}
  .hover-tip .ht-t {{ font-weight: 700; color: #5eead4; margin-bottom: 2px; }}
  .hover-tip .ht-s {{ color: #cbd5e1; font-size: 11px; }}
  .loading {{
    position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
    color: #cbd5e1; font-size: 13px; background: rgba(15,18,24,0.85); z-index: 10;
  }}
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
      <button class="btn" data-mode="slide">燕尾滑轨对接演示</button>
      <button class="btn" data-mode="base">仅看腕带并排三区</button>
      <button class="btn" data-mode="dock">52.8mm 双位充电座</button>
    </div>
    <div class="slider-wrap">
      <label for="expSlider" id="sliderLbl">爆炸展开</label>
      <input id="expSlider" type="range" min="0" max="100" value="48" />
      <span class="val-pill" id="expVal">48%</span>
    </div>
    <button class="btn outline" id="xrayBtn">外壳透视</button>
    <button class="btn outline" id="spinBtn">自动旋转</button>
    <button class="btn outline" id="resetBtn">重置视角</button>
  </div>

  <div class="stage-wrap">
    <canvas id="c3d"></canvas>
    <div class="loading" id="loading">正在解压真实 OpenCASCADE v2.0 CAD 模型（8 个实板与结构件）...</div>
    <div class="hud-top">
      <div class="chip"><b>Dyad v2.0</b> · 真实 STEP + 9.4mm 并排三区 + EVT-1 v3 实板（左键旋转 · 滚轮缩放 · 悬停查零件）</div>
      <div class="chip" id="specChip">合体：49.8 × 29.6 × 15.70 mm · 全遮表耳 · 103/103 零干涉</div>
    </div>
    <div class="hover-tip" id="hoverTip"><div class="ht-t"></div><div class="ht-s"></div></div>
    <div class="legend">
      <div class="legend-pills">
        <span class="pill"><i class="dot" style="background:#374151"></i>PA12 尼龙外壳</span>
        <span class="pill"><i class="dot" style="background:#059669"></i>v3 0-DRC PCB</span>
        <span class="pill"><i class="dot" style="background:#cbd5e1"></i>E73 / 501420+PCM / 0827 / N52</span>
        <span class="pill"><i class="dot" style="background:#eab308"></i>镀金触点 / 弹簧针</span>
        <span class="pill"><i class="dot" style="background:#14b8a6"></i>1.47" AMOLED</span>
      </div>
      <div class="pill">CPL-01 v2.0-Frozen · 1:1 mm</div>
    </div>
  </div>

<script type="module">
import * as THREE from 'three';
import {{ OrbitControls }} from 'three/addons/controls/OrbitControls.js';

const MESH_DATA = {json.dumps(meshes)};
const MAIN_COMPS = {json.dumps(main_comps)};
const OPT_COMPS = {json.dumps(opt_comps)};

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
  // Map CAD (X, Y, Z-up) -> Three.js (X, Z->Y-up, -Y->Z)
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
  const g = new THREE.BoxGeometry(lx, lz, ly);
  const m = new THREE.Mesh(g, mat);
  m.position.set(cx, z0 + lz / 2, -cy);
  if (info) m.userData.info = info;
  return m;
}}
function cadCyl(cx, cy, z0, dia, h, mat, info) {{
  const g = new THREE.CylinderGeometry(dia / 2, dia / 2, h, 28);
  const m = new THREE.Mesh(g, mat);
  m.position.set(cx, z0 + h / 2, -cy);
  if (info) m.userData.info = info;
  return m;
}}

function makeAmoledTexture() {{
  const c = document.createElement('canvas');
  c.width = 512; c.height = 280;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#070a0f';
  ctx.fillRect(0, 0, 512, 280);
  const grd = ctx.createRadialGradient(130, 140, 10, 160, 140, 260);
  grd.addColorStop(0, 'rgba(20,184,166,0.22)');
  grd.addColorStop(1, 'rgba(7,10,15,0)');
  ctx.fillStyle = grd; ctx.fillRect(0, 0, 512, 280);
  ctx.fillStyle = '#94a3b8'; ctx.font = '600 22px system-ui,sans-serif';
  ctx.fillText('DYAD v2.0 · BLE 5.3', 28, 42);
  ctx.fillStyle = '#34d399'; ctx.textAlign = 'right';
  ctx.fillText('96%  14:28', 484, 42);
  ctx.textAlign = 'left';
  ctx.fillStyle = '#f8fafc'; ctx.font = '700 108px system-ui,sans-serif';
  ctx.fillText('72', 26, 178);
  ctx.fillStyle = '#2dd4bf'; ctx.font = '600 26px system-ui,sans-serif';
  ctx.fillText('BPM', 162, 134);
  ctx.fillStyle = '#94a3b8'; ctx.font = '500 24px system-ui,sans-serif';
  ctx.fillText('36.4°C  ·  101.2 kPa', 162, 172);
  ctx.strokeStyle = '#2dd4bf'; ctx.lineWidth = 4.5; ctx.beginPath();
  const pts = [0,0,0,6,-14,48,-24,8,0,0,0,5,-12,44,-22,6,0,0,0,6,-15,46,-20,7,0,0];
  pts.forEach((v, i) => {{
    const x = 28 + i * 18.2, y = 236 - v * 0.9;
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
renderer.toneMappingExposure = 1.18;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(36, 1, 0.5, 800);
camera.position.set(-78, 60, 102);

const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.07;
controls.target.set(0, 16, 0);

scene.add(new THREE.HemisphereLight(0xf0f9ff, 0x334155, 1.35));
const keyL = new THREE.DirectionalLight(0xfffbeb, 2.5);
keyL.position.set(-55, 85, 65); scene.add(keyL);
const rimL = new THREE.DirectionalLight(0x67e8f9, 1.45);
rimL.position.set(65, 45, -60); scene.add(rimL);
const fillL = new THREE.DirectionalLight(0xe2e8f0, 1.05);
fillL.position.set(30, -35, 50); scene.add(fillL);

const grid = new THREE.GridHelper(190, 38, 0x334155, 0x1e293b);
grid.position.y = -32;
scene.add(grid);

const matPA12 = new THREE.MeshStandardMaterial({{ color: 0x3b414e, roughness: 0.62, metalness: 0.10 }});
const matPA12Dark = new THREE.MeshStandardMaterial({{ color: 0x2c313c, roughness: 0.68, metalness: 0.08 }});
const matPCB = new THREE.MeshStandardMaterial({{ color: 0x104e3b, roughness: 0.42, metalness: 0.18 }});
const matPCBOpt = new THREE.MeshStandardMaterial({{ color: 0x0f5c43, roughness: 0.38, metalness: 0.22 }});
const matPCBScreen = new THREE.MeshStandardMaterial({{ color: 0x1e3a5f, roughness: 0.45, metalness: 0.18 }});
const matMetal = new THREE.MeshStandardMaterial({{ color: 0xcbd5e1, roughness: 0.28, metalness: 0.88 }});
const matGold = new THREE.MeshStandardMaterial({{ color: 0xf5c542, roughness: 0.22, metalness: 0.92 }});
const matIC = new THREE.MeshStandardMaterial({{ color: 0x18181b, roughness: 0.45, metalness: 0.15 }});
const matCap = new THREE.MeshStandardMaterial({{ color: 0xb47b44, roughness: 0.5, metalness: 0.2 }});
const matFPC = new THREE.MeshStandardMaterial({{ color: 0xe2e8f0, roughness: 0.5, metalness: 0.1 }});
const matBatt = new THREE.MeshStandardMaterial({{ color: 0xa1a9b8, roughness: 0.32, metalness: 0.72 }});
const matGlass = new THREE.MeshPhysicalMaterial({{ color: 0x090d14, roughness: 0.08, metalness: 0.1, clearcoat: 1.0 }});
const matLens = new THREE.MeshPhysicalMaterial({{ color: 0x1e293b, roughness: 0.05, metalness: 0.1, transparent: true, opacity: 0.72 }});
const matLED = new THREE.MeshStandardMaterial({{ color: 0xfef3c7, emissive: 0xfde68a, emissiveIntensity: 1.9 }});
const matAmoled = new THREE.MeshStandardMaterial({{ map: makeAmoledTexture(), roughness: 0.12, metalness: 0.05, emissive: 0xffffff, emissiveMap: makeAmoledTexture(), emissiveIntensity: 0.75 }});

const shellMats = [matPA12, matPA12Dark];
const kindMat = {{ ic: matIC, metal: matMetal, fpc: matFPC, xtal: matGold, led: matLED, gold: matGold, cap: matCap, res: matIC }};

const geos = {{}};
for (const [k, b64] of Object.entries(MESH_DATA)) {{
  geos[k] = await decodeMesh(b64);
}}
document.getElementById('loading').style.display = 'none';

const wearableRoot = new THREE.Group();
const dockRoot = new THREE.Group();
dockRoot.visible = false;
scene.add(wearableRoot);
scene.add(dockRoot);

const layers = [];
function makeLayer(name, explodeY, isScreen, title, desc) {{
  const g = new THREE.Group();
  g.userData.info = {{ title, desc }};
  wearableRoot.add(g);
  layers.push({{ name, group: g, explodeY, isScreen }});
  return g;
}}
function tagAll(grp, title, desc) {{
  grp.traverse(o => {{ if (o.isMesh && !o.userData.info) o.userData.info = {{ title, desc }}; }});
}}

// 1. Base Bottom Shell (real v2.0 STEP with 30-deg waist chamfer + rigid 0827 & 501420 pockets) + Lens + 4x M1.4 screws
const lBot = makeLayer('base_bot', -18, false, '腕带亲肤底壳（PA12 SLS 黑色尼龙）', 'Z=0~2.1mm 30° 收腰斜切（可视直壁 6.9mm）+ D7.4 光学窗 + 0.45mm TMP117 导热区');
lBot.add(new THREE.Mesh(geos.base_bot, matPA12));
lBot.add(cadCyl(0, 0, -0.2, 7.2, 0.75, matLens, {{ title: '光学保护镜片', desc: 'D7.2mm 亲肤光学透窗，正对居中 EM7028 PPG' }}));
[[3.5,-9.5],[3.5,9.5],[18.0,-9.5],[18.0,9.5]].forEach(([sx,sy]) => {{
  lBot.add(cadCyl(sx, sy, -0.45, 2.4, 0.65, matMetal, {{ title: 'M1.4 边缘锁壳螺丝 ×4', desc: '位于 (+3.5/+18.0, ±9.5)，主板左区 [-5.2,+1.8] 四角 100% 无切槽' }}));
}});
tagAll(lBot, '腕带亲肤底壳（30° 收腰 + 电池/马达刚性仓）', '41.5×26.0mm 下壳 · 含 0.45mm TMP117 超薄导热窗');

// 2. Optical Baffle (real v2.0 STEP, Z=0.68..1.98)
const lBaf = makeLayer('baffle', -12, false, 'EM7028 光学遮光挡墙（PA12）', '独立环形防串光围堰（Z=0.68~1.98mm），零干涉隔绝杂散光');
lBaf.add(new THREE.Mesh(geos.baffle, matPA12Dark));
tagAll(lBaf, 'EM7028 光学遮光挡墙（PA12）', '独立围堰结构，与 EM7028 0.0000 mm³ 干涉');

// 3. Center Zone: Rotated-90deg Base_OptSub v3 (10.2x14.0x0.8mm + horizontal Y=-3.0 slot + real v3 parts!)
const lOpt = makeLayer('optsub', -6.5, false, '居中区：Base_OptSub v3（10.2×14.0mm 旋转 90°）', '2L ENIG 沉金 · EM7028(0,0) + Y=-3.0 横槽 + TMP117(0,-5.2) + 8P FPC(0,+4.51) · 0 严格 DRC');
lOpt.add(new THREE.Mesh(geos.pcb_opt, matPCBOpt));
const optNames = {{
  U1: 'EM7028 光学心率传感器 (0, 0)',
  U2: 'TMP117 医疗级皮温传感器 (0, -5.2 低温热岛)',
  J1: 'FH34SRJ-8S-0.5SH 8P FPC 座 (0, +4.51)'
}};
OPT_COMPS.forEach(([ref, layer, xm, ym, clx, cly, clz, kind]) => {{
  const z0 = (layer === 1) ? 2.81 : (2.01 - clz);
  const title = optNames[ref] ? `${{ref}}: ${{optNames[ref]}}` : `${{ref}} 0402 贴片元件`;
  lOpt.add(cadBox(xm, ym, z0, clx, cly, clz, kindMat[kind] || matIC, {{ title, desc: 'Base_OptSub v3 真实实板坐标 (placement_v3_verified.json)' }}));
}});
tagAll(lOpt, '居中区：光学/皮温子板 Base_OptSub v3', '10.2×14.0×0.80mm 2L ENIG · Y=-3.0 横置隔热铣槽 · 0 严格 DRC');

// 4. +X Under-Mounted 0827 Vibration Motor (+9.5, 0, Z=0.85..3.55)
const lMot = makeLayer('motor', -2.5, false, '+X 下置区：0827 扁平振动马达', 'D8.0×2.70mm 坐落底壳刚性槽 (+9.5, 0)，位于 E73 屏蔽罩正下方，零压迫 -X 软包电池');
lMot.add(cadCyl(9.5, 0, 0.85, 8.0, 2.70, matMetal));
tagAll(lMot, '+X 下置区：0827 扁平振动马达', 'D8.0×2.70mm · 距 OptSub 0.50mm、距天线净空 0.80mm、距主板底 0.50mm');

// 5. -X Full-Depth 501420+PCM Battery (14.0 x 22.5 x 5.0mm, X in [-19.65, -5.65], Z=0.95..5.95)
const lBat = makeLayer('battery', 3.0, false, '-X 全深电池区：501420+PCM 锂电（95–135 mAh）', '5.0×14×22.5mm（含 1S 保护板实长）独立全深仓 · 兼容 401420 · 远离热源 >8mm & 天线 19.95mm');
lBat.add(cadBox(-12.65, -1.25, 0.95, 14.0, 20.0, 5.0, matBatt));
lBat.add(cadBox(-12.65, 10.0, 1.85, 12.8, 2.5, 3.2, matGold, {{ title: '1S PCM 锂电保护板', desc: '阶梯 23.4mm 宽避让槽，兼容 22.5~23.0mm 带板实长' }}));
tagAll(lBat, '-X 全深电池区：501420+PCM（95–135 mAh）', '独立坐落 0.95mm 刚性底板，顶部距 N52 磁铁留 1.95mm 余量');

// 6. +X Zone: Base_Main v3 4L Single-Sided PCB (25.0 x 21.0 x 0.80mm, Plan 1B, ALL real v3 parts!)
const lMain = makeLayer('base_main', 7.5, false, '+X 主板区：Base_Main v3 四层单面主板（方案 1B）', '25.0×21.0×0.80mm 无 U 缺口 · 顶面 100% 单面贴片 · 0 严格 DRC');
lMain.add(new THREE.Mesh(geos.pcb_main, matPCB));
// Detailed U1 E73-2G4M08S1C at X in [+1.8, +19.8], Y in [-6.5, +6.5], Z=4.85..7.77
lMain.add(cadBox(10.8, 0, 4.85, 18.0, 13.0, 0.75, matPCBOpt, {{ title: 'U1: E73-2G4M08S1C (nRF52840)', desc: '18×13×2.92mm BLE 5.3 主控模组，右侧 X∈[+14.3,+19.8] 四层全净空' }}));
lMain.add(cadBox(8.5, 0, 5.60, 11.8, 11.2, 2.10, matMetal, {{ title: 'U1 金属屏蔽罩 (nRF52840)', desc: '2.92mm 实测总高，Y∈[-6.5,+6.5] 完全避开 Y=±8.5 磁铁' }}));
lMain.add(cadBox(17.2, 0, 5.60, 3.6, 10.6, 0.45, matGold, {{ title: '+X 2.4GHz BLE 陶瓷天线净空区', desc: 'X∈[+14.3,+19.8] 四层全掏空，远离 -X 电池 19.95mm' }}));
const refNames = {{
  U2: 'TP4057-42 线性充电管理', U3: 'RT9080-33GJ5 3.3V LDO', U4: 'BMI270 六轴 IMU',
  U5: 'SPA06-003 气压高度计', U6: 'P25Q64SH 64Mbit SOP-8 Flash', U7: 'DRV5032FA 全极性霍尔',
  J3: 'FH34SRJ-8S 8P 光子板 FPC 座 (+Y 弯弧区)', Y1: '32.768kHz 低功耗晶振',
  LED1: '+Y 侧壁微光状态灯 (充电座倒放可见)', D1: 'SMF5.0A 5V TVS 保护',
  J1: 'L2 底面 3P 充电焊盘', J2: '2P 电池焊盘 (紧邻 -X 电池仓)', J4: 'L2 底面 0827 马达焊盘',
  J5: 'L2 底面 6P SWD 烧录点', J6: 'L2 底面 2P USB 测试点'
}};
MAIN_COMPS.forEach(([ref, layer, xm, ym, clx, cly, clz, kind]) => {{
  const z0 = (layer === 1) ? 4.85 : (4.05 - clz);
  const title = refNames[ref] ? `${{ref}}: ${{refNames[ref]}}` : `${{ref}} 0402 贴片元件`;
  lMain.add(cadBox(xm, ym, z0, clx, cly, clz, kindMat[kind] || matIC, {{ title, desc: 'Base_Main v3 真实实板坐标 (placement_v3_verified.json)' }}));
}});
tagAll(lMain, '+X 主板区：Base_Main v3（25.0×21.0×0.80mm）', '方案 1B 无 U 缺口 · 左两角完整无切槽 · 0 严格 DRC');

// 7. Base Top Shell (real v2.0 STEP with monolithic waist-mid WHOOP lugs!) + 4x 1.0mm N52 + 3-Pin + 2x WHOOP pins
const lTop = makeLayer('base_top', 17.0, false, '腕带底座上壳 + 一体式腰线 WHOOP 表耳', '42.4×26.0×9.40mm · Z=7.4 燕尾 / Z=4.55 波珠坑 / +Y LED 导光孔 / Z=3.5 一体表耳零分型缝');
lTop.add(new THREE.Mesh(geos.base_top, matPA12));
[[-10.5,-8.5],[-10.5,8.5],[10.5,-8.5],[10.5,8.5]].forEach(([mx,my]) => {{
  lTop.add(cadBox(mx, my, 7.90, 5.0, 3.0, 1.0, matMetal, {{ title: '底座 N52 磁铁 ×4 (N-N-N-N)', desc: '5.0×3.0×1.0mm 轴对称 (±10.5, ±8.5)，顶蒙皮 0.50mm' }}));
}});
[-4, 0, 4].forEach((px, idx) => {{
  lTop.add(cadCyl(px, 0, 8.70, 1.8, 0.72, matGold, {{ title: '3-Pin 对称镀金充电触点', desc: ['GND','5V_IN','GND'][idx] + ' · 与 ChargeDock v2 100% 兼容' }}));
}});
[-22.85, 22.85].forEach(px => {{
  const g = new THREE.CylinderGeometry(0.75, 0.75, 23.6, 18);
  g.rotateX(Math.PI / 2);
  const m = new THREE.Mesh(g, matMetal);
  m.position.set(px, 3.50, 0);
  m.userData.info = {{ title: 'WHOOP 22mm 不锈钢销轴 ×2', desc: 'Ø1.5×23.6mm 位于腰线中位 Z=3.50mm，外侧 PA12 实壁 1.025mm，C 钩间隙 1.35mm' }};
  lTop.add(m);
}});
tagAll(lTop, '腕带底座上壳 + 一体式腰线 WHOOP 表耳', '总厚 9.40mm（表耳总长 49.30mm），销轴孔 100% 整体归属上壳');

// 8. Plan-C Screen Back Shell (real v2.0 STEP) + 4x 1.0mm N52 + 2x Ball Plungers (Z=4.55)
const lSBack = makeLayer('scr_back', 34.0, true, '方案 C 屏幕隐藏燕尾背壳（49.8×29.6mm）', '完全遮覆 49.3mm 底座表耳 · 0.20mm 滑配间隙 · 360° 全包覆 D2.5×3.5mm 钢珠波珠');
lSBack.add(new THREE.Mesh(geos.scr_back, matPA12));
[[-10.5,-8.5],[-10.5,8.5],[10.5,-8.5],[10.5,8.5]].forEach(([mx,my]) => {{
  lSBack.add(cadBox(mx, my, 9.55 + 0.45, 5.0, 3.0, 1.0, matMetal, {{ title: '子机 N52 磁铁 ×4 (S-S-S-S)', desc: '5.0×3.0×1.0mm 与底座 N 极轴对称吸合自对中' }}));
}});
[-1, 1].forEach(s => {{
  const g = new THREE.CylinderGeometry(1.25, 1.25, 3.5, 20);
  g.rotateX(Math.PI / 2);
  const m = new THREE.Mesh(g, matMetal);
  m.position.set(0, 4.55, -s * 14.95);
  m.userData.info = {{ title: 'D2.5×3.5mm 不锈钢钢珠波珠 ×2', desc: '360° 全包覆压装孔（深 3.60mm），滑入到位落入 Z=4.55mm 凹坑咔哒锁止' }};
  lSBack.add(m);
}});
tagAll(lSBack, '方案 C 屏幕隐藏燕尾背壳（PA12）', '49.8×29.6mm 全遮表耳 + 双侧波珠锁止');

// 9. Screen Internals (0.60mm 4L PCB + SF32LB52 + Slim 201022 Battery)
const lSElec = makeLayer('scr_elec', 43.0, true, '屏幕子机 0.60mm 主板 + SF32LB52 + 201022 薄型电池', '减薄叠层架构：屏幕总厚压至 6.15mm，BLE 5.3 独立无线刷新');
lSElec.add(cadBox(0, 0, 9.55 + 3.90, 39.0, 23.0, 0.60, matPCBScreen));
lSElec.add(cadBox(-5.2, 0, 9.55 + 1.55, 27.9, 18.0, 2.30, matMetal, {{ title: 'SF32LB52 无线显示模组', desc: '独立驱动 1.47" AMOLED 高帧率 UI 与 BLE 5.3 同步' }}));
lSElec.add(cadBox(14.3, 0, 9.55 + 1.65, 10.0, 22.0, 2.00, matBatt, {{ title: '201022 薄型子机锂电', desc: '2.0mm 超薄电芯，独立供电不耗腕带主电池' }}));
tagAll(lSElec, '屏幕子机主板 + SF32LB52 + 201022 电池', '0.60mm 四层板 + 2.0mm 电池压缩屏幕厚度至 6.15mm');

// 10. 1.47" AMOLED Display + Front Bezel (real v2.0 STEP)
const lSBez = makeLayer('scr_bezel', 52.0, true, '1.47" AMOLED 无线屏幕 + PA12 前框', '合体总厚 15.70mm（比 v1.2 直薄 3.85mm），单手可随时滑拆');
lSBez.add(new THREE.Mesh(geos.scr_bezel, matPA12Dark));
const amMesh = cadBox(0, 0, 9.55 + 4.55, 38.5, 21.0, 1.60, [matGlass, matGlass, matAmoled, matGlass, matGlass, matGlass]);
amMesh.userData.info = {{ title: '1.47" AMOLED 实时显示屏', desc: '38.5×21.0×1.60mm，实时显示心率、医疗级皮温与气压高度' }};
lSBez.add(amMesh);
tagAll(lSBez, '1.47" AMOLED + 方案 C PA12 前框', '合体总厚仅 15.70mm，100% 遮覆底座表耳');

// --- DOCK SCENE (Real 92x52.8x16mm Dock STEP + 8x 3.0mm Asymmetric N52 + Unchanged ChargeDock v2 PCB!) ---
const dockShellGrp = new THREE.Group();
dockShellGrp.add(new THREE.Mesh(geos.dock, matPA12));
tagAll(dockShellGrp, 'PA12 双位磁吸充电座外壳（方案 C 适配）', '92.0 × 52.8 × 16.0mm · 顶部 0.50mm 蒙皮 · 左右工位中心距严格锁死 43.0mm');
dockRoot.add(dockShellGrp);

const dockMagGrp = new THREE.Group();
[-21.5, 21.5].forEach(bx => {{
  [-8.5, 8.5].forEach(mx => {{
    [-10.5, 10.5].forEach(my => {{
      dockMagGrp.add(cadBox(bx + mx, my, 9.40, 3.0, 5.0, 3.0, matMetal, {{ title: '非对称 5.0×3.0×3.0mm N52 强磁 ×8', desc: '底部直通插入，与 1.0mm 底座/屏幕磁铁配对产生 0.69 kgf 吸力稳压 3 根弹簧针' }}));
    }});
  }});
}});
dockRoot.add(dockMagGrp);

const dockPcbGrp = new THREE.Group();
dockPcbGrp.add(cadBox(0, 0, 0.8, 80.0, 26.0, 1.6, matPCB, {{ title: 'ChargeDock v2 充电座主板（100% 零改板复用）', desc: '80×26×1.6mm · 6P Type-C + 500mA PPTC + SMF5.0A + 双 3-Pin YTC1P (H=10.5mm)' }}));
dockPcbGrp.add(cadBox(0, 9.4, 2.4, 9.0, 7.3, 3.2, matMetal, {{ title: '6P Type-C 供电接口', desc: '双 5.1kΩ CC 下拉兼容 C-to-C 线' }}));
[-21.5, 21.5].forEach(bx => {{
  [-4, 0, 4].forEach(dy => {{
    dockPcbGrp.add(cadCyl(bx, dy, 2.4, 2.0, 0.6, matGold));
    dockPcbGrp.add(cadCyl(bx, dy, 3.0, 1.5, 8.4, matGold, {{ title: 'YTC1P-8530-01 镀金弹簧针 ×6', desc: '工作高度 10.50mm，严格零改动复用' }}));
    dockPcbGrp.add(cadCyl(bx, dy, 11.4, 0.9, 1.5, matGold));
  }});
}});
dockRoot.add(dockPcbGrp);

// Left Bay (-21.5): Base upside-down (top Z=9.40 touches bay_z=12.90 -> y = 9.40 + 12.90 = 22.30)
const dockBaseHover = new THREE.Group();
dockBaseHover.add(new THREE.Mesh(geos.base_bot, matPA12));
dockBaseHover.add(new THREE.Mesh(geos.base_top, matPA12));
dockBaseHover.add(cadCyl(0, 0, -0.2, 7.2, 0.75, matLens));
dockBaseHover.rotation.set(0, Math.PI / 2, Math.PI);
dockBaseHover.position.set(-21.5, 22.30, 0);
tagAll(dockBaseHover, '左工位：9.40mm 底座倒扣充电', '顶面 3-Pin 触点朝下自动磁吸落位，+Y 状态灯露出座顶 +1.15mm 直接可见');
dockRoot.add(dockBaseHover);

// Right Bay (+21.5): Screen face-up (deck Z=9.55 touches bay_z=12.90 -> y = 12.90 - 9.55 = 3.35)
const dockScrHover = new THREE.Group();
dockScrHover.add(new THREE.Mesh(geos.scr_back, matPA12));
dockScrHover.add(new THREE.Mesh(geos.scr_bezel, matPA12Dark));
dockScrHover.add(cadBox(0, 0, 9.55 + 4.55, 38.5, 21.0, 1.60, [matGlass, matGlass, matAmoled, matGlass, matGlass, matGlass]));
dockScrHover.rotation.set(0, Math.PI / 2, 0);
dockScrHover.position.set(21.5, 3.35, 0);
tagAll(dockScrHover, '右工位：49.8mm 屏幕正面朝上落槽', '充电同步作为桌面实时心率/时钟状态屏');
dockRoot.add(dockScrHover);

let mode = 'assembly';
let sliderVal = 48;
let xray = false;
let autoSpin = false;

const expSlider = document.getElementById('expSlider');
const expVal = document.getElementById('expVal');
const sliderLbl = document.getElementById('sliderLbl');
const specChip = document.getElementById('specChip');

function applyLayout() {{
  const t = sliderVal / 100.0;
  expVal.textContent = Math.round(sliderVal) + '%';

  if (mode === 'dock') {{
    wearableRoot.visible = false;
    dockRoot.visible = true;
    dockMagGrp.position.y = -t * 14.0;
    dockPcbGrp.position.y = -t * 28.0;
    dockBaseHover.position.y = 22.30 + t * 18.0;
    dockScrHover.position.y = 3.35 + t * 18.0;
    return;
  }}

  wearableRoot.visible = true;
  dockRoot.visible = false;

  layers.forEach(L => {{
    if (mode === 'base') {{
      L.group.visible = !L.isScreen;
      L.group.position.set(0, L.explodeY * t, 0);
    }} else if (mode === 'slide') {{
      L.group.visible = true;
      L.group.position.set(L.isScreen ? -t * 56.0 : 0, 0, 0);
    }} else {{
      L.group.visible = true;
      L.group.position.set(0, L.explodeY * t, 0);
    }}
  }});
}}

function setCameraForMode(m) {{
  if (m === 'dock') {{
    camera.position.set(-72, 62, 88);
    controls.target.set(0, 6, 0);
    sliderLbl.textContent = '底座拆解';
    specChip.textContent = '充电座：92.0 × 52.8 × 16.0 mm · 8× 3.0mm 非对称强磁 · 复用 ChargeDock v2';
  }} else if (m === 'slide') {{
    camera.position.set(-56, 30, 68);
    controls.target.set(-14, 8, 0);
    sliderLbl.textContent = '滑轨抽出';
    specChip.textContent = '隐藏式 30° 燕尾滑轨 · 方案 C 全遮表耳 · 0.20mm 滑配 + Z=4.55 波珠';
  }} else if (m === 'base') {{
    camera.position.set(-44, 34, 50);
    controls.target.set(0, 4, 0);
    sliderLbl.textContent = '三区拆解';
    specChip.textContent = '9.40 mm 轻薄三区：-X 501420+PCM | 居中 OptSub v3 | +X Base_Main v3 & 0827';
  }} else {{
    camera.position.set(-78, 60, 102);
    controls.target.set(0, 16, 0);
    sliderLbl.textContent = '爆炸展开';
    specChip.textContent = '合体：49.8 × 29.6 × 15.70 mm · 全 10 层真实 STEP/v3 PCB 装配';
  }}
  controls.update();
}}

document.querySelectorAll('#modeBtns .btn').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('#modeBtns .btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    mode = btn.dataset.mode;
    if (mode === 'slide') {{ sliderVal = 65; expSlider.value = 65; }}
    else if (mode === 'dock') {{ sliderVal = 35; expSlider.value = 35; }}
    else if (mode === 'base') {{ sliderVal = 65; expSlider.value = 65; }}
    else {{ sliderVal = 48; expSlider.value = 48; }}
    setCameraForMode(mode);
    applyLayout();
  }});
}});

expSlider.addEventListener('input', () => {{
  sliderVal = parseFloat(expSlider.value);
  applyLayout();
}});

document.getElementById('xrayBtn').addEventListener('click', e => {{
  xray = !xray;
  e.target.classList.toggle('active', xray);
  shellMats.forEach(m => {{
    m.transparent = xray;
    m.opacity = xray ? 0.28 : 1.0;
    m.depthWrite = !xray;
    m.needsUpdate = true;
  }});
}});

document.getElementById('spinBtn').addEventListener('click', e => {{
  autoSpin = !autoSpin;
  e.target.classList.toggle('active', autoSpin);
  controls.autoRotate = autoSpin;
  controls.autoRotateSpeed = 1.6;
}});

document.getElementById('resetBtn').addEventListener('click', () => setCameraForMode(mode));

const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
const tip = document.getElementById('hoverTip');
canvas.addEventListener('pointermove', ev => {{
  const rect = canvas.getBoundingClientRect();
  pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
  pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const root = mode === 'dock' ? dockRoot : wearableRoot;
  const hits = raycaster.intersectObjects(root.children, true).filter(h => h.object.visible);
  if (hits.length && hits[0].object.userData.info) {{
    const inf = hits[0].object.userData.info;
    tip.querySelector('.ht-t').textContent = inf.title;
    tip.querySelector('.ht-s').textContent = inf.desc;
    tip.style.display = 'block';
    const x = Math.min(rect.width - 285, Math.max(12, ev.clientX - rect.left + 14));
    const y = Math.min(rect.height - 70, Math.max(52, ev.clientY - rect.top - 12));
    tip.style.left = x + 'px';
    tip.style.top = y + 'px';
  }} else {{
    tip.style.display = 'none';
  }}
}});
canvas.addEventListener('pointerleave', () => {{ tip.style.display = 'none'; }});

function resize() {{
  const r = canvas.parentElement.getBoundingClientRect();
  renderer.setSize(r.width, r.height, false);
  camera.aspect = r.width / r.height;
  camera.updateProjectionMatrix();
}}
new ResizeObserver(resize).observe(canvas.parentElement);
resize();
applyLayout();

(function tick() {{
  requestAnimationFrame(tick);
  controls.update();
  renderer.render(scene, camera);
}})();
</script>
</body>
</html>
"""

    SCRATCH_OUT.parent.mkdir(parents=True, exist_ok=True)
    SCRATCH_OUT.write_text(html, encoding="utf-8")
    PREVIEW_OUT.write_text(html, encoding="utf-8")
    sz_kb = SCRATCH_OUT.stat().st_size / 1024.0
    print(f"Wrote interactive 3D explorer: {SCRATCH_OUT} & {PREVIEW_OUT} ({sz_kb:.1f} KB, limit 512 KB)")
    assert sz_kb < 512, f"File too large: {sz_kb:.1f} KB"


if __name__ == "__main__":
    main()
