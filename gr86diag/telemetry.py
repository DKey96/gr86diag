"""One read-only 2023 GR86 TPMS temperature request using classic CAN.

The captured profile and raw temperature conversion are adapted from OBDb /
Toyota-GR86 (CC BY-SA 4.0), revision 774c3d701cd725bb88fed5ed7be2c5889cefe1af:
https://github.com/OBDb/Toyota-GR86/tree/774c3d701cd725bb88fed5ed7be2c5889cefe1af
https://creativecommons.org/licenses/by-sa/4.0/
The original capture does not identify its market. Slots retain wire order.
Adapter setup follows the Elm Electronics ELM327 data sheet, sections
"Altering Flow Control Messages" and "Using CAN Extended Addresses".
"""

import re

from .core import DiagnosticError


_CAN_SETUP = (
    "ATD",          # Use known adapter defaults; discard any previous app's filters.
    "ATM0",         # Trying the CAN protocol must not save it as a default.
    "ATTP6",        # Classic 11-bit CAN at 500 kbit/s.
    "ATH1",         # Keep headers and ISO-TP framing for reply validation.
    "ATD0",         # Do not print the optional CAN DLC field.
    "ATCAF1",       # Adapter inserts PCI and the target address on transmission.
    # ELM recommends setting the tester address before the protocol becomes
    # active. Extended addressing stays off until after the engine preflight.
    "ATTA2A",
    "ATSH7E0",
    "ATCRA7E8",
)

_TPMS_SETUP = (
    "ATCEA2A",      # Transmit extended-address byte.
    "ATSH750",
    "ATCRA758",
    "ATCFC1",
    "ATFCSH750",
    "ATFCSD2A300000",
    "ATFCSM1",      # Custom extended-address flow control for the second frame.
    "ATST96",
)


def _response_lines(raw, command):
    lines = [line.strip().upper() for line in raw.splitlines() if line.strip()]
    if lines and lines[0] == command:
        return lines[1:]
    return lines


def _configure(elm, command):
    reply = _response_lines(elm.command(command), command)
    if reply != ["OK"]:
        raise DiagnosticError(f"ELM rejected {command}: {reply!r}")


def _verify_can(elm):
    # Establish the protocol using the standard supported-PIDs query before
    # switching to the manufacturer's extended-address TPMS request.
    lines = _response_lines(elm.command("0100"), "0100")
    if lines[:1] == ["SEARCHING..."]:
        lines = lines[1:]
    if len(lines) != 1 or not re.fullmatch(
        r"7E8064100[0-9A-F]{8}(?:[0-9A-F]{2})?", lines[0].replace(" ", "")
    ):
        raise DiagnosticError(f"Missing valid CAN engine response to preflight 0100: {lines!r}")


def _decode_temperatures(raw):
    lines = _response_lines(raw, "2116")
    frames = [line.replace(" ", "") for line in lines]
    if len(frames) != 2:
        raise DiagnosticError(f"Expected two TPMS temperature frames, received {lines!r}")

    # In this extended-address response the first frame supplies five payload
    # bytes (service, local identifier and three values), the second supplies two.
    if not re.fullmatch(r"7582A10076116[0-9A-F]{6}", frames[0]):
        raise DiagnosticError(f"Unexpected TPMS temperature first frame: {lines[0]!r}")
    if not re.fullmatch(r"7582A21[0-9A-F]{12}", frames[1]):
        raise DiagnosticError(f"Unexpected TPMS temperature continuation: {lines[1]!r}")

    values = bytes.fromhex(frames[0][-6:] + frames[1][7:11])
    return {
        "raw_slot_hex": [f"{value:02X}" for value in values],
        "slot_temperatures_c": [value - 40 if value else None for value in values],
        "raw_response": raw,
    }


def read_temperatures(elm):
    """Return a single temperature reply, including five unassigned wire slots.

    The probe only requests local identifier 0x16. It neither reads sensor IDs
    nor confirms pressure reception, wheel position, or the selected wheel set.
    """
    try:
        for command in _CAN_SETUP:
            _configure(elm, command)
        _verify_can(elm)
        for command in _TPMS_SETUP:
            _configure(elm, command)
        result = _decode_temperatures(elm.command("2116"))
    except Exception as original:
        try:
            _configure(elm, "ATD")
        except Exception as cleanup:
            raise DiagnosticError(
                f"{original}. Could not reset adapter settings: {cleanup}"
            ) from original
        raise
    _configure(elm, "ATD")
    return result
