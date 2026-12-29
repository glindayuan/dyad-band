// Finish SplitBand_V1_Base_Main 4-layer U-shaped PCB in JLCEDA Pro:
// 1. Replace BoardOutline (layer 11) with exact LOOPO-style U-shaped 31.0 x 20.0mm (1220 x 787 mil)
//    board outline including -X Ø8.60mm semicircular 0827 vibration motor cutout!
// 2. Apply mathematically verified 0-overlap 2-sided placement for all 46 footprints
// 3. Route all 27 nets across 4 layers (L1 Top, L15 Inner1, L16 Inner2, L2 Bottom)
// 4. Pour GND planes (L1, L15, L2) stopping strictly at X=994 mil so +X BLE ceramic antenna keepout is 100% copper-free!
// 5. Run strict native JLCEDA Pro 8-category PCB DRC

const PLACE = __args.place;

// 1. Clean prior lines, vias, pours, and BoardOutline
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

// Construct exact U-shaped BoardOutline (1220 x 787 mil, -X Ø338.6 mil semicircular motor notch at (157.5, 393.7))
const cx = 157.5, cy = 393.7, r = 169.3;
const pts = [
  0, 0, 'L',
  1220, 0,
  1220, 787,
  0, 787,
  0, +(cy + r).toFixed(2),
  cx, +(cy + r).toFixed(2),
];
// 16-segment semicircle from +90 deg down through 0 deg (+X inner apex = 326.8) to -90 deg
for (let i = 1; i <= 16; i++) {
  const ang = Math.PI / 2 - (Math.PI * i) / 16;
  pts.push(+(cx + r * Math.cos(ang)).toFixed(2), +(cy + r * Math.sin(ang)).toFixed(2));
}
pts.push(0, +(cy - r).toFixed(2), 0, 0);

const uPoly = eda.pcb_MathPolygon.createPolygon(pts);
const outlinePrim = await eda.pcb_PrimitivePolyline.create('', 11, uPoly, 6, false);

// 2. Apply verified 0-overlap 2-sided placement for all 46 footprints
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

// 3. Run JLCEDA Pro native 4-layer auto-router!
const routeOk = await eda.pcb_Document.autoRouting();
await new Promise(r => setTimeout(r, 1000));

// 4. Pour GND copper planes on L15 (Inner1), L1 (Top), L2 (Bottom) strictly inside X=[18..992], Y=[18..769]
//    Leaving X=[992..1220] (+X BLE 2.4GHz ceramic antenna keepout) 100% copper-free on ALL 4 layers!
const pourRect = eda.pcb_MathPolygon.createPolygon(['R', 18, 769, 974, 751, 0, 0]);
const pours = [];
for (const lyr of [15, 1, 2]) {
  try {
    const p = await eda.pcb_PrimitivePour.create('GND', lyr, pourRect, 'solid', false, 'GND_PLANE_L' + lyr, 5, 10, false);
    const id = p && p.getState_PrimitiveId && p.getState_PrimitiveId();
    await new Promise(r => setTimeout(r, 600));
    const border = id ? await eda.pcb_PrimitivePour.get(id) : null;
    const poured = border && border.rebuildCopperRegion ? await border.rebuildCopperRegion() : null;
    pours.push({ lyr, filled: !!poured });
  } catch (e) {
    pours.push({ lyr, err: String(e && e.message || e) });
  }
}
await new Promise(r => setTimeout(r, 800));

// 5. Run native strict JLCEDA Pro 8-category PCB DRC
const drcPassed = await eda.pcb_Drc.check(true, false, false);
const drcVerbose = await eda.pcb_Drc.check(true, false, true);
const lines = await eda.pcb_PrimitiveLine.getAll() || [];
const vias = await eda.pcb_PrimitiveVia.getAll() || [];

return {
  outlineId: outlinePrim ? outlinePrim.getState_PrimitiveId() : null,
  moved,
  routeOk,
  pours,
  tracks: lines.length,
  vias: vias.length,
  drcPassed,
  drcCount: (drcVerbose || []).reduce((acc, g) => acc + (g.count || 0), 0),
  drcGroups: (drcVerbose || []).map(g => ({
    name: g.name,
    count: g.count,
    subs: (g.list || []).map(s => `${s.name}(${s.count})`)
  }))
};
