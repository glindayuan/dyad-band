// Step 1: Apply exact U-shaped BoardOutline + verified 46-footprint 2-sided placement to SplitBand_V1_Base_Main
// and export live pad coordinates for deterministic 4-layer A* routing!
const PLACE = __args.place;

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

// LOOPO-style U-shaped BoardOutline: 31.0 x 20.0mm (1220 x 787 mil), -X Ø8.60mm semicircular motor cutout
const cx = 157.5, cy = 393.7, r = 169.3;
const pts = [0, 0, 'L', 1220, 0, 1220, 787, 0, 787, 0, +(cy + r).toFixed(2), cx, +(cy + r).toFixed(2)];
for (let i = 1; i <= 16; i++) {
  const ang = Math.PI / 2 - (Math.PI * i) / 16;
  pts.push(+(cx + r * Math.cos(ang)).toFixed(2), +(cy + r * Math.sin(ang)).toFixed(2));
}
pts.push(0, +(cy - r).toFixed(2), 0, 0);
const uPoly = eda.pcb_MathPolygon.createPolygon(pts);
await eda.pcb_PrimitivePolyline.create('', 11, uPoly, 6, false);

const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const byRef = {};
for (const c of comps) byRef[c.getState_Designator()] = c;

for (const [ref, cfg] of Object.entries(PLACE)) {
  const [layer, x, y, rot] = cfg;
  const c = byRef[ref];
  if (!c) throw new Error('Missing component: ' + ref);
  await eda.pcb_PrimitiveComponent.modify(c.getState_PrimitiveId(), { layer, x, y, rotation: rot });
}
await new Promise(r => setTimeout(r, 600));

// Dump ALL live pads with exact coordinates & pad dimensions!
const pads = await eda.pcb_PrimitivePad.getAll() || [];
const padList = pads.map(p => {
  let shape = null;
  try { shape = p.getState_Pad && p.getState_Pad(); } catch (e) {}
  return {
    id: p.getState_PrimitiveId(),
    num: p.getState_PadNumber(),
    net: p.getState_Net() || '',
    layer: p.getState_Layer(),
    x: +p.getState_X().toFixed(2),
    y: +p.getState_Y().toFixed(2),
    rot: p.getState_Rotation ? p.getState_Rotation() : 0,
    shape: shape
  };
});

// Quick pre-routing placement DRC check (only clearance/physical, ignoring Connection Error)
const drc = await eda.pcb_Drc.check(true, false, true);
const nonConn = (drc || []).filter(g => g.name !== 'Connection Error').map(g => ({
  name: g.name, count: g.count,
  items: (g.list || []).flatMap(s => (s.list || []).slice(0, 15).map(e => ({ sub: s.name, o1: e.obj1 && e.obj1.suffix, o2: e.obj2 && e.obj2.suffix, pos: e.pos, param: e.explanation && e.explanation.param })))
}));

return { placed: Object.keys(PLACE).length, padCount: padList.length, nonConnDrc: nonConn, pads: padList };
