"""Opt-in integration check for a disposable checkout containing an installed 4.33.1 SDK."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "lab"
SRC = "examples/demo/Double.lean"
VERSION = "4.33.1"


def run(*args, stdin="", fail=False):
    result = subprocess.run([LAB, *args], input=stdin, cwd=ROOT, text=True, timeout=300,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if fail != (result.returncode != 0):
        raise RuntimeError((args, result.returncode, result.stderr[-600:]))
    return [json.loads(line) for line in result.stdout.splitlines()]


def main():
    if not __debug__:
        raise SystemExit("Enable Python assertions for this check")
    if not (ROOT / ".lab/runtime/4.33.1/ready.json").is_file():
        raise SystemExit("Run scripts/install_runtime.py for Lean 4.33.1 first")
    assert run("doctor", "--lean", VERSION)[0]["ok"]
    def find():
        return run("search", "Demo.double_even", "--only", "replayed", "--unit", "local")[0]["matches"]
    base = ("agent", "--source", SRC, "--target", "Demo.double_even", "--lean", VERSION)
    original = run(*base, "--replay", stdin="status\ncheck\nfinish\n")
    checked = original[-1]
    assert checked["op"] == "fresh" and checked["ok"] and checked["replay"]
    assert any(s.get("op") == "lsp" and s["ok"] for s in original)
    assert any(s.get("op") == "closed" for s in original)
    assert checked["axioms"]["Demo.double_even"] == ["Quot.sound", "propext"]
    selected = checked["saved"]["id"]
    assert any(hit["id"] == selected and hit["reusable"] for hit in find())
    print("PASS   Lean server, fresh audit, replay, local lookup", flush=True)
    other = run("agent", "--source", "examples/reuse/Shift.lean", "--target", "Demo.shift_even",
                "--lean", VERSION, "--using", selected, "--once", "--replay")[-1]
    assert other["replay"] and other["ok"]
    receipt = ROOT / ".lab/jobs" / other["job"] / "receipts" / (other["receipt"] + ".json")
    proof = json.loads(receipt.read_text())
    assert proof["using"]["id"] == selected and proof["direct_proof_reference"]
    print("PASS   Checked direct reuse from the imported module", flush=True)
    trial = run("agent", "--case", "double", "--once", "--replay")[-1]
    assert trial["replay"] and trial["scope"] == "frozen-contract"
    job = trial["job"]
    packet = run("request", job)[0]
    assert packet["sent"] is False
    folder = ROOT / packet["folder"]
    reply = json.loads((folder / "response-template.json").read_text())
    reply.update(method="The low bit after doubling is zero", enumerated=128,
                 applicable=128, histogram={"0":128})
    (folder / "reply.json").write_text(json.dumps(reply))
    answer = run("review", job, packet["request_id"])[0]
    assert answer["scope"] == "finite-only" and answer["applicable"] == 128
    print("PASS   Frozen contract and bounded local exchange", flush=True)
    # Modify only the new job in this test. No existing job or source is edited.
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
    print("PASS   Stale proof retired, placeholder rejected, exact original recovered")


if __name__ == "__main__":
    main()
