from __future__ import annotations
import argparse, json, sys
from pathlib import Path
from .core import DiagnosticError, MockBackend, RealBackend, plan, apply, backup
from .transport import ELM
from .trace import analyze

def main(argv=None):
    p=argparse.ArgumentParser(description='GR86 TPMS diagnostic toolkit; real ECU read/write NOT enabled')
    p.add_argument('--mock', type=Path, help='Explicitly simulate using a local JSON state file')
    sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('ports',help='List serial ports')
    pr=sub.add_parser('probe',help='Read adapter identity/voltage only, no ECU command')
    pr.add_argument('--port',required=True); pr.add_argument('--baud',type=int,default=115200)
    sub.add_parser('status',help='Read both banks (mock only)')
    bk=sub.add_parser('backup'); bk.add_argument('--out',required=True,type=Path)
    rg=sub.add_parser('register',help='Plan or simulate registration; defaults to dry run')
    rg.add_argument('--bank',type=int,choices=[1,2],default=2); rg.add_argument('--ids',nargs=4,required=True)
    rg.add_argument('--apply',action='store_true'); rg.add_argument('--backup',type=Path)
    tr=sub.add_parser('analyze-trace',help='Offline inspection of candump text log')
    tr.add_argument('file',type=Path); tr.add_argument('--ids',nargs=4,required=True)
    a=p.parse_args(argv)
    def show(obj): print(json.dumps(obj,indent=2))
    try:
        if a.cmd=='ports':
            from serial.tools.list_ports import comports
            show([{'port':x.device,'description':x.description} for x in comports()]); return 0
        if a.cmd=='probe':
            if a.mock: raise DiagnosticError('Do not combine --mock with probe')
            with ELM(a.port,a.baud) as elm: show(elm.probe())
            return 0
        if a.cmd=='analyze-trace':
            with a.file.open() as f: result=analyze(f,a.ids)
            show(result); return 0 if result['parsed_frames'] else 2
        b=MockBackend(a.mock) if a.mock else RealBackend()
        if a.cmd=='status': show({'mode':b.mode,'state':b.read().as_dict()})
        elif a.cmd=='backup': backup(b,a.out); show({'mode':b.mode,'backup':str(a.out)})
        elif a.cmd=='register':
            before,ids=plan(b,a.bank,a.ids)
            show({'mode':b.mode,'target_bank':a.bank,'before':before.as_dict(),'requested_ids':ids,'apply':a.apply})
            if not a.apply: return 0
            if not a.backup: raise DiagnosticError('--backup is mandatory for --apply')
            if not sys.stdin.isatty(): raise DiagnosticError('Interactive confirmation required')
            expected=f'REGISTER BANK {a.bank}'
            if input(f'Type {expected} to continue: ')!=expected: raise DiagnosticError('Cancelled')
            after=apply(b,a.bank,ids,before,a.backup)
            show({'mode':b.mode,'verified':True,'state':after.as_dict()})
        return 0
    except (DiagnosticError,OSError,ValueError,ImportError,EOFError,TypeError) as e:
        print(f'ERROR: {e}',file=sys.stderr); return 2
    except KeyboardInterrupt:
        print('Interrupted. If a write was attempted, inspect state before retrying.',file=sys.stderr); return 130
