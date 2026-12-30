// Apply exact L-shaped 4-layer BoardOutline (45.30 x 35.80 mm = 1783.46 x 1409.45 mil),
// 3x revised M1.4 NPTH mounting holes ((+21.0,+16.5), (-5.2,+16.5), (-13.2,+11.8) mm),
// set 4 copper layers, place Bottom L4 (ONLY U1, SW1, ENC1) and Top L1 (all 70 remaining
// fine-pitch ICs & 0603 passives), and dump exact live pad coordinates for the 4-layer router!
const { place, holes } = __CLI__.args;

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
await new Promise(r => setTimeout(r, 900));

await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
await new Promise(r => setTimeout(r, 600));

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
// Remove any previously added free NPTH mounting holes
const existingPads = await eda.pcb_PrimitivePad.getAll() || [];
const freeHoleIds = existingPads
  .filter(p => !(p.getState_ParentId && p.getState_ParentId()) && p.getState_Layer() === 12)
  .map(p => p.getState_PrimitiveId());
if (freeHoleIds.length) await eda.pcb_PrimitivePad.delete(freeHoleIds);

// Exact L-shaped BoardOutline (Origin (-22.80, -18.00) mm -> (0, 0) mil):
//   -X main wing: X in [-22.80, -4.40] mm = [0.00, 724.41] mil, Y in [-18.00, +17.80] mm = [0.00, 1409.45] mil
//   +Y bridge:    X in [-4.40, +22.50] mm = [724.41, 1783.46] mil, Y in [+15.00, +17.80] mm = [1299.21, 1409.45] mil
const outlinePoly = eda.pcb_MathPolygon.createPolygon([
  0.00, 0.00, 'L',
  724.41, 0.00,
  724.41, 1299.21,
  1783.46, 1299.21,
  1783.46, 1409.45,
  0.00, 1409.45,
  0.00, 0.00,
]);
await eda.pcb_PrimitivePolyline.create('', 11, outlinePoly, 6, false);

// Create 3 revised M1.4 NPTH mounting holes (Ø1.50 mm = 59.1 mil, metallization=false)
for (const h of (holes || [])) {
  const d = h.drillMil || 59.1;
  await eda.pcb_PrimitivePad.create(
    12, h.name, h.x, h.y, 0,
    ['ELLIPSE', d, d], '', ['ROUND', d], 0, 0, 0, false, 0
  );
}

const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const byRef = {};
for (const c of comps) byRef[c.getState_Designator()] = c;

let moved = 0;
for (const [ref, cfg] of Object.entries(place)) {
  const [layer, x, y, rot] = cfg;
  const c = byRef[ref];
  if (!c) throw new Error('Missing PCB component: ' + ref);
  await eda.pcb_PrimitiveComponent.modify(c.getState_PrimitiveId(), {
    layer, x, y, rotation: rot
  });
  moved++;
}
await new Promise(r => setTimeout(r, 900));
await eda.pcb_Document.save();
await new Promise(r => setTimeout(r, 700));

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
  shape: p.getState_Pad(),
  hole: p.getState_Hole ? p.getState_Hole() : null
}));

const compSummary = compsAfter.map(c => ({
  ref: c.getState_Designator(),
  layer: c.getState_Layer(),
  x: +(c.getState_X()).toFixed(2),
  y: +(c.getState_Y()).toFixed(2),
  rot: c.getState_Rotation()
})).sort((a, b) => a.ref.localeCompare(b.ref));

// Run native JLCEDA Pro DRC right after placement to guarantee ZERO pad-pad,
// pad-slot, pad-hole, or pad-outline clearance errors before routing!
const drcRaw = await eda.pcb_Drc.check(true, false, true) || [];
const nonConnDrc = drcRaw
  .filter(g => !/connect|未连接|飞线/i.test(g.name || ''))
  .map(g => ({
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
const nonConnDrcCount = nonConnDrc.reduce((a, b) => a + (b.count || 0), 0);

return {
  imported, moved, compCount: compSummary.length, padCount: pads.length,
  nonConnDrcCount, nonConnDrc, compSummary, pads
};
