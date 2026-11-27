from __future__ import annotations
import time
from .core import DiagnosticError

class ELM:
    """Serial ELM/STN adapter. Only fixed, adapter-local probe commands exposed."""
    def __init__(self, port, baud=115200):
        try: import serial
        except ImportError as e: raise DiagnosticError('Install pyserial first') from e
        self.serial = serial.Serial(port, baudrate=baud, timeout=.15, write_timeout=2)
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
        # All commands below operate on the adapter, not the ECU.
        result = {}
        for cmd in ('ATI','STI','ATRV','ATDP'):
            result[cmd] = self._command(cmd)
        return result
