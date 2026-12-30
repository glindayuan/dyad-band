// Fresh-session verification, stackup/keepout audit, multi-view PNG export & .epro2 export
// for Dyad_V1_Screen v1 (39.0 x 23.0 x 0.60 mm, 2-layer FR-4).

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
await new Promise(r => setTimeout(r, 1000));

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
await new Promise(r => setTimeout(r, 1200));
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

const minXByLayer = {};
let minTrackWidthMil = 9999;
let maxTrackWidthMil = 0;
for (const l of lines) {
  const k = l.getState_Layer();
  const lx = Math.min(l.getState_StartX(), l.getState_EndX());
  minXByLayer[k] = minXByLayer[k] === undefined ? lx : Math.min(minXByLayer[k], lx);
  const w = l.getState_LineWidth();
  if (w < minTrackWidthMil) minTrackWidthMil = w;
  if (w > maxTrackWidthMil) maxTrackWidthMil = w;
}
const minViaX = vias.length ? Math.min(...vias.map(v => v.getState_X())) : 9999;
const minViaDrillMil = vias.length ? Math.min(...vias.map(v => v.getState_HoleDiameter())) : 0;
const minViaDiaMil = vias.length ? Math.min(...vias.map(v => v.getState_Diameter())) : 0;
const bottomLayerComps = comps.filter(c => c.getState_Layer() === 2).map(c => c.getState_Designator()).sort();
const topLayerComps = comps.filter(c => c.getState_Layer() === 1).map(c => c.getState_Designator()).sort();

async function blobToB64(blob) {
  const buf = new Uint8Array(await blob.arrayBuffer());
  let bin = '';
  const CH = 0x8000;
  for (let i = 0; i < buf.length; i += CH) {
    bin += String.fromCharCode.apply(null, buf.subarray(i, i + CH));
  }
  return btoa(bin);
}

// Capture crisp all-layer, top-only, and bottom-only screenshots
const screenshots = {};
try {
  await eda.pcb_Document.zoomToBoardOutline();
  await new Promise(r => setTimeout(r, 800));
  const imgAll = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tabId);
  if (imgAll) screenshots.pcb = await blobToB64(imgAll);

  // Top layer preview (Top Copper=1, Top Silk=3, BoardOutline=11, MultiLayer=12)
  await eda.pcb_Layer.setLayerVisible([1, 3, 11, 12], true);
  await new Promise(r => setTimeout(r, 700));
  await eda.pcb_Document.zoomToBoardOutline();
  await new Promise(r => setTimeout(r, 600));
  const imgTop = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tabId);
  if (imgTop) screenshots.pcb_top = await blobToB64(imgTop);

  // Bottom layer preview (Bottom Copper=2, Bottom Silk=4, BoardOutline=11, MultiLayer=12)
  await eda.pcb_Layer.setLayerVisible([2, 4, 11, 12], true);
  await new Promise(r => setTimeout(r, 700));
  await eda.pcb_Document.zoomToBoardOutline();
  await new Promise(r => setTimeout(r, 600));
  const imgBot = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tabId);
  if (imgBot) screenshots.pcb_bot = await blobToB64(imgBot);

  // Restore standard visible layers (1,2,3,4,5,6,11,12)
  await eda.pcb_Layer.setLayerVisible([1, 2, 3, 4, 5, 6, 11, 12], true);
  await new Promise(r => setTimeout(r, 400));
} catch (e) {
  screenshots.error = String(e && e.message || e);
}

let epro2B64 = null;
if (drcTotalErrors === 0) {
  const file = await eda.sys_FileManager.getProjectFile('Dyad_V1_Screen_v1', undefined, 'epro2');
  if (file) {
    epro2B64 = await blobToB64(file);
  }
}

return {
  board: 'Dyad_V1_Screen_v1',
  sizeMm: [39.0, 23.0, 0.60],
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
  minTrackWidthMil,
  maxTrackWidthMil,
  vias: vias.length,
  minViaDrillMil,
  minViaDiaMil,
  pours: pours.map(p => ({ net: p.getState_Net(), layer: p.getState_Layer() })),
  minCopperXByLayer: minXByLayer,
  minViaX,
  screenshots,
  epro2B64
};
