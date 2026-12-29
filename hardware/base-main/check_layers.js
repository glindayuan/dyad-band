const layers = await eda.pcb_Layer.getAllLayers();
const copper = (layers || []).filter(l => l.id === 1 || l.id === 2 || (l.id >= 15 && l.id <= 20) || /Inner|Top|Bottom|Signal/i.test(l.name || ''));
const pours = await eda.pcb_PrimitivePour.getAll() || [];
const lines = await eda.pcb_PrimitiveLine.getAll() || [];
const byLyr = {};
for (const ln of lines) { const k = ln.getState_Layer(); byLyr[k] = (byLyr[k] || 0) + 1; }
return {
  copper: copper.map(l => ({ id: l.id, name: l.name, type: l.type, visible: l.layerStatus })),
  linesByLayer: byLyr,
  pourCount: pours.length,
  pours: pours.map(p => ({ id: p.getState_PrimitiveId(), net: p.getState_Net(), layer: p.getState_Layer() }))
};
