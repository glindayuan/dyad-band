// Headless invoke script for Dyad_V1_Screen v1 (39.0 x 23.0 x 0.60 mm, 2-layer HASL):
// 1) Open PCB1, confirm 2 copper layers, preserve strict JLCEDA Pro 2-layer factory DRC rules
//    (min track >= 6 mil, min clearance >= 6 mil, min via >= 12/24 mil [0.30/0.60 mm] JLCPCB 2L free!)
// 2) Apply verified 0-violation 2-layer routes & 12/24 mil vias
// 3) Pour solid GND planes on BOTH L1 (Top) & L2 (Bottom) strictly outside -X BLE antenna keepout
//    (X in [272..1517], Y in [18..887] -> zero copper in X <= 265 mil [-X 6.73mm antenna zone]!)
// 4) Save PCB, run native strict JLCEDA Pro DRC (eda.pcb_Drc.check(true, false, true)),
//    verify antenna keepout & bottom-layer component list (ONLY U1!),
//    and export Dyad_V1_Screen_v1.epro2 (base64) when drcTotalErrors === 0!
const data = __CLI__.args;

await eda.dmt_Project.waitForReady(undefined, 60000);
let pcbs = [];
for (let t = 0; t < 40; t++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo() || [];
  if (pcbs.length) break;
  await new Promise(r => setTimeout(r, 500));
}
if (!pcbs.length) throw new Error('No PCB found');
const tabId = await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000);
await new Promise(r => setTimeout(r, 900));

const imported = await eda.pcb_Document.importChanges(undefined, true);
await new Promise(r => setTimeout(r, 800));

const set2L = await eda.pcb_Layer.setTheNumberOfCopperLayers(2);
await new Promise(r => setTimeout(r, 600));
const signalLayers = (await eda.pcb_Layer.getAllLayers() || []).filter(l => l.type === 'SIGNAL').length;

// Delete previous tracks, vias, pours
const delAll = async (cls) => {
  const arr = await cls.getAll() || [];
  if (arr.length) await cls.delete(arr.map(x => x.getState_PrimitiveId()));
};
await delAll(eda.pcb_PrimitiveLine);
await delAll(eda.pcb_PrimitiveVia);
await delAll(eda.pcb_PrimitivePour);

// Create all verified 2-layer tracks
let segCount = 0;
for (const trk of (data.tracks || [])) {
  const pts = trk.points;
  for (let i = 1; i < pts.length; i++) {
    const [x1, y1] = pts[i - 1];
    const [x2, y2] = pts[i];
    if (Math.hypot(x2 - x1, y2 - y1) < 0.05) continue;
    await eda.pcb_PrimitiveLine.create(trk.net, trk.layer, x1, y1, x2, y2, trk.width, false);
    segCount++;
  }
}

// Create all 12/24 mil (0.30/0.60 mm) JLCPCB 2-layer free standard vias
let viaCount = 0;
for (const v of (data.via_list || [])) {
  const drill = v.drill || 12;
  const dia = v.dia || 24;
  await eda.pcb_PrimitiveVia.create(v.net, v.x, v.y, drill, dia);
  viaCount++;
}

// Pour solid GND copper on L1 (Top) & L2 (Bottom) strictly right of -X BLE antenna keepout (X >= 272 mil!)
// Rectangle: ['R', x, yTop, width, height, rot, r] -> X in [272 .. 1517], Y in [18 .. 887]
const pourRect = eda.pcb_MathPolygon.createPolygon(['R', 272, 887, 1245, 869, 0, 0]);
for (const [layerId, name] of [[1, 'L1_TOP_GND_POUR'], [2, 'L2_BOT_GND_POUR']]) {
  const p = await eda.pcb_PrimitivePour.create('GND', layerId, pourRect, 'solid', false, name, 8, 10, false);
  if (p) {
    const border = await eda.pcb_PrimitivePour.get(p.getState_PrimitiveId());
    if (border && typeof border.rebuildCopperRegion === 'function') {
      await border.rebuildCopperRegion();
    }
  }
}

await new Promise(r => setTimeout(r, 1500));
await eda.pcb_Document.save();
await new Promise(r => setTimeout(r, 1000));

// Strict native JLCEDA Pro PCB DRC
const drcPassedStrict = await eda.pcb_Drc.check(true, false, false);
const drcRaw = await eda.pcb_Drc.check(true, false, true);
const drcDetail = (drcRaw || []).map(g => ({
  name: g.name,
  count: g.count,
  items: (g.list || []).flatMap(s => (s.list || []).slice(0, 30).map(e => ({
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
const pours = await eda.pcb_PrimitivePour.getAll() || [];

const minXByLayer = {};
for (const l of lines) {
  const k = l.getState_Layer();
  const lx = Math.min(l.getState_StartX(), l.getState_EndX());
  minXByLayer[k] = minXByLayer[k] === undefined ? lx : Math.min(minXByLayer[k], lx);
}
const minViaX = vias.length ? Math.min(...vias.map(v => v.getState_X())) : 9999;
const bottomComps = comps.filter(c => c.getState_Layer() === 2).map(c => c.getState_Designator()).sort();
const topComps = comps.filter(c => c.getState_Layer() === 1).map(c => c.getState_Designator()).sort();

let epro2B64 = null;
if (drcTotalErrors === 0) {
  const file = await eda.sys_FileManager.getProjectFile('Dyad_V1_Screen_v1', undefined, 'epro2');
  if (file) {
    epro2B64 = await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
      reader.readAsDataURL(file);
    });
  }
}

return {
  board: 'Dyad_V1_Screen_v1',
  sizeMm: [39.0, 23.0, 0.60],
  signalLayers,
  imported,
  set2L,
  drcPassedStrict,
  drcErrorGroups: drcDetail.length,
  drcTotalErrors,
  drcDetail,
  comps: comps.length,
  topLayerCompsCount: topComps.length,
  bottomLayerComps: bottomComps,
  pads: pads.length,
  trackSegments: lines.length,
  vias: vias.length,
  pours: pours.map(p => ({ net: p.getState_Net(), layer: p.getState_Layer() })),
  minCopperXByLayer: minXByLayer,
  minViaX,
  epro2B64
};
