// 1. Apply official built-in JLCPCB 4-layer capability DRC rules!
const ml = await eda.pcb_Drc.getRuleConfiguration('JLCPCB Capability(Multiple Layers Board)');
if (!ml || !ml.config) throw new Error('Missing JLCPCB Capability(Multiple Layers Board) rule');
const applied = await eda.pcb_Drc.overwriteCurrentRuleConfiguration(ml.config);
await new Promise(r => setTimeout(r, 600));

// 2. Rebuild L15 solid GND plane with the 4-layer rules active!
const pours = await eda.pcb_PrimitivePour.getAll() || [];
for (const p of pours) {
  const border = await eda.pcb_PrimitivePour.get(p.getState_PrimitiveId());
  if (border && typeof border.rebuildCopperRegion === 'function') {
    await border.rebuildCopperRegion();
  }
}
await new Promise(r => setTimeout(r, 1500));

// 3. Run strict native JLCEDA Pro DRC!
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
return { applied, ruleName: ml.name, drcPassed, totalDrc, drcSummary };
