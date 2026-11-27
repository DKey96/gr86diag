import tempfile, unittest, json
from pathlib import Path
from gr86diag.core import *
from gr86diag.trace import analyze, reassemble, frames
from gr86diag.cli import main

IDS=['5D10A01','5D10A02','5D10A03','5D10A04']
class Tests(unittest.TestCase):
    def setUp(self):
        self.d=tempfile.TemporaryDirectory(); self.addCleanup(self.d.cleanup)
        self.root=Path(self.d.name); self.b=MockBackend(self.root/'state.json')
    def test_normalize(self): self.assertEqual(sensor_id('5d10a01'),'05D10A01')
    def test_invalid(self):
        for v in ['FFFFFFFF','0000000','FFFFFFF','XYZ','123456']:
            with self.assertRaises(DiagnosticError): sensor_id(v)
    def test_duplicates(self):
        with self.assertRaises(DiagnosticError): bank([IDS[0]]*4)
    def test_other_bank_overlap(self):
        with self.assertRaises(DiagnosticError): plan(self.b,2,['1111111']+IDS[1:])
    def test_dry_run(self):
        plan(self.b,2,IDS); self.assertFalse(self.b.path.exists())
    def test_apply_preserve(self):
        before,ids=plan(self.b,2,IDS); path=self.root/'backup.json'
        after=apply(self.b,2,ids,before,path)
        self.assertEqual(after.main,before.main); self.assertEqual(after.second,ids)
        self.assertEqual(after.active,before.active)
        self.assertEqual(json.loads(path.read_text())['state'],before.as_dict())
    def test_existing_backup(self):
        before,ids=plan(self.b,2,IDS); path=self.root/'backup.json'; path.write_text('existing')
        with self.assertRaises(FileExistsError): apply(self.b,2,ids,before,path)
        self.assertFalse(self.b.path.exists())
    def test_changed_state(self):
        before,ids=plan(self.b,2,IDS); self.b.register(2,ids,before)
        with self.assertRaises(DiagnosticError): apply(self.b,2,ids,before,self.root/'backup.json')
    def test_real_blocked(self):
        with self.assertRaises(DiagnosticError): plan(RealBackend(),2,IDS)
    def test_verification_failure(self):
        class Broken(MockBackend):
            def register(self,n,ids,expected): pass
        b=Broken(self.root/'state.json'); before,ids=plan(b,2,IDS)
        with self.assertRaisesRegex(DiagnosticError,'VERIFICATION FAILED'): apply(b,2,ids,before,self.root/'backup.json')
    def test_trace_multiframe(self):
        log=['(1.0) can0 123#100A2E0105D10A01','(1.1) can0 123#2105D10A02000000']
        r=analyze(log,IDS); self.assertEqual(r['parsed_frames'],2)
        self.assertTrue(any(h['id']=='05D10A02' and h['addressing']=='normal' for h in r['hits']))
    def test_trace_mixed(self):
        log=['can0 123 [8] 2A 05 62 05 D1 0A 01 00']
        r=analyze(log,IDS); self.assertTrue(any(h['addressing']=='extended/mixed:2A' for h in r['hits']))
    def test_trace_bad_sequence(self):
        log=['can0 123 [8] 10 0A 2E 01 05 D1 0A 01','can0 123 [8] 22 05 D1 0A 02 00 00 00']
        self.assertEqual(list(reassemble(list(frames(log)),0)),[])
    def test_cli_real(self): self.assertEqual(main(['status']),2)
if __name__=='__main__': unittest.main()
