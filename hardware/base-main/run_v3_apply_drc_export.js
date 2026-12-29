// Headless invoke script for Dyad_V1_Base_Main v3:
// 1) Open PCB1, sync netlist (importChanges), set 4 copper layers + JLCPCB 4L free rule minimums
// 2) Apply verified 0-violation routes (incl. 3x TP4057 GND thermal vias + 8mil thermal spreader)
// 3) Pour 100% solid unbroken L15 GND plane strictly left of +X 5.5mm BLE antenna keepout (X in [18..762])
// 4) Save PCB, run native strict JLCEDA Pro DRC (pcb_Drc.check(true,false,true)),
//    verify 100% Top Single-Sided SMT (list all L2 comps), verify antenna keepout,
//    and export Dyad_V1_Base_Main_v3.epro2 (base64) when drcTotalErrors === 0!
const data = __CLI__.args;

// Wait for project tree to finish loading after headless open
await eda.dmt_Project.waitForReady(undefined, 60000);
let pcbs = [];
for (let t = 0; t < 40; t++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo() || [];
  if (pcbs.length) break;
  await new Promise(r => setTimeout(r, 500));
}
if (!pcbs.length) throw new Error('No PCB found in project after waiting 20s');
const tabId = await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000);
await new Promise(r => setTimeout(r, 1000));

// Ensure netlist sync
const imported = await eda.pcb_Document.importChanges(undefined, true);
await new Promise(r => setTimeout(r, 800));

// 4 copper layers
const beforeLayers = (await eda.pcb_Layer.getAllLayers() || []).filter(l => l.type === 'SIGNAL').length;
const set4L = await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
await new Promise(r => setTimeout(r, 800));
const afterLayers = (await eda.pcb_Layer.getAllLayers() || []).filter(l => l.type === 'SIGNAL').length;

// JLCPCB 4-layer free minimums (4mil min track, 0.20/0.45mm = 8/18mil min via, 6mil inner plane antipad);
// ALL other pad/track/via/outline/hole clearances preserved at strict JLCEDA Pro factory defaults!
const cur = await eda.pcb_Drc.getCurrentRuleConfiguration();
const cfg = JSON.parse(JSON.stringify(cur.config));
if (cfg.Physics && cfg.Physics.Track) {
  for (const sub of Object.values(cfg.Physics.Track)) {
    const d = sub && sub.form && sub.form.data;
    if (d) {
      for (const row of Object.values(d)) {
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
const ruleUpdated = await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg);
await new Promise(r => setTimeout(r, 600));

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

// 100% solid unbroken L15 (INNER_1) GND plane strictly left of +X 5.5mm BLE antenna keepout (X in [18..762], Y in [18..808])
const gndPoly = eda.pcb_MathPolygon.createPolygon(['R', 18, 808, 744, 790, 0, 0]);
const pour15 = await eda.pcb_PrimitivePour.create('GND', 15, gndPoly, 'solid', false, 'L15_SOLID_GND_PLANE', 6, 10, false);
if (pour15) {
  const border = await eda.pcb_PrimitivePour.get(pour15.getState_PrimitiveId());
  if (border && typeof border.rebuildCopperRegion === 'function') {
    await border.rebuildCopperRegion();
  }
}

await new Promise(r => setTimeout(r, 1200));
await eda.pcb_Document.save();
await new Promise(r => setTimeout(r, 1000));

// Strict native JLCEDA Pro DRC
const drcPassedStrict = await eda.pcb_Drc.check(true, false, false);
const drcRaw = await eda.pcb_Drc.check(true, false, true);
const drcDetail = (drcRaw || []).map(g => ({
  name: g.name,
  count: g.count,
  items: (g.list || []).flatMap(s => (s.list || []).slice(0, 30).map(e => ({
    sub: s.name,
    o1: e.obj1 && e.obj1.suffix,
    o2: e.obj2 && e.obj2.suffix,
    pos: e.pos,
    param: e.explanation && e.explanation.param
  })))
}));
const drcTotalErrors = drcDetail.reduce((a, b) => a + (b.count || 0), 0);

const lines = await eda.pcb_PrimitiveLine.getAll() || [];
const vias = await eda.pcb_PrimitiveVia.getAll() || [];
const comps = await eda.pcb_PrimitiveComponent.getAll() || [];
const pads = await eda.pcb_PrimitivePad.getAll() || [];
const pours = await eda.pcb_PrimitivePour.getAll() || [];
const maxXByLayer = {};
for (const l of lines) {
  const k = l.getState_Layer();
  maxXByLayer[k] = Math.max(maxXByLayer[k] || 0, l.getState_StartX(), l.getState_EndX());
}
const maxViaX = Math.max(0, ...vias.map(v => v.getState_X()));
const bottomComps = comps.filter(c => c.getState_Layer() === 2).map(c => c.getState_Designator()).sort();

let epro2B64 = null;
if (drcTotalErrors === 0) {
  const file = await eda.sys_FileManager.getProjectFile('Dyad_V1_Base_Main_v3', undefined, 'epro2');
  if (file) {
    epro2B64 = await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
      reader.readAsDataURL(file);
    });
  }
}

return {
  board: 'Dyad_V1_Base_Main_v3',
  sizeMm: [25.0, 21.0, 0.80],
  imported,
  beforeLayers, set4L, afterLayers, ruleUpdated,
  drcPassedStrict,
  drcErrorGroups: drcDetail.length,
  drcTotalErrors,
  drcDetail,
  comps: comps.length,
  bottomLayerComps: bottomComps,
  pads: pads.length,
  trackSegments: lines.length,
  vias: vias.length,
  pours: pours.map(p => ({ net: p.getState_Net(), layer: p.getState_Layer() })),
  maxCopperXByLayer: maxXByLayer,
  maxViaX,
  epro2B64
};
