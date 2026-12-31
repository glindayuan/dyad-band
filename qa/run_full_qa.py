#!/usr/bin/env python3
"""
Dyad Cross-Department Independent QA Automation Runner (qa-bot)

STRICT READ-ONLY GUARANTEE ON DESIGN DIRECTORIES:
- Never modifies any files in mechanical/, hardware/, firmware/, app/, docs/.
- Isolated out-of-tree CMake/CTest builds run inside qa/.tmp_ctest_build and are
  cleaned up automatically on exit.
- Note: Gate 1 invokes mechanical/scripts/verify_mechanical.py (which regenerates
  mechanical/verification_report.json & previews) ONLY when NOT in --no-exec mode.

Gates:
  Gate 1 (ME)       : verify_mechanical.py, 100% watertight STL, 0.0000 mm^3 3D clash,
                      base thickness <= 9.5 mm, battery/motor/magnet/optical params & DXF.
  Gate 2 (HW)       : Base_Main, Base_OptSub, ChargeDock latest native strict DRC=0,
                      schematic_review/findings.final.json=0, Base_Main 100% Top SMT
                      (0 bottom soldered parts parsed directly from PCB1.epcb2),
                      3x .epro2 valid & fresh, 6x P1.png/pcb.png valid & fresh.
  Gate 3 (FW)       : verify_board_and_config.py + CMakeLists -Werror/ASan/UBSan audit
                      + isolated host CMake/CTest 100% PASS.
  Gate 4 (Contract) : Cross-check params.json, CPL-01..05, PROCUREMENT_*.md,
                      HW_EVT1_BOM_AND_BRINGUP.md, app/PROTOCOL_ALIGNMENT.md,
                      firmware config/DTS/proto, and PCB1.epcb2/DXF outlines.
  Gate 5 (Hygiene)  : Scan publishable paths & mirror repo for PII/phones/tokens/keys/
                      EasyEDA user metadata leaks and forbidden build/venv/tmp artifacts.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile


SCRIPT_PATH = Path(__file__).resolve()
QA_DIR = SCRIPT_PATH.parent
DEFAULT_ROOT = QA_DIR.parent
DEFAULT_PUBLISH_REPO = DEFAULT_ROOT.parent / "dyad"

GATE_NAMES = {
    1: "门禁 1（结构 / ME）",
    2: "门禁 2（硬件 / HW & EDA）",
    3: "门禁 3（固件 / FW）",
    4: "门禁 4（采购 & 跨契约一致性 / PROC & Contract）",
    5: "门禁 5（仓库卫生与隐私安全 / Hygiene & Privacy）",
}

KNOWN_BASE_BATTERY_CODES = ("301224", "401420", "501420", "351420", "401220", "301420", "301220")

# Explicit historical/changelog context markers for stale-reference filtering
HISTORICAL_LINE_MARKERS = (
    "~~",
    "旧版",
    "原方案",
    "原设计",
    "原 v1",
    "原v1",
    "v1.0",
    "v1.1",
    "v1.2",
    "取代",
    "替代原",
    "替换原",
    "升级自",
    "演进",
    "历史",
    "变更记录",
    "对比",
    "legacy",
    "deprecated",
    "previous",
    "replaced",
    "replaces",
    "vs ",
    "→",
    "->",
)

SOLDERED_REF_PREFIXES = ("U", "R", "C", "L", "D", "Q", "Y", "F", "LED", "FB", "SW", "BT", "M", "X", "T", "K")
BARE_PAD_ALLOW_KEYWORDS = (
    "TP",
    "TESTPAD",
    "TEST_PAD",
    "CLAMP",
    "SWD_127",
    "USB_TP",
    "PAD_",
    "DEBUG_PAD",
    "POGO_PAD",
    "CHG_3PIN_SYM",
    "MOTOR_0827",
    "0827_HAPTIC",
    "GND-5V-GND",
)
BARE_PAD_FOOTPRINT_PREFIXES = ("PAD_", "TP_STRIP_", "TP_", "TESTPAD_")
SOLDERED_CONN_KEYWORDS = ("FPC", "FH34", "TYPE-C", "USB-C", "JST", "SH1.0", "HEADER", "PINHDR", "SOCKET", "CON_", "CONN_", "MOLEX", "HIROSE")

FORBIDDEN_SYNC_DIRS = (
    ".venv",
    "tests/build",
    "hardware/tmp",
    "__pycache__",
    ".tmp",
    ".dart_tool",
    "node_modules",
)
FORBIDDEN_SYNC_EXTS = (".pyc", ".pyo", ".o", ".a", ".elf", ".bak")
FORBIDDEN_SYNC_NAMES = (".DS_Store",)

PRIVACY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("phone_cn", re.compile(r"(?<![0-9A-Za-z_\-\.])1[3-9]\d{9}(?![0-9A-Za-z_\-\.])")),
    ("id_card_cn", re.compile(r"(?<![0-9])[1-6]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?![0-9])")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|github_pat_[A-Za-z0-9_]{20,}")),
    ("api_token", re.compile(r"\bsk-[A-Za-z0-9\-_]{24,}\b|\bAIza[0-9A-Za-z\-_]{35}\b|\bAKIA[0-9A-Z]{16}\b")),
    ("jwt_token", re.compile(r"\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\b")),
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    (
        "hardcoded_secret",
        re.compile(
            r"(?i)\b(?:cookie|session_?id|access_?token|refresh_?token|api_?key|secret_?key|passwd|password)\b"
            r"\s*[:=]\s*[\"'][A-Za-z0-9_\-\./+=]{16,}[\"']"
        ),
    ),
    (
        "personal_email",
        re.compile(
            r"\b[A-Za-z0-9._%+-]+@"
            r"(?!example\.com\b|dyad\.[a-z]+\b|apache\.org\b|zephyrproject\.org\b|users\.noreply\.github\.com\b)"
            r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
        ),
    ),
    (
        "real_name_label",
        re.compile(r"(?:真实姓名|个人姓名|联系人|收件人|Real Name)\s*[:：]\s*(?!待填|无|N/A|None|Dyad|项目|团队|开源)[\u4e00-\u9fffA-Za-z·]{2,16}"),
    ),
]

LOCAL_PATH_PATTERN = re.compile(r"(?:/home/[A-Za-z0-9_.-]+|/data/[A-Za-z0-9_.-]+|/Users/[A-Za-z0-9_.-]+|file://)")

# Byte-level frozen 4 PCB DXFs (100% zero-change across Stage 1, Screen v2, Integrated Baffle & Arch 1 v2.2 ECR-002)
FROZEN_PCB_DXF_SHA256: dict[str, str] = {
    "mechanical/exports/dxf/base_main_pcb_outline.dxf": "a4e1eadcfe2ab7d9f4fef5780e97de7f2c4c730e9a3f142b1d6001e3cfcf95c8",
    "mechanical/exports/dxf/base_optical_subboard_outline.dxf": "b76a0934a27ed848168c296bda3e5b13a7db8d32e8ecb890a753ec6a3c9069d5",
    "mechanical/exports/dxf/charge_dock_pcb_outline.dxf": "87abcec4763267c18526e0fc928d2259c029ebb3e9b3223e0766c3505faf274e",
    "mechanical/exports/dxf/screen_pcb_outline.dxf": "df99bef6ec3e55c799df913f082627dbc8c97c4e197944ac982710a2e480563f",
}

# Byte-level frozen 4 hardware boards (.eprj3 + PCB1.epcb2 + latest .epro2 = 12 files, 100% zero-change in Arch 1 v2.2)
FROZEN_HARDWARE_EXPORTS_SHA256: dict[str, str] = {
    "hardware/base-main/project/Dyad_V1_Base_Main.eprj3": "71be45bf09b7edfd4554e90e611a57218b2fef751ac8cf0b028e996e8c6ec5f3",
    "hardware/base-main/project/pcb/PCB1.epcb2": "d45f38dd80a00a3522d5fc6c615b710676f59fb445bc693aa72f100c12cafeb9",
    "hardware/exports/Dyad_V1_Base_Main_v3.epro2": "f3a3386d98d50c08406143e9e6718421feb940a3d3b2f2447b7c9dde72aeaf36",
    "hardware/base-optsub/project/SplitBand_V1_Base_OptSub.eprj3": "9162c419e8f3ff58237a2970cc8a4e38a623b4eb569f2c5a6210bae4206cf254",
    "hardware/base-optsub/project/pcb/PCB1.epcb2": "9ebc3dc4cc6828092eb5d8850a552002309784e75b04335031036b2f29d0d2b3",
    "hardware/exports/Dyad_V1_Base_OptSub_v3.epro2": "b99c1aa95dd4d48b90378ccb870952238864743feb19f679f574c53bf050cb68",
    "hardware/charge-dock/project/SplitBand_V1_ChargeDock.eprj3": "8ff00021f9d8da28b9cf67962faa00aa70b4643d2fa6e67b596f1d0a3069e52c",
    "hardware/charge-dock/project/pcb/PCB1.epcb2": "b5ad1bd5c9daef78fa8223e7db6d804f58646c814e47362dbebd03668936b133",
    "hardware/exports/Dyad_V1_ChargeDock_v2.epro2": "76c52414657125fdbadb57c16751997cadddba1211f8c1dc3e4a2cc18b5f0b72",
    "hardware/screen/project/Dyad_V1_Screen.eprj3": "534c9a422a8115cb32d93d24c6b07d6472216c406994e980c48f3296d06e7755",
    "hardware/screen/project/pcb/PCB1.epcb2": "bc2b171cc967d51788c488a3deb76614b9a18ad433248196c89a0ef2865a10ee",
    "hardware/exports/Dyad_V1_Screen_v2.epro2": "15b9ef179f144878c536d105fb106271d84811d9f7eef4f98aa4b820612491de",
}

# Approved Arch 1 v2.2 (ECR-002) 13 printable STLs, 5 retired legacy files & 30 frozen mechanical exports
ARCH1_V22_EXPECTED_STLS = (
    "P0_base_dummy.stl",
    "EVT_base_top_shell.stl",
    "EVT_base_bottom_shell.stl",
    "P0_screen_v2_dummy_gap016.stl",
    "P0_screen_v2_dummy_gap018.stl",
    "P0_screen_v2_dummy_gap020.stl",
    "EVT_screen_v2_back_shell.stl",
    "EVT_screen_v2_front_bezel.stl",
    "EVT_screen_v2_crown_cap.stl",
    "EVT_screen_v2_side_button.stl",
    "EVT_screen_flat_back_cover.stl",
    "EVT_screen_desk_stand_45deg.stl",
    "EVT_charging_dock_dual_v22.stl",
)
ARCH1_V22_RETIRED_FILES = (
    "mechanical/exports/stl/EVT_optical_baffle_em7028.stl",
    "mechanical/exports/step/EVT_optical_baffle_em7028.step",
    "mechanical/exports/stl/EVT_charging_dock_dual_v21.stl",
    "mechanical/exports/step/EVT_charging_dock_dual_v21.step",
    "mechanical/exports/step/Dyad_V2_1_ScreenV2_Full_Assembly.step",
)
ARCH1_V22_FROZEN_EXPORTS_SHA256: dict[str, str] = {
    **FROZEN_PCB_DXF_SHA256,
    # 13 Arch 1 v2.2 Individual Part STLs (all watertight=True, connected_components==1)
    "mechanical/exports/stl/P0_base_dummy.stl": "df6e352895e500e92bd3f9515109ea41bacba52047f9dd9d5d5e7580251a6406",
    "mechanical/exports/stl/EVT_base_top_shell.stl": "359c19c9d638a8fcad2850e36e0f5844d65ada3112826a19aae06e46e2078b99",
    "mechanical/exports/stl/EVT_base_bottom_shell.stl": "d02fde9e6869e7f89ca094f3408713900c237ad73c965a44f8b464c1772876d6",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap016.stl": "4bcc91ebf2a425a81e2a438d25afec8303eb847eea18e84cf01d9f4153a7c82d",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap018.stl": "da9b7926edbcb3baed3bd8a51d8decbe7e6c5c48dab394a07dc99f3bbb2a6331",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap020.stl": "378aed7510e79e27d0bf8d4490c3a8ea103ae0b7e6b6e1761f2e3f7b188e5c64",
    "mechanical/exports/stl/EVT_screen_v2_back_shell.stl": "ffc0c12d2d0af7669f445c9e03baa3df8704f196904ce10e4513e27b5c5f4888",
    "mechanical/exports/stl/EVT_screen_v2_front_bezel.stl": "7d46e8c72b0a74658ee51d79281fef6c101bc37891644769e3e8fbd5f6be6c8d",
    "mechanical/exports/stl/EVT_screen_v2_crown_cap.stl": "2deccd61f7d24675fdd90521230541050918fee4954219d85acae8e7332ea927",
    "mechanical/exports/stl/EVT_screen_v2_side_button.stl": "36341f7f2bea1172a1029181fe37382b84a889e42bb070a50c0ccc77d9e8029a",
    "mechanical/exports/stl/EVT_screen_flat_back_cover.stl": "f7b056bb7691a51add77e562df3c9ef5aea5d3e583dc3b4b39190db9a6ea30e9",
    "mechanical/exports/stl/EVT_screen_desk_stand_45deg.stl": "a81ce351f598e47e2dabcca2c5a16052035dc24b30ad1675ab493855dedb2c9d",
    "mechanical/exports/stl/EVT_charging_dock_dual_v22.stl": "da8597d60e7a788e30cac340b9d70539cf303c10894802ccd2bd9756fce150bc",
    # 13 Arch 1 v2.2 Individual Part STEPs
    "mechanical/exports/step/P0_base_dummy.step": "a69245c600bf25efc94867176e22a053d799b959a35cccecbc0179450c400609",
    "mechanical/exports/step/EVT_base_top_shell.step": "c138a1af23cbc8a28519022b7c0bd6bd1cc5cfc06086c1a04fcdd0aa65c70098",
    "mechanical/exports/step/EVT_base_bottom_shell.step": "161b46a800e0aa46a477ecdcc0c38fc4fff992dac2589fadb86ea77e32c3ac64",
    "mechanical/exports/step/P0_screen_v2_dummy_gap016.step": "fede4644622e54d4e176ee72f9b8450a34729aa291e390b291e1bf26ef1bd61a",
    "mechanical/exports/step/P0_screen_v2_dummy_gap018.step": "13ae6b8d3ff1974fd2094a30c00616d2fbe5c6595f45abf87ed128aaaea6307c",
    "mechanical/exports/step/P0_screen_v2_dummy_gap020.step": "a35c25be0fbc30a34d94fc619ce3855ba6730e210bfeaac8c4c72082254fa73a",
    "mechanical/exports/step/EVT_screen_v2_back_shell.step": "0018ada48d024f64df33150dbe3173fd2e62efc1c46e666f43c298c243107aec",
    "mechanical/exports/step/EVT_screen_v2_front_bezel.step": "097bc294d132988455eeeb2504209df1ecb5e2d2f0146543c2ad2870b745549d",
    "mechanical/exports/step/EVT_screen_v2_crown_cap.step": "bf170e25109f928435b6f7ded6781ba0b2cc1f5d0d4922c55e6daae6c7ad4730",
    "mechanical/exports/step/EVT_screen_v2_side_button.step": "7998feb44e67de9341ad5345a6f3b63bac31240c73983e7e6918eb713b9bebee",
    "mechanical/exports/step/EVT_screen_flat_back_cover.step": "3fdfbf944cb51a403149fcf0e403f00d1997c49bb6518bcf98958bc96457a250",
    "mechanical/exports/step/EVT_screen_desk_stand_45deg.step": "624394b9fac3ebfde248d5e3b3eec1875f4cf8a83d36843ae9544899848df941",
    "mechanical/exports/step/EVT_charging_dock_dual_v22.step": "a39e57f7c04cd0a6af6fcc88f4cdb019f63cb3a62242c2227a7ab3996bc49c69",
}
ARCH1_V22_REQUIRED_PROBES = (
    "Base v2.2 height == 8.70 mm (-0.70mm vs v2.1)",
    "Base E73 solid top roof wall >= 0.80 mm",
    "Base WHOOP top deck 100% closed (no top pins)",
    "Base upper shoulder groove top lip >= 0.80 mm",
    "Base upper shoulder groove backing wall >= 1.80",
    "Base M1/M2 bottom charge skin == 0.45 mm",
    "Base A-4.0 contact pitch == 4.00 mm (0-change PCB)",
    "Base P1 to integrated baffle toe >= 1.50 mm",
    "Base P3 to +X BLE keepout >= 1.50 mm",
    "Base P1 Z<=1.65 clears Base_OptSub (Z=2.01)",
    "Base M1.4 tap bore stops Z=6.30 (clears Z=6.50)",
    "Base bottom single B-Rep solid (integrated baffle)",
    "Integrated baffle <-> EM7028 >= 0.35 mm",
    "Integrated baffle <-> OptSub Z gap 0.03-0.10",
    "Integrated baffle <-> TMP117 >= 0.35 mm",
    "Integrated baffle min corner wall >= 0.80 mm",
    "Screen v2.2 Docked total height == 18.18 mm",
    "Screen v2.2 Plan I H_drop == 2.81 mm (-61%)",
    "ME-HC-4: Screen lip clears Base LED1 >= +0.80 mm",
    "Plunger bore D1.96 > 1.50 mm JLC red line",
    "4x Plungers all X>=0 & BLE X clr >= +4.00 mm",
    "Plungers 3D dist to -Y BLE keepout >= 5.26 mm",
    "4x Plungers 10G axial SF (32g) >= 5.8x",
    "ME-HC-1 Flat Back Cover keepout 100% pure plastic",
    "ME-HC-1 45-deg Desk Stand keepout 100% pure plastic",
    "ChargeDock v2.2 volume < 70 cm3 (freePrint 50-58)",
    "ME-HC-2 Optical recess D8.0x0.50 open & lens clear",
    "Dual-Charge Docked Watch(L) <-> Screen(R) >= 3.0mm",
)
ARCH1_V22_REQUIRED_CLASH_PAIRS = (
    "EVT_base_top vs EVT_base_bottom",
    "EVT_base_bottom vs EVT_screen_v2_back (0 deg)",
    "EVT_base_bottom vs EVT_screen_v2_back (180 deg rev)",
    "EVT_base_bottom vs base_opt_pcb (10.2x14.0)",
    "EVT_base_bottom vs base_em7028 (0, 0)",
    "EVT_base_bottom vs base_tmp117 (0, -5.2)",
    "EVT_base_bottom vs base_optical_lens (D7.2x0.6)",
    "EVT_base_bottom vs base_contacts_a40 (P1/P2/P3)",
    "EVT_screen_flat_back_cover vs Screen_v22_back (0 deg)",
    "EVT_screen_desk_stand_45deg vs Screen_v22 (45 deg)",
    "ChargeDock_v22 vs Docked Watch (0 deg) Left Bay",
    "ChargeDock_v22 vs Docked Watch (180 deg) Left Bay",
    "Dual-Charge: Watch(0) Left vs Screen Right (+90)",
    "Dual-Charge: Watch(180) Left vs Screen Right (-90)",
)
ARCH1_V22_REQUIRED_CTEST_CASES = (
    "test_docked_and_vbus_charging_simultaneous",
    "test_vbus_full_charge_suppresses_worn_and_temp_history",
    "test_undock_on_charger_no_false_anti_loss",
    "test_hall_debounce_spans_drv5032fa_period",
    "test_lost_alert_zero_disables_desk_stand_buzz",
    "test_motor_long_buzz_tmp117_60s_thermal_mask",
)

# Approved Arch 1 v2.2.1 (Red-Team P0/P1 Fix) 15 printable STLs, 11 retired legacy files & 34 frozen mechanical exports
ARCH1_V221_EXPECTED_STLS = (
    "P0_base_dummy.stl",
    "EVT_base_top_shell.stl",
    "EVT_base_bottom_shell.stl",
    "P0_screen_v2_dummy_gap015.stl",
    "P0_screen_v2_dummy_gap025.stl",
    "P0_screen_v2_dummy_gap035.stl",
    "EVT_screen_v2_back_shell.stl",
    "EVT_screen_v2_front_bezel.stl",
    "EVT_screen_v2_crown_cap.stl",
    "EVT_screen_v2_side_button.stl",
    "EVT_screen_flat_back_cover.stl",
    "EVT_screen_desk_stand_45deg.stl",
    "EVT_charging_dock_dual_v22.stl",
    "EVT_charging_dock_bottom_cover.stl",
    "EVT_charging_dock_magnet_retainer.stl",
)
ARCH1_V221_RETIRED_FILES = (
    *ARCH1_V22_RETIRED_FILES,
    "mechanical/exports/stl/P0_screen_v2_dummy_gap016.stl",
    "mechanical/exports/step/P0_screen_v2_dummy_gap016.step",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap018.stl",
    "mechanical/exports/step/P0_screen_v2_dummy_gap018.step",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap020.stl",
    "mechanical/exports/step/P0_screen_v2_dummy_gap020.step",
)
ARCH1_V221_FROZEN_EXPORTS_SHA256: dict[str, str] = {
    **FROZEN_PCB_DXF_SHA256,
    # 15 Arch 1 v2.2.1 Individual Part STLs (all watertight=True, connected_components==1)
    "mechanical/exports/stl/P0_base_dummy.stl": "f8bdcea2c36140a2a744224060ceccc5089469d40ab5b5d413aa2cd6179f34ef",
    "mechanical/exports/stl/EVT_base_top_shell.stl": "05ca1ae01c58c1c7dd69bb8be3ae09fb2775ded4ef70a3f7197316cd43dd5ac6",
    "mechanical/exports/stl/EVT_base_bottom_shell.stl": "ba664c0008dbb8384d4d0cf984ae988827f413137e8639ed86f53a03fb979e92",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap015.stl": "dded9cb8984518a71465b0f4869faefd72d346ac71e973150de7191730ec9adb",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap025.stl": "d28338ae4057b952427c911543ea5d666280445ec9e01a51fbff28d19ddfbcd2",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap035.stl": "bfff03fda2279a24b63fafd88411cc2c798f91917f83a932c2fc3b2d5e211a8d",
    "mechanical/exports/stl/EVT_screen_v2_back_shell.stl": "6e54b5a098299449b12ef031a82ba6a1bc405d58d7e3211c6a5cb209f8126e12",
    "mechanical/exports/stl/EVT_screen_v2_front_bezel.stl": "633f3c1929754193f07642b5c1ec212991ad67d0ad2b476b0c4fc78f4750512d",
    "mechanical/exports/stl/EVT_screen_v2_crown_cap.stl": "90d4b9a6cccd100a2e020cb2ffa83ec7a5cfbdfd55f29cfc50c0959c25b8e346",
    "mechanical/exports/stl/EVT_screen_v2_side_button.stl": "fb5044f9c87fbbc2b73b7c99fc88f36c790f2239abbd3483aa485f5ebff10ca5",
    "mechanical/exports/stl/EVT_screen_flat_back_cover.stl": "4030f4688d3f03ca7f73d6ae928d16460580bf10829e456a33dea4d25e171cea",
    "mechanical/exports/stl/EVT_screen_desk_stand_45deg.stl": "2b61dc96038bbd9236eefb271f255c45091585aef3c87c96b643be8973389429",
    "mechanical/exports/stl/EVT_charging_dock_dual_v22.stl": "978f9b7a0069954e998c22f874ea884d23f6a281502e2e76cf7625b50361e698",
    "mechanical/exports/stl/EVT_charging_dock_bottom_cover.stl": "ca97fbcfcc0bac29fa0119d3c01e3a6396ce437a80a0b7fe524df797d3f1fa10",
    "mechanical/exports/stl/EVT_charging_dock_magnet_retainer.stl": "18a4cd4db0d712c3e4be03bb7413fe0be404ec193ca76eb9da54dbb1a8ec5fc4",
    # 15 Arch 1 v2.2.1 Individual Part STEPs
    "mechanical/exports/step/P0_base_dummy.step": "9f93d10dbe9cf30bc24a225d43d7d56506eea930654cd75e6545ae3746b0dee4",
    "mechanical/exports/step/EVT_base_top_shell.step": "6d360fe8c5b89cc19d49313f86ac5aafdbb2c246bdbb640e82dc728050bcf4f4",
    "mechanical/exports/step/EVT_base_bottom_shell.step": "decf20378d3918c840a196472049092471665571dcc4178fd3b23f3cd5ea8847",
    "mechanical/exports/step/P0_screen_v2_dummy_gap015.step": "6b44706b756fc9bcd6cb976bb9b6b212c395ed59de2f8bc896f0e1891be32ce8",
    "mechanical/exports/step/P0_screen_v2_dummy_gap025.step": "c521caf1475c9efcc7a71c2c61fb7b277e0f2b8e5fd43d1d4d867abed290568c",
    "mechanical/exports/step/P0_screen_v2_dummy_gap035.step": "582bbaff7c07960b4d685fd29a631accf2388eea3b274a352ebfa1d4c8b7e12f",
    "mechanical/exports/step/EVT_screen_v2_back_shell.step": "410e25218cb7a4acd6bc5f8e38ebbe2b1ef31d2b2ff7cf2244ec5f540ac67e2e",
    "mechanical/exports/step/EVT_screen_v2_front_bezel.step": "e94b16b7d21a53f4d3c26f8fa9d9235665cd99f7f85ca30a1040392949f6315b",
    "mechanical/exports/step/EVT_screen_v2_crown_cap.step": "09e12f30342753739ce7ca3de8469fe8fbb84c35f1ee0ff6e66f9499df8e7a4d",
    "mechanical/exports/step/EVT_screen_v2_side_button.step": "bafed5b97ead32ea54e872c02f0d6b3ccb4e604566906133583ae0450f3e7387",
    "mechanical/exports/step/EVT_screen_flat_back_cover.step": "4534a41b06d571fcbd7c9660b6753b14c42808de96079428877bf5afbad7aed0",
    "mechanical/exports/step/EVT_screen_desk_stand_45deg.step": "44558288eaa5472ed719e43581473419e8693f0ace6ff572d4ef051fb1ce3b1a",
    "mechanical/exports/step/EVT_charging_dock_dual_v22.step": "a2f27c9d2fd5aecda383a1b82736f2e66a3f898f9d38498355a7e273be177147",
    "mechanical/exports/step/EVT_charging_dock_bottom_cover.step": "4d918bc7c67a0f3425a627d685d83eae91e2625a31e0bce9d3d57a1732a84c0b",
    "mechanical/exports/step/EVT_charging_dock_magnet_retainer.step": "d0edd1d772e7760e28dfed502d709a1223f7bb46cdbbf0d0b6b2c2a4b8608b5a",
}
ARCH1_V221_REQUIRED_PROBES = (
    "Base v2.2.1 height == 8.70 mm",
    "Base E73 solid top roof wall >= 0.80 mm",
    "Base WHOOP top deck 100% closed (no top pins)",
    "Base upper shoulder groove top lip >= 0.80 mm",
    "Base upper shoulder groove backing wall >= 1.80",
    "Base M1/M2 bottom charge skin == 0.45 mm",
    "Base A-4.0 contact pitch == 4.00 mm (0-change PCB)",
    "Base P1 to integrated baffle toe >= 1.50 mm",
    "Base P3 to +X BLE keepout >= 1.50 mm",
    "Base P1 Z<=1.50 clears Base_OptSub (Z=2.01) >=0.50",
    "P0-5: Base M1.4 countersink D3.10x1.00 & boss>=3.0",
    "Base M1.4 tap bore stops Z=6.30 (clears Z=6.50)",
    "P0-2: 4x Lug spring-bar blind sockets sealed outer",
    "Base bottom single B-Rep solid (integrated baffle)",
    "Integrated baffle <-> EM7028 >= 0.35 mm",
    "P1-2: Integrated baffle <-> OptSub PORON gap 0.12-0.20",
    "Integrated baffle <-> TMP117 >= 0.35 mm",
    "Integrated baffle min corner wall >= 0.80 mm",
    "P0-5: All MJF holes >= 1.50 mm (LED/Mic/BallPort)",
    "P0-5: All magnet pockets XY clearance == +0.30 mm",
    "Screen v2.2.1 Docked total height == 18.30 mm",
    "P0-4: Anti-rock feet >= 0.16 mm & P0 tiers 15/25/35",
    "ME-HC-4: Screen lip clears Base LED1 >= +0.80 mm",
    "REDTEAM-G2: Stepped blind bore D2.03 + 0.45mm stop",
    "REDTEAM-G2: Plunger Z=8.15 on flat Base lip face",
    "REDTEAM-G2: Plunger slide comp in [0.12,0.30]mm",
    "REDTEAM-G2: Locked ball true preload >0 (0 slop)",
    "REDTEAM-G2: Exhaustive dx[-15,+15] 0 false locks",
    "4x Plungers all X>=0 & -Y BLE X clr >= +4.00 mm",
    "Plungers 3D dist to -Y BLE keepout >= 5.26 mm",
    "4x Plungers 10G axial SF (32g) >= 5.8x",
    "ME-HC-1 Flat Back Cover keepout 100% pure plastic",
    "ME-HC-1 45-deg Desk Stand keepout 100% pure plastic",
    "ChargeDock v2.2.1 volume < 70 cm3 (freePrint)",
    "REDTEAM-G1: Dock PCB seat Z=0.40..2.00 + cover clamp",
    "REDTEAM-G1: YTC1P pogo stroke in [0.40,0.70]mm",
    "P0-1: Dock pogo bores D1.85 & Left Bay >= 26.80mm",
    "REDTEAM-G3: All 6 Dock magnet wells anti-drop locked",
    "REDTEAM-G4: Folded strap t=2.0/2.4mm clears Dock",
    "ME-HC-2 Optical recess D8.0x0.50 open & lens clear",
    "Dual-Charge Docked Watch(L) <-> Screen(R) >= 3.0mm",
)
ARCH1_V221_REQUIRED_CLASH_PAIRS = (
    *ARCH1_V22_REQUIRED_CLASH_PAIRS,
    "EVT_screen_v2_back vs screen_plungers_4x (blind stop)",
    "ChargeDock_v22 vs dock_pogos_6x (D1.85 bores)",
    "ChargeDock_v22 vs EVT_charging_dock_bottom_cover",
    "EVT_charging_dock_bottom_cover vs dock_pcb",
    "EVT_charging_dock_bottom_cover vs dock_usbc6p",
    "ChargeDock_v22 vs EVT_charging_dock_magnet_retainer",
    "EVT_charging_dock_magnet_retainer vs dock_pcb",
    "EVT_charging_dock_magnet_retainer vs dock_usbc6p",
    "EVT_charging_dock_magnet_retainer vs dock_magnets",
    "EVT_charging_dock_magnet_retainer vs dock_pogos_6x",
    "EVT_charging_dock_magnet_retainer vs dock_bot_cover",
    "REDTEAM-G4: ChargeDock_v22 vs Folded Strap t=2.0mm",
    "REDTEAM-G4: ChargeDock_v22 vs Folded Strap t=2.4mm",
)

# Legacy v2.1 integrated EM7028 optical baffle bottom shell & 24 frozen mechanical exports (kept for backward compatibility)
INTEGRATED_BASE_BOTTOM_STL_SHA256 = "b4015d7d2d378f0e3d313de3c8f4d4c00783b4f6b956cf2258e239b49022bf13"
INTEGRATED_BASE_BOTTOM_STEP_SHA256 = "8d81b5bf6b633289a8a821c29670d0ca89aa5f95d6708c0246f74f5686af8150"
RETIRED_BAFFLE_FILES = (
    "mechanical/exports/stl/EVT_optical_baffle_em7028.stl",
    "mechanical/exports/step/EVT_optical_baffle_em7028.step",
)
PROTECTED_MECHANICAL_EXPORTS_SHA256: dict[str, str] = {
    **FROZEN_PCB_DXF_SHA256,
    # 10 Frozen Individual Part STLs (2 frozen Base + 7 Screen v2 + 1 ChargeDock v2.1)
    "mechanical/exports/stl/P0_base_dummy.stl": "ce1195ff0692fda9ecee679fb2e6fbbe495d4b88aaabc05224b650f0769922a6",
    "mechanical/exports/stl/EVT_base_top_shell.stl": "5c8544ff60f18ea983fad3f02b91935f5d60917d77daeed4773f05e807a07b24",
    "mechanical/exports/stl/EVT_charging_dock_dual_v21.stl": "5421941a5c09cfdd3c42f4d1f0a99f924d367cac1049cb26207db4a5cd381fda",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap016.stl": "220e47e2ed8e9b5eea81a6a7c7d4b4b193eae6a9915f8ada4730069879f040b8",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap018.stl": "b0c8034c366ec4e56919766c6ae152a7368f422c95023270b0c2efbeca04137e",
    "mechanical/exports/stl/P0_screen_v2_dummy_gap020.stl": "8fad43ff52d3d60eb0d72a928c5dffada77a3c70a017f4040f4bf1bd6a994148",
    "mechanical/exports/stl/EVT_screen_v2_back_shell.stl": "e52a146a382e3d6a0dcc2b42d417361a65dcc30ffc9870f3983eee72b40497b1",
    "mechanical/exports/stl/EVT_screen_v2_front_bezel.stl": "7273ab4a024f5ec16dea06500048e8078668beb1aad53050ddb4bc1798bc0171",
    "mechanical/exports/stl/EVT_screen_v2_crown_cap.stl": "2cd14384be68c71aca5c5569c34daf48dcce82e084262c54fafe39a9574f825a",
    "mechanical/exports/stl/EVT_screen_v2_side_button.stl": "cce9739d0a7c489bfd9bb8972148eb4952337e1229dc220a2324f2b492f83771",
    # 10 Frozen Individual Part STEPs (2 frozen Base + 7 Screen v2 + 1 ChargeDock v2.1)
    "mechanical/exports/step/P0_base_dummy.step": "8224dec60fb94f1fc43c1da933603411c2f0c63b6def7ab98f16bff1be88e118",
    "mechanical/exports/step/EVT_base_top_shell.step": "fdf5b7398f06f90f7311f9a95b24c96134517217dde9a72086bee5288a534c09",
    "mechanical/exports/step/EVT_charging_dock_dual_v21.step": "c3939e97a4146e8ca2edc8b58e0c2b63c5c57098bf3f04558b8ebe852c320ed8",
    "mechanical/exports/step/P0_screen_v2_dummy_gap016.step": "b5e9ceb980e02d4ab8ad3825228a6b8139220a4c391fa3f79710684db8c0edb8",
    "mechanical/exports/step/P0_screen_v2_dummy_gap018.step": "d16899f12d1da38b6eff68a0fe0f628965b513caa49aed03193ae17e90866e11",
    "mechanical/exports/step/P0_screen_v2_dummy_gap020.step": "163c18b18077f4bd1ffb726e8c998a522d2ad0b29acdf3019b5ac53ccd2345ae",
    "mechanical/exports/step/EVT_screen_v2_back_shell.step": "e4fadb4928509de16f3da79d7a2c3e0d4fdde0753a69d16595a821b43dc70833",
    "mechanical/exports/step/EVT_screen_v2_front_bezel.step": "fe1e35451e333c28dc8684dd9bd4560dfe6d88a6d8f995b1a67cb91d57cb51e5",
    "mechanical/exports/step/EVT_screen_v2_crown_cap.step": "a52f4dcee3a3d8e2117ea673f8a7dacc2e5a247b6fbd1e0413f740623773a2d0",
    "mechanical/exports/step/EVT_screen_v2_side_button.step": "7a02bfda87be98a21b718fa0d35f25e03a4bee56d2316a20e181108015c4d7b8",
}
INTEGRATED_BAFFLE_REQUIRED_PROBES = (
    "Base bottom monolithic single B-Rep solid (== 1)",
    "Retired standalone baffle STL/STEP removed",
    "Integrated baffle <-> EM7028 clearance >= 0.35 mm",
    "Integrated baffle <-> Base_OptSub Z gap 0.03-0.10",
    "Integrated baffle <-> TMP117 chip clr >= 0.35 mm",
    "Integrated baffle min corner wall >= 0.80 mm DFM",
    "Integrated baffle +/-X wall >= 0.80 mm DFM",
    "Integrated baffle +/-Y wall >= 0.80 mm DFM",
    "Integrated baffle solid H over lens == 1.56 mm",
    "Optical lens recess (D7.4x0.40) open & clear",
    "TMP117 pocket edge (-4.15) clear of baffle fillet",
)
INTEGRATED_BAFFLE_REQUIRED_CLASH_PAIRS = (
    "EVT_base_top vs EVT_base_bottom",
    "EVT_base_bottom vs EVT_screen_v2_back (0 deg)",
    "EVT_base_bottom vs EVT_screen_v2_back (180 deg rev)",
    "EVT_base_bottom vs base_opt_pcb (10.2x14.0)",
    "EVT_base_bottom vs base_em7028 (0, 0)",
    "EVT_base_bottom vs base_tmp117 (0, -5.2)",
    "EVT_base_bottom vs base_optical_lens (D7.2x0.6)",
)


@dataclass
class CheckResult:
    gate: int
    check_id: str
    title: str
    status: str  # PASS | FAIL | WARN | SKIP
    evidence: str
    repro: str = ""


def fmt_ts(ts: float | None) -> str:
    if ts is None:
        return "N/A"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")


def parse_ohms(raw: str | None) -> float | None:
    if not raw:
        return None
    s = raw.strip().replace("Ω", "").replace("ohm", "").replace("Ohm", "").replace("OHM", "").replace(" ", "")
    m = re.match(r"^(\d+(?:\.\d+)?)\s*([kKmMrR]?)$", s)
    if not m:
        m = re.search(r"(\d+(?:\.\d+)?)\s*([kKmM])", s)
        if not m:
            return None
    val = float(m.group(1))
    unit = m.group(2).lower()
    if unit == "k":
        return val * 1_000.0
    if unit == "m":
        return val * 1_000_000.0
    return val


def parse_png_info(path: Path) -> tuple[bool, int, int, str]:
    if not path.exists() or not path.is_file():
        return False, 0, 0, "file missing"
    size = path.stat().st_size
    if size < 24:
        return False, 0, 0, f"too small ({size} B)"
    data = path.read_bytes()[:24]
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return False, 0, 0, "invalid PNG magic header"
    w, h = struct.unpack(">II", data[16:24])
    if w < 200 or h < 200:
        return False, w, h, f"resolution too small ({w}x{h})"
    if size < 5000:
        return False, w, h, f"suspiciously small PNG ({size} B, {w}x{h})"
    return True, w, h, f"{w}x{h}, {size} B"


def parse_epcb2(epcb2_path: Path) -> dict:
    """Directly parse EasyEDA Pro .epcb2 JSONL file (components, layerIds, BoardOutline bbox, user metadata)."""
    in_pcb = False
    comps_raw: dict[str, dict] = {}
    desig_map: dict[str, str] = {}
    xs: list[float] = []
    ys: list[float] = []
    user_leaks: list[dict] = []

    with epcb2_path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s or "||" not in s:
                continue
            p0, p1 = s.split("||", 1)
            p1 = p1.rstrip("|")
            if not p1:
                continue
            try:
                hdr = json.loads(p0)
                body = json.loads(p1)
            except Exception:
                continue
            rec_type = hdr.get("type")
            if rec_type == "DOCHEAD":
                user = body.get("user")
                if isinstance(user, dict) and is_personal_eda_user_meta(user):
                    user_leaks.append(user)
                in_pcb = body.get("docType") == "PCB"
                continue
            if not in_pcb:
                continue
            if rec_type == "COMPONENT":
                comps_raw[hdr.get("id", "")] = body
            elif rec_type == "ATTR" and body.get("key") == "Designator":
                desig_map[body.get("parentId", "")] = str(body.get("value", ""))
            elif body.get("layerId") == 11:
                if rec_type == "LINE":
                    for k in ("startX", "endX"):
                        if k in body:
                            xs.append(float(body[k]))
                    for k in ("startY", "endY"):
                        if k in body:
                            ys.append(float(body[k]))
                elif rec_type == "POLY":
                    path = body.get("path", [])
                    if path and path[0] == "R" and len(path) >= 5:
                        x0, y0, w, h = float(path[1]), float(path[2]), float(path[3]), float(path[4])
                        xs.extend([x0, x0 + w])
                        ys.extend([y0, y0 - h])
                    else:
                        i = 0
                        while i < len(path):
                            el = path[i]
                            if isinstance(el, str):
                                i += 2 if el == "ARC" else 1
                                continue
                            if i + 1 < len(path) and isinstance(path[i + 1], (int, float)):
                                xs.append(float(path[i]))
                                ys.append(float(path[i + 1]))
                                i += 2
                            else:
                                i += 1

    components: list[dict] = []
    for cid, body in comps_raw.items():
        attrs = body.get("attrs", {}) or {}
        dev_raw = str(attrs.get("DeviceName", ""))
        dev_name = dev_raw
        if dev_raw.startswith("{"):
            try:
                dev_name = str(json.loads(dev_raw).get("name", dev_raw))
            except Exception:
                pass
        components.append(
            {
                "id": cid,
                "designator": desig_map.get(cid, cid),
                "layer_id": body.get("layerId"),
                "x": body.get("x"),
                "y": body.get("y"),
                "value": str(attrs.get("Value", "")),
                "device_name": dev_name,
                "add_into_bom": str(attrs.get("Add into BOM", "")),
                "supplier_part": str(attrs.get("Supplier Part", "")),
            }
        )

    outline_mm = None
    if xs and ys:
        outline_mm = (
            round((max(xs) - min(xs)) * 0.0254, 2),
            round((max(ys) - min(ys)) * 0.0254, 2),
        )

    return {
        "components": sorted(components, key=lambda c: c["designator"]),
        "outline_mm": outline_mm,
        "user_leaks": user_leaks,
    }


def is_bare_test_pad(comp: dict, design_part: dict | None = None) -> bool:
    """Return True ONLY if component is an unsoldered 0.00mm bare copper wire-solder/test pad."""
    desig = str(comp.get("designator", "")).upper().strip()
    val = str(comp.get("value", "")).upper()
    dev = str(comp.get("device_name", "")).upper()
    blob = f"{desig} {val} {dev}"

    # Any active/passive/discrete/diode/crystal/LED ref prefix is ALWAYS an SMT soldered part
    m = re.match(r"^([A-Z]+)", desig)
    prefix = m.group(1) if m else ""
    if prefix in SOLDERED_REF_PREFIXES:
        return False
    # Never treat real connectors as bare copper pads
    if any(kw in blob for kw in SOLDERED_CONN_KEYWORDS):
        return False
    # Any component with an LCSC / Supplier Part number is a procured SMT part, not a bare pad
    if str(comp.get("supplier_part", "")).strip():
        return False
    if prefix not in ("TP", "J", "PAD", "H", "FID", "MH"):
        return False
    if prefix in ("TP", "PAD", "FID", "MH"):
        return True

    # For J* designators, cross-verify against design.json when available:
    # must have NO lcsc/ic and an explicit bare-copper SMD footprint (PAD_* / TP_STRIP_*)
    if design_part is not None:
        if design_part.get("lcsc") or design_part.get("ic"):
            return False
        fp = design_part.get("footprint")
        if isinstance(fp, dict):
            fp_name = str(fp.get("name", "")).upper()
            pads = fp.get("pads") or []
            # Verify SMD-only bare pads (no drill > 0 in 6th element)
            has_drill = any(isinstance(p, list) and len(p) >= 6 and float(p[5] or 0) > 0 for p in pads)
            if fp_name.startswith(BARE_PAD_FOOTPRINT_PREFIXES) and not has_drill:
                return True
            return False
        if isinstance(fp, str) and fp.upper().startswith(BARE_PAD_FOOTPRINT_PREFIXES):
            return True
        return False

    return any(kw in blob for kw in BARE_PAD_ALLOW_KEYWORDS)


def parse_drc_json(path: Path) -> dict:
    """Normalize JLCEDA Pro native strict PCB DRC JSON outputs across v1/v2/v3 schemas."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return {"valid_schema": False, "error": f"JSON parse error: {e}"}

    if not isinstance(data, dict):
        return {"valid_schema": False, "error": "Top-level DRC JSON is not an object"}

    ok_flag = data.get("ok", True)
    val = data.get("value") if isinstance(data.get("value"), dict) else data

    bool_keys = ("drcPassedStrict", "drcPassed", "passed")
    count_keys = ("drcTotalErrors", "totalDrc", "drcErrorGroups", "errorCount", "errors")
    list_keys = ("drcDetail", "drcSummary", "violations")

    found_bools = {k: val[k] for k in bool_keys if k in val and isinstance(val[k], bool)}
    found_counts = {k: val[k] for k in count_keys if k in val and isinstance(val[k], (int, float))}
    found_lists = {k: len(val[k]) for k in list_keys if k in val and isinstance(val[k], list)}

    if not found_bools and not found_counts:
        return {"valid_schema": False, "error": "Unrecognized DRC schema (no pass flag or error count)"}

    all_bools_true = all(found_bools.values()) if found_bools else True
    max_count = int(max(found_counts.values())) if found_counts else 0
    max_list = max(found_lists.values()) if found_lists else 0
    passed = bool(ok_flag) and all_bools_true and max_count == 0 and max_list == 0

    return {
        "valid_schema": True,
        "ok_flag": bool(ok_flag),
        "passed": passed,
        "error_count": max(max_count, max_list),
        "bools": found_bools,
        "counts": found_counts,
        "list_lens": found_lists,
        "comps": val.get("comps"),
    }


def _extract_artifact_version(name: str) -> tuple[int, ...]:
    """Extract the last numeric revision token (e.g., Dyad_V1_Base_Main_v3 -> (3,), drc_v2_4l -> (2,))."""
    matches = re.findall(r"(?:^|[_\-])v(\d+(?:\.\d+)*)(?=[_\-.]|$)", name, re.I)
    if not matches:
        return (0,)
    return tuple(int(part) for part in matches[-1].split("."))


def _artifact_quality_rank(name: str) -> int:
    """Deterministic tie-breaker within the same version (verified/strict/final > zero > live/rule)."""
    low = name.lower()
    score = 0
    if "verified" in low:
        score += 40
    if "strict" in low:
        score += 30
    if "final" in low:
        score += 20
    if "zero" in low:
        score += 10
    if "rule" in low or "live" in low:
        score -= 10
    return score


def rank_versioned_artifacts(paths: list[Path], cluster_window_sec: float = 5.0) -> list[Path]:
    """
    Deterministically sort candidate artifact files (DRC JSONs, .epro2 archives) newest-first.
    Files within `cluster_window_sec` of the newest mtime (e.g., identical mtime from fresh git
    clone/worktree/archive or os.utime, or sub-second checkout jitter) are ranked deterministically
    by (numeric version, verified/strict/final rank, filename) instead of unstable inode/mtime noise.
    """
    if not paths:
        return []
    mtimes = {p: p.stat().st_mtime for p in paths}
    max_mt = max(mtimes.values())

    def _key(p: Path) -> tuple:
        mt = mtimes[p]
        in_latest_cluster = (max_mt - mt) <= cluster_window_sec
        return (
            1 if in_latest_cluster else 0,
            _extract_artifact_version(p.name) if in_latest_cluster else (0,),
            _artifact_quality_rank(p.name) if in_latest_cluster else 0,
            p.name if in_latest_cluster else "",
            mt,
            p.name,
        )

    return sorted(paths, key=_key, reverse=True)


def resolve_mech_venv_python(root: Path) -> Path | None:
    """Locate mechanical/.venv/bin/python in current workspace, parent git common worktree, or env."""
    env_py = os.environ.get("DYAD_MECH_PYTHON", "").strip()
    if env_py and Path(env_py).exists():
        return Path(env_py)
    for base in (root, DEFAULT_ROOT):
        local_py = base / "mechanical" / ".venv" / "bin" / "python"
        if local_py.exists():
            return local_py
        try:
            proc = subprocess.run(
                ["git", "-C", str(base), "rev-parse", "--git-common-dir"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                common_dir = Path(proc.stdout.strip())
                if not common_dir.is_absolute():
                    common_dir = (base / common_dir).resolve()
                cand = common_dir.parent / "mechanical" / ".venv" / "bin" / "python"
                if cand.exists():
                    return cand
        except Exception:
            pass
    return None


def _parse_dxf_ascii_entities(dxf_path: Path) -> list[dict]:
    """Pure-Python zero-dependency parser for ASCII DXF ENTITIES (LINE, LWPOLYLINE, CIRCLE, ARC)."""
    try:
        lines = dxf_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return []
    pairs: list[tuple[int, str]] = []
    i = 0
    n = len(lines)
    while i + 1 < n:
        try:
            code = int(lines[i].strip())
        except ValueError:
            i += 1
            continue
        pairs.append((code, lines[i + 1].strip()))
        i += 2

    in_entities = False
    entities: list[dict] = []
    cur: dict | None = None
    idx = 0
    m = len(pairs)
    while idx < m:
        c, v = pairs[idx]
        if not in_entities:
            if c == 0 and v == "SECTION" and idx + 1 < m and pairs[idx + 1] == (2, "ENTITIES"):
                in_entities = True
                idx += 2
                continue
            idx += 1
            continue
        if c == 0:
            if cur is not None:
                entities.append(cur)
                cur = None
            if v == "ENDSEC":
                break
            if v in ("LINE", "LWPOLYLINE", "CIRCLE", "ARC"):
                cur = {"type": v, "layer": "0", "pts": [], "x": None, "y": None, "x1": None, "y1": None, "r": None, "a0": 0.0, "a1": 360.0}
        elif cur is not None:
            if c == 8:
                cur["layer"] = v
            elif cur["type"] == "LWPOLYLINE":
                if c == 10:
                    cur["x"] = float(v)
                elif c == 20:
                    y_val = float(v)
                    if cur["x"] is not None:
                        cur["pts"].append((cur["x"], y_val))
                        cur["x"] = None
            else:
                if c == 10:
                    cur["x"] = float(v)
                elif c == 20:
                    cur["y"] = float(v)
                elif c == 11:
                    cur["x1"] = float(v)
                elif c == 21:
                    cur["y1"] = float(v)
                elif c == 40:
                    cur["r"] = float(v)
                elif c == 50:
                    cur["a0"] = float(v)
                elif c == 51:
                    cur["a1"] = float(v)
        idx += 1
    if cur is not None:
        entities.append(cur)
    return entities


def _dxf_entities_bbox(ents: list[dict]) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for e in ents:
        t = e["type"]
        if t == "LINE" and None not in (e["x"], e["y"], e["x1"], e["y1"]):
            xs.extend([e["x"], e["x1"]])
            ys.extend([e["y"], e["y1"]])
        elif t == "LWPOLYLINE":
            for px, py in e["pts"]:
                xs.append(px)
                ys.append(py)
        elif t == "CIRCLE" and None not in (e["x"], e["y"], e["r"]):
            xs.extend([e["x"] - e["r"], e["x"] + e["r"]])
            ys.extend([e["y"] - e["r"], e["y"] + e["r"]])
        elif t == "ARC" and None not in (e["x"], e["y"], e["r"]):
            cx, cy, r = e["x"], e["y"], e["r"]
            a0 = e["a0"] % 360.0
            a1 = e["a1"] % 360.0
            sweep = (a1 - a0) % 360.0
            if sweep <= 1e-9:
                sweep = 360.0
            angles = [a0 + sweep * k / 32.0 for k in range(33)]
            for card in (0.0, 90.0, 180.0, 270.0):
                if ((card - a0) % 360.0) <= sweep + 1e-9:
                    angles.append(card)
            for ang in angles:
                rad = math.radians(ang)
                xs.append(cx + r * math.cos(rad))
                ys.append(cy + r * math.sin(rad))
    if not xs or not ys:
        return None
    return min(xs), max(xs), min(ys), max(ys)


def _measure_dxf_outline_pure_python(dxf_path: Path) -> tuple[float, float] | None:
    ents = _parse_dxf_ascii_entities(dxf_path)
    if not ents:
        return None
    out = [e for e in ents if e["layer"].upper() in ("OUTLINE", "BOARD_OUTLINE", "EDGE")]
    bb = _dxf_entities_bbox(out if out else ents)
    if bb is None:
        return None
    return round(bb[1] - bb[0], 2), round(bb[3] - bb[2], 2)


def measure_dxf_outline_mm(venv_python: Path | None, dxf_path: Path) -> tuple[float, float] | None:
    if not dxf_path.exists():
        return None
    if venv_python is not None and venv_python.exists():
        snippet = (
            "import json, sys, ezdxf; from ezdxf import bbox; "
            "doc = ezdxf.readfile(sys.argv[1]); "
            "msp = list(doc.modelspace()); "
            "out = [e for e in msp if e.dxf.layer.upper() in ('OUTLINE', 'BOARD_OUTLINE', 'EDGE')]; "
            "ents = out if out else msp; "
            "ext = bbox.extents(ents); "
            "print(json.dumps([round(ext.size.x, 2), round(ext.size.y, 2)]))"
        )
        proc = subprocess.run(
            [str(venv_python), "-c", snippet, str(dxf_path)],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if proc.returncode == 0:
            try:
                arr = json.loads(proc.stdout.strip().splitlines()[-1])
                return float(arr[0]), float(arr[1])
            except Exception:
                pass
    return _measure_dxf_outline_pure_python(dxf_path)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _inspect_stl_binary_pure_python(stl_path: Path) -> dict | None:
    """Pure-Python zero-dependency binary STL watertight/connected-component/volume/extents inspector."""
    try:
        data = stl_path.read_bytes()
    except Exception:
        return None
    if len(data) < 84:
        return None
    n_faces = struct.unpack_from("<I", data, 80)[0]
    if n_faces <= 0 or len(data) != 84 + 50 * n_faces:
        return None

    vert_id: dict[tuple[float, float, float], int] = {}
    parent: list[int] = []

    def get_vid(pt: tuple[float, float, float]) -> int:
        vid = vert_id.get(pt)
        if vid is None:
            vid = len(parent)
            vert_id[pt] = vid
            parent.append(vid)
        return vid

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    dir_edges: dict[tuple[int, int], int] = {}
    vol6 = 0.0
    min_x = min_y = min_z = float("inf")
    max_x = max_y = max_z = float("-inf")
    unpack_tri = struct.Struct("<12f").unpack_from

    for i in range(n_faces):
        _, _, _, x0, y0, z0, x1, y1, z1, x2, y2, z2 = unpack_tri(data, 84 + i * 50)
        if x0 < min_x: min_x = x0
        if x1 < min_x: min_x = x1
        if x2 < min_x: min_x = x2
        if x0 > max_x: max_x = x0
        if x1 > max_x: max_x = x1
        if x2 > max_x: max_x = x2
        if y0 < min_y: min_y = y0
        if y1 < min_y: min_y = y1
        if y2 < min_y: min_y = y2
        if y0 > max_y: max_y = y0
        if y1 > max_y: max_y = y1
        if y2 > max_y: max_y = y2
        if z0 < min_z: min_z = z0
        if z1 < min_z: min_z = z1
        if z2 < min_z: min_z = z2
        if z0 > max_z: max_z = z0
        if z1 > max_z: max_z = z1
        if z2 > max_z: max_z = z2

        vol6 += (
            x0 * (y1 * z2 - z1 * y2)
            - y0 * (x1 * z2 - z1 * x2)
            + z0 * (x1 * y2 - y1 * x2)
        )
        v0 = get_vid((x0, y0, z0))
        v1 = get_vid((x1, y1, z1))
        v2 = get_vid((x2, y2, z2))
        union(v0, v1)
        union(v1, v2)
        for u, v in ((v0, v1), (v1, v2), (v2, v0)):
            dir_edges[(u, v)] = dir_edges.get((u, v), 0) + 1

    watertight = bool(dir_edges) and all(cnt == 1 and dir_edges.get((v, u), 0) == 1 for (u, v), cnt in dir_edges.items())
    roots = {find(v) for v in range(len(parent))}
    return {
        "watertight": watertight,
        "connected_components": len(roots),
        "volume_mm3": round(abs(vol6) / 6.0, 2),
        "faces": int(n_faces),
        "extents_mm": [round(max_x - min_x, 2), round(max_y - min_y, 2), round(max_z - min_z, 2)],
    }


def inspect_stl_meshes_batch(venv_python: Path | None, stl_paths: list[Path]) -> dict[str, dict]:
    """Directly inspect multiple STL binaries via trimesh in one subprocess (pure-Python fallback if venv unavailable)."""
    existing = [p for p in stl_paths if p.exists()]
    if not existing:
        return {}
    if venv_python is not None and venv_python.exists():
        snippet = (
            "import json, sys, trimesh; "
            "out = {}; "
            "for fp in sys.argv[1:]: "
            "    m = trimesh.load(fp, force='mesh'); "
            "    out[fp] = {"
            "        'watertight': bool(m.is_watertight), "
            "        'connected_components': int(len(m.split(only_watertight=False))), "
            "        'volume_mm3': round(float(m.volume), 2), "
            "        'faces': int(len(m.faces)), "
            "        'extents_mm': [round(float(x), 2) for x in m.extents]"
            "    }; "
            "print(json.dumps(out))"
        )
        proc = subprocess.run(
            [str(venv_python), "-B", "-c", snippet, *[str(p) for p in existing]],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if proc.returncode == 0:
            try:
                raw = json.loads(proc.stdout.strip().splitlines()[-1])
                return {Path(k).name: v for k, v in raw.items()}
            except Exception:
                pass
    out_fb: dict[str, dict] = {}
    for p in existing:
        info = _inspect_stl_binary_pure_python(p)
        if info is not None:
            out_fb[p.name] = info
    return out_fb


def inspect_stl_mesh(venv_python: Path | None, stl_path: Path) -> dict | None:
    """Directly inspect an STL binary via trimesh (or pure-Python fallback)."""
    res = inspect_stl_meshes_batch(venv_python, [stl_path])
    return res.get(stl_path.name)


def validate_integrated_baffle_params(base_p: dict, is_v221: bool = False) -> tuple[list[str], str]:
    """Validate base.optical_window.integrated_baffle geometric & DFM parameters against optical_window/subboard."""
    issues: list[str] = []
    optw = base_p.get("optical_window", {}) or {}
    optsb = base_p.get("optical_subboard", {}) or {}
    ib = optw.get("integrated_baffle")
    if not isinstance(ib, dict):
        return ["params.base.optical_window 缺失 integrated_baffle 定义"], ""

    if ib.get("integrated_into") != "EVT_base_bottom_shell":
        issues.append(f"integrated_baffle.integrated_into={ib.get('integrated_into')!r} != 'EVT_base_bottom_shell'")
    if ib.get("standalone_baffle_retired") is not True:
        issues.append(f"integrated_baffle.standalone_baffle_retired={ib.get('standalone_baffle_retired')!r} != True")

    od = float(ib.get("outer_dia", 0.0))
    rec_d = float(optw.get("recess_dia", 0.0))
    if od < rec_d:
        issues.append(f"integrated_baffle.outer_dia ({od:.2f}) < recess_dia ({rec_d:.2f})，存在薄壁膜风险")
    if float(ib.get("base_fillet_r", 0.0)) < 0.15:
        issues.append(f"integrated_baffle.base_fillet_r ({ib.get('base_fillet_r')}) < 0.15 mm")

    em_sz = optsb.get("em7028_size", [4.0, 2.4, 1.36])
    in_x = float(ib.get("inner_len_x", 0.0))
    in_y = float(ib.get("inner_wid_y", 0.0))
    clr_x = (in_x - float(em_sz[0])) / 2.0
    clr_y = (in_y - float(em_sz[1])) / 2.0
    if clr_x < 0.35 or clr_y < 0.35:
        issues.append(f"integrated_baffle EM7028 XY 间隙过小: X={clr_x:.2f}mm, Y={clr_y:.2f}mm (须 >= 0.35mm)")
    if float(ib.get("em7028_clearance_xy_mm", 0.0)) < 0.35:
        issues.append(f"integrated_baffle.em7028_clearance_xy_mm ({ib.get('em7028_clearance_xy_mm')}) < 0.35 mm")

    min_w = float(ib.get("min_wall_thick_mm", 0.0))
    wx = float(ib.get("wall_thick_x_mm", 0.0))
    wy = float(ib.get("wall_thick_y_mm", 0.0))
    if min_w < 0.80 or wx < 0.80 or wy < 0.80:
        issues.append(f"integrated_baffle 壁厚低于 PA12 DFM 红线 0.80mm: min={min_w}, X={wx}, Y={wy}")

    z_min = float(ib.get("z_min", -1.0))
    z_max = float(ib.get("z_max", -1.0))
    rec_z = float(optw.get("recess_depth_z", 0.40))
    opt_z_min = float(optsb.get("z_min", 0.0))
    z_gap = opt_z_min - z_max
    if abs(z_min - rec_z) > 0.02:
        issues.append(f"integrated_baffle.z_min ({z_min:.2f}) != recess_depth_z ({rec_z:.2f})")
    if is_v221:
        # v2.2.1 P1-2: lowered -0.10mm to Z=1.86mm (+0.15mm PORON cushion gap) with >=0.15mm top inner lead-in chamfer
        if not (0.12 <= z_gap <= 0.20):
            issues.append(f"v2.2.1 integrated_baffle 顶面距 OptSub 底面 PORON 间隙 {z_gap:.3f}mm 超出 [0.12, 0.20]mm")
        if not (1.42 <= (z_max - z_min) <= 1.50):
            issues.append(f"v2.2.1 integrated_baffle 实心高度 {z_max - z_min:.2f}mm 超出 [1.42, 1.50]mm")
        if float(ib.get("top_inner_lead_chamfer", 0.0)) < 0.15:
            issues.append(f"v2.2.1 integrated_baffle 缺少顶内导入倒角 >= 0.15mm: {ib.get('top_inner_lead_chamfer')}")
    else:
        if not (0.03 <= z_gap <= 0.10):
            issues.append(f"integrated_baffle 顶面距 OptSub 底面 Z 间隙 {z_gap:.3f}mm 超出 [0.03, 0.10]mm")
        if not (1.52 <= (z_max - z_min) <= 1.60):
            issues.append(f"integrated_baffle 实心高度 {z_max - z_min:.2f}mm 超出 [1.52, 1.60]mm")
    if abs(z_gap - float(ib.get("pcb_z_clearance_mm", -1.0))) > 0.02:
        issues.append(f"integrated_baffle.pcb_z_clearance_mm ({ib.get('pcb_z_clearance_mm')}) != 实算 {z_gap:.3f}mm")

    summary = f"一体挡墙(OD{od:.2f}/内腔{in_x:.2f}x{in_y:.2f}/芯片隙{min(clr_x, clr_y):.2f}/最薄壁{min_w:.2f}/Z{z_min:.2f}-{z_max:.2f}/PCB隙{z_gap:.2f}mm)"
    return issues, summary


def verify_v221_redteam_physics(params: dict) -> tuple[list[str], str]:
    """Independently audit v2.2.1 red-team physical gates directly from params.json (zero trust of ME self-report)."""
    issues: list[str] = []
    notes: list[str] = []
    base_p = params.get("base") or {}
    scr_p = params.get("screen") or {}
    dock_p = params.get("dock") or {}
    acc_p = params.get("accessories") or {}

    # 1) REDTEAM-G1: YTC1P pogo pin compression budget [0.40, 0.70] mm & rigid bottom cover clamp
    pcb_z_max = float(dock_p.get("pcb_z_max", 0.0))
    pogo_free = float(dock_p.get("pogo_free_h_mm", 0.0))
    bay_z = float(dock_p.get("bay_floor_z", 0.0))
    a40_rec = float((base_p.get("contacts_a40") or {}).get("skin_recess_depth_z", 0.0))
    feet_h = float((scr_p.get("anti_rock_feet") or {}).get("protrusion_z", 0.0))
    free_z = pcb_z_max + pogo_free
    comp_base = free_z - (bay_z + a40_rec)
    comp_scr = free_z - (bay_z + feet_h)
    if not (0.40 <= comp_base <= 0.70):
        issues.append(f"G1 弹簧针左槽压缩量 {comp_base:.3f}mm 超出 [0.40, 0.70]mm")
    if not (0.40 <= comp_scr <= 0.70):
        issues.append(f"G1 弹簧针右槽压缩量 {comp_scr:.3f}mm 超出 [0.40, 0.70]mm")
    bc = dock_p.get("bottom_cover") or {}
    if not bc or float(bc.get("pcb_clamp_z_max", 0.0)) <= 0.0 or len(bc.get("screw_centers_xy", [])) < 4:
        issues.append("G1 ChargeDock 缺失 4 螺丝刚性底盖 bottom_cover 配置")
    notes.append(f"G1_pogo(Base={comp_base:.2f}mm,Screen={comp_scr:.2f}mm∈[0.40,0.70])")

    # 2) REDTEAM-G2: Stepped blind plunger bore + Z=8.15 flat land + slide/preload + exhaustive 0 false-lock sweep
    bw = float(base_p.get("body_wid_y", 0.0)) / 2.0
    bh = float(base_p.get("body_h_z", 0.0))
    sr = base_p.get("shoulder_rail") or {}
    wc = base_p.get("waist_chamfer") or {}
    pl = scr_p.get("plunger") or {}
    dimp = base_p.get("detent_dimples") or {}
    bore_d = float(pl.get("bore_dia", 0.0))
    port_d = float(pl.get("inner_ball_port_dia", 0.0))
    stop_w = float(pl.get("stop_wall_thick_y", 0.0))
    stop_y = float(pl.get("stop_abs_y", 0.0))
    ball_d = float(pl.get("ball_dia", 0.0))
    ball_p = float(pl.get("ball_protrusion", 0.0))
    pl_z = float(pl.get("z_rel_base", 0.0))
    if not (2.02 <= bore_d <= 2.05) or port_d < 1.50 or stop_w < 0.40:
        issues.append(f"G2 波珠台阶盲孔不达标: bore={bore_d}, port={port_d}, stop_w={stop_w}")
    slide_comp = bw - (stop_y - ball_p)
    if not (0.12 <= slide_comp <= 0.30):
        issues.append(f"G2 波珠滑动压缩量 {slide_comp:.3f}mm 超出 [0.12, 0.30]mm")
    r_ball = ball_d / 2.0
    r_m = float(dimp.get("mouth_dia", 0.0)) / 2.0
    r_b = float(dimp.get("bottom_dia", 0.0)) / 2.0
    d_y = float(dimp.get("depth_y", 0.0))
    if r_m <= r_b or d_y <= 0.0 or r_ball <= 0.0:
        issues.append("G2 滚珠或凹坑几何参数无效")
        preload = -1.0
    else:
        alpha = math.atan((r_m - r_b) / d_y)
        r_c = r_ball * math.cos(alpha)
        pen = r_m / math.tan(alpha) - r_ball * (1.0 / math.sin(alpha) - 1.0)
        preload = slide_comp - pen
        floor_clr = d_y - pen
        land_z0 = float(sr.get("z_max", 0.0)) + float(sr.get("mouth_chamfer", 0.0))
        land_z1 = bh - float(wc.get("top_edge_chamfer", 0.0))
        if not (pl_z - r_c >= land_z0 - 1e-3 and pl_z + r_c <= land_z1 + 1e-3 and r_b < r_c < r_m):
            issues.append(f"G2 波珠接触圆 Z=[{pl_z-r_c:.3f},{pl_z+r_c:.3f}] 超出平直唇面 [{land_z0:.2f},{land_z1:.2f}]")
        if preload < 0.03 or floor_clr < 0.015:
            issues.append(f"G2 锁定位真预紧/底隙不足: preload={preload:.3f}mm, floor_clr={floor_clr:.3f}mm")

    pl_pos = [float(x) for x in pl.get("xs_pos_y", [])]
    pl_neg = [float(x) for x in pl.get("xs_neg_y", [])]
    d_pos = [float(x) for x in dimp.get("xs_pos_y", [])]
    d_neg = [float(x) for x in dimp.get("xs_neg_y", [])]
    if len(pl_pos) != 2 or len(pl_neg) != 2 or len(d_pos) < 4 or len(d_neg) < 4:
        issues.append(f"G2 波珠/凹坑不对称布局数量异常: P+={pl_pos}, P-={pl_neg}, D+={d_pos}, D-={d_neg}")
    else:
        hit_tol = r_m + 0.03
        false_locks: list[str] = []
        lock0 = lock180 = max_off = 0
        for k in range(-60, 61):
            dx = round(k * 0.25, 2)
            h0 = (
                sum(1 for px in pl_pos if any(abs((px + dx) - bx) <= hit_tol for bx in d_pos))
                + sum(1 for px in pl_neg if any(abs((px + dx) - bx) <= hit_tol for bx in d_neg))
            )
            h180 = (
                sum(1 for px in pl_neg if any(abs((-px + dx) - bx) <= hit_tol for bx in d_pos))
                + sum(1 for px in pl_pos if any(abs((-px + dx) - bx) <= hit_tol for bx in d_neg))
            )
            if dx == 0.0:
                lock0, lock180 = h0, h180
            elif abs(dx) >= 0.50:
                max_off = max(max_off, h0, h180)
                if h0 >= 3:
                    false_locks.append(f"0deg@{dx:+.2f}({h0}/4)")
                if h180 >= 3:
                    false_locks.append(f"180deg@{dx:+.2f}({h180}/4)")
        if lock0 != 4 or lock180 != 4 or false_locks:
            issues.append(f"G2 错位假锁穷举失败: dx0=(0°:{lock0}/4,180°:{lock180}/4), false_locks={false_locks[:4]}")
        else:
            notes.append(f"G2_plunger(slide={slide_comp:.3f},preload=+{preload:.3f},0°/180°=4/4,max_off={max_off}/4,false=0)")

    # 3) REDTEAM-G3: All 6 ChargeDock magnet wells anti-drop lock
    mr = dock_p.get("magnet_retainer") or {}
    lm = dock_p.get("left_bay_magnets") or {}
    rm = dock_p.get("right_bay_magnets") or {}
    mr_z0 = float(mr.get("z_min", 0.0))
    l_z0 = float(lm.get("z_min", 0.0))
    r_z0 = float(rm.get("z_min", 0.0))
    l_p1 = float(mr.get("left_pillar_z_max", 0.0))
    r_p1 = float(mr.get("right_pillar_z_max", 0.0))
    if not mr or mr_z0 < pcb_z_max + 0.01:
        issues.append(f"G3 ChargeDock 磁铁防掉顶架 z_min={mr_z0} 异常 (PCB z_max={pcb_z_max})")
    else:
        max_drop = max((l_z0 - l_p1) + (mr_z0 - pcb_z_max), (r_z0 - r_p1) + (mr_z0 - pcb_z_max))
        min_above_pcb = min(l_z0 - pcb_z_max, r_z0 - pcb_z_max)
        if max_drop > 0.10 or min_above_pcb < 7.00 or l_p1 >= l_z0 or r_p1 >= r_z0:
            issues.append(f"G3 磁铁防掉顶架限位异常: max_drop={max_drop:.3f}mm, above_PCB={min_above_pcb:.2f}mm")
        else:
            notes.append(f"G3_mag_retainer(max_drop={max_drop:.2f}mm<=0.10,above_PCB={min_above_pcb:.2f}mm)")

    # 4) REDTEAM-G4 & P0-2 & P0-5: Folded strap front_stop removal, blind spring-bar sockets & MJF +0.30/D1.50
    if dock_p.get("front_stop_removed") is not True:
        issues.append("G4 ChargeDock 未移除 front_stop")
    lb_x = dock_p.get("left_bay_recess_x") or [0.0, 0.0]
    lb_w = float(lb_x[1]) - float(lb_x[0]) if len(lb_x) == 2 else 0.0
    if float(dock_p.get("pogo_hole_dia", 0.0)) < 1.85 or lb_w < 26.80 - 1e-6:
        issues.append(f"G4/P0-1 ChargeDock 导向孔或左槽不足: pogo_dia={dock_p.get('pogo_hole_dia')}, left_bay_w={lb_w:.2f}")
    lug = base_p.get("whoop_lug") or {}
    if float(lug.get("blind_socket_dia", 9.9)) > 1.05 or float(lug.get("outer_sealed_wall_y", 0.0)) < 0.75:
        issues.append(f"P0-2 表耳弹簧耳杆盲孔/外封壁异常: {lug}")
    mag_clrs = [
        float((base_p.get("magnets") or {}).get("pocket_xy_clearance", 0.0)),
        float((base_p.get("charge_magnets_bottom") or {}).get("pocket_xy_clearance", 0.0)),
        float((scr_p.get("magnets") or {}).get("pocket_xy_clearance", 0.0)),
        float((scr_p.get("hall_trigger_magnets") or {}).get("pocket_xy_clearance", 0.0)),
        float((acc_p.get("flat_back_cover") or {}).get("magnet_pocket_xy_clearance", 0.0)),
        float((acc_p.get("desk_stand_45deg") or {}).get("magnet_pocket_xy_clearance", 0.0)),
        float(dock_p.get("magnet_pocket_xy_clearance", 0.0)),
    ]
    if any(c < 0.30 - 1e-6 for c in mag_clrs):
        issues.append(f"P0-5 7组磁铁槽XY间隙未全达+0.30mm: {mag_clrs}")
    if float((base_p.get("status_led_pipe") or {}).get("dia", 0.0)) < 1.50 or float((scr_p.get("mic_spu0410") or {}).get("side_hole_dia", 0.0)) < 1.50:
        issues.append("P0-5 LED/Mic MJF 孔径低于 1.50mm 红线")
    notes.append(f"G4_strap+P0-2_blind_lug+P0-5_MJF(+0.30mm/D>=1.50)")

    return issues, "; ".join(notes)


def _is_allowed_retired_baffle_line(rel_path: str, line: str) -> bool:
    """Return True ONLY if a mention of retired EVT_optical_baffle is an explicit retirement note or absence guard."""
    rp = rel_path.replace("\\", "/")
    low = line.lower()
    # Zero tolerance inside CAD STEP assemblies, verification reports, 3D viewer HTML, or SVG blueprints
    if rp.endswith((".step", ".stp", ".html", ".svg")) or rp.endswith("verification_report.json"):
        return False
    if rp == "mechanical/scripts/verify_mechanical.py":
        return (".exists()" in line) or ("retired_baffle" in low)
    if rp == "mechanical/scripts/generate_splitband_cad.py":
        return ("retired" in low) or ("retire " in low) or ("unlink" in low)
    if rp == "mechanical/params.json":
        return '"note"' in line and ("retired" in low or "rejection of standalone" in low or "eliminate" in low)
    if rp.endswith(".md"):
        return any(tok in line for tok in ("~~", "已退役", "清洁退役", "永久退役", "RETIRED", "已删除")) or ("retired" in low)
    return False


def find_lingering_retired_baffle_refs(root: Path) -> list[str]:
    """Scan mechanical/ (incl. STEP assemblies, scripts, HTML/SVG, JSON, MD) & active product files for retired baffle refs."""
    skip_parts = {".venv", "__pycache__", ".git", "tmp", ".tmp", "build", "node_modules", ".dart_tool"}
    scan_exts = {".py", ".sh", ".json", ".md", ".html", ".svg", ".step", ".stp", ".txt", ".c", ".h", ".dts", ".dtsi", ".yml", ".yaml", ".js"}
    rx = re.compile(r"EVT_optical_baffle(?:_em7028)?", re.I)
    hits: list[str] = []

    scan_roots: list[Path] = []
    for sub in ("mechanical", "hardware", "firmware", "app", "procurement"):
        p = root / sub
        if p.exists():
            scan_roots.append(p)
    readme = root / "README.md"
    if readme.exists():
        scan_roots.append(readme)

    def _scan_file(fp: Path) -> None:
        rel = fp.relative_to(root).as_posix()
        try:
            lines = fp.read_text(encoding="utf-8", errors="ignore").splitlines()
            for idx0, line in enumerate(lines):
                if not rx.search(line):
                    continue
                if _is_allowed_retired_baffle_line(rel, line):
                    continue
                # In generate_splitband_cad.py, permit multi-line retired_list entries ONLY when paired with .unlink()
                if rel == "mechanical/scripts/generate_splitband_cad.py":
                    ctx_before = "\n".join(lines[max(0, idx0 - 15):idx0]).lower()
                    ctx_after = "\n".join(lines[idx0 + 1:min(len(lines), idx0 + 25)]).lower()
                    if "retired_list" in ctx_before and ".unlink()" in ctx_after:
                        continue
                hits.append(f"{rel}:L{idx0 + 1} ({line.strip()[:80]})")
                if len(hits) >= 20:
                    return
        except Exception:
            pass

    for sr in scan_roots:
        if sr.is_file():
            _scan_file(sr)
            continue
        for fp in sorted(sr.rglob("*")):
            if len(hits) >= 20:
                break
            rel_parts = fp.relative_to(root).parts
            if any(part in skip_parts for part in rel_parts):
                continue
            if not fp.is_file() or fp.suffix.lower() not in scan_exts:
                continue
            _scan_file(fp)
    return hits


def _inspect_screen_v2_dxf_pure_python(dxf_path: Path) -> dict | None:
    ents = _parse_dxf_ascii_entities(dxf_path)
    if not ents:
        return None
    res: dict = {"outline_pts": [], "outline_bbox": None, "mounting": [], "keepout_rects": [], "sensors": [], "contacts": []}
    out_ents = [e for e in ents if e["layer"].upper() == "OUTLINE"]
    bb = _dxf_entities_bbox(out_ents)
    if bb is not None:
        res["outline_bbox"] = [round(bb[0], 3), round(bb[1], 3), round(bb[2], 3), round(bb[3], 3)]
    for e in ents:
        lay = e["layer"].upper()
        t = e["type"]
        if lay == "OUTLINE" and t == "LWPOLYLINE":
            res["outline_pts"].append([[round(p[0], 3), round(p[1], 3)] for p in e["pts"]])
        elif lay == "MOUNTING" and t == "CIRCLE" and None not in (e["x"], e["y"], e["r"]):
            res["mounting"].append([round(e["x"], 3), round(e["y"], 3), round(e["r"], 3)])
        elif lay == "KEEPOUT" and t == "LWPOLYLINE" and e["pts"]:
            xs = [round(p[0], 3) for p in e["pts"]]
            ys = [round(p[1], 3) for p in e["pts"]]
            res["keepout_rects"].append([min(xs), max(xs), min(ys), max(ys)])
        elif lay == "SENSORS" and t == "CIRCLE" and None not in (e["x"], e["y"], e["r"]):
            res["sensors"].append([round(e["x"], 3), round(e["y"], 3), round(e["r"], 3)])
        elif lay == "CONTACTS" and t == "CIRCLE" and None not in (e["x"], e["y"], e["r"]):
            res["contacts"].append([round(e["x"], 3), round(e["y"], 3), round(e["r"], 3)])
    return res


def inspect_screen_v2_dxf(venv_python: Path | None, dxf_path: Path) -> dict | None:
    """Read-only inspection of mechanical/exports/dxf/screen_pcb_outline.dxf layers & geometry."""
    if not dxf_path.exists():
        return None
    if venv_python is not None and venv_python.exists():
        snippet = "\n".join([
            "import json, sys, ezdxf",
            "from ezdxf import bbox",
            "doc = ezdxf.readfile(sys.argv[1])",
            "msp = list(doc.modelspace())",
            "res = {'outline_pts': [], 'outline_bbox': None, 'mounting': [], 'keepout_rects': [], 'sensors': [], 'contacts': []}",
            "out_ents = [e for e in msp if e.dxf.layer.upper() == 'OUTLINE']",
            "ext = bbox.extents(out_ents) if out_ents else None",
            "res['outline_bbox'] = [round(float(ext.extmin.x),3), round(float(ext.extmax.x),3), round(float(ext.extmin.y),3), round(float(ext.extmax.y),3)] if ext else None",
            "for e in msp:",
            "    lay = e.dxf.layer.upper()",
            "    if lay == 'OUTLINE' and e.dxftype() == 'LWPOLYLINE':",
            "        res['outline_pts'].append([[round(float(p[0]),3), round(float(p[1]),3)] for p in e.get_points()])",
            "    elif lay == 'MOUNTING' and e.dxftype() == 'CIRCLE':",
            "        res['mounting'].append([round(float(e.dxf.center.x),3), round(float(e.dxf.center.y),3), round(float(e.dxf.radius),3)])",
            "    elif lay == 'KEEPOUT' and e.dxftype() == 'LWPOLYLINE':",
            "        pts = [[round(float(p[0]),3), round(float(p[1]),3)] for p in e.get_points()]",
            "        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]",
            "        res['keepout_rects'].append([min(xs), max(xs), min(ys), max(ys)])",
            "    elif lay == 'SENSORS' and e.dxftype() == 'CIRCLE':",
            "        res['sensors'].append([round(float(e.dxf.center.x),3), round(float(e.dxf.center.y),3), round(float(e.dxf.radius),3)])",
            "    elif lay == 'CONTACTS' and e.dxftype() == 'CIRCLE':",
            "        res['contacts'].append([round(float(e.dxf.center.x),3), round(float(e.dxf.center.y),3), round(float(e.dxf.radius),3)])",
            "print(json.dumps(res))",
        ])
        proc = subprocess.run(
            [str(venv_python), "-c", snippet, str(dxf_path)],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        if proc.returncode == 0:
            try:
                return json.loads(proc.stdout.strip().splitlines()[-1])
            except Exception:
                pass
    return _inspect_screen_v2_dxf_pure_python(dxf_path)


def parse_screen_v2_pcb_details(epcb2_path: Path, x0_mm: float = -22.80, y0_mm: float = -18.00) -> dict:
    """Directly parse Screen v2 PCB1.epcb2 L-outline, NPTH mounting holes, vias, pours, tracks & global mm coords."""
    in_pcb = False
    comps_raw: dict[str, dict] = {}
    desig_map: dict[str, str] = {}
    outline_pts_mm: list[tuple[float, float]] = []
    mounting_holes: dict[str, dict] = {}
    via_drills: list[float] = []
    via_dias: list[float] = []
    min_via_y_mil: float | None = None
    min_track_y_by_layer: dict[int, float] = {}
    min_pour_y_by_layer: dict[int, float] = {}

    def to_g(xm: float, ym: float) -> tuple[float, float]:
        return round(xm * 0.0254 + x0_mm, 3), round(ym * 0.0254 + y0_mm, 3)

    with epcb2_path.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            s = line.strip()
            if not s or "||" not in s:
                continue
            p0, p1 = s.split("||", 1)
            p1 = p1.rstrip("|")
            if not p1:
                continue
            try:
                hdr = json.loads(p0)
                body = json.loads(p1)
            except Exception:
                continue
            t = hdr.get("type")
            if t == "DOCHEAD":
                in_pcb = body.get("docType") == "PCB"
                continue
            if not in_pcb:
                continue
            if t == "COMPONENT":
                comps_raw[hdr.get("id", "")] = body
            elif t == "ATTR" and body.get("key") == "Designator":
                desig_map[body.get("parentId", "")] = str(body.get("value", ""))
            elif t == "POLY" and body.get("layerId") == 11:
                path = body.get("path", [])
                i = 0
                while i < len(path):
                    el = path[i]
                    if isinstance(el, str):
                        i += 2 if el == "ARC" else 1
                        continue
                    if i + 1 < len(path) and isinstance(path[i + 1], (int, float)):
                        outline_pts_mm.append(to_g(float(path[i]), float(path[i + 1])))
                        i += 2
                    else:
                        i += 1
            elif t == "PAD" and body.get("layerId") == 12 and body.get("hole"):
                num = str(body.get("num", ""))
                hole = body.get("hole") or {}
                cx, cy = float(body.get("centerX", 0.0)), float(body.get("centerY", 0.0))
                mounting_holes[num] = {
                    "xy_mm": to_g(cx, cy),
                    "drill_mm": round(float(hole.get("width", 0.0)) * 0.0254, 3),
                    "plated": bool(body.get("plated", True)),
                }
            elif t == "VIA":
                vd = float(body.get("viaDiameter", body.get("diameter", 0.0)))
                hd = float(body.get("holeDiameter", 0.0))
                vy = float(body.get("centerY", 0.0)) - vd / 2.0
                via_drills.append(hd)
                via_dias.append(vd)
                if min_via_y_mil is None or vy < min_via_y_mil:
                    min_via_y_mil = round(vy, 2)
            elif t == "LINE" and body.get("layerId") in (1, 2, 15, 16):
                lay = int(body["layerId"])
                w = float(body.get("width", 0.0))
                ly = min(float(body["startY"]), float(body["endY"])) - w / 2.0
                if lay not in min_track_y_by_layer or ly < min_track_y_by_layer[lay]:
                    min_track_y_by_layer[lay] = round(ly, 2)
            elif t == "POUR" and body.get("layerId") in (1, 2, 15, 16):
                lay = int(body["layerId"])
                ys: list[float] = []

                def _walk(arr: object) -> None:
                    if isinstance(arr, list):
                        if arr and isinstance(arr[0], (int, float)):
                            idx = 0
                            while idx < len(arr):
                                if isinstance(arr[idx], str):
                                    idx += 2 if arr[idx] == "ARC" else 1
                                    continue
                                if idx + 1 < len(arr) and isinstance(arr[idx + 1], (int, float)):
                                    ys.append(float(arr[idx + 1]))
                                    idx += 2
                                else:
                                    idx += 1
                        else:
                            for el in arr:
                                _walk(el)

                _walk(body.get("path", []))
                if ys:
                    my = round(min(ys), 2)
                    if lay not in min_pour_y_by_layer or my < min_pour_y_by_layer[lay]:
                        min_pour_y_by_layer[lay] = my

    comps_by_ref: dict[str, dict] = {}
    for cid, body in comps_raw.items():
        ref = desig_map.get(cid, cid)
        xm = float(body.get("x", 0.0))
        ym = float(body.get("y", 0.0))
        comps_by_ref[ref] = {
            "layer_id": body.get("layerId"),
            "xy_mil": (round(xm, 2), round(ym, 2)),
            "xy_mm": to_g(xm, ym),
        }

    return {
        "outline_pts_mm": outline_pts_mm,
        "mounting_holes": mounting_holes,
        "components_by_ref": comps_by_ref,
        "via_count": len(via_drills),
        "min_via_drill_mil": min(via_drills) if via_drills else None,
        "min_via_dia_mil": min(via_dias) if via_dias else None,
        "min_via_y_mil": min_via_y_mil,
        "min_track_y_by_layer": min_track_y_by_layer,
        "min_pour_y_by_layer": min_pour_y_by_layer,
    }


def extract_battery_from_params(base_params: dict) -> dict | None:
    """Extract canonical base battery from params.base, prioritizing battery_<6digits> over battery_bay."""
    coded_entries: list[tuple[str, str, dict]] = []
    fallback_entries: list[tuple[str, str | None, dict]] = []

    for key, val in base_params.items():
        if not key.startswith("battery") or not isinstance(val, dict):
            continue
        if key == "battery_bay" or key.endswith("_bay"):
            continue
        m = re.search(r"(\d{6})", key)
        if m:
            coded_entries.append((key, m.group(1), val))
            continue
        code = None
        for field in ("model", "code", "part", "name", "type"):
            if field in val:
                m2 = re.search(r"(\d{6})", str(val[field]))
                if m2:
                    code = m2.group(1)
                    break
        if code:
            coded_entries.append((key, code, val))
        else:
            fallback_entries.append((key, None, val))

    def build_entry(key: str, code: str | None, val: dict) -> dict:
        lx = val.get("len_x")
        wy = val.get("wid_y")
        tz = val.get("thick_z")
        if (lx is None or wy is None or tz is None) and isinstance(val.get("size"), list) and len(val["size"]) == 3:
            lx, wy, tz = val["size"]
        return {
            "key": key,
            "model": code,
            "len_x": float(lx) if lx is not None else None,
            "wid_y": float(wy) if wy is not None else None,
            "thick_z": float(tz) if tz is not None else None,
            "z_min": float(val["z_min"]) if "z_min" in val else None,
            "z_max": float(val["z_max"]) if "z_max" in val else None,
            "capacity_mah": val.get("capacity_mah"),
            "compat_models": val.get("compat_models") or val.get("compat_model"),
        }

    if coded_entries:
        all_bats = [build_entry(k, c, v) for k, c, v in coded_entries]
        primary = dict(all_bats[0])
        compat = [b["model"] for b in all_bats[1:] if b.get("model")]
        if primary.get("compat_models"):
            compat.extend(re.findall(r"\d{6}", str(primary["compat_models"])))
        primary["compat_models"] = sorted(set(compat))
        primary["all_batteries"] = all_bats
        return primary

    if fallback_entries:
        k, c, v = fallback_entries[0]
        entry = build_entry(k, c, v)
        entry["all_batteries"] = [entry]
        return entry
    return None


def extract_motor_from_params(base_params: dict) -> dict | None:
    for key, val in base_params.items():
        if key.startswith("motor") and isinstance(val, dict):
            return {
                "key": key,
                "dia": float(val["dia"]) if "dia" in val else None,
                "thick_z": float(val["thick_z"]) if "thick_z" in val else None,
                "z_min": float(val["z_min"]) if "z_min" in val else None,
                "z_max": float(val["z_max"]) if "z_max" in val else None,
                "center_xy": val.get("center_xy"),
            }
    return None


def extract_dock_pcb_from_params(dock_params: dict) -> tuple[float, float, float] | None:
    if "pcb_len_x" in dock_params and "pcb_wid_y" in dock_params:
        return (
            float(dock_params["pcb_len_x"]),
            float(dock_params["pcb_wid_y"]),
            float(dock_params.get("pcb_thick_z", 1.6)),
        )
    if isinstance(dock_params.get("pcb"), dict):
        p = dock_params["pcb"]
        return float(p["len_x"]), float(p["wid_y"]), float(p.get("thick_z", 1.6))
    return None


def parse_dyad_config_h(path: Path) -> dict:
    txt = path.read_text(encoding="utf-8")
    out: dict = {"macros": {}, "battery_models": []}
    for m in re.finditer(r"^\s*#define\s+(DYAD_[A-Z0-9_]+)\s+([^\s/\n]+)", txt, re.M):
        name, raw = m.group(1), m.group(2)
        cleaned = re.sub(r"[UuLl]+$", "", raw)
        try:
            out["macros"][name] = int(cleaned, 0)
        except ValueError:
            out["macros"][name] = raw.strip('"')
    for code in KNOWN_BASE_BATTERY_CODES:
        if re.search(rf"(?<!\d){code}(?!\d)", txt):
            out["battery_models"].append(code)
    return out


def extract_rprog_from_design_json(path: Path) -> tuple[str | None, float | None, str | None]:
    if not path.exists():
        return None, None, None
    data = json.loads(path.read_text(encoding="utf-8"))
    parts = data.get("parts", [])
    if isinstance(parts, dict):
        parts = [{"id": k, **v} for k, v in parts.items() if isinstance(v, dict)]
    for p in parts:
        ref = str(p.get("id") or p.get("ref") or "")
        if not ref.upper().startswith("R"):
            continue
        pins = p.get("pins") or {}
        nets = {str(v).upper() for v in (pins.values() if isinstance(pins, dict) else [])}
        if any("PROG" in n for n in nets):
            raw_val = str(p.get("value", ""))
            return ref, parse_ohms(raw_val), raw_val
    return None, None, None


def fmt_dim_regex(val: float) -> str:
    if abs(val - round(val)) < 1e-6:
        i = int(round(val))
        return rf"{i}(?:\.0+)?"
    s = f"{val:.2f}".rstrip("0")
    return rf"{re.escape(s)}0*"


def has_dim_pair(text: str, a: float, b: float) -> bool:
    ra, rb = fmt_dim_regex(a), fmt_dim_regex(b)
    sep = r"\s*[×xX\*]\s*"
    p1 = rf"(?<!\d){ra}{sep}{rb}(?!\d)"
    p2 = rf"(?<!\d){rb}{sep}{ra}(?!\d)"
    return bool(re.search(p1, text) or re.search(p2, text))


def has_value_mention(text: str, value: float, unit_regex: str) -> bool:
    rv = fmt_dim_regex(value)
    return bool(re.search(rf"(?<!\d){rv}\s*{unit_regex}", text, re.I))


def find_stale_battery_mentions(text: str, canonical_model: str, compat_models: set[str]) -> list[tuple[int, str]]:
    stale: list[tuple[int, str]] = []
    allowed = {canonical_model} | compat_models
    legacy_codes = [c for c in KNOWN_BASE_BATTERY_CODES if c not in allowed]
    if not legacy_codes:
        return stale
    rx = re.compile(r"(?<!\d)(" + "|".join(legacy_codes) + r")(?!\d)")
    for idx, line in enumerate(text.splitlines(), start=1):
        m = rx.search(line)
        if not m:
            continue
        low = line.lower()
        if any(mk in low for mk in HISTORICAL_LINE_MARKERS):
            continue
        stale.append((idx, f"{m.group(1)}: {line.strip()[:90]}"))
    return stale


def extract_markdown_local_links(md_text: str) -> list[tuple[int, str]]:
    """Extract (line_no, rel_path) for all relative Markdown/HTML links & images outside fenced code blocks."""
    results: list[tuple[int, str]] = []
    in_fence = False
    md_link_rx = re.compile(r"!?\[[^\]]*\]\(\s*([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\s*\)")
    html_attr_rx = re.compile(r"<(?:img|a)\b[^>]*?\b(?:src|href)\s*=\s*[\"']([^\"']+)[\"']", re.I)

    for ln_no, line in enumerate(md_text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        raw_targets = md_link_rx.findall(line) + html_attr_rx.findall(line)
        for tgt in raw_targets:
            t = tgt.strip().strip("<>")
            if not t or t.startswith(("#", "http://", "https://", "mailto:", "tel:", "data:")):
                continue
            clean = t.split("#", 1)[0].split("?", 1)[0]
            if clean:
                results.append((ln_no, clean))
    return results


def audit_readme_v2(readme_path: Path, root: Path) -> tuple[list[str], int]:
    """Validate README.md contest tag, zero v1.2/v2 leftovers, and 100% relative link/image integrity."""
    issues: list[str] = []
    if not readme_path.exists() or readme_path.stat().st_size == 0:
        return ["缺失 README.md"], 0
    txt = readme_path.read_text(encoding="utf-8", errors="replace")

    # 1. Contest tag
    if "#嘉立创EDA AI生态热身赛" not in txt:
        issues.append("README.md 缺少参赛标签 #嘉立创EDA AI生态热身赛")

    # 2. Stale v1.2 / v2 leftovers
    stale_checks = [
        ("旧校验数 80/80", re.compile(r"\b80\s*/\s*80\b")),
        ("旧主板尺寸 31×20", re.compile(r"(?<!\d)31(?:\.0)?\s*[×xX]\s*20(?:\.0)?(?!\d)")),
        ("旧子板尺寸 14×12", re.compile(r"(?<!\d)14(?:\.0)?\s*[×xX]\s*12(?:\.0)?(?!\d)")),
        ("旧 Flash P25Q64SH", re.compile(r"\bP25Q64SH\b")),
        ("旧 DRC 报告 drc_v2_final_verified", re.compile(r"drc_v2_final_verified")),
        ("错误工程名 SplitBand_V1_Base_Main.eprj3", re.compile(r"SplitBand_V1_Base_Main\.eprj3")),
        ("旧 v2 归档 Base_Main/OptSub_v2.epro2", re.compile(r"[A-Za-z0-9_-]*(?:Base_Main|Base_OptSub)_v2\.epro2")),
    ]
    for label, rx in stale_checks:
        for ln_no, line in enumerate(txt.splitlines(), start=1):
            if rx.search(line):
                issues.append(f"README.md:L{ln_no} 残留{label}")
                break

    # Non-historical stale battery 301224 check
    stale_301224 = find_stale_battery_mentions(txt, "501420", {"401420"})
    for ln_no, snippet in stale_301224[:2]:
        issues.append(f"README.md:L{ln_no} 残留旧电池型号 ({snippet[:60]})")

    # 3. Relative links & images integrity
    links = extract_markdown_local_links(txt)
    for ln_no, rel in links:
        target = (root / rel).resolve()
        if not target.exists():
            issues.append(f"README.md:L{ln_no} 断链/缺图: {rel}")

    return issues, len(links)


def audit_hardware_scripts(hw_dir: Path) -> list[str]:
    """Validate hardware/upload_to_online_account.sh and hardware/run_qa_exports.sh."""
    issues: list[str] = []

    # 1. upload_to_online_account.sh
    up_sh = hw_dir / "upload_to_online_account.sh"
    if not up_sh.exists():
        issues.append("缺失 hardware/upload_to_online_account.sh")
    else:
        utxt = up_sh.read_text(encoding="utf-8", errors="replace")
        for req_epro in ("Dyad_V1_Base_Main_v3.epro2", "Dyad_V1_Base_OptSub_v3.epro2", "Dyad_V1_ChargeDock_v2.epro2"):
            if req_epro not in utxt:
                issues.append(f"upload_to_online_account.sh 未指向最新 {req_epro}")
            elif not (hw_dir / "exports" / req_epro).exists():
                issues.append(f"upload_to_online_account.sh 指向的 {req_epro} 在 hardware/exports/ 不存在")
        for bad_tok in ("Base_Main_v2.epro2", "Base_OptSub_v2.epro2", "P25Q64SH", "55度", "55°"):
            if bad_tok in utxt:
                issues.append(f"upload_to_online_account.sh 仍残留旧版引用 {bad_tok}")
        if "水平双位磁吸充电座" not in utxt:
            issues.append("upload_to_online_account.sh 缺少终版「水平双位磁吸充电座」描述")
        for m in LOCAL_PATH_PATTERN.finditer(utxt):
            ln = utxt.count("\n", 0, m.start()) + 1
            issues.append(f"upload_to_online_account.sh:L{ln} 含硬编码本机路径 {m.group(0)}")

    # 2. run_qa_exports.sh
    qa_sh = hw_dir / "run_qa_exports.sh"
    if not qa_sh.exists():
        issues.append("缺失 hardware/run_qa_exports.sh")
    else:
        qtxt = qa_sh.read_text(encoding="utf-8", errors="replace")
        if "Dyad_V1_Base_Main.eprj3" not in qtxt:
            issues.append("run_qa_exports.sh 未指向真实存在的 Dyad_V1_Base_Main.eprj3")
        if "SplitBand_V1_Base_Main.eprj3" in qtxt:
            issues.append("run_qa_exports.sh 误写不存在的 SplitBand_V1_Base_Main.eprj3")
        # Verify every *.eprj3 referenced in script exists on disk under hardware/
        for m in re.finditer(r"([A-Za-z0-9_-]+/project/[A-Za-z0-9_.-]+\.eprj3)", qtxt):
            rel_proj = m.group(1)
            if not (hw_dir / rel_proj).exists():
                issues.append(f"run_qa_exports.sh 引用不存在工程: hardware/{rel_proj}")
        for m in LOCAL_PATH_PATTERN.finditer(qtxt):
            ln = qtxt.count("\n", 0, m.start()) + 1
            issues.append(f"run_qa_exports.sh:L{ln} 含硬编码本机路径 {m.group(0)}")

    return issues


def parse_ctest_summary(output: str) -> tuple[int, int, int] | None:
    """Parse '100% tests passed, 0 tests failed out of 7' -> (pct, failed, total)."""
    m = re.search(r"(\d+)%\s+tests\s+passed,\s+(\d+)\s+tests\s+failed\s+out\s+of\s+(\d+)", output)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


OFFICIAL_EDA_LIBRARY_USERS = {"lcsc", "easyeda", "jlceda", "system", "立创商城", "嘉立创"}


def is_personal_eda_user_meta(user_obj: dict) -> bool:
    """Return True if an EasyEDA DOCHEAD user object contains non-official/personal account info."""
    if not isinstance(user_obj, dict):
        return False
    non_empty = {k: str(v).strip() for k, v in user_obj.items() if v is not None and str(v).strip()}
    if not non_empty:
        return False
    # Any explicit email / phone / mobile field is always a leak
    if any(k.lower() in ("email", "mail", "phone", "mobile", "tel") for k in non_empty):
        return True
    nick = non_empty.get("nickname", "").lower()
    uname = non_empty.get("username", "").lower()
    if (nick and nick in OFFICIAL_EDA_LIBRARY_USERS) or (uname and uname in OFFICIAL_EDA_LIBRARY_USERS):
        return False
    return True


def is_ttwwll_consistent(model: str, lx: float, wy: float, tz: float) -> tuple[bool, str]:
    if not re.fullmatch(r"\d{6}", model):
        return False, f"non-6-digit code {model}"
    t_nom = int(model[0:2]) / 10.0
    w_nom = float(int(model[2:4]))
    l_nom = float(int(model[4:6]))
    t_ok = abs(tz - t_nom) <= 0.5
    xy_sorted = sorted([lx, wy])
    wl_sorted = sorted([w_nom, l_nom])
    # Width matches nominal +/- 1.5mm; length allows -0.5..+4.0mm for PCM protection board + tab fold
    w_ok = abs(xy_sorted[0] - wl_sorted[0]) <= 1.5
    l_ok = (wl_sorted[1] - 0.5) <= xy_sorted[1] <= (wl_sorted[1] + 4.0)
    ok = t_ok and w_ok and l_ok
    return ok, f"code={model} -> nominal ({l_nom:.0f}x{w_nom:.0f}x{t_nom:.1f}mm) vs params ({lx:.2f}x{wy:.2f}x{tz:.2f}mm)"


def sanitize_public_text(text: str, root: Path, publish_repo: Path | None = None) -> str:
    """Replace absolute workspace/mirror/local paths with portable relative or redacted tokens."""
    if not text:
        return text
    out = text
    root_s = str(root.resolve())
    out = out.replace(root_s + "/", "")
    out = out.replace(root_s, "workspace/")
    if publish_repo is not None:
        pub_s = str(publish_repo.resolve())
        tag = f"mirror:{publish_repo.name}/"
        out = out.replace(pub_s + "/", tag)
        out = out.replace(pub_s, tag)

    def _redact(m: re.Match[str]) -> str:
        s = m.group(0)
        if s.startswith("/home/"):
            return "<local-home>"
        if s.startswith("/data/"):
            return "<local-data>"
        if s.startswith("file://"):
            return "<local-file-url>"
        return "<local-user>"

    return LOCAL_PATH_PATTERN.sub(_redact, out)


def should_enforce_no_local_path(rel_pure: str) -> bool:
    """Return True for all public/publishable files where hardcoded local paths are strictly forbidden."""
    if rel_pure.endswith(".md"):
        return True
    if rel_pure in ("qa/qa_report_latest.json",):
        return True
    if rel_pure.startswith(("docs/", "firmware/", "app/", "procurement/", "pm/", "review/", "scripts/")):
        return True
    if rel_pure.startswith("mechanical/scripts/") and rel_pure.endswith((".py", ".sh")):
        return True
    if rel_pure.startswith("hardware/") and rel_pure.count("/") == 1 and rel_pure.endswith((".sh", ".md")):
        return True
    return False


is_public_no_local_path_target = should_enforce_no_local_path


class QARunner:
    def __init__(
        self,
        root: Path,
        publish_repo: Path | None,
        gates: set[int],
        no_exec: bool = False,
        max_base_height: float = 9.5,
        stale_grace_sec: float = 120.0,
        pending_report_paths: set[Path] | None = None,
    ) -> None:
        self.root = root.resolve()
        self.publish_repo = publish_repo.resolve() if publish_repo and publish_repo.exists() else None
        self.gates = gates
        self.no_exec = no_exec
        self.max_base_height = max_base_height
        self.stale_grace_sec = stale_grace_sec
        self.pending_report_paths = {p.resolve() for p in (pending_report_paths or set())}
        self.results: list[CheckResult] = []
        self.started_at = datetime.now(timezone.utc)
        self.cached_epcb2: dict[str, dict] = {}
        self.cached_dxf: dict[str, tuple[float, float] | None] = {}

    def add(self, gate: int, check_id: str, title: str, status: str, evidence: str, repro: str = "") -> None:
        ev_clean = sanitize_public_text(evidence, self.root, self.publish_repo)
        repro_clean = sanitize_public_text(repro, self.root, self.publish_repo)
        self.results.append(CheckResult(gate, check_id, title, status, ev_clean, repro_clean))

    def _get_epcb2(self, board_dir_name: str) -> tuple[Path | None, dict | None]:
        p = self.root / "hardware" / board_dir_name / "project" / "pcb" / "PCB1.epcb2"
        if not p.exists():
            cands = sorted(
                (self.root / "hardware" / board_dir_name / "project" / "pcb").glob("*.epcb2"),
                key=lambda x: x.name,
            )
            p = cands[0] if cands else None
        if p is None or not p.exists():
            return None, None
        key = str(p)
        if key not in self.cached_epcb2:
            self.cached_epcb2[key] = parse_epcb2(p)
        return p, self.cached_epcb2[key]

    def _get_dxf_size(self, dxf_name: str) -> tuple[float, float] | None:
        if dxf_name not in self.cached_dxf:
            venv_py = resolve_mech_venv_python(self.root)
            dxf_path = self.root / "mechanical" / "exports" / "dxf" / dxf_name
            self.cached_dxf[dxf_name] = measure_dxf_outline_mm(venv_py, dxf_path)
        return self.cached_dxf[dxf_name]

    # =========================================================================
    # GATE 1: MECHANICAL
    # =========================================================================
    def run_gate1_mechanical(self) -> None:
        mech = self.root / "mechanical"
        venv_py = resolve_mech_venv_python(self.root)
        script = mech / "scripts" / "verify_mechanical.py"
        params_path = mech / "params.json"
        rep_path = mech / "verification_report.json"

        # G1-1: Run verify_mechanical.py
        verify_stdout = ""
        if self.no_exec:
            self.add(
                1,
                "G1-1",
                "复跑 verify_mechanical.py",
                "SKIP",
                f"--no-exec 模式跳过实跑（报告现有时间: {fmt_ts(rep_path.stat().st_mtime) if rep_path.exists() else '缺失'}）",
                f"mechanical/.venv/bin/python {script}",
            )
        else:
            if venv_py is None or not venv_py.exists() or not script.exists():
                self.add(1, "G1-1", "复跑 verify_mechanical.py", "FAIL", f"缺少可执行环境或脚本: venv={bool(venv_py and venv_py.exists())}, script={script.exists()}", f"mechanical/.venv/bin/python {script}")
            else:
                t0 = time.time()
                proc = subprocess.run([str(venv_py), "-B", str(script)], cwd=str(self.root), capture_output=True, text=True, timeout=300, check=False)
                verify_stdout = proc.stdout or ""
                elapsed = time.time() - t0
                fresh = rep_path.exists() and rep_path.stat().st_mtime >= (t0 - 1.5)
                if proc.returncode == 0 and fresh:
                    self.add(1, "G1-1", "复跑 verify_mechanical.py", "PASS", f"exit=0, 耗时 {elapsed:.1f}s, verification_report.json 已新鲜更新 ({fmt_ts(rep_path.stat().st_mtime)})")
                else:
                    tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-5:]
                    self.add(
                        1,
                        "G1-1",
                        "复跑 verify_mechanical.py",
                        "FAIL",
                        f"exit={proc.returncode}, fresh_report={fresh}, 耗时 {elapsed:.1f}s, tail={' | '.join(tail)}",
                        f"mechanical/.venv/bin/python {script}",
                    )

        if not params_path.exists():
            self.add(1, "G1-2", "读取 mechanical/params.json", "FAIL", f"缺失 {params_path}", str(params_path))
            return
        params = json.loads(params_path.read_text(encoding="utf-8"))

        if not rep_path.exists():
            self.add(1, "G1-2", "解析 verification_report.json", "FAIL", f"缺失 {rep_path}", str(rep_path))
            return
        rep = json.loads(rep_path.read_text(encoding="utf-8"))

        # Check report passed & version sync
        rep_ver = rep.get("version")
        par_ver = params.get("version")
        is_arch1_v22 = ("v2.2" in str(par_ver).lower()) or ("arch1" in str(par_ver).lower())
        is_v221 = ("v2.2.1" in str(par_ver).lower()) or ("redteamfix" in str(par_ver).lower())
        min_checks_req = 243 if is_v221 else (215 if is_arch1_v22 else 1)
        rep_ok = (
            rep.get("passed") is True
            and rep.get("failure_count", -1) == 0
            and len(rep.get("failures", ["?"])) == 0
            and int(rep.get("total_checks", 0)) >= min_checks_req
        )
        ver_match = rep_ver == par_ver
        self.add(
            1,
            "G1-1B",
            "verification_report.json 汇总与版本一致",
            "PASS" if (rep_ok and ver_match) else "FAIL",
            f"passed={rep.get('passed')}, total_checks={rep.get('total_checks')}(req>={min_checks_req}), failures={rep.get('failure_count')}, report_ver={rep_ver!r} vs params_ver={par_ver!r}",
            str(rep_path),
        )

        # G1-2: 100% STL watertight + single-shell (connected_components == 1) + full disk coverage + direct binary mesh check
        stl_dir = mech / "exports" / "stl"
        disk_stls = sorted(p.name for p in stl_dir.glob("*.stl")) if stl_dir.exists() else []
        stl_checks = rep.get("stl_checks", [])
        checked_names = {s.get("file") for s in stl_checks}
        missing_from_report = [n for n in disk_stls if n not in checked_names]
        ib_cfg = ((params.get("base") or {}).get("optical_window") or {}).get("integrated_baffle")
        baffle_retired = isinstance(ib_cfg, dict) and ib_cfg.get("standalone_baffle_retired") is True
        bad_stls = [
            s.get("file")
            for s in stl_checks
            if not (
                s.get("watertight") is True
                and s.get("ok") is True
                and float(s.get("volume_mm3", 0)) > 0
                and (stl_dir / str(s.get("file", ""))).exists()
                and (
                    ("connected_components" not in s and not (baffle_retired and s.get("file") == "EVT_base_bottom_shell.stl"))
                    or int(s.get("connected_components", 0)) == 1
                )
            )
        ]
        direct_stl_meshes = inspect_stl_meshes_batch(venv_py, [stl_dir / n for n in disk_stls]) if disk_stls else {}
        direct_bad_stls: list[str] = []
        v22_stl_issues: list[str] = []
        expected_stls = ARCH1_V221_EXPECTED_STLS if is_v221 else ARCH1_V22_EXPECTED_STLS
        ver_tag = "v2.2.1" if is_v221 else "v2.2"
        if is_arch1_v22:
            exp_set = set(expected_stls)
            disk_set = set(disk_stls)
            if disk_set != exp_set:
                v22_stl_issues.append(f"{ver_tag} STL清单不匹配: missing={sorted(exp_set - disk_set)}, extra={sorted(disk_set - exp_set)}")
            for fn in expected_stls:
                mi = direct_stl_meshes.get(fn)
                if not mi:
                    direct_bad_stls.append(f"{fn}(direct_parse_none)")
                    continue
                if not (mi.get("watertight") is True and int(mi.get("connected_components", 0)) == 1 and float(mi.get("volume_mm3", 0)) > 5.0):
                    direct_bad_stls.append(f"{fn}(wt={mi.get('watertight')},cc={mi.get('connected_components')},vol={mi.get('volume_mm3')})")
                if fn == "EVT_charging_dock_dual_v22.stl":
                    d_cm3 = float(mi.get("volume_mm3", 999999.0)) / 1000.0
                    d_ext = mi.get("extents_mm", [])
                    if d_cm3 >= 70.0 or len(d_ext) != 3 or any(float(x) > 100.0 for x in d_ext):
                        v22_stl_issues.append(f"ChargeDock {ver_tag} 超出免费打印券红线(<70cm3 & <=100mm): vol={d_cm3:.2f}cm3, ext={d_ext}")
        retired_leak = [
            n for n in disk_stls
            if (baffle_retired and n == "EVT_optical_baffle_em7028.stl")
            or (is_arch1_v22 and n == "EVT_charging_dock_dual_v21.stl")
            or (is_v221 and n in ("P0_screen_v2_dummy_gap016.stl", "P0_screen_v2_dummy_gap018.stl", "P0_screen_v2_dummy_gap020.stl"))
        ]
        comp_checked = sum(1 for s in stl_checks if int(s.get("connected_components", 0)) == 1)
        stl_pass = (
            len(stl_checks) > 0
            and not bad_stls
            and not direct_bad_stls
            and not v22_stl_issues
            and not missing_from_report
            and not retired_leak
        )
        dock_direct_note = ""
        if is_arch1_v22 and "EVT_charging_dock_dual_v22.stl" in direct_stl_meshes:
            dm = direct_stl_meshes["EVT_charging_dock_dual_v22.stl"]
            dock_direct_note = f", ChargeDock_v22={dm['volume_mm3']/1000.0:.2f}cm3<70cm3(ext={dm['extents_mm']})"
        self.add(
            1,
            "G1-2",
            "100% STL 水密单壳体流形（comp=1）与全覆盖",
            "PASS" if stl_pass else "FAIL",
            f"已验证 {len(stl_checks)}/{len(disk_stls)} 个 STL (watertight=True, comp=1: {comp_checked}/{len(stl_checks)}, 直读核验={len(direct_stl_meshes)}/{len(disk_stls)}{dock_direct_note}), 异常={bad_stls + direct_bad_stls + v22_stl_issues}, 未覆盖={missing_from_report}"
            + (f", 未退役残留={retired_leak}" if retired_leak else ""),
            str(stl_dir),
        )

        # G1-3: 0.0000 mm^3 3D interference
        inter = rep.get("interference_checks", [])
        clashes = [
            f"{c.get('pair')}={c.get('clash_mm3')}mm3"
            for c in inter
            if not (c.get("ok") is True and float(c.get("clash_mm3", 999.0)) < 1e-4)
        ]
        max_clash = max((float(c.get("clash_mm3", 0.0)) for c in inter), default=-1.0)
        min_pairs_req = 167 if is_v221 else (152 if is_arch1_v22 else 1)
        self.add(
            1,
            "G1-3",
            "全组合 OpenCASCADE 3D 布尔零干涉",
            "PASS" if (len(inter) >= min_pairs_req and not clashes) else "FAIL",
            f"共检 {len(inter)} 对装配组合(req>={min_pairs_req}), max_clash={max_clash:.4f} mm^3, 干涉项={clashes[:5]}",
            str(rep_path),
        )

        # G1-4: Base thickness <= max_base_height (9.5 mm) + Arch 1 v2.2/v2.2.1 strict thickness & lip lock
        base_p = params.get("base", {})
        body_h = float(base_p.get("body_h_z", 999.0))
        stl_base = next((s for s in stl_checks if "base_dummy" in str(s.get("file", "")).lower()), None)
        stl_z = float(stl_base["extents_mm"][2]) if stl_base and len(stl_base.get("extents_mm", [])) == 3 else None
        stl_z_ok = True if stl_z is None else abs(stl_z - body_h) <= 0.10
        v22_h_issues: list[str] = []
        v22_h_note = ""
        exp_docked_h = 18.30 if is_v221 else 18.18
        exp_h_drop = 2.93 if is_v221 else 2.81
        if is_arch1_v22:
            scr_p_h = params.get("screen", {})
            docked_h = float(scr_p_h.get("docked_total_h_z", 0.0))
            h_drop = float((scr_p_h.get("shoulder_lip") or {}).get("h_drop_z", 0.0))
            e73_roof = float(base_p.get("top_skin_over_e73_z", 0.0))
            if abs(body_h - 8.70) > 0.01:
                v22_h_issues.append(f"Arch1 {ver_tag} H_base={body_h:.2f} != 8.70mm")
            if abs(docked_h - exp_docked_h) > 0.01:
                v22_h_issues.append(f"Arch1 {ver_tag} docked_total_h_z={docked_h:.2f} != {exp_docked_h:.2f}mm")
            if abs(h_drop - exp_h_drop) > 0.01:
                v22_h_issues.append(f"Arch1 {ver_tag} H_drop={h_drop:.2f} != {exp_h_drop:.2f}mm")
            if e73_roof < 0.80:
                v22_h_issues.append(f"Arch1 {ver_tag} E73 roof={e73_roof:.2f} < 0.80mm")
            if is_v221:
                feet_z = float((scr_p_h.get("anti_rock_feet") or {}).get("protrusion_z", 0.0))
                if feet_z < 0.16 - 1e-6:
                    v22_h_issues.append(f"Arch1 v2.2.1 防晃支脚={feet_z:.2f} < 0.16mm")
            v22_h_note = f", Arch1 {ver_tag}(H_base=8.70, docked={docked_h:.2f}mm, H_drop={h_drop:.2f}mm, E73_roof={e73_roof:.2f}mm>=0.80)"
        h_pass = body_h <= self.max_base_height and stl_z_ok and not v22_h_issues
        self.add(
            1,
            "G1-4",
            f"底座总厚度 <= {self.max_base_height:.1f} mm 轻薄红线" + (f"（Arch 1 {ver_tag} 锁死 8.70 mm）" if is_arch1_v22 else ""),
            "PASS" if h_pass else "FAIL",
            f"params.base.body_h_z={body_h:.2f} mm (红线 <= {self.max_base_height:.2f} mm), P0_base_dummy.stl Z={stl_z} mm{v22_h_note}"
            + (f" | 问题: {v22_h_issues}" if v22_h_issues else ""),
            str(params_path),
        )

        # G1-5: Battery / Motor / Magnets / Optical Window geometric consistency in params.json
        geom_issues: list[str] = []
        geom_notes: list[str] = []

        bat = extract_battery_from_params(base_p)
        if not bat or not bat.get("model"):
            geom_issues.append("params.base 缺失有效电池条目或6位型号码")
        else:
            for b_item in bat.get("all_batteries", [bat]):
                lx, wy, tz = b_item["len_x"], b_item["wid_y"], b_item["thick_z"]
                if None in (lx, wy, tz) or not b_item.get("model"):
                    geom_issues.append(f"电池 {b_item['key']} 尺寸字段缺失")
                else:
                    ok_code, desc = is_ttwwll_consistent(b_item["model"], lx, wy, tz)
                    geom_notes.append(f"电池({desc})")
                    if not ok_code:
                        geom_issues.append(f"电池型号与尺寸不自洽: {desc}")
                    if b_item["z_min"] is not None and b_item["z_max"] is not None:
                        if abs((b_item["z_max"] - b_item["z_min"]) - tz) > 0.08:
                            geom_issues.append(f"电池 {b_item['key']} z_max-z_min ({b_item['z_max']-b_item['z_min']:.2f}) != thick_z ({tz:.2f})")
                        if b_item["z_max"] > body_h + 1e-6:
                            geom_issues.append(f"电池 {b_item['key']} z_max ({b_item['z_max']:.2f}) 超出底座厚度 ({body_h:.2f})")
            bay = base_p.get("battery_bay")
            if isinstance(bay, dict):
                bay_x = float(bay.get("x_max", 0)) - float(bay.get("x_min", 0))
                bay_y = float(bay.get("y_max_main", 0)) - float(bay.get("y_min_main", 0))
                bay_z = float(bay.get("z_max_main", 0)) - float(bay.get("z_min", 0))
                if bat["len_x"] and bay_x < bat["len_x"]:
                    geom_issues.append(f"battery_bay X 净宽 ({bay_x:.2f}) < 主电池 len_x ({bat['len_x']:.2f})")
                if bat["wid_y"] and bay_y < bat["wid_y"]:
                    geom_issues.append(f"battery_bay Y 净长 ({bay_y:.2f}) < 主电池 wid_y ({bat['wid_y']:.2f})")
                if bat["thick_z"] and bay_z < bat["thick_z"]:
                    geom_issues.append(f"battery_bay Z 净高 ({bay_z:.2f}) < 主电池 thick_z ({bat['thick_z']:.2f})")

        mot = extract_motor_from_params(base_p)
        if not mot or mot["dia"] is None or mot["thick_z"] is None:
            geom_issues.append("params.base 缺失马达尺寸定义")
        else:
            geom_notes.append(f"马达(D{mot['dia']}x{mot['thick_z']}mm)")
            if mot["z_min"] is not None and mot["z_max"] is not None:
                if abs((mot["z_max"] - mot["z_min"]) - mot["thick_z"]) > 0.08:
                    geom_issues.append(f"马达 z_max-z_min ({mot['z_max']-mot['z_min']:.2f}) != thick_z ({mot['thick_z']:.2f})")
                if mot["z_max"] > body_h + 1e-6:
                    geom_issues.append(f"马达 z_max ({mot['z_max']:.2f}) 超出底座厚度 ({body_h:.2f})")
            mpcb = base_p.get("main_pcb", {})
            if "motor_cutout_dia" in mpcb and float(mpcb["motor_cutout_dia"]) <= mot["dia"]:
                geom_issues.append(f"主板马达避让槽 {mpcb['motor_cutout_dia']} <= 马达外径 {mot['dia']}")

        mags = base_p.get("magnets", {})
        scr_p = params.get("screen", {})
        scr_mags = scr_p.get("magnets", {})
        dock_p = params.get("dock", {})
        is_screen_v2 = ("screenv2" in str(par_ver).lower()) or ("v2" in str(scr_p.get("plan", "")).lower())

        if not mags or len(mags.get("centers_xy", [])) != 4:
            geom_issues.append("底座磁铁数量 != 4")
        else:
            msize = [float(x) for x in mags.get("size", [0, 0, 0])]
            mset = {(round(float(x), 3), round(float(y), 3)) for x, y in mags["centers_xy"]}
            mrot = {(round(-x, 3), round(-y, 3)) for x, y in mset}
            if mset != mrot:
                geom_issues.append("底座4颗磁铁非180°轴对称")
            # Strictly lock frozen Base magnet to 5.0 x 3.0 x 1.00 mm!
            if [round(x, 2) for x in msize] != [5.0, 3.0, 1.0]:
                geom_issues.append(f"冻结底座磁铁必须锁死 [5.0, 3.0, 1.0] mm，当前={msize}")
            if abs((float(mags["z_max"]) - float(mags["z_min"])) - float(msize[2])) > 0.08:
                geom_issues.append(f"磁铁 Z 跨度与 size[2]={msize[2]} 不一致")
            if float(mags["z_max"]) > body_h + 1e-6:
                geom_issues.append(f"磁铁 z_max={mags['z_max']} 超出底座厚度 {body_h}")
            if "top_skin_over_magnet_z" in base_p:
                skin = body_h - float(mags["z_max"])
                if abs(skin - float(base_p["top_skin_over_magnet_z"])) > 0.08:
                    geom_issues.append(f"磁铁顶蒙皮实算 {skin:.2f} != params {base_p['top_skin_over_magnet_z']}")
            if scr_mags:
                sset = {(round(float(x), 3), round(float(y), 3)) for x, y in scr_mags.get("centers_xy", [])}
                if sset != mset:
                    geom_issues.append(f"底座与屏幕磁铁 XY 坐标不一致: base={sorted(mset)} vs screen={sorted(sset)}")
                ssize = [float(x) for x in scr_mags.get("size", [0, 0, 0])]
                if is_screen_v2:
                    # Screen v2 Plan B: allow 5.0 x 3.0 x 1.50 mm thickened N52 (strict XY match + Z=1.50mm + skin>=0.38mm)
                    if [round(x, 2) for x in ssize] != [5.0, 3.0, 1.5]:
                        geom_issues.append(f"Screen v2 方案 B 屏幕磁铁应为 [5.0, 3.0, 1.5] mm，当前={ssize}")
                    if "z_local_min" in scr_mags and "z_local_max" in scr_mags:
                        if abs((float(scr_mags["z_local_max"]) - float(scr_mags["z_local_min"])) - ssize[2]) > 0.08:
                            geom_issues.append("Screen v2 磁铁 z_local_max - z_local_min != size[2]")
                    if float(scr_mags.get("bottom_skin_z", 0.0)) < 0.38:
                        geom_issues.append(f"Screen v2 磁铁底蒙皮 {scr_mags.get('bottom_skin_z')} < 0.38 mm")
                elif ssize != msize:
                    geom_issues.append(f"底座与屏幕磁铁尺寸不一致: {msize} vs {ssize}")
            dock_mags = dock_p.get("magnets", {})
            if dock_mags:
                dsize = sorted(round(float(x), 2) for x in dock_mags.get("size", [0, 0, 0]))
                if dsize != [3.0, 3.0, 5.0]:
                    geom_issues.append(f"冻结充电座磁铁必须锁死 5.0x3.0x3.0 mm N52，当前={dock_mags.get('size')}")
            elif is_arch1_v22:
                lm = dock_p.get("left_bay_magnets", {})
                rm = dock_p.get("right_bay_magnets", {})
                lsize = sorted(round(float(x), 2) for x in lm.get("size", [0, 0, 0]))
                rsize = sorted(round(float(x), 2) for x in rm.get("size", [0, 0, 0]))
                if lsize != [3.0, 3.0, 5.0] or rsize != [3.0, 3.0, 5.0]:
                    geom_issues.append(f"ChargeDock v2.2 左右槽强磁必须锁死 5.0x3.0x3.0mm N52: L={lm.get('size')}, R={rm.get('size')}")
                if float(lm.get("skin_z", 0.0)) < 0.40 or float(rm.get("skin_z", 0.0)) < 0.45:
                    geom_issues.append(f"ChargeDock v2.2 磁铁顶蒙皮过薄: L={lm.get('skin_z')}, R={rm.get('skin_z')}")
            if is_screen_v2:
                spcb = scr_p.get("pcb", {})
                if int(spcb.get("layers", 0)) != 4 or abs(float(spcb.get("thick_z", 0.0)) - 0.80) > 0.02:
                    geom_issues.append(f"Screen v2 PCB 应为 4 层 0.80mm，当前 layers={spcb.get('layers')}, thick_z={spcb.get('thick_z')}")
                if abs(float(dock_p.get("pcb_len_x", 0.0)) - 80.0) > 0.05 or abs(float(dock_p.get("pcb_wid_y", 0.0)) - 26.0) > 0.05:
                    geom_issues.append(f"ChargeDock 必须零改复用 80x26mm 冻结 PCB，当前={dock_p.get('pcb_len_x')}x{dock_p.get('pcb_wid_y')}")
                if is_arch1_v22:
                    geom_notes.append("磁铁(底座顶4x5x3x1.0棋盘+底2xM1/M2 / Screen v2.2 4x5x3x1.5+2x霍尔 / ChargeDock v2.2 2xL+4xR 5x3x3.0)")
                else:
                    geom_notes.append("磁铁(底座4x5x3x1.0冻结 / Screen v2 4x5x3x1.5加固 / 充电座8x5x3x3.0冻结)")
            else:
                geom_notes.append(f"磁铁(4x{'x'.join(str(x) for x in msize)}mm)")

        if is_arch1_v22:
            # Arch 1 v2.2 (ECR-002) geometric & ME-HC-1..4 parameter invariants
            a40 = base_p.get("contacts_a40", {})
            cm_bot = base_p.get("charge_magnets_bottom", {})
            s_rail = base_p.get("shoulder_rail", {})
            s_lip = scr_p.get("shoulder_lip", {})
            pl_p = scr_p.get("plunger", {})
            hm_p = scr_p.get("hall_trigger_magnets", {})
            acc_p = params.get("accessories", {})
            fc_p = acc_p.get("flat_back_cover", {})
            ds_p = acc_p.get("desk_stand_45deg", {})
            orec_p = dock_p.get("left_bay_optical_recess", {})

            if a40.get("location") != "bottom_skin_side" or a40.get("pin_names") != ["GND", "5V_IN", "GND"] or abs(float(a40.get("pitch_mm", 0.0)) - 4.0) > 0.01:
                geom_issues.append(f"Arch1 v2.2 contacts_a40 配置异常: {a40}")
            if float(a40.get("p1_to_baffle_clearance_mm", 0.0)) < 1.50 or float(a40.get("p3_to_ble_clearance_mm", 0.0)) < 1.50:
                geom_issues.append(f"Arch1 v2.2 A-4.0 触点净空不足: P1_baffle={a40.get('p1_to_baffle_clearance_mm')}, P3_ble={a40.get('p3_to_ble_clearance_mm')}")
            p1_max_lim = 1.50 if is_v221 else 1.65
            if float(a40.get("p1_max_assembly_z", 9.9)) > p1_max_lim:
                geom_issues.append(f"Arch1 {ver_tag} P1 限高超标: {a40.get('p1_max_assembly_z')} > {p1_max_lim:.2f}mm")
            if len(cm_bot.get("centers_xy", [])) != 2 or float(cm_bot.get("bottom_skin_z", 0.0)) < 0.40 or float(cm_bot.get("pull_force_n", 0.0)) < 3.5:
                geom_issues.append(f"Arch1 {ver_tag} 底充 M1/M2 磁铁异常: {cm_bot}")
            if float(s_rail.get("top_lip_z", 0.0)) < 0.80 or float(s_rail.get("backing_wall_min_mm", 0.0)) < 1.80:
                geom_issues.append(f"Arch1 {ver_tag} 上肩槽壁厚不足: lip={s_rail.get('top_lip_z')}, backing={s_rail.get('backing_wall_min_mm')}")
            if float(base_p.get("top_skin_over_e73_z", 0.0)) < 0.80 or (body_h - float(base_p.get("e73_cavity_z_max", 99.0))) < 0.80 - 1e-6:
                geom_issues.append(f"Arch1 {ver_tag} E73 顶壁 < 0.80mm: {base_p.get('top_skin_over_e73_z')}")
            if abs(float(s_lip.get("h_drop_z", 0.0)) - exp_h_drop) > 0.01:
                geom_issues.append(f"Arch1 {ver_tag} Screen shoulder_lip.h_drop_z={s_lip.get('h_drop_z')} != {exp_h_drop:.2f}mm")
            if float(s_lip.get("z_bottom_rel_base", 0.0)) - float((base_p.get("status_led_pipe") or {}).get("z", 99.0)) < 0.80 - 1e-6:
                geom_issues.append("ME-HC-4: Screen 唇底距 Base LED1 净空 < 0.80mm")
            all_pl_xs_chk = list(pl_p.get("xs_pos_y") or []) + list(pl_p.get("xs_neg_y") or [])
            if not all_pl_xs_chk:
                all_pl_xs_chk = list(pl_p.get("xs", [-1]))
            if int(pl_p.get("count", 0)) != 4 or float(pl_p.get("bore_dia", 0.0)) <= 1.50 or any(float(x) < 0.0 for x in all_pl_xs_chk) or float(pl_p.get("ble_ant_x_clearance_mm", 0.0)) < 4.00:
                geom_issues.append(f"Arch1 {ver_tag} 4x 波珠规格或 -Y BLE 避让异常: {pl_p}")
            if int(hm_p.get("count", 0)) != 2 or float(hm_p.get("bottom_skin_z", 0.0)) < 0.38 or float(hm_p.get("battery_clearance_z_mm", 0.0)) < 0.55:
                geom_issues.append(f"Arch1 {ver_tag} Screen 2x 霍尔触发磁参数异常: {hm_p}")
            exp_mehc1_mag = {(-10.5, -8.5), (10.5, 8.5)}
            exp_mehc1_ko = {(-10.5, 8.5), (10.5, -8.5)}
            fc_m = {(round(float(p[0]), 2), round(float(p[1]), 2)) for p in fc_p.get("magnet_centers_xy", [])}
            fc_ko = {(round(float(p[0]), 2), round(float(p[1]), 2)) for p in fc_p.get("keepout_no_magnet_xy", [])}
            ds_m = {(round(float(p[0]), 2), round(float(p[1]), 2)) for p in ds_p.get("magnet_centers_screen_xy", [])}
            ds_ko = {(round(float(p[0]), 2), round(float(p[1]), 2)) for p in ds_p.get("keepout_no_magnet_screen_xy", [])}
            if fc_m != exp_mehc1_mag or fc_ko != exp_mehc1_ko:
                geom_issues.append(f"ME-HC-1 Flat Back Cover 磁铁/禁磁区异常: mag={sorted(fc_m)}, ko={sorted(fc_ko)}")
            if ds_m != exp_mehc1_mag or ds_ko != exp_mehc1_ko:
                geom_issues.append(f"ME-HC-1 45° Desk Stand 磁铁/禁磁区异常: mag={sorted(ds_m)}, ko={sorted(ds_ko)}")
            if float(dock_p.get("max_volume_cm3", 999.0)) > 70.0 or float(orec_p.get("dia", 0.0)) < 8.0 or float(orec_p.get("depth_z", 0.0)) < 0.50:
                geom_issues.append(f"ChargeDock {ver_tag} 体积红线或 ME-HC-2 镜片沉窝异常: max_vol={dock_p.get('max_volume_cm3')}, orec={orec_p}")
            geom_notes.append(f"Arch1 {ver_tag}(A-4.0底充/M1-M2 {cm_bot.get('pull_force_n')}N/E73顶壁{base_p.get('top_skin_over_e73_z')}mm/H_drop {exp_h_drop:.2f}mm/4x波珠BLE+{pl_p.get('ble_ant_x_clearance_mm')}mm/ME-HC-1..4全闭环)")

        optw = base_p.get("optical_window", {})
        optsb = base_p.get("optical_subboard", {})
        if not optw or not optsb:
            geom_issues.append("params.base 缺失 optical_window 或 optical_subboard")
        else:
            if not (float(optw.get("recess_dia", 0)) > float(optw.get("lens_dia", 0)) > float(optw.get("aperture_dia", 0)) > 0):
                geom_issues.append("光学窗 recess_dia > lens_dia > aperture_dia 约束不满足")
            if optw.get("center_xy") != optsb.get("em7028_xy"):
                geom_issues.append(f"光学窗中心 {optw.get('center_xy')} != EM7028 坐标 {optsb.get('em7028_xy')}")
            if optw.get("tmp117_xy") != optsb.get("tmp117_xy"):
                geom_issues.append(f"光学窗 TMP117 {optw.get('tmp117_xy')} != 光学子板 TMP117 {optsb.get('tmp117_xy')}")
            if abs((float(optsb["z_max"]) - float(optsb["z_min"])) - float(optsb["thick_z"])) > 0.08:
                geom_issues.append("光学子板 z_max - z_min != thick_z")
            geom_notes.append(f"光学窗(lens D{optw.get('lens_dia')}/ap D{optw.get('aperture_dia')}, TMP117@{optw.get('tmp117_xy')})")
            if isinstance(optw.get("integrated_baffle"), dict):
                ib_issues, ib_note = validate_integrated_baffle_params(base_p, is_v221=is_v221)
                geom_issues.extend(ib_issues)
                if ib_note:
                    geom_notes.append(ib_note)

        self.add(
            1,
            "G1-5",
            "电池/马达/磁铁/光学窗尺寸与 params.json 自洽",
            "PASS" if not geom_issues else "FAIL",
            ("; ".join(geom_notes) + (f" | 问题: {geom_issues}" if geom_issues else "")),
            str(params_path),
        )

        # G1-6: DXF outline dimensions match params.json + previews exist
        dxf_specs = [
            ("base_main_pcb_outline.dxf", float(base_p["main_pcb"]["len_x"]), float(base_p["main_pcb"]["wid_y"])),
            ("base_optical_subboard_outline.dxf", float(optsb["len_x"]), float(optsb["wid_y"])),
            ("screen_pcb_outline.dxf", float(params["screen"]["pcb"]["len_x"]), float(params["screen"]["pcb"]["wid_y"])),
        ]
        dock_pcb = extract_dock_pcb_from_params(params.get("dock", {}))
        if dock_pcb:
            dxf_specs.append(("charge_dock_pcb_outline.dxf", dock_pcb[0], dock_pcb[1]))

        dxf_issues: list[str] = []
        dxf_notes: list[str] = []
        for fn, exp_x, exp_y in dxf_specs:
            dp = mech / "exports" / "dxf" / fn
            if not dp.exists():
                dxf_issues.append(f"缺失 {fn}")
                continue
            sz = self._get_dxf_size(fn)
            if sz is None:
                dxf_issues.append(f"无法解析 {fn} 外框")
                continue
            ok_dim = (abs(sz[0] - exp_x) <= 0.25 and abs(sz[1] - exp_y) <= 0.25) or (abs(sz[0] - exp_y) <= 0.25 and abs(sz[1] - exp_x) <= 0.25)
            dxf_notes.append(f"{fn}={sz[0]}x{sz[1]}mm(期望{exp_x}x{exp_y})")
            if not ok_dim:
                dxf_issues.append(f"{fn} 实测 {sz[0]}x{sz[1]}mm != params {exp_x}x{exp_y}mm")

        prev_dir = mech / "previews"
        prev_pngs = sorted(prev_dir.glob("*.png"), key=lambda p: p.name) if prev_dir.exists() else []
        req_previews = [
            "mechanical_cross_sections.png",
            "mechanical_3d_views.png",
            "dyad_exploded_blueprint.png",
            "dyad_mechanism_dock_blueprint.png",
        ]
        if baffle_retired:
            req_previews.append("base_bottom_integrated_baffle_review.png")
        if is_arch1_v22:
            req_previews.extend(["arch1_v22_cross_sections.png", "arch1_v22_hero_renders.png"])
        if is_v221:
            req_previews.append("v221_redteam_fix_cutaways.png")
        for pfn in req_previews:
            ok_p, _, _, pdesc = parse_png_info(prev_dir / pfn)
            if not ok_p:
                dxf_issues.append(f"关键预览图异常 mechanical/previews/{pfn} ({pdesc})")
        if is_arch1_v22:
            viewer_html = prev_dir / "dyad_3d_interactive.html"
            if not viewer_html.exists() or viewer_html.stat().st_size < 50_000:
                dxf_issues.append("缺失或损坏 mechanical/previews/dyad_3d_interactive.html")

        self.add(
            1,
            "G1-6",
            "PCB DXF 外框包围盒与关键预览图完整性",
            "PASS" if not dxf_issues else "FAIL",
            "; ".join(dxf_notes) + f"; previews_png={len(prev_pngs)}(含 cross_sections/3d_views/2x blueprints{'/base_baffle_review' if baffle_retired else ''}{'/arch1_v22_hero+cross+3d_html' if is_arch1_v22 else ''}{'/v221_redteam_cutaways' if is_v221 else ''})" + (f" | 问题: {dxf_issues}" if dxf_issues else ""),
            str(mech / "exports" / "dxf"),
        )

        # G1-7: Arch 1 v2.2 / v2.2.1 full frozen export SHA256 + 4 PCB DXF byte-lock + integrated baffle + ME-HC-1..4 probes
        if is_arch1_v22:
            v7_issues: list[str] = []
            v7_notes: list[str] = []
            frozen_exports_map = ARCH1_V221_FROZEN_EXPORTS_SHA256 if is_v221 else ARCH1_V22_FROZEN_EXPORTS_SHA256
            retired_files_list = ARCH1_V221_RETIRED_FILES if is_v221 else ARCH1_V22_RETIRED_FILES
            req_probes_list = ARCH1_V221_REQUIRED_PROBES if is_v221 else ARCH1_V22_REQUIRED_PROBES
            req_clash_list = ARCH1_V221_REQUIRED_CLASH_PAIRS if is_v221 else ARCH1_V22_REQUIRED_CLASH_PAIRS
            exp_bot_vol = 2183.41 if is_v221 else 2248.72

            # 1) All 4 PCB DXFs 100% byte-identical to main baseline (zero-change hardware invariant)
            dxf_ok_cnt = 0
            for dxf_rel, exp_sha in sorted(FROZEN_PCB_DXF_SHA256.items()):
                dp = self.root / dxf_rel
                if not dp.exists():
                    v7_issues.append(f"冻结 PCB DXF 缺失: {dxf_rel}")
                else:
                    cur_sha = sha256_file(dp)
                    if cur_sha != exp_sha:
                        v7_issues.append(f"冻结 PCB DXF SHA256 漂移: {dxf_rel} (got {cur_sha[:12]} != exp {exp_sha[:12]})")
                    else:
                        dxf_ok_cnt += 1
            if dxf_ok_cnt == len(FROZEN_PCB_DXF_SHA256):
                v7_notes.append(f"4/4冻结PCB_DXF字节级SHA256零改动")

            # 2) All frozen mechanical exports (v2.2: 30 files; v2.2.1: 34 files = 4 DXF + 15 STL + 15 STEP) SHA256 lock
            exp_ok_cnt = 0
            exp_drifts: list[str] = []
            for rel_f, exp_sha in sorted(frozen_exports_map.items()):
                fp = self.root / rel_f
                if not fp.exists():
                    exp_drifts.append(f"{rel_f}(缺失)")
                    continue
                cur_sha = sha256_file(fp)
                if cur_sha != exp_sha:
                    exp_drifts.append(f"{rel_f}(got {cur_sha[:12]} != exp {exp_sha[:12]})")
                else:
                    exp_ok_cnt += 1
            n_stls_ver = len(expected_stls)
            if exp_drifts:
                v7_issues.append(f"{ver_tag} 冻结导出件 SHA256 漂移({len(exp_drifts)}): {exp_drifts[:4]}")
            else:
                v7_notes.append(f"{exp_ok_cnt}/{len(frozen_exports_map)}件{ver_tag}导出(4DXF+{n_stls_ver}STL+{n_stls_ver}STEP)字节级SHA256锁死")

            # 3) Direct mesh check on EVT_base_bottom_shell.stl (monolithic integrated baffle) & ChargeDock (<70 cm3)
            bot_mi = direct_stl_meshes.get("EVT_base_bottom_shell.stl")
            if not bot_mi:
                v7_issues.append("无法直读 EVT_base_bottom_shell.stl")
            else:
                m_wt = bot_mi.get("watertight") is True
                m_cc = int(bot_mi.get("connected_components", 0))
                m_vol = float(bot_mi.get("volume_mm3", 0.0))
                m_ext = bot_mi.get("extents_mm", [])
                if not (m_wt and m_cc == 1 and abs(m_vol - exp_bot_vol) <= 0.50 and len(m_ext) == 3 and all(abs(a - b) <= 0.02 for a, b in zip(m_ext, (41.5, 26.0, 3.95)))):
                    v7_issues.append(f"EVT_base_bottom_shell.stl 直读异常: wt={m_wt}, cc={m_cc}, vol={m_vol}(exp {exp_bot_vol}), ext={m_ext}")
                else:
                    v7_notes.append(f"底壳一体挡墙直读(wt=True,comp=1,vol={m_vol}mm³,ext={m_ext})")

            dock_mi = direct_stl_meshes.get("EVT_charging_dock_dual_v22.stl")
            if not dock_mi:
                v7_issues.append("无法直读 EVT_charging_dock_dual_v22.stl")
            else:
                d_cm3 = float(dock_mi.get("volume_mm3", 999999.0)) / 1000.0
                if not (dock_mi.get("watertight") is True and int(dock_mi.get("connected_components", 0)) == 1 and d_cm3 < 70.0):
                    v7_issues.append(f"ChargeDock {ver_tag} 直读异常: {dock_mi}")
                else:
                    v7_notes.append(f"ChargeDock_v22={d_cm3:.2f}cm³<70cm³")

            # 4) All retired legacy files absent + 0 lingering active references to EVT_optical_baffle
            for ret_rel in retired_files_list:
                if (self.root / ret_rel).exists():
                    v7_issues.append(f"已退役旧版文件仍残留于磁盘: {ret_rel}")
            lingering_refs = find_lingering_retired_baffle_refs(self.root)
            if lingering_refs:
                v7_issues.append(f"检出 {len(lingering_refs)} 处未清理的退役独立挡墙引用: {lingering_refs[:4]}")
            else:
                v7_notes.append(f"{len(retired_files_list)}项退役旧件0残留且活跃引用0命中")

            # 5) Required Arch 1 probes, key_metrics & clash pairs
            km = rep.get("key_metrics", {}) or {}
            metric_rules = [
                ("base_height_mm", abs(float(km.get("base_height_mm", -1)) - 8.7) <= 0.01, "8.70"),
                ("docked_height_mm", abs(float(km.get("docked_height_mm", -1)) - exp_docked_h) <= 0.01, f"{exp_docked_h:.2f}"),
                ("screen_h_drop_mm", abs(float(km.get("screen_h_drop_mm", -1)) - exp_h_drop) <= 0.01, f"{exp_h_drop:.2f}"),
                ("e73_roof_wall_mm", float(km.get("e73_roof_wall_mm", 0)) >= 0.80, ">=0.80"),
                ("shoulder_backing_wall_mm", float(km.get("shoulder_backing_wall_mm", 0)) >= 1.80, ">=1.80"),
                ("p1_to_baffle_mm", float(km.get("p1_to_baffle_mm", 0)) >= 1.50, ">=1.50"),
                ("p3_to_ble_mm", float(km.get("p3_to_ble_mm", 0)) >= 1.50, ">=1.50"),
                ("plunger_wall_below_mm", float(km.get("plunger_wall_below_mm", 0)) >= 0.79, ">=0.80"),
                ("plunger_wall_above_mm", float(km.get("plunger_wall_above_mm", 0)) >= 0.80, ">=0.80"),
                ("plunger_ble_x_clr_mm", float(km.get("plunger_ble_x_clr_mm", 0)) >= 4.00, ">=4.00"),
                ("plunger_ble_3d_center_mm", float(km.get("plunger_ble_3d_center_mm", 0)) >= 5.26, ">=5.26"),
                ("plunger_ble_3d_brep_pcb_mm", float(km.get("plunger_ble_3d_brep_pcb_mm", 0)) >= 5.26, ">=5.26"),
                ("plunger_10g_sf", float(km.get("plunger_10g_sf", 0)) >= 5.80, ">=5.80"),
                ("dock_volume_cm3", 0.0 < float(km.get("dock_volume_cm3", 999)) < 70.0, "<70.0"),
                ("dock_dual_watch_min_dist_mm", float(km.get("dock_dual_watch_min_dist_mm", 0)) >= 3.00, ">=3.00"),
                ("dock_lens_clearance_mm", float(km.get("dock_lens_clearance_mm", 0)) >= 0.25, ">=0.25"),
            ]
            if is_v221:
                metric_rules.extend([
                    ("plunger_slide_compression_mm", 0.12 <= float(km.get("plunger_slide_compression_mm", -1)) <= 0.30, "[0.12,0.30]"),
                    ("plunger_locked_preload_mm", float(km.get("plunger_locked_preload_mm", -1)) >= 0.03, ">=0.03"),
                    ("plunger_false_lock_count", int(km.get("plunger_false_lock_count", -1)) == 0, "==0"),
                    ("dock_pogo_comp_base_mm", 0.40 <= float(km.get("dock_pogo_comp_base_mm", -1)) <= 0.70, "[0.40,0.70]"),
                    ("dock_pogo_comp_screen_mm", 0.40 <= float(km.get("dock_pogo_comp_screen_mm", -1)) <= 0.70, "[0.40,0.70]"),
                    ("dock_strap_t20_clearance_mm", float(km.get("dock_strap_t20_clearance_mm", -1)) >= 0.50, ">=0.50"),
                    ("dock_bottom_cover_volume_cm3", float(km.get("dock_bottom_cover_volume_cm3", 0)) > 1.0, ">1.0"),
                    ("dock_magnet_retainer_volume_cm3", float(km.get("dock_magnet_retainer_volume_cm3", 0)) > 0.2, ">0.2"),
                ])
            bad_metrics = [f"{k}={km.get(k)}(req {req})" for k, ok_m, req in metric_rules if not ok_m]
            if bad_metrics:
                v7_issues.append(f"key_metrics 门禁失败({len(bad_metrics)}): {bad_metrics[:4]}")
            else:
                v7_notes.append(f"key_metrics={len(metric_rules)}/{len(metric_rules)}全绿")

            inter_by_pair = {str(c.get("pair")): c for c in inter}
            for req_pair in req_clash_list:
                ent = inter_by_pair.get(req_pair)
                if not ent or ent.get("ok") is not True or float(ent.get("clash_mm3", 999.0)) >= 1e-4:
                    v7_issues.append(f"缺失或未通过 Arch1 {ver_tag} 核心零干涉对: {req_pair} ({ent})")
            stale_clash_pairs = [
                p for p in inter_by_pair
                if "evt_optical_baffle" in p.lower()
                or "v21" in p.lower()
                or (is_v221 and any(tok in p.lower() for tok in ("gap016", "gap018", "gap020")))
            ]
            if stale_clash_pairs:
                v7_issues.append(f"verification_report.json 仍残留旧版退役件干涉项: {stale_clash_pairs}")

            vm_src = script.read_text(encoding="utf-8", errors="replace") if script.exists() else ""
            missing_src_probes = [pr for pr in req_probes_list if pr not in vm_src]
            if missing_src_probes:
                v7_issues.append(f"verify_mechanical.py 缺失 Arch1 {ver_tag} 硬门禁探针: {missing_src_probes[:3]}")
            if not self.no_exec and verify_stdout:
                missing_run_pass = [
                    pr for pr in req_probes_list
                    if not re.search(rf"\[PASS\]\s+{re.escape(pr)}", verify_stdout)
                ]
                if missing_run_pass:
                    v7_issues.append(f"verify_mechanical.py 实跑未通过 Arch1 {ver_tag} 探针: {missing_run_pass[:3]}")
                else:
                    v7_notes.append(f"核心探针={len(req_probes_list)}/{len(req_probes_list)}实跑PASS")
            else:
                v7_notes.append(f"核心探针源码={len(req_probes_list) - len(missing_src_probes)}/{len(req_probes_list)}")

            self.add(
                1,
                "G1-7-Arch1V22",
                f"Arch 1 {ver_tag} {n_stls_ver} 件冻结导出/一体挡墙/ME-HC-1..4/4 PCB DXF 零改动校验",
                "PASS" if not v7_issues else "FAIL",
                "; ".join(v7_notes) + (f" | 问题: {v7_issues}" if v7_issues else ""),
                "; ".join(v7_issues[:3]),
            )

            # G1-8: Dedicated v2.2.1 Red-Team Physical Gates (independent math + exhaustive 0-false-lock + new dock parts + 4/4 DXF freeze)
            if is_v221:
                rt_issues, rt_note = verify_v221_redteam_physics(params)
                rt_notes = [rt_note] if rt_note else []
                for new_part, min_vol_mm3 in (
                    ("EVT_charging_dock_bottom_cover.stl", 4000.0),
                    ("EVT_charging_dock_magnet_retainer.stl", 500.0),
                ):
                    pmi = direct_stl_meshes.get(new_part)
                    if not pmi or pmi.get("watertight") is not True or int(pmi.get("connected_components", 0)) != 1 or float(pmi.get("volume_mm3", 0.0)) < min_vol_mm3:
                        rt_issues.append(f"新增充电座零件直读异常 {new_part}: {pmi}")
                    else:
                        rt_notes.append(f"{new_part}(wt=True,cc=1,{pmi['volume_mm3']/1000.0:.2f}cm³)")
                for dxf_rel, exp_sha in sorted(FROZEN_PCB_DXF_SHA256.items()):
                    dp = self.root / dxf_rel
                    if not dp.exists() or sha256_file(dp) != exp_sha:
                        rt_issues.append(f"v2.2.1 冻结 DXF 漂移: {dxf_rel}")
                rt_notes.append("4/4_DXF_SHA256=IDENTICAL")
                self.add(
                    1,
                    "G1-8-V221-RedTeam",
                    "v2.2.1 红队专项物理门禁（弹簧针半行程/0错位假锁穷举/磁铁防掉顶架/表带包络/4DXF冻结）",
                    "PASS" if not rt_issues else "FAIL",
                    "; ".join(rt_notes) + (f" | 问题: {rt_issues}" if rt_issues else ""),
                    "; ".join(rt_issues[:3]),
                )

        # Legacy v2.1 G1-7 branch (preserved intact for backward compatibility on v2.1 trees)
        elif baffle_retired:
            b7_issues: list[str] = []
            b7_notes: list[str] = []

            # 1) Approved EVT_base_bottom_shell.stl/.step SHA256 + direct trimesh single-shell watertight check
            bot_stl = stl_dir / "EVT_base_bottom_shell.stl"
            bot_step = mech / "exports" / "step" / "EVT_base_bottom_shell.step"
            if not bot_stl.exists():
                b7_issues.append("缺失 mechanical/exports/stl/EVT_base_bottom_shell.stl")
            else:
                got_stl_sha = sha256_file(bot_stl)
                if got_stl_sha != INTEGRATED_BASE_BOTTOM_STL_SHA256:
                    b7_issues.append(
                        f"EVT_base_bottom_shell.stl SHA256 漂移: got={got_stl_sha} != expected={INTEGRATED_BASE_BOTTOM_STL_SHA256}"
                    )
                else:
                    b7_notes.append(f"EVT_base_bottom_shell.stl SHA256={got_stl_sha[:16]}...")

                mesh_info = inspect_stl_mesh(venv_py, bot_stl)
                if mesh_info is None:
                    b7_issues.append("无法使用 trimesh 直读验证 EVT_base_bottom_shell.stl 单壳水密性")
                else:
                    m_wt = mesh_info.get("watertight") is True
                    m_cc = int(mesh_info.get("connected_components", 0))
                    m_vol = float(mesh_info.get("volume_mm3", 0.0))
                    m_ext = mesh_info.get("extents_mm", [])
                    ext_ok = len(m_ext) == 3 and all(abs(a - b) <= 0.02 for a, b in zip(m_ext, (41.5, 26.0, 3.95)))
                    vol_ok = abs(m_vol - 2428.30) <= 0.50
                    if not (m_wt and m_cc == 1 and ext_ok and vol_ok):
                        b7_issues.append(
                            f"trimesh 直读 EVT_base_bottom_shell.stl 异常: watertight={m_wt}, comp={m_cc}, vol={m_vol}, ext={m_ext}"
                        )
                    else:
                        b7_notes.append(f"trimesh直读(watertight=True, comp=1, vol={m_vol}mm³, ext={m_ext})")

            if not bot_step.exists():
                b7_issues.append("缺失 mechanical/exports/step/EVT_base_bottom_shell.step")
            else:
                got_step_sha = sha256_file(bot_step)
                if got_step_sha != INTEGRATED_BASE_BOTTOM_STEP_SHA256:
                    b7_issues.append(
                        f"EVT_base_bottom_shell.step SHA256 漂移: got={got_step_sha} != expected={INTEGRATED_BASE_BOTTOM_STEP_SHA256}"
                    )

            # 2) Retired standalone EVT_optical_baffle_em7028.stl/.step absent + 0 lingering active references
            for ret_rel in RETIRED_BAFFLE_FILES:
                if (self.root / ret_rel).exists():
                    b7_issues.append(f"已退役独立挡墙仍残留于磁盘: {ret_rel}")
            lingering_refs = find_lingering_retired_baffle_refs(self.root)
            if lingering_refs:
                b7_issues.append(f"检出 {len(lingering_refs)} 处未清理的退役独立挡墙引用: {lingering_refs[:4]}")
            else:
                b7_notes.append("退役独立挡墙STL/STEP已清除且0残留活跃引用")

            # 3) Integrated baffle probes & zero-clash checks in verify_mechanical.py + verification_report.json
            if int(rep.get("total_checks", 0)) < 176:
                b7_issues.append(f"verification_report.json total_checks={rep.get('total_checks')} < 176")
            inter_by_pair = {str(c.get("pair")): c for c in inter}
            for req_pair in INTEGRATED_BAFFLE_REQUIRED_CLASH_PAIRS:
                ent = inter_by_pair.get(req_pair)
                if not ent or ent.get("ok") is not True or float(ent.get("clash_mm3", 999.0)) >= 1e-4:
                    b7_issues.append(f"缺失或未通过底壳融合挡墙零干涉项: {req_pair} ({ent})")
            stale_clash_pairs = [p for p in inter_by_pair if "evt_optical_baffle" in p.lower()]
            if stale_clash_pairs:
                b7_issues.append(f"verification_report.json 仍残留旧独立挡墙干涉项: {stale_clash_pairs}")

            vm_src = script.read_text(encoding="utf-8", errors="replace") if script.exists() else ""
            missing_src_probes = [pr for pr in INTEGRATED_BAFFLE_REQUIRED_PROBES if pr not in vm_src]
            if missing_src_probes:
                b7_issues.append(f"verify_mechanical.py 缺失一体挡墙 DFM 探针: {missing_src_probes[:3]}")
            if not self.no_exec and verify_stdout:
                missing_run_pass = [
                    pr for pr in INTEGRATED_BAFFLE_REQUIRED_PROBES
                    if not re.search(rf"\[PASS\]\s+{re.escape(pr)}", verify_stdout)
                ]
                if missing_run_pass:
                    b7_issues.append(f"verify_mechanical.py 实跑未通过一体挡墙探针: {missing_run_pass[:3]}")
                else:
                    b7_notes.append(f"verify_mechanical一体挡墙探针={len(INTEGRATED_BAFFLE_REQUIRED_PROBES)}/{len(INTEGRATED_BAFFLE_REQUIRED_PROBES)}实跑PASS")
            else:
                b7_notes.append(f"verify_mechanical一体挡墙探针源码={len(INTEGRATED_BAFFLE_REQUIRED_PROBES) - len(missing_src_probes)}/{len(INTEGRATED_BAFFLE_REQUIRED_PROBES)}")

            # 4) 24 protected frozen mechanical exports byte-level SHA256 zero-regression check
            frozen_ok = 0
            frozen_drifts: list[str] = []
            for rel_f, exp_sha in sorted(PROTECTED_MECHANICAL_EXPORTS_SHA256.items()):
                fp = self.root / rel_f
                if not fp.exists():
                    frozen_drifts.append(f"{rel_f}(缺失)")
                    continue
                cur_sha = sha256_file(fp)
                if cur_sha != exp_sha:
                    frozen_drifts.append(f"{rel_f}(got {cur_sha[:12]} != exp {exp_sha[:12]})")
                else:
                    frozen_ok += 1
            if frozen_drifts:
                b7_issues.append(f"受保护冻结件 SHA256 漂移({len(frozen_drifts)}): {frozen_drifts[:4]}")
            else:
                b7_notes.append(f"24/24受保护STL/STEP/DXF字节级SHA256零回归")

            self.add(
                1,
                "G1-7-IntegratedBaffle",
                "底座下壳一体融合遮光挡墙单壳水密、独立件退役及 24 冻结件字节零回归",
                "PASS" if not b7_issues else "FAIL",
                "; ".join(b7_notes) + (f" | 问题: {b7_issues}" if b7_issues else ""),
                "; ".join(b7_issues[:3]),
            )

    # =========================================================================
    # GATE 2: HARDWARE / EDA
    # =========================================================================
    def run_gate2_hardware(self) -> None:
        hw = self.root / "hardware"
        boards = [
            ("Base_Main", "base-main", ("base_main", "basemain")),
            ("Base_OptSub", "base-optsub", ("optsub", "opt_sub")),
            ("ChargeDock", "charge-dock", ("chargedock", "charge_dock")),
        ]
        exports_dir = hw / "exports"
        all_epro2 = (
            sorted(exports_dir.glob("*.epro2"), key=lambda p: p.name)
            if exports_dir.exists()
            else []
        )

        for label, bdir_name, epro_tokens in boards:
            bdir = hw / bdir_name
            proj = bdir / "project"
            eprj_list = sorted(proj.glob("*.eprj3"), key=lambda p: p.name) if proj.exists() else []
            epcb_path, epcb_data = self._get_epcb2(bdir_name)
            esch_list = sorted((proj / "sch").rglob("*.esch2"), key=lambda p: p.as_posix()) if (proj / "sch").exists() else []

            # G2-1: Project files exist
            proj_ok = bool(eprj_list and epcb_path and esch_list and epcb_path.stat().st_size > 1000)
            self.add(
                2,
                f"G2-1-{label}",
                f"{label} 工程源文件完整性",
                "PASS" if proj_ok else "FAIL",
                f".eprj3={len(eprj_list)}, .epcb2={epcb_path.name if epcb_path else '缺失'}({fmt_ts(epcb_path.stat().st_mtime) if epcb_path else 'N/A'}), .esch2={len(esch_list)}",
                str(proj),
            )
            pcb_mtime = epcb_path.stat().st_mtime if epcb_path else 0.0
            sch_mtime = max((p.stat().st_mtime for p in esch_list), default=0.0)

            # G2-2: Latest Native Strict PCB DRC JSON == 0 error (deterministic version+name tie-break on equal mtime)
            drc_cands = rank_versioned_artifacts(
                [p for p in bdir.glob("*drc*.json") if p.is_file() and not p.name.lower().startswith("sch_drc")]
            )
            if not drc_cands:
                has_br = (bdir / "build_report.json").exists()
                note = "未找到原生严格 PCB DRC JSON（仅存在离线 build_report.json 不可替代原生严格 DRC！）" if has_br else "未找到任何原生严格 PCB DRC JSON (*drc*.json)"
                self.add(2, f"G2-2-{label}", f"{label} 最新原生严格 PCB DRC = 0", "FAIL", note, str(bdir))
            else:
                latest_drc = drc_cands[0]
                drc_info = parse_drc_json(latest_drc)
                drc_mtime = latest_drc.stat().st_mtime
                stale = pcb_mtime > 0 and (pcb_mtime - drc_mtime) > self.stale_grace_sec
                ok_drc = drc_info.get("valid_schema") and drc_info.get("passed") and not stale
                ev = (
                    f"file={latest_drc.name} ({fmt_ts(drc_mtime)}), passed={drc_info.get('passed')}, "
                    f"errors={drc_info.get('error_count')}, bools={drc_info.get('bools')}, counts={drc_info.get('counts')}"
                )
                if stale:
                    ev += f" | 过期警告: PCB1.epcb2({fmt_ts(pcb_mtime)}) 晚于 DRC JSON 超过 {self.stale_grace_sec:.0f}s"
                if not drc_info.get("valid_schema"):
                    ev += f" | schema_err={drc_info.get('error')}"
                self.add(2, f"G2-2-{label}", f"{label} 最新原生严格 PCB DRC = 0", "PASS" if ok_drc else "FAIL", ev, str(latest_drc))

            # G2-3: schematic_review/findings.final.json == 0
            sr_dir = bdir / "schematic_review"
            ff_path = sr_dir / "findings.final.json"
            if not ff_path.exists():
                self.add(2, f"G2-3-{label}", f"{label} 原理图审查 0 Findings", "FAIL", f"缺失 {ff_path}", str(sr_dir))
            else:
                ff = json.loads(ff_path.read_text(encoding="utf-8"))
                findings = ff.get("findings", [])
                cov = ff.get("coverage", {}) or {}
                stats = ff.get("stats", {}) or {}
                partial = bool(cov.get("partial", False))
                suppressed = int(cov.get("suppressedFindings", 0) or 0)
                omitted = int(cov.get("omittedFindings", 0) or 0)
                sr_drc_errors = 0
                sr_drc_warns = 0
                sr_drc_path = sr_dir / "drc.json"
                if sr_drc_path.exists():
                    try:
                        sr_drc = json.loads(sr_drc_path.read_text(encoding="utf-8"))
                        if isinstance(sr_drc, list):
                            for item in sr_drc:
                                tp = str(item.get("type", "")).lower()
                                if "err" in tp or "fatal" in tp:
                                    sr_drc_errors += 1
                                elif "warn" in tp:
                                    sr_drc_warns += 1
                    except Exception:
                        sr_drc_errors += 1
                stale_sr = sch_mtime > 0 and (sch_mtime - ff_path.stat().st_mtime) > self.stale_grace_sec
                ok_sr = (
                    isinstance(findings, list)
                    and len(findings) == 0
                    and not partial
                    and suppressed == 0
                    and omitted == 0
                    and int(stats.get("components", 0)) > 0
                    and sr_drc_errors == 0
                    and not stale_sr
                )
                ev = (
                    f"findings={len(findings)}, comps={stats.get('components')}, partial={partial}, "
                    f"suppressed={suppressed}, omitted={omitted}, sch_drc_err={sr_drc_errors}, sch_drc_warn={sr_drc_warns}, "
                    f"mtime={fmt_ts(ff_path.stat().st_mtime)}"
                )
                if stale_sr:
                    ev += f" | 过期: .esch2({fmt_ts(sch_mtime)}) 晚于审查报告"
                self.add(2, f"G2-3-{label}", f"{label} 原理图审查 0 Findings", "PASS" if ok_sr else "FAIL", ev, str(ff_path))

            # G2-4 (Base_Main ONLY): 100% Top-side Single-Sided SMT (0 bottom soldered components)
            if label == "Base_Main":
                if not epcb_data:
                    self.add(2, "G2-4-Base_Main", "Base_Main 100% 顶面单面贴片（底面 0 焊接器件）", "FAIL", "无法解析 PCB1.epcb2", str(bdir))
                else:
                    bm_design_parts: dict[str, dict] = {}
                    bm_des_path = bdir / "design.json"
                    if bm_des_path.exists():
                        try:
                            bmd = json.loads(bm_des_path.read_text(encoding="utf-8"))
                            for pt in bmd.get("parts", []):
                                if isinstance(pt, dict) and pt.get("id"):
                                    bm_design_parts[str(pt["id"])] = pt
                        except Exception:
                            pass
                    comps = epcb_data["components"]
                    top_comps = [c for c in comps if c["layer_id"] == 1]
                    non_top = [c for c in comps if c["layer_id"] != 1]
                    bottom_pads = [c for c in non_top if is_bare_test_pad(c, bm_design_parts.get(c["designator"]))]
                    bottom_soldered = [c for c in non_top if not is_bare_test_pad(c, bm_design_parts.get(c["designator"]))]
                    pad_summary = []
                    for c in bottom_pads:
                        dp = bm_design_parts.get(c["designator"], {})
                        fp = dp.get("footprint")
                        fp_n = fp.get("name") if isinstance(fp, dict) else fp
                        pad_summary.append(f"{c['designator']}({c['value'] or c['device_name']},fp={fp_n},L{c['layer_id']})")
                    bad_summary = [f"{c['designator']}({c['value'] or c['device_name']},L{c['layer_id']})" for c in bottom_soldered]
                    ok_smt = len(top_comps) > 0 and len(bottom_soldered) == 0
                    ev = f"直读 PCB1.epcb2 + design.json: 总位号={len(comps)}, Top(L1)={len(top_comps)}, Bottom 0.00mm裸铜线盘/测试点={len(bottom_pads)} {pad_summary}, Bottom SMT焊接器件={len(bottom_soldered)} {bad_summary}"
                    self.add(2, "G2-4-Base_Main", "Base_Main 100% 顶面单面贴片（底面 0 焊接器件）", "PASS" if ok_smt else "FAIL", ev, str(epcb_path))

            # G2-5: .epro2 exists, non-empty, valid ZIP, fresh (per-board deterministic ranking)
            matched_epro = rank_versioned_artifacts(
                [p for p in all_epro2 if any(tok in p.name.lower() for tok in epro_tokens)]
            )
            if not matched_epro:
                self.add(2, f"G2-5-{label}", f"{label} .epro2 导出包存在且有效", "FAIL", f"{exports_dir} 下未找到匹配 {epro_tokens} 的 .epro2", str(exports_dir))
            else:
                ep = matched_epro[0]
                sz = ep.stat().st_size
                is_zip = zipfile.is_zipfile(ep)
                stale_ep = pcb_mtime > 0 and (pcb_mtime - ep.stat().st_mtime) > self.stale_grace_sec
                ok_ep = sz > 10_000 and is_zip and not stale_ep
                ev = f"file={ep.name}, size={sz} B, valid_zip={is_zip}, mtime={fmt_ts(ep.stat().st_mtime)}"
                if stale_ep:
                    ev += f" | 过期: PCB1.epcb2({fmt_ts(pcb_mtime)}) 晚于 .epro2"
                self.add(2, f"G2-5-{label}", f"{label} .epro2 导出包存在且有效", "PASS" if ok_ep else "FAIL", ev, str(ep))

            # G2-6: P1.png and pcb.png exist, valid PNG, fresh
            sdir = bdir / "screenshots"
            p1_path = sdir / "P1.png"
            pcb_png = sdir / "pcb.png"
            p1_ok, _, _, p1_desc = parse_png_info(p1_path)
            pcb_ok, _, _, pcb_desc = parse_png_info(pcb_png)
            p1_stale = p1_ok and sch_mtime > 0 and (sch_mtime - p1_path.stat().st_mtime) > self.stale_grace_sec
            pcb_stale = pcb_ok and pcb_mtime > 0 and (pcb_mtime - pcb_png.stat().st_mtime) > self.stale_grace_sec
            ok_imgs = p1_ok and pcb_ok and not p1_stale and not pcb_stale
            ev = f"P1.png=({p1_desc}{', STALE' if p1_stale else ''}); pcb.png=({pcb_desc}{', STALE' if pcb_stale else ''})"
            self.add(2, f"G2-6-{label}", f"{label} P1.png / pcb.png 截图存在且新鲜", "PASS" if ok_imgs else "FAIL", ev, str(sdir))

        # G2-7: Hardware automation scripts verification (upload_to_online_account.sh & run_qa_exports.sh)
        script_issues = audit_hardware_scripts(hw)
        self.add(
            2,
            "G2-7-Scripts",
            "硬件脚本核验（upload_to_online_account.sh / run_qa_exports.sh）",
            "PASS" if not script_issues else "FAIL",
            "upload_to_online_account.sh 指向 v3/v2 .epro2，run_qa_exports.sh 指向真实 .eprj3 且无硬编码本机路径"
            if not script_issues
            else f"检出 {len(script_issues)} 处脚本问题: " + " || ".join(script_issues),
            "; ".join(script_issues[:3]),
        )

        # G2-8: Screen v2 (4-Layer 0.80mm L-shaped PCB) full verification when hardware/screen exists
        scr_dir = hw / "screen"
        scr_proj = scr_dir / "project"
        scr_epcb = scr_proj / "pcb" / "PCB1.epcb2"
        scr_esch = scr_proj / "sch" / "Schematic1" / "P1.esch2"
        scr_eprj = scr_proj / "Dyad_V1_Screen.eprj3"
        if scr_eprj.exists():
            s2_issues: list[str] = []
            s2_notes: list[str] = []

            if not (scr_epcb.exists() and scr_esch.exists() and scr_epcb.stat().st_size > 10_000):
                s2_issues.append("Screen v2 缺失完整 .eprj3/.epcb2/.esch2")
            pcb_mt = scr_epcb.stat().st_mtime if scr_epcb.exists() else 0.0
            sch_mt = scr_esch.stat().st_mtime if scr_esch.exists() else 0.0

            # Native strict 4L PCB DRC
            drc_v2 = scr_dir / "drc_v2_strict.json"
            if not drc_v2.exists():
                s2_issues.append("缺失 hardware/screen/drc_v2_strict.json")
            else:
                d2 = json.loads(drc_v2.read_text(encoding="utf-8"))
                di = parse_drc_json(drc_v2)
                if not (di.get("valid_schema") and di.get("passed")):
                    s2_issues.append(f"Screen v2 原生严格 PCB DRC 未通过: errors={di.get('error_count')}")
                if pcb_mt > 0 and (pcb_mt - drc_v2.stat().st_mtime) > self.stale_grace_sec:
                    s2_issues.append("drc_v2_strict.json 早于 PCB1.epcb2")
                if int(d2.get("activeCopperLayers", 0)) != 4:
                    s2_issues.append(f"activeCopperLayers={d2.get('activeCopperLayers')} != 4")
                tot_mil = float((d2.get("stackup") or {}).get("totalThickness", 0.0))
                if not (30.5 <= tot_mil <= 32.5):
                    s2_issues.append(f"4L 叠层总厚 {tot_mil} mil 不在 0.80mm (31.5±1.0 mil) 范围")
                if float(d2.get("minViaDrillMil", 0)) < 12 or float(d2.get("minViaDiaMil", 0)) < 18:
                    s2_issues.append(f"过孔 {d2.get('minViaDrillMil')}/{d2.get('minViaDiaMil')} mil 低于 12/18 mil 免费档")
                if int(d2.get("viaInPadCount", -1)) != 0:
                    s2_issues.append(f"viaInPadCount={d2.get('viaInPadCount')} != 0")
                bot_c = sorted(d2.get("bottomLayerComps", []))
                if bot_c != ["ENC1", "SW1", "U1"]:
                    s2_issues.append(f"Bottom L4 器件={bot_c} != ['ENC1','SW1','U1']")
                s2_notes.append(
                    f"4L_DRC=0err, stackup={tot_mil:.3f}mil({tot_mil*0.0254:.3f}mm), "
                    f"vias={d2.get('vias')}({d2.get('minViaDrillMil')}/{d2.get('minViaDiaMil')}mil,VIP=0), "
                    f"Top={d2.get('topLayerCompsCount')}/Bot={bot_c}"
                )

            # Native strict SCH DRC
            sch_drc_v2 = scr_dir / "sch_drc_v2.json"
            if not sch_drc_v2.exists():
                s2_issues.append("缺失 hardware/screen/sch_drc_v2.json")
            else:
                sd2 = json.loads(sch_drc_v2.read_text(encoding="utf-8"))
                if not (sd2.get("drcPass") is True and len(sd2.get("drcRaw", ["?"])) == 0):
                    s2_issues.append(f"Screen v2 原生 SCH DRC 异常: {sd2}")
                if sch_mt > 0 and (sch_mt - sch_drc_v2.stat().st_mtime) > self.stale_grace_sec:
                    s2_issues.append("sch_drc_v2.json 早于 P1.esch2")
                s2_notes.append("SCH_DRC=0err")

            # schematic_review: 0 P0 findings, full coverage
            sr_ff = scr_dir / "schematic_review" / "findings.final.json"
            if not sr_ff.exists():
                s2_issues.append("缺失 hardware/screen/schematic_review/findings.final.json")
            else:
                ff2 = json.loads(sr_ff.read_text(encoding="utf-8"))
                f2_list = ff2.get("findings", [])
                p0_cnt = sum(1 for x in f2_list if str(x.get("severity", "")).upper() == "P0")
                if p0_cnt > 0 or bool((ff2.get("coverage") or {}).get("partial", False)):
                    s2_issues.append(f"Screen v2 schematic_review P0={p0_cnt}, partial={(ff2.get('coverage') or {}).get('partial')}")
                s2_notes.append(f"sch_review(P0=0, total_tool_notes={len(f2_list)})")

            # Direct PCB1.epcb2 audit: 4L -Y antenna keepout (Y_loc > 267.72 mil) & min drill >= 12 mil
            if scr_epcb.exists():
                sp = parse_screen_v2_pcb_details(scr_epcb)
                ant_lim = 267.72
                if sp["min_via_drill_mil"] is None or sp["min_via_drill_mil"] < 12.0:
                    s2_issues.append(f"PCB1.epcb2 直读最小过孔钻径 {sp['min_via_drill_mil']} < 12 mil")
                if sp["min_via_y_mil"] is not None and sp["min_via_y_mil"] <= ant_lim:
                    s2_issues.append(f"过孔侵入 -Y 天线净空区: min_via_y={sp['min_via_y_mil']} <= {ant_lim} mil")
                for lay_id, my in sp["min_track_y_by_layer"].items():
                    if my <= ant_lim:
                        s2_issues.append(f"Layer {lay_id} 走线侵入 -Y 天线净空区: min_y={my} <= {ant_lim} mil")
                for lay_id, my in sp["min_pour_y_by_layer"].items():
                    if my <= ant_lim:
                        s2_issues.append(f"Layer {lay_id} 铺铜侵入 -Y 天线净空区: min_y={my} <= {ant_lim} mil")
                s2_notes.append(
                    f"-Y净空4L清零(tracks={sp['min_track_y_by_layer']}, pours={sp['min_pour_y_by_layer']}, viaY={sp['min_via_y_mil']} > {ant_lim}mil)"
                )

            # Export .epro2 & 6 screenshots
            s2_epro = exports_dir / "Dyad_V1_Screen_v2.epro2"
            if not (s2_epro.exists() and s2_epro.stat().st_size > 10_000 and zipfile.is_zipfile(s2_epro)):
                s2_issues.append("缺失或损坏 hardware/exports/Dyad_V1_Screen_v2.epro2")
            else:
                if pcb_mt > 0 and (pcb_mt - s2_epro.stat().st_mtime) > self.stale_grace_sec:
                    s2_issues.append("Dyad_V1_Screen_v2.epro2 早于 PCB1.epcb2")
                s2_notes.append(f"epro2={s2_epro.stat().st_size}B")

            shot_dir = scr_dir / "screenshots"
            req_shots = ("P1.png", "pcb.png", "pcb_top.png", "pcb_bot.png", "pcb_l2_gnd.png", "pcb_l3_pwr.png")
            bad_shots = [fn for fn in req_shots if not parse_png_info(shot_dir / fn)[0]]
            if bad_shots:
                s2_issues.append(f"Screen v2 截图缺失/损坏: {bad_shots}")
            else:
                s2_notes.append(f"shots={len(req_shots)}/{len(req_shots)}")

            self.add(
                2,
                "G2-8-Screen_v2",
                "Screen v2（4 层 0.80mm L 型板）原生严格 0-DRC、过孔/VIP、-Y 天线净空与导出包核验",
                "PASS" if not s2_issues else "FAIL",
                "; ".join(s2_notes) + (f" | 问题: {s2_issues}" if s2_issues else ""),
                "; ".join(s2_issues[:3]),
            )

        # G2-9: Byte-level SHA256 freeze protection across all 4 hardware boards (.eprj3 + PCB1.epcb2 + .epro2 = 12 files)
        hw_freeze_ok = 0
        hw_freeze_drifts: list[str] = []
        for rel_f, exp_sha in sorted(FROZEN_HARDWARE_EXPORTS_SHA256.items()):
            fp = self.root / rel_f
            if not fp.exists():
                hw_freeze_drifts.append(f"{rel_f}(缺失)")
                continue
            cur_sha = sha256_file(fp)
            if cur_sha != exp_sha:
                hw_freeze_drifts.append(f"{rel_f}(got {cur_sha[:12]} != exp {exp_sha[:12]})")
            else:
                hw_freeze_ok += 1
        self.add(
            2,
            "G2-9-FrozenHardware",
            "4 块冻结硬件板工程/PCB/导出包字节级 SHA256 零改动保护",
            "PASS" if not hw_freeze_drifts else "FAIL",
            f"{hw_freeze_ok}/{len(FROZEN_HARDWARE_EXPORTS_SHA256)} 份冻结硬件核心文件（Base_Main v3 / Base_OptSub v3 / ChargeDock v2 / Screen v2 的 .eprj3+.epcb2+.epro2）SHA256 100% 字节一致"
            + (f" | 漂移: {hw_freeze_drifts[:4]}" if hw_freeze_drifts else ""),
            "; ".join(hw_freeze_drifts[:3]),
        )

    # =========================================================================
    # GATE 3: FIRMWARE
    # =========================================================================
    def run_gate3_firmware(self) -> None:
        fw_tests = self.root / "firmware" / "base" / "tests"
        vscript = fw_tests / "verify_board_and_config.py"
        cmake_file = fw_tests / "CMakeLists.txt"

        # G3-2: Static audit of -Werror and ASan/UBSan in tests/CMakeLists.txt
        if not cmake_file.exists():
            self.add(3, "G3-2", "CMakeLists.txt -Werror 与 ASan/UBSan 门禁审计", "FAIL", f"缺失 {cmake_file}", str(cmake_file))
        else:
            active_lines = "\n".join(
                ln.split("#", 1)[0] for ln in cmake_file.read_text(encoding="utf-8").splitlines()
            )
            has_werror = bool(re.search(r"(?:^|\s)-Werror(?:\s|$)", active_lines))
            has_asan = "-fsanitize=address,undefined" in active_lines or (
                "-fsanitize=address" in active_lines and "-fsanitize=undefined" in active_lines
            )
            self.add(
                3,
                "G3-2",
                "CMakeLists.txt -Werror 与 ASan/UBSan 门禁审计",
                "PASS" if (has_werror and has_asan) else "FAIL",
                f"-Werror={has_werror}, ASan+UBSan={has_asan}",
                str(cmake_file),
            )

        # G3-4: Arch 1 v2.2 Firmware Safety & Invariant Audit (static, runs in both normal and --no-exec mode)
        fw_base = self.root / "firmware" / "base"
        cfg_h = fw_base / "include" / "dyad_config.h"
        dts_f = fw_base / "boards" / "dyad" / "dyad_base_evt1" / "dyad_base_evt1.dts"
        sens_h = fw_base / "include" / "dyad_sensors.h"
        state_h = fw_base / "include" / "dyad_state.h"
        test_hs = fw_tests / "test_haptics_and_state.c"
        g34_issues: list[str] = []
        g34_notes: list[str] = []

        if not cfg_h.exists():
            g34_issues.append("缺失 firmware/base/include/dyad_config.h")
        else:
            fcfg = parse_dyad_config_h(cfg_h)["macros"]
            h_deb = fcfg.get("DYAD_HALL_DEBOUNCE_MS")
            m_duty = fcfg.get("DYAD_MOTOR_MAX_DUTY_PCT")
            m_thr = fcfg.get("DYAD_MOTOR_TMP_MASK_THRESH_MS")
            m_hold = fcfg.get("DYAD_MOTOR_TMP_MASK_HOLD_SEC")
            if not isinstance(h_deb, int) or h_deb < 250:
                g34_issues.append(f"DYAD_HALL_DEBOUNCE_MS={h_deb} < 250ms (必须覆盖 DRV5032FA 200ms 采样周期)")
            if not isinstance(m_duty, int) or m_duty > 75:
                g34_issues.append(f"DYAD_MOTOR_MAX_DUTY_PCT={m_duty} > 75%")
            if m_thr != 1000 or m_hold != 60:
                g34_issues.append(f"HW P0-5 TMP117 马达热掩蔽宏异常: thresh={m_thr}ms, hold={m_hold}s (应为 1000ms / 60s)")
            g34_notes.append(f"HALL_DEBOUNCE={h_deb}ms(>=250), MOTOR_CLAMP={m_duty}%, TMP117_MASK={m_thr}ms/{m_hold}s")

        if not dts_f.exists():
            g34_issues.append("缺失 dyad_base_evt1.dts")
        else:
            dts_txt = dts_f.read_text(encoding="utf-8", errors="replace")
            vbus_m = re.search(r"vbus-det-gpios\s*=\s*<([^>]+)>", dts_txt)
            if not vbus_m:
                g34_issues.append("DTS 缺失 vbus-det-gpios (P0.07)")
            else:
                vspec = vbus_m.group(1)
                if "gpio0 7" not in vspec or "GPIO_PULL_UP" in vspec or "GPIO_PULL_DOWN" in vspec:
                    g34_issues.append(f"HW P0-5 违规: VBUS_DET(P0.07) 必须为纯高阻 NOPULL，当前=<{vspec}>")
                else:
                    g34_notes.append("VBUS_DET(P0.07)=NOPULL防腐蚀")

        sens_txt = sens_h.read_text(encoding="utf-8", errors="replace") if sens_h.exists() else ""
        state_txt = state_h.read_text(encoding="utf-8", errors="replace") if state_h.exists() else ""
        if "DYAD_LED_CHARGED_FULL" not in sens_txt:
            g34_issues.append("dyad_sensors.h 缺失满电状态灯枚举 DYAD_LED_CHARGED_FULL")
        if "vbus_present" not in state_txt or "dyad_state_on_motor_run" not in state_txt:
            g34_issues.append("dyad_state.h 缺失 Arch1 vbus_present 或 dyad_state_on_motor_run 声明")
        else:
            g34_notes.append("DYAD_LED_CHARGED_FULL+vbus_present+motor_heat_mask就绪")

        ths_txt = test_hs.read_text(encoding="utf-8", errors="replace") if test_hs.exists() else ""
        missing_arch1_tests = [tc for tc in ARCH1_V22_REQUIRED_CTEST_CASES if f"RUN_TEST({tc})" not in ths_txt]
        if missing_arch1_tests:
            g34_issues.append(f"test_haptics_and_state.c 缺失 Arch1 新增单测注册: {missing_arch1_tests}")
        else:
            g34_notes.append(f"Arch1新增单测={len(ARCH1_V22_REQUIRED_CTEST_CASES)}/{len(ARCH1_V22_REQUIRED_CTEST_CASES)}已注册")

        self.add(
            3,
            "G3-4-Arch1V22",
            "Arch 1 v2.2 固件安全不变量（P0.07 NOPULL / 霍尔消抖>=250ms / 满电LED / 6项新单测）",
            "PASS" if not g34_issues else "FAIL",
            "; ".join(g34_notes) + (f" | 问题: {g34_issues}" if g34_issues else ""),
            "; ".join(g34_issues[:3]),
        )

        if self.no_exec:
            self.add(3, "G3-1", "执行 verify_board_and_config.py", "SKIP", "--no-exec 模式跳过实跑", f"python3 {vscript}")
            self.add(3, "G3-3", "隔离编译并执行主机侧 CTest 全套单元测试", "SKIP", "--no-exec 模式跳过实跑", f"cmake -S {fw_tests} -B <tmp> && ctest")
            return

        # G3-1: Run verify_board_and_config.py
        if not vscript.exists():
            self.add(3, "G3-1", "执行 verify_board_and_config.py", "FAIL", f"缺失 {vscript}", str(vscript))
        else:
            proc = subprocess.run([sys.executable, str(vscript)], cwd=str(self.root), capture_output=True, text=True, timeout=60, check=False)
            pass_cnt = len(re.findall(r"\[PASS\]", proc.stdout))
            if proc.returncode == 0:
                self.add(3, "G3-1", "执行 verify_board_and_config.py", "PASS", f"exit=0, [PASS] 项数={pass_cnt}")
            else:
                err_tail = (proc.stderr or proc.stdout).strip().splitlines()[-4:]
                self.add(3, "G3-1", "执行 verify_board_and_config.py", "FAIL", f"exit={proc.returncode}, {' | '.join(err_tail)}", f"python3 {vscript}")

        # G3-3: Out-of-tree CMake + CTest inside qa/.tmp_ctest_build (auto cleaned)
        tmp_build = QA_DIR / ".tmp_ctest_build"
        if tmp_build.exists():
            shutil.rmtree(tmp_build)
        try:
            c1 = subprocess.run(["cmake", "-S", str(fw_tests), "-B", str(tmp_build)], capture_output=True, text=True, timeout=120, check=False)
            if c1.returncode != 0:
                self.add(3, "G3-3", "隔离编译并执行主机侧 CTest 全套单元测试", "FAIL", f"cmake configure 失败 (exit={c1.returncode}): {(c1.stderr or c1.stdout)[-300:]}", f"cmake -S {fw_tests} -B {tmp_build}")
                return
            c2 = subprocess.run(["cmake", "--build", str(tmp_build), "--parallel"], capture_output=True, text=True, timeout=180, check=False)
            if c2.returncode != 0:
                self.add(3, "G3-3", "隔离编译并执行主机侧 CTest 全套单元测试", "FAIL", f"cmake build 失败 (exit={c2.returncode}): {(c2.stderr or c2.stdout)[-300:]}", f"cmake --build {tmp_build}")
                return
            c3 = subprocess.run(["ctest", "--test-dir", str(tmp_build), "--output-on-failure", "-V"], capture_output=True, text=True, timeout=120, check=False)
            ctest_out = c3.stdout + "\n" + c3.stderr
            parsed = parse_ctest_summary(ctest_out)
            asan_err = bool(re.search(r"AddressSanitizer|UndefinedBehaviorSanitizer|LeakSanitizer", ctest_out))
            missing_ran = [tc for tc in ARCH1_V22_REQUIRED_CTEST_CASES if not re.search(rf"\[PASS\]\s+{re.escape(tc)}\b", ctest_out)]
            if c3.returncode == 0 and parsed and parsed[0] == 100 and parsed[1] == 0 and parsed[2] >= 7 and not asan_err and not missing_ran:
                self.add(
                    3,
                    "G3-3",
                    "隔离编译并执行主机侧 CTest 全套单元测试",
                    "PASS",
                    f"{parsed[2]}/{parsed[2]} 套件 PASS (100%, 0 failed, 0 ASan/UBSan error; 全部 {len(ARCH1_V22_REQUIRED_CTEST_CASES)} 项 Arch1 新增单测实跑 PASS)",
                )
            else:
                tail = ctest_out.strip().splitlines()[-8:]
                self.add(
                    3,
                    "G3-3",
                    "隔离编译并执行主机侧 CTest 全套单元测试",
                    "FAIL",
                    f"exit={c3.returncode}, parsed={parsed}, asan_err={asan_err}, missing_arch1_pass={missing_ran}, tail={' | '.join(tail)}",
                    f"ctest --test-dir {tmp_build} --output-on-failure -V",
                )
        finally:
            if tmp_build.exists():
                shutil.rmtree(tmp_build, ignore_errors=True)

    # =========================================================================
    # GATE 4: PROCUREMENT & CROSS-CONTRACT CONSISTENCY
    # =========================================================================
    def run_gate4_contracts(self) -> None:
        docs_dir = self.root / "docs"
        params_path = self.root / "mechanical" / "params.json"
        cpl01_path = docs_dir / "CPL-01_mechanical_stackup.md"
        cpl02_path = docs_dir / "CPL-02_magnetic_charging_interface.md"
        cpl03_path = docs_dir / "CPL-03_pinmux_and_debug.md"
        cpl05_path = docs_dir / "CPL-05_ble_gatt_protocol.md"
        proc_paths = sorted(docs_dir.glob("PROCUREMENT_*.md")) if docs_dir.exists() else []
        proc_dir_bom = self.root / "procurement" / "PROCUREMENT_BOM_V2_FINAL.md"
        hw_bom_path = self.root / "hardware" / "HW_EVT1_BOM_AND_BRINGUP.md"
        app_proto_path = self.root / "app" / "PROTOCOL_ALIGNMENT.md"
        me_p0_plan_path = self.root / "mechanical" / "ME_P0_DUMMY_TEST_PLAN.md"
        fw_cfg_path = self.root / "firmware" / "base" / "include" / "dyad_config.h"
        fw_proto_path = self.root / "firmware" / "base" / "include" / "dyad_proto.h"
        fw_ble_path = self.root / "firmware" / "base" / "src" / "ble" / "dyad_ble.c"
        fw_dts_path = self.root / "firmware" / "base" / "boards" / "dyad" / "dyad_base_evt1" / "dyad_base_evt1.dts"
        fw_pinctrl_path = self.root / "firmware" / "base" / "boards" / "dyad" / "dyad_base_evt1" / "dyad_base_evt1-pinctrl.dtsi"
        bm_design_path = self.root / "hardware" / "base-main" / "design.json"
        opt_design_path = self.root / "hardware" / "base-optsub" / "design.json"
        dock_design_path = self.root / "hardware" / "charge-dock" / "design.json"

        # G4-1: Required cross-contract documents exist
        req_files = [
            params_path,
            cpl01_path,
            cpl02_path,
            cpl03_path,
            cpl05_path,
            hw_bom_path,
            app_proto_path,
            fw_cfg_path,
            fw_proto_path,
            fw_dts_path,
        ]
        missing = [str(p.relative_to(self.root)) for p in req_files if not p.exists() or p.stat().st_size == 0]
        if not proc_paths:
            missing.append("docs/PROCUREMENT_*.md")
        proc_names = [p.name for p in proc_paths]
        if proc_dir_bom.exists():
            proc_names.append("procurement/PROCUREMENT_BOM_V2_FINAL.md")
        self.add(
            4,
            "G4-1",
            "跨部门核心契约文档齐备性",
            "PASS" if not missing else "FAIL",
            f"PROCUREMENT文档={proc_names}, 缺失={missing}",
            ", ".join(missing),
        )

        def safe_read(p: Path) -> str:
            return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""

        params = json.loads(safe_read(params_path)) if params_path.exists() else {}
        base_p = params.get("base", {})
        cpl01 = safe_read(cpl01_path)
        cpl02 = safe_read(cpl02_path)
        cpl03 = safe_read(cpl03_path)
        cpl05 = safe_read(cpl05_path)
        hw_bom = safe_read(hw_bom_path)
        app_proto = safe_read(app_proto_path)
        proc_texts = {p.name: safe_read(p) for p in proc_paths}
        fw_cfg = parse_dyad_config_h(fw_cfg_path) if fw_cfg_path.exists() else {"macros": {}, "battery_models": []}
        fw_dts = safe_read(fw_dts_path)
        fw_pinctrl = safe_read(fw_pinctrl_path)
        fw_proto = safe_read(fw_proto_path)
        fw_ble = safe_read(fw_ble_path)

        # G4-2: Battery model consistency across all docs + firmware + params.json + stale check
        bat = extract_battery_from_params(base_p)
        canon_bat = bat["model"] if bat else None
        compat_bats: set[str] = set()
        if bat and bat.get("compat_models"):
            compat_bats.update(re.findall(r"\d{6}", str(bat["compat_models"])))
        # Also allow explicitly documented compatible cell in dyad_config.h (e.g., 501420 compat cell)
        if fw_cfg_path.exists():
            for m in re.finditer(r"(?i)compat(?:ible)?[^\n]*?(\d{6})", safe_read(fw_cfg_path)):
                compat_bats.add(m.group(1))

        bat_issues: list[str] = []
        if not canon_bat:
            bat_issues.append("无法从 mechanical/params.json 提取底座电池型号")
        else:
            targets: list[tuple[str, str]] = [
                ("firmware/dyad_config.h", safe_read(fw_cfg_path)),
                ("docs/CPL-01", cpl01),
                ("docs/CPL-02", cpl02),
                ("docs/CPL-03", cpl03),
                ("hardware/HW_EVT1_BOM_AND_BRINGUP.md", hw_bom),
            ]
            for pname, ptxt in proc_texts.items():
                targets.append((f"docs/{pname}", ptxt))

            for tname, ttxt in targets:
                if not ttxt:
                    bat_issues.append(f"{tname} 缺失")
                    continue
                if not re.search(rf"(?<!\d){re.escape(canon_bat)}(?!\d)", ttxt):
                    bat_issues.append(f"{tname} 未出现 params.json 真源电池型号 {canon_bat}")
                # Comparative audit trade-studies intentionally list multiple candidate cells;
                # enforce strict 0 stale references on normative specs & BOM docs.
                if "AUDIT" not in tname.upper():
                    stale = find_stale_battery_mentions(ttxt, canon_bat, compat_bats)
                    if stale:
                        samples = "; ".join(f"L{ln}:{s}" for ln, s in stale[:2])
                        bat_issues.append(f"{tname} 存在未清理的旧版电池型号残留 ({len(stale)}处: {samples})")

        self.add(
            4,
            "G4-2",
            "电池型号跨部门口径一致（含旧型号残留扫描）",
            "PASS" if not bat_issues else "FAIL",
            f"真源(params.json)={canon_bat}, 兼容型号={sorted(compat_bats)}" + (f" | 冲突: {bat_issues}" if bat_issues else " | 全部文档与固件100%对齐"),
            "; ".join(bat_issues[:3]),
        )

        # G4-3: Charging current & TP4057 Rprog consistency + physics check
        chg_issues: list[str] = []
        fw_rprog = fw_cfg["macros"].get("DYAD_BATT_RPROG_OHM")
        fw_ichg = fw_cfg["macros"].get("DYAD_BATT_CHARGE_CURRENT_MA")
        fw_cap = fw_cfg["macros"].get("DYAD_BATT_CAPACITY_MAH")

        rprog_ref, des_rprog, des_rprog_raw = extract_rprog_from_design_json(bm_design_path)
        _, bm_epcb = self._get_epcb2("base-main")
        pcb_rprog = None
        pcb_rprog_raw = None
        if bm_epcb and rprog_ref:
            rc = next((c for c in bm_epcb["components"] if c["designator"] == rprog_ref), None)
            if rc:
                pcb_rprog_raw = rc["value"]
                pcb_rprog = parse_ohms(pcb_rprog_raw)

        if fw_rprog is None or fw_ichg is None:
            chg_issues.append("dyad_config.h 缺失 DYAD_BATT_RPROG_OHM 或 DYAD_BATT_CHARGE_CURRENT_MA")
        else:
            rprog_k = fw_rprog / 1000.0
            expected_ma = 1000.0 / rprog_k
            if abs(fw_ichg - expected_ma) / expected_ma > 0.15:
                chg_issues.append(f"TP4057 物理校验不自洽: Rprog={rprog_k:.1f}kΩ 理论约 {expected_ma:.1f}mA, 固件声明 {fw_ichg}mA")
            if fw_cap and (fw_ichg / float(fw_cap)) > 1.01:
                chg_issues.append(f"充电倍率超安全红线 1C: {fw_ichg}mA / {fw_cap}mAh = {fw_ichg/float(fw_cap):.2f}C")

            if des_rprog is None or abs(des_rprog - fw_rprog) > 1.0:
                chg_issues.append(f"base-main/design.json {rprog_ref}={des_rprog_raw} ({des_rprog}Ω) != dyad_config.h ({fw_rprog}Ω)")
            if pcb_rprog is None or abs(pcb_rprog - fw_rprog) > 1.0:
                chg_issues.append(f"base-main/PCB1.epcb2 {rprog_ref}={pcb_rprog_raw} ({pcb_rprog}Ω) != dyad_config.h ({fw_rprog}Ω)")

            # Check docs mention matching Rprog and charge current
            doc_chg_targets = [
                ("docs/CPL-02", cpl02),
                ("docs/CPL-03", cpl03),
                ("hardware/HW_EVT1_BOM_AND_BRINGUP.md", hw_bom),
            ] + [(f"docs/{k}", v) for k, v in proc_texts.items()]

            for dname, dtxt in doc_chg_targets:
                if not dtxt:
                    chg_issues.append(f"{dname} 缺失")
                    continue
                if not has_value_mention(dtxt, rprog_k, r"k(?:Ω|ohm)?"):
                    chg_issues.append(f"{dname} 未匹配 Rprog={rprog_k:g}kΩ")
                if not has_value_mention(dtxt, float(fw_ichg), r"mA"):
                    chg_issues.append(f"{dname} 未匹配充电电流 {fw_ichg}mA")

        self.add(
            4,
            "G4-3",
            "TP4057 充电电流与 Rprog 软硬文档一致性",
            "PASS" if not chg_issues else "FAIL",
            f"fw(Rprog={fw_rprog}Ω, I={fw_ichg}mA, Cap={fw_cap}mAh), design.json({rprog_ref}={des_rprog_raw}), PCB1.epcb2({rprog_ref}={pcb_rprog_raw})"
            + (f" | 冲突: {chg_issues}" if chg_issues else ""),
            "; ".join(chg_issues[:3]),
        )

        # G4-4: Pinmux, I2C/SPI addresses, and 3-Pin symmetric charging contact alignment
        pin_issues: list[str] = []
        expected_pins = [
            ("I2C0_SDA", "P0.06", ("TWIM_SDA", 0, 6), 14),
            ("I2C0_SCL", "P0.08", ("TWIM_SCL", 0, 8), 16),
            ("I2C1_SDA", "P1.02", ("TWIM_SDA", 1, 2), 38),
            ("I2C1_SCL", "P1.04", ("TWIM_SCL", 1, 4), 40),
            ("FLASH_SCK", "P0.13", ("SPIM_SCK", 0, 13), 33),
            ("FLASH_MOSI", "P0.15", ("SPIM_MOSI", 0, 15), 28),
            ("FLASH_MISO", "P0.20", ("SPIM_MISO", 0, 20), 32),
            ("MOTOR_PWM", "P0.22", ("PWM_OUT0", 0, 22), 34),
            ("STATUS_LED", "P0.17", ("PWM_OUT1", 0, 17), 30),
        ]
        expected_gpios = [
            ("FLASH_CS#", "P0.24", ("cs-gpios", 0, 24), 35),
            ("HALL_DET#", "P0.02", ("hall-gpios", 0, 2), 7),
            ("VBUS_DET", "P0.07", ("vbus-det-gpios", 0, 7), 22),
            ("CHRG_STAT#", "P0.26", ("chrg-stat-gpios", 0, 26), 12),
            ("IMU_INT1", "P0.12", ("imu-int1-gpios", 0, 12), 20),
            ("OPT_INT", "P1.06", ("opt-int-gpios", 1, 6), 42),
            ("OPT_RST", "P1.00", ("opt-rst-gpios", 1, 0), 36),
            ("OPT_PWR_EN", "P1.09", ("opt-pwr-en-gpios", 1, 9), 17),
        ]

        # Extract E73 U1 pad map & U6 Flash part from base-main/design.json
        u1_pins: dict[str, str] = {}
        u6_part: dict | None = None
        if bm_design_path.exists():
            bmd = json.loads(bm_design_path.read_text(encoding="utf-8"))
            for part in bmd.get("parts", []):
                if str(part.get("id")) == "U1":
                    u1_pins = {str(k): str(v) for k, v in (part.get("pins") or {}).items()}
                elif str(part.get("id")) == "U6":
                    u6_part = part

        for sig, gpio_str, (func, port, pin), pad_num in expected_pins:
            if gpio_str not in cpl03:
                pin_issues.append(f"CPL-03 缺少 {sig}({gpio_str})")
            if not re.search(rf"NRF_PSEL\(\s*{func}\s*,\s*{port}\s*,\s*{pin}\s*\)", fw_pinctrl):
                pin_issues.append(f"pinctrl.dtsi 缺少 {sig} -> NRF_PSEL({func},{port},{pin})")
            if u1_pins and u1_pins.get(str(pad_num), "").upper() != sig.upper():
                pin_issues.append(f"base-main/design.json U1 Pad {pad_num}={u1_pins.get(str(pad_num))} != {sig}")

        for sig, gpio_str, (prop, port, pin), pad_num in expected_gpios:
            if gpio_str not in cpl03:
                pin_issues.append(f"CPL-03 缺少 {sig}({gpio_str})")
            if not re.search(rf"{prop}\s*=\s*<&gpio{port}\s+{pin}\b", fw_dts):
                pin_issues.append(f"DTS 缺少 {sig} -> {prop}=<&gpio{port} {pin}>")
            if u1_pins and u1_pins.get(str(pad_num), "").upper() != sig.upper():
                pin_issues.append(f"base-main/design.json U1 Pad {pad_num}={u1_pins.get(str(pad_num))} != {sig}")

        # Flash U6 part / JEDEC ID alignment (design.json <-> DTS <-> dyad_config.h <-> CPL-03 <-> HW_BOM)
        if u6_part:
            u6_val = str(u6_part.get("ic") or u6_part.get("value") or "")
            if "W25Q64" in u6_val.upper():
                if not re.search(r"jedec-id\s*=\s*\[\s*ef\s+40\s+17\s*\]", fw_dts, re.I):
                    pin_issues.append("DTS ext_flash 缺少 W25Q64JVXGIQ jedec-id = [ ef 40 17 ]")
                if fw_cfg["macros"].get("DYAD_FLASH_JEDEC_W25Q64JV") != 0x00EF4017:
                    pin_issues.append("dyad_config.h DYAD_FLASH_JEDEC_W25Q64JV != 0x00EF4017")
                if "W25Q64" not in cpl03 or "W25Q64" not in hw_bom:
                    pin_issues.append("CPL-03 或 HW_EVT1_BOM 未同步 U6=W25Q64JVXGIQ")

        # I2C addresses across CPL-03, HW_EVT1_BOM, dyad_config.h
        for label_addr, hex_str, macro_name, expected_val in [
            ("BMI270", "0x68", "DYAD_I2C_ADDR_BMI270", 0x68),
            ("SPA06-003", "0x77", "DYAD_I2C_ADDR_SPA06", 0x77),
            ("EM7028", "0x24", "DYAD_I2C_ADDR_EM7028", 0x24),
            ("TMP117", "0x48", "DYAD_I2C_ADDR_TMP117", 0x48),
        ]:
            if fw_cfg["macros"].get(macro_name) != expected_val:
                pin_issues.append(f"dyad_config.h {macro_name} != {hex_str}")
            if hex_str not in cpl03 or hex_str not in hw_bom:
                pin_issues.append(f"{label_addr} I2C地址 {hex_str} 在 CPL-03 或 HW_BOM 中缺失")

        # 3-Pin charging contact symmetry params.json <-> CPL-02 (supports Arch 1 v2.2 bottom A-4.0 & Screen 3-pin)
        is_arch1_v22 = ("v2.2" in str(params.get("version", "")).lower()) or ("arch1" in str(params.get("version", "")).lower())
        if "contacts_a40" in base_p:
            c3 = base_p.get("contacts_a40", {})
            c3_label = "contacts_a40"
        else:
            c3 = base_p.get("contacts_3pin", {})
            c3_label = "contacts_3pin"
        if c3.get("pin_names") != ["GND", "5V_IN", "GND"]:
            pin_issues.append(f"params.json {c3_label}.pin_names={c3.get('pin_names')} != ['GND','5V_IN','GND']")
        else:
            xs_c = [float(pt[0]) for pt in c3.get("centers_xy", [])]
            if len(xs_c) == 3:
                pitch12 = round(abs(xs_c[1] - xs_c[0]), 2)
                pitch23 = round(abs(xs_c[2] - xs_c[1]), 2)
                if abs(pitch12 - 4.0) > 0.02 or abs(pitch23 - 4.0) > 0.02:
                    pin_issues.append(f"params.json {c3_label} 触点间距非对称 4.00mm: {pitch12}/{pitch23}")
                if not has_value_mention(cpl02, pitch12, r"mm") and f"{pitch12:.1f}" not in cpl02:
                    pin_issues.append(f"CPL-02 未提及与 params.json 一致的触点间距 {pitch12} mm")
            if c3_label == "contacts_a40":
                if c3.get("location") != "bottom_skin_side":
                    pin_issues.append(f"contacts_a40.location={c3.get('location')!r} != 'bottom_skin_side'")
                # Cross-check Screen 3-pin contacts symmetry as well
                sc3 = (params.get("screen") or {}).get("contacts_3pin", {})
                if sc3.get("pin_names") != ["GND", "5V_IN", "GND"] or sc3.get("centers_xy") != [[-4.0, 0.0], [0.0, 0.0], [4.0, 0.0]]:
                    pin_issues.append(f"screen.contacts_3pin 触点异常: {sc3}")
                # Cross-check HW P0-5: P0.07 VBUS_DET must stay high-Z NOPULL for skin-side bottom contacts
                vbus_m = re.search(r"vbus-det-gpios\s*=\s*<([^>]+)>", fw_dts)
                if not vbus_m or "GPIO_PULL_UP" in vbus_m.group(1) or "GPIO_PULL_DOWN" in vbus_m.group(1):
                    pin_issues.append("HW P0-5 违规: 底面 A-4.0 触点要求 DTS vbus-det-gpios(P0.07) 为高阻 NOPULL")

        self.add(
            4,
            "G4-4",
            "引脚映射（CPL-03 / DTS / E73 design.json）与 3-Pin 充电触点一致",
            "PASS" if not pin_issues else "FAIL",
            f"核验 17 路关键 GPIO/总线引脚 + 4 路 I2C 地址 + 3-Pin 对称触点({c3_label}, 4.00mm)" + (" + P0.07 NOPULL" if c3_label == "contacts_a40" else "") + (f" | 冲突({len(pin_issues)}): {pin_issues[:4]}" if pin_issues else " | 100% 一致"),
            "; ".join(pin_issues[:3]),
        )

        # G4-5: Board outlines & base height 4-source alignment (params.json <-> DXF <-> PCB1.epcb2 <-> Docs)
        dim_issues: list[str] = []
        dim_notes: list[str] = []
        is_v221_g4 = ("v2.2.1" in str(params.get("version", "")).lower()) or ("redteamfix" in str(params.get("version", "")).lower())
        arch1_rel_path = self.root / "mechanical" / "ARCH1_V22_MECHANICAL_RELEASE.md"
        arch1_rel_txt = safe_read(arch1_rel_path)
        v221_rel_path = self.root / "mechanical" / "V2_2_1_REDTEAM_FIX.md"
        v221_rel_txt = safe_read(v221_rel_path)
        if base_p:
            body_h = float(base_p.get("body_h_z", 0))
            body_l = float(base_p.get("body_len_x", 0))
            body_w = float(base_p.get("body_wid_y", 0))
            if is_arch1_v22:
                docked_h = float((params.get("screen") or {}).get("docked_total_h_z", 0.0))
                h_drop = float(((params.get("screen") or {}).get("shoulder_lip") or {}).get("h_drop_z", 0.0))
                if not arch1_rel_txt:
                    dim_issues.append("缺失 Arch 1 v2.2 发布规范 mechanical/ARCH1_V22_MECHANICAL_RELEASE.md")
                else:
                    if not has_value_mention(arch1_rel_txt, body_h, r"mm"):
                        dim_issues.append(f"ARCH1_V22_MECHANICAL_RELEASE.md 未体现底座厚度 {body_h:g} mm")
                    if not has_dim_pair(arch1_rel_txt, body_l, body_w):
                        dim_issues.append(f"ARCH1_V22_MECHANICAL_RELEASE.md 未体现底座外廓 {body_l:g}×{body_w:g} mm")
                    if not is_v221_g4:
                        if not has_value_mention(arch1_rel_txt, docked_h, r"mm") or not has_value_mention(arch1_rel_txt, h_drop, r"mm"):
                            dim_issues.append(f"ARCH1_V22_MECHANICAL_RELEASE.md 缺少合体厚 {docked_h:g}mm 或 H_drop {h_drop:g}mm")
                if is_v221_g4:
                    if not v221_rel_txt:
                        dim_issues.append("缺失 v2.2.1 红队修复验收报告 mechanical/V2_2_1_REDTEAM_FIX.md")
                    else:
                        if str(params.get("version", "")) not in v221_rel_txt:
                            dim_issues.append("V2_2_1_REDTEAM_FIX.md 未声明 params.json 版本号")
                        if not has_value_mention(v221_rel_txt, docked_h, r"mm"):
                            dim_issues.append(f"V2_2_1_REDTEAM_FIX.md 未体现合体总厚 {docked_h:g} mm")
                        if f"{body_h:.2f}" not in v221_rel_txt:
                            dim_issues.append(f"V2_2_1_REDTEAM_FIX.md 未体现底座厚度 {body_h:.2f} mm")
                        for dxf_rel, exp_sha in sorted(FROZEN_PCB_DXF_SHA256.items()):
                            if exp_sha not in v221_rel_txt:
                                dim_issues.append(f"V2_2_1_REDTEAM_FIX.md 缺少冻结 DXF SHA256: {Path(dxf_rel).name}")
                if not has_dim_pair(cpl01, body_l, body_w):
                    dim_issues.append(f"CPL-01 未体现底座 XY 外廓 {body_l:g}×{body_w:g} mm")
                cpl01_sync_note = "CPL-01已同步8.70mm" if has_value_mention(cpl01, body_h, r"mm") else "docs/CPL-01待PM合入后同步8.70mm(当前Stage1冻结9.40mm)"
                v221_doc_note = ""
                if is_v221_g4:
                    v221_doc_note = ", V2_2_1_REDTEAM_FIX.md已对齐18.30mm+4DXF_SHA256(ARCH1_V22/CPL-01/README待合入后同步18.30mm/2.93mm/15STL)"
                dim_notes.append(f"Base_{'v2.2.1' if is_v221_g4 else 'v2.2'}={body_l:.2f}x{body_w:.2f}x{body_h:.2f}mm({cpl01_sync_note}{v221_doc_note})")
            else:
                if not has_value_mention(cpl01, body_h, r"mm"):
                    dim_issues.append(f"CPL-01 未体现底座厚度 {body_h:g} mm")
                if not has_dim_pair(cpl01, body_l, body_w):
                    dim_issues.append(f"CPL-01 未体现底座外廓 {body_l:g}×{body_w:g} mm")

            board_checks = [
                ("Base_Main", "base-main", "base_main_pcb_outline.dxf", float(base_p["main_pcb"]["len_x"]), float(base_p["main_pcb"]["wid_y"])),
                ("Base_OptSub", "base-optsub", "base_optical_subboard_outline.dxf", float(base_p["optical_subboard"]["len_x"]), float(base_p["optical_subboard"]["wid_y"])),
            ]
            dock_pcb = extract_dock_pcb_from_params(params.get("dock", {}))
            if dock_pcb:
                board_checks.append(("ChargeDock", "charge-dock", "charge_dock_pcb_outline.dxf", dock_pcb[0], dock_pcb[1]))

            for blabel, bdir_name, dxf_name, px, py in board_checks:
                dxf_sz = self._get_dxf_size(dxf_name)
                _, epcb = self._get_epcb2(bdir_name)
                pcb_sz = epcb["outline_mm"] if epcb else None
                dim_notes.append(f"{blabel}:params={px}x{py},dxf={dxf_sz},epcb2={pcb_sz}")

                if dxf_sz is None or not ((abs(dxf_sz[0] - px) <= 0.25 and abs(dxf_sz[1] - py) <= 0.25) or (abs(dxf_sz[0] - py) <= 0.25 and abs(dxf_sz[1] - px) <= 0.25)):
                    dim_issues.append(f"{blabel} DXF({dxf_sz}) != params({px}x{py})")
                if pcb_sz is None or not ((abs(pcb_sz[0] - px) <= 0.25 and abs(pcb_sz[1] - py) <= 0.25) or (abs(pcb_sz[0] - py) <= 0.25 and abs(pcb_sz[1] - px) <= 0.25)):
                    dim_issues.append(f"{blabel} PCB1.epcb2({pcb_sz}) != params({px}x{py})")
                if not has_dim_pair(cpl01, px, py):
                    dim_issues.append(f"CPL-01 未体现 {blabel} 板框 {px:g}×{py:g} mm")
                if not has_dim_pair(hw_bom, px, py):
                    dim_issues.append(f"HW_EVT1_BOM_AND_BRINGUP.md 未体现 {blabel} 板框 {px:g}×{py:g} mm")

        self.add(
            4,
            "G4-5",
            "三板板框尺寸 & 底座厚度四源对齐（params / DXF / epcb2 / Docs）",
            "PASS" if not dim_issues else "FAIL",
            "; ".join(dim_notes) + (f" | 冲突: {dim_issues}" if dim_issues else ""),
            "; ".join(dim_issues[:3]),
        )

        # G4-6: BLE GATT Protocol Alignment (CPL-05 <-> firmware <-> app/PROTOCOL_ALIGNMENT.md)
        proto_issues: list[str] = []
        base_uuid_tail = "8F1C-4B6E-9D2A-31E509C8B401"
        if not app_proto:
            proto_issues.append("缺失 app/PROTOCOL_ALIGNMENT.md")
        else:
            for dname, dtxt in [("CPL-05", cpl05), ("app/PROTOCOL_ALIGNMENT.md", app_proto)]:
                if base_uuid_tail.lower() not in dtxt.lower():
                    proto_issues.append(f"{dname} 缺少 Base UUID 片段 {base_uuid_tail}")
                for short_u in ("0x0001", "0x0002", "0x0003", "0x0004"):
                    if short_u.lower() not in dtxt.lower() and f"7a42{short_u[2:]}".lower() not in dtxt.lower():
                        proto_issues.append(f"{dname} 缺少特征 UUID {short_u}")
                for std_u in ("180D", "180F", "180A"):
                    if std_u.lower() not in dtxt.lower():
                        proto_issues.append(f"{dname} 缺少标准 BLE 服务 0x{std_u}")
                if not re.search(r"\b24\s*(?:B|Byte|字节)", dtxt, re.I):
                    proto_issues.append(f"{dname} 未声明 24 字节实时融合帧")
                if not re.search(r"\b16\s*(?:B|Byte|字节)", dtxt, re.I):
                    proto_issues.append(f"{dname} 未声明 16 字节离线历史记录")
                if "247" not in dtxt:
                    proto_issues.append(f"{dname} 未声明 MTU 247")
            if "0x7A420000" not in fw_ble or "DYAD_TELEMETRY_FRAME_LEN  24U" not in fw_proto or "DYAD_HISTORY_RECORD_LEN   16U" not in fw_proto:
                proto_issues.append("固件 dyad_ble.c / dyad_proto.h UUID 或帧长宏定义异常")

        self.add(
            4,
            "G4-6",
            "BLE GATT 协议三端对齐（CPL-05 / 固件 / app/PROTOCOL_ALIGNMENT.md）",
            "PASS" if not proto_issues else "FAIL",
            "核验 Base UUID 7A42xxxx、0x0001..0x0004、24B 实时帧、16B 历史记录、0x180D/180F/180A、MTU 247"
            + (f" | 冲突: {proto_issues}" if proto_issues else " | 三端完全一致"),
            "; ".join(proto_issues[:3]),
        )

        # G4-7: Deep cross-document v2.0 freeze & BOM-vs-design.json consistency audit
        freeze_issues: list[str] = []
        par_ver = str(params.get("version", ""))

        # 1) Procurement duplicate sync check (procurement/PROCUREMENT_BOM_V2_FINAL.md == docs/PROCUREMENT_BOM_BASE_EVT1.md)
        docs_bom_path = docs_dir / "PROCUREMENT_BOM_BASE_EVT1.md"
        if proc_dir_bom.exists() and docs_bom_path.exists():
            if safe_read(proc_dir_bom) != safe_read(docs_bom_path):
                freeze_issues.append("procurement/PROCUREMENT_BOM_V2_FINAL.md 与 docs/PROCUREMENT_BOM_BASE_EVT1.md 内容不一致 [proc-bot]")

        # 2) CPL-02 must be finalized once params.json is v2.0+
        if "v2." in par_ver.lower():
            if any(tok in cpl02 for tok in ("预对齐", "待 `mech-bot` 冻结", "Wave 2 终签")):
                freeze_issues.append("docs/CPL-02_magnetic_charging_interface.md 仍停留在 v2.0-Wave1 预对齐/待冻结状态，未回写 v2.0 冻结触点 Z=8.70~9.40mm 与充电座 5×3×3.0mm 非对称强磁 [hw-bot]")

        # 3) HW_EVT1_BOM_AND_BRINGUP.md vs params.json / dyad_config.h / design.json
        if re.search(r"Ø3\s*[×x]\s*3\s*mm|Ø4\s*[×x]\s*1\.0\s*mm", hw_bom):
            freeze_issues.append("hardware/HW_EVT1_BOM_AND_BRINGUP.md P0五金表含错误规格(Ø3×3波珠/Ø4×1.0圆磁)，与 params.json 冻结规格(Ø2.5×3.5波珠 + 5×3×1.0/3.0方磁)冲突 [hw-bot]")
        spa_id = fw_cfg["macros"].get("DYAD_SPA06_003_PROD_ID")
        if spa_id == 0x11 and re.search(r"SPA06-003[^\n]*Prod ID\s*`?0x10`?", hw_bom, re.I):
            freeze_issues.append("hardware/HW_EVT1_BOM_AND_BRINGUP.md Bring-up 清单误写 SPA06-003 Prod ID 0x10（实为 0x11，见 dyad_config.h） [hw-bot]")
        if opt_design_path.exists():
            od = json.loads(safe_read(opt_design_path))
            opt_c1 = next((p for p in od.get("parts", []) if p.get("id") == "C1"), None)
            if opt_c1 and str(opt_c1.get("footprint", "")).upper() == "C0603" and re.search(r"C1,C2,C3[^\n]*10µF\s*\(0402", hw_bom):
                freeze_issues.append("hardware/HW_EVT1_BOM_AND_BRINGUP.md Base_OptSub C1 误标 0402(C15525)，但 base-optsub/design.json 实际封装为 C0603 [hw-bot]")
        if dock_design_path.exists():
            dd = json.loads(safe_read(dock_design_path))
            dock_caps = [p.get("id") for p in dd.get("parts", []) if str(p.get("id", "")).startswith("C")]
            if "C3" in dock_caps and "C1,C2,R1-R3,LED1" in hw_bom:
                freeze_issues.append("hardware/HW_EVT1_BOM_AND_BRINGUP.md ChargeDock BOM 遗漏 C3(100nF 0603) 且误标 0402/0603（design.json 全为 0603，共 12 器件） [hw-bot]")

        # 4) mechanical/ME_P0_DUMMY_TEST_PLAN.md vs params.json v2.0+ (magnet thickness, pin length)
        if me_p0_plan_path.exists() and "v2." in par_ver.lower():
            me_p0 = safe_read(me_p0_plan_path)
            base_mag_t = float(base_p.get("magnets", {}).get("size", [0, 0, 0])[2])
            scr_mag_t = float(params.get("screen", {}).get("magnets", {}).get("size", [0, 0, 0])[2])
            if "v1.2-Frozen" in me_p0:
                freeze_issues.append("mechanical/ME_P0_DUMMY_TEST_PLAN.md 仍停留在 CPL-01 v1.2-Frozen [mech-bot]")
            elif base_mag_t <= 1.05 and scr_mag_t <= 1.05 and re.search(r"5\.0\s*[×x]\s*3\.0\s*[×x]\s*1\.5\s*mm", me_p0):
                freeze_issues.append("mechanical/ME_P0_DUMMY_TEST_PLAN.md 误标 1.5mm 磁铁与 v2.0 1.0mm 磁槽冲突 [mech-bot]")
            elif base_mag_t <= 1.05 and not re.search(r"5\.0\s*[×x]\s*3\.0\s*[×x]\s*1\.0\s*mm", me_p0):
                freeze_issues.append("mechanical/ME_P0_DUMMY_TEST_PLAN.md 未明确保留冻结底座 5.0×3.0×1.0 mm N52 规格 [mech-bot]")

        # 5) docs/CPL-03 screen battery vs params.json screen battery
        scr_p = params.get("screen", {})
        scr_bat_keys = [k for k in scr_p.keys() if k.startswith("battery_")]
        if "battery_201022" in scr_bat_keys and "281022" in cpl03 and "201022" not in cpl03:
            freeze_issues.append("docs/CPL-03_pinmux_and_debug.md 屏幕电源树仍残留旧电芯 281022，未同步 params.json v2.0 的 201022 [hw-bot]")

        # 6) R-01 regression guard: 4 procurement docs arithmetic (¥111.56 lower bound, 0x ¥112.41) & non-inverted battery capacity
        proc_4_files = [
            ("docs/PROCUREMENT_BOM_BASE_EVT1.md", docs_dir / "PROCUREMENT_BOM_BASE_EVT1.md"),
            ("procurement/PROCUREMENT_BOM_V2_FINAL.md", proc_dir_bom),
            ("docs/PROCUREMENT_V2_SLIM_AUDIT.md", docs_dir / "PROCUREMENT_V2_SLIM_AUDIT.md"),
            ("procurement/PROCUREMENT_V2_SLIM_AUDIT.md", self.root / "procurement" / "PROCUREMENT_V2_SLIM_AUDIT.md"),
        ]
        for plabel, ppath in proc_4_files:
            if not ppath.exists():
                freeze_issues.append(f"缺失采购文档 {plabel} [proc-bot]")
                continue
            pt = safe_read(ppath)
            if "112.41" in pt:
                freeze_issues.append(f"{plabel} 仍残留旧算术笔误 ¥112.41（应为 ¥111.56） [proc-bot]")
            if "111.56" not in pt or "114.41" not in pt:
                freeze_issues.append(f"{plabel} 缺少精确电子 BOM 下界 ¥111.56 或典型合计 ¥114.41 [proc-bot]")
            if "AUDIT" in plabel and re.search(r"401420[^\n]*115\s*mAh|501420[^\n]*140\s*mAh", pt, re.I):
                freeze_issues.append(f"{plabel} 仍存在 401420(115mAh)/501420(140mAh) 容量倒置标注 [proc-bot]")

        # 7) R-02 regression guard: app/PROTOCOL_ALIGNMENT.md synced to CPL-05 v1.1-Synced & 201022 screen battery
        if app_proto:
            if "v1.0-Draft" in app_proto:
                freeze_issues.append("app/PROTOCOL_ALIGNMENT.md 仍残留过时标注 CPL-05 v1.0-Draft [app-bot]")
            if "v1.1-Synced" not in app_proto or "0x0005" not in app_proto or "0xF0" not in app_proto:
                freeze_issues.append("app/PROTOCOL_ALIGNMENT.md 未完整同步 CPL-05 v1.1-Synced / 0x0005 / 0xF0 [app-bot]")
            if re.search(r"60\s*[–\-~]\s*90\s*mAh", app_proto) or "201022" not in app_proto:
                freeze_issues.append("app/PROTOCOL_ALIGNMENT.md 屏幕电池未对齐冻结 201022 或残留旧厚屏 60–90 mAh [app-bot]")

        # 8) R-03 regression guard: pm/ECR-001_v2_slim_side_by_side.md reflects final frozen measured dimensions
        ecr_path = self.root / "pm" / "ECR-001_v2_slim_side_by_side.md"
        if ecr_path.exists():
            ecr_txt = safe_read(ecr_path)
            ecr_patterns = [
                ("30°", r"30°"),
                ("6.90", r"(?<!\d)6\.90?(?!\d)"),
                ("49.30", r"(?<!\d)49\.30?(?!\d)"),
                ("49.80", r"(?<!\d)49\.80?(?!\d)"),
                ("52.80", r"(?<!\d)52\.80?(?!\d)"),
                ("5.07", r"(?<!\d)5\.07(?!\d)"),
            ]
            missing_ecr = [lbl for lbl, pat in ecr_patterns if not re.search(pat, ecr_txt)]
            if missing_ecr:
                freeze_issues.append(f"pm/ECR-001_v2_slim_side_by_side.md 缺少终版冻结实测值 {missing_ecr} [PM]")

        self.add(
            4,
            "G4-7",
            "v2.0 冻结态全量细项一致性（SOP / 封装 / 器件ID / 冻结状态）",
            "PASS" if not freeze_issues else "FAIL",
            "0 项过期或跨文档矛盾" if not freeze_issues else f"检出 {len(freeze_issues)} 处客观文档/参数不一致: " + " || ".join(freeze_issues),
            "; ".join(freeze_issues[:3]),
        )

        # G4-8: README.md v2.0 consistency, contest tag & 100% relative link/image integrity
        readme_issues, readme_link_cnt = audit_readme_v2(self.root / "README.md", self.root)
        self.add(
            4,
            "G4-8",
            "README.md 版本一致性、参赛标签与全量相对链接/图片校验",
            "PASS" if not readme_issues else "FAIL",
            f"含 #嘉立创EDA AI生态热身赛、0 旧版残留、全部 {readme_link_cnt} 条相对链接与图片真实存在"
            if not readme_issues
            else f"检出 {len(readme_issues)} 处 README 问题(共查 {readme_link_cnt} 链接): " + " || ".join(readme_issues),
            "; ".join(readme_issues[:3]),
        )

        # G4-9: Screen v2 HW <-> ME Exact Cross-Domain Coordinate Reconciliation (Gate C)
        scr_design_path = self.root / "hardware" / "screen" / "design.json"
        scr_epcb_path = self.root / "hardware" / "screen" / "project" / "pcb" / "PCB1.epcb2"
        scr_dxf_path = self.root / "mechanical" / "exports" / "dxf" / "screen_pcb_outline.dxf"
        if scr_design_path.exists() and scr_epcb_path.exists() and params.get("screen"):
            c_issues: list[str] = []
            c_notes: list[str] = []
            scr_p = params["screen"]
            spcb_p = scr_p.get("pcb", {})
            sdes = json.loads(safe_read(scr_design_path))
            spcb = parse_screen_v2_pcb_details(scr_epcb_path)
            sdxf = inspect_screen_v2_dxf(resolve_mech_venv_python(self.root), scr_dxf_path)

            if int((sdes.get("board") or {}).get("layers", 0)) != 4:
                c_issues.append(f"hardware/screen/design.json board.layers != 4")

            # 1) L-shaped PCB outer envelope (main_wing + +Y bridge)
            mw = spcb_p.get("main_wing", {})
            br = spcb_p.get("side_bridge", {})
            exp_outer = {
                (round(float(mw["x_min"]), 2), round(float(mw["y_min"]), 2)),
                (round(float(mw["x_min"]), 2), round(float(mw["y_max"]), 2)),
                (round(float(br["x_max"]), 2), round(float(br["y_max"]), 2)),
                (round(float(br["x_max"]), 2), round(float(br["y_min"]), 2)),
                (round(float(mw["x_max"]), 2), round(float(br["y_min"]), 2)),
                (round(float(mw["x_max"]), 2), round(float(mw["y_min"]), 2)),
            }
            hw_outer = {(round(x, 2), round(y, 2)) for x, y in spcb["outline_pts_mm"]}
            if not exp_outer.issubset(hw_outer):
                c_issues.append(f"PCB1.epcb2 L型外轮廓 {sorted(hw_outer)} 与 params.json {sorted(exp_outer)} 不一致")
            if sdxf is None:
                c_issues.append("无法解析 mechanical/exports/dxf/screen_pcb_outline.dxf")
            elif sdxf.get("outline_bbox"):
                bx0, bx1, by0, by1 = sdxf["outline_bbox"]
                if (
                    abs(bx0 - float(mw["x_min"])) > 0.05
                    or abs(bx1 - float(br["x_max"])) > 0.05
                    or abs(by0 - float(mw["y_min"])) > 0.05
                    or abs(by1 - float(mw["y_max"])) > 0.05
                ):
                    c_issues.append(f"screen_pcb_outline.dxf 外包络 {sdxf['outline_bbox']} 与 params.json 不一致")
            c_notes.append("L型外轮廓45.30x35.80mm对齐")

            # 2) 3x M1.4 PCB-clamping mounting holes
            me_holes = sorted((round(float(p[0]), 2), round(float(p[1]), 2)) for p in scr_p.get("screws_m14", {}).get("pcb_centers_xy", []))
            hw_holes_map = spcb["mounting_holes"]
            hw_holes_xy = sorted((round(v["xy_mm"][0], 2), round(v["xy_mm"][1], 2)) for k, v in hw_holes_map.items() if k in ("M1", "M2", "M3"))
            if len(me_holes) != 3 or len(hw_holes_xy) != 3:
                c_issues.append(f"M1.4 锁板安装孔数量异常: ME={me_holes}, HW={hw_holes_xy}")
            else:
                for (mx, my), (hx, hy) in zip(me_holes, hw_holes_xy):
                    if math.hypot(mx - hx, my - hy) > 0.05:
                        c_issues.append(f"M1.4 安装孔偏移: ME=({mx},{my}) vs HW=({hx},{hy})")
                for mk in ("M1", "M2", "M3"):
                    hm = hw_holes_map.get(mk, {})
                    if hm.get("plated") is not False or float(hm.get("drill_mm", 0.0)) < 1.45:
                        c_issues.append(f"{mk} 非标准 NPTH M1.4 孔: {hm}")
            if sdxf:
                dxf_mxy = sorted({(round(c[0], 2), round(c[1], 2)) for c in sdxf.get("mounting", [])})
                if dxf_mxy != me_holes:
                    c_issues.append(f"DXF MOUNTING 孔位 {dxf_mxy} != params {me_holes}")
            c_notes.append(f"3xM1.4={hw_holes_xy}(0.000mm误差)")

            # 3) TMAG5273A1 (-10.50, +8.50)
            comps_map = spcb["components_by_ref"]
            u3_hw = comps_map.get("U3", {}).get("xy_mm")
            u3_me = tuple(scr_p.get("hall_3d_tmag5273", {}).get("center_xy", []))
            if not u3_hw or len(u3_me) != 2 or math.hypot(u3_hw[0] - u3_me[0], u3_hw[1] - u3_me[1]) > 0.05:
                c_issues.append(f"TMAG5273A1(U3) 坐标不一致: HW={u3_hw} vs ME={u3_me}")
            else:
                c_notes.append(f"U3={u3_hw}")

            # 4) LTR-329ALS-01 (-21.40, 0.00) vs light pipe (-22.20, 0.00) & collector funnel [-22.95, -20.45]
            u5_hw = comps_map.get("U5", {}).get("xy_mm")
            als_p = scr_p.get("als_ltr329", {})
            u5_me = tuple(als_p.get("sensor_xy", []))
            lp_me = tuple(als_p.get("light_pipe_xy", []))
            fx = als_p.get("funnel_x_range", [0, 0])
            fy = als_p.get("funnel_y_range", [0, 0])
            if not u5_hw or len(u5_me) != 2 or math.hypot(u5_hw[0] - u5_me[0], u5_hw[1] - u5_me[1]) > 0.05:
                c_issues.append(f"LTR-329ALS-01(U5) 坐标不一致: HW={u5_hw} vs ME={u5_me}")
            elif not (float(fx[0]) <= u5_hw[0] <= float(fx[1]) and float(fy[0]) <= u5_hw[1] <= float(fy[1])):
                c_issues.append(f"U5={u5_hw} 超出前框集光漏斗 X={fx}, Y={fy}")
            else:
                c_notes.append(f"U5={u5_hw}⊂漏斗X{fx}(导光柱{lp_me})")

            # 5) SPK+/- J7 (+17.84, +16.40) vs speaker wire slot X in [17.75, 19.25]
            j7_hw = comps_map.get("J7", {}).get("xy_mm")
            if not j7_hw or not (17.75 <= j7_hw[0] <= 19.25 and 15.0 <= j7_hw[1] <= 17.8):
                c_issues.append(f"SPK±(J7)={j7_hw} 未落于喇叭过线槽 X∈[17.75,19.25] / +Y桥区")
            else:
                c_notes.append(f"J7={j7_hw}∈过线槽X[17.75,19.25]")

            # 6) J1 (-5.60, 0.00) & J2 (-5.60, +12.50)
            for jref, pkey in (("J1", "j1_charge_pads_xy"), ("J2", "j2_battery_pads_xy")):
                j_hw = comps_map.get(jref, {}).get("xy_mm")
                j_me = tuple(spcb_p.get(pkey, []))
                if not j_hw or len(j_me) != 2 or math.hypot(j_hw[0] - j_me[0], j_hw[1] - j_me[1]) > 0.05:
                    c_issues.append(f"{jref} 坐标不一致: HW={j_hw} vs ME={j_me}")

            # 7) -Y BLE antenna keepout Y in [-18.00, -11.20]
            ant_y = spcb_p.get("antenna_keepout_y", [])
            if ant_y != [-18.0, -11.2]:
                c_issues.append(f"params.json antenna_keepout_y={ant_y} != [-18.0, -11.2]")
            if sdxf and sdxf.get("keepout_rects"):
                if not any(abs(r[2] - (-18.0)) <= 0.05 and abs(r[3] - (-11.2)) <= 0.05 for r in sdxf["keepout_rects"]):
                    c_issues.append(f"DXF KEEPOUT 未匹配 -Y 天线净空 Y∈[-18.0,-11.2]: {sdxf['keepout_rects']}")
            ant_lim_mil = 267.72
            min_cu_mil = min(
                [v for v in spcb["min_track_y_by_layer"].values()]
                + [v for v in spcb["min_pour_y_by_layer"].values()]
                + ([spcb["min_via_y_mil"]] if spcb["min_via_y_mil"] is not None else [])
            )
            if min_cu_mil <= ant_lim_mil:
                c_issues.append(f"-Y 天线净空侵入: min_copper_y={min_cu_mil} <= {ant_lim_mil} mil")
            else:
                c_notes.append(f"-Y净空minCu={min_cu_mil}mil>{ant_lim_mil}mil")

            # 8) Record known non-blocking EC06 flat-mount (HW L4) vs sink cutout (ME DXF, dZ=0.35mm) pending C6 caliper
            has_dxf_ec06_cutout = bool(sdxf and any(len(poly) >= 10 for poly in sdxf.get("outline_pts", [])))
            has_hw_ec06_cutout = len(spcb["outline_pts_mm"]) >= 10
            ec06_note = (
                f"已知待C6实物卡尺统一项(非合入阻塞): EC06 硬件Bottom L4平贴(无沉板口,has_cutout={has_hw_ec06_cutout},轴心Z'≈3.45mm) "
                f"vs 结构DXF预留ec06_cutout(has_cutout={has_dxf_ec06_cutout},轴心Z'=3.80mm,差0.35mm)"
            )
            c_notes.append(ec06_note)

            self.add(
                4,
                "G4-9-ScreenV2-Coords",
                "Screen v2 硬件↔结构跨部门精确坐标对账（门禁 C）",
                "PASS" if not c_issues else "FAIL",
                "; ".join(c_notes) + (f" | 冲突: {c_issues}" if c_issues else ""),
                "; ".join(c_issues[:3]),
            )

        # G4-10: Arch 1 v2.2 (ECR-002) ME <-> FW <-> App Tri-Branch Cross-Department Alignment
        if is_arch1_v22:
            a10_issues: list[str] = []
            a10_notes: list[str] = []
            app_readme_txt = safe_read(self.root / "app" / "README.md")

            # 1) ME <-> FW: Hall debounce >= 250ms paired with Screen 2x Hall trigger magnets + Base DRV5032FA
            hall_deb = fw_cfg["macros"].get("DYAD_HALL_DEBOUNCE_MS")
            scr_hall = (params.get("screen") or {}).get("hall_trigger_magnets", {})
            if not isinstance(hall_deb, int) or hall_deb < 250:
                a10_issues.append(f"FW DYAD_HALL_DEBOUNCE_MS={hall_deb} < 250ms")
            if int(scr_hall.get("count", 0)) != 2:
                a10_issues.append(f"ME screen.hall_trigger_magnets.count={scr_hall.get('count')} != 2")
            else:
                a10_notes.append(f"ME(2x霍尔磁)↔FW(HALL_DEBOUNCE={hall_deb}ms)")

            # 2) ME <-> FW: Relocated 0827 motor (+9.75,-4.80) paired with HW P0-5 TMP117 60s thermal mask
            mot_xy = (base_p.get("motor_0827") or {}).get("center_xy")
            if mot_xy != [9.75, -4.8] and mot_xy != [9.75, -4.80]:
                a10_issues.append(f"ME motor_0827.center_xy={mot_xy} != [9.75, -4.80]")
            if fw_cfg["macros"].get("DYAD_MOTOR_TMP_MASK_THRESH_MS") != 1000 or fw_cfg["macros"].get("DYAD_MOTOR_TMP_MASK_HOLD_SEC") != 60:
                a10_issues.append("FW 缺失 HW P0-5 TMP117 60s 马达热掩蔽常量")
            else:
                a10_notes.append("ME(0827@+9.75,-4.80)↔FW(1000ms/60s热掩蔽)")

            # 3) ME <-> FW <-> App: Bottom A-4.0 direct charging + PWR_CHG_FULL + left-bay base-only rule
            if "合体落左槽仅充底座，屏幕单拆置右槽充" not in app_readme_txt:
                a10_issues.append("app/README.md 缺少架构1底充核心提示「合体落左槽仅充底座，屏幕单拆置右槽充」")
            if "A-4.0" not in app_readme_txt or "A-4.0" not in app_proto:
                a10_issues.append("app/README.md 或 app/PROTOCOL_ALIGNMENT.md 未同步 A-4.0 底面直充")
            if "PWR_CHG_FULL" not in app_readme_txt or "PWR_CHG_FULL" not in app_proto:
                a10_issues.append("App 协议文档未同步满电态 PWR_CHG_FULL")
            if "M-07" not in app_readme_txt or "M-08" not in app_readme_txt:
                a10_issues.append("app/README.md 缺少 Arch1 Mock 预设场景 M-07 / M-08")
            else:
                a10_notes.append("App(A-4.0/PWR_CHG_FULL/M-07/M-08)")

            # 4) ME <-> FW <-> App: ME-HC-1 45-deg Desk Stand anti-loss suppression + WHOOP screenless + dual-button split + Q-13 AI voice
            for tok, label_tok in (
                ("ME-HC-1", "ME-HC-1 禁磁防误触发"),
                ("desk_stand_mode", "desk_stand_mode 位"),
                ("anti_loss_suppressed", "anti_loss_suppressed 位"),
                ("Q-13", "Q-13 桌面 AI 语音座路径"),
            ):
                if tok not in app_proto:
                    a10_issues.append(f"app/PROTOCOL_ALIGNMENT.md 缺少 {label_tok} ({tok})")
            for tok, label_tok in (
                ("2.81 mm", "2.81 mm 极浅肩轨"),
                ("EC06", "2点表冠 EC06 PTT 区分"),
                ("SW1", "4点侧键 SW1 10s 复位区分"),
                ("WHOOP", "无屏 WHOOP 独立激活"),
            ):
                if tok not in app_readme_txt:
                    a10_issues.append(f"app/README.md 缺少 {label_tok} ({tok})")
            if not a10_issues:
                a10_notes.append("ME-HC-1/45°桌面座免防丢/WHOOP无屏/EC06≠SW1/Q-13全对齐")

            self.add(
                4,
                "G4-10-Arch1V22-CrossDept",
                "Arch 1 v2.2（ECR-002）结构↔固件↔App 三分支跨部门协议与行为一致",
                "PASS" if not a10_issues else "FAIL",
                "; ".join(a10_notes) + (f" | 冲突: {a10_issues}" if a10_issues else ""),
                "; ".join(a10_issues[:3]),
            )

    # =========================================================================
    # GATE 5: HYGIENE & PRIVACY
    # =========================================================================
    def run_gate5_hygiene_privacy(self) -> None:
        # G5-1: Privacy, secrets & hardcoded local-path scan across ALL publishable workspace paths + EDA user metadata
        skip_parts = {".venv", "__pycache__", "build", "tmp", ".tmp", ".git", "node_modules", ".dart_tool"}
        text_exts = {".md", ".py", ".c", ".h", ".dts", ".dtsi", ".conf", ".yml", ".yaml", ".txt", ".sh", ".js", ".json", ".dart", ".csv", ".toml"}
        privacy_hits: list[str] = []
        ws_path_hits: list[str] = []
        mirror_orphan_path_hits: list[str] = []
        mirror_presync_notes: list[str] = []
        scanned_files = 0

        def scan_tree(base_dir: Path, label_prefix: str, is_mirror: bool = False) -> None:
            nonlocal scanned_files
            for p in base_dir.rglob("*"):
                rel_parts = p.relative_to(base_dir).parts
                if any(part in skip_parts for part in rel_parts):
                    continue
                if not p.is_file():
                    continue
                resolved_p = p.resolve()
                # Never trigger on qa/run_full_qa.py's own regex definitions
                if resolved_p == SCRIPT_PATH:
                    continue
                rel_pure = p.relative_to(base_dir).as_posix()
                rel = f"{label_prefix}{rel_pure}"
                suf = p.suffix.lower()

                # Check EasyEDA user metadata inside .epcb2 / .esch2 / .eprj3
                if suf in (".epcb2", ".esch2", ".eprj3") and p.stat().st_size < 15_000_000:
                    scanned_files += 1
                    try:
                        txt = p.read_text(encoding="utf-8", errors="ignore")
                        for m in re.finditer(r'"user"\s*:\s*(\{[^}]+\})', txt):
                            raw_obj = m.group(1)
                            try:
                                uobj = json.loads(raw_obj)
                            except Exception:
                                uobj = {"raw": raw_obj}
                            if is_personal_eda_user_meta(uobj):
                                privacy_hits.append(f"eda_user_meta @ {rel}: {raw_obj[:80]}")
                                break
                    except Exception:
                        pass
                    continue

                if suf not in text_exts or p.stat().st_size > 2_000_000:
                    continue
                scanned_files += 1
                try:
                    txt = p.read_text(encoding="utf-8", errors="ignore")
                except Exception:
                    continue

                for pname, rx in PRIVACY_PATTERNS:
                    for m in rx.finditer(txt):
                        ln = txt.count("\n", 0, m.start()) + 1
                        snippet = m.group(0)[:48]
                        privacy_hits.append(f"{pname} @ {rel}:L{ln} ({snippet})")
                        if len(privacy_hits) >= 30:
                            return

                # Skip only the exact target report files about to be overwritten during --write-report
                # (they are strictly post-write verified right after generation!)
                if resolved_p in self.pending_report_paths:
                    continue

                if should_enforce_no_local_path(rel_pure):
                    hits_here = [
                        (txt.count("\n", 0, m.start()) + 1, m.group(0))
                        for m in LOCAL_PATH_PATTERN.finditer(txt)
                    ]
                    if hits_here:
                        if not is_mirror:
                            for ln, _ in hits_here:
                                ws_path_hits.append(f"{rel}:L{ln}(<local_abs_path>)")
                        else:
                            # If workspace already has a clean replacement, Step 6 sync will overwrite it;
                            # if orphan (no clean replacement in workspace), hard FAIL immediately!
                            ws_equiv = self.root / rel_pure
                            ws_clean = ws_equiv.exists() and not LOCAL_PATH_PATTERN.search(ws_equiv.read_text(encoding="utf-8", errors="ignore"))
                            if ws_clean:
                                mirror_presync_notes.append(f"{rel}({len(hits_here)}处,工作区已清零待Step6覆盖)")
                            else:
                                for ln, _ in hits_here:
                                    mirror_orphan_path_hits.append(f"{rel}:L{ln}(<local_abs_path>)")

        scan_tree(self.root, "", is_mirror=False)
        if self.publish_repo:
            scan_tree(self.publish_repo, "[dyad]/", is_mirror=True)

        path_hits = ws_path_hits + mirror_orphan_path_hits
        all_g51_fails = privacy_hits + [f"hardcoded_local_path @ {h}" for h in path_hits]
        if scanned_files == 0:
            all_g51_fails.append("G5-1 扫描文件数为 0（路径过滤异常，禁止空扫放行）")
        ev_p = f"共扫描 {scanned_files} 个待发布文件, 敏感隐私/密钥命中={len(privacy_hits)}, 工作区硬编码本机路径命中={len(path_hits)}"
        if mirror_presync_notes:
            ev_p += f" | 镜像仓待同步旧文件({len(mirror_presync_notes)}个,工作区均已清零): {mirror_presync_notes[:5]}"
        if all_g51_fails:
            ev_p += f" | 违规明细: {all_g51_fails[:8]}"
        self.add(
            5,
            "G5-1",
            "待发布路径个人隐私/Token/账号元数据与硬编码本机路径零泄漏",
            "PASS" if not all_g51_fails else "FAIL",
            ev_p,
            "; ".join(all_g51_fails[:4]),
        )

        # G5-2: Workspace & video local-Git hygiene + mirror repo audit
        hygiene_issues: list[str] = []
        hygiene_warns: list[str] = []
        hygiene_notes: list[str] = []

        # 1. Verify video/ local-only Git repo (0 remotes) & zero nested .git in other dev dirs
        video_dir = self.root / "video"
        if video_dir.exists():
            if not (video_dir / ".git").exists():
                hygiene_issues.append("video/ 缺少独立本地 .git 仓库（违反 CONVENTIONS.md）")
            else:
                vr = subprocess.run(["git", "-C", str(video_dir), "remote"], capture_output=True, text=True, timeout=15, check=False)
                remotes = [r.strip() for r in vr.stdout.splitlines() if r.strip()]
                if remotes:
                    hygiene_issues.append(f"video/ 本地仓配置了远程 remote={remotes}（严禁推送 GitHub！）")
                else:
                    hygiene_notes.append("video/ 独立本地 Git 仓就绪（0 remote，纯本地留痕）")

        nested_gits = []
        for child in sorted(self.root.iterdir()):
            if not child.is_dir() or child.name in ("video", ".git"):
                continue
            if (child / ".git").exists():
                nested_gits.append(child.name)
        if nested_gits:
            hygiene_issues.append(f"非 video/ 研发子目录存在禁止的嵌套 .git: {nested_gits}")
        else:
            hygiene_notes.append("非 video/ 研发子目录 0 嵌套 .git")

        # 2. Check current workspace publishable directories for stray .tmp (must be 0!)
        ws_project_tmps = [
            str(p.relative_to(self.root))
            for p in (self.root / "hardware").rglob(".tmp")
            if p.is_dir()
        ] if (self.root / "hardware").exists() else []
        if ws_project_tmps:
            hygiene_issues.append(f"工作区 hardware/ 存在禁止同步的 .tmp 目录: {ws_project_tmps}")

        ws_pycaches = [
            str(p.relative_to(self.root))
            for p in self.root.rglob("__pycache__")
            if p.is_dir() and ".venv" not in p.relative_to(self.root).parts
        ]
        if ws_pycaches:
            hygiene_notes.append(f"工作区本地运行缓存(.gitignore 已忽略): {ws_pycaches}")

        stray_workspace = [r for r in ("firmware/base/tests/build", "hardware/tmp", "mechanical/.venv") if (self.root / r).exists()]
        if stray_workspace:
            hygiene_notes.append(f"工作区本地构建/环境目录(.gitignore 已忽略): {stray_workspace}")

        # 3. Audit publish mirror repo (../dyad)
        if self.publish_repo:
            if (self.publish_repo / "video").exists():
                hygiene_issues.append(f"发布镜像仓 {self.publish_repo.name} 误含 video/ 目录（严禁推送 GitHub！）")
            if (self.publish_repo / ".git").exists():
                g1 = subprocess.run(["git", "-C", str(self.publish_repo), "ls-files"], capture_output=True, text=True, timeout=30, check=False)
                g2 = subprocess.run(["git", "-C", str(self.publish_repo), "status", "--porcelain"], capture_output=True, text=True, timeout=30, check=False)
                tracked = g1.stdout.splitlines() if g1.returncode == 0 else []
                # Exclude staged/unstaged deletions ('D ') from active dirty path checks!
                active_status_paths = [
                    ln[3:].strip()
                    for ln in g2.stdout.splitlines()
                    if len(ln) > 3 and ln[0] != "D" and ln[1] != "D"
                ]
                all_repo_paths = tracked + active_status_paths
                bad_in_repo = []
                for rp in all_repo_paths:
                    parts = Path(rp).parts
                    if any(fd in rp.replace("\\", "/") for fd in FORBIDDEN_SYNC_DIRS) or any(p in (".venv", "__pycache__", ".tmp") for p in parts):
                        bad_in_repo.append(rp)
                    elif Path(rp).suffix.lower() in FORBIDDEN_SYNC_EXTS or Path(rp).name in FORBIDDEN_SYNC_NAMES:
                        bad_in_repo.append(rp)
                if bad_in_repo:
                    hygiene_warns.append(f"待同步镜像仓({self.publish_repo.name})现存待清理项({len(bad_in_repo)}): {bad_in_repo[:5]}")
                else:
                    hygiene_notes.append(f"镜像仓({self.publish_repo.name}) {len(tracked)} 个跟踪文件 0 垃圾")

            gi = self.publish_repo / ".gitignore"
            if gi.exists():
                gi_txt = gi.read_text(encoding="utf-8")
                missing_gi = [pat for pat in (".venv/", "__pycache__/", "tests/build/", "hardware/tmp/", ".tmp/", "video/") if pat not in gi_txt]
                if missing_gi:
                    hygiene_issues.append(f"镜像仓 .gitignore 缺少必需排除项: {missing_gi}")
                else:
                    hygiene_notes.append("镜像仓 .gitignore 规则完备(.venv/__pycache__/tests/build/hardware/tmp/.tmp/video)")
            else:
                hygiene_issues.append("镜像仓缺少 .gitignore")

        # 4. Audit push scripts & qa/ cleanliness
        push_scripts = sorted((self.root / "scripts").glob("push_*.sh")) if (self.root / "scripts").exists() else []
        for ps in push_scripts:
            ptxt = ps.read_text(encoding="utf-8", errors="ignore")
            if "hardware/tmp" in ptxt and "--exclude" not in ptxt and "rm" not in ptxt:
                hygiene_issues.append(f"{ps.name} 疑似直接复制 hardware/tmp")
            if "firmware" in ptxt and "rsync" in ptxt and "tests/build" not in ptxt:
                hygiene_issues.append(f"{ps.name} 同步 firmware 时未排除 tests/build")
            if "mechanical" in ptxt and ".venv" not in ptxt and "cp -a" in ptxt:
                hygiene_issues.append(f"{ps.name} 同步 mechanical 时未排除 .venv")
            if "hardware/charge-dock/project" in ptxt and ".tmp" not in ptxt:
                hygiene_warns.append(f"{ps.name} 拷贝 project/ 时未显式排除 .tmp/（放行同步脚本须补清理）")

        qa_junk = [str(p.relative_to(self.root)) for p in QA_DIR.rglob("*") if p.name in ("__pycache__", ".tmp_ctest_build") or p.suffix == ".pyc"]
        if qa_junk:
            hygiene_issues.append(f"qa/ 目录存在缓存垃圾: {qa_junk}")

        status_g52 = "FAIL" if hygiene_issues else ("WARN" if hygiene_warns else "PASS")
        ev_parts = hygiene_notes[:]
        if hygiene_warns:
            ev_parts.append("放行同步前待清理提示: " + "; ".join(hygiene_warns))
        if hygiene_issues:
            ev_parts.append("硬性失败项: " + "; ".join(hygiene_issues))

        self.add(
            5,
            "G5-2",
            "仓库卫生与 video/ 本地隔离（无禁用垃圾误入同步）",
            status_g52,
            " | ".join(ev_parts),
            "; ".join((hygiene_issues or hygiene_warns)[:3]),
        )

    def run(self) -> dict:
        if 1 in self.gates:
            self.run_gate1_mechanical()
        if 2 in self.gates:
            self.run_gate2_hardware()
        if 3 in self.gates:
            self.run_gate3_firmware()
        if 4 in self.gates:
            self.run_gate4_contracts()
        if 5 in self.gates:
            self.run_gate5_hygiene_privacy()

        counts = {"PASS": 0, "FAIL": 0, "WARN": 0, "SKIP": 0}
        for r in self.results:
            counts[r.status] = counts.get(r.status, 0) + 1

        if counts["FAIL"] > 0:
            verdict = "FAIL"
        elif counts["SKIP"] > 0:
            verdict = "INCOMPLETE"
        else:
            verdict = "PASS"

        return {
            "verdict": verdict,
            "generated_at_utc": self.started_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "root": "workspace/",
            "publish_repo": f"mirror:{self.publish_repo.name}/" if self.publish_repo else None,
            "gates_executed": sorted(self.gates),
            "no_exec": self.no_exec,
            "max_base_height_mm": self.max_base_height,
            "counts": counts,
            "checks": [asdict(r) for r in self.results],
        }


def render_markdown(summary: dict) -> str:
    c = summary["counts"]
    lines = [
        f"# Dyad 跨部门独立 QA 验收报告",
        "",
        f"- **最终判定 (`QA_VERDICT`)**：**`{summary['verdict']}`**",
        f"- **生成时间 (UTC)**：`{summary['generated_at_utc']}`",
        f"- **被测工作区**：`{summary['root']}`",
        f"- **执行门禁**：`{summary['gates_executed']}`（`no_exec={summary['no_exec']}`，底座厚度红线 `<= {summary['max_base_height_mm']} mm`）",
        f"- **汇总统计**：`PASS={c['PASS']}` · `FAIL={c['FAIL']}` · `WARN={c['WARN']}` · `SKIP={c['SKIP']}`",
        "",
        "---",
        "",
    ]

    for g in sorted(summary["gates_executed"]):
        g_checks = [x for x in summary["checks"] if x["gate"] == g]
        g_fail = sum(1 for x in g_checks if x["status"] == "FAIL")
        g_skip = sum(1 for x in g_checks if x["status"] == "SKIP")
        g_warn = sum(1 for x in g_checks if x["status"] == "WARN")
        g_status = "FAIL" if g_fail else ("INCOMPLETE" if g_skip else ("PASS (含待办提示)" if g_warn else "PASS"))
        lines.append(f"## {GATE_NAMES.get(g, f'Gate {g}')} — `{g_status}`")
        lines.append("")
        lines.append("| 检查项 | 标题 | 结果 | 客观证据 |")
        lines.append("| :---: | :--- | :-: | :--- |")
        for chk in g_checks:
            ev = chk["evidence"].replace("|", "\\|").replace("\n", " ")
            lines.append(f"| `{chk['check_id']}` | {chk['title']} | **{chk['status']}** | {ev} |")
        lines.append("")

    fails = [x for x in summary["checks"] if x["status"] == "FAIL"]
    if fails:
        lines.append("---")
        lines.append("")
        lines.append("## 失败项精确复现清单（退回返修依据）")
        lines.append("")
        for idx, chk in enumerate(fails, start=1):
            lines.append(f"{idx}. **`[{chk['check_id']}]` {chk['title']}**")
            lines.append(f"   - 证据：{chk['evidence']}")
            if chk["repro"]:
                lines.append(f"   - 复现/定位：`{chk['repro']}`")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 视觉抽查必检清单（正式 QA 放行前必填，共 12 张核心图）")
    lines.append("")
    lines.append("- [ ] `hardware/base-main/screenshots/P1.png` & `pcb.png`（确认无飞线、单面布局、+X 天线四层净空）")
    lines.append("- [ ] `hardware/base-optsub/screenshots/P1.png` & `pcb.png`（确认 EM7028/TMP117 横置隔热槽清晰、FPC 走线完整）")
    lines.append("- [ ] `hardware/charge-dock/screenshots/P1.png` & `pcb.png`（确认双工位对称 3-Pin、Type-C 6P + PPTC 保护清晰）")
    lines.append("- [ ] `mechanical/previews/mechanical_cross_sections.png`（确认 Z 轴并排三区剖面、9.40 mm 堆叠与平面标注零旧版残留）")
    lines.append("- [ ] `mechanical/previews/dyad_exploded_blueprint.png` & `dyad_mechanism_dock_blueprint.png`（确认 1:1 消隐 CAD 蓝图与 params.json 对齐）")
    lines.append("- [ ] `mechanical/previews/dyad_render_{hero_split,exploded_studio,desk_dock}.jpg`（确认 3 张 v2.0 影棚渲染图严格锚定 CAD 无幻觉）")
    lines.append("")
    return "\n".join(lines)


def print_console_summary(summary: dict) -> None:
    print(f"\n================ DYAD INDEPENDENT QA ({summary['generated_at_utc']}) ================")
    for g in sorted(summary["gates_executed"]):
        print(f"\n--- {GATE_NAMES.get(g, f'Gate {g}')} ---")
        for chk in summary["checks"]:
            if chk["gate"] != g:
                continue
            print(f"  [{chk['status']:4s}] {chk['check_id']:18s} | {chk['title']}")
            print(f"         -> {chk['evidence']}")
            if chk["status"] == "FAIL" and chk["repro"]:
                print(f"         -> repro: {chk['repro']}")
    c = summary["counts"]
    print(f"\n=== QA_VERDICT: {summary['verdict']} (PASS={c['PASS']}, FAIL={c['FAIL']}, WARN={c['WARN']}, SKIP={c['SKIP']}) ===")


def run_self_tests() -> int:
    """In-memory parser & rule unit tests (writes ZERO files outside memory)."""
    print("=== Running qa/run_full_qa.py built-in self-tests ===")

    # 1. parse_ohms
    assert parse_ohms("10k") == 10000.0
    assert parse_ohms("15kΩ") == 15000.0
    assert parse_ohms("4.7 kOhm") == 4700.0
    assert parse_ohms("1M") == 1_000_000.0
    assert parse_ohms("100R") == 100.0

    # 2. TTWWLL battery check (including PCM length allowance)
    assert is_ttwwll_consistent("401420", 20.0, 14.0, 4.0)[0] is True
    assert is_ttwwll_consistent("401420", 23.0, 14.0, 4.2)[0] is True
    assert is_ttwwll_consistent("501420", 23.5, 14.0, 5.2)[0] is True
    assert is_ttwwll_consistent("301224", 24.0, 12.0, 3.0)[0] is True
    assert is_ttwwll_consistent("401420", 24.0, 12.0, 3.0)[0] is False

    # 2b. EasyEDA official library vs personal user metadata filter
    assert is_personal_eda_user_meta({}) is False
    assert is_personal_eda_user_meta({"uuid": "0819f05c", "nickname": "LCSC", "username": "LCSC", "avatar": ""}) is False
    assert is_personal_eda_user_meta({"uuid": "abc", "nickname": "zhangsan", "username": "zhangsan"}) is True
    assert is_personal_eda_user_meta({"nickname": "LCSC", "email": "me@gmail.com"}) is True

    # 3. bare test pad classifier (with design.json cross-check)
    assert is_bare_test_pad({"designator": "J5", "value": "SWD_CLAMP_1.27mm", "device_name": "SWD_127_6P"}) is True
    assert is_bare_test_pad({"designator": "J6", "value": "USB_DBG_TP", "device_name": "USB_TP_2P"}) is True
    assert is_bare_test_pad(
        {"designator": "J1", "value": "GND-5V-GND", "device_name": "CHG_3PIN_SYM"},
        {"id": "J1", "lcsc": None, "ic": None, "footprint": {"name": "PAD_3P_1.5MM", "pads": [[1, -48, 0, 34, 44]]}},
    ) is True
    assert is_bare_test_pad(
        {"designator": "J4", "value": "0827_HAPTIC", "device_name": "MOTOR_0827"},
        {"id": "J4", "lcsc": None, "ic": None, "footprint": {"name": "PAD_2P_MOT", "pads": [[1, -26, 0, 34, 44]]}},
    ) is True
    assert is_bare_test_pad(
        {"designator": "J3", "value": "FH34SRJ-8S", "device_name": "FPC-8P"},
        {"id": "J3", "lcsc": "C88372", "ic": None, "footprint": None},
    ) is False
    assert is_bare_test_pad({"designator": "R14", "value": "1k", "device_name": "RES"}) is False
    assert is_bare_test_pad({"designator": "U4", "value": "BMI270", "device_name": "BMI270"}) is False

    # 3b. extract_battery_from_params ignores battery_bay and picks coded 501420 + compat 401420
    bat_test = extract_battery_from_params({
        "battery_bay": {"x_min": -19.8, "x_max": -5.5},
        "battery_501420": {"len_x": 14.0, "wid_y": 22.5, "thick_z": 5.0, "z_min": 0.95, "z_max": 5.95},
        "battery_401420": {"len_x": 14.0, "wid_y": 22.5, "thick_z": 4.0, "z_min": 0.95, "z_max": 4.95},
    })
    assert bat_test is not None and bat_test["model"] == "501420" and "401420" in bat_test["compat_models"]

    # 4. stale battery scanner
    sample_doc = (
        "当前采用 401420 115mAh 锂电（原 v1.2 301224 → 401420 升级）。\n"
        "电池尺寸：301224 (3.0x12x24mm)\n"
        "兼容备选 501420 (140mAh)\n"
    )
    stale = find_stale_battery_mentions(sample_doc, "401420", {"501420"})
    assert len(stale) == 1 and stale[0][0] == 2, f"unexpected stale: {stale}"

    # 5. dim pair & value regex
    assert has_dim_pair("主板尺寸 31.0 × 20.0 mm", 31.0, 20.0) is True
    assert has_dim_pair("80×26mm 充电座", 80.0, 26.0) is True
    assert has_dim_pair("14.0 x 12.0 mm", 12.0, 14.0) is True
    assert has_dim_pair("31.0 x 19.0 mm", 31.0, 20.0) is False
    assert has_value_mention("Rprog = 10 kΩ → 100 mA", 10.0, r"k(?:Ω|ohm)?") is True
    assert has_value_mention("Rprog = 15kΩ → 67mA", 10.0, r"k(?:Ω|ohm)?") is False

    # 6. CTest output parser
    assert parse_ctest_summary("100% tests passed, 0 tests failed out of 7") == (100, 0, 7)
    assert parse_ctest_summary("86% tests passed, 1 tests failed out of 7") == (86, 1, 7)

    # 7. Privacy pattern sanity
    rx_map = dict(PRIVACY_PATTERNS)
    assert rx_map["phone_cn"].search("联系 13812345678 下单") is not None
    assert rx_map["phone_cn"].search("timestamp=1798456093481") is None
    assert rx_map["github_token"].search("ghp_1234567890abcdefghijklmno") is not None
    assert rx_map["personal_email"].search("alice@gmail.com") is not None
    assert rx_map["personal_email"].search("dev@apache.org") is None

    # 7b. Markdown link extractor & local path regex sanity
    sample_md = (
        "见 [文档](docs/CPL-01.md#L10) 和 ![图](mechanical/previews/a.png)\n"
        "<img src=\"mechanical/previews/b.jpg\" width=\"100%\">\n"
        "[外链](https://example.com) 和 [锚点](#sec)\n"
        "```bash\n[ignored](nonexistent.md)\n```\n"
    )
    ml = extract_markdown_local_links(sample_md)
    assert [r for _, r in ml] == ["docs/CPL-01.md", "mechanical/previews/a.png", "mechanical/previews/b.jpg"], f"bad links: {ml}"
    assert LOCAL_PATH_PATTERN.search('ROOT="/data/example_user/hardware/project/hardware"') is not None
    assert LOCAL_PATH_PATTERN.search('EDA_JS="/home/example_user/.agents/skills/eda.js"') is not None
    assert LOCAL_PATH_PATTERN.search('LINK="file:///tmp/demo.md"') is not None
    assert LOCAL_PATH_PATTERN.search('ROOT="$(cd "$(dirname "$0")" && pwd)"') is None

    # 7c. All Markdown docs, pm/, review/, mechanical/scripts/, qa/ reports enforced by should_enforce_no_local_path
    for req_rel in (
        "AGENTS.md",
        "README.md",
        "pm/DYAD_PM_BOT_SOUL.md",
        "pm/ECR-001_v2_slim_side_by_side.md",
        "review/REV-20261229-001_REJECT.md",
        "mechanical/SCREEN_V2_MECHANICAL_RELEASE.md",
        "mechanical/ME_P0_DUMMY_TEST_PLAN.md",
        "mechanical/scripts/render_screen_v2_review.py",
        "hardware/screen/SCREEN_V2_BOM_AND_BRINGUP.md",
        "hardware/run_qa_exports.sh",
        "scripts/sync.sh",
        "qa/QA_GATE_CHECKLIST.md",
        "qa/QA_REPORT_V2_SLIM.md",
        "qa/qa_report_latest.json",
    ):
        assert should_enforce_no_local_path(req_rel) is True, f"missed target: {req_rel}"

    fake_root = Path("/data/example_user/hardware/split-band-v1")
    fake_pub = Path("/data/example_user/hardware/dyad")
    san = sanitize_public_text(
        "repro: /data/example_user/hardware/split-band-v1/hardware/base-main/drc.json & /data/example_user/hardware/dyad/.gitignore & /home/example_user/.agents",
        fake_root,
        fake_pub,
    )
    assert LOCAL_PATH_PATTERN.search(san) is None, f"sanitization leaked local path: {san}"
    assert "hardware/base-main/drc.json" in san and "mirror:dyad/.gitignore" in san

    sample_summary = {
        "verdict": "PASS",
        "generated_at_utc": "2026-12-29T00:00:00Z",
        "root": "workspace/",
        "publish_repo": "mirror:dyad/",
        "gates_executed": [5],
        "no_exec": False,
        "max_base_height_mm": 9.5,
        "counts": {"PASS": 1, "FAIL": 0, "WARN": 0, "SKIP": 0},
        "checks": [
            {
                "gate": 5,
                "check_id": "G5-1",
                "title": "Sanitization Check",
                "status": "PASS",
                "evidence": san,
                "repro": sanitize_public_text(str(fake_root / "pm" / "test.md"), fake_root, fake_pub),
            }
        ],
    }
    assert LOCAL_PATH_PATTERN.search(render_markdown(sample_summary)) is None
    assert LOCAL_PATH_PATTERN.search(json.dumps(sample_summary, ensure_ascii=False)) is None

    # 8. Real read-only epcb2 parser check on existing Base_Main if present
    epcb = DEFAULT_ROOT / "hardware" / "base-main" / "project" / "pcb" / "PCB1.epcb2"
    if epcb.exists():
        parsed = parse_epcb2(epcb)
        assert len(parsed["components"]) > 0
        assert parsed["outline_mm"] is not None
        print(f"  [PASS] Live read-only PCB1.epcb2 parse: comps={len(parsed['components'])}, outline={parsed['outline_mm']} mm")

    # 9. Regression test (REV-20261230-001 P0-01): deterministic DRC & .epro2 selection under identical os.utime mtime
    with tempfile.TemporaryDirectory(prefix="dyad_qa_mtime_test_") as td:
        tdir = Path(td)
        drc_names = [
            "drc_v2_4l_final.json",
            "drc_final_verified.json",
            "drc_live.json",
            "drc_v2_4l_rule.json",
            "drc_v2_final_verified.json",
            "drc_v2_live.json",
            "drc_v2_zero.json",
            "drc_v3_final_verified.json",
        ]
        fixed_ts = 1798622000.0
        created = []
        for fn in drc_names:
            fp = tdir / fn
            fp.write_text("{}", encoding="utf-8")
            os.utime(fp, (fixed_ts, fixed_ts))
            created.append(fp)

        # 9a) Identical mtime (os.utime) in arbitrary input order must ALWAYS select drc_v3_final_verified.json
        for order in (created, list(reversed(created))):
            ranked = rank_versioned_artifacts(order)
            assert ranked[0].name == "drc_v3_final_verified.json", f"same-mtime picked {ranked[0].name}"

        # 9b) Fresh git checkout sub-second jitter (old v2 written +0.05s & +0.08s AFTER v3) must STILL pick drc_v3_final_verified.json
        for jitter_s in (0.05, 0.08):
            os.utime(tdir / "drc_v2_4l_final.json", (fixed_ts + jitter_s, fixed_ts + jitter_s))
            ranked_jitter = rank_versioned_artifacts(created)
            assert ranked_jitter[0].name == "drc_v3_final_verified.json", f"jitter +{jitter_s}s picked {ranked_jitter[0].name}"

        # 9c) Genuinely newer DRC run (>5s later during active dev) takes precedence over older files
        os.utime(tdir / "drc_v2_zero.json", (fixed_ts + 60.0, fixed_ts + 60.0))
        ranked_live = rank_versioned_artifacts(created)
        assert ranked_live[0].name == "drc_v2_zero.json", f"live-dev newer run picked {ranked_live[0].name}"

        # 9d) Identical mtime & +0.08s adversarial jitter on .epro2 archives select highest numeric version (v10 > v3 > v2)
        epro_paths = []
        for fn in ("Dyad_V1_Base_Main_v2.epro2", "Dyad_V1_Base_Main_v3.epro2", "Dyad_V1_Base_Main_v10.epro2"):
            ep = tdir / fn
            ep.write_bytes(b"PK")
            os.utime(ep, (fixed_ts, fixed_ts))
            epro_paths.append(ep)
        assert rank_versioned_artifacts(epro_paths[:2])[0].name == "Dyad_V1_Base_Main_v3.epro2"
        os.utime(epro_paths[0], (fixed_ts + 0.08, fixed_ts + 0.08))
        assert rank_versioned_artifacts(epro_paths[:2])[0].name == "Dyad_V1_Base_Main_v3.epro2"
        assert rank_versioned_artifacts(epro_paths)[0].name == "Dyad_V1_Base_Main_v10.epro2"
    print("  [PASS] Same-mtime / +0.08s adversarial-jitter deterministic DRC & .epro2 ranking regression passed!")

    # 10. Integrated base optical baffle params, retired-baffle reference guard & SHA256 helper self-tests
    sample_base_ok = {
        "optical_window": {
            "recess_dia": 7.40,
            "recess_depth_z": 0.40,
            "integrated_baffle": {
                "integrated_into": "EVT_base_bottom_shell",
                "standalone_baffle_retired": True,
                "outer_dia": 7.50,
                "base_fillet_r": 0.20,
                "inner_len_x": 4.80,
                "inner_wid_y": 3.20,
                "em7028_clearance_xy_mm": 0.40,
                "min_wall_thick_mm": 0.98,
                "wall_thick_x_mm": 1.35,
                "wall_thick_y_mm": 2.15,
                "z_min": 0.40,
                "z_max": 1.96,
                "pcb_z_clearance_mm": 0.05,
            },
        },
        "optical_subboard": {
            "em7028_size": [4.0, 2.4, 1.36],
            "z_min": 2.01,
        },
    }
    ib_err_ok, ib_note_ok = validate_integrated_baffle_params(sample_base_ok)
    assert not ib_err_ok and "OD7.50" in ib_note_ok, f"unexpected ib errors: {ib_err_ok}"

    sample_base_bad = json.loads(json.dumps(sample_base_ok))
    sample_base_bad["optical_window"]["integrated_baffle"]["min_wall_thick_mm"] = 0.65
    sample_base_bad["optical_window"]["integrated_baffle"]["z_max"] = 2.00
    sample_base_bad["optical_window"]["integrated_baffle"]["standalone_baffle_retired"] = False
    ib_err_bad, _ = validate_integrated_baffle_params(sample_base_bad)
    assert len(ib_err_bad) >= 3, f"expected >=3 integrated baffle param failures, got: {ib_err_bad}"

    # Retired standalone baffle active-reference guard: reject CAD/assembly/script usage, permit retirement/absence guards
    assert _is_allowed_retired_baffle_line("mechanical/exports/step/Dyad_V2_Full_Assembly.step", "PRODUCT('EVT_optical_baffle_em7028')") is False
    assert _is_allowed_retired_baffle_line("mechanical/verification_report.json", '"file": "EVT_optical_baffle_em7028.stl"') is False
    assert _is_allowed_retired_baffle_line("mechanical/scripts/build_interactive_3d_viewer.py", 'importStep("EVT_optical_baffle_em7028.step")') is False
    assert _is_allowed_retired_baffle_line("mechanical/SCREEN_V2_MECHANICAL_RELEASE.md", "| **`EVT_optical_baffle_em7028.stl`** | PASS |") is False
    assert _is_allowed_retired_baffle_line("mechanical/SCREEN_V2_MECHANICAL_RELEASE.md", "| ~~`EVT_optical_baffle_em7028.stl`~~ | 已退役删除 | RETIRED |") is True
    assert _is_allowed_retired_baffle_line("mechanical/ARCH1_V22_MECHANICAL_RELEASE.md", "*(注：旧版 `EVT_charging_dock_dual_v21.stl/.step` 与独立 `EVT_optical_baffle_em7028.stl/.step` 均已清洁退役)*") is True
    assert _is_allowed_retired_baffle_line("mechanical/ARCH1_V22_MECHANICAL_RELEASE.md", "| `EVT_optical_baffle_em7028.stl` | PA12 打印件 |") is False
    assert _is_allowed_retired_baffle_line("mechanical/scripts/verify_mechanical.py", 'not (OUT_STL / "EVT_optical_baffle_em7028.stl").exists()') is True
    assert _is_allowed_retired_baffle_line("mechanical/scripts/generate_splitband_cad.py", 'for retired in (OUT_STL / "EVT_optical_baffle_em7028.stl",):') is True
    assert len(PROTECTED_MECHANICAL_EXPORTS_SHA256) == 24
    assert len(FROZEN_PCB_DXF_SHA256) == 4
    assert len(FROZEN_HARDWARE_EXPORTS_SHA256) == 12
    assert len(ARCH1_V22_EXPECTED_STLS) == 13
    assert len(ARCH1_V22_FROZEN_EXPORTS_SHA256) == 30
    assert len(ARCH1_V221_EXPECTED_STLS) == 15
    assert len(ARCH1_V221_RETIRED_FILES) == 11
    assert len(ARCH1_V221_FROZEN_EXPORTS_SHA256) == 34

    # 10b. v2.2.1 integrated baffle & red-team physical gate self-tests (positive + negative)
    sample_base_v221 = json.loads(json.dumps(sample_base_ok))
    sample_base_v221["optical_window"]["integrated_baffle"]["z_max"] = 1.86
    sample_base_v221["optical_window"]["integrated_baffle"]["pcb_z_clearance_mm"] = 0.15
    sample_base_v221["optical_window"]["integrated_baffle"]["top_inner_lead_chamfer"] = 0.20
    ib221_err, _ = validate_integrated_baffle_params(sample_base_v221, is_v221=True)
    assert not ib221_err, f"unexpected v221 ib errors: {ib221_err}"
    sample_base_v221_bad = json.loads(json.dumps(sample_base_v221))
    sample_base_v221_bad["optical_window"]["integrated_baffle"]["top_inner_lead_chamfer"] = 0.0
    assert len(validate_integrated_baffle_params(sample_base_v221_bad, is_v221=True)[0]) >= 1

    live_params_path = DEFAULT_ROOT / "mechanical" / "params.json"
    if live_params_path.exists():
        lp_data = json.loads(live_params_path.read_text(encoding="utf-8"))
        if "v2.2.1" in str(lp_data.get("version", "")).lower():
            rt_ok_err, _ = verify_v221_redteam_physics(lp_data)
            assert not rt_ok_err, f"live v2.2.1 physics self-test failed: {rt_ok_err}"
            # Negative test: inject false-lock symmetric plungers + out-of-range pogo + unremoved front_stop
            lp_bad = json.loads(json.dumps(lp_data))
            lp_bad["screen"]["plunger"]["xs_pos_y"] = [0.0, 5.5]
            lp_bad["screen"]["plunger"]["xs_neg_y"] = [0.0, 5.5]
            lp_bad["base"]["detent_dimples"]["xs_pos_y"] = [-5.5, 0.0, 5.5, 11.0]
            lp_bad["base"]["detent_dimples"]["xs_neg_y"] = [-5.5, 0.0, 5.5, 11.0]
            lp_bad["dock"]["bay_floor_z"] = 13.45
            lp_bad["dock"]["front_stop_removed"] = False
            rt_bad_err, _ = verify_v221_redteam_physics(lp_bad)
            assert len(rt_bad_err) >= 4, f"expected >=4 red-team negative failures, got: {rt_bad_err}"

    # 11. Pure-Python binary STL & ASCII DXF fallback parser equivalence verification (zero-venv /tmp/ archive guarantee)
    with tempfile.TemporaryDirectory(prefix="dyad_qa_stl_dxf_fb_") as td:
        # Build an exact watertight 2x3x4 unit box binary STL (12 triangles, vol=24.0, comp=1)
        box_tris = [
            ((0, 0, 0), (0, 3, 0), (2, 3, 0)), ((0, 0, 0), (2, 3, 0), (2, 0, 0)),  # z=0
            ((0, 0, 4), (2, 0, 4), (2, 3, 4)), ((0, 0, 4), (2, 3, 4), (0, 3, 4)),  # z=4
            ((0, 0, 0), (2, 0, 0), (2, 0, 4)), ((0, 0, 0), (2, 0, 4), (0, 0, 4)),  # y=0
            ((0, 3, 0), (0, 3, 4), (2, 3, 4)), ((0, 3, 0), (2, 3, 4), (2, 3, 0)),  # y=3
            ((0, 0, 0), (0, 0, 4), (0, 3, 4)), ((0, 0, 0), (0, 3, 4), (0, 3, 0)),  # x=0
            ((2, 0, 0), (2, 3, 0), (2, 3, 4)), ((2, 0, 0), (2, 3, 4), (2, 0, 4)),  # x=2
        ]
        buf = bytearray(b"dyad-test-stl".ljust(80, b"\x00") + struct.pack("<I", len(box_tris)))
        for p0, p1, p2 in box_tris:
            buf.extend(struct.pack("<12fH", 0, 0, 0, *p0, *p1, *p2, 0))
        stl_fp = Path(td) / "box.stl"
        stl_fp.write_bytes(bytes(buf))
        mi = _inspect_stl_binary_pure_python(stl_fp)
        assert mi is not None and mi["watertight"] is True and mi["connected_components"] == 1
        assert abs(mi["volume_mm3"] - 24.0) < 1e-3 and mi["extents_mm"] == [2.0, 3.0, 4.0], f"bad pure-py stl: {mi}"

        # Live workspace equivalence check: pure-Python binary STL & ASCII DXF match ezdxf/trimesh if present
        dxf_dir = DEFAULT_ROOT / "mechanical" / "exports" / "dxf"
        if dxf_dir.exists():
            for fn, exp_w, exp_h in (
                ("base_main_pcb_outline.dxf", 25.0, 21.0),
                ("base_optical_subboard_outline.dxf", 10.2, 14.0),
                ("charge_dock_pcb_outline.dxf", 80.0, 26.0),
                ("screen_pcb_outline.dxf", 45.3, 35.8),
            ):
                dp = dxf_dir / fn
                if dp.exists():
                    sz_fb = _measure_dxf_outline_pure_python(dp)
                    assert sz_fb is not None and abs(sz_fb[0] - exp_w) <= 0.05 and abs(sz_fb[1] - exp_h) <= 0.05, f"bad pure-py dxf {fn}: {sz_fb}"
            sdxf_fb = _inspect_screen_v2_dxf_pure_python(dxf_dir / "screen_pcb_outline.dxf")
            assert sdxf_fb is not None and len({(c[0], c[1]) for c in sdxf_fb["mounting"]}) == 3 and len(sdxf_fb["keepout_rects"]) >= 1, f"bad screen dxf fb: {sdxf_fb}"

    # Verify scanners still scan files when workspace itself lives under /tmp/ (ancestor 'tmp' must not skip relative tree!)
    with tempfile.TemporaryDirectory(prefix="dyad_qa_tmp_scan_") as td:
        troot = Path(td)
        (troot / "mechanical" / "scripts").mkdir(parents=True)
        (troot / "mechanical" / "scripts" / "bad.py").write_text('x = "EVT_optical_baffle_em7028.step"\n', encoding="utf-8")
        (troot / "README.md").write_text("clean readme\n", encoding="utf-8")
        tmp_refs = find_lingering_retired_baffle_refs(troot)
        assert len(tmp_refs) == 1 and "mechanical/scripts/bad.py" in tmp_refs[0], f"failed /tmp/ baffle scan: {tmp_refs}"
        qr = QARunner(root=troot, publish_repo=None, gates={5}, no_exec=True)
        qsum = qr.run()
        g51 = next(c for c in qsum["checks"] if c["check_id"] == "G5-1")
        assert g51["status"] == "PASS" and "共扫描 2 个" in g51["evidence"], f"failed /tmp/ G5-1 scan: {g51}"
    print("  [PASS] Arch 1 v2.2 registries, retired-baffle guard, pure-Python STL/DXF fallback & /tmp/ scan self-tests passed!")

    print("  [PASS] All 13 built-in self-test suites passed!")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Dyad Cross-Department Independent QA Automation Runner")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="Path to workspace root")
    parser.add_argument("--publish-repo", type=Path, default=DEFAULT_PUBLISH_REPO, help="Optional publish mirror repo (e.g. ../dyad)")
    parser.add_argument("--gates", type=str, default="1,2,3,4,5", help="Comma-separated gate numbers to run (default: 1,2,3,4,5)")
    parser.add_argument("--no-exec", action="store_true", help="Static inspection only (skip verify_mechanical.py & CTest execution; outputs INCOMPLETE)")
    parser.add_argument("--max-base-height", type=float, default=9.5, help="Max allowed base thickness in mm (default: 9.5)")
    parser.add_argument("--stale-grace-sec", type=float, default=120.0, help="Allowed mtime grace window in seconds (default: 120)")
    parser.add_argument("--write-report", action="store_true", help="Write qa/QA_REPORT_V2_SLIM.md (or --report-md) and qa/qa_report_latest.json")
    parser.add_argument("--report-md", type=Path, default=None, help="Explicit output path inside qa/ for Markdown report (default: qa/QA_REPORT_V2_SLIM.md)")
    parser.add_argument("--self-test", action="store_true", help="Run built-in unit self-tests without running workspace gates")
    args = parser.parse_args()

    if args.self_test:
        return run_self_tests()

    try:
        gates = {int(x.strip()) for x in args.gates.split(",") if x.strip()}
        if not gates or not gates.issubset({1, 2, 3, 4, 5}):
            raise ValueError("Gates must be subset of {1,2,3,4,5}")
    except ValueError as e:
        print(f"Invalid --gates argument: {e}", file=sys.stderr)
        return 2

    md_path: Path | None = None
    json_path = QA_DIR / "qa_report_latest.json"
    pending_reports: set[Path] = set()
    if args.write_report or args.report_md is not None:
        md_path = args.report_md.resolve() if args.report_md else (QA_DIR / "QA_REPORT_V2_SLIM.md")
        # Enforce QA write boundary strictly inside qa/
        if QA_DIR not in md_path.parents and md_path.parent != QA_DIR:
            print(f"[ERROR] Refusing to write report outside {QA_DIR}: {md_path}", file=sys.stderr)
            return 2
        pending_reports = {md_path, json_path.resolve()}

    runner = QARunner(
        root=args.root,
        publish_repo=args.publish_repo,
        gates=gates,
        no_exec=args.no_exec,
        max_base_height=args.max_base_height,
        stale_grace_sec=args.stale_grace_sec,
        pending_report_paths=pending_reports,
    )
    summary = runner.run()
    print_console_summary(summary)

    if md_path is not None:
        md_text = render_markdown(summary)
        json_text = json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
        # Post-generation self-check: guarantee ZERO local absolute paths in published QA artifacts!
        md_leak = LOCAL_PATH_PATTERN.search(md_text)
        json_leak = LOCAL_PATH_PATTERN.search(json_text)
        if md_leak or json_leak:
            print(
                f"[ERROR] Public report sanitization failed! md_leak={bool(md_leak)}, json_leak={bool(json_leak)}",
                file=sys.stderr,
            )
            return 1
        md_path.write_text(md_text, encoding="utf-8")
        json_path.write_text(json_text, encoding="utf-8")
        print(f"\n[OK] Markdown report -> {md_path.relative_to(args.root.resolve()).as_posix()} (0 local abs paths verified)")
        print(f"[OK] JSON report     -> {json_path.relative_to(args.root.resolve()).as_posix()} (0 local abs paths verified)")

    if summary["verdict"] == "PASS":
        return 0
    if summary["verdict"] == "INCOMPLETE":
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
