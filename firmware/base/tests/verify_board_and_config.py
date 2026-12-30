#!/usr/bin/env python3
"""
Static verification of Dyad Base EVT-1 Devicetree, Pinmux (against CPL-03),
nRF52840 shared-peripheral safety, prj.conf (against CPL-05), and CMakeLists.txt.
"""

from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
BOARD_DIR = ROOT / "boards" / "dyad" / "dyad_base_evt1"


def fail(msg: str) -> None:
    print(f"  [FAIL] {msg}", file=sys.stderr)
    sys.exit(1)


def ok(msg: str) -> None:
    print(f"  [PASS] {msg}")


def read(path: Path) -> str:
    if not path.exists():
        fail(f"Missing required file: {path}")
    return path.read_text(encoding="utf-8")


def main() -> None:
    print("=== verify_board_and_config ===")

    dts = read(BOARD_DIR / "dyad_base_evt1.dts")
    pinctrl = read(BOARD_DIR / "dyad_base_evt1-pinctrl.dtsi")
    flash_binding = read(ROOT / "dts" / "bindings" / "dyad,spi-nor-generic.yaml")
    prj_conf = read(ROOT / "prj.conf")
    board_yml = read(BOARD_DIR / "board.yml")
    cmake = read(ROOT / "CMakeLists.txt")

    # 1. HWMv2 board.yml check
    assert "name: dyad_base_evt1" in board_yml
    assert "name: nrf52840" in board_yml
    ok("HWMv2 board.yml metadata valid")

    # 2. CPL-03 exact pinmux verification (pinctrl + dts)
    expected_psels = {
        ("TWIM_SDA", 0, 6): "I2C0_SDA P0.06",
        ("TWIM_SCL", 0, 8): "I2C0_SCL P0.08",
        ("TWIM_SDA", 1, 2): "I2C1_SDA P1.02",
        ("TWIM_SCL", 1, 4): "I2C1_SCL P1.04",
        ("SPIM_SCK", 0, 13): "FLASH_SCK P0.13",
        ("SPIM_MOSI", 0, 15): "FLASH_MOSI P0.15",
        ("SPIM_MISO", 0, 20): "FLASH_MISO P0.20",
        ("PWM_OUT0", 0, 22): "MOTOR_PWM P0.22",
        ("PWM_OUT1", 0, 17): "STATUS_LED P0.17",
    }
    used_pins: dict[tuple[int, int], str] = {}

    for (func, port, pin), label in expected_psels.items():
        pat = rf"NRF_PSEL\(\s*{func}\s*,\s*{port}\s*,\s*{pin}\s*\)"
        matches = re.findall(pat, pinctrl)
        if len(matches) < 2:
            fail(f"{label} missing default+sleep NRF_PSEL in pinctrl")
        if (port, pin) in used_pins:
            fail(f"Duplicate pin P{port}.{pin:02d}: {used_pins[(port, pin)]} vs {label}")
        used_pins[(port, pin)] = label

    expected_gpios = {
        ("cs-gpios", 0, 24): "FLASH_CS# P0.24",
        ("hall-gpios", 0, 2): "HALL_DET# P0.02",
        ("vbus-det-gpios", 0, 7): "VBUS_DET P0.07",
        ("chrg-stat-gpios", 0, 26): "CHRG_STAT# P0.26",
        ("imu-int1-gpios", 0, 12): "IMU_INT1 P0.12",
        ("opt-int-gpios", 1, 6): "OPT_INT P1.06",
        ("opt-rst-gpios", 1, 0): "OPT_RST P1.00",
        ("opt-pwr-en-gpios", 1, 9): "OPT_PWR_EN P1.09",
    }
    for (prop, port, pin), label in expected_gpios.items():
        pat = rf"{prop}\s*=\s*<&gpio{port}\s+{pin}\b"
        if not re.search(pat, dts):
            fail(f"{label} ({prop}) missing or mismatched in dyad_base_evt1.dts")
        if (port, pin) in used_pins:
            fail(f"Duplicate pin P{port}.{pin:02d}: {used_pins[(port, pin)]} vs {label}")
        used_pins[(port, pin)] = label

    # SAADC AIN2 = P0.04, XTAL = P0.00/P0.01, nRESET = P0.18
    if "NRF_SAADC_AIN2" not in dts:
        fail("VBAT_ADC (NRF_SAADC_AIN2 / P0.04) missing in DTS")
    for reserved_pin, rname in [((0, 0), "XL1"), ((0, 1), "XL2"), ((0, 4), "AIN2"), ((0, 18), "nRESET")]:
        if reserved_pin in used_pins:
            fail(f"Reserved pin P{reserved_pin[0]}.{reserved_pin[1]:02d} ({rname}) reused by {used_pins[reserved_pin]}")
    ok(f"All {len(used_pins)} CPL-03 GPIO/bus pins verified with zero conflicts")

    # 2b. HW P0-5 safety check: VBUS_DET (P0.07) MUST be high-Z NOPULL (no pull-up/down)
    vbus_m = re.search(r"vbus-det-gpios\s*=\s*<([^>]+)>", dts)
    if not vbus_m:
        fail("vbus-det-gpios missing in dyad_base_evt1.dts")
    vbus_spec = vbus_m.group(1)
    if "GPIO_PULL_UP" in vbus_spec or "GPIO_PULL_DOWN" in vbus_spec:
        fail(f"HW P0-5 violation: vbus-det-gpios MUST be NOPULL (got: <{vbus_spec}>)")
    ok("HW P0-5 guard: VBUS_DET (P0.07) confirmed high-Z NOPULL (zero pull-up/down)")

    # 3. nRF52840 shared peripheral conflict guard (TWIM1 & SPIM1 share ID 4 / 0x40004000)
    def node_status(text: str, node: str) -> str:
        m = re.search(rf"&{node}\s*\{{([^}}]*?)\}};", text, re.S)
        if not m:
            return "missing"
        sm = re.search(r'status\s*=\s*"([^"]+)"', m.group(1))
        return sm.group(1) if sm else "unset"

    if node_status(dts, "i2c1") != "okay":
        fail("&i2c1 must be okay")
    if node_status(dts, "spi1") != "disabled":
        fail("&spi1 MUST be disabled when &i2c1 is enabled (nRF52840 ID 4 conflict!)")
    if node_status(dts, "spi2") != "okay":
        fail("&spi2 must be okay for external SPI Flash")
    if node_status(dts, "uart0") != "disabled" or node_status(dts, "uart1") != "disabled":
        fail("UART0/UART1 must be disabled for <50 uA low-power RTT-only mode")
    if node_status(dts, "reg0") != "disabled":
        fail("&reg0 must be disabled (E73 Normal Voltage Mode: VCC=VDH=3.3V, DCH=NC)")
    if "low-power-enable;" not in pinctrl:
        fail("Sleep pinctrl must use low-power-enable;")
    if "low-power;" in pinctrl:
        fail("Invalid Zephyr property 'low-power;' found (must be 'low-power-enable;')")
    ext_flash_m = re.search(r"ext_flash:\s*spi-flash@0\s*\{([^}]*?)\};", dts, re.S)
    if not ext_flash_m or not re.search(r"jedec-id\s*=\s*\[\s*ef\s+40\s+17\s*\]\s*;", ext_flash_m.group(1), re.I):
        fail("ext_flash node in dyad_base_evt1.dts must declare jedec-id = [ ef 40 17 ]; (W25Q64JVXGIQ)")
    if not re.search(r"^\s*jedec-id:\s*$", flash_binding, re.M) or "type: uint8-array" not in flash_binding:
        fail("dts/bindings/dyad,spi-nor-generic.yaml must declare uint8-array property 'jedec-id'")
    ok("nRF52840 peripheral ID isolation (&i2c1 + &spi2 W25Q64JVXGIQ [ef 40 17], &spi1 disabled) and low-power pinctrl verified")

    # 4. prj.conf CPL-05 & Stage 1 requirements
    required_kconfigs = [
        "CONFIG_BT=y",
        "CONFIG_BT_PERIPHERAL=y",
        "CONFIG_BT_MAX_CONN=2",
        "CONFIG_BT_L2CAP_TX_MTU=247",
        "CONFIG_BT_BUF_ACL_RX_SIZE=251",
        "CONFIG_BT_BUF_ACL_TX_SIZE=251",
        "CONFIG_BT_HRS=n",  # Custom SIG HRS 0x180D with Sensor Contact + RR-Intervals
        "CONFIG_BT_BAS=y",
        "CONFIG_BT_DIS=y",
        "CONFIG_CLOCK_CONTROL_NRF_K32SRC_XTAL=y",
        "CONFIG_WATCHDOG=y",
        "CONFIG_USE_SEGGER_RTT=y",
        "CONFIG_LOG_BACKEND_RTT=y",
        "CONFIG_SERIAL=n",
        "CONFIG_BMI270=y",
        "CONFIG_PM=y",
        "CONFIG_PM_DEVICE=y",
    ]
    for cfg in required_kconfigs:
        if not re.search(rf"^{re.escape(cfg)}\s*$", prj_conf, re.M):
            fail(f"Missing required Kconfig in prj.conf: {cfg}")
    ok("All CPL-05 & Stage 1 Kconfig requirements present in prj.conf")

    # 5. Every src/**/*.c file is registered in CMakeLists.txt
    src_files = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / "src").rglob("*.c"))
    for sf in src_files:
        if sf not in cmake:
            fail(f"Source file {sf} is missing from CMakeLists.txt")
    ok(f"All {len(src_files)} C source files registered in CMakeLists.txt")


if __name__ == "__main__":
    main()
