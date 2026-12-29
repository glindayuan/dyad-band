#!/usr/bin/env bash
# Upload all 3 verified Dyad EVT-1 v3 (Base_Main v3 + Base_OptSub v3 + ChargeDock v2) .epro2 archives into the logged-in JLCEDA Pro online account.
set -euo pipefail

export DISPLAY="${DISPLAY:-:1}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
EXP_DIR="${EXP_DIR:-$SCRIPT_DIR/exports}"

OPEN_JSON=$(lceda-pro open --mode online --headless true | grep '^{' | tail -n 1)
echo "OPEN: $OPEN_JSON"
SID=$(python3 -c 'import sys,json; d=json.loads(sys.argv[1]); assert d.get("ok"), d; print(d["value"]["sessionId"])' "$OPEN_JSON")
trap 'lceda-pro session close --session "$SID" --destroy >/dev/null 2>&1 || true' EXIT

cat << 'EOF' > /tmp/check_and_import_epro2.js
const args = __CLI__.args || {};
// 1. Wait up to 15s for online user + teams to initialize
let user = {};
let teams = [];
for (let i = 0; i < 15; i++) {
  user = eda.sys_Environment.getUserInfo() || {};
  try {
    const t = await eda.dmt_Team.getAllTeamsInfo();
    if (Array.isArray(t) && t.length > 0) {
      teams = t;
      break;
    }
  } catch (e) {}
  await new Promise(r => setTimeout(r, 1000));
}
if (!user || (!user.uuid && !user.username) || !teams.length) {
  throw new Error('NOT_LOGGED_IN: JLCEDA Pro ONLINE mode is not logged into a cloud account yet (user=' + JSON.stringify(user) + ', teams=' + teams.length + ')');
}

// Pick personal team (prefer personal/first team)
const targetTeam = teams.find(t => t && (t.isPersonal || String(t.name || '').includes('个人') || String(t.name || '').includes(user.username || ''))) || teams[0];

// List existing projects to avoid duplicate uploads
const existingUuids = await eda.dmt_Project.getAllProjectsUuid(targetTeam.uuid) || [];
const existingNames = new Set();
for (const u of existingUuids) {
  try {
    const info = await eda.dmt_Project.getProjectInfo(u);
    if (info && info.friendlyName) existingNames.add(info.friendlyName);
  } catch (e) {}
}

if (args.checkOnly) {
  return {
    loggedIn: true,
    user: { username: user.username, nickname: user.nickname, uuid: user.uuid, customerCode: user.customerCode },
    targetTeam: { uuid: targetTeam.uuid, name: targetTeam.name },
    existingCount: existingUuids.length,
    existingNames: Array.from(existingNames)
  };
}

// Decode base64 .epro2 and import into online account
const binStr = atob(args.b64);
const bytes = new Uint8Array(binStr.length);
for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
const file = new File([bytes], args.fileName, { type: 'application/octet-stream' });

if (existingNames.has(args.friendlyName)) {
  return { skipped: true, reason: 'already_exists', friendlyName: args.friendlyName, teamUuid: targetTeam.uuid };
}

const imported = await eda.sys_FileManager.importProjectByProjectFile(
  file,
  'JLCEDA Pro',
  {
    importOption: 'ImportDocument',
    associateFootprint: true,
    associate3DModel: true
  },
  {
    operation: 'New Project',
    newProjectOwnerTeamUuid: targetTeam.uuid,
    newProjectName: args.projectName,
    newProjectFriendlyName: args.friendlyName,
    newProjectDescription: args.description
  }
);
return { imported, teamUuid: targetTeam.uuid, user: user.username };
EOF

echo "=== 1. Verifying online login status ==="
lceda-pro invoke --session "$SID" --timeout 60000 --args '{"checkOnly":true}' --code-file /tmp/check_and_import_epro2.js

upload_one() {
  local FILE_PATH="$1"
  local PROJ_NAME="$2"
  local FRIENDLY="$3"
  local DESC="$4"
  echo "=== Uploading $FRIENDLY ($FILE_PATH) ==="
  local PAYLOAD_FILE="/tmp/upload_payload_${PROJ_NAME}.json"
  python3 - "$FILE_PATH" "$PROJ_NAME" "$FRIENDLY" "$DESC" "$PAYLOAD_FILE" << 'PYEOF'
import base64, json, sys
from pathlib import Path
fp, pname, fname, desc, outp = sys.argv[1:6]
b64 = base64.b64encode(Path(fp).read_bytes()).decode("ascii")
Path(outp).write_text(json.dumps({
    "fileName": Path(fp).name,
    "projectName": pname,
    "friendlyName": fname,
    "description": desc,
    "b64": b64
}), encoding="utf-8")
PYEOF
  # Pass via file-embedded script to avoid ARG_MAX limits
  python3 - "$PAYLOAD_FILE" << 'PYEOF'
import sys
from pathlib import Path
payload = Path(sys.argv[1]).read_text(encoding="utf-8")
tpl = Path("/tmp/check_and_import_epro2.js").read_text(encoding="utf-8")
Path("/tmp/import_bound.js").write_text(tpl.replace("const args = __CLI__.args || {};", f"const args = {payload};", 1), encoding="utf-8")
PYEOF
  lceda-pro invoke --session "$SID" --timeout 180000 --code-file /tmp/import_bound.js
}

upload_one "$EXP_DIR/Dyad_V1_Base_Main_v3.epro2" \
  "Dyad_V1_Base_Main" \
  "Dyad_V1_Base_Main_v3" \
  "Dyad EVT-1 v3 腕带底座4层单面贴片主板 (25.0x21.0mm, nRF52840 + BMI270 + SPA06-003 + W25Q64JVXGIQ + DRV5032FA, R2=10k, 0 DRC)"

upload_one "$EXP_DIR/Dyad_V1_Base_OptSub_v3.epro2" \
  "Dyad_V1_Base_OptSub" \
  "Dyad_V1_Base_OptSub_v3" \
  "Dyad EVT-1 v3 可替换光学心率与医疗级皮温子板 (10.2x14.0x0.8mm 旋转90度, EM7028 + TMP117 + 6.40x0.90mm 隔热铣槽, 0 DRC)"

upload_one "$EXP_DIR/Dyad_V1_ChargeDock_v2.epro2" \
  "Dyad_V1_ChargeDock" \
  "Dyad_V1_ChargeDock_v2" \
  "Dyad Band EVT-1 v2 水平双位磁吸充电座PCB (适配 92.0x52.8x16.0mm 强磁底座 / 80x26mm 零改动复用, 6P Type-C + 500mA PPTC + SMF5.0A + 双3-Pin弹簧针, 0 DRC)"

echo "=== Closing session cleanly ==="
lceda-pro session close --session "$SID" --destroy
trap - EXIT
echo "ALL 3 PROJECTS UPLOADED TO ONLINE JLCEDA ACCOUNT!"
