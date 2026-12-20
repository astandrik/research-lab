"""Public API checks. All records, including remote reports, are synthetic and local."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json
import os
import shlex
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from labcore import cli, ledger
from labcore.core import ROOT, load


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "records"
        publish = ledger.publish
        self.enterContext(patch.multiple(
            ledger, PERSONAL=self.folder, SEED=self.folder.parent / "empty",
            publish=lambda b: publish(b, self.folder)))

    def lab(self, *args):
        output = StringIO()
        with patch.object(sys, "argv", ["lab", *args]), redirect_stdout(output), redirect_stderr(StringIO()):
            self.assertEqual(cli.main(), 0)
        return json.loads(output.getvalue())

    def save(self, track, finding, *flags, question="Check a finite grid", kind="experiment"):
        return self.lab("note", track, "--kind", kind, "--stage", "proof", "--question", question,
                        "--finding", finding, "--scope", "Only the small grid",
                        "--next", "Expand the grid", "--evidence", "Synthetic fixture", *flags)

    def brief(self, query, stage="proof", track="target"):
        return self.lab("brief", "--stage", stage, "--track", track, "--compact", query)["library"]

    def test_method_search_uses_the_obstacle_not_the_source_title(self):
        prior = self.save("table", "Cached duplicate queries by input and verified every answer.")
        self.save("target", "The repeated states are integers.")
        query = "Too many repeated states in a search"
        suggestions = self.lab("methods", "--cross", "--track", "target", query)
        self.assertEqual([(x["method"], x["id"]) for x in suggestions], [("cache", prior["id"])])
        self.assertEqual(suggestions[0]["source_track"], "table")
        self.assertIn("check", suggestions[0])
        context = self.brief(query)
        self.assertEqual(context["method_leads"], suggestions)
        self.assertIn("--relation applies", context["use_hint"])
        self.assertEqual(context["experience"][0]["kind"], "experiment")
        self.assertEqual(len(self.lab("history")), 2)
        self.assertEqual(self.lab("methods", "parity")[0]["id"], "M-PARITY")

    def test_bounds_corrections_and_silent_stages(self):
        a = self.save("alpha", "An independent implementation checked the certificate.")
        self.save("beta", "Exhaustive search checked a small table.")
        self.save("gamma", "We pruned symmetric branches and checked all leaves.")
        q = "Too slow to verify the certificate by exhaustive search"
        ordinary = "Verify the certificate by exhaustive search"
        self.assertEqual(len(self.brief(ordinary)["method_leads"]), 1)
        self.assertEqual(len(self.brief(q)["method_leads"]), 2)
        picks = self.brief(q, "blocked")["method_leads"]
        self.assertEqual(len({x["method"] for x in picks}), 2)
        self.assertEqual(len(self.lab("methods", "--cross", "--track", "target", q, "--limit", "1")), 1)
        for stage in ("publication", "paused", "retro"):
            self.assertNotIn("method_leads", self.brief(q, stage))
        self.assertNotIn("method_leads", self.brief(""))
        self.save("alpha", "The control was invalid.", "--replaces", a["id"])
        self.assertEqual(self.lab("methods", "--cross", "--track", "target", "Verify a certificate"), [])
        self.assertEqual(len(self.lab("history", a["id"])), 2)

    def test_weak_or_external_leads_are_not_local_evidence(self):
        for source, kind in [("source", "hypothesis"), ("second", "question"), ("other", "checkpoint")]:
            self.save(source, "Cached duplicate queries.", kind=kind)
        self.save("remote", "Cached duplicate queries.", "--origin", "openresearch")
        self.save("local", "A timing table.", question="Cached duplicate queries")
        self.save("target", "Cached the queries for the same task.")
        for q in ("repeated queries", "without caching unique inputs", "finite time", "peak season"):
            self.assertEqual(self.lab("methods", "--cross", "--track", "target", q), [])
        with self.assertRaises(ValueError):
            self.lab("methods", "--cross", "repeated queries")

    def test_warning_has_retry_condition_and_retrieval_is_read_only(self):
        self.save("prior", "The worker RSS was underestimated.",
                  "--retry-if", "Include descendants", kind="negative")
        before = {f.name: f.read_bytes() for f in self.folder.iterdir()}
        result = self.lab("methods", "--cross", "--track", "target", "Peak RSS of worker processes")
        self.assertEqual(result[0]["retry_if"], "Include descendants")
        self.assertEqual(result[0]["kind"], "negative")
        self.assertEqual(before, {f.name: f.read_bytes() for f in self.folder.iterdir()})

    def test_question_fallback_handles_identifiers_and_ambiguous_topics(self):
        old = self.save("origin", "Not to be copied", question="Can case 24_91 be tiled?")
        item, = self.brief("24_91")["fallback"]
        self.assertEqual(set(item), {"id", "question", "kind", "source_track"})
        self.assertEqual((item["id"], item["source_track"]), (old["id"], "origin"))
        self.assertNotIn("fallback", self.brief("24_92"))
        self.save("another", "Inspect rotations", question="Is 24_91 possible?")
        self.assertNotIn("fallback", self.brief("24_91"))
        self.save("origin", "Inspect colors", question="Uniform coloring", kind="lesson")
        self.assertNotIn("fallback", self.brief("24_91", "publication"))
        self.assertEqual(self.brief("24_91", "paused"), {})

    def test_topic_names_and_current_records(self):
        ident = self.save("Parity after doubling", "Small grid checked.")["id"]
        self.assertEqual(self.lab("find", "--track", "double")[0]["id"], ident)
        self.assertEqual(self.lab("show", "PARITY AFTER DOUBLING")["track"]["id"], "double")
        self.assertEqual(self.lab("history", ident)[0]["data"]["track"], "double")
        self.assertEqual(self.save("double", "Small grid checked.")["id"], ident)
        self.assertNotEqual(self.save("parity-after-doubling", "Small grid checked.")["id"], ident)

    def test_result_key_scope_conflicts_and_provenance(self):
        args = ("--orx-result", "report-7:bound", "--input-sha256", "a"*64)
        original = self.save("demo", "First summary", *args)
        self.assertTrue(original["created"])
        self.assertEqual(self.save("demo", "First summary", *args),
                         {"created": False, "id": original["id"]})
        retry = self.save("demo", "Another summary", *args)
        self.assertEqual(retry, {**original, "created": False, "review_required": True})
        with self.assertRaises(ValueError):
            self.save("demo", "Changed input", *args[:-1], "b"*64)
        with self.assertRaises(ValueError):
            self.save("demo", "Missing digest", *args[:2])
        for flags in [("--origin", "local"), ("--replaces", original["id"])]:
            with self.assertRaises(ValueError):
                self.save("demo", "Upgrade status", *args, *flags)
        for key in ("", "../run", "name with spaces", "task:a:b", "x"*129):
            with self.assertRaises(ValueError):
                self.save("demo", "Private path rejected", "--orx-result", key)
        self.assertTrue(self.save("separate", "First summary", *args)["created"])
        self.assertTrue(self.save("demo", "Different point", "--orx-result", "report-7:other")["created"])
        saved = self.lab("find", "--track", "demo", "report-7:bound", "--limit", "1")[0]
        self.assertEqual(saved["id"], original["id"])
        self.assertEqual(saved["data"]["provenance"], "reported-only")
        self.assertEqual(saved["data"]["finding"], "First summary")

    def test_concurrent_paraphrases_keep_one_record(self):
        def record(i):
            body = ledger.note("demo", "Check", str(i), "Small grid", "Recheck", "Fixture",
                               "verify", "observation")
            body.update(orx_result="result-7", origin="openresearch", provenance="reported-only")
            return ledger.publish(body)
        with ThreadPoolExecutor(max_workers=6) as pool:
            rows = list(pool.map(record, range(6)))
        self.assertEqual(len({r["id"] for r in rows}), 1)
        self.assertEqual(sum(r["created"] for r in rows), 1)
        self.assertEqual(sum(bool(r.get("review_required")) for r in rows), 5)
        self.assertEqual(len(list(ledger.rows())), 1)

    def test_compact_tool_advice_is_specific_and_does_not_open_jobs(self):
        for stage in load(ROOT / "catalog/routes.json"):
            args = ("brief", "--stage", stage, "--track", "double", "parity")
            full = self.lab(*args)
            short = self.lab(*args, "--compact")
            if stage in ("proof", "verify"):
                tip = short["tools"]["agent"]
                self.assertEqual(tip, full["tools"]["agent"])
                command = shlex.split(tip.split(chr(96))[1])
                self.assertEqual(command[:2], ["./lab", "agent"])
                with patch.object(sys, "argv", command):
                    options = cli.options()
                self.assertTrue(options.source and options.target and options.project)
                self.assertTrue(options.replay)
                self.assertFalse(options.once)
                self.assertIn("finish", tip)
            elif stage in ("lean", "performance"):
                tip = short["tools"]["session"]
                self.assertEqual(tip, full["tools"]["session"])
                for text in ("leanprof", "Beam MCP", "LSP", "finish", "--once"):
                    self.assertIn(text, tip)
            else:
                self.assertNotIn("tools", short)
        self.assertFalse(self.folder.exists())

    def test_bilingual_patterns_are_backed_by_their_source(self):
        examples = [
            ("cache", "How to avoid repeated computations on duplicate inputs?",
             "Кешировали результаты по ключу и сверили все ответы."),
            ("prune", "Too many search branches", "We pruned branches after testing every leaf."),
            ("counterexample", "I am stuck proving this conjecture",
             "Found a counterexample with four squares."),
            ("replay", "Как независимо проверить сертификат?", "An independent check rejected a bad witness."),
            ("enumerate", "Verify the small cases", "Exhaustive search covered all tilings."),
            ("batch", "Compare GPU transfer for small batches", "GPU batches were slower including transfer."),
            ("memory", "Measure peak memory of worker processes", "We sampled the RSS of each worker."),
            ("rounding", "Does rounding change the sign?", "Exact arithmetic changed the bound."),
        ]
        for category, query, result in examples:
            with self.subTest(method=category):
                ident = self.save(category, result)["id"]
                first = self.lab("methods", "--cross", "--track", "target", query)
                self.assertEqual(first, self.lab("methods", "--cross", "--track", "target", query))
                self.assertTrue(first)
                self.assertEqual((first[0]["id"], first[0]["method"]), (ident, category))
                self.assertEqual(self.lab("trail", ident)["nodes"][0]["track"], first[0]["source_track"])
                self.assertNotIn("finding", first[0])

    def test_methods_do_not_resurrect_derived_or_reported_evidence(self):
        src = self.save("table", "A table with six rows.")["id"]
        child = self.save("coloring", "A cached query matched all rows.",
                          "--about", src, "--relation", "derived-from")["id"]
        request = ("methods", "--cross", "--track", "tiling", "Duplicate inputs need caching")
        self.assertEqual(self.lab(*request)[0]["id"], child)
        self.save("table", "Only five rows are valid.", "--replaces", src)
        self.assertEqual(self.lab(*request), [])
        self.assertEqual(self.lab("history", child)[0]["id"], child)
        self.save("separate", "Cached results on a grid.", "--orx-result", "grid-3")
        self.assertEqual(self.lab(*request), [])

    def test_topic_name_collisions_and_ordinals(self):
        scope = [{"id": "north", "name": "Small squares"},
                 {"id": "south", "name": "SMALL  SQUARES", "aliases": ["Lower half"]}]
        aliases = ledger.track_aliases(scope)
        with patch.object(ledger, "TRACK_ALIASES", aliases):
            self.assertEqual(ledger.track_label("lower HALF"), "south")
            self.assertEqual(ledger.track_id("north"), "north")
            with self.assertRaises(ValueError):
                ledger.track_label("Small squares")
        for token in ("row-3:a", "row-3:b", "row-3:c"):
            self.save("tiles", "Same words", "--orx-result", token)
        for token in ("row-3:a", "row-3:b", "row-3:c"):
            best = self.lab("find", "--track", "tiles", token, "--limit", "1")
            self.assertEqual(best[0]["data"]["orx_result"], token)

    def test_question_only_fallback_does_not_leak_scope_or_inactive_records(self):
        key = self.save("prior", "A private finding", question="Check invariant 17_34")["id"]
        latest = self.save("prior", "A revised finding", "--replaces", key,
                           question="Current invariant 17_34")["id"]
        self.save("remote", "A report", "--orx-result", "report-1", question="Example 17_34")
        self.save("lab-tests", "A test note", question="Example 17_34")
        result = self.brief("Verify 17_34")
        self.assertEqual(result["fallback"], [dict(id=latest, question="Current invariant 17_34",
                                                   kind="experiment", source_track="prior")])
        self.assertNotIn("finding", json.dumps(result["fallback"]))
        self.assertIn("--relation applies", result["use_hint"])
        for query in ("17 34", "17_35", "17_340", "generic", ""):
            self.assertNotIn("fallback", self.brief(query))

    def test_related_questions_can_use_two_word_stems(self):
        match = self.save("prior", "No answer yet", question="Weighted rectangles on a lattice")["id"]
        result = self.brief("Weighting rectangular pieces")
        self.assertEqual(result["fallback"][0]["id"], match)
        self.assertNotIn("fallback", self.brief("Weighting objects"))
        self.assertEqual(self.lab("find", "--track", "target", "Weighted rectangles"), [])

    def test_no_duplicate_lead_after_a_direct_match(self):
        key = self.save("other", "Cached queries in a grid", kind="lesson",
                        question="Recompute repeated inputs")["id"]
        result = self.brief("Recompute repeated inputs")
        self.assertEqual(result["experience"][0]["id"], key)
        self.assertNotIn("method_leads", result)
        self.assertNotIn("fallback", result)

    def test_no_delay_is_scoped_and_falls_back_once(self):
        for version, stock, quick in [("4.33.1", "0", True), ("4.37.0", "0", True),
                                      ("4.36.0", "0", False), ("4.38.0-rc1", "0", False),
                                      ("4.37.1", "0", False), ("4.33.1", "1", False)]:
            job = SimpleNamespace(folder=self.folder.parent, file=self.folder.parent / "Trial.lean",
                                  runtime=SimpleNamespace(lean="lean", version=version, env=lambda p: {}))
            with self.subTest(version=version, stock=stock), patch.dict(os.environ, {"RESEARCH_LAB_STOCK":stock}), \
                 patch.object(cli, "diagnostic", return_value=None), \
                 patch("labcore.lsp.subprocess.Popen", side_effect=OSError("control")) as start:
                with self.assertRaises(OSError):
                    cli.session(job)
                observed = [c.args[0] for c in start.call_args_list]
                usual = ["lean", "-j1", "--server"]
                fast = ["lean", "-j1", "-Dserver.reportDelayMs=0", "--server"]
                self.assertEqual(observed, [fast, usual] if quick else [usual])


if __name__ == "__main__":
    unittest.main()
