# GR86Diag 0.1.0 — TPMS diagnostic development toolkit

Target: European Toyota GR86 ZN8 MY2023, OBDLink MX+.

**Status: development toolkit, not a working ECU registration tool yet.** Adapter probe is real; both-bank TPMS read/write is simulated. No actual ECU diagnostic request is sent by this version. The real backend intentionally refuses status, backup and registration. Do not use C-HR/GT86 commands on a GR86 based on similarity alone. No hardware testing has been performed.

## Install (macOS / Windows / Linux)

Python 3.10+. From this directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests -v
```

Windows PowerShell: use `py -m venv .venv` and `.venv\Scripts\Activate.ps1` instead of the first two commands.

## Step 1: Check MX+ connectivity

Park the car, apply parking brake, ignition ON, engine OFF. Do not operate the CLI while driving. Close phone OBD apps / other diagnostics, insert MX+, press its pairing button and pair in the OS Bluetooth settings. Windows normally creates a COM port; macOS may expose a `/dev/cu.*` port; Linux needs a working RFCOMM serial binding. MX+ uses Bluetooth Classic (not BLE). macOS support is not guaranteed by OBDLink.

```sh
gr86diag ports
ls /dev/cu.*  # macOS
# Replace with your actual port; do not copy the sample literally.
gr86diag probe --port /dev/cu.OBDLinkMX-SerialPort
```

Expected JSON keys: `ATI` (adapter identification), `STI` (STN firmware identification), `ATRV` (adapter's voltage reading), `ATDP` (selected protocol description, not proof of connection to ECU). This probe does NOT communicate with the car ECU and does not establish TPMS compatibility. A low or unstable battery voltage is reason to stop; use an appropriate regulated battery support supply for future registration.

If macOS has no functional serial port, try a Windows PC first. A community native RFCOMM bridge also exists (https://github.com/cheapjourney/obdlink-macos-rfcomm-bridge), but has not been tested here; its TCP/PTY mode is not the default and should only be used locally with appropriate access controls. No bridge is bundled.

## Step 2: Test the workflow without the car

All sample IDs below are synthetic. Do not use them on the real ECU. `--mock` explicitly opts into simulation and points to a local file, which is created only on apply.

```sh
gr86diag --mock demo.json status
gr86diag --mock demo.json register --bank 2 --ids 5D10A01 5D10A02 5D10A03 5D10A04
gr86diag --mock demo.json register --bank 2 --ids 5D10A01 5D10A02 5D10A03 5D10A04 --apply --backup before.json
# Type REGISTER BANK 2 when prompted.
gr86diag --mock demo.json status
```

A second apply requires a fresh backup filename. The workflow requires the non-target bank to be fully readable, rejects duplicate and overlapping IDs, checks the snapshot again before applying, saves a non-overwriting backup, then verifies both banks, identity and active bank. It deliberately does not retry or automatically roll back after a failed readback. Simulation files are not real backups. The app preserves entered slot order; physical wheel position semantics on GR86 still need validation. Single-process use only (no concurrency guarantee for mock files). Empty slots are represented as null in the mock; actual ECU sentinel values must be confirmed.

## Step 3: Obtain a verified GR86 protocol

Best evidence: authorized Techstream session on the **same model/region/ECU calibration**, with an independent CAN logger in listen-only mode on the relevant diagnostic CAN path. A passive logger might not see internal bus traffic behind a gateway; check that it actually sees request and response frames. The MX+ alone cannot simultaneously be the Techstream J2534 interface and an independent sniffer. Use a compatible Techstream interface plus a separate CAN logger via a suitable diagnostic breakout; do not attach unfamiliar wiring or disrupt the vehicle bus. If unavailable, have a qualified shop register both banks normally.

1. Document ECU part number/calibration and diagnostic routing. Record both banks and current active bank in Techstream if displayed. Obtain the current summer IDs and original winter IDs.
2. Capture baseline diagnostic traffic (ignition ON / engine OFF / stationary). A Linux SocketCAN logger with a suitable CAN interface, once configured for the verified bus bitrate in listen-only mode, can save a log via `candump -L can0 > before.log`. Do not guess bus bitrate or enable transmit. Record timestamps of UI actions separately.
3. Capture reading both banks, including repeated independent readbacks. Record what Techstream displays and how it identifies the selected bank.
4. Capture a known-good authorized registration into the second set using the actual winter IDs and the official Techstream utility. Do not run arbitrary replay or undocumented requests. Confirm both banks afterwards and the active set as shown by the car. This procedure may already solve the immediate issue; its trace would enable future standalone tool development.
5. Capture a second read after power cycling, and confirm all four pressures using the owner's manual. Never suppress the warning light or disable TPMS. If the current IDs or pressure display are wrong, use the qualified service procedure to correct them before relying on the system.

Do not post unredacted traces publicly (they may contain VIN, ECU serial, or other vehicle-specific data). Share only required diagnostic exchanges via a trusted private channel. The command below parses `candump -L` or spaced `candump` classic CAN format offline and reconstructs candidate normal/mixed ISO-TP payloads, looking for known sensor ID byte patterns in both endian orders.

```sh
gr86diag analyze-trace registration.log --ids 5D10A01 5D10A02 5D10A03 5D10A04 > hits.json
```

Use actual IDs instead of sample IDs. A match is a lead, not proof of an ECU address, slot semantics, or safe write command. Analyzer does not support all capture formats, CAN FD or arbitrary proprietary ID encodings. No trace replay is included.

## Protocol acceptance criteria (before enabling real write)

- Verified GR86 EU ECU identity/calibration and exact CAN routing/addressing.
- Read both independent banks and identify the active bank. Cross-check against Techstream; distinguish empty slots and errors.
- Document registration request sequence, session prerequisites, positive/negative responses, pending/timeout behavior, target bank selection, ID encoding and slot ordering. Confirm that the non-target bank is preserved.
- Implement transport for the confirmed addressing and ISO-TP behavior, with unit and captured-trace regression tests, explicit ECU allowlist, stable voltage checks, no automatic retry after uncertain commit.
- Verify live reads before first write. Perform a supervised known-good bank registration and compare both banks including persistence after ignition cycle. Acknowledgement alone is not a successful registration.
- Keep standard TPMS alerting active, validate all four measured pressures. Use the physical TPMS switch according to the owner's manual for seasonal switching; software switching is not implemented.

## Project layout

- `gr86diag/cli.py`: CLI, interactive confirmation, dry-run.
- `gr86diag/core.py`: sensor ID validation, immutable snapshot, backup, plan/apply/verification, simulation and blocked hardware backend.
- `gr86diag/transport.py`: real serial adapter-local probe.
- `gr86diag/trace.py`: offline trace parser and ISO-TP candidate matching.
- `tests/test_core.py`: regression tests.

## References

- Toyota accessory wheel installation (MY22+, TPMS ID entry, 7-character IDs): https://toyotaparts.sparkstoyota.com/install/PTR20-18220-M2inst.pdf
- Toyota GR86 owner's manual, two sets: https://www.carmanualsonline.info/toyota-gr86-2022-owners-manual-in-english/31
- OBDLink MX+ hardware: https://www.obdlink.com/products/obdlink-mxp/
- OBDLink macOS limitations: https://support.obdlink.com/support/solutions/articles/43000754740-can-i-use-obdwiz-on-a-macos-device-
- C-HR-only tested open-source TPMS protocol (NOT GR86): https://github.com/roosht3/tpms-relearn/blob/main/docs/protocol.md
- Commercial GR86/BRZ implementation, wheel sets stored in app (not proof of native second-bank protocol): https://dauntlessdevices.com/product/dobd-gr/
