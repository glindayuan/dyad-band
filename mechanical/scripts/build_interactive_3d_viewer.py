#!/usr/bin/env python3
"""
Generate a self-contained interactive Three.js WebGL 3D Exploded-View & Slide-Dock Explorer
embedding the ACTUAL OpenCASCADE v2.1 STEP meshes (CPL-01-v2.1-ScreenV2-PlanB:
Frozen 9.40mm Base + 9.40mm Screen v2 Plan B Full-Voice Smartwatch + ChargeDock v2.1 94x52.8mm)
and exact Base_Main v3 / Base_OptSub v3 / Screen v2 L-shaped 4L PCB geometry.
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
    print("Encoding real OpenCASCADE v2.1 STEP shells + Screen v2 Plan B & ChargeDock v2.1 solids...")
    p_base, p_scr = PARAMS["base"], PARAMS["screen"]
    meshes = {
        "base_bot": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_base_bottom_shell.step")).val(), 0.13, 0.40),
        "base_top": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_base_top_shell.step")).val(), 0.13, 0.40),
        "baffle": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_optical_baffle_em7028.step")).val(), 0.09, 0.36),
        "scr_back": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_back_shell.step")).val(), 0.13, 0.40),
        "scr_bezel": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_front_bezel.step")).val(), 0.13, 0.40),
        "scr_crown": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_crown_cap.step")).val(), 0.08, 0.32),
        "scr_btn": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_screen_v2_side_button.step")).val(), 0.08, 0.32),
        "scr_pcb": encode_shape_deflate(cad.build_screen_v2_pcb_solid(p_base, p_scr).val(), 0.09, 0.32),
        "dock": encode_shape_deflate(cq.importers.importStep(str(STEP_DIR / "EVT_charging_dock_dual_v21.step")).val(), 0.15, 0.42),
        "pcb_main": encode_shape_deflate(build_base_main_board_bare(), 0.09, 0.32),
        "pcb_opt": encode_shape_deflate(build_optsub_board_bare(), 0.09, 0.32),
    }
    main_comps = collect_base_main_components()
    opt_comps = collect_optsub_components()
    total_mesh_kb = sum(len(v) for v in meshes.values()) / 1024.0
    print(f"Total compressed real v2.1 CAD mesh payload: {total_mesh_kb:.1f} KB")

    z_deck = p_base["body_h_z"] + p_scr["dock_air_gap_z"]  # 9.48
    z_seat = z_deck - p_scr["anti_rock_feet"]["protrusion_z"]  # 9.43
    bay_z = PARAMS["dock"]["bay_floor_z"]  # 12.90

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>Dyad Band v2.1 · Screen v2（方案 B 全语音）& ChargeDock v2.1 交互式 3D 浏览器</title>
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
  .seg {{ display: inline-flex; gap: 4px; background: #0f131a; padding: 3px; border-radius: 8px; }}
  .btn {{
    appearance: none; border: 1px solid transparent; background: transparent; color: #cbd5e1;
    padding: 5px 10px; border-radius: 6px; font-size: 12px; font-weight: 500; cursor: pointer;
  }}
  .btn:hover {{ background: #1e293b; color: #ffffff; }}
  .btn.active {{ background: #0f766e; color: #ffffff; }}
  .btn.outline {{ border-color: #334155; background: #1e293b; }}
  .btn.outline.active {{ background: #0f766e; border-color: transparent; color: #ffffff; }}
  .slider-wrap {{ display: flex; align-items: center; gap: 8px; flex: 1; min-width: 190px; padding: 0 6px; }}
  .slider-wrap label {{ font-size: 12px; font-weight: 600; color: #94a3b8; white-space: nowrap; }}
  .slider-wrap input[type=range] {{ flex: 1; accent-color: #14b8a6; cursor: pointer; }}
  .val-pill {{ font-family: monospace; font-size: 11px; min-width: 38px; text-align: right; color: #5eead4; font-weight: 600; }}
  .stage-wrap {{ position: relative; width: 100%; height: calc(100vh - 56px); min-height: 540px; background: radial-gradient(circle at 50% 35%, #232936 0%, #10141c 100%); }}
  #c3d {{ width: 100%; height: 100%; display: block; cursor: grab; }}
  #c3d:active {{ cursor: grabbing; }}
  .hud-top {{ position: absolute; top: 12px; left: 12px; right: 12px; display: flex; justify-content: space-between; pointer-events: none; gap: 10px; }}
  .chip {{ background: rgba(15, 18, 24, 0.78); backdrop-filter: blur(8px); border: 1px solid rgba(255,255,255,0.12); color: #f1f5f9; padding: 6px 10px; border-radius: 8px; font-size: 11.5px; pointer-events: auto; }}
  .chip b {{ color: #2dd4bf; }}
  .legend {{ position: absolute; bottom: 12px; left: 12px; right: 12px; display: flex; flex-wrap: wrap; gap: 6px; justify-content: space-between; pointer-events: none; }}
  .legend-pills {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .pill {{ display: inline-flex; align-items: center; gap: 5px; background: rgba(15, 18, 24, 0.78); border: 1px solid rgba(255,255,255,0.10); color: #e2e8f0; padding: 3px 8px; border-radius: 999px; font-size: 11px; }}
  .dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; }}
  .hover-tip {{ position: absolute; pointer-events: none; display: none; background: rgba(15, 23, 42, 0.94); color: #f8fafc; border: 1px solid rgba(45, 212, 191, 0.55); padding: 6px 10px; border-radius: 8px; font-size: 11.5px; max-width: 300px; z-index: 5; }}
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
      <button class="btn" data-mode="screen">仅看 Screen v2 方案 B</button>
      <button class="btn" data-mode="slide">燕尾滑轨对接</button>
      <button class="btn" data-mode="dock">ChargeDock v2.1 双充</button>
    </div>
    <div class="slider-wrap">
      <label for="expSlider" id="sliderLbl">爆炸展开</label>
      <input id="expSlider" type="range" min="0" max="100" value="42" />
      <span class="val-pill" id="expVal">42%</span>
    </div>
    <button class="btn outline" id="xrayBtn">外壳透视</button>
    <button class="btn outline" id="spinBtn">自动旋转</button>
    <button class="btn outline" id="resetBtn">重置视角</button>
  </div>

  <div class="stage-wrap">
    <canvas id="c3d"></canvas>
    <div class="loading" id="loading">正在解压真实 OpenCASCADE v2.1 CAD 实体（11 个结构/PCB 网格）...</div>
    <div class="hud-top">
      <div class="chip"><b>Dyad Band v2.1</b> · Screen v2 方案 B（9.40mm 全语音）× 冻结底座 · 左键旋转 / 滚轮缩放 / 悬停查件</div>
      <div class="chip" id="specChip">合体：49.8×40.0×18.88 mm · 167/167 全绿零干涉 · 底座零改动</div>
    </div>
    <div class="hover-tip" id="hoverTip"><div class="ht-t"></div><div class="ht-s"></div></div>
    <div class="legend">
      <div class="legend-pills">
        <span class="pill"><i class="dot" style="background:#374151"></i>PA12 壳体（3.4mm 加强裙边）</span>
        <span class="pill"><i class="dot" style="background:#059669"></i>4L L-PCB / Base v3</span>
        <span class="pill"><i class="dot" style="background:#eab308"></i>502030(250mAh) / EC06 表冠</span>
        <span class="pill"><i class="dot" style="background:#8b5cf6"></i>1506 喇叭 / 0827 马达</span>
        <span class="pill"><i class="dot" style="background:#14b8a6"></i>1.85" AMOLED / ALS / 硅麦</span>
      </div>
      <div class="pill">CPL-01-v2.1-ScreenV2-PlanB · 1:1 mm</div>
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

function makeWatchTexture() {{
  const c = document.createElement('canvas');
  c.width = 450; c.height = 390;
  const ctx = c.getContext('2d');
  ctx.fillStyle = '#06090f'; ctx.fillRect(0, 0, 450, 390);
  const g = ctx.createRadialGradient(225, 195, 20, 225, 195, 220);
  g.addColorStop(0, 'rgba(20,184,166,0.22)'); g.addColorStop(1, 'rgba(6,9,15,0)');
  ctx.fillStyle = g; ctx.fillRect(0, 0, 450, 390);
  ctx.fillStyle = '#94a3b8'; ctx.font = '600 22px system-ui,sans-serif';
  ctx.fillText('DYAD BAND · SCREEN v2', 26, 46);
  ctx.fillStyle = '#34d399'; ctx.textAlign = 'right'; ctx.fillText('250 mAh · 98%', 424, 46);
  ctx.textAlign = 'left'; ctx.fillStyle = '#f8fafc'; ctx.font = '700 112px system-ui,sans-serif';
  ctx.fillText('10:09', 26, 178);
  ctx.fillStyle = '#2dd4bf'; ctx.font = '600 28px system-ui,sans-serif';
  ctx.fillText('72 BPM · 36.4°C · VOICE AI', 26, 234);
  ctx.strokeStyle = '#2dd4bf'; ctx.lineWidth = 4.5; ctx.beginPath();
  [0,0,6,-14,52,-26,8,0,0,5,-12,48,-24,6,0,0,6,-15,50,-22,7,0].forEach((v, i) => {{
    const x = 26 + i * 19, y = 326 - v * 0.9;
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
renderer.toneMappingExposure = 1.2;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(35, 1, 0.5, 900);
camera.position.set(82, 66, -96);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true; controls.dampingFactor = 0.07; controls.target.set(0, 14, 0);

scene.add(new THREE.HemisphereLight(0xf0f9ff, 0x334155, 1.35));
const keyL = new THREE.DirectionalLight(0xfffbeb, 2.4); keyL.position.set(60, 90, -65); scene.add(keyL);
const rimL = new THREE.DirectionalLight(0x67e8f9, 1.45); rimL.position.set(-70, 50, 65); scene.add(rimL);
const fillL = new THREE.DirectionalLight(0xe2e8f0, 1.0); fillL.position.set(-30, -40, -50); scene.add(fillL);
const grid = new THREE.GridHelper(210, 42, 0x334155, 0x1e293b); grid.position.y = -32; scene.add(grid);

const matPA12 = new THREE.MeshStandardMaterial({{ color: 0x3b414e, roughness: 0.60, metalness: 0.12 }});
const matPA12Dark = new THREE.MeshStandardMaterial({{ color: 0x262b35, roughness: 0.65, metalness: 0.10 }});
const matPCB = new THREE.MeshStandardMaterial({{ color: 0x0f5c3a, roughness: 0.40, metalness: 0.18 }});
const matMetal = new THREE.MeshStandardMaterial({{ color: 0xcbd5e1, roughness: 0.28, metalness: 0.88 }});
const matGold = new THREE.MeshStandardMaterial({{ color: 0xd99628, roughness: 0.25, metalness: 0.88 }});
const matIC = new THREE.MeshStandardMaterial({{ color: 0x18181b, roughness: 0.45, metalness: 0.15 }});
const matCap = new THREE.MeshStandardMaterial({{ color: 0xb47b44, roughness: 0.5, metalness: 0.2 }});
const matFPC = new THREE.MeshStandardMaterial({{ color: 0xe2e8f0, roughness: 0.5, metalness: 0.1 }});
const matBatt = new THREE.MeshStandardMaterial({{ color: 0xeab308, roughness: 0.35, metalness: 0.45 }});
const matSpk = new THREE.MeshStandardMaterial({{ color: 0x7c3aed, roughness: 0.42, metalness: 0.25 }});
const matMot = new THREE.MeshStandardMaterial({{ color: 0xc084fc, roughness: 0.32, metalness: 0.72 }});
const matHall = new THREE.MeshStandardMaterial({{ color: 0xec4899, roughness: 0.38, metalness: 0.20 }});
const matAls = new THREE.MeshStandardMaterial({{ color: 0x38bdf8, roughness: 0.18, metalness: 0.10 }});
const matMic = new THREE.MeshStandardMaterial({{ color: 0x14b8a6, roughness: 0.35, metalness: 0.40 }});
const matGlass = new THREE.MeshPhysicalMaterial({{ color: 0x090d14, roughness: 0.08, metalness: 0.1, clearcoat: 1.0 }});
const matAmoled = new THREE.MeshStandardMaterial({{ map: makeWatchTexture(), roughness: 0.12, metalness: 0.05, emissive: 0xffffff, emissiveMap: makeWatchTexture(), emissiveIntensity: 0.78 }});
const shellMats = [matPA12, matPA12Dark];
const kindMat = {{ ic: matIC, metal: matMetal, fpc: matFPC, xtal: matGold, led: matGold, gold: matGold, cap: matCap, res: matIC }};

const geos = {{}};
for (const [k, b64] of Object.entries(MESH_DATA)) geos[k] = await decodeMesh(b64);
document.getElementById('loading').style.display = 'none';

const wearableRoot = new THREE.Group();
const dockRoot = new THREE.Group();
dockRoot.visible = false;
scene.add(wearableRoot); scene.add(dockRoot);

const layers = [];
function makeLayer(name, explodeY, isScreen, title, desc) {{
  const g = new THREE.Group(); g.userData.info = {{ title, desc }};
  wearableRoot.add(g); layers.push({{ name, group: g, explodeY, isScreen }}); return g;
}}
function tagAll(grp, title, desc) {{
  grp.traverse(o => {{ if (o.isMesh && !o.userData.info) o.userData.info = {{ title, desc }}; }});
}}

// --- FROZEN BASE LAYERS ---
const lBot = makeLayer('base_bot', -18, false, '【零改动】底座亲肤底壳', '9.40mm 冻结底座，30° 收腰 + EM7028/TMP117 窗');
lBot.add(new THREE.Mesh(geos.base_bot, matPA12));
tagAll(lBot, '【零改动】底座亲肤底壳', '100% 字节零回归');

const lOpt = makeLayer('optsub', -9, false, '【零改动】Base_OptSub v3', '10.2×14.0×0.80mm 沉金光学/皮温子板');
lOpt.add(new THREE.Mesh(geos.baffle, matPA12Dark));
lOpt.add(new THREE.Mesh(geos.pcb_opt, matPCB));
OPT_COMPS.forEach(([ref, layer, xm, ym, clx, cly, clz, kind]) => {{
  lOpt.add(cadBox(xm, ym, layer === 1 ? 2.81 : 2.01 - clz, clx, cly, clz, kindMat[kind] || matIC));
}});
tagAll(lOpt, '【零改动】Base_OptSub v3 + 遮光墙', '100% 冻结');

const lBaseInt = makeLayer('base_int', 2, false, '【零改动】Base_Main v3 + 501420 + 0827', '底座三区并排架构零改动');
lBaseInt.add(new THREE.Mesh(geos.pcb_main, matPCB));
lBaseInt.add(cadBox(10.8, 0, 4.85, 18.0, 13.0, 2.92, matMetal));
lBaseInt.add(cadBox(-12.65, 0, 0.95, 14.0, 22.5, 5.0, matBatt));
lBaseInt.add(cadCyl(9.5, 0, 0.85, 8.0, 2.70, matMot));
MAIN_COMPS.forEach(([ref, layer, xm, ym, clx, cly, clz, kind]) => {{
  lBaseInt.add(cadBox(xm, ym, layer === 1 ? 4.85 : 4.05 - clz, clx, cly, clz, kindMat[kind] || matIC));
}});
tagAll(lBaseInt, '【零改动】底座内部组件', '501420+PCM / Base_Main v3 / E73 / 0827');

const lTop = makeLayer('base_top', 12, false, '【零改动】底座上壳 + WHOOP 一体表耳', '42.4×26.0×9.40mm + 4×1.0mm N52 + 3-Pin');
lTop.add(new THREE.Mesh(geos.base_top, matPA12));
[[-10.5,-8.5],[-10.5,8.5],[10.5,-8.5],[10.5,8.5]].forEach(([mx,my]) => lTop.add(cadBox(mx, my, 7.90, 5.0, 3.0, 1.0, matMetal)));
[-4, 0, 4].forEach(px => lTop.add(cadCyl(px, 0, 8.70, 1.8, 0.72, matGold)));
tagAll(lTop, '【零改动】腕带底座上壳', '100% 字节零回归');

// --- SCREEN v2 PLAN B LAYERS ---
const lSBack = makeLayer('scr_back', 28, true, 'Screen v2 加强背壳（3.40 mm 全长裙边）', '纯屏幕侧 5 项加固：3.40mm 裙边 + 优化燕尾齿 + 4×1.5mm N52 + 6-9N 波珠 + 表冠/侧键');
lSBack.add(new THREE.Mesh(geos.scr_back, matPA12));
lSBack.add(new THREE.Mesh(geos.scr_crown, matGold));
lSBack.add(new THREE.Mesh(geos.scr_btn, matMetal));
[[-10.5,-8.5],[-10.5,8.5],[10.5,-8.5],[10.5,8.5]].forEach(([mx,my]) => {{
  lSBack.add(cadBox(mx, my, Z_DECK + 0.40, 5.0, 3.0, 1.5, matMetal, {{ title: '子机 5.0×3.0×1.5mm N52 ×4', desc: '垂直吸力 +44% 至 6.22 N（底蒙皮 0.40mm）' }}));
}});
tagAll(lSBack, 'Screen v2 加强背壳 + 表冠/侧键', '49.8×40.0mm · 3.40mm 全长加强裙边（刚度 9.6×）');

const lSPA = makeLayer('scr_pa', 40, true, '502030 250 mAh 电池 + 1506 喇叭 + 0827 马达', '+X 全深电池仓（PCB挖空）+ 6点 3.5mm 深音腔 1506 喇叭 + (-18.6,+14) 马达');
lSPA.add(cadBox(6.40, -1.65, Z_DECK + 2.05, 21.0, 32.5, 5.20, matBatt, {{ title: '502030 + 1S PCM（250 mAh）', desc: '5.2×21.0×32.5mm，X∈[-4.1,+16.9]，顶部留 0.35mm 缓冲泡棉' }}));
lSPA.add(cadBox(20.60, 0.0, Z_DECK + 2.05, 6.0, 15.0, 2.50, matSpk, {{ title: '1506 超薄喇叭 + 3.5mm 深音腔', desc: '6点钟端 X∈[+17.6,+23.6]，0.60mm 密封隔墙，距霍尔 32.24mm' }}));
lSPA.add(cadCyl(-18.60, 14.00, Z_DECK + 2.05, 8.0, 2.70, matMot, {{ title: '0827 震动马达', desc: 'Ø8.0×2.70mm 刚性贴装于 -X/+Y 角，距 PCB 底 0.10mm' }}));
tagAll(lSPA, '电池 / 喇叭 / 马达', '250 mAh + 1506 深音腔 + 0827 马达');

const lSPCB = makeLayer('scr_pcb', 52, true, 'L 型 4 层 0.80 mm 主板 + SF32LB52 + EC06 + 传感器', '与 hw-bot 100% 同步坐标：TMAG5273(-10.5,+8.5) · LTR-329ALS(-21.4,0) · 硅麦(-20.8,+5.5)');
lSPCB.add(new THREE.Mesh(geos.scr_pcb, matPCB));
lSPCB.add(cadBox(-13.80, -4.05, Z_DECK + 2.55, 18.0, 27.9, 2.30, matMetal, {{ title: 'SF32LB52-MOD（旋转 90°）', desc: '18.0×27.9×2.30mm Bottom L2，-Y 蓝牙天线净空区' }}));
lSPCB.add(cadBox(-9.50, 15.50, Z_DECK + 2.40, 5.0, 5.0, 2.80, matGold, {{ title: 'EC06 机械带按压表冠编码器', desc: '2点钟 X=-9.5mm 沉板避让口' }}));
lSPCB.add(cadBox(3.50, 16.60, Z_DECK + 3.05, 4.6, 2.0, 1.80, matIC, {{ title: '4点钟侧按微动开关', desc: 'X=+3.5mm 挂于 +Y 侧键桥底面' }}));
lSPCB.add(cadBox(-10.50, 8.50, Z_DECK + 5.65, 2.9, 2.8, 1.15, matHall, {{ title: 'TMAG5273A1 3D 霍尔', desc: '(-10.5,+8.5) 读 +11~15.8 mT 阶跃，免疫自磁' }}));
lSPCB.add(cadBox(-21.40, 0.0, Z_DECK + 5.65, 1.9, 1.9, 0.70, matAls, {{ title: 'LTR-329ALS-01 环境光', desc: '(-21.4,0.0) 对准 12 点 PMMA 导光柱集光漏斗' }}));
lSPCB.add(cadBox(-20.80, 5.50, Z_DECK + 5.65, 3.76, 2.95, 1.10, matMic, {{ title: 'SPU0410HR5H 顶进声硅麦', desc: '(-20.8,+5.5) 经 12 点 L 型防尘声道拾音' }}));
tagAll(lSPCB, 'Screen v2 L 型 4L 主板总成', '45.3×35.8×0.80mm · 3×M1.4 锁板 + -X/-Y 无金属暗扣');

const lSBez = makeLayer('scr_bezel', 65, true, '1.85" AMOLED（ZC-A1D85W-010）+ 前框 + ALS 导光柱', '41.5×35.1×1.70mm 沉装于 1.80mm 槽（0.10mm 防刮唇）+ 12 点 Ø1.5mm PMMA 导光柱');
lSBez.add(new THREE.Mesh(geos.scr_bezel, matPA12Dark));
lSBez.add(cadBox(0, 0, Z_DECK + 7.60, 41.5, 35.1, 1.70, [matGlass, matGlass, matAmoled, matGlass, matGlass, matGlass], {{ title: '1.85" AMOLED（ZC-A1D85W-010）', desc: '390×450 322PPI，沉装前框保护' }}));
lSBez.add(cadCyl(-22.2, 0, Z_DECK + 6.50, 1.46, 2.90, matAls, {{ title: '12点 Ø1.5mm PMMA 导光柱', desc: '(-22.2,0.0) 与前框齐平，底部集光漏斗对接 ALS' }}));
tagAll(lSBez, '1.85" AMOLED + 前框', '合体总厚 18.88 mm（≤18.90 mm）');

// --- CHARGEDOCK v2.1 SCENE ---
const dockShellGrp = new THREE.Group();
dockShellGrp.add(new THREE.Mesh(geos.dock, matPA12));
tagAll(dockShellGrp, 'ChargeDock v2.1 扩口外壳（94×52.8×16 mm）', '右工位扩宽至 40.8 mm + 对称表冠缺口 + 17.2 mm 加强裙边深槽');
dockRoot.add(dockShellGrp);

const dockMagGrp = new THREE.Group();
[-21.5, 21.5].forEach(bx => [-8.5, 8.5].forEach(mx => [-10.5, 10.5].forEach(my => {{
  dockMagGrp.add(cadBox(bx + mx, my, 9.40, 3.0, 5.0, 3.0, matMetal, {{ title: '8× 5.0×3.0×3.0mm N52（零改动）', desc: '配底座 0.69 kgf / 配 Screen v2 1.00 kgf' }}));
}})));
dockRoot.add(dockMagGrp);

const dockPcbGrp = new THREE.Group();
dockPcbGrp.add(cadBox(0, 0, 0.8, 80.0, 26.0, 1.6, matPCB, {{ title: 'ChargeDock v2 主板（100% 零改板复用）', desc: '80×26×1.6mm · 500mA PPTC · 6× YTC1P 弹簧针' }}));
[-21.5, 21.5].forEach(bx => [-4, 0, 4].forEach(dy => dockPcbGrp.add(cadCyl(bx, dy, 2.4, 1.5, 10.5, matGold))));
dockRoot.add(dockPcbGrp);

const dockBaseHover = new THREE.Group();
dockBaseHover.add(new THREE.Mesh(geos.base_bot, matPA12));
dockBaseHover.add(new THREE.Mesh(geos.base_top, matPA12));
dockBaseHover.rotation.set(0, Math.PI / 2, Math.PI);
dockBaseHover.position.set(-21.5, 9.40 + BAY_Z, 0);
tagAll(dockBaseHover, '左工位（零改动）：冻结底座', '倒扣充电，与右工位 Screen v2 净空 10.0 mm');
dockRoot.add(dockBaseHover);

const dockScrHover = new THREE.Group();
dockScrHover.add(new THREE.Mesh(geos.scr_back, matPA12));
dockScrHover.add(new THREE.Mesh(geos.scr_bezel, matPA12Dark));
dockScrHover.add(new THREE.Mesh(geos.scr_crown, matGold));
dockScrHover.add(new THREE.Mesh(geos.scr_btn, matMetal));
dockScrHover.add(cadBox(0, 0, Z_DECK + 7.60, 41.5, 35.1, 1.70, [matGlass, matGlass, matAmoled, matGlass, matGlass, matGlass]));
dockScrHover.rotation.set(0, Math.PI / 2, 0);
dockScrHover.position.set(21.5, BAY_Z - Z_SEAT, 0);
tagAll(dockScrHover, '右工位（40.8mm 扩口）：Screen v2 方案 B', '表冠落入对称缺口，支持 0°/180° 盲放，净空 ≥10.0 mm');
dockRoot.add(dockScrHover);

let mode = 'assembly', sliderVal = 42, xray = false, autoSpin = false;
const expSlider = document.getElementById('expSlider'), expVal = document.getElementById('expVal');
const sliderLbl = document.getElementById('sliderLbl'), specChip = document.getElementById('specChip');

function applyLayout() {{
  const t = sliderVal / 100.0;
  expVal.textContent = Math.round(sliderVal) + '%';
  if (mode === 'dock') {{
    wearableRoot.visible = false; dockRoot.visible = true;
    dockMagGrp.position.y = -t * 14.0; dockPcbGrp.position.y = -t * 28.0;
    dockBaseHover.position.y = 9.40 + BAY_Z + t * 18.0;
    dockScrHover.position.y = BAY_Z - Z_SEAT + t * 18.0;
    return;
  }}
  wearableRoot.visible = true; dockRoot.visible = false;
  layers.forEach(L => {{
    if (mode === 'screen') {{
      L.group.visible = L.isScreen;
      L.group.position.set(0, (L.explodeY - 28) * t, 0);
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
    camera.position.set(-68, 66, 98); controls.target.set(2, 8, 0);
    sliderLbl.textContent = '充电座拆解';
    specChip.textContent = 'ChargeDock v2.1：94×52.8×16 mm · 40.8 mm 右槽 · 双充净空 10.0 mm';
  }} else if (m === 'slide') {{
    camera.position.set(58, 36, -74); controls.target.set(-14, 9, 0);
    sliderLbl.textContent = '滑轨抽出';
    specChip.textContent = '3.40 mm 加强裙边滑轨 · 掠过 WHOOP 表耳 0.0000 mm³ 干涉';
  }} else if (m === 'screen') {{
    camera.position.set(58, 48, -66); controls.target.set(0, 18, 0);
    sliderLbl.textContent = '内部展开';
    specChip.textContent = 'Screen v2 方案 B：49.8×40.0×9.40 mm · 250 mAh + 1506 音腔 + EC06 表冠';
  }} else {{
    camera.position.set(82, 66, -96); controls.target.set(0, 14, 0);
    sliderLbl.textContent = '爆炸展开';
    specChip.textContent = '合体：49.8×40.0×18.88 mm · 167/167 全绿零干涉 · 底座零改动';
  }}
  controls.update();
}}

document.querySelectorAll('#modeBtns .btn').forEach(btn => btn.addEventListener('click', () => {{
  document.querySelectorAll('#modeBtns .btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active'); mode = btn.dataset.mode;
  sliderVal = mode === 'slide' ? 60 : (mode === 'dock' ? 0 : (mode === 'screen' ? 55 : 42));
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
  const r = canvas.getBoundingClientRect();
  pointer.x = ((ev.clientX - r.left) / r.width) * 2 - 1;
  pointer.y = -((ev.clientY - r.top) / r.height) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects((mode === 'dock' ? dockRoot : wearableRoot).children, true).filter(h => h.object.visible);
  if (hits.length && hits[0].object.userData.info) {{
    const inf = hits[0].object.userData.info;
    tip.querySelector('.ht-t').textContent = inf.title;
    tip.querySelector('.ht-s').textContent = inf.desc;
    tip.style.display = 'block';
    tip.style.left = Math.min(r.width - 305, Math.max(12, ev.clientX - r.left + 14)) + 'px';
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
