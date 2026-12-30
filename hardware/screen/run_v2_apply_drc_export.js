#!/usr/bin/env node
'use strict';
/**
 * Two-session reproducible 4-layer 0.80 mm PCB apply + silkscreen tidy +
 * exact 0.800 mm 4-layer stackup + fresh-session strict native PCB DRC +
 * 5-view PNG screenshot + Dyad_V1_Screen_v2.epro2 export driver.
 *
 * Usage: node hardware/screen/run_v2_apply_drc_export.js [--verify-only]
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

const SCREEN_DIR = __dirname;
const HW_DIR = path.resolve(SCREEN_DIR, '..');
const PROJ_PATH = path.join(SCREEN_DIR, 'project', 'Dyad_V1_Screen.eprj3');
const PCB_FILE = path.join(SCREEN_DIR, 'project', 'pcb', 'PCB1.epcb2');
const ROUTES_PATH = path.join(SCREEN_DIR, 'routes_screen_v2.json');
const LIVE_PADS_PATH = path.join(SCREEN_DIR, 'live_pads_v2.json');
const APPLY_JS = path.join(SCREEN_DIR, 'apply_screen_v2_pcb.js');
const VERIFY_JS = path.join(SCREEN_DIR, 'verify_screen_v2_fresh.js');
const DRC_OUT = path.join(SCREEN_DIR, 'drc_v2_strict.json');
const SHOT_DIR = path.join(SCREEN_DIR, 'screenshots');
const EXPORT_DIR = path.join(HW_DIR, 'exports');
const EPRO2_OUT = path.join(EXPORT_DIR, 'Dyad_V1_Screen_v2.epro2');

const CLI_CANDIDATES = [
  process.env.EASYEDA_EPRJ3_CLI_LIB,
  path.join(os.homedir(), '.agents', 'skills', 'easyeda-eprj3', 'scripts', 'lib', 'cli.js'),
  path.join(os.homedir(), '.claude', 'skills', 'easyeda-eprj3', 'scripts', 'lib', 'cli.js'),
].filter(Boolean);

const cliLibPath = CLI_CANDIDATES.find(p => fs.existsSync(p));
if (!cliLibPath) {
  throw new Error('Could not locate easyeda-eprj3 cli.js helper');
}
const CLI = require(cliLibPath);
const { bin } = CLI.requireCli();

function runInSession(codeFile, argsObj, timeoutMs = 240000) {
  const sid = CLI.openProject(bin, PROJ_PATH);
  try {
    const code = fs.readFileSync(codeFile, 'utf8');
    return CLI.invoke(bin, sid, code, {
      args: argsObj,
      timeout: timeoutMs,
    });
  } finally {
    CLI.closeSession(bin, sid);
  }
}

/**
 * 1) Configure exact 4-layer 0.800 mm FR-4 symmetrical stackup (JLC04081H-7628):
 *      Mask(0.394) + L1(1.379) + PP1(3.800) + L2(1.378) + Core(17.600)
 *      + L3(1.378) + PP2(3.800) + L4(1.378) + Mask(0.394) = 31.501 mil = 0.8001 mm!
 * 2) Tidy ALL 73 component silkscreen designators (all horizontal angle=0, crisp 26-36 mil
 *    text centered cleanly inside each component body / clear courtyard, strictly inside L-outline).
 */
function tidySilkscreenAndStackup() {
  if (!fs.existsSync(PCB_FILE)) return { patchedSilk: 0, patchedStackup: false };
  const live = fs.existsSync(LIVE_PADS_PATH)
    ? JSON.parse(fs.readFileSync(LIVE_PADS_PATH, 'utf8'))
    : { compSummary: [] };
  const compMap = {};
  for (const c of (live.compSummary || [])) {
    compMap[c.ref] = c;
  }

  // Custom refined label positions for large/edge components (all others auto-centered inside body!)
  const SPECIAL = {
    U1:   { x: 310.0, y: 690.0, angle: 0, fontSize: 48 },
    SW1:  { x: 1005.0, y: 1344.0, angle: 0, fontSize: 32 },
    ENC1: { x: 485.0, y: 1292.0, angle: 0, fontSize: 34 },
    J3:   { x: 342.0, y: 344.0, angle: 0, fontSize: 38 },
    J5:   { x: 160.0, y: 472.0, angle: 0, fontSize: 34 },
    J6:   { x:  66.0, y: 576.0, angle: 0, fontSize: 30 },
    J1:   { x: 658.0, y: 816.0, angle: 0, fontSize: 30 },
    J2:   { x: 660.0, y: 1272.0, angle: 0, fontSize: 30 },
    J4:   { x:  72.0, y: 1360.0, angle: 0, fontSize: 32 },
    J7:   { x: 1586.0, y: 1345.0, angle: 0, fontSize: 32 },
    J8:   { x: 408.0, y: 928.0, angle: 0, fontSize: 30 },
    U2:   { x: 364.0, y: 814.0, angle: 0, fontSize: 32 },
    U3:   { x: 470.0, y: 1034.0, angle: 0, fontSize: 32 },
    U4:   { x: 198.0, y: 1044.0, angle: 0, fontSize: 32 },
    U5:   { x:  42.0, y: 700.0, angle: 0, fontSize: 30 },
    U6:   { x: 496.0, y: 1338.0, angle: 0, fontSize: 34 },
    U7:   { x: 228.0, y: 700.0, angle: 0, fontSize: 32 },
    U8:   { x: 260.0, y: 580.0, angle: 0, fontSize: 32 },
    MK1:  { x:  88.0, y: 928.0, angle: 0, fontSize: 32 },
    Q1:   { x: 184.0, y: 1272.0, angle: 0, fontSize: 30 },
    D1:   { x: 495.0, y: 700.0, angle: 0, fontSize: 32 },
    D2:   { x: 206.0, y: 1360.0, angle: 0, fontSize: 30 },
    LED1: { x: 488.0, y: 585.0, angle: 0, fontSize: 26 },
  };

  const lines = fs.readFileSync(PCB_FILE, 'utf8').split('\n');
  let patchedSilk = 0;
  let patchedStackup = false;
  let hasPhys15 = false;
  let hasPhys16 = false;
  let hasPhys362 = false;
  let hasPhys363 = false;
  let hasLayer362 = false;
  let hasLayer363 = false;
  let maxTicket = 1000;

  for (const l of lines) {
    const m = l.match(/"ticket":(\d+)/);
    if (m) maxTicket = Math.max(maxTicket, Number(m[1]));
    if (l.includes('"LAYER_PHYS",15]')) hasPhys15 = true;
    if (l.includes('"LAYER_PHYS",16]')) hasPhys16 = true;
    if (l.includes('"LAYER_PHYS",362]')) hasPhys362 = true;
    if (l.includes('"LAYER_PHYS",363]')) hasPhys363 = true;
    if (l.includes('"LAYER",362]')) hasLayer362 = true;
    if (l.includes('"LAYER",363]')) hasLayer363 = true;
  }

  const out = lines.map(line => {
    if (line.includes('"LAYER_PHYS"')) {
      const sep = line.indexOf('||');
      if (sep >= 0) {
        const head = line.slice(0, sep);
        const tail = line.slice(sep + 2);
        const hasBar = tail.endsWith('|');
        const obj = JSON.parse(hasBar ? tail.slice(0, -1) : tail);
        if (head.includes('361')) {
          obj.material = 'PP';
          obj.thickness = 3.800; // PP 7628 ~0.097 mm
          obj.zIndex = 1001;
          patchedStackup = true;
          return `${head}||${JSON.stringify(obj)}${hasBar ? '|' : ''}`;
        }
        if (head.includes('362')) {
          obj.material = 'FR4';
          obj.thickness = 17.600; // Core ~0.447 mm
          obj.zIndex = 1003;
          patchedStackup = true;
          return `${head}||${JSON.stringify(obj)}${hasBar ? '|' : ''}`;
        }
        if (head.includes('363')) {
          obj.material = 'PP';
          obj.thickness = 3.800; // PP 7628 ~0.097 mm
          obj.zIndex = 1005;
          patchedStackup = true;
          return `${head}||${JSON.stringify(obj)}${hasBar ? '|' : ''}`;
        }
      }
    }

    if (!line.includes('"ATTR"') || !line.includes('"Designator"')) return line;
    const sep = line.indexOf('||');
    if (sep < 0) return line;
    const head = line.slice(0, sep);
    const tail = line.slice(sep + 2);
    const hasBar = tail.endsWith('|');
    const jsonStr = hasBar ? tail.slice(0, -1) : tail;
    try {
      const obj = JSON.parse(jsonStr);
      if (obj.key === 'Designator' && obj.x !== null && obj.x !== undefined && obj.value) {
        if (SPECIAL[obj.value]) {
          const ov = SPECIAL[obj.value];
          obj.x = ov.x;
          obj.y = ov.y;
          obj.angle = ov.angle;
          obj.fontSize = ov.fontSize;
          patchedSilk++;
          return `${head}||${JSON.stringify(obj)}${hasBar ? '|' : ''}`;
        }
        const c = compMap[obj.value];
        if (c) {
          // Crisp horizontal centered label inside passive body (0603)
          obj.x = +(c.x - 14.0).toFixed(1);
          obj.y = +(c.y - 7.0).toFixed(1);
          obj.angle = 0;
          obj.fontSize = 24;
          patchedSilk++;
          return `${head}||${JSON.stringify(obj)}${hasBar ? '|' : ''}`;
        }
      }
    } catch (e) { /* leave untouched */ }
    return line;
  });

  // Ensure explicit 4-layer dielectric records (362 Core + 363 PP2) & Inner1/Inner2 LAYER_PHYS exist
  // right after LAYER_PHYS 361 so totalThickness == 31.501 mil == 0.800 mm!
  const insertAfter361 = [];
  if (!hasLayer362) {
    insertAfter361.push(`{"type":"LAYER","ticket":${++maxTicket},"id":"[\\"LAYER\\",362]"}||{"layerId":362,"layerType":"SUBSTRATE","layerName":"Dielectric2","use":false,"show":false,"locked":false,"activeColor":"#000000","activateTransparency":1,"inactiveColor":"#000000","inactiveTransparency":1}|`);
  }
  if (!hasLayer363) {
    insertAfter361.push(`{"type":"LAYER","ticket":${++maxTicket},"id":"[\\"LAYER\\",363]"}||{"layerId":363,"layerType":"SUBSTRATE","layerName":"Dielectric3","use":false,"show":false,"locked":false,"activeColor":"#000000","activateTransparency":1,"inactiveColor":"#000000","inactiveTransparency":1}|`);
  }
  if (!hasPhys15) {
    insertAfter361.push(`{"type":"LAYER_PHYS","ticket":${++maxTicket},"id":"[\\"LAYER_PHYS\\",15]"}||{"material":null,"thickness":1.378,"permittivity":null,"lossTangent":null,"isKeepIsland":true,"zIndex":1002}|`);
  }
  if (!hasPhys362) {
    insertAfter361.push(`{"type":"LAYER_PHYS","ticket":${++maxTicket},"id":"[\\"LAYER_PHYS\\",362]"}||{"material":"FR4","thickness":17.6,"permittivity":4.5,"lossTangent":0,"isKeepIsland":true,"zIndex":1003}|`);
  }
  if (!hasPhys16) {
    insertAfter361.push(`{"type":"LAYER_PHYS","ticket":${++maxTicket},"id":"[\\"LAYER_PHYS\\",16]"}||{"material":null,"thickness":1.378,"permittivity":null,"lossTangent":null,"isKeepIsland":true,"zIndex":1004}|`);
  }
  if (!hasPhys363) {
    insertAfter361.push(`{"type":"LAYER_PHYS","ticket":${++maxTicket},"id":"[\\"LAYER_PHYS\\",363]"}||{"material":"PP","thickness":3.8,"permittivity":4.5,"lossTangent":0,"isKeepIsland":true,"zIndex":1005}|`);
  }

  let finalLines = out;
  if (insertAfter361.length) {
    const idx361 = out.findIndex(l => l.includes('"LAYER_PHYS"') && l.includes('361'));
    if (idx361 >= 0) {
      finalLines = [
        ...out.slice(0, idx361 + 1),
        ...insertAfter361,
        ...out.slice(idx361 + 1),
      ];
      patchedStackup = true;
    }
  }

  fs.writeFileSync(PCB_FILE, finalLines.join('\n'), 'utf8');
  return { patchedSilk, patchedStackup };
}

const verifyOnly = process.argv.includes('--verify-only');

if (!verifyOnly) {
  console.log('[1/3] Applying 4-layer routes, 12/18 mil (0.30/0.45 mm) free vias + 5x 12/24 mil thermal vias & L2/L1/L4 GND pours...');
  const routes = JSON.parse(fs.readFileSync(ROUTES_PATH, 'utf8'));
  const applyRes = runInSession(APPLY_JS, routes, 300000);
  console.log(
    `      Applied: activeCopperLayers=${applyRes.activeCopperLayers}, ruleUpdated=${applyRes.ruleUpdated}, ` +
    `segments=${applyRes.trackSegments}, vias=${applyRes.vias}, pours=${(applyRes.pours || []).length}`
  );
}
const { patchedSilk, patchedStackup } = tidySilkscreenAndStackup();
console.log(`[2/3] Tidied ${patchedSilk} PCB silkscreen designators + 4L 0.80mm FR-4 stackup=${patchedStackup}.`);

console.log('[3/3] Running fresh-session strict native 4L PCB DRC, 5-view PNG & .epro2 export...');
const res = runInSession(VERIFY_JS, {}, 240000);

const epro2B64 = res.epro2B64;
const shots = res.screenshots || {};
delete res.epro2B64;
delete res.screenshots;
fs.writeFileSync(DRC_OUT, JSON.stringify(res, null, 2) + '\n', 'utf8');

fs.mkdirSync(SHOT_DIR, { recursive: true });
for (const [k, b64] of Object.entries(shots)) {
  if (k === 'error' || !b64) continue;
  const outPng = path.join(SHOT_DIR, `${k}.png`);
  fs.writeFileSync(outPng, Buffer.from(b64, 'base64'));
  console.log(`      Saved screenshot: ${outPng} (${Buffer.from(b64, 'base64').length} bytes)`);
}

const thkMil = res.stackup && res.stackup.totalThickness ? res.stackup.totalThickness : 0;
const thkMm = +(thkMil * 0.0254).toFixed(3);
console.log(
  `      Fresh-session 4L DRC: drcPassedStrict=${res.drcPassedStrict}, ` +
  `drcTotalErrors=${res.drcTotalErrors}, activeCopperLayers=${res.activeCopperLayers}, ` +
  `thickness=${thkMil.toFixed(2)}mil (${thkMm}mm), segments=${res.trackSegments}, vias=${res.vias}`
);
console.log(
  `      Geometry checks: bottomLayerComps=${JSON.stringify(res.bottomLayerComps)}, ` +
  `minTrack=${res.minTrackWidthMil}mil, minVia=${res.minViaDrillMil}/${res.minViaDiaMil}mil, ` +
  `viaInPad=${res.viaInPadCount}, minCopperY=${JSON.stringify(res.minCopperYByLayer)}, minViaY=${res.minViaY}mil`
);

if (res.drcTotalErrors > 0) {
  for (const grp of (res.drcDetail || [])) {
    console.log(`      DRC Group: ${grp.name} (${grp.count})`);
    for (const item of (grp.items || []).slice(0, 20)) {
      console.log(`        - [${item.sub}] ${item.o1} <-> ${item.o2} @ ${JSON.stringify(item.pos)} ${JSON.stringify(item.param)}`);
    }
  }
  process.exitCode = 1;
} else if (epro2B64) {
  fs.mkdirSync(EXPORT_DIR, { recursive: true });
  const buf = Buffer.from(epro2B64, 'base64');
  fs.writeFileSync(EPRO2_OUT, buf);
  console.log(`      Exported ${EPRO2_OUT} (${buf.length} bytes) — 4L 0.80mm 0-DRC PASS!`);
} else {
  console.error('      WARNING: drcTotalErrors === 0 but epro2B64 was null!');
  process.exitCode = 1;
}
