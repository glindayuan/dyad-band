const vias = (await eda.pcb_PrimitiveVia.getAll() || []).filter(v => v.getState_Net() === 'SWDCLK' || v.getState_Net() === 'GND').slice(0, 6);
const lines = (await eda.pcb_PrimitiveLine.getAll() || []).filter(l => l.getState_Net() === 'SWDCLK');
const pads = (await eda.pcb_PrimitivePad.getAll() || []).filter(p => p.getState_Net() === 'SWDCLK');
const rules = await eda.pcb_Drc.getCurrentRuleConfiguration ? await eda.pcb_Drc.getCurrentRuleConfiguration() : null;
return {
  vias: vias.map(v => ({
    id: v.getState_PrimitiveId(), net: v.getState_Net(),
    x: v.getState_X(), y: v.getState_Y(),
    hole: v.getState_HoleDiameter(), dia: v.getState_Diameter(),
    type: v.getState_ViaType(), blind: v.getState_DesignRuleBlindViaName()
  })),
  swdLines: lines.map(l => ({
    id: l.getState_PrimitiveId(), net: l.getState_Net(), layer: l.getState_Layer(),
    x1: l.getState_StartX(), y1: l.getState_StartY(), x2: l.getState_EndX(), y2: l.getState_EndY(), w: l.getState_LineWidth()
  })),
  swdPads: pads.map(p => ({
    id: p.getState_PrimitiveId(), num: p.getState_PadNumber(), net: p.getState_Net(),
    layer: p.getState_Layer(), x: p.getState_X(), y: p.getState_Y()
  })),
  blindRules: rules && rules.via ? rules.via : (rules ? Object.keys(rules) : null)
};
