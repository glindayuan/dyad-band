// Set Value attributes on all schematic components (eliminates R016 missing-Value findings)
// Usage: eda.js run --dir <proj> --file set_sch_values.js --args '{"values":{"R1":"10R",...},"texts":{"old":"new"}}' --save
const pages = await pagesOf();
const tab = await eda.dmt_EditorControl.openDocument(pages[0].uuid);
await new Promise(r => setTimeout(r, 900));

const values = __args.values || {};
const comps = await eda.sch_PrimitiveComponent.getAll() || [];
const updated = [];
for (const c of comps) {
  const des = c.getState_Designator && c.getState_Designator();
  if (!des || !(des in values)) continue;
  const cur = (c.getState_OtherProperty && c.getState_OtherProperty()) || {};
  const next = Object.assign({}, cur, { Value: values[des] });
  await eda.sch_PrimitiveComponent.modify(c.getState_PrimitiveId(), { otherProperty: next });
  updated.push(`${des}=${values[des]}`);
}

const texts = __args.texts || {};
const fixedTexts = [];
if (Object.keys(texts).length && eda.sch_PrimitiveText && eda.sch_PrimitiveText.getAll) {
  const allT = await eda.sch_PrimitiveText.getAll() || [];
  for (const t of allT) {
    const content = t.getState_Content && t.getState_Content();
    if (content && (content in texts)) {
      await eda.sch_PrimitiveText.modify(t.getState_PrimitiveId(), { content: texts[content] });
      fixedTexts.push(content + ' -> ' + texts[content]);
    }
  }
}

await eda.sch_Document.save();
await new Promise(r => setTimeout(r, 800));
return { updated, fixedTexts };
