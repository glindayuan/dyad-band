// Clean 0-DRC PCB finisher for SplitBand_V1_Base_OptSub (14.0 x 12.0 mm, 2-layer, skin-facing bottom optical sensors)
// 1. Delete ALL prior tracks, vias, pours, AND any prior inner BoardOutline slots (preserving only outer 551x472 rectangle)
const oldLines = await eda.pcb_PrimitiveLine.getAll() || [];
if (oldLines.length) await eda.pcb_PrimitiveLine.delete(oldLines.map(x => x.getState_PrimitiveId()));
const oldVias = await eda.pcb_PrimitiveVia.getAll() || [];
if (oldVias.length) await eda.pcb_PrimitiveVia.delete(oldVias.map(x => x.getState_PrimitiveId()));
const oldPours = await eda.pcb_PrimitivePour.getAll() || [];
if (oldPours.length) await eda.pcb_PrimitivePour.delete(oldPours.map(x => x.getState_PrimitiveId()));

const allPolys = await eda.pcb_PrimitivePolyline.getAll() || [];
let deletedSlots = 0;
for (const p of allPolys) {
  if (p.getState_Layer() !== 11) continue;
  const src = p.getState_Polygon && p.getState_Polygon().getSource ? p.getState_Polygon().getSource() : [];
  const nums = src.filter(v => typeof v === 'number');
  const maxVal = nums.length ? Math.max(...nums) : 9999;
  if (maxVal < 450) {
    await eda.pcb_PrimitivePolyline.delete(p.getState_PrimitiveId());
    deletedSlots++;
  }
}

// 2. Mechanical-locked placement:
//    U1 (EM7028) at (0,0)mm = (276, 236)mil Bottom (skin-facing)
//    U2 (TMP117) at (-5.1mm, 0) = (74, 236)mil Bottom (skin-facing)
//    J1 (AFC07-S08FCC-00) at (368, 382)mil Top (mainboard-facing)
const comps = await eda.pcb_PrimitiveComponent.getAll();
const byRef = {};
for (const c of comps) byRef[c.getState_Designator()] = c;

const moves = [
  { ref: 'U1', layer: 2, x: 276, y: 236, rotation: 0 },
  { ref: 'U2', layer: 2, x: 74,  y: 236, rotation: 0 },
  { ref: 'J1', layer: 1, x: 368, y: 382, rotation: 0 },
  { ref: 'C1', layer: 1, x: 435, y: 215, rotation: 90 },
  { ref: 'C2', layer: 1, x: 345, y: 140, rotation: 0 },
  { ref: 'C3', layer: 1, x: 74,  y: 110, rotation: 0 },
];
for (const m of moves) {
  await eda.pcb_PrimitiveComponent.modify(byRef[m.ref].getState_PrimitiveId(), {
    layer: m.layer, x: m.x, y: m.y, rotation: m.rotation
  });
}

// 3. Draw ONE clean 0.8 x 5.0 mm milled thermal isolation slot on BoardOutline (layer 11):
//    X in [154, 184], Y in [120, 315] -> >= 25mil clearance to U2, U1, and J1!
const slotPoly = eda.pcb_MathPolygon.createPolygon([
  154, 120, 'L', 184, 120, 184, 315, 154, 315, 154, 120
]);
const slotPrim = await eda.pcb_PrimitivePolyline.create('', 11, slotPoly, 6, false);
await new Promise((r) => setTimeout(r, 600));

// 4. Native auto-routing of ALL nets
const routeOk = await eda.pcb_Document.autoRouting();
await new Promise((r) => setTimeout(r, 800));

// 5. Pour GND copper plane ONLY on EM7028/FPC side (X=200..536, Y=18..454) preserving thermal isolation
const pourRect = eda.pcb_MathPolygon.createPolygon(['R', 200, 454, 336, 436, 0, 0]);
const pours = [];
for (const lyr of [1, 2]) {
  const p = await eda.pcb_PrimitivePour.create('GND', lyr, pourRect, 'solid', false, 'GND_OPT_POUR', 5, 10, false);
  const id = p && p.getState_PrimitiveId && p.getState_PrimitiveId();
  await new Promise((r) => setTimeout(r, 500));
  const border = id ? await eda.pcb_PrimitivePour.get(id) : null;
  const poured = border && border.rebuildCopperRegion ? await border.rebuildCopperRegion() : null;
  pours.push({ lyr, id, filled: !!poured });
}
await new Promise((r) => setTimeout(r, 800));

// 6. Strict Native JLCEDA Pro PCB DRC
const drcPassed = await eda.pcb_Drc.check(true, false, false);
const drcVerbose = await eda.pcb_Drc.check(true, false, true);
const lines = await eda.pcb_PrimitiveLine.getAll() || [];
const vias = await eda.pcb_PrimitiveVia.getAll() || [];

return {
  deletedSlots,
  slotId: slotPrim ? slotPrim.getState_PrimitiveId() : null,
  routeOk,
  pours,
  tracks: lines.length,
  vias: vias.length,
  drcPassed,
  drcItems: (drcVerbose || []).flatMap(g => (g.list || []).flatMap(s => (s.list || []).map(e => ({
    cat: g.name, sub: s.name, obj1: e.obj1 && e.obj1.suffix, obj2: e.obj2 && e.obj2.suffix, param: e.explanation && e.explanation.param
  }))))
};
