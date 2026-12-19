"""Offline contract tests. No server start, network or writes to research directories."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from labcore.core import CASES, ROOT, load, label, local, seed, sha
from labcore.handoff import QUESTIONS, checked_json, compare
from labcore.lsp import Server
from labcore.verify import exported, parse_axioms
def simulate(req):
    """An independent bounded calculation using the low bit."""
    count=sum(1 for n in range(req["size"]) if (2*n & 1) == 0)
    return dict(schema=1, request_id=req["request_id"], source_sha256=req["source_sha256"],
                method="Check the low bit", enumerated=req["size"], applicable=count,
                histogram={"0":count}, violations=0, first_violation=None)


class CatalogTests(unittest.TestCase):
    def test_cases(self):
        self.assertEqual(set(CASES),set(QUESTIONS))
        for k,v in CASES.items():
            self.assertTrue(seed(k))
            self.assertIn(QUESTIONS[k]["target"],v["theorems"])
            item=load(ROOT/"catalog/contracts.json")[k]
            self.assertEqual(sha(local(ROOT/item["file"]).read_bytes()),item["sha256"])

    def test_safe_paths(self):
        for bad in ["", "../another", "A", ".lab", "a/b","a\n", "a"*49, 1]:
            with self.assertRaises(ValueError):
                label(bad)
        with self.assertRaises(ValueError):
            local(ROOT/".."/"research-lab"/"README.md")
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            link=Path(folder)/"link"
            link.symlink_to(ROOT/"catalog",target_is_directory=True)
            with self.assertRaises(ValueError):
                local(link/"cases.json")


class DiagnosticsTests(unittest.TestCase):
    def test_stale_and_foreign_ignored(self):
        class Example:
            file=ROOT/"examples/demo/Double.lean"
        server=Server(Example())
        server.version=3
        for v,uri in [(1,server.uri),(2,server.uri),(None,server.uri),(3,server.uri+"x")]:
            server.notification("textDocument/publishDiagnostics",
                                dict(version=v,uri=uri,diagnostics=[dict(severity=1)]))
        self.assertEqual(server.publications,0)
        self.assertEqual(server.skipped,3)
        self.assertEqual(server.diagnostics,[])
        server.notification("textDocument/publishDiagnostics",
                            dict(version=3,uri=server.uri,diagnostics=[dict(severity=1)]))
        self.assertEqual(len(server.diagnostics),1)
        server.notification("textDocument/publishDiagnostics",
                            dict(version=3,uri=server.uri,diagnostics=[]))
        self.assertFalse(server.diagnostics)
        server.notification("$/lean/fileProgress",dict(textDocument=dict(uri=server.uri,version=3),
                                                       processing=[dict(kind=2)]))
        self.assertTrue(server.fatal)

    def test_receipt_rejects_unsound_or_ambiguous(self):
        names=["Lab.a","Lab.b"]
        valid="'Lab.a' depends on axioms: [propext, Quot.sound]\n'Lab.b' does not depend on any axioms"
        self.assertEqual(parse_axioms(valid,names)["Lab.b"],[])
        for log in (valid.replace("propext","sorryAx"), valid.replace("propext","Hidden.ax"),
                    valid.replace("propext","Quot.sound"), valid.replace("Lab.a","Lab.b"),
                    valid+"\n"+valid, valid.replace("Lab.a","Lab.c"), "", valid+"\nerror: unexpected"):
            with self.assertRaises(ValueError):
                parse_axioms(log,names)

    def test_incomplete_export(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            x=Path(tmp)/"proof.ndjson"
            x.write_text('{"meta":{"lean":{"version":"v"},"format":{"version":"3.2"}}}\n'
                         '{"in":1,"str":{"pre":0,"str":"A"}}\n{"thm":{"name":1}}\n')
            self.assertEqual(exported(x,"v",["A"])["targets"],["A"])
            for version,expected in [("bad",["A"]),("v",["A","B"]),("v",[])]:
                with self.assertRaises(ValueError):
                    exported(x,version,expected)


class ExchangeTests(unittest.TestCase):
    def packet(self,case):
        return {**QUESTIONS[case],"case":case,"source_sha256":"0"*64,"request_id":"1"*64}

    def test_independent_implementations(self):
        for case,n in [("double",128)]:
            req=self.packet(case)
            report=compare(req,simulate(req))
            self.assertEqual(report["applicable"],n)
            self.assertEqual(report["scope"],"finite-only")

    def test_malformed_or_false_reply(self):
        req=self.packet("double")
        valid=simulate(req)
        for change in [dict(extra="x"),dict(schema=True),dict(source_sha256="a"*64),
                       dict(request_id="x"),dict(violations=1),dict(enumerated=127),
                       dict(applicable=False),dict(method="ok"),dict(histogram={"1":128}),
                       dict(first_violation=[5]),dict(histogram={"0":128.0})]:
            with self.assertRaises(ValueError):
                compare(req,{**valid,**change})

    def test_duplicate_keys_and_size(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            x=Path(tmp)/"response.json"
            for bad in ['[]','null','{"ok":1,"ok":2}','['*1024+']'*1024,' '*16385]:
                x.write_text(bad)
                with self.assertRaises(ValueError):
                    checked_json(x)


if __name__ == "__main__":
    unittest.main()
