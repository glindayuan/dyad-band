// Apply exact 39.0 x 23.0 mm (1535.43 x 905.51 mil) rectangular BoardOutline
// matching mechanical/exports/dxf/screen_pcb_outline.dxf to 0.001mm,
// set 2 copper layers, place U1 (SF32LB52-MOD) on Bottom L2 at center_xy=(-5.2, 0.0)mm
// with BLE antenna facing -X and all 29 remaining parts on Top L1 (100% 0603 passives),
// and dump exact live pad coordinates for the 2-layer Pathfinder router!
const PLACE = __CLI__.args.place;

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

// Sync netlist from our finalized A2 schematic (including U1A + U1B full 68-pin mapping!)
const imported = await eda.pcb_Document.importChanges(undefined, true);
await new Promise(r => setTimeout(r, 800));

// Ensure 2 copper layers
await eda.pcb_Layer.setTheNumberOfCopperLayers(2);
await new Promise(r => setTimeout(r, 500));

const delAll = async (cls) => {
  const arr = await cls.getAll() || [];
  if (arr.length) await cls.delete(arr.map(x => x.getState_PrimitiveId()));
};
await delAll(eda.pcb_PrimitiveLine);
await delAll(eda.pcb_PrimitiveVia);
await delAll(eda.pcb_PrimitivePour);
const allPolys = await eda.pcb_PrimitivePolyline.getAll() || [];
for (const p of allPolys) {
  if (p.getState_Layer() === 11) await eda.pcb_PrimitivePolyline.delete(p.getState_PrimitiveId());
}

// Exact 39.00 x 23.00 mm = 1535.43 x 905.51 mil BoardOutline (screen_pcb_outline.dxf)
const BW = 1535.43, BH = 905.51;
const outlinePoly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', BW, 0, BW, BH, 0, BH, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', 11, outlinePoly, 6, false);

const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const byRef = {};
for (const c of comps) byRef[c.getState_Designator()] = c;

let moved = 0;
for (const [ref, cfg] of Object.entries(PLACE)) {
  const [layer, x, y, rot] = cfg;
  const c = byRef[ref];
  if (!c) throw new Error('Missing PCB component: ' + ref);
  await eda.pcb_PrimitiveComponent.modify(c.getState_PrimitiveId(), {
    layer, x, y, rotation: rot
  });
  moved++;
}
await new Promise(r => setTimeout(r, 800));
await eda.pcb_Document.save();
await new Promise(r => setTimeout(r, 600));

// Dump live pad coordinates & component list
const padsRaw = await eda.pcb_PrimitivePad.getAll() || [];
const compsAfter = await eda.pcb_PrimitiveComponent.getAll() || [];
const compById = {};
for (const c of compsAfter) compById[c.getState_PrimitiveId()] = c.getState_Designator();

const pads = padsRaw.map(p => ({
  id: p.getState_PrimitiveId(),
  comp: (p.getState_ParentId && compById[p.getState_ParentId()]) || '',
  num: p.getState_PadNumber(),
  net: p.getState_Net() || '',
  layer: p.getState_Layer(),
  x: +(p.getState_X()).toFixed(2),
  y: +(p.getState_Y()).toFixed(2),
  rot: p.getState_Rotation() || 0,
  shape: p.getState_Pad()
}));

const compSummary = compsAfter.map(c => ({
  ref: c.getState_Designator(),
  layer: c.getState_Layer(),
  x: +(c.getState_X()).toFixed(2),
  y: +(c.getState_Y()).toFixed(2),
  rot: c.getState_Rotation()
})).sort((a, b) => a.ref.localeCompare(b.ref));

return { imported, moved, compCount: compSummary.length, padCount: pads.length, compSummary, pads };
