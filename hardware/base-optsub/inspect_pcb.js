const polys = await eda.pcb_PrimitivePolyline.getAll(11) || [];
const pads = await eda.pcb_PrimitivePad.getAll() || [];
const drc = await eda.pcb_Drc.check(true, false, true);
return {
  outlines: polys.map(p => ({ id: p.getState_PrimitiveId(), w: p.getState_LineWidth(), src: p.getState_Polygon().getSource() })),
  pads: pads.map(p => ({ num: p.getState_PadNumber(), net: p.getState_Net(), lyr: p.getState_Layer(), x: p.getState_X(), y: p.getState_Y(), size: [p.getState_SizeX && p.getState_SizeX(), p.getState_SizeY && p.getState_SizeY()] })),
  drcItems: (drc || []).flatMap(g => (g.list || []).flatMap(s => (s.list || []).map(e => ({ cat: g.name, sub: s.name, obj1: e.obj1 && e.obj1.suffix, obj2: e.obj2 && e.obj2.suffix, pos: e.pos, msg: e.explanation && e.explanation.str, param: e.explanation && e.explanation.param }))))
};
