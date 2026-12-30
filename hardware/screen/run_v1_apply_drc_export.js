#!/usr/bin/env node
'use strict';
/**
 * Two-session reproducible PCB apply + silkscreen tidy + fresh-session strict DRC
 * + multi-view PNG screenshot + .epro2 export driver for Dyad_V1_Screen v1.
 *
 * Usage: node hardware/screen/run_v1_apply_drc_export.js [--verify-only]
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

const SCREEN_DIR = __dirname;
const HW_DIR = path.resolve(SCREEN_DIR, '..');
const PROJ_PATH = path.join(SCREEN_DIR, 'project', 'Dyad_V1_Screen.eprj3');
const PCB_FILE = path.join(SCREEN_DIR, 'project', 'pcb', 'PCB1.epcb2');
const ROUTES_PATH = path.join(SCREEN_DIR, 'routes_screen_v1.json');
const APPLY_JS = path.join(SCREEN_DIR, 'apply_screen_pcb_v1.js');
const VERIFY_JS = path.join(SCREEN_DIR, 'verify_screen_fresh_session.js');
const DRC_OUT = path.join(SCREEN_DIR, 'drc_v1_strict.json');
const SHOT_DIR = path.join(SCREEN_DIR, 'screenshots');
const EXPORT_DIR = path.join(HW_DIR, 'exports');
const EPRO2_OUT = path.join(EXPORT_DIR, 'Dyad_V1_Screen_v1.epro2');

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

function runInSession(codeFile, argsObj, timeoutMs = 180000) {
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
 * Tidy component silkscreen designators (all horizontal angle=0, zero pad/outline
 * collisions, strictly inside 39x23mm outline) and set FR-4 Dielectric1 thickness
 * to 20.078 mil (total stackup = 23.623 mil = 0.600 mm, 2-layer 1oz/1oz) before
 * fresh-session reload, strict DRC & .epro2 export.
 */
function tidySilkscreenAndStackup() {
  if (!fs.existsSync(PCB_FILE)) return { patchedSilk: 0, patchedStackup: false };
  // Verified non-overlapping horizontal coordinates (mil, origin=LEFT_BOTTOM, angle=0)
  const OVERRIDES = {
    U1:   { x: 615.0, y: 555.0, angle: 0, fontSize: 45 }, // Strictly inside bottom outline
    C6:   { x: 325.0, y: 632.0, angle: 0, fontSize: 34 }, // Cleanly above C6
    C7:   { x: 420.0, y: 632.0, angle: 0, fontSize: 34 }, // Cleanly above C7
    R7:   { x: 325.0, y: 318.0, angle: 0, fontSize: 34 }, // Cleanly below R7
    R8:   { x: 420.0, y: 318.0, angle: 0, fontSize: 34 }, // Cleanly below R8
    R10:  { x: 448.0, y: 856.0, angle: 0, fontSize: 32 }, // Cleanly above R10 in top margin
    R9:   { x: 540.0, y: 856.0, angle: 0, fontSize: 32 }, // Cleanly above R9
    C9:   { x: 635.0, y: 856.0, angle: 0, fontSize: 32 }, // Cleanly above C9
    U3:   { x: 740.0, y: 856.0, angle: 0, fontSize: 36 }, // Cleanly above U3
    R6:   { x: 882.0, y: 856.0, angle: 0, fontSize: 32 }, // Cleanly above R6
    C8:   { x: 962.0, y: 856.0, angle: 0, fontSize: 32 }, // Cleanly above C8
    J6:   { x: 1055.0, y: 858.0, angle: 0, fontSize: 36 },
    R11:  { x: 1235.0, y: 856.0, angle: 0, fontSize: 34 },
    LED1: { x: 1370.0, y: 856.0, angle: 0, fontSize: 34 },
    R1:   { x: 992.0, y: 610.0, angle: 0, fontSize: 34 }, // Left of R1
    R2:   { x: 992.0, y: 490.0, angle: 0, fontSize: 34 }, // Left of R2
    D1:   { x: 1185.0, y: 710.0, angle: 0, fontSize: 36 }, // Above D1
    C1:   { x: 1185.0, y: 578.0, angle: 0, fontSize: 32 }, // Cleanly between C1 and D1
    U2:   { x: 1335.0, y: 722.0, angle: 0, fontSize: 36 }, // Above U2
    R3:   { x: 1432.0, y: 722.0, angle: 0, fontSize: 34 }, // Above R3
    C2:   { x: 1335.0, y: 452.0, angle: 0, fontSize: 34 }, // Below C2
    J1:   { x: 580.0, y: 498.0, angle: 0, fontSize: 38 }, // Above J1.1
    J3:   { x: 392.0, y: 204.0, angle: 0, fontSize: 38 }, // Above J3 left
    C4:   { x: 1068.0, y: 382.0, angle: 0, fontSize: 34 }, // Cleanly left of C4
    C5:   { x: 1068.0, y: 302.0, angle: 0, fontSize: 34 }, // Cleanly left of C5
    C3:   { x: 1068.0, y: 212.0, angle: 0, fontSize: 34 }, // Cleanly left of C3
    R4:   { x: 1350.0, y: 382.0, angle: 0, fontSize: 34 }, // Cleanly between R4 and J2
    R5:   { x: 1350.0, y: 262.0, angle: 0, fontSize: 34 }, // Cleanly right of R5
    J2:   { x: 1425.0, y: 245.0, angle: 0, fontSize: 38 }, // Cleanly below J2
    J5:   { x: 1125.0, y: 122.0, angle: 0, fontSize: 38 }, // Left-above J5
  };
  const lines = fs.readFileSync(PCB_FILE, 'utf8').split('\n');
  let patchedSilk = 0;
  let patchedStackup = false;
  const out = lines.map(line => {
    if (line.includes('"LAYER_PHYS"') && line.includes('361')) {
      const sep = line.indexOf('||');
      if (sep >= 0) {
        const head = line.slice(0, sep);
        const tail = line.slice(sep + 2);
        const hasBar = tail.endsWith('|');
        const obj = JSON.parse(hasBar ? tail.slice(0, -1) : tail);
        obj.thickness = 20.078; // 20.078 + 1.379 + 1.378 + 2*0.394 = 23.623 mil = 0.600 mm!
        patchedStackup = true;
        return `${head}||${JSON.stringify(obj)}${hasBar ? '|' : ''}`;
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
      if (obj.key === 'Designator' && obj.x !== null && obj.x !== undefined && OVERRIDES[obj.value]) {
        const ov = OVERRIDES[obj.value];
        obj.x = ov.x;
        obj.y = ov.y;
        obj.angle = ov.angle;
        obj.fontSize = ov.fontSize;
        patchedSilk++;
        return `${head}||${JSON.stringify(obj)}${hasBar ? '|' : ''}`;
      }
    } catch (e) { /* leave untouched */ }
    return line;
  });
  fs.writeFileSync(PCB_FILE, out.join('\n'), 'utf8');
  return { patchedSilk, patchedStackup };
}

const verifyOnly = process.argv.includes('--verify-only');

if (!verifyOnly) {
  console.log('[1/3] Applying 2-layer routes, vias & L1/L2 GND pours in JLCEDA Pro...');
  const routes = JSON.parse(fs.readFileSync(ROUTES_PATH, 'utf8'));
  const applyRes = runInSession(APPLY_JS, routes, 240000);
  console.log(
    `      Applied: segments=${applyRes.trackSegments}, ` +
    `vias=${applyRes.vias}, pours=${(applyRes.pours || []).length}`
  );
}
const { patchedSilk, patchedStackup } = tidySilkscreenAndStackup();
console.log(`[2/3] Tidied ${patchedSilk} PCB silkscreen designators + 0.60mm FR-4 stackup=${patchedStackup}.`);

console.log('[3/3] Running fresh-session strict native PCB DRC, multi-view PNG & .epro2 export...');
const res = runInSession(VERIFY_JS, {}, 180000);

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

console.log(
  `      Fresh-session DRC: drcPassedStrict=${res.drcPassedStrict}, ` +
  `drcTotalErrors=${res.drcTotalErrors}, activeCopperLayers=${res.activeCopperLayers}, ` +
  `segments=${res.trackSegments}, vias=${res.vias}`
);
console.log(
  `      Geometry checks: bottomLayerComps=${JSON.stringify(res.bottomLayerComps)}, ` +
  `minTrack=${res.minTrackWidthMil}mil, minVia=${res.minViaDrillMil}/${res.minViaDiaMil}mil, ` +
  `minCopperX=${JSON.stringify(res.minCopperXByLayer)}, minViaX=${res.minViaX}mil`
);

if (res.drcTotalErrors > 0) {
  for (const grp of (res.drcDetail || [])) {
    console.log(`      DRC Group: ${grp.name} (${grp.count})`);
    for (const item of (grp.items || []).slice(0, 15)) {
      console.log(`        - [${item.sub}] ${item.o1} <-> ${item.o2} @ ${JSON.stringify(item.pos)} ${JSON.stringify(item.param)}`);
    }
  }
  process.exitCode = 1;
} else if (epro2B64) {
  fs.mkdirSync(EXPORT_DIR, { recursive: true });
  const buf = Buffer.from(epro2B64, 'base64');
  fs.writeFileSync(EPRO2_OUT, buf);
  console.log(`      Exported ${EPRO2_OUT} (${buf.length} bytes) — 0-DRC PASS!`);
} else {
  console.error('      WARNING: drcTotalErrors === 0 but epro2B64 was null!');
  process.exitCode = 1;
}
