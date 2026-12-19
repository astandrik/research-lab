"""Exercise a clean checkout without an SDK, the network or an existing record store."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Client(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "unpacked copy"
        self.root.mkdir()
        for name in ["labcore", "catalog", "examples", "skill"]:
            shutil.copytree(ROOT / name, self.root / name, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(ROOT / "lab", self.root / "lab")

    def call(self, *args, fail=False):
        r = subprocess.run([self.root / "lab", *args], cwd=self.root.parent, capture_output=True,
                           text=True, timeout=25)
        if fail:
            self.assertNotEqual(r.returncode, 0)
            return json.loads(r.stderr)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def note(self, track, finding, *flags):
        return self.call("note", track, "--stage", "proof", "--kind", "lesson",
                         "--question", "Which parity argument applies?", "--finding", finding,
                         "--scope", "Small examples only", "--evidence", "Manual enumeration",
                         "--next", "Check the general case", *flags)["id"]

    def test_read_only_discovery(self):
        brief = self.call("brief", "--compact", "--track", "double", "--stage", "proof", "parity")
        hit = brief["library"]["suggestions"][0]
        self.assertEqual((hit["name"], hit["verification"]), ("Demo.double_even", "source"))
        self.assertEqual(self.call("search", "double_even", "--only", "replayed")["matches"], [])
        self.assertIn("omega", self.call("lemma", hit["id"], "--source")["excerpt"])
        self.assertEqual(self.call("library")["live"], 0)
        self.assertEqual(brief["library"]["methods"][0]["id"], "M-PARITY")
        self.assertIn("research-lab", brief["skills"])
        self.assertFalse((self.root / ".lab").exists())

    def test_correction_retires_dependents_without_deleting_history(self):
        a = self.note("one", "Sample observation")
        b = self.note("two", "Recheck on a second input", "--about", a, "--relation", "applies")
        c = self.note("three", "Consequence", "--about", b, "--relation", "derived-from")
        self.assertEqual(self.call("find", "--track", "three")[0]["id"], c)
        self.assertTrue(self.call("trail", b)["links"])
        d = self.note("one", "Smaller domain", "--replaces", a)
        self.assertEqual([e["id"] for e in self.call("history", a)], [d, a])
        for key in ("two", "three"):
            self.assertEqual(self.call("find", "--track", key), [])
        self.assertEqual(self.call("history", c)[0]["id"], c)

    def test_external_observation_cannot_replace_a_local_check(self):
        ref = self.note("one", "Checked example")
        args = ["note","one","--kind","observation","--question","Does it hold?",
                "--finding","Reported result","--scope","Small inputs","--next","Verify",
                "--evidence","Example response","--origin","openresearch"]
        self.call(*args, "--replaces", ref, fail=True)
        item = self.call(*args)["id"]
        self.assertEqual(self.call("history", item)[0]["data"]["provenance"], "reported-only")

    def test_negative_result_includes_retry_condition(self):
        self.call("note","double","--stage","proof","--kind","negative",
                  "--question","Does parity extend to any sum?","--finding","0 + 1 is odd",
                  "--scope","Arbitrary operands","--next","Check a different hypothesis",
                  "--evidence","Compute (0 + 1) % 2","--retry-if","Assume equal parity")
        brief = self.call("brief","--compact","--track","double","--stage","proof","parity")
        self.assertEqual(brief["library"]["experience"][0]["retry_if"], "Assume equal parity")

    def test_tampered_example_fails_closed(self):
        (self.root / "examples/demo/Double.lean").write_text("-- changed\n")
        self.assertIn("changed", self.call("search","double",fail=True)["error"])
        report = self.call("brief","--compact","--stage","lean","parity")
        self.assertIn("unavailable", report["library"])

    def test_missing_runtime_no_download(self):
        problem = self.call("doctor","--lean","4.33.1",fail=True)
        self.assertIn("Install", problem["error"])
        self.assertFalse((self.root / ".lab").exists())
