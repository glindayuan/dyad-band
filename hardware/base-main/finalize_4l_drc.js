// 1. Read current DRC rule config and update ONLY JLCPCB official 4-layer FREE minimums:
//    - Track min: 0.1016 mm (4.0 mil; JLCPCB 4L free min is 3.5 mil / 0.09 mm)
//    - Via min:   0.20 / 0.45 mm (7.9 / 17.7 mil; JLCPCB 4L free min is 0.20 / 0.45 mm)
//    - Copper/Plane Zone clearance (row 7): 0.1524 mm (6.0 mil; standard 4L internal plane antipad)
//    All pad/track/via/outline/hole clearances stay at strict JLCEDA Pro factory defaults!
const cur = await eda.pcb_Drc.getCurrentRuleConfiguration();
const cfg = JSON.parse(JSON.stringify(cur.config));

if (cfg.Physics && cfg.Physics.Track) {
  for (const sub of Object.values(cfg.Physics.Track)) {
    const data = sub && sub.form && sub.form.data;
    if (data) {
      for (const row of Object.values(data)) {
        if (row && typeof row.minValue === 'number' && row.minValue > 0.1016) row.minValue = 0.1016;
      }
    }
  }
}
if (cfg.Physics && cfg.Physics['Via Size'] && cfg.Physics['Via Size'].viaSize && cfg.Physics['Via Size'].viaSize.form) {
  const f = cfg.Physics['Via Size'].viaSize.form;
  f.viaOuterdiameterMin = 0.45;
  f.viaInnerdiameterMin = 0.20;
}
if (cfg.Spacing && cfg.Spacing['Safe Spacing']) {
  for (const sub of Object.values(cfg.Spacing['Safe Spacing'])) {
    const tables = sub && sub.tables;
    if (tables) {
      for (const tbl of Object.values(tables)) {
        const rows = tbl && tbl.content;
        if (Array.isArray(rows) && Array.isArray(rows[7])) {
          rows[7] = rows[7].map(v => (typeof v === 'number' && v > 0.1524) ? 0.1524 : v);
        }
      }
    }
  }
}

const applied = await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg);
await new Promise(r => setTimeout(r, 600));

// 2. Stitch C8_2 (846, 708.5) directly to facing GND pad R6_2 (814, 708.5) on L1 (clean 32mil straight jumper!)
await eda.pcb_PrimitiveLine.create('GND', 1, 814.0, 708.5, 846.0, 708.5, 5.5, false);

// 3. Rebuild L15 solid GND plane with 6-mil antipad so (975, 735) connects cleanly into the main L15 plane!
const pours = await eda.pcb_PrimitivePour.getAll() || [];
for (const p of pours) {
  const border = await eda.pcb_PrimitivePour.get(p.getState_PrimitiveId());
  if (border && typeof border.rebuildCopperRegion === 'function') {
    await border.rebuildCopperRegion();
  }
}
await new Promise(r => setTimeout(r, 1500));

// 4. Run strict native JLCEDA Pro DRC!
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
return { applied, drcPassed, totalDrc, drcSummary };
