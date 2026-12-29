// Remove redundant NRESET via (972, 705) and its two short stubs, reroute L16 [900,702]->[945,702]->[945,720]
// directly into the existing NRESET via (945, 720), opening a 43-mil wide solid copper bridge on L15 to GND via (975, 735)!
const vias = await eda.pcb_PrimitiveVia.getAll() || [];
let delVias = 0;
for (const v of vias) {
  if (v.getState_Net() === 'NRESET' && Math.abs(v.getState_X() - 972) < 1 && Math.abs(v.getState_Y() - 705) < 1) {
    await eda.pcb_PrimitiveVia.delete(v.getState_PrimitiveId());
    delVias++;
  }
}

const lines = await eda.pcb_PrimitiveLine.getAll() || [];
let delLines = 0;
for (const l of lines) {
  if (l.getState_Net() !== 'NRESET') continue;
  const x1 = l.getState_StartX(), y1 = l.getState_StartY();
  const x2 = l.getState_EndX(), y2 = l.getState_EndY();
  const ly = l.getState_Layer();
  // Delete L16 [900,702]->[972,702] and [972,702]->[972,705], and L1 [972,705]->[963,705]->[954,708.5]
  const isOldL16 = (ly === 16 && ((Math.abs(y1 - 702) < 1 && Math.abs(y2 - 702) < 1 && Math.max(x1, x2) > 950) || (Math.abs(x1 - 972) < 1 && Math.abs(x2 - 972) < 1)));
  const isOldL1 = (ly === 1 && Math.max(x1, x2) >= 962 && Math.min(y1, y2) >= 704 && Math.max(y1, y2) <= 710);
  if (isOldL16 || isOldL1) {
    await eda.pcb_PrimitiveLine.delete(l.getState_PrimitiveId());
    delLines++;
  }
}

// Create clean L16 segments [900, 702] -> [945, 702] -> [945, 720] directly into existing NRESET via (945, 720)
await eda.pcb_PrimitiveLine.create('NRESET', 16, 900.0, 702.0, 945.0, 702.0, 4.5, false);
await eda.pcb_PrimitiveLine.create('NRESET', 16, 945.0, 702.0, 945.0, 720.0, 4.5, false);

// Rebuild L15 solid GND plane!
const pours = await eda.pcb_PrimitivePour.getAll() || [];
for (const p of pours) {
  const border = await eda.pcb_PrimitivePour.get(p.getState_PrimitiveId());
  if (border && typeof border.rebuildCopperRegion === 'function') {
    await border.rebuildCopperRegion();
  }
}
await new Promise(r => setTimeout(r, 1500));

const drcPassed = await eda.pcb_Drc.check(true, false, false);
const drcRaw = await eda.pcb_Drc.check(true, false, true);
const drcSummary = (drcRaw || []).map(g => ({
  name: g.name,
  count: g.count,
  items: (g.list || []).flatMap(s => (s.list || []).slice(0, 20).map(e => ({
    sub: s.name,
    o1: e.obj1 && e.obj1.suffix,
    o2: e.obj2 && e.obj2.suffix,
    pos: e.pos,
    param: e.explanation && e.explanation.param
  })))
}));
const totalDrc = drcSummary.reduce((a, b) => a + (b.count || 0), 0);
return { delVias, delLines, drcPassed, totalDrc, drcSummary };
