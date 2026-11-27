"""Offline candump trace inspection. No CAN transmission."""
from __future__ import annotations
import re
from dataclasses import dataclass
from .core import bank

@dataclass
class Message:
    line: int
    can_id: str
    addressing: str
    payload: bytes

# Supports candump -L (timestamp can0 123#AABB) and standard spaced output.
def frames(lines):
    for i,line in enumerate(lines,1):
        m = re.search(r'\b([0-9A-Fa-f]{3}|[0-9A-Fa-f]{8})#([0-9A-Fa-f]{2,16})(?:\s|$)',line)
        if m:
            try: yield i,m[1].upper(),bytes.fromhex(m[2])
            except ValueError: pass
            continue
        m = re.search(r'\b([0-9A-Fa-f]{3}|[0-9A-Fa-f]{8})\s+\[(\d+)\]\s+((?:[0-9A-Fa-f]{2}\s*)+)',line)
        if m:
            data=bytes.fromhex(m[3]);
            if len(data)==int(m[2]) and len(data)<=8: yield i,m[1].upper(),data


def reassemble(raw, offset):
    pending={}
    for line,cid,data in raw:
        if len(data)<=offset: continue
        tag=data[0] if offset else None
        key=(cid,tag)
        address='normal' if not offset else f'extended/mixed:{tag:02X}'
        p=data[offset:]; typ=p[0]>>4
        if typ==0:
            pending.pop(key,None); size=p[0]&15
            if 0<size<=len(p)-1: yield Message(line,cid,address,p[1:1+size])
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
                yield Message(start,cid,address,bytes(buf[:size])); pending.pop(key)
            else: pending[key]=(start,size,buf,(seq+1)&15)


def analyze(lines, values):
    ids=bank(values); raw=list(frames(lines))
    hits=[]
    for msg in reassemble(raw,0):
        hits.extend(matches(msg,ids))
    for msg in reassemble(raw,1):
        hits.extend(matches(msg,ids))
    for line,cid,data in raw:
        hits.extend(matches(Message(line,cid,'raw',data),ids))
    return {'parsed_frames':len(raw),'hits':hits,'note':'Candidates only; matching bytes do not establish bank, command semantics or ECU compatibility.'}


def matches(msg,ids):
    out=[]
    for sid in ids:
        b=bytes.fromhex(sid)
        for endian, needle in [('big',b),('little',b[::-1])]:
            pos=msg.payload.find(needle)
            if pos>=0:
                out.append(dict(line=msg.line,can_id=msg.can_id,addressing=msg.addressing,id=sid,endian=endian,offset=pos,payload=msg.payload.hex(' ').upper()))
    return out
