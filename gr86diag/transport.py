from __future__ import annotations
import re
import time
from .core import DiagnosticError

OBD_CAN_PROTOCOL = "ISO 15765-4 (CAN 11/500)"


class ELM:
    """ELM327-compatible adapter over a serial port or raw TCP connection."""
    def __init__(self, port, baud=115200):
        try: import serial
        except ImportError as e: raise DiagnosticError('Install pyserial first') from e
        self.serial = serial.serial_for_url(port, baudrate=baud, timeout=0.15, write_timeout=2)
    def __enter__(self): return self
    def __exit__(self,*args): self.serial.close()
    def _command(self, cmd, timeout=4):
        self.serial.write((cmd+'\r').encode('ascii')); self.serial.flush()
        buf = bytearray(); end = time.monotonic()+timeout
        while time.monotonic()<end:
            chunk = self.serial.read(1)
            if chunk == b'>': return buf.decode('ascii',errors='replace').strip()
            buf.extend(chunk)
            if len(buf)>65536: raise DiagnosticError('Oversize adapter response')
        raise DiagnosticError(f'No ELM prompt for {cmd}; check connection / competing apps')
    def probe(self):
        # Standard ELM adapter commands. The probe sends no vehicle requests.
        return {command: self._command(command) for command in ("ATI", "ATRV", "ATDP")}

    def check_obd(self) -> dict[str, str | list[str]]:
        """Check standard OBD-II communication on 11-bit, 500 kbit/s CAN."""
        # Restore standard addressing and select protocol 6 without auto-search.
        # Format replies as diagnostic payloads, with CAN headers suppressed.
        for command in ("ATD", "ATTP6", "ATH0", "ATCAF1"):
            reply = self._command(command)
            if not any(line.strip().upper() == "OK" for line in reply.splitlines()):
                raise DiagnosticError(f"Adapter rejected {command}: {reply!r}")

        reply = self._command("0100")
        responses = []
        for line in reply.splitlines():
            payload = "".join(line.split()).upper()
            if re.fullmatch(r"4100[0-9A-F]{8}", payload):
                responses.append(bytes.fromhex(payload).hex(" ").upper())
        if not responses:
            raise DiagnosticError(f"Expected an OBD-II 41 00 reply with four PID bitmap bytes. Received {reply!r}")

        reply = self._command("ATDP")
        protocol = " ".join(line.strip() for line in reply.splitlines() if line.strip().upper() != "ATDP").strip()
        normalized = "".join(protocol.upper().split()).removeprefix("AUTO,")
        if normalized != "".join(OBD_CAN_PROTOCOL.split()):
            raise DiagnosticError(f"Expected adapter protocol {OBD_CAN_PROTOCOL}. Received {protocol!r}")
        return {"protocol": protocol, "supported_pid_responses": responses}
