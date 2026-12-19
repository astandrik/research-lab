"""Admission, history, and routing tests. Temporary record stores never enter user history."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from labcore import ledger
from labcore.core import ROOT, RUNTIMES, load, sha
from labcore.standalone import declaration, guard, pinned, portable


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.dest=Path(temp.name)/"entries"
        settings=patch.multiple(ledger,PERSONAL=self.dest,SEED=Path(temp.name)/"seed")
        settings.start()
        self.addCleanup(settings.stop)
        self.entry=ledger.note("counter","Retest the obstacle","Witness 37 fails","Only k < 8",
                               "Check k=8","Trial 01","proof","negative")

    def test_write_reuse_correct_history(self):
        item=ledger.publish(self.entry,self.dest)
        self.assertTrue(item["created"])
        self.assertFalse(ledger.publish(self.entry,self.dest)["created"])
        self.assertEqual(ledger.lookup("witness",track="counter")[0]["id"],item["id"])
        self.assertEqual(ledger.lookup("witness",track="other"),[])
        self.assertEqual(ledger.lookup("witness",kind="hypothesis"),[])
        self.assertEqual(ledger.lookup("lemma"),[])
        correction={**self.entry,"finding":"Wrong premise","replaces":item["id"]}
        newer=ledger.publish(correction,self.dest)
        self.assertEqual(ledger.lookup()[0]["id"],newer["id"])
        self.assertEqual(len(ledger.lookup(history=True)),2)
        with self.assertRaises(ValueError):
            ledger.publish({**correction,"track":"other"},self.dest)

    def test_revision_chain_by_id_preserves_every_version(self):
        original=ledger.publish(self.entry,self.dest)["id"]
        first=dict(self.entry,replaces=original,finding="Scope narrowed")
        middle=ledger.publish(first,self.dest)["id"]
        latest=ledger.publish(dict(first,replaces=middle,finding="Exact condition"),self.dest)["id"]
        for ref in (original,middle,latest):
            self.assertEqual([r["id"] for r in ledger.lookup(ref,history=True)],[latest,middle,original])
        self.assertEqual(ledger.lookup(original,track="other",history=True),[])
        self.assertEqual(ledger.lookup(middle,history=True,limit=1)[0]["id"],latest)
        self.assertFalse(ledger.publish(first,self.dest)["created"])
        with self.assertRaises(ValueError):
            ledger.publish(dict(first,finding="Competing edit"),self.dest)
        self.assertEqual([r["id"] for r in ledger.lookup()],[latest])

    def test_competing_corrections_have_one_winner(self):
        original=ledger.publish(self.entry,self.dest)["id"]
        def correct(i):
            try:
                return ledger.publish(dict(self.entry,replaces=original,finding=f"Edit {i}"),self.dest)["id"]
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            winners=[r for r in pool.map(correct,range(8)) if r]
        self.assertEqual(len(winners),1)
        self.assertEqual([r["id"] for r in ledger.lookup()],winners)
        self.assertEqual(len(ledger.lookup(history=True)),2)

    def test_same_revision_is_idempotent_and_proof_receipts_are_immutable(self):
        original=ledger.publish(self.entry,self.dest)["id"]
        correction=dict(self.entry,replaces=original,finding="New observation")
        with ThreadPoolExecutor(max_workers=3) as pool:
            results=list(pool.map(lambda _:ledger.publish(correction,self.dest),range(5)))
        self.assertEqual(sum(r["created"] for r in results),1)
        self.assertEqual(len(ledger.lookup(original,history=True)),2)
        receipt=ledger.publish(dict(self.entry,kind="lean-check"),self.dest)["id"]
        with self.assertRaises(ValueError):
            ledger.publish(dict(correction,replaces=receipt),self.dest)
        self.assertEqual(len(ledger.lookup(receipt,history=True)),1)

    def test_duplicate_writers(self):
        with ThreadPoolExecutor(max_workers=5) as pool:
            results=list(pool.map(lambda i:ledger.publish(self.entry,self.dest),range(10)))
        self.assertEqual(sum(e["created"] for e in results),1)
        self.assertEqual(len(list(ledger.rows())),1)

    def test_external_fields_are_data(self):
        body=ledger.citation("counter","How?","Not executed","Only an abstract","Check details",
                             "Sample","https://arxiv.org/abs/0000.00001v1","p. 2")
        self.assertEqual(body["work"],ledger.paper_key("https://doi.org/10.48550/arXiv.0000.00001"))
        self.assertEqual(body["work"],ledger.paper_key("https://arxiv.org/pdf/0000.00001.pdf"))
        for bad in ["javascript:print(1)","file:///tmp/a","https://" + "sample" + chr(64) + "example.invalid/path",
                    "https://example.invalid/?query=synthetic","http://example.test/x"]:
            with self.assertRaises(ValueError):
                ledger.paper_key(bad)

    def test_hash_detects_changes(self):
        record=ledger.publish(self.entry,self.dest)
        path=self.dest/(record["id"]+".json")
        row=load(path)
        row["data"]["finding"]="Wrong"
        path.write_text(json.dumps(row))
        with self.assertRaises(ValueError):
            list(ledger.rows())

    def test_read_only_brief(self):
        self.assertEqual(ledger.brief("paused","double","",2)["tools"],{})
        self.assertFalse(self.dest.exists())
        paths=load(ROOT/"catalog/routes.json")
        for name,route in paths.items():
            value=ledger.brief(name,None,"",1)
            self.assertEqual(set(value["skills"]),set(route["skills"]))
            self.assertEqual(set(value["tools"]),set(route["tools"]))
        self.assertIn("papers",ledger.brief("literature","double","",1)["tools"])
        self.assertNotIn("gpu",ledger.brief("verify","lean","",1)["tools"])
        self.assertIn("checker",ledger.brief("verify","lean","",1)["tools"])
        self.assertNotIn("research-publication",ledger.brief("lean","lean","",1)["skills"])


class StandaloneTests(unittest.TestCase):
    def test_pin_mismatch(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            d=Path(folder)
            p=d/"Work.lean"
            (d/"lean-toolchain").write_text("leanprover/lean4:v4.37.0\n")
            self.assertEqual(pinned(d,None,p)[0],"4.37.0")
            with self.assertRaises(ValueError):
                pinned(d,"4.33.1",p)
            lock=d/"lake-manifest.json"
            lock.write_text('{"packages":[{"name":"mathlib","rev":"another-rev"}]}')
            with self.assertRaises(ValueError):
                pinned(d,None,p)
            lock.write_text(json.dumps({"packages":[{"name":"mathlib","rev":RUNTIMES["4.37.0"]["mathlib"]}]}))
            self.assertEqual(pinned(d,None,p)[1]["mode"],"manifest")
            (d/"lean-toolchain").write_text("custom:unknown")
            with self.assertRaises(ValueError):
                pinned(d,None,p)

    def test_header_drift(self):
        raw="namespace W\ntheorem eq (n : Nat) : n = n := by\n  rfl\nend W\n"
        class J:
            case="local"
            meta={"target":"W.eq","prefix":sha(declaration(raw,"W.eq"))}
        guard(J(),raw.replace("rfl","exact rfl").encode())
        for bad in [raw.replace("n = n","True"),raw.replace("namespace W","namespace T"),
                    raw+raw,raw.replace("eq (","other (")]:
            with self.assertRaises(ValueError):
                guard(J(),bad.encode())

    def test_import_boundary(self):
        portable("import Mathlib\nimport Std\nimport Lean\n")
        for text in ["import Original.Scratch","public import Original",
                     "import Std Local","run_cmd foo","#eval 5"]:
            with self.assertRaises(ValueError):
                portable(text)


if __name__=="__main__":
    unittest.main()
