'use strict';
const fs = require('fs');
const path = require('path');
const CLI = require('/home/linda/.agents/skills/easyeda-eprj3/scripts/lib/cli');

const LCSC_LIST = [
  'C356849',   // E73-2G4M08S1C
  'C91478',    // EM7028
  'C699536',   // TMP117AIDRVR
  'C2836813',  // BMI270
  'C2684428',  // SPL06-001
  'C2940197',  // W25Q64JVZPIQ (WSON-8)
  'C2655033',  // DRV5032FBDBZR
  'C725791',   // TP4057
  'C841192',   // RT9080-33GJ5
  'C700953',   // AO3400A
  'C2980403',  // SMF5.0A
  'C2943878',  // B5819W
  'C262202',   // AFC07-S08FCC-00 (0.5mm 8P FPC bottom contact)
  'C262555',   // AFC07-S08FCA-00 (0.5mm 8P FPC)
  'C165948',   // TYPE-C-31-M-12
  'C42924267', // LC-OPEN-SF32LB52-MOD-N16R8
];

const remoteCode = `
const lcscs = ${JSON.stringify(LCSC_LIST)};
const sys = await eda.lib_LibrariesList.getSystemLibraryUuid();
try { await eda.lib_LibrariesList.getAllLibrariesList(); } catch (e) {}
try { await eda.lib_Device.searchByProperties({ supplierId: 'C7950' }, sys, undefined, undefined, 1, 1); } catch (e) {}
async function try2(fn) {
  for (let i = 0; i < 3; i += 1) {
    try { return await fn(); } catch (e) { await new Promise((r) => setTimeout(r, 500)); }
  }
  return null;
}
// Also look up a 0805 500mA PPTC fuse
const pptcRows = await try2(() => eda.lib_Device.search('NSMD050', sys, undefined, undefined, 5, 1)) || [];
const pptcAlt = await try2(() => eda.lib_Device.search('JK-nSMD050', sys, undefined, undefined, 5, 1)) || [];
const out = { parts: {}, pptcSearch: [...pptcRows, ...pptcAlt].slice(0, 6).map(d => ({ name: d.name, lcsc: (d.otherProperty && d.otherProperty['Supplier Part']) || d.supplierId, fp: d.footprintName, desc: (d.description||'').slice(0,100) })) };

for (const lcsc of lcscs) {
  let rows = await try2(() => eda.lib_Device.searchByProperties({ supplierId: lcsc }, sys, undefined, undefined, 2, 1)) || [];
  if (!rows.length) {
    const r = await try2(() => eda.lib_Device.getByLcscIds(lcsc, sys, true));
    rows = Array.isArray(r) ? r : (r ? [r] : []);
  }
  const d = rows[0];
  if (!d) { out.parts[lcsc] = { error: 'NOT_FOUND' }; continue; }
  const dev = await try2(() => eda.lib_Device.get(d.uuid, d.libraryUuid || sys)) || d;
  const symUuid = dev.symbol && dev.symbol.uuid;
  const symLib = (dev.symbol && dev.symbol.libraryUuid) || d.libraryUuid || sys;
  const fpUuid = dev.footprint && dev.footprint.uuid;
  const fpLib = (dev.footprint && dev.footprint.libraryUuid) || d.libraryUuid || sys;
  let symGeom = null;
  let fpGeom = null;
  if (symUuid) symGeom = await try2(() => eda.lib_Symbol.getGeometry(symUuid, symLib));
  if (fpUuid) fpGeom = await try2(() => eda.lib_Footprint.getGeometry(fpUuid, fpLib));
  out.parts[lcsc] = {
    name: d.name,
    lcsc,
    uuid: d.uuid,
    symName: dev.symbol && dev.symbol.name,
    fpName: dev.footprint && dev.footprint.name,
    pins: symGeom && symGeom.pins ? symGeom.pins : (symGeom || null),
    fpBBox: fpGeom && fpGeom.bbox ? fpGeom.bbox : null,
    fpPadsCount: fpGeom && fpGeom.pads ? fpGeom.pads.length : null,
    fpPadNums: fpGeom && fpGeom.pads ? fpGeom.pads.map(p => p.number || p.num || p.padNumber) : null,
  };
}
return out;
`;

const info = CLI.requireCli({});
const session = CLI.openProject(info.bin, null);
try {
  const res = CLI.invoke(info.bin, session, remoteCode, { timeout: 120000 });
  const outFile = path.resolve(__dirname, '../tmp/parts_pins.json');
  fs.writeFileSync(outFile, JSON.stringify(res, null, 2));
  console.log('Saved parts_pins.json');
  for (const [lcsc, p] of Object.entries(res.parts)) {
    const pinCount = Array.isArray(p.pins) ? p.pins.length : (p.pins ? Object.keys(p.pins).length : 0);
    console.log(`${lcsc.padEnd(10)} | ${String(p.name).padEnd(28)} | pins=${pinCount} | pads=${p.fpPadsCount} | bbox=${JSON.stringify(p.fpBBox)}`);
  }
  console.log('PPTC candidates:', res.pptcSearch);
} finally {
  CLI.closeSession(info.bin, session);
}
