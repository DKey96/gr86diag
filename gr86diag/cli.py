from __future__ import annotations
import argparse, json, sys
from datetime import datetime, timezone
from pathlib import Path
from .core import DiagnosticError, MockBackend, RealBackend, plan, apply, backup, save_new
from .transport import ELM
from .trace import analyze

def main(argv=None):
    p=argparse.ArgumentParser(description='GR86 read-only diagnostics and offline TPMS registration simulator')
    p.add_argument('--mock', type=Path, help='Explicitly simulate using a local JSON state file')
    sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('ports',help='List serial ports')
    pr=sub.add_parser('probe',help='Read adapter identity/voltage only, no ECU command')
    transport = pr.add_mutually_exclusive_group(required=True)
    transport.add_argument('--port', help='Serial device')
    transport.add_argument('--wifi', metavar='IP', help='Wi-Fi adapter IP address')
    pr.add_argument('--baud', type=int, default=115200)
    tp = sub.add_parser('tpms-temperatures', help='Read TPMS temperature telemetry over Wi-Fi')
    dtc = sub.add_parser('powertrain-dtc', help='Read stored emission-related OBD trouble codes over Wi-Fi')
    for cmd in (tp, dtc):
        cmd.add_argument('--wifi', required=True, metavar='IP', help='Wi-Fi adapter IP address')
        cmd.add_argument('--out', type=Path, help='Save this observation to a new JSON file')
    for cmd in (pr, tp, dtc):
        cmd.add_argument('--tcp-port', type=int, help='Wi-Fi adapter TCP port (default 35000)')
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
        if a.cmd in ('probe', 'tpms-temperatures', 'powertrain-dtc'):
            if a.mock:
                raise DiagnosticError('Do not combine --mock with a live adapter command')
            if a.cmd == 'probe' and a.port:
                if a.tcp_port is not None:
                    raise DiagnosticError('--tcp-port requires --wifi')
                with ELM(a.port, a.baud) as elm:
                    show(elm.probe())
                return 0
            from .wifi import WifiELM
            with WifiELM(a.wifi, a.tcp_port if a.tcp_port is not None else 35000) as elm:
                if a.cmd == 'probe':
                    show(elm.probe())
                    return 0
                if a.cmd == 'tpms-temperatures':
                    from .telemetry import read_temperatures
                    data = read_temperatures(elm)
                else:
                    from .obd import read_powertrain_dtcs
                    data = read_powertrain_dtcs(elm)
            observation = {
                'operation': a.cmd,
                'observed_at': datetime.now(timezone.utc).isoformat(),
                'result': data,
            }
            if a.out:
                save_new(a.out, observation)
            show(observation)
            return 0
        if a.cmd=='analyze-trace':
            with a.file.open() as f: result=analyze(f,a.ids)
            show(result); return 0 if result['parsed_frames'] else 2
        b=MockBackend(a.mock) if a.mock else RealBackend()
        if a.cmd=='status': show({'mode':b.mode,'state':b.read().as_dict()})
        elif a.cmd=='backup': backup(b,a.out); show({'mode':b.mode,'backup':str(a.out)})
        elif a.cmd=='register':
            before,ids=plan(b,a.bank,a.ids)
            rows = [
                {'slot': i, 'current': old, 'proposed': new}
                for i, (old, new) in enumerate(zip(before.selected(a.bank), ids), start=1)
            ]
            show({'mode':b.mode,'target_bank':a.bank,'before':before.as_dict(),'requested_ids':ids,
                  'slot_changes': rows,'apply':a.apply})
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
