#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="${HW_ROOT:-$SCRIPT_DIR}"
EPRJ3_DIR="${EPRJ3_DIR:-$HOME/.agents/skills/easyeda-eprj3}"
SCH_REVIEW_DIR="${SCH_REVIEW_DIR:-$HOME/.agents/skills/easyeda-schematic-review}"
EDA_JS="${EDA_JS:-$EPRJ3_DIR/scripts/eda.js}"
REV_JS="${REV_JS:-$SCH_REVIEW_DIR/scripts/review.mjs}"

echo "=== 1/9 Base_Main v3 schematic screenshot ==="
node "$EDA_JS" screenshot --dir "$ROOT/base-main/project" --doc sch --out "$ROOT/base-main/screenshots"
echo "=== 2/9 Base_Main v3 PCB screenshot ==="
node "$EDA_JS" screenshot --dir "$ROOT/base-main/project" --doc pcb --out "$ROOT/base-main/screenshots"
echo "=== 3/9 Base_OptSub v3 schematic screenshot ==="
node "$EDA_JS" screenshot --dir "$ROOT/base-optsub/project" --doc sch --out "$ROOT/base-optsub/screenshots"
echo "=== 4/9 Base_OptSub v3 PCB screenshot ==="
node "$EDA_JS" screenshot --dir "$ROOT/base-optsub/project" --doc pcb --out "$ROOT/base-optsub/screenshots"
echo "=== 5/9 ChargeDock v2 schematic screenshot ==="
node "$EDA_JS" screenshot --dir "$ROOT/charge-dock/project" --doc sch --out "$ROOT/charge-dock/screenshots"
echo "=== 6/9 ChargeDock v2 PCB screenshot ==="
node "$EDA_JS" screenshot --dir "$ROOT/charge-dock/project" --doc pcb --out "$ROOT/charge-dock/screenshots"

echo "=== 7/9 Schematic Review (quick): Base_Main v3 ==="
node "$REV_JS" run --source cli --project "$ROOT/base-main/project/Dyad_V1_Base_Main.eprj3" --mode quick --out "$ROOT/base-main/schematic_review"
echo "=== 8/9 Schematic Review (quick): Base_OptSub v3 ==="
node "$REV_JS" run --source cli --project "$ROOT/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3" --mode quick --out "$ROOT/base-optsub/schematic_review"
echo "=== 9/9 Schematic Review (quick): ChargeDock v2 ==="
node "$REV_JS" run --source cli --project "$ROOT/charge-dock/project/SplitBand_V1_ChargeDock.eprj3" --mode quick --out "$ROOT/charge-dock/schematic_review"

echo "=== QA EXPORTS COMPLETE ==="
