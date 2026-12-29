await eda.dmt_Project.waitForReady(undefined, 60000);
let pcbs = [];
for (let t = 0; t < 40; t++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo() || [];
  if (pcbs.length) break;
  await new Promise(r => setTimeout(r, 500));
}
const tabId = await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000);
await new Promise(r => setTimeout(r, 800));

const imported = await eda.pcb_Document.importChanges(undefined, true);
await new Promise(r => setTimeout(r, 1000));

const pours = await eda.pcb_PrimitivePour.getAll() || [];
for (const p of pours) {
  const b = await eda.pcb_PrimitivePour.get(p.getState_PrimitiveId());
  if (b && typeof b.rebuildCopperRegion === "function") await b.rebuildCopperRegion();
}
await new Promise(r => setTimeout(r, 1200));
await eda.pcb_Document.save();
await new Promise(r => setTimeout(r, 800));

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
const maxXByLayer = {};
for (const l of lines) {
  const k = l.getState_Layer();
  maxXByLayer[k] = Math.max(maxXByLayer[k] || 0, l.getState_StartX(), l.getState_EndX());
}
const maxViaX = Math.max(0, ...vias.map(v => v.getState_X()));
const bottomLayerComps = comps.filter(c => c.getState_Layer() === 2).map(c => c.getState_Designator()).sort();

let epro2B64 = null;
if (drcTotalErrors === 0) {
  const file = await eda.sys_FileManager.getProjectFile("Dyad_V1_Base_Main_v3", undefined, "epro2");
  if (file) {
    epro2B64 = await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
      reader.readAsDataURL(file);
    });
  }
}

return {
  board: "Dyad_V1_Base_Main_v3",
  sizeMm: [25.0, 21.0, 0.80],
  imported,
  drcPassedStrict,
  drcErrorGroups: drcDetail.length,
  drcTotalErrors,
  drcDetail,
  comps: comps.length,
  bottomLayerComps,
  pads: pads.length,
  trackSegments: lines.length,
  vias: vias.length,
  pours: pours.map(p => ({ net: p.getState_Net(), layer: p.getState_Layer() })),
  maxCopperXByLayer: maxXByLayer,
  maxViaX,
  epro2B64
};
