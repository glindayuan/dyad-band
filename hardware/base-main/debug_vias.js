const allVias = await eda.pcb_PrimitiveVia.getAll() || [];
const byNet = {};
for (const v of allVias) {
  const n = v.getState_Net() || '(empty)';
  byNet[n] = (byNet[n] || 0) + 1;
}
const swdVias = allVias.filter(v => v.getState_Net() === 'SWDCLK');
// Also check stackup / layer pair / blind-via rules!
const drcNow = await eda.pcb_Drc.check(true, false, true);
const drcSummary = (drcNow || []).map(g => ({ name: g.name, count: g.count }));
return {
  totalVias: allVias.length,
  viasByNet: byNet,
  swdVias: swdVias.map(v => ({
    id: v.getState_PrimitiveId(), net: v.getState_Net(),
    x: v.getState_X(), y: v.getState_Y(),
    hole: v.getState_HoleDiameter(), dia: v.getState_Diameter(),
    type: v.getState_ViaType(), blind: v.getState_DesignRuleBlindViaName()
  })),
  drcNowSummary: drcSummary
};
