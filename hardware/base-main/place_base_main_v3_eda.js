// Apply exact CPL-01 v2.0-Frozen BoardOutline (25.0 x 21.0 mm = 984.25 x 826.77 mil, Plan 1B):
//   - Left two corners X in [-5.20, +1.80] 100% UNCUT, ZERO U-notch!
//   - 4x M1.4 edge circular cutouts (R=1.45mm = 57.09 mil) at (+3.50,+/-9.50) & (+18.00,+/-9.50)
// Apply verified 100% Top Single-Sided SMT placement (43 Top L1 + 3 Bot L2 flat 0.00mm bare-copper pads J5/J6/J4),
// and dump exact live pad coordinates for the 4-layer Pathfinder router!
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

function pushArc(arr, cx, cy, r, aStartDeg, aEndDeg, steps) {
  for (let i = 0; i <= steps; i++) {
    const deg = aStartDeg + (aEndDeg - aStartDeg) * (i / steps);
    const rad = deg * Math.PI / 180;
    arr.push(+(cx + r * Math.cos(rad)).toFixed(2), +(cy + r * Math.sin(rad)).toFixed(2));
  }
}

// Exact CPL-01 v2.0-Frozen BoardOutline matching mechanical/exports/dxf/base_main_pcb_outline.dxf to 0.001mm!
const BW = 984.25, BH = 826.77, R_SCR = 57.09;
const pts = [0, 0, 'L', 0, BH, 301.18, BH];
// 1. Top-Left-Mid M1.4 arc centered (342.52, 787.40) curving INWARD downward (+136.40 -> +403.60 deg)
pushArc(pts, 342.52, 787.40, R_SCR, 136.397, 403.603, 14);
pts.push(872.05, BH);
// 2. Top-Right M1.4 arc centered (913.39, 787.40) curving INWARD downward (+136.40 -> +403.60 deg)
pushArc(pts, 913.39, 787.40, R_SCR, 136.397, 403.603, 14);
pts.push(BW, BH, BW, 0, 954.72, 0);
// 3. Bot-Right M1.4 arc centered (913.39, 39.37) curving INWARD upward (-43.60 -> +223.60 deg)
pushArc(pts, 913.39, 39.37, R_SCR, -43.603, 223.603, 14);
pts.push(383.86, 0);
// 4. Bot-Left-Mid M1.4 arc centered (342.52, 39.37) curving INWARD upward (-43.60 -> +223.60 deg)
pushArc(pts, 342.52, 39.37, R_SCR, -43.603, 223.603, 14);
pts.push(0, 0);

const outlinePoly = eda.pcb_MathPolygon.createPolygon(pts);
await eda.pcb_PrimitivePolyline.create('', 11, outlinePoly, 6, false);

// Apply exact placement
const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const byRef = {};
for (const c of comps) byRef[c.getState_Designator()] = c;

let moved = 0;
for (const [ref, cfg] of Object.entries(PLACE)) {
  const [layer, x, y, rot] = cfg;
  const c = byRef[ref];
  if (!c) throw new Error('Missing component in PCB: ' + ref);
  await eda.pcb_PrimitiveComponent.modify(c.getState_PrimitiveId(), {
    layer, x, y, rotation: rot
  });
  moved++;
}
await new Promise(r => setTimeout(r, 800));

// Dump exact live pad coordinates after placement
const padsRaw = await eda.pcb_PrimitivePad.getAll() || [];
const pads = padsRaw.map(p => ({
  id: p.getState_PrimitiveId(),
  num: p.getState_PadNumber(),
  net: p.getState_Net() || '',
  layer: p.getState_Layer(),
  x: +(p.getState_X()).toFixed(2),
  y: +(p.getState_Y()).toFixed(2),
  rot: p.getState_Rotation() || 0,
  shape: p.getState_Pad()
}));

return { moved, padCount: pads.length, pads };
