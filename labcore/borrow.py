"""Admit one named, replayed theorem by ID and stage just its pinned object closure."""
import re
from pathlib import Path

from .core import STATE, local, sha, require
from .p1_sources import digest


def resolve(ident, version):
    require(re.fullmatch(r"[0-9a-f]{24}",ident), "Use a locally replayed trial ID, not a source match")
    return trial_link(ident,version)


def closure(link):
    require(link["unit"]=="local","Only locally replayed trials have reusable objects")
    return trial_objects(link)


def stage(folder,link):
    base=local(folder/"borrow")
    base.mkdir(mode=0o700)
    for rel,f in closure(link).items():
        source=local(f["file"])
        data=source.read_bytes()
        require(sha(data)==f["sha256"],"Untrusted object "+rel)
        target=local(base/rel)
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open("xb") as out:
            out.write(data)


def checked_dir(job):
    link=job.meta["using"]
    require(link==resolve(link["id"],job.runtime.version) and job.runtime.lock==link["lock"],
            "Stale theorem or version")
    base=local(job.folder/"borrow")
    expected=closure(link)
    actual={str(p.relative_to(base)):digest(p) for p in base.rglob("*") if p.is_file()}
    require(actual=={k:v["sha256"] for k,v in expected.items()},"Copied dependency changed")
    return base


def persist_checked_module(job,obj,outcome):
    """Keep a local object only after successful replay of a trusted stand-alone trial."""
    require(outcome["replay"]["checker"]["ok"] and job.case=="local","Replay required")
    if "using" in job.meta:
        checked_dir(job)
    dependencies={}
    for folder in job.runtime.attached:
        for p in folder.rglob("*"):
            if p.is_file():
                dependencies[str(p.relative_to(folder))]=digest(p)
    root=local(job.folder/"objects"/outcome["olean"])
    root.mkdir(parents=True,mode=0o700,exist_ok=True)
    files={}
    for ext in (".olean",".olean.server",".olean.private",".ir",".ir.sig"):
        original=obj.with_suffix(ext)
        if not original.is_file():
            continue
        h=digest(original)
        dest=local(root/original.name)
        if not dest.exists():
            with dest.open("xb") as f:
                f.write(original.read_bytes())
        require(digest(dest)==h,"Stored proof object differs")
        files[dest.name]=h
    require(files.get(obj.name)==outcome["olean"] and not set(files).intersection(dependencies),
            "Object name collision")
    return dict(module=job.spec["module"],objects=files,dependencies=dependencies)


def trial_evidence(ident):
    from .experience import active_receipt
    from . import ledger
    row=next((r for r in ledger.rows() if r["id"]==ident),None)
    require(row and row["data"]["kind"]=="lean-check" and row["data"].get("lemma"),
            "Only a checked local lemma can be imported")
    data=row["data"]
    receipt=active_receipt(data)
    require(receipt and receipt.get("replay",{}).get("checker",{}).get("ok") and receipt.get("retained"),
            "Stale result or object unavailable. Recheck the original trusted trial with --replay.")
    symbol=data["lemma"]["name"]
    require(list(receipt["axioms"])==[symbol] and receipt["scope"]=="standalone-named-theorem",
            "Different trial owner")
    return data,receipt


def trial_link(ident,version):
    data,r=trial_evidence(ident)
    module=r["retained"]["module"]
    require(version==r["lean"] and re.fullmatch(r"Trial|LabProof[0-9a-f]{12}",module),
            "Library and trial have different Lean versions or modules")
    require(re.fullmatch(r"[A-Za-z_]\w*'*(?:\.[A-Za-z_]\w*'*)*",data["lemma"]["name"]),
            "Unsupported name syntax for reuse")
    return dict(id=ident,unit="local",module=module,theorem=data["lemma"]["name"],
                source=data["source"],object=r["olean"],lock=r["lock"],manifest=data["receipt"])


def trial_objects(link):
    data,r=trial_evidence(link["id"])
    require(data["receipt"]==link["manifest"] and r["olean"]==link["object"] and
            re.fullmatch(r"[a-f0-9]{64}",r["olean"]),"Receipt identity mismatch")
    base=local(STATE/"jobs"/data["job"])
    result={}
    for how,folder in [("objects",base/"objects"/r["olean"]),("dependencies",base/"borrow")]:
        for name,h in r["retained"][how].items():
            require(not Path(name).is_absolute() and ".." not in Path(name).parts and
                    name.endswith((".olean",".ir",".ir.sig",".olean.private",".olean.server")) and
                    name not in result,"Invalid object bundle")
            file=local(folder/name)
            require(file.is_relative_to(base),"Object path outside producer job")
            result[name]=dict(file=file,sha256=h)
    require(result.get(link["module"]+".olean",{}).get("sha256")==r["olean"],"Missing main object")
    return result
