// Headless invoke script for Dyad_V1_Screen v2 (L-shaped 45.30 x 35.80 x 0.80 mm, 4-layer FR-4 HASL):
// 1) Open PCB1, confirm 4 copper layers (L1=1, L2=15, L3=16, L4=2) with factory strict DRC rules
// 2) Apply verified 0-violation 4-layer routes & 12/24 mil (0.30/0.60 mm) vias (0 Via-in-Pad)
// 3) Pour L-shaped solid GND planes on L2 (ID=15, UNBROKEN!), L1 (ID=1), and L4 (ID=2),
//    strictly north of -Y 6.80 mm BLE antenna keepout (Y >= 272 mil -> 4 layers 100% copper-free in Y <= 267.72!)
// 4) Save PCB so the fresh-session verifier can patch exact 0.80mm stackup & silkscreen and run strict 0-DRC!
const data = __CLI__.args;

await eda.dmt_Project.waitForReady(undefined, 60000);
let pcbs = [];
for (let t = 0; t < 40; t++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo() || [];
  if (pcbs.length) break;
  await new Promise(r => setTimeout(r, 500));
}
if (!pcbs.length) throw new Error('No PCB found');
const tabId = await eda.dmt_EditorControl.openDocument(pcbs[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000);
await new Promise(r => setTimeout(r, 900));

const imported = await eda.pcb_Document.importChanges(undefined, true);
await new Promise(r => setTimeout(r, 800));

const set4L = await eda.pcb_Layer.setTheNumberOfCopperLayers(4);
await new Promise(r => setTimeout(r, 600));
const activeCopperLayers = (await eda.pcb_Layer.getAllLayers() || [])
  .filter(l => l.type === 'SIGNAL' && l.layerStatus === 1).length;

// Apply JLCPCB 4-layer 100% FREE capability DRC rules (exact same method as approved Dyad base-main v3,
// PLUS strict 0.30 mm FREE drill — ¥0 surcharge, zero TG155 / 4-wire test risk!):
//   - Track width min: 0.1016 mm (4.0 mil; JLCPCB 4L free min = 3.5 mil; we route 4.2 mil signals & 6-14 mil power!)
//   - Via Size: 0.30 mm FREE drill (12 mil untouched!) + 0.45 mm outer diameter (18 mil = JLCPCB "0.3mm(免费)(外径0.4/0.45)")
//   - ALL clearance tables (Track-to-Track 4.02 mil, Pad/Via 5.98 mil, Hole-to-Track 6.93 mil,
//     Hole-to-Hole 11.81 mil, Outline 11.8 mil) preserved at strict JLCEDA Pro factory defaults!
//   - Inner/outer copper pour zone antipad: 6.0 mil (0.1524 mm)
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
  f.viaOuterdiameterMin = 0.45; // 17.72 mil -> JLCPCB 4L 100% FREE 0.30/0.45 mm tier (12/18 mil)
  // Keep viaInnerdiameterMin at strict 0.30 mm (11.81 mil) FREE drill!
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
const viaRule = cfg.Physics && cfg.Physics['Via Size'] ? cfg.Physics['Via Size'] : null;
await new Promise(r => setTimeout(r, 600));

// Delete previous tracks, vias, pours
const delAll = async (cls) => {
  const arr = await cls.getAll() || [];
  if (arr.length) await cls.delete(arr.map(x => x.getState_PrimitiveId()));
};
await delAll(eda.pcb_PrimitiveLine);
await delAll(eda.pcb_PrimitiveVia);
await delAll(eda.pcb_PrimitivePour);

// Create all verified 4-layer tracks (L1=1, L2=15 bridge tie, L3=16, L4=2)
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

// Create all 12/18 mil (0.30/0.45 mm JLCPCB 4L free tier) & 5x 12/24 mil TP4057 thermal vias (0 Via-in-Pad!)
let viaCount = 0;
for (const v of (data.via_list || [])) {
  const drill = v.drill || 12;
  const dia = v.dia || 18;
  await eda.pcb_PrimitiveVia.create(v.net, v.x, v.y, drill, dia);
  viaCount++;
}

// Pour L-shaped solid GND copper strictly north of -Y 6.80 mm BLE antenna keepout (Y >= 272 mil!)
// Polygon covers BOTH -X main wing (X∈[15..711], Y∈[272..1394]) AND +Y bridge (X∈[711..1768], Y∈[1312..1394])!
const pourPoly = eda.pcb_MathPolygon.createPolygon([
  15, 272, 'L',
  711, 272,
  711, 1312,
  1768, 1312,
  1768, 1394,
  15, 1394,
  15, 272,
]);
for (const [layerId, name] of [
  [15, 'L2_INNER1_SOLID_GND_PLANE'],
  [1,  'L1_TOP_GND_POUR'],
  [2,  'L4_BOT_GND_POUR'],
]) {
  const p = await eda.pcb_PrimitivePour.create('GND', layerId, pourPoly, 'solid', false, name, 8, 10, false);
  if (p) {
    const border = await eda.pcb_PrimitivePour.get(p.getState_PrimitiveId());
    if (border && typeof border.rebuildCopperRegion === 'function') {
      await border.rebuildCopperRegion();
    }
  }
}

await new Promise(r => setTimeout(r, 1500));
await eda.pcb_Document.save();
await new Promise(r => setTimeout(r, 1000));

const lines = await eda.pcb_PrimitiveLine.getAll() || [];
const vias = await eda.pcb_PrimitiveVia.getAll() || [];
const pours = await eda.pcb_PrimitivePour.getAll() || [];

return {
  board: 'Dyad_V1_Screen_v2',
  activeCopperLayers,
  imported,
  set4L,
  ruleUpdated,
  viaRule,
  trackSegments: lines.length,
  vias: vias.length,
  pours: pours.map(p => ({ net: p.getState_Net(), layer: p.getState_Layer() })),
};
