// Pour solid L2 GND plane on SplitBand_V1_ChargeDock (80 x 26 mm = 3150 x 1024 mil)
// and run JLCEDA Pro native strict PCB DRC!
const delPours = await eda.pcb_PrimitivePour.getAll() || [];
if (delPours.length) await eda.pcb_PrimitivePour.delete(delPours.map(p => p.getState_PrimitiveId()));

const poly = eda.pcb_MathPolygon.createPolygon(['R', 20, 1004, 3110, 984, 0, 0]);
const pour = await eda.pcb_PrimitivePour.create('GND', 2, poly, 'solid', false, 'L2_DOCK_GND_PLANE', 6, 10, false);
if (pour) {
  const border = await eda.pcb_PrimitivePour.get(pour.getState_PrimitiveId());
  if (border && typeof border.rebuildCopperRegion === 'function') {
    await border.rebuildCopperRegion();
  }
}
await new Promise(r => setTimeout(r, 1000));

const drcPassed = await eda.pcb_Drc.check(true, false, false);
const drcRaw = await eda.pcb_Drc.check(true, false, true);
const drcSummary = (drcRaw || []).map(g => ({
  name: g.name,
  count: g.count,
  items: (g.list || []).flatMap(s => (s.list || []).slice(0, 15).map(e => ({
    sub: s.name,
    o1: e.obj1 && e.obj1.suffix,
    o2: e.obj2 && e.obj2.suffix,
    pos: e.pos,
    param: e.explanation && e.explanation.param
  })))
}));
const totalDrc = drcSummary.reduce((a, b) => a + (b.count || 0), 0);
return { drcPassed, totalDrc, drcSummary };
