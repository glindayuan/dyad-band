const passed = await eda.pcb_Drc.check(true, false, false);
const detail = await eda.pcb_Drc.check(true, false, true);
const lines = await eda.pcb_PrimitiveLine.getAll() || [];
const vias = await eda.pcb_PrimitiveVia.getAll() || [];
const pours = await eda.pcb_PrimitivePour.getAll() || [];
const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const pads = await eda.pcb_PrimitivePad.getAll() || [];
const maxXByLayer = {};
for (const l of lines) {
  const k = l.getState_Layer();
  maxXByLayer[k] = Math.max(maxXByLayer[k] || 0, l.getState_StartX(), l.getState_EndX());
}
const maxViaX = Math.max(0, ...vias.map(v => v.getState_X()));
return {
  drcPassedStrict: passed,
  drcErrorGroups: (detail || []).length,
  drcTotalErrors: (detail || []).reduce((a, g) => a + (g.count || 0), 0),
  comps: comps.length,
  pads: pads.length,
  trackSegments: lines.length,
  vias: vias.length,
  pours: pours.map(p => ({ net: p.getState_Net(), layer: p.getState_Layer(), name: p.getState_Name ? p.getState_Name() : '' })),
  maxCopperXByLayer: maxXByLayer,
  maxViaX
};
