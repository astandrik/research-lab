"""Bind literature, guarded hypotheses, counterexamples, experiments and replayed uses.

Edges describe the scope of evidence. No traversal here propagates proof status.
"""
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import json
import re

from .core import ROOT, Runtime, STATE, Job, canonical, label, load, local, require, sha
from .terms import short,terms,pattern
from .p1_parse import scan
from . import ledger, library, method_search

CONNECTIONS=ROOT/"catalog/p1-connections.json"
RELATIONS={"about","tests","motivates","limits","applies","cites","alternative","prerequisite","derived-from"}
OBSTACLES=ledger.OBSTACLES


def active_receipt(b):
    """Stored content and fresh outcome must still refer to the same job snapshot."""
    try:
        name=label(b["job"])
        rid=b["receipt"]
        require(re.fullmatch("[0-9a-f]{64}",rid),"Invalid receipt key")
        folder=local(STATE/"jobs"/name)
        metadata=load(folder/"job.json")
        receipt=load(folder/"receipts"/(rid+".json"))
        file=local(ROOT/metadata["file"])
        require(file.parent==folder and file.suffix==".lean" and file.stat().st_size<=2_000_000,name)
        require(metadata["job"]==receipt["job"]==name and receipt["ok"] and
                metadata["lock"]==receipt["lock"] and metadata["lean"]==receipt["lean"]==b["lean"]
                and sha(canonical(receipt))==rid and sha(file.read_bytes())==b["source"]==receipt["sha256"],
                "Stale verification snapshot")
        require(metadata["case"]==receipt["case"] and
                Runtime(b["lean"]).lock==receipt["lock"],"Changed case or runtime")
        if metadata["case"]=="local":
            require(metadata["target"] in receipt["axioms"] and receipt["prefix"]==metadata["prefix"]
                    and receipt.get("using")==metadata.get("using"), "Changed theorem")
        return receipt
    except (OSError,KeyError,TypeError,ValueError):
        return None


def declaration_for_job(job,outcome):
    if job.case!="local":
        return {}
    targets=[s for s in scan(job.data())[1] if s.name==job.meta["target"]]
    if len(targets)!=1 or targets[0].visibility!="public":
        return {}
    d=targets[0]
    if len(d.header)>3500 or any(mark in d.flags for mark in ("clipped","unsafe","sorry","admit")):
        return {}
    return {"lemma":dict(name=d.name,module=job.spec["module"],line=d.line,kind=d.kind,header=d.header,goal=d.target,
                         section=d.context,axioms=outcome["axioms"][d.name]),
            "reusable":bool(outcome.get("retained")),"imported":outcome.get("using",{}).get("id"),
            "direct":bool(outcome.get("direct_proof_reference"))}


def current(records=None):
    entries={r["id"]:r for r in (ledger.rows() if records is None else records)}
    retired=set()
    dependents=defaultdict(list)
    for key,row in entries.items():
        b=row["data"]
        if "replaces" in b:
            retired.add(b["replaces"])
        if b["kind"]=="lean-check" and not active_receipt(b):
            retired.add(key)
        for link in b.get("links",[]):
            if link["rel"] in ("applies","derived-from"):
                source=link["dst"]
                if source not in entries and re.fullmatch(r"[a-f0-9]{24}",source):
                    retired.add(key)
                dependents[source].append(key)
    # A changed premise needs a new check. Do not silently rebind a copied result.
    pending=list(retired)
    while pending:
        key=pending.pop()
        if entries.pop(key,None) is not None:
            pending.extend(dependents.get(key,()))
    return entries


def live_entries(records,query,formula,track,version,quality,kind,unit,exclude=None):
    if quality in ("anchor","source") or kind=="definition" or unit not in (None,"local"):
        return []
    keys,tags=terms(query+" "+formula)
    goal=pattern(formula)
    out=[]
    seen=set()
    for ident,item in sorted(records.items(),key=lambda pair:pair[1]["at"],reverse=True):
        b=item["data"]
        if b["kind"]!="lean-check" or not b.get("lemma") or b["lemma"]["name"]==exclude:
            continue
        d=b["lemma"]
        if (track and track!=ledger.track_id(b["track"])) or (version and b["lean"]!=version):
            continue
        if b["track"]=="lab-tests" and track!="lab-tests":
            continue
        r=active_receipt(b)
        if not r or (quality=="replayed" and not r.get("replay",{}).get("checker",{}).get("ok")):
            continue
        if (d["name"],b["source"]) in seen:
            continue
        seen.add((d["name"],b["source"]))
        words,concepts=terms(d["name"]+" "+d["header"]+" "+d["section"])
        found=set(keys)&set(words)
        semantic=set(tags)&set(concepts)
        exact=query.casefold() in (d["name"].casefold(),d["name"].split(".")[-1].casefold())
        match=bool(goal and goal==pattern(d["goal"]))
        if not (exact or match or (found or semantic) and len(found|semantic)>=min(2,max(len(keys),1))):
            continue
        out.append((2 if exact else 1 if match else 0,dict(
            id=ident,name=d["name"],kind=d["kind"],unit="local",track=[b["track"]],job=b["job"],
            lean=b["lean"],line=d["line"],module=d.get("module"),reusable=bool(r.get("retained")),
            source_sha256=b["source"],statement=short(d["header"],520),
            section=short(d["section"],240),axioms=d["axioms"],verification="replayed" if "replay" in r else "lean",
            contract=False,statement_kind="checked-file-header",match=["full-name" if exact else "formula-shape"
                                                                      if match else "terms"])))
    return [r for _,r in sorted(out,key=lambda x:-x[0])]


def search(db,query="",type_text="",track=None,version=None,quality="any",kind=None,
           hidden=False,origin=None,limit=5,exclude=None,records=None):
    track=ledger.track_id(track)
    static=library.search(db,query,type_text,track,version,quality,kind,hidden,origin,limit,exclude)
    recent=live_entries(current() if records is None else records,query.strip(),type_text.strip(),
                        track,version,quality,kind,origin,exclude)
    first=[s for s in recent if s["match"][0]!="terms"]
    rest=[s for s in recent if s["match"][0]=="terms"]
    return (first+static[:2]+rest[:1]+static[2:]+rest[1:])[:limit]


def graph_data(records):
    fixed=load(CONNECTIONS)
    nodes={x["id"]:x for x in fixed["nodes"]}
    links=list(fixed["links"])
    for paper in load(ROOT/"catalog/articles.json"):
        nodes[paper["id"]]=dict(id=paper["id"],kind="bibliography",title=paper["title"],
                               url=paper["url"],year=paper["year"],scope="catalog-only")
    for rid,record in records.items():
        b=record["data"]
        nodes[rid]=dict(id=rid,at=record["at"],**b)
        if "association" in b:
            links.append({**b["association"],"annotation":rid})
        for link in b.get("links",[]):
            links.append(dict(src=rid,**link))
        if b.get("direct") and b.get("imported"):
            links.append(dict(src=rid,rel="proof-reference",dst=b["imported"],
                              why="Direct reference checked in the proof term."))
    return nodes,links


def checked_binding(db,rid,nodes):
    if re.fullmatch(r"L[a-f0-9]{20}",rid):
        r=library.entry(db,rid)
        return dict(id=rid,kind="declaration",name=r["name"],unit=r["unit"],version=r["version"],
                    statement=short(r["type"] or r["header"],320),level=library.LEVELS[r["strength"]])
    require(rid in nodes,"No current evidence "+rid)
    return nodes[rid]


def bind(body,about,rel,why,retry):
    if retry:
        require(body["kind"] in OBSTACLES,"A retry condition belongs to a blocked or negative result")
        body["retry_if"]=ledger.clean(retry,420)
    if not about:
        require(not why and rel=="about","A relationship requires --about")
        return body
    require(rel in RELATIONS and 1<=len(about)<=10 and len(set(about))==len(about),"Invalid relationship")
    if body["kind"] in OBSTACLES:
        require(why and retry,"Supply --reason and --retry-if for a linked refusal")
    nodes,_=graph_data(current())
    links=[]
    with library.opened() as db:
        for rid in sorted(about):
            checked_binding(db,rid,nodes)
            require(rid!=body.get("replaces"),"Do not link to a superseded entry")
            links.append(dict(rel=rel,dst=rid,why=ledger.clean(why or body["scope"],680)))
    body["links"]=links
    return body


def related(db,origins,depth=1,limit=20,records=None):
    require(1<=depth<=4 and 1<=limit<=80,"Invalid evidence walk bounds")
    entries=current() if records is None else records
    starting=list(dict.fromkeys(origins))
    if not any(entries.get(i,{}).get("data",{}).get("track")=="lab-tests" for i in starting):
        entries={rid:e for rid,e in entries.items() if e["data"]["track"]!="lab-tests"}
    nodes,links=graph_data(entries)
    selected={k:checked_binding(db,k,nodes) for k in starting}
    todo=[(k,0) for k in starting]
    adj=defaultdict(list)
    for n,edge in enumerate(links):
        adj[edge["src"]].append((n,edge["dst"]))
        adj[edge["dst"]].append((n,edge["src"]))
    used={}
    truncated=False
    while todo:
        key,level=todo.pop(0)
        if level>=depth:
            continue
        for num,other in adj[key]:
            if num in used:
                continue
            if len(used)==limit:
                truncated=True
                break
            if other not in selected:
                if other not in nodes and not re.fullmatch(r"L[a-f0-9]{20}",other):
                    # Withdrawn or superseded notes do not propagate through the graph.
                    continue
                selected[other]=checked_binding(db,other,nodes)
                todo.append((other,level+1))
            used[num]=links[num]
    return dict(nodes=list(selected.values()),links=list(used.values()),truncated=truncated,
                scope="Research context only. Traverse formal references with lab trace.")


def methods(query="",track=None,limit=5):
    require(1<=limit<=20,"Use a limit from 1 to 20")
    track=ledger.track_id(track)
    words,concepts=terms(query)
    scored=[]
    for item in load(CONNECTIONS)["nodes"]:
        if item["kind"]!="method" or track and track!=item["track"]:
            continue
        w,c=terms(item["title"]+" "+item["finding"]+" "+item["theorem"]+" "+item["scope"])
        score=len(set(words)&set(w))+2*len(set(concepts)&set(c))
        if query and not score and query!=item["id"]:
            continue
        scored.append((100 if query==item["id"] else score,item["id"],item))
    return [m for _,_,m in sorted(scored,reverse=True)[:limit]]


def question_terms(text):
    # Keep compound identifiers intact. Separate numbers such as 10 and 61 are weak signals.
    identifiers = set(re.findall(r"\b(?:\d+_\d+|[a-z]+\d{3,}|[a-z]{3,}(?:\.[a-z]{3,})+)\b",text.casefold()))
    words = ledger.topic_words(ledger.keywords(text))
    roots = {word[:6] for word in words if len(word)>=6 and word.isalpha()}
    return identifiers, roots


def question_leads(query, track, stage, candidates, limit):
    """Only suggest questions for inspection. Never infer a fact or change a track."""
    ids, roots = question_terms(query)
    if not ids and len(roots)<2:
        return []
    ranked = []
    for key,when,topic,b in candidates:
        other,words = question_terms(b["question"])
        shared = len(ids & other)
        overlap = len(roots & words)
        if not shared and (overlap<2 or (ids and other)):
            continue
        score = (shared, overlap, stage==b["stage"])
        ranked.append((score,datetime.fromisoformat(when),key,topic,b))
    if any(row[3]==track for row in ranked):
        ranked = [row for row in ranked if row[3]==track]
    if len({row[3] for row in ranked}) != 1:
        return []
    return [dict(id=k,kind=b["kind"],question=short(b["question"],160),
                 **({"source_track":topic} if topic!=track else {}))
            for _,_,k,topic,b in sorted(ranked,reverse=True)[:min(2,limit)]]


def available_notes(records,track):
    for key,row in records.items():
        obj=row["data"]
        if obj["kind"]=="lean-check" or (obj.get("track")=="lab-tests" and track!="lab-tests"):
            continue
        if obj.get("links") and not any(x["dst"] in records or
               re.fullmatch(r"L[0-9a-f]{20}|Q-.+|O-.+|E-.+|M-.+|P\d+",x["dst"]) for x in obj["links"]):
            continue
        topic=ledger.track_id(obj["track"])
        yield key,row["at"],topic,obj


def summary(db,query="",track=None,version=None,formula="",limit=3,exclude=None,stage="lean"):
    track=ledger.track_id(track)
    records=current()
    results=[]
    if (query or formula) and stage not in ("paused","retro","publication"):
        args=dict(version=version,kind="theorem",limit=min(limit,4),exclude=exclude,records=records)
        if track:
            results=search(db,query,formula,track=track,**args)
        if not results:
            results=search(db,query,formula,**args)
    ids=[r["id"] for r in results[:3]]
    direct=related(db,ids,1,16,records) if ids else dict(nodes=[],links=[])
    connected={n["id"]:n for n in direct["nodes"] if n["id"] not in ids}
    notes=[]
    fallback=[]
    questions=[]
    transfers=[]
    keywords,tags=terms(query+" "+formula)
    keywords=ledger.topic_words(keywords)
    name=query.strip().casefold()
    query_topic=ledger.track_id(name)
    for key,when,topic,obj in available_notes(records,track):
        same=track and topic==track
        if (query and stage not in ("paused","retro","publication")
                and obj["kind"] not in ("hypothesis","question","checkpoint")
                and obj.get("provenance")!="reported-only" and "association" not in obj):
            questions.append((key,when,topic,obj))
        outside=track and not same and key not in connected
        named=bool(name) and (query_topic==topic or name in (obj.get("title","").casefold(),obj["question"].casefold()))
        words,patches=terms(ledger.note_text(obj))
        common=keywords.intersection(words)
        if outside:
            if stage in ("retro","publication","paused") or obj["kind"] not in ("lesson","negative","measurement","paper"):
                continue
            if obj.get("provenance")=="reported-only" or not (named or sum(t.isalpha() and len(t)>2 for t in common)>=2):
                continue
        # Include topic synonyms, without counting a topic label alone as a match.
        if same and track not in name:
            patches+=terms(track)[1]
        matched=set(tags).intersection(patches)
        focused=same or (stage!="start" and stage==obj["stage"])
        relevant=named or common or key in connected or len(matched)>=(1 if focused else 2)
        if (query or formula) and not relevant:
            if (same and (keywords or tags) and stage not in ("paused","retro","publication")
                    and (stage=="start" or stage==obj["stage"])
                    and obj["kind"] not in ("hypothesis","question","checkpoint")
                    and obj.get("provenance")!="reported-only" and "association" not in obj):
                fallback.append((datetime.fromisoformat(when),key,obj))
            continue
        if not query and not formula and not (same or stage==obj["stage"]):
            continue
        score=35*int(key in connected)+16*int(bool(same))+6*int(stage==obj["stage"])
        score+=len(common)+2*len(matched)+(4 if obj["kind"] in OBSTACLES else 0)
        # Prioritize direct matches for this step over indirect hints from suggested lemmas.
        direct_match=len(common)>=2 and (stage=="start" or stage==obj["stage"])
        candidates=transfers if outside else notes
        candidates.append(((named,direct_match,score),when,key,obj))
    if not notes and transfers:
        notes.append(max(transfers))
    picked=[]
    for _,_,key,b in sorted(notes,reverse=True)[:min(4,limit+1)]:
        item=dict(id=key,kind=b["kind"],finding=short(b["finding"],275),scope=short(b["scope"],230),
                  next=short(b.get("retry_if",b["next"]),230))
        if track and ledger.track_id(b["track"])!=track:
            item["source_track"]=ledger.track_id(b["track"])
        if "provenance" in b:
            item["provenance"]=b["provenance"]
        if b.get("links") and b["kind"] in OBSTACLES:
            item["reason"]=b["links"][0]["why"]
        if b["kind"]=="paper":
            item.update(url=b["url"],locator=b["evidence"])
        picked.append(item)
    applicable=[m for m in connected.values() if m["kind"]=="method"]
    result=dict(methods=applicable[:1],suggestions=[{k:(short(str(v),275) if k=="statement" else v) for k,v in r.items()
                              if k in ("id","name","module","verification","statement","lean","contract","unit")}
                             for r in results],experience=picked,
                linked=[n["id"] for n in direct["nodes"] if n["id"] not in ids and n["id"] not in records][:8])
    # Prefer a content match to the existing same-track, same-stage recency fallback.
    leads = question_leads(query,track,stage,questions,limit) if not picked and questions else []
    if leads:
        result["fallback"] = leads
    elif fallback and not picked:
        result["fallback"]=[dict(id=k,kind=b["kind"],question=short(b["question"],160))
                            for _,k,b in sorted(fallback,reverse=True)[:min(2,limit)]]
    omit={r["id"] for r in picked + result.get("fallback",[])}
    leads=method_search.leads(query,track,stage,questions,omit,limit)
    if leads:
        result["method_leads"]=leads
    return result


def automatic(query="",track=None,version=None,formula="",limit=3,exclude=None,stage="lean"):
    if stage=="paused":
        return {}
    try:
        with library.opened() as db:
            # FTS ranking can spill to a temp file in a read-only agent sandbox.
            db.execute("PRAGMA temp_store=MEMORY")
            return summary(db,query[:1200],track,version,formula[:2000],limit,exclude,stage)
    except (ValueError,OSError,KeyError,library.sqlite3.Error) as exc:
        # An advisory failure must never be presented as an empty search or a completed proof.
        return {"unavailable":str(exc)[:200]}


def for_job(job,track):
    if job.case!="local":
        return automatic(job.spec["theorems"][0],track or job.case,job.runtime.version)
    named=job.meta["target"]
    defs=[d for d in scan(job.data())[1] if d.name==named]
    goal=defs[0].target if len(defs)==1 else ""
    return automatic(named,track,job.runtime.version,goal,exclude=named)


def arguments(sub):
    rel=sub.add_parser("relate",help="Annotate a scoped relation between two existing records")
    rel.add_argument("source")
    rel.add_argument("relation",choices=sorted(RELATIONS))
    rel.add_argument("target")
    rel.add_argument("--track",type=ledger.track_label,required=True)
    rel.add_argument("--reason",required=True)
    rel.add_argument("--replaces")
    method=sub.add_parser("methods",help="Short mathematical approaches tied to named Lean declarations")
    method.add_argument("query",nargs="?",default="")
    method.add_argument("--track")
    method.add_argument("--cross", action="store_true",
                        help="Suggest up to two checks from other tracks for a specific obstacle")
    method.add_argument("--limit",type=int,default=5)
    sub.add_parser("library",help="Show indexed sources and evidence counts")
    q=sub.add_parser("search",help="Look up names, mathematical terms and/or Lean types")
    q.add_argument("query",nargs="?",default="")
    q.add_argument("--type",dest="type_text",default="",help="Lean statement or conclusion")
    q.add_argument("--track")
    q.add_argument("--lean",choices=library.RUNTIMES)
    q.add_argument("--only",choices=("any","checked","replayed","anchor","source"),default="any")
    q.add_argument("--kind",choices=("theorem","definition"))
    q.add_argument("--unit")
    q.add_argument("--limit",type=int,default=5)
    q.add_argument("--include-hidden",action="store_true",help="Include flagged and private headers")
    p=sub.add_parser("lemma",help="Exact declaration, source and its research context")
    p.add_argument("ref")
    p.add_argument("--source",action="store_true",help="Include a bounded source excerpt")
    for subcmd,desc in (("trace","Direct Lean dependencies between indexed declarations"),
                        ("trail","Walk research evidence and annotated references")):
        p=sub.add_parser(subcmd,help=desc)
        p.add_argument("ref")
        p.add_argument("--limit",default=20,type=int)
        p.add_argument("--depth",default=1 if subcmd=="trace" else 2,type=int)
        if subcmd=="trace":
            p.add_argument("--direction",choices=["uses","used-by"],default="uses")


def handle(args):
    if args.cmd=="methods":
        if args.cross:
            require(args.track and args.query.strip() and 1 <= args.limit <= 20,
                    "Use methods --cross --track TOPIC 'specific obstacle' and a limit of 1 to 20")
            track = ledger.track_label(args.track)
            return method_search.leads(args.query, track, "blocked",
                                       list(available_notes(current(), track)), (), args.limit)
        return methods(args.query,args.track,args.limit)
    with library.opened() as db:
        if args.cmd=="relate":
            require(args.source!=args.target,"Choose two distinct records")
            nodes,_=graph_data(current())
            for key in (args.source,args.target):
                checked_binding(db,key,nodes)
            if args.replaces:
                require(args.replaces in nodes and "association" in nodes[args.replaces],
                        "Reference the previous annotation")
            reason=ledger.clean(args.reason)
            b=ledger.note(args.track,"Relationship between observations",reason,
                          "A manual relationship does not upgrade verification.",
                          "Compare assumptions before reuse.",args.source+" / "+args.target,
                          "proof","observation",args.replaces)
            b["association"]=dict(src=args.source,rel=args.relation,dst=args.target,why=reason)
            return ledger.publish(b)
        if args.cmd=="library":
            m=library.metadata(db)
            return dict(asof=m["created"],stats=m["stats"],methods=len(methods(limit=20)),live=len({
                            (a["data"]["lemma"]["name"], a["data"]["source"], a["data"]["lean"])
                            for a in current().values() if a["data"]["track"]!="lab-tests"
                            and a["data"].get("lemma")}),
                        scope="Statements are indexed by location. Only matching receipts attest checks.")
        if args.cmd=="search":
            found=search(db,args.query,args.type_text,args.track,args.lean,args.only,args.kind,
                         args.include_hidden,args.unit,args.limit)
            return dict(matches=found,warning="Similarity is a candidate only. Inspect conditions and version.")
        if args.cmd=="trace":
            return library.trace(db,args.ref,args.direction,args.depth,args.limit)
        if args.cmd=="trail":
            return related(db,[args.ref],args.depth,args.limit)
        if re.fullmatch("[0-9a-f]{24}",args.ref):
            records=current()
            b=records.get(args.ref,{}).get("data",{})
            require("lemma" in b and b["kind"]=="lean-check","Missing or stale checked trial")
            r=dict(id=args.ref,**b)
            if args.source:
                job=Job(b["job"])
                require(sha(job.data())==b["source"],"Source drift")
                r["excerpt"]=short(job.data().decode(),7000)
            r["context"]=related(db,[args.ref],records=records)
            return r
        d=library.describe(db,args.ref,args.source)
        d["context"]=related(db,[d["id"]])
        d["direct"]=library.trace(db,d["id"])
        return d


def save_replay(job,verified):
    """A validated response is a finite calculation. A submitter's identity is not attested."""
    from .handoff import QUESTIONS
    question=QUESTIONS[job.case]
    body=ledger.note(job.case,question["claim"],
           f"Finite calculation agreed. Inputs {verified['enumerated']}, applicable {verified['applicable']}.",
           question["domain"]+" Bounded result with no verified author identity.",
           "Check the general theorem separately.",
           "request "+verified["request_id"]+" / response "+verified["answer"],"openresearch","experiment")
    body.update(provenance=verified["provenance"],input_sha256=verified["sha256"],finite_only=True)
    body["links"]=[dict(rel="tests",dst="Q-DOUBLE",why="Bounded projection of the demo claim.")]
    return ledger.publish(body)
