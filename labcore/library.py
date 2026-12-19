"""Read-only offline search. Results are identifiers with scope, never executable suggestions."""
from contextlib import contextmanager
import json
import re
import sqlite3
import zlib

from .core import ROOT, RUNTIMES, label, load, local, require, sha
from .p1_sources import HOME, LOCK, digest
from .terms import terms, pattern, formula_words, short

INDEX=HOME/"library.sqlite"
CAPTIONS=load(ROOT/"catalog/p1-captions.json")
LEVELS={-1:"flagged",0:"source",1:"lean",2:"replayed"}
SELECT="""SELECT d.*,f.unit,f.path,f.module,f.sha,f.tracks,f.version,f.revision,f.origin,f.imports,f.artifact
          FROM declarations d JOIN files f ON d.fid=f.fid """
STOP=set("theorem lemma def let for the with no match are and iff of in from is as use using prove have show if where by найти доказать для как всех при на не об из по что или мне лемма лемму теорема нужен условии известно надо было этом это".split())


@contextmanager
def opened(path=None):
    index=local(path or INDEX)
    # A fresh checkout can serve a brief or trace without a write or a network call.
    if path is None and not index.exists():
        from .index import build
        db=sqlite3.connect(":memory:")
        try:
            build(db)
        except Exception:
            db.close()
            raise
    else:
        require(index.is_file(),"Unexpected library path")
        db=sqlite3.connect(index.as_uri()+"?mode=ro&immutable=1",uri=True)
    db.row_factory=sqlite3.Row
    try:
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        meta=metadata(db)
        require(meta["protocol"]==1 and (path is not None or meta["passed"]),"Provisional library")
        require(meta["sources"]==digest(LOCK) and meta["runtime"]==digest(ROOT/"catalog/runtimes.json")
                and meta["concepts"]==digest(ROOT/"catalog/p1-concepts.json")
                and meta["hints"]==digest(ROOT/"catalog/p1-hints.json"),"Library configuration changed")
        yield db
    finally:
        db.close()


def metadata(db):
    return json.loads(db.execute("SELECT value FROM config WHERE key='meta'").fetchone()[0])


def entry(db,ref):
    require(isinstance(ref,str) and 0<len(ref)<=320,"Invalid reference")
    if re.fullmatch("L[a-f0-9]{20}",ref):
        hits=db.execute(SELECT+"WHERE d.ref=?",(ref,)).fetchall()
    else:
        hits=db.execute(SELECT+"WHERE d.name=? COLLATE NOCASE ORDER BY d.strength DESC LIMIT 6",
                        (ref,)).fetchall()
    require(hits,"No such declaration")
    if len(hits)>1:
        raise ValueError("Specify an exact L id. Candidates "+", ".join(
            r["ref"]+" "+r["unit"]+":"+str(r["line"]) for r in hits))
    return hits[0]


def info(row,full=False):
    r=row
    text=r["type"] or (r["header"].lstrip(": ") if r["header"] else "(inferred in source)")
    result=dict(id=r["ref"],name=r["name"],kind=r["kind"],track=r["tracks"].strip("|").split("|"),
                module=r["module"],unit=r["unit"],line=r["line"],lean=r["version"],
                verification=LEVELS[r["strength"]],contract=bool(r["contract"]),
                statement=short(text.strip(),520),statement_kind="lean-type" if r["type"] else "source-header")
    if r["hint"]:
        result["meaning"]=CAPTIONS.get(r["name"],r["hint"])
    if r["axioms"] is not None:
        result["axioms"]=json.loads(r["axioms"])
    if r["private"]:
        result["private"]=True
    if r["flags"]!="[]":
        result["flags"]=json.loads(r["flags"])
    if r["context"] and not r["type"]:
        result["section"]=short(r["context"],240)
    if full:
        result.update(statement=text.strip(),file=r["path"],source_sha256=r["sha"],origin=r["origin"],
                      revision=r["revision"],last_line=r["last"],imports=json.loads(r["imports"]),
                      binders=r["binders"],target=r["target"],section=r["context"],
                      source_header=r["header"],doc=r["doc"],concepts=r["tags"].split(),
                      external_sample=json.loads(r["external"]),object_sha256=r["artifact"])
    return result


def body(db,row):
    compressed=db.execute("SELECT raw FROM text_store WHERE hash=?",(row["sha"],)).fetchone()[0]
    raw=zlib.decompress(compressed)
    require(sha(raw)==row["sha"],"Stored source changed")
    return raw


def describe(db,ref,include_source=False):
    r=entry(db,ref)
    d=info(r,True)
    topics={x["id"]:x for x in load(ROOT/"catalog/tracks.json")}
    d["related_articles"]=sorted({a for t in d["track"] for a in topics[t]["articles"]})
    d["copies"]=[dict(x) for x in db.execute(
        "SELECT unit,path,version FROM files WHERE sha=? AND fid<>? ORDER BY unit,path LIMIT 10",
        (r["sha"],r["fid"]))]
    d["copy_count"]=db.execute("SELECT count(*) FROM files WHERE sha=?",(r["sha"],)).fetchone()[0]
    d["module_sources"]=[dict(x) for x in db.execute(
        "SELECT unit,module,path FROM module_links m JOIN files f ON m.target=f.fid WHERE m.src=? LIMIT 30",
        (r["fid"],))]
    if include_source:
        lines=body(db,r).decode("utf-8-sig").splitlines()
        block="\n".join(lines[r["line"]-1:r["last"]])
        d["excerpt"]=short(block,7000)
        d["excerpt_clipped"]=len(block)>7000
    return d


def trace(db,ref,direction="uses",depth=1,limit=30):
    require(1<=depth<=5 and 1<=limit<=100 and direction in ("uses","used-by"),"Invalid trace bounds")
    origin=entry(db,ref)
    key=origin["ref"]
    left,right=("src","target") if direction=="uses" else ("target","src")
    visited={key}
    nodes={key:origin["name"]}
    edges=[]
    pending=[(key,0)]
    truncated=False
    while pending:
        item,dist=pending.pop(0)
        if dist>=depth:
            continue
        rows=db.execute(
            f"SELECT u.*,d.name FROM uses u JOIN declarations d ON u.{right}=d.ref "
            f"WHERE u.{left}=? ORDER BY d.name LIMIT ?",(item,limit+1))
        for r in rows:
            if len(edges)>=limit:
                truncated=True
                break
            edges.append({"from":r["src"],"to":r["target"],"kind":r["edge"]})
            nodes[r[right]]=r["name"]
            if r[right] not in visited:
                pending.append((r[right],dist+1))
                visited.add(r[right])
        if truncated:
            break
    return dict(root=key,scope="direct Lean references between indexed declarations",
                available=origin["strength"]>0,nodes=nodes,edges=edges,truncated=truncated)


def _filters(track,version,quality,kind,hidden,origin):
    clauses=[]
    values=[]
    if track:
        clauses.append("instr(f.tracks,?)>0")
        values.append("|"+label(track)+"|")
    if version:
        require(version in RUNTIMES, "Unknown runtime")
        clauses.append("f.version=?")
        values.append(version)
    if not hidden:
        clauses.extend(["d.private=0","d.strength>=0"])
    conditions={"checked":"d.strength>=1","replayed":"d.strength=2","anchor":"d.contract=1",
                "source":"d.strength=0","any":"1"}
    require(quality in conditions,"Unrecognized evidence filter")
    clauses.append(conditions[quality])
    if kind:
        require(kind in ("theorem","definition"),"Invalid declaration kind")
        part="IN" if kind=="theorem" else "NOT IN"
        clauses.append(f"d.kind {part} ('theorem','lemma')")
    if origin:
        clauses.append("f.unit=?")
        values.append(origin)
    return " AND ".join(clauses),values


def search(db,query="",type_text="",track=None,version=None,quality="any",kind=None,hidden=False,
           origin=None,limit=5,exclude=None):
    require(isinstance(query,str) and isinstance(type_text,str) and len(query)+len(type_text)<=4096,
            "Query must be at most 4096 characters")
    query=query.strip()
    formula=type_text.strip()
    require(0<limit<=40 and (query or formula),"Specify a query or a Lean type")
    where,values=_filters(track,version,quality,kind,hidden,origin)
    if not formula and any(ch in query for ch in ("∣","∀","↔","%","≤",":=","=","→","ℕ","ℤ","ℝ","+","^","∑","∏")):
        formula=query
    tokens,tags=terms(query+" "+formula)
    meaningful=[w for w in tokens if w not in STOP]
    keys=list(dict.fromkeys([*tags,*meaningful]))[:30]
    pieces=formula_words(formula) if formula else ()
    keys+=list(pieces[:18])
    pool={}
    def accept(items):
        for item in items:
            if item["name"]!=exclude:
                pool[item["id"]]=item
    if query:
        for field in ("name","short"):
            accept(db.execute(SELECT+f"WHERE d.{field}=? COLLATE NOCASE AND "+where+
                              " ORDER BY d.strength DESC, d.contract DESC,d.ref LIMIT 80",[query,*values]))
    pat=pattern(formula)
    if pat:
        for column in ("shape","type_shape"):
            accept(db.execute(SELECT+f"WHERE d.{column}=? AND d.{column}<>'' AND "+where+
                              " ORDER BY d.strength DESC,d.contract DESC,d.ref LIMIT 90",[pat,*values]))
    if keys:
        exp=" OR ".join('"'+word.replace('"','""')+'"' for word in keys)
        sql=SELECT.replace("FROM declarations d","FROM lookup JOIN declarations d ON lookup.rowid=d.id")
        rank=" AND rank MATCH 'bm25(8.0,3.0,5.0,1.2,0.25)' ORDER BY rank LIMIT ?"
        accept(db.execute(sql+"WHERE lookup MATCH ? AND "+where+rank,[exp,*values,145]))
        if quality=="any" and not origin and not any(r["strength"]>0 for r in pool.values()):
            accept(db.execute(sql+"WHERE lookup MATCH ? AND d.strength>=1 AND "+where+rank,[exp,*values,40]))
    ranked=[]
    keywords=set(meaningful)
    contexts=set(tags)
    formula_set=set(pieces)
    numbers={w for w in meaningful if w.isdigit()}
    descriptive={w for w in meaningful if not w.isdigit()}
    for r in pool.values():
        evidence=[]
        match=0
        if query and "_" in r["short"] and r["short"].casefold() in query.casefold():
            match+=40
        if query and r["name"].casefold()==query.casefold():
            match+=150
            evidence.append("full-name")
        elif query and r["short"].casefold()==query.casefold():
            match+=95
            evidence.append("short-name")
        if pat and pat in (r["shape"],r["type_shape"]):
            match+=95
            evidence.append("formula-shape")
        if formula and formula in (r["target"],r["type"]):
            match+=35
            evidence.append("literal-text")
        title,head_tags=terms(r["short"]+" "+r["hint"])
        words,_=terms(r["name"]+" "+r["hint"]+" "+r["header"]+" "+r["type"][:1000]+" "+r["doc"])
        touched=keywords&set(words)
        anchors=keywords&set(title)
        common=contexts&set(r["tags"].split())
        related=contexts&set(head_tags)
        rare=sorted(common|touched)
        if not evidence and descriptive and not ((touched & descriptive) or common) and match<20:
            continue
        if not evidence and not common and any(len(w)>=4 for w in descriptive) and not any(
                len(w)>=3 for w in touched & descriptive):
            continue
        if not evidence and not common and not formula and len(descriptive)>=3 and len(touched)<2:
            continue
        if not evidence and numbers and not numbers.intersection(words):
            continue
        if formula and not evidence and numbers and not numbers.issubset(words):
            continue
        if touched:
            match+=16*len(touched)/len(keywords)+10*len(anchors)/len(keywords)
        if common:
            match+=30*len(common)/len(contexts)+14*len(related)/len(contexts)
        if formula_set:
            frags=set(formula_words(r["target"]))
            match+=32*len(frags&formula_set)/max(len(frags|formula_set),1)
        if not evidence and not rare and match<10:
            continue
        if not evidence and len(contexts)>=3 and len(common)<2 and len(touched)<2:
            continue
        named=set(re.findall(r"[A-Za-z_][A-Za-z0-9_']{3,}", query))
        if any(w in r["short"] or w in r["target"] for w in named):
            match+=7
        if query and query.casefold() in (r["doc"]+" "+r["hint"]).casefold():
            match+=4
        if r["strength"]>0:
            match+=6
        if r["strength"]==2:
            match+=1
        if r["contract"]:
            match+=2
        if r["kind"] in ("theorem","lemma"):
            match+=2
        if r["origin"]=="upstream":
            match-=2
        ranked.append((-match,r["name"],r["ref"],r,evidence,rare))
    out=[]
    seen=set()
    for neg,_,_,r,why,intersection in sorted(ranked):
        key=(r["sha"],r["name"],r["line"])
        if key in seen:
            continue
        seen.add(key)
        record=info(r)
        record["match"]=why or ["terms"]
        record["overlap"]=intersection[:12]
        out.append(record)
        if len(out)==limit:
            break
    return out
