# GR86Diag development specification

Reviewed 27 November 2026.

## 1. Objective and target vehicle

Build a standalone Python CLI that uses the owner's DollaTek Wi-Fi ELM327-compatible adapter (ASIN `B09KN3J6V6`) to read both factory TPMS wheel sets and register four known sensor IDs in a verified target set on a **2023 European-spec Toyota GR86 Premium (ZN8)**. The tool should preserve the other set and leave factory seasonal switching and tire-pressure warnings operational.

The owner has an Apple Silicon MacBook, original Toyota winter wheels with OEM sensors, and Motec Ultralight summer wheels with CUB sensors. The four winter IDs are already known. The summer IDs are believed to be registered. The reported overwrite and the contents of each set must be checked on the car before planning any change.

| Factory set | Intended contents |
| --- | --- |
| Main (set 1) | Four summer sensor IDs |
| Second (set 2) | Four original winter sensor IDs |

Toyota's European-market GR86 owner documentation describes storing two sets and selecting between them with the physical TPMS reset switch. The exact diagnostic route, whether both sets can be read, and what the registration utility changes remain unverified for the target ECU. Confirm the owner procedure against the manual for the target vehicle. [Toyota GR86 owner’s manual, German edition](https://www.carmanualsonline.info/toyota-gr86-2022-betriebsanleitungen-in-german/33)

Normal operation should use the existing ELM327-compatible adapter and Mac. Toyota service tooling and independent capture hardware may be needed once to establish the protocol or recover a changed configuration. RF sensor ID discovery is outside the first milestone because the winter IDs are known. Vehicle-specific code is scoped to the GR86 (ZN8) and second-generation BRZ (ZD8). The BRZ and additional GR86 markets, model years, and ECU variants require separate validation.

## 2. Reviewed software baseline

GitHub `main` was at `c3a5b3c3f3e05d45d0f8356bf3caf92679d82ceb` for the review. Version `0.1.0` installed in an isolated Python 3.14.6 environment, the installed CLI launched, and all 14 existing unit tests passed. The real adapter probe uses a serial device. TPMS state, backup, registration planning, and readback are simulated. The real TPMS backend rejects ECU reads and writes. The review did not use physical hardware. [Reviewed commit](https://github.com/DKey96/gr86diag/tree/c3a5b3c3f3e05d45d0f8356bf3caf92679d82ceb)

The offline trace analyzer reconstructs candidate ISO-TP messages and searches for known IDs. Reassembly now keeps the capture interface, CAN identifier, and applicable address byte together. Synthetic tests verify that frames on different interfaces stay separate, including interleaved messages with the same CAN ID. The analyzer reports the interface for each hit when the log supplies one. Treat byte-pattern hits as research leads and corroborate them against complete exchanges.

The repository assessment can run alongside the first hardware milestone. Confirm clean installation and tests, establish linting, formatting, and CI, and track protocol evidence in `PROTOCOL.md` and progress in `ROADMAP.md`. Prioritize work needed for the two milestones over structural refactors.

## 3. First milestone — repeatable ELM327 probe on the Mac

Prove adapter-only communication on the owner's Apple Silicon Mac before starting vehicle diagnostics. Join the DollaTek adapter's Wi-Fi network and connect to its raw TCP endpoint with `--port socket://HOST:PORT`. Try `192.168.0.10:35000` as the common Wi-Fi ELM327 endpoint and confirm the actual address and port for the unit. Record the macOS version, adapter identification, and endpoint. Serial device paths are also supported. [DollaTek listing](https://www.amazon.de/dp/B09KN3J6V6) · [Wi-Fi ELM327 connection example](https://www.outilsobdfacile.com/download/help-eobd-facile.pdf) · [pySerial socket transport](https://pyserial.readthedocs.io/en/latest/url_handlers.html#socket)

The probe passes when the CLI obtains valid adapter identification and a parseable, plausible adapter voltage reading on initial connection and after closing and reopening the connection. Test recovery after a Wi-Fi disconnect. Use the standard ELM `ATI`, `ATRV`, and `ATDP` commands. Record an explicit failure if the endpoint opens but returns no valid response. Treat the configured protocol description as adapter metadata until vehicle communication is demonstrated. [ELM327 datasheet](https://www.elmelectronics.com/wp-content/uploads/2020/05/ELM327DSL.pdf)

## 4. Second milestone — verified readback of both TPMS sets

### Standard OBD-II transport check

After the adapter-only probe passes, run `gr86diag vehicle info --port socket://HOST:PORT` with the ELM327 adapter on the factory diagnostic connector and the vehicle parked, ignition on, engine off. The expected standard OBD-II transport on the second-generation GR86 (ZN8) and BRZ (ZD8) is **ISO 15765-4 CAN with 11-bit identifiers at 500 kbit/s** on the high-speed CAN pair (pins 6 and 14). ELM327 identifies this as protocol `6`. The GR86 field report and ZD8 profile support this configuration. Confirmation on the owner's EU 2023 car is pending. The CLI's `--baud` applies to serial connections. [GR86 adapter report](https://racechrono.com/forum/d/2381-2381) · [BRZ ZD8 profile](https://github.com/steveEcode/obd_brz_gauge/blob/main/docs/VEHICLES.en.md) · [OBDLink programming manual](https://www.scantool.net/scantool/downloads/682/obdlink_frpm_f.pdf#page=34)

`vehicle info` initializes the adapter for protocol `6` and sends a single standard vehicle request, mode `01` PID `00` (supported PIDs). It requires a positive `41 00` reply with a four-byte bitmap and an `ATDP` report matching CAN 11/500. It returns the reported protocol and validated replies as JSON. The result verifies standard OBD-II communication. Vehicle and TPMS ECU identification and TPMS bank access require separate checks. [ELM327 datasheet](https://www.elmelectronics.com/wp-content/uploads/2020/05/ELM327DSL.pdf)

### TPMS bank readback

Keep **all live TPMS registration disabled through this milestone**. Establish the route to the relevant ECU. Match the ECU part number, identification, and calibration or software variant where available against the supported profile. Use an allowlist of documented read-only requests that are appropriate for that profile.

On the actual EU 2023 GR86, the CLI must acquire two independent, consistent snapshots. Each snapshot must include the following fields.

- The four slots in the main set and all four slots in the second set.
- The current active set.
- The ECU identity and available variant information.
- Explicitly confirmed empty slots, distinguished from unsupported reads, communication failures, and invalid data.

Cross-check both sets against the applicable Toyota diagnostic utility or equivalent independent evidence for the target car. A manufacturer display that only shows the active set may serve as a reference if the verified factory procedure allows each set to be inspected independently and its side effects are documented. Record what was observed for each set. Known winter IDs, a successful standard OBD-II query, or matching bytes in a trace are insufficient to verify the contents of either set.

If the inactive set or active-set indicator cannot be verified, record the specific blocker and leave live registration disabled. Preserve any demonstrated read-only capability. Record available pressures, temperatures, and sensor status where supported, with units and freshness when known. These fields can be developed separately from the both-set configuration readback.

## 5. Protocol evidence and decision to proceed

Research can start alongside the Mac probe. Start with Toyota Europe service documentation for the target vehicle. Use Subaru service material, open-source implementations, and commercial tooling as leads. Check license compatibility before adapting code. Keep every finding tied to its source, market, ECU variant, and verification status. Use the labels `documented`, `observed in capture`, `verified on target hardware`, `hypothesis`, and `unknown` as applicable. [Toyota Europe TechDoc](https://www.toyota-tech.eu/get-familiar) · [OBDLink developer documentation](https://www.obdlink.com/developers/)

Prioritize evidence for ECU routing and addressing, diagnostic session requirements, ID encoding and reserved values, slot semantics, active-set behavior, readback, and persistent storage. Establish those facts on the target profile before generalizing. Any supported write also requires evidence for target-set selection, the complete registration sequence, side effects, acknowledgement and pending responses, timing limits, and persistence.

OBDb includes a 2023 GR86 response fixture for tire-temperature telemetry. It records request `21 16` on CAN ID `0x750`, response ID `0x758`, and extended address `0x2A`. Its 2023 support report lists two pressure requests as unsupported. Its default signal set also describes a four-sensor ID read, which the 2024 support report lists as unsupported. Use these as leads for independent read-only validation on the target car. Access to both factory banks and the registration operation remain unverified. `vehicle info` uses only standard OBD-II. [OBDb 2023 support report](https://github.com/OBDb/Toyota-GR86/blob/774c3d701cd725bb88fed5ed7be2c5889cefe1af/tests/test_cases/2023/command_support.yaml) · [Signal set](https://github.com/OBDb/Toyota-GR86/blob/774c3d701cd725bb88fed5ed7be2c5889cefe1af/signalsets/v3/default.json) · [2024 support report](https://github.com/OBDb/Toyota-GR86/blob/774c3d701cd725bb88fed5ed7be2c5889cefe1af/tests/test_cases/2024/command_support.yaml)

The ft86 Gen 2 notes describe limited visibility of internal CAN broadcasts at the factory diagnostic port and separate DCM and ASC connections for passive telemetry, with availability and signal coverage varying by market and connection. Use the factory port for the standard OBD-II check. Qualify any passive capture against the traffic it is meant to observe. [ft86 Gen 2 CAN notes](https://github.com/timurrrr/ft86/blob/main/can_bus/gen2.md#connections)

If documentation and existing captures leave a material gap, use an authorized Toyota diagnostic session on a matching vehicle and ECU. Use an independent listen-only capture path, and verify that it can observe both requests and responses on the relevant diagnostic path. Keep the first session read-only until both milestones pass. Further OEM registration evidence can come from a suitable existing recording or from a separately authorized service session after the milestones. If the required evidence remains unavailable, record the blocker and keep live registration disabled. [Baseline capture and evidence plan](https://github.com/DKey96/gr86diag/blob/c3a5b3c3f3e05d45d0f8356bf3caf92679d82ceb/README.md#step-3-obtain-a-verified-gr86-protocol)

Record that each of the following prerequisites has been met before enabling a GR86Diag write.

1. Both hardware milestones passed on the target setup.
2. The exact ECU profile and intended target-set operation are supported by documented or captured evidence applicable to that ECU. The verified workflow preserves the other set. Any expected active-set change is documented.
3. A service recovery procedure is available if the operation is interrupted or a bank cannot be verified. The operator has the original IDs and a readable backup.
4. The implementation has passed offline tests for timeouts, partial communication, negative and pending responses, stale plans, failed backup creation, reconnects, and uncertain commit outcomes.

Authorize live writes only for ECU profiles and target sets that satisfy these prerequisites. Bank 2 is the initial target. Apply the same qualification to bank 1 before offering it. If an OEM procedure resolves the owner's immediate wheel-set issue during development, record that outcome separately from qualification of GR86Diag's own write path.

## 6. Registration, verification, and recovery

1. Confirm vehicle and ECU identity, a stable connection, exclusive diagnostic access, ignition state, and voltage within the applicable service requirements. Have the vehicle parked with the parking brake applied. Follow the target procedure for engine state and battery support.
2. Read both banks and the active set. Validate exactly four requested IDs using the verified profile's format, reserved values, and slot rules. Make the target bank explicit and show the expected changes.
3. Generate a registration plan bound to the ECU identity, current snapshot, target bank, and requested IDs. Dry-run may use verified read-only diagnostics and must produce no persistent ECU changes.
4. For apply, obtain explicit interactive confirmation of the specific plan, re-read the configuration and operating conditions, and abort if they differ materially from the plan. Save and validate a durable, non-overwriting backup before the first persistent operation.
5. Execute the verified operation once. Read back both banks and the active set. Compare the target with the requested IDs and the other bank with the pre-write snapshot, including confirmed empty slots and verified ordering rules. Verify the ECU identity and any documented active-set effects.
6. Report immediate readback and post-ignition-cycle persistence separately. A positive acknowledgement is insufficient to report a successful registration.

Include the ECU and vehicle identifiers available to the profile, active set, both sets, timestamp, and format version in the backup. Keep it private. A backup records the original configuration for recovery and serves as the reference for the bank that should be preserved.

If communication drops after transmission, the operator interrupts the operation, or verification cannot determine the resulting state, report **outcome unknown** and include the backup path. After reconnecting, use only verified reads to establish a fresh snapshot. Report any confirmed mismatch explicitly. Never automatically retry or roll back a write. If fresh readback cannot confirm both sets, follow the documented service recovery path and keep further writes blocked until the state is established.

## 7. Architecture and CLI

Keep connectivity, adapter behavior, diagnostic framing, vehicle profiles, TPMS operations, and file handling independently testable. A transport carries bytes over TCP or a serial device path, including Bluetooth when the operating system exposes a serial device. The ELM layer handles initialization, capability checks, response framing, timeouts, and reconnect behavior. The diagnostic layer owns verified addressing and message assembly. A scoped vehicle profile defines ECU identification and verified operations. The TPMS service owns the plan, backup, apply, and verification workflow. Preserve a mock backend for offline development.

Use typed interfaces at those boundaries and retain the existing package layout where practical. Introduce modules as the implementation needs them.

### Proposed CLI commands

```text
gr86diag ports
gr86diag probe --port socket://192.168.0.10:35000
gr86diag vehicle info --port socket://192.168.0.10:35000
gr86diag ecu list
gr86diag tpms status
gr86diag tpms read --bank all
gr86diag tpms backup --out backup.json
gr86diag tpms register --bank 2 --ids ID1 ID2 ID3 ID4 --dry-run --plan-out plan.json
gr86diag tpms register --plan plan.json --apply --backup backup.json
gr86diag tpms verify --against backup.json --plan plan.json
gr86diag tpms live
gr86diag trace capture
gr86diag trace analyze
```

Define `verify --against` with a registration plan to compare the target bank with the requested IDs, the preserved bank with the pre-write backup, and identity and active-set effects with the plan. It performs only reads and can be run after an ignition cycle. Limit `ecu list` to verified discovery. Offer `trace capture` only when the adapter, firmware, and bus setup support verified passive capture. Provide human-readable output and machine-readable JSON for results and errors.

## 8. Testing, safety, and trace handling

- Run adapter and ECU simulations and captured-trace regressions before hardware testing. Include the cross-interface ISO-TP case, malformed or incomplete traffic, known empty slots, and partial readback. Verify that uncertain outcomes never trigger an automatic second write.
- Require exact profile matching and verified service prerequisites for persistent operations. Keep unverified commands, guessed identifiers, indiscriminate ECU probing, and service fuzzing outside live operation.
- Keep TPMS and its warnings enabled. Perform interactive diagnostics with the vehicle parked. If the owner's manual requires normal driving for sensor recognition, complete that check with the diagnostic CLI disconnected.
- Capture the request and response direction where available, timestamps, interface, raw frames, and parsed results for protocol evidence. Keep raw logs and backups local by default. Before sharing, redact VINs, real sensor IDs, ECU serials, and other identifying fields in both raw payloads and decoded output. Use synthetic or sanitized fixtures in the repository.
- Track test evidence as unit-tested, verified with recorded traffic, or verified on physical hardware. Record unverified or blocked behavior explicitly.

## 9. Definition of done

The first two milestones are complete when the owner's Mac repeatedly communicates with the ELM327-compatible adapter and the CLI can independently verify both TPMS sets and the active set on the target car. Record these results before any live TPMS write.

Complete the following checks to qualify native registration with GR86Diag.

1. Connect on the owner's Mac using the existing DollaTek Wi-Fi adapter and identify the supported EU GR86 ECU.
2. Read and back up both banks, then write the four original winter IDs to the second bank after confirmation.
3. Verify the second bank against the registration plan and the four summer IDs in the main bank against the pre-write snapshot. Repeat verification after an ignition cycle using the applicable service procedure.
4. Demonstrate factory-button switching in both directions. With each wheel set installed, confirm the car receives all four sensors and the TPMS warning system behaves normally per the owner's manual. If only one wheel set is available, record successful storage verification and leave the other set's functional check pending.

Software-based switching, broader live telemetry, manufacturer-specific DTCs and freeze frames, VVT and oil-control diagnostics, ABS and stability-control diagnostics, exports, and a desktop GUI can follow after the primary milestone. Software-based switching requires its own verified operation.
