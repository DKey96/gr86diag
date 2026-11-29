# GR86Diag

Read-only diagnostics and TPMS registration development for a 2023 European Toyota GR86 (ZN8). Start with the DollaTek ELM327 Wi-Fi adapter already on hand. The live CLI can test the adapter, request one GR86 TPMS temperature reply, and read standard stored emissions-related fault codes. Registered-ID readback, TPMS DTCs, and registration still need a verified protocol for this ECU. Hardware testing on the owner's car is pending.

## First read with the existing adapter

Download this branch while online. From its root on macOS, Linux or Windows, Python 3.10+ can run the Wi-Fi commands directly. The serial adapter path additionally uses pyserial. For an installed console command use a virtual environment and `python -m pip install -e .`.

Park, set the parking brake, turn the ignition on with the engine off, and leave the working wheels fitted. Plug the adapter into the normal diagnostic connector. Close other OBD applications and join the adapter's Wi-Fi. Use the IP and port printed with the adapter or from its working app configuration. The common example below is unconfirmed for DollaTek ASIN B09KN3J6V6.

```sh
python3 -m gr86diag probe --wifi 192.168.0.10 --tcp-port 35000
python3 -m gr86diag tpms-temperatures --wifi 192.168.0.10 --tcp-port 35000 --out tpms-first-read.json
python3 -m gr86diag powertrain-dtc --wifi 192.168.0.10 --tcp-port 35000
```

On Windows, substitute `py -3` for `python3`. Use a fresh output filename for each observation. The first command reads adapter identification and voltage. The second checks the standard engine CAN endpoint, requests temperature telemetry once, and validates the TPMS response against the GR86 exchange. A valid reply establishes communication with that endpoint on this car. Temperature slots can be unavailable or stale. The third command reports stored emission-related DTCs for responding powertrain modules. The CLI offers no clear-DTC command. No IDs are needed for any of these commands.

If the adapter probe fails, check the Wi-Fi network, endpoint, and competing apps. If the adapter rejects a setup command or the TPMS read times out, retain the exact error, the adapter identity and whether the engine DTC read worked. No response leaves TPMS capability unresolved. A zero-code engine result or a successful TPMS temperature read establishes nothing about ID registration. For an older serial setup, `gr86diag probe --port SERIAL_DEVICE` remains available.

**Evidence for the temperature command.** OBDb has a GR86 model-year-2023 reply to service 21, parameter 16. Its recording has no EU-market or ECU calibration designation. The same model-year support table puts its listed pressure and sensor-ID requests under unsupported commands. The five raw byte slots stay in wire order. A zero byte appears as null. The capture-derived profile and example are attributed to OBDb/Toyota-GR86 and shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). [OBDb MY2023 support table](https://github.com/OBDb/Toyota-GR86/blob/774c3d701cd725bb88fed5ed7be2c5889cefe1af/tests/test_cases/2023/command_support.yaml) · [ELM327 manufacturer datasheet](https://www.elmelectronics.com/wp-content/uploads/2016/07/ELM327DS.pdf) · [Car Scanner Wi-Fi setup](https://www.carscanner.info/wifi/)

## First backup of the IDs actually in the ECU

Use a borrowed or otherwise accessible licensed Toyota GTS+ workstation and a compatible USB VIM, for example a Toyota TD TS3-ETH. Toyota Europe documents the connection. Toyota's North American GR86 wheel-installation procedure (rev. E, April 2023, pp. 9–11) identifies a TPMS Data List for registered IDs and pressures and a separate four-ID registration utility with a set selector. This establishes a service-tool path to try on the European car. Visibility of the inactive bank, precise screen labels, and the target ECU's read and write semantics must be established on that car. [Toyota Europe GTS+ guide](https://www.techdoc-toyota.com/api/diagnostic-tools/resource/td4-assets/diagnostic-tools/software-file/7/GTS%2B%20Independent%20User%20Guide.pdf) · [Toyota GR86 accessory procedure](https://toyotaparts.sparkstoyota.com/install/PTR20-18220-M2inst.pdf)

1. Leave the DollaTek unplugged for the reference session. Select the European vehicle by VIN in GTS+, confirm GR86/ZN8, and record the date, vehicle identification privately, and TPMS ECU part number/software ID where shown.
2. With ignition on and engine off, open **Tire Pressure Monitor → Data List**. Save the readout locally, including the exact registered transmitter IDs, slot labels, selected set/other-set fields if shown, and individual pressures or reception status. Read existing TPMS trouble codes separately if available. Leave registration, initialization and fault clearing alone.
3. Compare the four ECU IDs against **both known sets** locally, retaining leading zeroes. Record separately which quartet matches the fitted wheels and which bank name the ECU actually displayed. If only one quartet appears, label the other set *unobserved*. A missing field supplies no evidence of an empty bank or a one-bank ECU. If separate labeled sets appear, save both, including any explicitly documented empty slots.
4. Save the original before making any changes. Start a new session after ignition OFF then ON and read the same fields again. An OEM export or a legible screenshot of each page is sufficient for the reference. Telemetry JSON, RF-triggered IDs and mock state are different records from an ECU ID backup.

## Seasonal operation and acceptance

The European GR86 handbook describes two sets retained in the vehicle. The Czech handbook is catalogued as 2022; Toyota Europe documents two wheel sets, as does Toyota UK's January 2023 GR86 equipment sheet. The vehicle's own handbook and VIN-matched GTS+ session settle applicability to this individual 2023 car. [Czech GR86 handbook pp. 314–316](https://www.carmanualsonline.info/toyota-86-2022-n%C3%A1vod-na-poullit%C3%AD-in-czech/32) · [Toyota Europe GR86 specifications](https://newsroom.toyota.eu/all-new-toyota-gr86/) · [January 2023 GR86 equipment sheet](https://media.toyota.co.uk/wp-content/uploads/sites/5/pdf/230123M-GR86-Press-Pack.pdf)

Once both sets have been registered, fit the desired wheels and set cold pressures to the vehicle placard. While parked with ignition ON, press the TPMS reset switch **three times within three seconds**. The light illuminates for three seconds, flashes three times, then flashes for about a minute and illuminates. It goes out when the change completes. Allow the individual pressure readings to appear. Holding the switch performs a separate pressure-reference initialization, described on the preceding handbook pages. Follow the VIN-matched service instructions for any extra initialization after registration.

V1 is complete only when both quartets read back across an ignition cycle, the original working quartet still matches the backup, and the car receives current, plausible readings from all four fitted sensors with each set selected after the applicable relearn. Record these results for each set. A service tool displaying only the selected set may need a separately documented inspection of each selection. Seasonally rewriting one set from laptop profiles is a separate owner decision if one-set capacity is actually demonstrated.

## Rehearse registration offline

All sample IDs below are synthetic. Do not use them on the real ECU. `--mock` explicitly opts into simulation and points to a local file, which is created only on apply.

```sh
gr86diag --mock demo.json status
gr86diag --mock demo.json register --bank 2 --ids 5D10A01 5D10A02 5D10A03 5D10A04
gr86diag --mock demo.json register --bank 2 --ids 5D10A01 5D10A02 5D10A03 5D10A04 --apply --backup before.json
# Type REGISTER BANK 2 when prompted.
gr86diag --mock demo.json status
```

A second apply requires a fresh backup filename. The workflow requires the non-target bank to be fully readable, rejects duplicate and overlapping IDs, checks the snapshot again before applying, saves a non-overwriting backup, then verifies both banks, identity and active bank. It deliberately does not retry or automatically roll back after a failed readback. Simulation files are not real backups. The app preserves entered slot order; physical wheel position semantics on GR86 still need validation. Single-process use only (no concurrency guarantee for mock files). Empty slots are represented as null in the mock; actual ECU sentinel values must be confirmed.

## Offline trace inspection

Use single-interface captures with the current offline analyzer. It can combine frames incorrectly in a multi-interface log. Do not post unredacted traces publicly (they may contain VIN, ECU serial, or other vehicle-specific data). Share only required diagnostic exchanges via a trusted private channel. The command below parses `candump -L` or spaced `candump` classic CAN format offline and reconstructs candidate normal/mixed ISO-TP payloads, looking for known sensor ID byte patterns in both endian orders.

```sh
gr86diag analyze-trace registration.log --ids 5D10A01 5D10A02 5D10A03 5D10A04 > hits.json
```

Use actual IDs instead of sample IDs. A match is a lead, not proof of an ECU address, slot semantics, or safe write command. Analyzer does not support all capture formats, CAN FD or arbitrary proprietary ID encodings. No trace replay is included.
