"""Standalone trials on trusted local Lean sources. Only copy one explicitly selected file."""
import json
import os
from pathlib import Path
import re
import secrets
import stat

from .core import RUNTIMES, STATE, Job, Runtime, dump, label, local, log_event, now, require, sha


def short_id():
    return "lean-" + secrets.token_hex(6)


def read_regular(path, limit):
    path = path.absolute()
    require(path.resolve(strict=True) == path and not path.is_symlink(), "Avoid links and .. in inputs")
    meta = path.stat()
    require(stat.S_ISREG(meta.st_mode) and 0 < meta.st_size <= limit, "Expected a small regular file")
    return path.read_bytes()


def pinned(project, version, path):
    evidence = {"mode":"explicit-toolchain"}
    if project is not None:
        project = project.absolute()
        require(path.absolute().is_relative_to(project) and project == project.resolve(strict=True),
                "Use the exact directory owning the selected file")
        tool = read_regular(project / "lean-toolchain", 256)
        match = re.fullmatch(r"(?:leanprover/lean4:)?v?([0-9][.0-9a-z-]+)", tool.decode().strip())
        require(match and match[1] in RUNTIMES, "Unsupported project pin. Use its own verifier.")
        require(version is None or version == match[1], "Refusing to override a project pin")
        version = match[1]
        evidence = {"mode":"toolchain-file", "toolchain":sha(tool)}
        manifest = project / "lake-manifest.json"
        if manifest.exists() or manifest.is_symlink():
            data = read_regular(manifest, 4_000_000)
            pins = RUNTIMES[version]
            seen = set()
            for p in json.loads(data)["packages"]:
                name = p["name"]
                if name in ("mathlib","mathlib4"):
                    wanted = pins["mathlib"]
                    require(wanted, "No pinned Mathlib for this version. Use the project verifier.")
                    seen.add("mathlib")
                elif name in pins["dependencies"]:
                    wanted = pins["dependencies"][name]
                else:
                    continue
                require(p.get("rev") == wanted, f"Version mismatch in {name}. Use the project verifier.")
            evidence.update(mode="manifest" if "mathlib" in seen else "toolchain-file",
                            manifest_sha256=sha(data))
    require(version in RUNTIMES, "Specify --project with lean-toolchain or --lean for an isolated draft")
    return version, evidence


def declaration(text, target):
    require(re.fullmatch(r"[A-Za-z_]\w*'*(?:\.[A-Za-z_]\w*'*)*",target),
            "Only ordinary Lean theorem names are supported")
    short = target.split(".")[-1]
    matches = list(re.finditer(r"(?m)^(?:theorem|lemma)[ \t]+(?:" + re.escape(target) +
                               "|" + re.escape(short) + r")(?=\s|:|\(|\{|\[)", text))
    require(len(matches)==1, "Select one unambiguous plain theorem or lemma")
    after = text[matches[0].end():]
    end = re.search(r":=\s*by\b",after)
    require(end and ":=" not in after[:end.start()] and
            not re.search(r"(?m)^(?:theorem|lemma|def|axiom|end|example)\b", after[:end.start()]),
            "For a local trial use a simple theorem with a := by body")
    prefix = text[:matches[0].end()+end.end()]
    return prefix.encode()


def portable(text,allowed=None):
    for line in text.splitlines():
        head=line.split("--",1)[0].strip()
        if re.match(r"^(?:(?:private|public|meta)\s+)*import\b", head):
            parts = head.split()
            for part in parts[parts.index("import")+1:]:
                require(part==allowed or part.split(".")[0] in ("Mathlib","Init","Lean","Std"),
                        "Local/project imports require their own pinned build. Extract a standalone lemma.")
    require(not re.search(r"(?m)^\s*(?:#eval|run_cmd|#run|#eval!|#exit|#check_failure|unsafe |initialize\b)",text),
            "Use a trusted proof-only file for a trial")


def copy_source(path, project, version, target, using=None):
    require(path.suffix == ".lean", "Expected one named .lean source")
    data = read_regular(path, 2_000_000)
    text = data.decode("utf-8")
    version, evidence = pinned(project, version, path)
    link = None
    if using:
        from .borrow import resolve, stage
        link=resolve(using,version)
        require(link["theorem"]!=target, "Cannot justify a target by importing itself")
    portable(text,link["module"] if link else None)
    prefix = declaration(text,target)
    runtime = Runtime(version)
    name = short_id()
    folder = local(STATE / "jobs" / label(name))
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    (folder/"baseline.lean.txt").write_bytes(data)
    mod="LabProof"+name[5:] if link and link["unit"]=="local" else "Trial"
    src = folder/(mod+".lean")
    src.write_bytes(data)
    meta = dict(job=name, case="local", created=now(), lean=version, lock=runtime.lock,
                source=sha(data), file=str(src.relative_to(STATE.parent)), target=target,
                prefix=sha(prefix), evidence=evidence)
    if link:
        stage(folder,link)
        meta["using"]=link
    dump(folder/"job.json",meta)
    log_event(folder,{"op":"new",**meta})
    return Job(name)


def guard(job,data):
    if job.case != "local":
        return
    text = data.decode()
    portable(text,job.meta.get("using",{}).get("module"))
    prefix = declaration(text,job.meta["target"])
    require(sha(prefix)==job.meta["prefix"], "Declaration or its context changed")


def patch(job, current, request):
    require(isinstance(request,dict) and set(request)=={"replace","with","sha256"},
            "Expected one replacement and its current sha256")
    before,after=request["replace"],request["with"]
    require(isinstance(before,str) and isinstance(after,str) and before and before!=after, "No real change")
    data=job.data()
    require(sha(data)==current==request["sha256"],"Stale edit. Read the current diagnostics.")
    require(data.count(before.encode())==1,"Specify an unambiguous edit")
    changed=data.replace(before.encode(),after.encode())
    require(len(changed)<=2_000_000,"Edited file too large")
    guard(job,changed)
    temp=local(job.folder/("edit-"+secrets.token_hex(8)))
    with temp.open("xb") as f:
        f.write(changed)
    require(job.data()==data,"Concurrent edit")
    os.replace(temp,job.file)
