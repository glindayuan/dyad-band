const layers = await eda.pcb_Layer.getAllLayers();
const rules = await eda.pcb_Drc.getAllRuleConfigurations();
const curName = await eda.pcb_Drc.getCurrentRuleConfigurationName();
const stack = await eda.pcb_Layer.getStackup();
return {
  curName,
  ruleNames: Array.isArray(rules) ? rules.map(r => r.name || r) : Object.keys(rules || {}),
  layers: (layers || []).filter(l => l.id <= 20 || l.layerStatus !== 0),
  stack
};
