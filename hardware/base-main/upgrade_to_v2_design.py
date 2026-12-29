#!/usr/bin/env python3
"""
Upgrade base-main/design.json from v1 -> v2:
  - Aligned 100% with mechanical/params.json (CPL-01 v1.2-Frozen): single-sided Top Layer L1 SMT
    (Bottom Layer L2 has 0 soldered components — only flat 0.00mm SWD/USB bare test pads J5/J6!)
  - Aligned 100% with verified firmware DTS (dyad_base_evt1.dts / dyad_base_evt1-pinctrl.dtsi)
  - Aligned 100% with verified LCSC in-stock BOM (PROCUREMENT_BOM_BASE_EVT1.md):
      U5: SPA06-003 (C30589048)
      U6: P25Q64SH-SSH-IR (C18185312, narrow SOP-8, easy hand-solder + saves half the area)
      U7: DRV5032FADBZR (C140921)
      J3: FH34SRJ-8S-0.5SH(50) (C88372, H=1.00mm dual-contact)
      U2: TP4057-42-SOT26-R (C12044) + R2=15k (~67mA safe for 301224 75-85mAh LiPo)
      D1: SMF5.0A (C193402)
      Q1: AO3400A (C20917, LCSC Basic)
      D2: 1N5819WS (C191023, LCSC Basic)
      LED1: KT-0603W (C2290, LCSC Basic) at -X (-14.2, +5.8mm)
      C1/C2: 20pF (C1554, LCSC Basic, matches Q13FC13500004 CL=12.5pF)
      Net MOTOR_N -> MOTOR_LOW (eliminates R014 false differential-pair warning)
"""
import json
import shutil
from pathlib import Path

BASE = Path("/data/linda/hardware/split-band-v1/hardware/base-main")
src = BASE / "design.json"
bak = BASE / "design_v1_backup.json"
if not bak.exists():
    shutil.copy2(src, bak)

d = json.loads(bak.read_text(encoding="utf-8"))

d["name"] = "Dyad_V1_Base_Main"
d["notes"] = [
    "Dyad V1 EVT-1 Wrist Base U-Shaped Mainboard v2 (31.0 x 20.0 x 0.8mm, 4-layer Lead-Free HASL, 100% Single-Sided Top SMT)",
    "MCU: EBYTE E73-2G4M08S1C (nRF52840, C356849) Normal Voltage Mode (VCC=VDH=3.3V, DCH=NC) + Q13FC13500004 32.768kHz XTAL (C32346) + 2x20pF (C1554)",
    "Mechanical contract: mechanical/params.json (CPL-01 v1.2-Frozen); -X D8.60mm motor U-notch; +X 5.5mm BLE antenna keepout; 4x M1.4 corner keepouts; LED1 at -X (-14.2,+5.8)mm",
    "Charging: Symmetric 3-Pin [GND]-[5V_IN]-[GND] (J1) -> SMF5.0A (C193402) -> TP4057 (C12044, R2=15k -> ~67mA for 301224 LiPo) -> RT9080-33GJ5 (C841192, Iq=2uA)",
    "Sensors/Storage: BMI270 (C2836813) + SPA06-003 (C30589048) on I2C0; P25Q64SH narrow SOP-8 8MB Flash (C18185312) on SPIM2; DRV5032FADBZR Hall (C140921)",
    "Optical Expansion: Hirose FH34SRJ-8S-0.5SH(50) (C88372, H=1.00mm dual-contact) on Top L1 with dedicated I2C1 + VBAT + OPT_PWR_EN/INT/RST",
    "Debug: Flat 0.00mm bare-copper 1.27mm 6-Pin SWD/RTT (J5) + 2-Pin USB D+/D- (J6) test pads on Bottom L2; zero soldered bottom components!"
]

for p in d["parts"]:
    pid = p["id"]
    if pid == "D1":
        p["ic"] = "SMF5.0A_C193402"
        p["lcsc"] = "C193402"
        p["value"] = "SMF5.0A"
    elif pid == "U2":
        p["ic"] = "TP4057-42-SOT26-R"
        p["lcsc"] = "C12044"
        p["value"] = "TP4057"
    elif pid == "R2":
        p["value"] = "15k"
    elif pid in ("C1", "C2"):
        p["value"] = "20pF"
    elif pid == "J2":
        p["value"] = "LiPo_301224_80mAh"
    elif pid == "U5":
        p["ic"] = "SPA06-003"
        p["lcsc"] = "C30589048"
        p["value"] = "SPA06-003"
    elif pid == "U6":
        p["ic"] = "P25Q64SH-SSH-IR"
        p["lcsc"] = "C18185312"
        p["value"] = "P25Q64SH"
        p["pins"] = {
            "1": "FLASH_CS#",
            "2": "FLASH_MISO",
            "3": "VDD_3V3",
            "4": "GND",
            "5": "FLASH_MOSI",
            "6": "FLASH_SCK",
            "7": "VDD_3V3",
            "8": "VDD_3V3"
        }
    elif pid == "U7":
        p["ic"] = "DRV5032FADBZR"
        p["lcsc"] = "C140921"
        p["value"] = "DRV5032FA"
    elif pid == "J3":
        p["ic"] = "FH34SRJ-8S-0.5SH(50)"
        p["lcsc"] = "C88372"
        p["value"] = "FH34SRJ-8S-0.5SH"
        p["pins"] = {
            "1": "GND",
            "2": "VBAT",
            "3": "VDD_3V3",
            "4": "OPT_PWR_EN",
            "5": "I2C1_SDA",
            "6": "I2C1_SCL",
            "7": "OPT_INT",
            "8": "OPT_RST",
            "0": "GND"
        }
    elif pid == "J4":
        p["pins"] = {"1": "VBAT", "2": "MOTOR_LOW"}
    elif pid == "Q1":
        p["ic"] = "AO3400A_C20917"
        p["lcsc"] = "C20917"
        p["value"] = "AO3400A"
        p["pins"] = {"1": "MOTOR_G", "2": "GND", "3": "MOTOR_LOW"}
    elif pid == "D2":
        p["ic"] = "1N5819WS"
        p["lcsc"] = "C191023"
        p["value"] = "1N5819WS"
        p["role"] = "shunt"
        p["pins"] = {"1": "VBAT", "2": "MOTOR_LOW"}
    elif pid == "LED1":
        p.pop("symbol", None)
        p.pop("footprint", None)
        p["ic"] = "KT-0603W"
        p["lcsc"] = "C2290"
        p["value"] = "KT-0603W"
        p["polarity"] = {"1": "+", "2": "-"}
        p["pins"] = {"1": "LED_A", "2": "GND"}

# Reset sch wires/flags and pcb tracks/vias until v2 --geometry resolves exact coordinates
d["sch"]["wires"] = []
d["sch"]["flags"] = []
d["pcb"] = {
    "mode": "placed-only",
    "rules": {
        "clearance": 5,
        "trackWidth": 5,
        "edgeClearance": 12,
        "minDrill": 12,
        "minRing": 5,
        "minAngle": 45
    },
    "place": {},
    "tracks": [],
    "vias": []
}

src.write_text(json.dumps(d, indent=2) + "\n", encoding="utf-8")
print("Wrote base-main v2 design.json cleanly (backup saved to design_v1_backup.json).")
