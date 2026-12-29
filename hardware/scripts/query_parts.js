'use strict';
const fs = require('fs');
const path = require('path');
const CLI = require('/home/linda/.agents/skills/easyeda-eprj3/scripts/lib/cli');

const QUERIES = [
  { key: 'E73', lcsc: 'C356849' },
  { key: 'EM7028', lcsc: 'C91478' },
  { key: 'TMP117', lcsc: 'C699536' },
  { key: 'BMI270', q: 'BMI270' },
  { key: 'SPL06', q: 'SPL06-001' },
  { key: 'W25Q64_WSON', q: 'W25Q64JVZPIQ' },
  { key: 'W25Q64_SOIC', q: 'W25Q64JVSSIQ' },
  { key: 'W25Q64_USON', q: 'W25Q64JVUXIQ' },
  { key: 'W25Q64_IQ', q: 'W25Q64JV' },
  { key: 'DRV5032', q: 'DRV5032FBDBZR' },
  { key: 'DRV5032_ALT', q: 'DRV5032' },
  { key: 'TP4057', q: 'TP4057' },
  { key: 'RT9080', q: 'RT9080-33GJ5' },
  { key: 'AO3400A', q: 'AO3400A' },
  { key: 'SMF5.0A', q: 'SMF5.0A' },
  { key: 'B5819W', q: 'B5819W' },
  { key: 'FPC8P_A', q: '0.5mm 8P FPC' },
  { key: 'FPC8P_B', q: 'FPC 0.5 8P 下接' },
  { key: 'FPC8P_C', q: 'AFC07-S08' },
  { key: 'USBC16P', lcsc: 'C165948' },
  { key: 'USBC6P', q: 'TYPE-C 6P' },
  { key: 'PPTC500', q: '0805 500mA' },
  { key: 'LED0603', q: 'LED 0603 白光' },
  { key: 'SF32LB52', q: 'SF32LB52' },
];

const remoteCode = `
const queries = ${JSON.stringify(QUERIES)};
const sys = await eda.lib_LibrariesList.getSystemLibraryUuid();
try { await eda.lib_LibrariesList.getAllLibrariesList(); } catch (e) {}
try { await eda.lib_Device.searchByProperties({ supplierId: 'C7950' }, sys, undefined, undefined, 1, 1); } catch (e) {}
async function try2(fn) {
  let last;
  for (let i = 0; i < 3; i += 1) {
    try { return await fn(); } catch (e) { last = e; await new Promise((r) => setTimeout(r, 600)); }
  }
  return [];
}
const pick = (d) => ({
  name: d.name,
  uuid: d.uuid,
  libraryUuid: d.libraryUuid || sys,
  lcsc: (d.otherProperty && d.otherProperty['Supplier Part']) || d.supplierId || null,
  mfr: (d.otherProperty && d.otherProperty.Manufacturer) || d.manufacturer || null,
  mpn: (d.otherProperty && d.otherProperty['Manufacturer Part']) || d.manufacturerId || null,
  sym: d.symbolName || (d.symbol && d.symbol.name) || null,
  fp: d.footprintName || (d.footprint && d.footprint.name) || null,
  desc: String(d.description || '').slice(0, 140)
});
const out = {};
for (const item of queries) {
  let rows = [];
  if (item.lcsc) {
    rows = await try2(() => eda.lib_Device.searchByProperties({ supplierId: item.lcsc }, sys, undefined, undefined, 5, 1)) || [];
    if (!rows.length) {
      const r = await try2(() => eda.lib_Device.getByLcscIds(item.lcsc, sys, true));
      rows = Array.isArray(r) ? r : (r ? [r] : []);
    }
  } else {
    rows = await try2(() => eda.lib_Device.search(item.q, sys, undefined, undefined, 6, 1)) || [];
  }
  out[item.key] = (rows || []).slice(0, 6).map(pick);
}
return out;
`;

const info = CLI.requireCli({});
const session = CLI.openProject(info.bin, null);
try {
  const res = CLI.invoke(info.bin, session, remoteCode, { timeout: 120000 });
  const outFile = path.resolve(__dirname, '../tmp/parts_catalog.json');
  fs.mkdirSync(path.dirname(outFile), { recursive: true });
  fs.writeFileSync(outFile, JSON.stringify(res, null, 2));
  for (const [k, v] of Object.entries(res)) {
    console.log('=== ' + k + ' ===');
    for (const r of (v || []).slice(0, 3)) {
      console.log(`  ${String(r.lcsc).padEnd(10)} | ${String(r.name).padEnd(28)} | ${r.fp}`);
    }
  }
} finally {
  CLI.closeSession(info.bin, session);
}
