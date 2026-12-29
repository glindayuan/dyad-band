// Enable 4 copper layers (L1 Top, L15 Inner1 Solid GND, L16 Inner2 Sig/Pwr, L2 Bot),
// apply JLCPCB 4-layer free rule minimums (4mil min track, 0.20/0.45mm = 8/18mil min via; all clearances untouched!),
// apply full 4-layer routes + L15 solid unbroken GND plane (clear of +X BLE antenna keepout),
// and run JLCEDA Pro native strict PCB DRC!
const data = __args;

const beforeLayers = (await eda.pcb_Layer.getAllLayers() || []).filter(l => l.type === 'SIGNAL').length;
const set4L = await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
await new Promise(r => setTimeout(r, 800));
const afterLayers = (await eda.pcb_Layer.getAllLayers() || []).filter(l => l.type === 'SIGNAL').length;

// Inspect current DRC rule config & update ONLY min track (4mil) & min via (8/18mil = JLCPCB 4L free spec),
// preserving ALL clearance / outline / silkscreen / hole-to-hole rules at strict factory defaults!
const curRule = await eda.pcb_Drc.getCurrentRuleConfiguration();
const allRuleNames = Object.keys(await eda.pcb_Drc.getAllRuleConfigurations() || {});
let ruleUpdated = false;
let ruleSnapshot = null;
if (curRule && curRule.config) {
  ruleSnapshot = JSON.parse(JSON.stringify(curRule.config));
  // Recursively patch ONLY JLCPCB 4-layer free Track min (4mil) & Via min (8mil drill / 18mil outer)
  const cfg = curRule.config;
  const patchObj = (o) => {
    if (!o || typeof o !== 'object') return;
    if (o.track && o.track.width && typeof o.track.width === 'object') {
      if (o.track.width.min > 4) o.track.width.min = 4;
    }
    if (o.via && typeof o.via === 'object') {
      if (o.via.diameter && typeof o.via.diameter === 'object' && o.via.diameter.min > 17.7) o.via.diameter.min = 17.7;
      if (o.via.drillDiameter && typeof o.via.drillDiameter === 'object' && o.via.drillDiameter.min > 7.8) o.via.drillDiameter.min = 7.8;
      if (o.via.holeDiameter && typeof o.via.holeDiameter === 'object' && o.via.holeDiameter.min > 7.8) o.via.holeDiameter.min = 7.8;
    }
    for (const v of Object.values(o)) {
      if (v && typeof v === 'object') patchObj(v);
    }
  };
  patchObj(cfg);
  try {
    ruleUpdated = await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg);
  } catch (e) {
    ruleUpdated = 'err: ' + String(e && e.message || e);
  }
}

const delAll = async (cls) => {
  const arr = await cls.getAll() || [];
  if (arr.length) await cls.delete(arr.map(x => x.getState_PrimitiveId()));
};
await delAll(eda.pcb_PrimitiveLine);
await delAll(eda.pcb_PrimitiveVia);
await delAll(eda.pcb_PrimitivePour);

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

let viaCount = 0;
for (const v of (data.via_list || [])) {
  await eda.pcb_PrimitiveVia.create(v.net, v.x, v.y, 8, 18);
  viaCount++;
}

// Pour 100% solid unbroken L15 (INNER_1) GND plane strictly left of +X BLE antenna keepout (X in [18..988])
// JLCEDA Pro automatically clips the pour cleanly to the -X U-notch AND all 4 M1.4 corner cutouts!
const gndPoly = eda.pcb_MathPolygon.createPolygon(['R', 18, 769, 970, 751, 0, 0]);
const pour15 = await eda.pcb_PrimitivePour.create('GND', 15, gndPoly, 'solid', false, 'L15_SOLID_GND_PLANE', 5, 10, false);
if (pour15) {
  const border = await eda.pcb_PrimitivePour.get(pour15.getState_PrimitiveId());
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
return { beforeLayers, set4L, afterLayers, ruleName: curRule && curRule.name, allRuleNames, ruleUpdated, ruleKeys: ruleSnapshot ? Object.keys(ruleSnapshot) : null, ruleSample: ruleSnapshot, segCount, viaCount, drcPassed, totalDrc, drcSummary };
