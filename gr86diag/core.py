from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import json, os, re, tempfile

class DiagnosticError(Exception): pass


def sensor_id(value: str) -> str:
    s = value.strip().upper()
    if s.startswith('0X'): s = s[2:]
    if not re.fullmatch(r'(?:[0-9A-F]{7}|0[0-9A-F]{7})', s):
        raise DiagnosticError(f'Expected 7 hexadecimal digits (or leading zero): {value!r}')
    s = s.zfill(8)
    if s in ('00000000', '0FFFFFFF'):
        raise DiagnosticError(f'Reserved/empty ID: {s}')
    return s


def bank(values, *, allow_empty=False):
    if not isinstance(values, (list, tuple)) or len(values) != 4:
        raise DiagnosticError('Exactly four slots are required')
    ids = tuple(None if v is None and allow_empty else sensor_id(str(v)) for v in values)
    present = [v for v in ids if v is not None]
    if len(set(present)) != len(present): raise DiagnosticError('Duplicate IDs within bank')
    return ids

@dataclass(frozen=True)
class State:
    identity: str
    main: tuple
    second: tuple
    active: int
    def __post_init__(self):
        if not self.identity or self.active not in (1,2): raise DiagnosticError('Invalid ECU identity or active bank')
        object.__setattr__(self, 'main', bank(self.main, allow_empty=True))
        object.__setattr__(self, 'second', bank(self.second, allow_empty=True))
    def as_dict(self):
        return dict(identity=self.identity, main=list(self.main), second=list(self.second), active=self.active)
    def selected(self, n):
        if n not in (1,2): raise DiagnosticError('Invalid bank')
        return self.main if n == 1 else self.second


def save_new(path: Path, data):
    """Exclusive create, no accidental overwrite of existing backups."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(data, f, indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())


def atomic_state(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as f:
            json.dump(data,f,indent=2); f.flush(); os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if os.path.exists(name): os.unlink(name)

class MockBackend:
    mode = 'SIMULATION'
    def __init__(self, path): self.path = Path(path)
    def read(self):
        if not self.path.exists():
            return State('MOCK-GR86-NOT-A-REAL-ECU', ('1111111','2222222','3333333','4444444'), (None,)*4, 1)
        return State(**json.loads(self.path.read_text()))
    def register(self, n, ids, expected):
        if self.read() != expected: raise DiagnosticError('State changed before write')
        new = State(expected.identity, ids if n == 1 else expected.main, ids if n == 2 else expected.second, expected.active)
        atomic_state(self.path, new.as_dict())

class RealBackend:
    mode = 'HARDWARE'
    def read(self):
        raise DiagnosticError('GR86 ECU read profile not verified; no CAN request sent')
    def register(self, n, ids, expected):
        raise DiagnosticError('GR86 ECU write profile not verified; no CAN request sent')


def plan(backend, n, values):
    ids = bank(values)
    before = backend.read()
    other = before.selected(3-n)
    if any(v is None for v in other):
        raise DiagnosticError('Other bank not fully known; cannot prove preservation')
    if set(ids) & set(other):
        raise DiagnosticError('New IDs overlap the other bank; check your wheel sets')
    return before, ids


def backup(backend, path, state=None):
    state = state or backend.read()
    save_new(Path(path), dict(schema=1, mode=backend.mode, created_at=datetime.now(timezone.utc).isoformat(), state=state.as_dict()))


def apply(backend, n, ids, before, backup_path):
    if backend.read() != before: raise DiagnosticError('State changed after plan; aborting')
    backup(backend, backup_path, before)
    if before.selected(n) == ids: return before
    try:
        backend.register(n, ids, before)
        after = backend.read()
    except Exception as e:
        raise DiagnosticError(f'Write/readback uncertain; do not retry blindly. Backup: {backup_path}. {e}') from e
    if (after.identity != before.identity or after.selected(n) != ids or
        after.selected(3-n) != before.selected(3-n) or after.active != before.active):
        raise DiagnosticError(f'VERIFICATION FAILED. Do not retry blindly. Backup: {backup_path}')
    return after
