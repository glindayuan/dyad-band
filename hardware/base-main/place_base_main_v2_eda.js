// Apply exact mechanical-locked BoardOutline (31.0 x 20.0 mm, -X D8.60mm 0827 motor U-notch
// AND 4x M1.4 D2.90mm corner cutouts matching mechanical/params.json CPL-01 v1.2-Frozen!),
// apply verified 100% single-sided Top Layer placement (44 Top L1 + 2 Bot L2 bare test pads J5/J6),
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

// Helper to append circular arc points (inclusive of endpoints)
function pushArc(arr, cx, cy, r, aStartDeg, aEndDeg, steps) {
  for (let i = 0; i <= steps; i++) {
    const deg = aStartDeg + (aEndDeg - aStartDeg) * (i / steps);
    const rad = deg * Math.PI / 180;
    arr.push(+(cx + r * Math.cos(rad)).toFixed(2), +(cy + r * Math.sin(rad)).toFixed(2));
  }
}

// Exact CPL-01 v1.2-Frozen BoardOutline: 1220 x 787 mil + 4x M1.4 R=57.1 corner cutouts + -X R=169.3 U-notch!
const R_SCR = 57.1;
const pts = [50.4, 0, 'L', 1170.0, 0];
// 1. Bottom-Right M1.4 cutout centered (1185.0, 55.1): -105.2 deg -> -307.9 deg (through -180 deg inward)
pushArc(pts, 1185.0, 55.1, R_SCR, -105.2, -307.9, 10);
pts.push(1220, 100.2, 1220, 687.2);
// 2. Top-Right M1.4 cutout centered (1185.0, 732.3): -52.1 deg -> -253.3 deg (through -180 deg inward)
pushArc(pts, 1185.0, 732.3, R_SCR, -52.1, -253.3, 10);
pts.push(1168.6, 787, 51.8, 787);
// 3. Top-Left M1.4 cutout centered (35.4, 732.3): +73.3 deg -> -128.3 deg (through 0 deg inward)
pushArc(pts, 35.4, 732.3, R_SCR, 73.3, -128.3, 10);
pts.push(0, 687.5, 0, 563.0, 157.5, 563.0);
// 4. -X 0827 Motor semicircular U-notch centered (157.5, 393.7) R=169.3: +90 deg -> -90 deg
pushArc(pts, 157.5, 393.7, 169.3, 90, -90, 16);
pts.push(0, 224.4, 0, 99.9);
// 5. Bottom-Left M1.4 cutout centered (35.4, 55.1): +128.3 deg -> -74.8 deg (through 0 deg inward)
pushArc(pts, 35.4, 55.1, R_SCR, 128.3, -74.8, 10);
pts.push(50.4, 0);

const uPoly = eda.pcb_MathPolygon.createPolygon(pts);
await eda.pcb_PrimitivePolyline.create('', 11, uPoly, 6, false);

// Apply exact placement (44 on Layer 1 TOP, only J5 & J6 bare pads on Layer 2 BOT)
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
