// Apply updated U4/C5/R1 positions + full 4-layer routes + solid L15 GND plane (clear of +X BLE antenna)
// to SplitBand_V1_Base_Main and run JLCEDA Pro native strict PCB DRC!
const data = __args;

// 1. Update moved L2 components (U4 inside E73 pad-free center window, C5/R1 shifted -15 mil)
const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const byRef = {};
for (const c of comps) byRef[c.getState_Designator()] = c;
for (const [ref, cfg] of Object.entries(data.moves || {})) {
  const [layer, x, y, rot] = cfg;
  const c = byRef[ref];
  if (!c) throw new Error('Missing component: ' + ref);
  await eda.pcb_PrimitiveComponent.modify(c.getState_PrimitiveId(), { layer, x, y, rotation: rot });
}

// 2. Clear any prior tracks, vias, and pours (preserve verified U-shaped BOARD_OUTLINE & placements!)
const delAll = async (cls) => {
  const arr = await cls.getAll() || [];
  if (arr.length) await cls.delete(arr.map(x => x.getState_PrimitiveId()));
};
await delAll(eda.pcb_PrimitiveLine);
await delAll(eda.pcb_PrimitiveVia);
await delAll(eda.pcb_PrimitivePour);

// 3. Create ALL routed tracks (L1 TOP, L2 BOT, L16 INNER_2)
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

// 4. Create ALL standard JLCPCB 12/24 mil (0.3/0.6 mm) vias
let viaCount = 0;
for (const v of (data.via_list || [])) {
  await eda.pcb_PrimitiveVia.create(v.net, v.x, v.y, 12, 24);
  viaCount++;
}

// 5. Pour 100% solid unbroken L15 (INNER_1) GND plane strictly left of +X BLE antenna keepout (X in [18..988])
//    JLCEDA Pro automatically clips the pour to the U-shaped BoardOutline with full edge clearance!
const gndPoly = eda.pcb_MathPolygon.createPolygon(['R', 18, 769, 970, 751, 0, 0]);
const pour15 = await eda.pcb_PrimitivePour.create('GND', 15, gndPoly, 'solid', false, 'L15_SOLID_GND_PLANE', 5, 10, false);
if (pour15) {
  const border = await eda.pcb_PrimitivePour.get(pour15.getState_PrimitiveId());
  if (border && typeof border.rebuildCopperRegion === 'function') {
    await border.rebuildCopperRegion();
  }
}

await new Promise(r => setTimeout(r, 1200));

// 6. Run JLCEDA Pro native strict PCB DRC!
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

// Also dump updated live pads for record
const pads = await eda.pcb_PrimitivePad.getAll() || [];
return {
  segCount,
  viaCount,
  padCount: pads.length,
  drcPassed,
  totalDrc,
  drcSummary
};
