# GR86Diag 0.1.0 — TPMS diagnostic development toolkit

Vehicle scope covers the Toyota GR86 (ZN8) and second-generation Subaru BRZ (ZD8). The first hardware target is a European 2023 GR86 with a DollaTek Wi-Fi ELM327-compatible adapter. The BRZ requires separate validation.

**Status: development toolkit.** The adapter probe and a standard read-only OBD-II communication check are implemented. Both-bank TPMS reads and registration are simulated. The real TPMS backend refuses status, backup, and registration. On-car verification is pending.

## Install (macOS / Windows / Linux)

Python 3.10+. From this directory:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -s tests -v
```

Windows PowerShell: use `py -m venv .venv` and `.venv\Scripts\Activate.ps1` instead of the first two commands.

## Step 1 — Check ELM327 connectivity

Park the car, apply the parking brake, and turn the ignition on with the engine off. Close other diagnostic apps, plug the DollaTek adapter into the factory OBD-II connector, and join the adapter's Wi-Fi network on the Mac. Try the common ELM327 Wi-Fi endpoint below, and substitute the address and port from your adapter's instructions if they differ. [DollaTek listing](https://www.amazon.de/dp/B09KN3J6V6) · [Wi-Fi ELM327 connection example](https://www.outilsobdfacile.com/download/help-eobd-facile.pdf)

```sh
gr86diag probe --port socket://192.168.0.10:35000
```

The probe returns `ATI` (adapter identification), `ATRV` (adapter voltage), and `ATDP` (the adapter's current protocol description). It talks only to the adapter. Commands also accept serial device paths, which you can list with `gr86diag ports`. The `--baud` option applies to serial connections. [pySerial socket transport](https://pyserial.readthedocs.io/en/latest/url_handlers.html#socket)

After a repeatable adapter probe, check standard OBD-II communication using the same port. Keep the car parked with ignition on and engine off.

```sh
gr86diag vehicle info --port socket://192.168.0.10:35000
```

The command selects ISO 15765-4 CAN (11-bit identifiers, 500 kbit/s), sends the standard supported-PIDs request `01 00`, and reports the adapter protocol and validated `41 00` replies. TPMS communication requires a separate verified procedure. See [SPEC.md](SPEC.md#standard-obd-ii-transport-check).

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

Best evidence is an authorized Techstream session on the **same model, region, and ECU calibration**, with an independent CAN logger in listen-only mode on the relevant diagnostic path. Confirm that the logger sees both requests and responses, which can be obscured by a gateway. Use a compatible Techstream interface and a separate CAN logger via a suitable diagnostic breakout. A qualified shop can register both banks if the development setup is unavailable.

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
- `gr86diag/transport.py` provides the adapter probe and standard read-only OBD-II check over TCP or serial.
- `gr86diag/trace.py`: offline trace parser and ISO-TP candidate matching.
- `tests/test_core.py`: regression tests.

## References

- Toyota accessory wheel installation (MY22+, TPMS ID entry, 7-character IDs): https://toyotaparts.sparkstoyota.com/install/PTR20-18220-M2inst.pdf
- Toyota GR86 owner's manual, two sets: https://www.carmanualsonline.info/toyota-gr86-2022-owners-manual-in-english/31
- [DollaTek Wi-Fi ELM327-compatible adapter](https://www.amazon.de/dp/B09KN3J6V6)
- [ELM327 datasheet](https://www.elmelectronics.com/wp-content/uploads/2020/05/ELM327DSL.pdf)
- Commercial GR86/BRZ implementation, wheel sets stored in app (not proof of native second-bank protocol): https://dauntlessdevices.com/product/dobd-gr/
