// Place Base_OptSub v2 (U1/U2 Bottom skin-facing, J1 FH34SRJ H=1.0mm + R1/R2/C1/C2/C3 Top)
// Draw full-span 0.97 x 7.52mm milled thermal isolation slot at X=[136..174], Y=[88..384] and dump exact live pads.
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

// 1. Outer 14.0 x 12.0 mm (551 x 472 mil) + Full-span 0.97 x 7.52 mm (38 x 296 mil) thermal isolation slot
const outerPoly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', 551, 0, 551, 472, 0, 472, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', 11, outerPoly, 6, false);
const slotPoly = eda.pcb_MathPolygon.createPolygon([136, 88, 'L', 174, 88, 174, 384, 136, 384, 136, 88]);
await eda.pcb_PrimitivePolyline.create('', 11, slotPoly, 6, false);

const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const byRef = {};
for (const c of comps) byRef[c.getState_Designator()] = c;
const moves = [
  { ref: 'U1', layer: 2, x: 276, y: 236, rotation: 0 },   // EM7028 exact (0,0)mm Bottom
  { ref: 'U2', layer: 2, x: 71,  y: 236, rotation: 0 },   // TMP117 exact (-5.2,0)mm Bottom
  { ref: 'J1', layer: 1, x: 380, y: 392, rotation: 180 }, // FH34SRJ H=1.0mm Top, cable entry facing +Y
  { ref: 'R1', layer: 1, x: 405, y: 230, rotation: 90 },  // R0=10R on LEDA
  { ref: 'R2', layer: 1, x: 320, y: 210, rotation: 0 },   // 0R LED1-LED2 jumper
  { ref: 'C1', layer: 1, x: 475, y: 195, rotation: 90 },  // 10uF 0603
  { ref: 'C2', layer: 1, x: 320, y: 120, rotation: 180 }, // 100nF 0402
  { ref: 'C3', layer: 1, x: 71,  y: 125, rotation: 270 }, // 100nF 0402 on TMP117 island
];
for (const m of moves) {
  await eda.pcb_PrimitiveComponent.modify(byRef[m.ref].getState_PrimitiveId(), {
    layer: m.layer, x: m.x, y: m.y, rotation: m.rotation
  });
}
await new Promise(r => setTimeout(r, 500));

const pads = await eda.pcb_PrimitivePad.getAll() || [];
return {
  pads: pads.map(p => ({
    num: p.getState_PadNumber(),
    net: p.getState_Net() || '',
    layer: p.getState_Layer(),
    x: +p.getState_X().toFixed(2),
    y: +p.getState_Y().toFixed(2),
    shape: p.getState_Pad ? p.getState_Pad() : null
  }))
};
