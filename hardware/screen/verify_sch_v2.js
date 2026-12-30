#!/usr/bin/env node
'use strict';
/**
 * Run native strict JLCEDA Pro Schematic DRC (eda.sch_Drc.check(true, false, true)),
 * save sch_drc_v2.json, and export full-resolution P1.png for Dyad_V1_Screen v2.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

const SCREEN_DIR = __dirname;
const PROJ_PATH = path.join(SCREEN_DIR, 'project', 'Dyad_V1_Screen.eprj3');
const DRC_OUT = path.join(SCREEN_DIR, 'sch_drc_v2.json');
const PNG_OUT = path.join(SCREEN_DIR, 'screenshots', 'P1.png');

const cliPath = [
  process.env.EASYEDA_EPRJ3_CLI_LIB,
  path.join(os.homedir(), '.agents', 'skills', 'easyeda-eprj3', 'scripts', 'lib', 'cli.js'),
  path.join(os.homedir(), '.claude', 'skills', 'easyeda-eprj3', 'scripts', 'lib', 'cli.js'),
].find(p => p && fs.existsSync(p));
if (!cliPath) throw new Error('Cannot locate easyeda-eprj3 cli.js');

const CLI = require(cliPath);
const bin = CLI.findCli();
const sid = CLI.openProject(bin, PROJ_PATH);

const code = `
await eda.dmt_Project.waitForReady(undefined, 60000);
let pages = [];
for (let t = 0; t < 40; t++) {
  pages = await eda.dmt_Schematic.getAllSchematicPagesInfo() || [];
  if (pages.length) break;
  await new Promise(r => setTimeout(r, 500));
}
if (!pages.length) throw new Error('No schematic page found');
const tabId = await eda.dmt_EditorControl.openDocument(pages[0].uuid);
await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 });
await new Promise(r => setTimeout(r, 800));

const drcPass = await eda.sch_Drc.check(true, false, false);
const drcRaw = await eda.sch_Drc.check(true, false, true);

const f = await eda.sch_ManufactureData.getPngFile('P1');
let pngB64 = null;
if (f) {
  const buf = new Uint8Array(await f.arrayBuffer());
  let bin = '';
  const CH = 0x8000;
  for (let i = 0; i < buf.length; i += CH) {
    bin += String.fromCharCode.apply(null, buf.subarray(i, i + CH));
  }
  pngB64 = btoa(bin);
}
return { drcPass, drcRaw: drcRaw || [], pngB64 };
`;

try {
  const res = CLI.invoke(bin, sid, code, { timeout: 120000 });
  const pngB64 = res.pngB64;
  delete res.pngB64;
  fs.writeFileSync(DRC_OUT, JSON.stringify(res, null, 2) + '\n', 'utf8');
  console.log('Native SCH DRC:', JSON.stringify(res));
  if (pngB64) {
    fs.mkdirSync(path.dirname(PNG_OUT), { recursive: true });
    const buf = Buffer.from(pngB64, 'base64');
    fs.writeFileSync(PNG_OUT, buf);
    console.log(`Saved ${PNG_OUT} (${buf.length} bytes)`);
  }
  if (!res.drcPass || (res.drcRaw && res.drcRaw.length > 0)) {
    process.exitCode = 1;
  }
} finally {
  CLI.closeSession(bin, sid);
}
