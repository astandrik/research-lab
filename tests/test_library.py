"""Acceptance controls for discovery, provenance and responsible reuse."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from labcore.core import ROOT
from labcore.p1_parse import scan
from labcore.terms import pattern
from labcore.fresh import invoke


class ScannerTests(unittest.TestCase):
    def test_strings_comments_and_scopes(self):
        raw = b'''import Mathlib
/- theorem comment : True := by trivial
 /- theorem nested : False := by sorry -/
-/
namespace A
variable (x : Nat)
section Test
variable (y : Nat)
/-- Status for the exact statement. -/
@[simp] theorem test : x + y = x + y := by rfl
private lemma hidden : True := by trivial
end Test
def string := "theorem fake : False := by sorry"
theorem ends_here : x = x := by
  rfl -- sorry
end A
theorem scratch : False := by sorry
'''
        imports,decls=scan(raw)
        self.assertEqual(imports,("Mathlib",))
        self.assertEqual([d.name for d in decls],["A.test","A.hidden","A.string","A.ends_here","scratch"])
        self.assertEqual(decls[0].line,10)
        self.assertIn("Status",decls[0].doc)
        self.assertIn("y : Nat",decls[0].context)
        self.assertEqual(decls[1].visibility,"private")
        self.assertNotIn("y : Nat",decls[3].context)
        self.assertFalse(decls[3].flags)
        self.assertIn("sorry",decls[-1].flags)

    def test_equality_after_absolute_value_and_let(self):
        text="""namespace Arithmetic
def of (n : ℕ) := n
theorem approx (a b : ℤ) :
   |a-b| ≤ 3 := by
  sorry
theorem probe (a : ℕ) : let q := a+1; q>0 := by simp
theorem last : True := by trivial
end Arithmetic
"""
        _,decl=scan(text.encode())
        self.assertEqual(decl[0].name,"Arithmetic.of")
        self.assertEqual(decl[1].target,"|a-b| ≤ 3")
        self.assertEqual(decl[2].target,"let q := a+1; q>0")
        self.assertEqual(decl[3].target,"True")

    def test_shape_is_strict_about_repetition_and_literal(self):
        self.assertEqual(pattern("(p + p) % 2 = 0"),pattern("(x+x)%2=0"))
        self.assertNotEqual(pattern("p % 3 = 1"),pattern("q % 3 = 2"))
        self.assertNotEqual(pattern("a + a = c"),pattern("x + y = z"))
        self.assertNotEqual(pattern("a = b → a = c"),pattern("a = c → a = c"))
        self.assertNotEqual(pattern("x ≥ 7"),pattern("x > 7"))

    def test_wall_only_does_not_confuse_denied_telemetry_and_validity(self):
        with patch("labcore.fresh.memory_metrics_available",return_value=False):
            for code in (0,1):
                r,_=invoke([sys.executable,"-IB","-c",f"raise SystemExit({code})"],ROOT,{})
                self.assertEqual(r["ok"],code==0)
                self.assertIsNone(r["rss_bytes"])
                self.assertIsNone(r["footprint_bytes"])
