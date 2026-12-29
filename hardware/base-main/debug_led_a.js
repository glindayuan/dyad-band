// 1. Inspect LED_A lines, vias, pads in PCB
const lines = (await eda.pcb_PrimitiveLine.getAll() || []).filter(l => l.getState_Net() === 'LED_A');
const vias = (await eda.pcb_PrimitiveVia.getAll() || []).filter(v => v.getState_Net() === 'LED_A');
const pads = (await eda.pcb_PrimitivePad.getAll() || []).filter(p => p.getState_Net() === 'LED_A');
// 2. Inspect built-in JLCPCB Multiple Layers rule and apply it!
const ml = await eda.pcb_Drc.getRuleConfiguration('JLCPCB Capability(Multiple Layers Board)');
let appliedMl = false;
if (ml) {
  appliedMl = await eda.pcb_Drc.overwriteCurrentRuleConfiguration(ml);
}
await new Promise(r => setTimeout(r, 500));
const drcDetailed = await eda.pcb_Drc.checkDetailed ? await eda.pcb_Drc.checkDetailed(true, false) : null;
const drcRaw = await eda.pcb_Drc.check(true, false, true);
const drcSummary = (drcRaw || []).map(g => ({ name: g.name, count: g.count }));
return {
  appliedMl,
  mlKeys: ml ? Object.keys(ml) : null,
  drcSummary,
  drcDetailedSample: drcDetailed ? (Array.isArray(drcDetailed) ? drcDetailed.slice(0, 5) : drcDetailed) : null,
  ledALines: lines.map(l => ({ id: l.getState_PrimitiveId(), layer: l.getState_Layer(), x1: l.getState_StartX(), y1: l.getState_StartY(), x2: l.getState_EndX(), y2: l.getState_EndY(), w: l.getState_LineWidth() })),
  ledAVias: vias.map(v => ({ id: v.getState_PrimitiveId(), x: v.getState_X(), y: v.getState_Y(), h: v.getState_HoleDiameter(), d: v.getState_Diameter(), t: v.getState_ViaType() })),
  ledAPads: pads.map(p => ({ id: p.getState_PrimitiveId(), num: p.getState_PadNumber(), layer: p.getState_Layer(), x: p.getState_X(), y: p.getState_Y() })),
};
