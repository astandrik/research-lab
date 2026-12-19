"""Bind a fresh build and separately elaborated statements to an immutable job revision."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

from .core import ROOT, canonical, dump, load, local, log_event, now, require, sha
from .fresh import BAD, invoke
from .standalone import guard, declaration

AXIOMS = {"propext", "Classical.choice", "Quot.sound"}


def parse_axioms(output, targets):
    rows = re.findall(r"'([^'\n]+)' (depends on axioms:\s*\[[^\]]*\]|does not depend on any axioms)", output)
    require(targets and [name for name,_ in rows] == targets and len(set(targets)) == len(targets),
            "Missing, repeated or unexpected theorem")
    require(len(rows) == output.count("depends on axioms:") + output.count("does not depend on any axioms")
            and not BAD.search(output), "Malformed audit or invalid proof")
    result = {}
    for name, line in rows:
        axioms = [x.strip() for x in line.split("[")[1][:-1].split(",")] if "[" in line else []
        require(set(axioms) <= AXIOMS and len(axioms) == len(set(axioms)),
                f"Unapproved or duplicate axioms for {name}: {axioms}")
        result[name] = sorted(axioms)
    return result


def exported(path, version, expected):
    strings, found = {}, set()
    digest = hashlib.sha256()
    with path.open("rb") as f:
        first = f.readline()
        digest.update(first)
        info = json.loads(first)["meta"]
        require(info["lean"]["version"] == version, "Incompatible export")
        for line in f:
            digest.update(line)
            item = json.loads(line)
            if "str" in item and "in" in item:
                head = strings.get(item["str"]["pre"], "")
                strings[item["in"]] = (head+"." if head else "") + item["str"]["str"]
            for key in ("thm", "theorem"):
                if key in item:
                    name = strings.get(item[key]["name"])
                    if name in expected:
                        found.add(name)
    require(found == set(expected) and found, "Incomplete export")
    return dict(format=info["format"]["version"], size=path.stat().st_size,
                sha256=digest.hexdigest(), targets=sorted(found))


def replay(job, folder, env):
    tools = job.runtime.sdk / "bin"
    checker = tools / "leanchecker"
    module = job.spec["module"]
    if job.runtime.version != "4.38.0-rc1":
        step, log = invoke([checker, "-v", module], folder, env)
        require(step["ok"] and f"replaying {module}" in log, "Module replay failed: " + log[:500])
        return dict(mode="olean-module", checker=step)
    ndjson = folder / "Selected.ndjson"
    start = time.perf_counter()
    targets = job.spec["theorems"]
    with ndjson.open("xb") as output:
        result = subprocess.run([tools / "leanexport", module, "--", *targets], cwd=folder,
                                env=env, stdout=output, stderr=subprocess.PIPE, timeout=300)
    elapsed = time.perf_counter() - start
    log = result.stderr.decode(errors="replace")
    require(result.returncode == 0 and not BAD.search(log), "Export failed: " + log[:500])
    exported_metadata = exported(ndjson, job.runtime.version, targets)
    step, log = invoke([checker, "--from-export", ndjson.name], folder, env)
    require(step["ok"] and "kernel accepts the solution" in log, "Replay failed: " + log[:500])
    return dict(mode="selected-export", export=exported_metadata,
                export_s=round(elapsed, 6), checker=step)


def conditions(job):
    if job.case == "local":
        name = job.meta["target"]
        base = local(job.folder / "baseline.lean.txt").read_text()
        require(sha(declaration(base, name))==job.meta["prefix"], "Frozen header mismatch")
        reference=""
        if "using" in job.meta:
            link=job.meta["using"]
            reference=f"""
  let wanted := `{link["theorem"]}
  unless (← findModuleOf? wanted) == some `{link["module"]} do
    throwError "Library theorem owner mismatch"
  let .thmInfo proof ← getConstInfo decl | throwError "Missing proof term"
  unless proof.value.getUsedConstantsAsSet.contains wanted do
    throwError "The proof does not directly reference the selected library theorem"
"""
        module=job.spec["module"]
        audit = f"""import {module}
import Lean

open Lean in
run_cmd do
  let decl := `{name}
  unless (← findModuleOf? decl) == some `{module} do
    throwError "Target was not declared in the isolated file"
  unless (← getConstInfo decl).isTheorem do
    throwError "A theorem is required"{reference}

#check @{name}
#print axioms {name}
""".encode()
        return {"sha256":sha(audit), "definitions":[]}, audit
    spec = load(ROOT / "catalog/contracts.json")[job.case]
    text = local(ROOT / spec["file"]).read_bytes()
    require(sha(text) == spec["sha256"], "Contract changed")
    return spec, text


def verify(job, with_replay=False):
    start = time.perf_counter()
    data = job.data()
    guard(job, data)
    spec, contract = conditions(job)
    receipt = dict(when=now(), job=job.meta["job"], case=job.case, lean=job.runtime.version,
                   lock=job.runtime.lock, sha256=sha(data), contract=spec["sha256"],
                   mathlib=job.runtime.pin["mathlib"], deps=job.deps())
    if job.case == "local":
        receipt.update(scope="standalone-named-theorem", original=job.meta["source"],
                       prefix=job.meta["prefix"], evidence=job.meta["evidence"])
    else:
        receipt.update(scope="frozen-contract")
    with tempfile.TemporaryDirectory(prefix="verify-", dir=job.folder) as tmp:
        stage = Path(tmp)
        source = stage / job.file.name
        source.write_bytes(data)
        audit = stage / "Contract.lean"
        audit.write_bytes(contract)
        obj = stage / (job.spec["module"] + ".olean")
        lean = job.runtime.lean
        build, log = invoke([lean, "-j1", "-o", obj.name, source.name], stage, job.runtime.env(stage))
        require(build["ok"] and obj.is_file(), "Build failed: " + log[:1000])
        env = job.runtime.env(stage, [stage])
        deps = subprocess.check_output([lean, "--deps", audit.name], cwd=stage, env=env,
                                       text=True, timeout=60)
        files = [Path(x).resolve(strict=True) for x in deps.splitlines() if x]
        require(obj in files and all(p == obj or p.is_relative_to(job.runtime.base) for p in files),
                "Audit did not read the freshly built object")
        trial, log = invoke([lean, "-j1", "-DElab.async=false", audit.name], stage, env)
        require(trial["ok"], "Frozen type/definition check failed: " + log[:1250])
        proof_axioms = parse_axioms(log, job.spec["theorems"])
        receipt.update(build=build, statements=trial, axioms=proof_axioms,
                       definitions=spec["definitions"], olean=sha(obj.read_bytes()))
        if "using" in job.meta:
            receipt.update(using=job.meta["using"],direct_proof_reference=True)
        if with_replay:
            receipt["replay"] = replay(job, stage, env)
        require(data == job.data() == source.read_bytes() and audit.read_bytes() == contract,
                "Input changed during verification")
        if with_replay and job.case=="local":
            from .borrow import persist_checked_module
            receipt["retained"]=persist_checked_module(job,obj,receipt)
    receipt.update(ok=True, seconds=round(time.perf_counter() - start, 6))
    identifier = sha(canonical(receipt))
    receipts = local(job.folder / "receipts")
    receipts.mkdir(exist_ok=True)
    dump(receipts / (identifier+".json"), receipt)
    log_event(job.folder, dict(op="verify", ok=True, sha256=receipt["sha256"], receipt=identifier,
                               replay=with_replay, seconds=receipt["seconds"]))
    return receipt, identifier
