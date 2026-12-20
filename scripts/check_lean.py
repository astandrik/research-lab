"""Run the synthetic integration checks in a disposable checkout with a trusted SDK."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "lab"
SRC = "examples/demo/Double.lean"
THEOREM = "Demo.double_even"
BASELINE = ["Quot.sound", "propext"]


def run(*args, stdin="", fail=False, stock=False):
    env = os.environ.copy()
    env["RESEARCH_LAB_STOCK"] = "1" if stock else "0"
    result = subprocess.run([LAB, *args], input=stdin, cwd=ROOT, text=True, timeout=300,
                            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if fail != (result.returncode != 0):
        raise RuntimeError((args, result.returncode, result.stderr[-600:]))
    return [json.loads(line) for line in result.stdout.splitlines()]


def edited_session(version):
    source = (ROOT / SRC).read_bytes()
    text = source
    edits = []
    for old, new in (("  omega", "  skip"), ("  skip", "  rw [← Nat.two_mul, Nat.mul_mod_right]")):
        assert text.count(old.encode()) == 1
        edits.append(json.dumps({"sha256": hashlib.sha256(text).hexdigest(),
                                 "replace": old, "with": new}))
        text = text.replace(old.encode(), new.encode())
    rows = run("agent", "--case", "double", "--lean", version, "--replay",
               stdin="\n".join([*edits, "check", "finish", ""]))
    reports = [row for row in rows if row["op"] == "lsp"]
    assert [r["version"] for r in reports] == [1, 2, 3, 3]
    assert [r["ok"] for r in reports] == [True, False, True, True]
    assert all(r["report_delay_ms"] == 0 and r["notifications"] for r in reports)
    assert reports[1]["errors"] and not reports[-1]["changed"]
    checked = rows[-1]
    assert rows[-2]["op"] == "closed" and checked["op"] == "fresh" and checked["replay"]
    assert checked["sha256"] == hashlib.sha256(text).hexdigest()
    assert checked["axioms"] == {THEOREM: ["propext"]}
    assert checked["saved"]["axiom_changes"][THEOREM] == {"anchor": BASELINE, "candidate": ["propext"]}
    assert (ROOT / SRC).read_bytes() == source
    control = run("session", checked["job"], stdin="quit\n", stock=True)
    assert control[0]["ok"] and "report_delay_ms" not in control[0]
    assert control[-1]["op"] == "closed" and all(c["op"] != "fresh" for c in control)
    print("PASS   Zero-delay edits, unsolved goal, explicit proof, stock control", flush=True)


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions for this check")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", choices=("4.33.1", "4.37.0"), default="4.33.1")
    version = parser.parse_args().lean
    if not (ROOT / ".lab/runtime" / version / "ready.json").is_file():
        raise SystemExit(f"Run scripts/install_runtime.py for Lean {version} first")
    assert run("doctor", "--lean", version)[0]["ok"]

    def find():
        return run("search", THEOREM, "--only", "replayed", "--unit", "local", "--lean", version)[0]["matches"]

    expected = BASELINE if version == "4.33.1" else ["Classical.choice", *BASELINE]
    base = ("agent", "--source", SRC, "--target", THEOREM, "--lean", version)
    original = run(*base, "--replay", stdin="status\ncheck\nfinish\n")
    checked = original[-1]
    assert checked["op"] == "fresh" and checked["ok"] and checked["replay"]
    assert any(s.get("op") == "lsp" and s["ok"] and s["report_delay_ms"] == 0 for s in original)
    assert original[-2]["op"] == "closed" and checked["axioms"][THEOREM] == expected
    selected = checked["saved"]["id"]
    assert any(hit["id"] == selected and hit["reusable"] for hit in find())
    print("PASS   Lean server, fresh audit, replay, local lookup", version, expected, flush=True)
    other = run("agent", "--source", "examples/reuse/Shift.lean", "--target", "Demo.shift_even",
                "--lean", version, "--using", selected, "--once", "--replay")[-1]
    assert other["replay"] and other["ok"]
    receipt = ROOT / ".lab/jobs" / other["job"] / "receipts" / (other["receipt"] + ".json")
    proof = json.loads(receipt.read_text())
    assert proof["using"]["id"] == selected and proof["direct_proof_reference"]
    print("PASS   Checked direct reuse from the imported module", flush=True)
    trial = run("agent", "--case", "double", "--lean", version, "--once", "--replay")[-1]
    assert trial["replay"] and trial["scope"] == "frozen-contract"
    assert trial["axioms"][THEOREM] == expected
    assert trial["saved"]["axiom_changes"] == (
        {} if expected == BASELINE else {THEOREM: {"anchor": BASELINE, "candidate": expected}})
    job = trial["job"]
    packet = run("request", job)[0]
    assert packet["sent"] is False
    folder = ROOT / packet["folder"]
    reply = json.loads((folder / "response-template.json").read_text())
    reply.update(method="The low bit after doubling is zero", enumerated=128,
                 applicable=128, histogram={"0": 128})
    (folder / "reply.json").write_text(json.dumps(reply))
    answer = run("review", job, packet["request_id"])[0]
    assert answer["scope"] == "finite-only" and answer["applicable"] == 128
    print("PASS   Frozen contract and bounded local exchange", flush=True)
    local = ROOT / ".lab/jobs" / checked["job"] / "Trial.lean"
    raw = local.read_bytes()
    assert raw.count(b"  omega") == 1
    try:
        local.write_bytes(raw.replace(b"  omega", b"  sorry"))
        assert not any(hit["id"] == selected for hit in find())
        run("verify", checked["job"], "--replay", fail=True)
        assert not run("status", checked["job"])[0]["current"]
    finally:
        local.write_bytes(raw)
    assert any(hit["id"] == selected for hit in find())
    print("PASS   Stale proof retired, placeholder rejected, exact original recovered", flush=True)
    edited_session(version)


if __name__ == "__main__":
    main()
