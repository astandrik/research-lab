"""Local research-lab commands. Interactive sessions speak JSON lines on stdout."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys

from . import ledger, experience
from .core import CASES, ROOT, RUNTIMES, Job, Runtime, canonical, load, local, require, seed, sha
from .fresh import check
from .m5 import diagnostic
from .handoff import prepare, review
from .lsp import Server
from .verify import verify, conditions
from .standalone import copy_source, guard, patch, short_id


def emit(data):
    print(json.dumps(data, ensure_ascii=False, separators=(",", ":")),flush=True)


def info(job):
    stamp = job.stamp()
    current = []
    old = 0
    root = local(job.folder / "receipts")
    contract,_ = conditions(job)
    if root.exists():
        for path in sorted(root.glob("*.json")):
            receipt = load(path)
            require(sha(canonical(receipt)) == path.stem, "Modified receipt")
            if (receipt["sha256"]==stamp["sha256"] and receipt["lock"]==stamp["lock"]
                    and receipt["contract"]==contract["sha256"] and receipt["ok"]):
                current.append(dict(receipt=path.stem,when=receipt["when"],replayed="replay" in receipt))
            else:
                old += 1
    return dict(**stamp,current=current,other_revisions=old)


def finish(job, replay=False, track=None):
    try:
        receipt,identity=verify(job,replay)
    except (ValueError,OSError,subprocess.SubprocessError,RuntimeError) as exc:
        from .core import log_event
        log_event(job.folder,dict(op="verify",ok=False,reason=type(exc).__name__,sha256=sha(job.data())))
        raise
    saved=ledger.stamp(job,receipt,identity,track)
    emit(dict(op="fresh",job=receipt["job"],sha256=receipt["sha256"],ok=True,
              scope=receipt["scope"],lean=receipt["lean"],axioms=receipt["axioms"],
              saved=saved,receipt=identity,replay="replay" in receipt,seconds=receipt["seconds"]))


def session(job, replay=False, track=None):
    verify_on_exit=False
    engine=diagnostic(job, "session")
    no_delay=job.runtime.version in ("4.33.1","4.37.0") and os.getenv("RESEARCH_LAB_STOCK")!="1"
    with ExitStack() as stack:
        try:
            server=stack.enter_context(Server(job,engine,no_delay=no_delay))
            result=server.check()
            if (engine or no_delay) and result["fatal"]:
                raise RuntimeError("Optimized worker failed during startup")
        except (OSError,RuntimeError,ValueError,subprocess.SubprocessError):
            if not engine and not no_delay:
                raise
            stack.close()
            server=stack.enter_context(Server(job))
            result=server.check()
        emit(result)
        for raw in sys.stdin:
            fields = raw.strip().split()
            if fields in (["quit"],["finish"]):
                verify_on_exit=fields==["finish"]
                break
            if raw.lstrip().startswith("{"):
                try:
                    patch(job,server.last,json.loads(raw))
                except (KeyError,ValueError,TypeError) as exc:
                    emit(dict(op="rejected",error=str(exc),sha256=server.last))
                    continue
                result=server.check()
                emit(result)
                continue
            if fields == ["check"]:
                result=server.check()
                emit(result)
            elif fields == ["status"]:
                emit(info(job))
            elif fields and fields[0]=="goal" and len(fields) in (2,3):
                try:
                    report=server.goal(int(fields[1]),int(fields[2]) if len(fields)==3 else 1)
                    if report["goals"]:
                        formula=report["goals"][0].split("⊢")[-1].strip()
                        report["library"]=experience.automatic(track=track or job.case,formula=formula,
                            version=job.runtime.version,exclude=job.meta.get("target"))
                    emit(report)
                except (ValueError,IndexError) as exc:
                    emit({"error":str(exc)})
            elif fields:
                emit({"error":"Use check, status, goal LINE [COLUMN], a JSON replacement, finish or quit"})
    emit(dict(op="closed",job=job.meta["job"],version=server.version))
    if not result["ok"] or result["sha256"]!=sha(job.data()):
        return 1
    if verify_on_exit:
        finish(job,replay,track)
    return 0


def recall(args):
    from .core import STATE
    from .standalone import pinned, read_regular
    link=None
    if args.source:
        require(args.target and args.source.suffix==".lean", "Name the theorem and its source")
        digest=sha(read_regular(args.source, 2_000_000))
        version,evidence=pinned(args.project,args.lean,args.source)
        if args.using:
            from .borrow import resolve
            link=resolve(args.using,version)
    else:
        require(args.case and not args.target and not args.project and not args.using, "Select a known case or source")
        digest=sha(seed(args.case))
        version=args.lean or CASES[args.case]["anchor_version"]
        evidence=None
    runtime=Runtime(version)
    hits=[]
    for item in local(STATE/"jobs").glob("lean-*/job.json"):
        m=load(item)
        if (m.get("source")==digest and m.get("lock")==runtime.lock
                and m.get("target")==args.target and m.get("evidence")==evidence and m.get("using")==link
                and m.get("case")==("local" if args.source else args.case)):
            hits.append((m["created"], item.parent.name))
    recent=[info(Job(key)) for _,key in sorted(hits,reverse=True)[:3]]
    emit(dict(sha256=digest,lean=version,matching_jobs=len(hits),latest=recent))


def options():
    parser = argparse.ArgumentParser(prog="./lab",description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    ledger.arguments(sub)
    experience.arguments(sub)
    sub.add_parser("list",help="List research tracks and available examples")
    sub.add_parser("show",help="Print an inventory card with its evidence").add_argument("track")
    sub.add_parser("doctor",help="Check compiler and package fingerprints").add_argument("--lean",choices=RUNTIMES)
    for cmd,desc in (("recall","Find matching recent trials by input, target and toolchain"),
                     ("agent","Open or resume an isolated trial. Finish with a fresh audit.")):
        agent=sub.add_parser(cmd,help=desc)
        source=agent.add_mutually_exclusive_group(required=True)
        source.add_argument("--source",type=Path,help="One trusted, standalone Lean file")
        source.add_argument("--case",choices=CASES)
        if cmd=="agent":
            source.add_argument("--resume",metavar="JOB")
        agent.add_argument("--using",help="Exact id of a replayed theorem explicitly imported by --source")
        agent.add_argument("--target",help="Fully qualified name of the theorem in --source")
        agent.add_argument("--project",type=Path,help="Directory with the original lean-toolchain")
        agent.add_argument("--lean",choices=RUNTIMES,help="Pin for an isolated draft or built-in case")
    agent=sub.choices["agent"]
    agent.add_argument("--track",type=ledger.track_label,help="Research track to store this check under")
    agent.add_argument("--once",action="store_true",help="Only a fresh verification, no LSP")
    agent.add_argument("--replay",action="store_true",help="Replay as part of finish")
    new=sub.add_parser("new",help="Copy an immutable example into a new isolated job")
    new.add_argument("job")
    new.add_argument("--case",choices=CASES,required=True)
    new.add_argument("--lean",choices=RUNTIMES,help="Default: the pinned version of the example")
    for name,desc in [
        ("status","Show source hash and current verification receipts"),
        ("session","Open one interactive foreground server, stdin: check / goal / status / quit"),
        ("check","One fresh CLI check, no formal acceptance receipt"),
        ("verify","Rebuild, reimport, check frozen statements and allowed axioms"),
        ("request","Write a local question packet without sending it"),
        ("review","Compare reply.json with an independent finite calculation")]:
        p=sub.add_parser(name,help=desc)
        p.add_argument("job")
        if name=="verify":
            p.add_argument("--replay", action="store_true", help="Also run this SDK's leanchecker")
        if name=="review":
            p.add_argument("request_id")
    return parser.parse_args()


def main():
    args=options()
    if args.cmd in ("library","search","lemma","trace","trail","relate","methods"):
        emit(experience.handle(args))
        return 0
    if args.cmd in ("brief","history","find","note","paper"):
        emit(ledger.handle(args))
        return 0
    if args.cmd in ("list","show"):
        tracks=load(ROOT/"catalog/tracks.json")
        if args.cmd=="list":
            for t in tracks:
                print(f"{t['id']:14} {t['name']}" + ("    [Lean]" if t["case"] else ""))
        else:
            selected=next((t for t in tracks if t["id"]==ledger.track_id(args.track)),None)
            require(selected, "No such track. Use ./lab list")
            articles=[a for a in load(ROOT/"catalog/articles.json") if a["id"] in selected["articles"]]
            repos=load(ROOT/"catalog/repositories.json")
            emit(dict(track=selected,articles=articles,case=CASES.get(selected["case"]),
                      repos={a["repo"]:repos[a["repo"]] for a in articles if "repo" in a}))
        return 0
    if args.cmd=="doctor":
        for case in CASES:
            seed(case)
        from .core import STATE
        versions = [args.lean] if args.lean else [
            v for v in RUNTIMES if local(STATE / "runtime" / v / "ready.json").is_file()]
        require(versions, "Install a trusted SDK with scripts/install_runtime.py first")
        for version in versions:
            emit(Runtime(version).doctor())
        return 0
    if args.cmd=="recall":
        recall(args)
        return 0
    if args.cmd=="agent":
        if args.source:
            require(args.target, "For a standalone source specify --target")
            job=copy_source(args.source,args.project,args.lean,args.target,args.using)
        else:
            require(not args.project and not args.target and not args.using,"Use --project, --target and --using with --source only")
            if args.resume:
                require(not args.lean,"Resume cannot change the runtime")
                job=Job(args.resume)
            else:
                job=Job.create(short_id(),args.case,args.lean or CASES[args.case]["anchor_version"])
        with job.exclusive():
            emit(dict(op="ready",**job.stamp(),library=experience.for_job(job,args.track)))
            guard(job,job.data())
            job.deps()
            if args.once:
                finish(job,args.replay,args.track)
                return 0
            return session(job,args.replay,args.track)
    if args.cmd=="new":
        job=Job.create(args.job, args.case, args.lean or CASES[args.case]["anchor_version"])
        emit(info(job))
        return 0
    job=Job(args.job)
    if args.cmd=="status":
        emit(info(job))
        return 0
    with job.exclusive():
        if args.cmd=="session":
            return session(job)
        if args.cmd=="check":
            result,log=check(job,diagnostic(job,"check"))
            emit(dict(**result,diagnostics=log[:2000]))
            return 0 if result["ok"] else 1
        if args.cmd=="verify":
            result,identity=verify(job,args.replay)
            saved=ledger.stamp(job,result,identity)
            emit(dict(saved=saved,receipt=identity,**result))
        if args.cmd in ("request","review"):
            require(job.case in CASES,"No registered finite check for this local target")
        if args.cmd=="request":
            req,directory=prepare(job)
            emit(dict(sent=False,request_id=req["request_id"],folder=str(directory.relative_to(ROOT)),
                      share_only=["QUESTION.md","request.json","response-template.json"]))
        if args.cmd=="review":
            checked=review(job,args.request_id)
            indexed=experience.save_replay(job,checked)
            emit(dict(**checked,saved=indexed))
    return 0


def run():
    for sig in (signal.SIGHUP,signal.SIGTERM):
        signal.signal(sig,lambda num,_:sys.exit(128+num))
    try:
        return main()
    except KeyboardInterrupt:
        return 130
    except (ValueError,KeyError,OSError,RuntimeError,subprocess.SubprocessError,EOFError,sqlite3.Error) as exc:
        print(json.dumps({"error":str(exc)},ensure_ascii=False),file=sys.stderr)
        return 2
