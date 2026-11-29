"""Read stored emissions DTCs with an ELM327 on classic 11-bit, 500 kbit/s CAN.

The framing and CAN Mode 03 count byte follow Elm Electronics' ELM327DSH
datasheet ("Interpreting Trouble Codes" and "Multiline Responses").
"""

import re

from .core import DiagnosticError


_CONFIG = ("ATM0", "ATTP6", "ATSH7DF", "ATCAF1", "ATCFC1", "ATH1", "ATD0", "ATS1")
_FRAME = re.compile(r"(7E[89A-F])\s+([0-9A-F]{2}(?:\s+[0-9A-F]{2}){0,7})")


def _lines(reply, command):
    lines = [line.strip().upper() for line in reply.splitlines() if line.strip()]
    if lines and lines[0].replace(" ", "") == command:
        lines.pop(0)
    return lines


def _configure(elm, command):
    reply = _lines(elm.command(command), command)
    if reply != ["OK"]:
        raise DiagnosticError(f"Adapter rejected {command}: {reply!r}")


def _payload(frames):
    first = frames[0]
    if first[0] >> 4 == 0:
        size = first[0]
        if len(frames) != 1 or not 1 <= size < len(first):
            raise DiagnosticError("Invalid or repeated single-frame reply")
        return first[1:1 + size]

    if first[0] >> 4 != 1 or len(first) != 8:
        raise DiagnosticError("Expected an ISO-TP first frame")
    size = ((first[0] & 15) << 8) | first[1]
    if size < 8 or size > 512:
        raise DiagnosticError(f"Invalid Mode 03 multi-frame length {size}")
    payload = bytearray(first[2:])
    for number, frame in enumerate(frames[1:], 1):
        remaining = size - len(payload)
        if remaining <= 0 or frame[0] != 0x20 | (number & 15):
            raise DiagnosticError("Unexpected ISO-TP consecutive frame or sequence number")
        required = min(remaining, 7)
        if len(frame) - 1 < required:
            raise DiagnosticError("Short ISO-TP consecutive frame")
        payload.extend(frame[1:1 + required])
    if len(payload) != size:
        raise DiagnosticError("Incomplete ISO-TP multi-frame reply")
    return payload


def _codes(payload):
    if payload[0] == 0x7F:
        raise DiagnosticError(f"Negative diagnostic response {payload.hex(' ').upper()}")
    if len(payload) < 2 or payload[0] != 0x43:
        raise DiagnosticError("Expected a positive Mode 03 response and a DTC count")
    if len(payload) != 2 + 2 * payload[1]:
        raise DiagnosticError("Mode 03 DTC count and payload length disagree")
    codes = []
    for offset in range(2, len(payload), 2):
        high, low = payload[offset:offset + 2]
        if high == low == 0:
            raise DiagnosticError("Empty DTC inside the declared list")
        codes.append(f"{'PCBU'[high >> 6]}{(high >> 4) & 3}{high & 15:X}{low:02X}")
    return codes


def read_powertrain_dtcs(elm) -> dict[str, list[str]]:
    """Return confirmed stored DTCs per responding ECU, using a dedicated ELM session."""
    _configure(elm, "ATD")
    try:
        # M0 with TP6 selects the protocol without saving it in the adapter.
        for command in _CONFIG:
            _configure(elm, command)
        response = elm.command("03")
    except Exception as exc:
        try:
            _configure(elm, "ATD")
        except (OSError, DiagnosticError) as cleanup:
            raise DiagnosticError(f"{exc}. Could not reset adapter settings: {cleanup}") from exc
        raise
    _configure(elm, "ATD")

    groups = {}
    for line in _lines(response, "03"):
        if line == "SEARCHING...":
            continue
        match = _FRAME.fullmatch(line)
        if not match:
            raise DiagnosticError(f"Mode 03 returned an error or unsupported line: {line!r}")
        groups.setdefault(match[1], []).append(bytes.fromhex(match[2]))
    if not groups:
        raise DiagnosticError("Mode 03 returned no ECU replies")
    result = {}
    for address, frames in groups.items():
        try:
            result[address] = _codes(_payload(frames))
        except DiagnosticError as exc:
            raise DiagnosticError(f"ECU {address}: {exc}") from exc
    return result
