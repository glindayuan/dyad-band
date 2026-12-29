// Verified 0-DRC planar router & selective GND pour for Dyad_V1_Base_OptSub v2 (14.0 x 12.0 mm, 2-layer ENIG)
// FH34SRJ-8S-0.5SH(50) (C88372, H=1.0mm dual-contact) + EM7028 + R1(10R)/R2(0R) + TMP117 + 0.91x7.21mm thermal slot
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

// 1. BoardOutline + 0.91x7.21mm milled thermal isolation slot
const outerPoly = eda.pcb_MathPolygon.createPolygon([0, 0, 'L', 551, 0, 551, 472, 0, 472, 0, 0]);
await eda.pcb_PrimitivePolyline.create('', 11, outerPoly, 6, false);
const slotPoly = eda.pcb_MathPolygon.createPolygon([148, 94, 'L', 184, 94, 184, 378, 148, 378, 148, 94]);
await eda.pcb_PrimitivePolyline.create('', 11, slotPoly, 6, false);

// 2. Mechanical-locked placement
const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const byRef = {};
for (const c of comps) byRef[c.getState_Designator()] = c;
const moves = [{"ref": "U1", "layer": 2, "x": 276, "y": 236, "rotation": 0}, {"ref": "U2", "layer": 2, "x": 71, "y": 236, "rotation": 0}, {"ref": "J1", "layer": 1, "x": 380, "y": 392, "rotation": 180}, {"ref": "R1", "layer": 1, "x": 420, "y": 228, "rotation": 90}, {"ref": "R2", "layer": 1, "x": 314, "y": 126, "rotation": 0}, {"ref": "C1", "layer": 1, "x": 475, "y": 195, "rotation": 90}, {"ref": "C2", "layer": 1, "x": 260, "y": 236, "rotation": 0}, {"ref": "C3", "layer": 1, "x": 71, "y": 125, "rotation": 270}];
for (const m of moves) {
  await eda.pcb_PrimitiveComponent.modify(byRef[m.ref].getState_PrimitiveId(), {
    layer: m.layer, x: m.x, y: m.y, rotation: m.rotation
  });
}
await new Promise(r => setTimeout(r, 400));

// 3. Vias (12/24 mil JLCPCB standard)
const vias = [["EM_LED1", 295.1, 168.0], ["EM_LED2", 333.3, 168.0], ["EM_LEDA", 386.0, 263.6], ["OPT_INT", 446.0, 296.0], ["I2C1_SCL", 409.5, 296.0], ["I2C1_SCL", 232.0, 412.0], ["I2C1_SCL", 30.5, 168.0], ["I2C1_SDA", 362.0, 78.0], ["VDD_3V3", 208.0, 314.0], ["VDD_3V3", 111.5, 304.0], ["GND", 295.1, 304.0], ["GND", 71.0, 62.0]];
for (const [net, x, y] of vias) {
  await eda.pcb_PrimitiveVia.create(net, x, y, 12, 24);
}

// 4. Planar 0-crossing routes
const routes = [["EM_LED1", 1, 8, [[295.0, 126.0], [295.1, 168.0]]], ["EM_LED1", 2, 8, [[295.1, 168.0], [295.1, 208.4]]], ["EM_LED2", 1, 8, [[333.0, 126.0], [333.3, 168.0]]], ["EM_LED2", 2, 8, [[333.3, 168.0], [333.3, 208.4]]], ["EM_LEDA", 1, 8, [[420.0, 247.0], [402.0, 247.0], [386.0, 263.6]]], ["EM_LEDA", 2, 8, [[386.0, 263.6], [333.3, 263.6]]], ["OPT_INT", 1, 6, [[429.2, 342.8], [429.2, 312.0], [446.0, 296.0]]], ["OPT_INT", 2, 6, [[446.0, 296.0], [446.0, 130.0], [256.9, 130.0], [256.9, 208.4]]], ["I2C1_SCL", 1, 6, [[409.5, 342.8], [409.5, 296.0]]], ["I2C1_SCL", 2, 6, [[409.5, 296.0], [409.5, 352.0], [256.9, 352.0], [256.9, 263.6]]], ["I2C1_SCL", 2, 6, [[256.9, 352.0], [232.0, 352.0], [232.0, 412.0]]], ["I2C1_SCL", 1, 6, [[232.0, 412.0], [30.5, 412.0], [30.5, 168.0]]], ["I2C1_SCL", 2, 6, [[30.5, 168.0], [30.5, 210.4]]], ["I2C1_SDA", 1, 6, [[389.8, 342.8], [389.8, 316.0], [362.0, 288.0], [362.0, 78.0]]], ["I2C1_SDA", 2, 6, [[362.0, 78.0], [218.7, 78.0], [218.7, 208.4]]], ["I2C1_SDA", 2, 6, [[218.7, 78.0], [111.5, 78.0], [111.5, 210.4]]], ["VDD_3V3", 1, 8, [[350.5, 342.8], [350.5, 298.0], [344.0, 291.0], [344.0, 202.0], [241.0, 202.0], [241.0, 236.0]]], ["VDD_3V3", 1, 8, [[241.0, 236.0], [241.0, 314.0], [208.0, 314.0]]], ["VDD_3V3", 2, 8, [[208.0, 314.0], [208.0, 263.6], [218.7, 263.6]]], ["VDD_3V3", 1, 8, [[241.0, 202.0], [241.0, 42.0], [475.0, 42.0], [475.0, 167.4]]], ["VDD_3V3", 1, 8, [[475.0, 167.4], [420.0, 167.4], [420.0, 209.0]]], ["VDD_3V3", 1, 8, [[241.0, 42.0], [104.0, 42.0], [104.0, 144.0], [71.0, 144.0]]], ["VDD_3V3", 1, 8, [[104.0, 144.0], [111.5, 152.0], [111.5, 304.0]]], ["VDD_3V3", 2, 5, [[111.5, 304.0], [133.0, 304.0], [133.0, 236.0], [111.5, 236.0]]], ["GND", 1, 8, [[311.1, 342.8], [311.1, 304.0], [295.1, 304.0]]], ["GND", 1, 8, [[279.0, 236.0], [279.0, 304.0], [295.1, 304.0]]], ["GND", 2, 8, [[295.1, 304.0], [295.1, 263.6]]], ["GND", 1, 8, [[311.1, 342.8], [311.1, 384.0], [271.7, 384.0], [271.7, 441.2]]], ["GND", 1, 8, [[271.7, 441.2], [488.3, 441.3], [516.0, 441.3], [516.0, 222.6], [475.0, 222.6]]], ["GND", 1, 8, [[516.0, 222.6], [516.0, 18.0], [71.0, 18.0], [71.0, 62.0], [71.0, 106.0]]], ["GND", 2, 8, [[71.0, 62.0], [71.0, 236.0]]], ["GND", 2, 8, [[71.0, 236.0], [30.5, 236.0]]], ["GND", 2, 6, [[71.0, 236.0], [71.0, 261.6], [111.5, 261.6]]]];
for (const [net, layer, width, pts] of routes) {
  for (let i = 1; i < pts.length; i++) {
    const [x1, y1] = pts[i-1], [x2, y2] = pts[i];
    if (Math.hypot(x2 - x1, y2 - y1) < 0.05) continue;
    await eda.pcb_PrimitiveLine.create(net, layer, x1, y1, x2, y2, width, false);
  }
}

// 5. Selective L1 GND copper pour RESTRICTED to EM7028 island (X=[196..535], Y=[16..456]) -> preserves TMP117 thermal isolation!
const pourPoly = eda.pcb_MathPolygon.createPolygon(['R', 196, 456, 339, 440, 0, 0]);
const pour = await eda.pcb_PrimitivePour.create('GND', 1, pourPoly, 'solid', false, 'L1_EM7028_GND_ISLAND', 6, 10, false);
if (pour) {
  const border = await eda.pcb_PrimitivePour.get(pour.getState_PrimitiveId());
  if (border && typeof border.rebuildCopperRegion === 'function') await border.rebuildCopperRegion();
}
await new Promise(r => setTimeout(r, 900));

// 6. Strict native JLCEDA Pro DRC check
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
return { drcPassed, totalDrc, drcSummary, vias: vias.length, tracks: routes.reduce((a,r)=>a+r[3].length-1, 0) };
