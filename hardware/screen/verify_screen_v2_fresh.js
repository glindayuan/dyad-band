// Fresh-session 4-layer verification, 0.80mm stackup & -Y 4L antenna keepout audit,
// zero-Via-in-Pad check, 5-view PNG export & Dyad_V1_Screen_v2.epro2 export!

await eda.dmt_Project.waitForReady(undefined, 60000);
let pcbs = [];
for (let t = 0; t < 40; t++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo() || [];
  if (pcbs.length) break;
  await new Promise(r => setTimeout(r, 500));
}
if (!pcbs.length) throw new Error('No PCB found in project');

const tabId = await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000);
await new Promise(r => setTimeout(r, 800));

const imported = await eda.pcb_Document.importChanges(undefined, true);
await new Promise(r => setTimeout(r, 900));

const allLayers = await eda.pcb_Layer.getAllLayers() || [];
const activeSignalLayers = allLayers
  .filter(l => l.type === 'SIGNAL' && l.layerStatus === 1)
  .map(l => ({ id: l.id, name: l.name, status: l.layerStatus }));

let stackup = null;
try {
  stackup = await eda.pcb_Layer.getStackup();
} catch (e) {
  stackup = { error: String(e && e.message || e) };
}

const pours = await eda.pcb_PrimitivePour.getAll() || [];
for (const p of pours) {
  const b = await eda.pcb_PrimitivePour.get(p.getState_PrimitiveId());
  if (b && typeof b.rebuildCopperRegion === 'function') {
    await b.rebuildCopperRegion();
  }
}
await new Promise(r => setTimeout(r, 1500));
await eda.pcb_Document.save();
await new Promise(r => setTimeout(r, 800));

const drcPassedStrict = await eda.pcb_Drc.check(true, false, false);
const drcRaw = await eda.pcb_Drc.check(true, false, true);
const drcDetail = (drcRaw || []).map(g => ({
  name: g.name,
  count: g.count,
  items: (g.list || []).flatMap(s => (s.list || []).slice(0, 40).map(e => ({
    sub: s.name,
    o1: e.obj1 && e.obj1.suffix,
    o2: e.obj2 && e.obj2.suffix,
    pos: e.pos,
    param: e.explanation && e.explanation.param
  })))
}));
const drcTotalErrors = drcDetail.reduce((a, b) => a + (b.count || 0), 0);

const lines = await eda.pcb_PrimitiveLine.getAll() || [];
const vias = await eda.pcb_PrimitiveVia.getAll() || [];
const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const pads = await eda.pcb_PrimitivePad.getAll() || [];

const minYByLayer = {};
const trackCountByLayer = {};
let minTrackWidthMil = 9999;
let maxTrackWidthMil = 0;
for (const l of lines) {
  const k = l.getState_Layer();
  const w = l.getState_LineWidth();
  const ly = Math.min(l.getState_StartY(), l.getState_EndY()) - w / 2;
  minYByLayer[k] = minYByLayer[k] === undefined ? ly : Math.min(minYByLayer[k], ly);
  trackCountByLayer[k] = (trackCountByLayer[k] || 0) + 1;
  if (w < minTrackWidthMil) minTrackWidthMil = w;
  if (w > maxTrackWidthMil) maxTrackWidthMil = w;
}
for (const k of Object.keys(minYByLayer)) minYByLayer[k] = +minYByLayer[k].toFixed(2);

const minViaY = vias.length ? +(Math.min(...vias.map(v => v.getState_Y() - v.getState_Diameter() / 2))).toFixed(2) : 9999;
const minViaDrillMil = vias.length ? Math.min(...vias.map(v => v.getState_HoleDiameter())) : 0;
const minViaDiaMil = vias.length ? Math.min(...vias.map(v => v.getState_Diameter())) : 0;
const bottomLayerComps = comps.filter(c => c.getState_Layer() === 2).map(c => c.getState_Designator()).sort();
const topLayerComps = comps.filter(c => c.getState_Layer() === 1).map(c => c.getState_Designator()).sort();

// Verify ZERO Via-in-Pad (no via annular ring overlapping any L1/L4 SMD pad!)
let viaInPadCount = 0;
const smdPads = pads.filter(p => p.getState_Layer() === 1 || p.getState_Layer() === 2);
for (const v of vias) {
  const vx = v.getState_X(), vy = v.getState_Y(), vr = v.getState_Diameter() / 2;
  for (const p of smdPads) {
    const px = p.getState_X(), py = p.getState_Y();
    if (Math.abs(vx - px) > 80 || Math.abs(vy - py) > 80) continue;
    const sh = p.getState_Pad() || ['RECT', 20, 20];
    let hw = 12, hh = 12;
    if (sh[0] === 'POLYGON' && Array.isArray(sh[1])) {
      const nums = sh[1].filter(x => typeof x === 'number');
      const xs = nums.filter((_, i) => i % 2 === 0);
      const ys = nums.filter((_, i) => i % 2 === 1);
      if (xs.length && ys.length) {
        const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
        if (vx >= x0 - 0.5 && vx <= x1 + 0.5 && vy >= y0 - 0.5 && vy <= y1 + 0.5) viaInPadCount++;
        continue;
      }
    } else {
      let w = Number(sh[1]) || 20, h = Number(sh[2]) || 20;
      const rot = (((p.getState_Rotation() || 0) % 180) + 180) % 180;
      if (Math.abs(rot - 90) < 10) [w, h] = [h, w];
      hw = w / 2; hh = h / 2;
    }
    if (Math.abs(vx - px) <= hw + 0.5 && Math.abs(vy - py) <= hh + 0.5) {
      viaInPadCount++;
    }
  }
}

async function blobToB64(blob) {
  const buf = new Uint8Array(await blob.arrayBuffer());
  let bin = '';
  const CH = 0x8000;
  for (let i = 0; i < buf.length; i += CH) {
    bin += String.fromCharCode.apply(null, buf.subarray(i, i + CH));
  }
  return btoa(bin);
}

// Capture crisp 5-view 4-layer PNGs (all, Top L1, Bottom L4, Inner1 L2 GND, Inner2 L3 PWR/SIG)
const screenshots = {};
async function snap(key, visibleIds) {
  if (visibleIds) {
    await eda.pcb_Layer.setLayerVisible(visibleIds, true);
    await new Promise(r => setTimeout(r, 650));
  }
  await eda.pcb_Document.zoomToBoardOutline();
  await new Promise(r => setTimeout(r, 650));
  const img = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tabId);
  if (img) screenshots[key] = await blobToB64(img);
}

try {
  await snap('pcb', [1, 2, 3, 4, 11, 12, 15, 16]);
  await snap('pcb_top', [1, 3, 11, 12]);
  await snap('pcb_bot', [2, 4, 11, 12]);
  await snap('pcb_l2_gnd', [15, 11, 12]);
  await snap('pcb_l3_pwr', [16, 11, 12]);
  // Restore full standard view
  await eda.pcb_Layer.setLayerVisible([1, 2, 3, 4, 5, 6, 11, 12, 15, 16], true);
  await new Promise(r => setTimeout(r, 400));
} catch (e) {
  screenshots.error = String(e && e.message || e);
}

let epro2B64 = null;
if (drcTotalErrors === 0) {
  const file = await eda.sys_FileManager.getProjectFile('Dyad_V1_Screen_v2', undefined, 'epro2');
  if (file) {
    epro2B64 = await blobToB64(file);
  }
}

return {
  board: 'Dyad_V1_Screen_v2',
  envelopeMm: [45.30, 35.80, 0.80],
  activeCopperLayers: activeSignalLayers.length,
  activeSignalLayers,
  stackup,
  imported,
  drcPassedStrict,
  drcErrorGroups: drcDetail.length,
  drcTotalErrors,
  drcDetail,
  comps: comps.length,
  topLayerCompsCount: topLayerComps.length,
  bottomLayerComps,
  pads: pads.length,
  trackSegments: lines.length,
  trackCountByLayer,
  minTrackWidthMil,
  maxTrackWidthMil,
  vias: vias.length,
  minViaDrillMil,
  minViaDiaMil,
  viaInPadCount,
  pours: pours.map(p => ({ net: p.getState_Net(), layer: p.getState_Layer() })),
  minCopperYByLayer: minYByLayer,
  minViaY,
  screenshots,
  epro2B64
};
