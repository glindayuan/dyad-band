// Stamp real BOM Value / Supplier Part / Supplier / Manufacturer Part onto schematic components via Source API.
const RESERVED = new Set([
  'Symbol', 'SymbolName', 'Device', 'DeviceName', 'Devices',
  'Footprint', 'FootprintName', 'Footprints', 'Unique ID', 'Designator'
]);

const bomMap = (__args && __args.map) || {};
let projInfo = null;
for (let i = 0; i < 30; i++) {
  try {
    await eda.dmt_Project.waitForReady(undefined, 15000);
  } catch (e) {}
  try {
    projInfo = await eda.dmt_Project.getCurrentProjectInfo();
    if (projInfo && projInfo.uuid) break;
  } catch (e) {}
  await new Promise(r => setTimeout(r, 400));
}
if (!projInfo || !projInfo.uuid) throw new Error('Project not ready');
const projectId = projInfo.uuid;

const schs = await eda.dmt_Schematic.getAllSchematicsInfo();
const sch = schs[0];
const page = sch.page[0];
const identity = { projectId, schematicName: sch.name, pageName: page.name };

const updated = [];
const errors = [];
for (const [ref, fields] of Object.entries(bomMap)) {
  const got = await eda.sch_SourcePrimitiveComponent.get({ ...identity, designator: ref });
  if (!got || !got.ok || !got.value) {
    errors.push({ ref, step: 'get', err: got && got.error });
    continue;
  }
  const cur = got.value;
  const props = {};
  for (const [k, v] of Object.entries(cur.properties || {})) {
    if (!RESERVED.has(k) && v !== undefined && v !== null) props[k] = String(v);
  }
  for (const [k, v] of Object.entries(fields)) {
    if (!RESERVED.has(k) && v !== undefined && v !== null) props[k] = String(v);
  }
  const res = await eda.sch_SourcePrimitiveComponent.update({
    ...identity,
    primitiveId: cur.primitiveId,
    properties: props
  });
  if (!res || !res.ok) {
    errors.push({ ref, step: 'update', err: res && res.error });
  } else {
    updated.push(ref);
  }
}

const persisted = await eda.sch_SourceDocument.waitForPersistReady({ projectId, timeoutMs: 60000 });
return { updatedCount: updated.length, updated, errors, persisted };
