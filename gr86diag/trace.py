"""Offline candump trace inspection. No CAN transmission."""
from __future__ import annotations
import re
from dataclasses import dataclass
from .core import bank

CANDUMP_PREFIX = r"^\s*(?:\([^)]*\)\s+)?(?:(?P<interface>\S+)\s+)?"
CAN_ID = r"(?P<can_id>[0-9A-Fa-f]{3}|[0-9A-Fa-f]{8})"
COMPACT_FRAME = re.compile(CANDUMP_PREFIX + CAN_ID + r"#(?P<payload>(?:[0-9A-Fa-f]{2}){1,8})(?:\s|$)")
SPACED_FRAME = re.compile(
    CANDUMP_PREFIX
    + r"(?:(?:RX|TX)\s+[B-]\s+[E-]\s+)?"
    + CAN_ID
    + r"\s+\[(?P<length>\d+)\]\s+(?P<payload>(?:[0-9A-Fa-f]{2}\s*)+)"
)


@dataclass
class Message:
    line: int
    can_id: str
    addressing: str
    payload: bytes
    interface: str | None = None

# Supports candump -L (timestamp can0 123#AABB) and standard spaced output.
def frames(lines):
    for line_number, line in enumerate(lines, 1):
        match = COMPACT_FRAME.match(line)
        if match:
            yield line_number, match["interface"], match["can_id"].upper(), bytes.fromhex(match["payload"])
            continue
        match = SPACED_FRAME.match(line)
        if match:
            payload = bytes.fromhex(match["payload"])
            if len(payload) == int(match["length"]) and len(payload) <= 8:
                yield line_number, match["interface"], match["can_id"].upper(), payload


def reassemble(raw, offset):
    pending={}
    for line, interface, cid, data in raw:
        if len(data)<=offset: continue
        tag=data[0] if offset else None
        key = (interface, cid, tag)
        address='normal' if not offset else f'extended/mixed:{tag:02X}'
        p=data[offset:]; typ=p[0]>>4
        if typ==0:
            pending.pop(key,None); size=p[0]&15
            if 0 < size <= len(p) - 1:
                yield Message(line, cid, address, p[1:1 + size], interface)
        elif typ==1 and len(p)>=2:
            size=((p[0]&15)<<8)|p[1]
            if size>len(p)-2: pending[key]=(line,size,bytearray(p[2:]),1)
            else: pending.pop(key,None)
        elif typ==2 and key in pending:
            start,size,buf,seq=pending[key]
            if p[0]&15 != seq:
                pending.pop(key); continue
            buf.extend(p[1:])
            if len(buf)>=size:
                yield Message(start, cid, address, bytes(buf[:size]), interface)
                pending.pop(key)
            else: pending[key]=(start,size,buf,(seq+1)&15)


def analyze(lines, values):
    ids=bank(values); raw=list(frames(lines))
    hits=[]
    for msg in reassemble(raw,0):
        hits.extend(matches(msg,ids))
    for msg in reassemble(raw,1):
        hits.extend(matches(msg,ids))
    for line, interface, cid, data in raw:
        hits.extend(matches(Message(line, cid, 'raw', data, interface), ids))
    return {'parsed_frames':len(raw),'hits':hits,'note':'Candidates only; matching bytes do not establish bank, command semantics or ECU compatibility.'}


def matches(msg,ids):
    out=[]
    for sid in ids:
        b=bytes.fromhex(sid)
        for endian, needle in [('big',b),('little',b[::-1])]:
            pos=msg.payload.find(needle)
            if pos>=0:
                out.append(
                    {
                        "line": msg.line,
                        "interface": msg.interface,
                        "can_id": msg.can_id,
                        "addressing": msg.addressing,
                        "id": sid,
                        "endian": endian,
                        "offset": pos,
                        "payload": msg.payload.hex(" ").upper(),
                    }
                )
    return out
