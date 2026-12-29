#!/usr/bin/env bash
set -e
EDA_JS="/home/linda/.agents/skills/easyeda-eprj3/scripts/eda.js"
REV_JS="/home/linda/.agents/skills/easyeda-schematic-review/scripts/review.mjs"
ROOT="/data/linda/hardware/split-band-v1/hardware"

echo "=== 1/8 Base_Main schematic screenshots ==="
node "$EDA_JS" screenshot --dir "$ROOT/base-main/project" --doc sch --out "$ROOT/base-main/screenshots"
echo "=== 2/8 Base_Main PCB screenshot ==="
node "$EDA_JS" screenshot --dir "$ROOT/base-main/project" --doc pcb --out "$ROOT/base-main/screenshots"
echo "=== 3/8 Base_OptSub PCB screenshot ==="
node "$EDA_JS" screenshot --dir "$ROOT/base-optsub/project" --doc pcb --out "$ROOT/base-optsub/screenshots"
echo "=== 4/8 ChargeDock schematic screenshot ==="
node "$EDA_JS" screenshot --dir "$ROOT/charge-dock/project" --doc sch --out "$ROOT/charge-dock/screenshots"
echo "=== 5/8 ChargeDock PCB screenshot ==="
node "$EDA_JS" screenshot --dir "$ROOT/charge-dock/project" --doc pcb --out "$ROOT/charge-dock/screenshots"

echo "=== 6/8 Schematic Review (quick): Base_Main ==="
node "$REV_JS" run --source cli --project "$ROOT/base-main/project/SplitBand_V1_Base_Main.eprj3" --mode quick --out "$ROOT/base-main/schematic_review" || echo "REV_BASE_MAIN_EXIT=$?"
echo "=== 7/8 Schematic Review (quick): Base_OptSub ==="
node "$REV_JS" run --source cli --project "$ROOT/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3" --mode quick --out "$ROOT/base-optsub/schematic_review" || echo "REV_OPTSUB_EXIT=$?"
echo "=== 8/8 Schematic Review (quick): ChargeDock ==="
node "$REV_JS" run --source cli --project "$ROOT/charge-dock/project/SplitBand_V1_ChargeDock.eprj3" --mode quick --out "$ROOT/charge-dock/schematic_review" || echo "REV_DOCK_EXIT=$?"

echo "=== QA EXPORTS COMPLETE ==="
