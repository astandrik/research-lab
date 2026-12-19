"""Small source index for offline use. Verified trials enter through the receipt ledger."""
import json
from types import SimpleNamespace
import zlib

from .core import ROOT, load, local, require, now, sha, canonical
from .p1_sources import LOCK, digest
from .p1_parse import scan
from .terms import terms, HINTS, pattern, formula_words

SCHEMA="""
CREATE TABLE config(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE text_store(hash TEXT PRIMARY KEY, raw BLOB NOT NULL) WITHOUT ROWID;
CREATE TABLE files(
 fid TEXT PRIMARY KEY, unit TEXT NOT NULL, path TEXT NOT NULL, module TEXT NOT NULL,
 sha TEXT NOT NULL REFERENCES text_store(hash), tracks TEXT NOT NULL, version TEXT NOT NULL,
 revision TEXT NOT NULL, imports TEXT NOT NULL, origin TEXT NOT NULL, artifact TEXT,
 UNIQUE (unit,path));
CREATE TABLE module_links(src TEXT, target TEXT, PRIMARY KEY (src,target)) WITHOUT ROWID;
CREATE TABLE declarations(
 id INTEGER PRIMARY KEY, ref TEXT UNIQUE NOT NULL, fid TEXT REFERENCES files(fid),
 name TEXT NOT NULL, short TEXT NOT NULL, kind TEXT NOT NULL, line INT NOT NULL, last INT NOT NULL,
 private INT NOT NULL, flags TEXT NOT NULL, binders TEXT, target TEXT, header TEXT, context TEXT, doc TEXT,
 hint TEXT, type TEXT, axioms TEXT, external TEXT, strength INT NOT NULL, contract INT NOT NULL,
 shape TEXT, type_shape TEXT, tags TEXT, UNIQUE(fid,name,line));
CREATE TABLE uses(src TEXT,target TEXT,edge TEXT,PRIMARY KEY (src,target)) WITHOUT ROWID;
CREATE VIRTUAL TABLE lookup USING fts5(title, words, concepts, formula, context, content='',tokenize='unicode61 remove_diacritics 0',detail=full);
"""
INDEXES="""
CREATE INDEX file_by_mod ON files(unit,module);
CREATE INDEX file_by_hash ON files(sha);
CREATE INDEX by_short ON declarations(short COLLATE NOCASE);
CREATE INDEX by_name ON declarations(name COLLATE NOCASE);
CREATE INDEX by_file ON declarations(fid,line);
CREATE INDEX by_form ON declarations(shape) WHERE shape<>'';
CREATE INDEX by_type ON declarations(type_shape) WHERE type_shape<>'';
CREATE INDEX by_use ON uses(target);
CREATE INDEX by_user ON module_links(target);
"""
fmt=lambda obj: json.dumps(obj,ensure_ascii=False,separators=(",",":"))


def add_header(db,source,d):
    ref="L"+sha(canonical([source.key,d.name,d.line]))[:20]
    private=int(d.visibility=="private")
    suspect=set(d.flags)&{"unsafe","sorry","sorryAx","admit","native_decide","axiom","clipped","unparsed"}
    strength=-1 if suspect else 0
    hint=HINTS.get(d.name,"")
    key=pattern(d.target)
    words,topics=terms(" ".join([d.name,d.target,d.binders,hint,d.doc]))
    title,primary=terms(d.name.split(".")[-1]+" "+hint)
    all_tags=sorted(set(topics)|set(primary))
    ident=db.execute("INSERT INTO declarations(ref,fid,name,short,kind,line,last,private,flags,binders,"
                     "target,header,context,doc,hint,type,axioms,external,strength,contract,shape,type_shape,tags)"
                     " VALUES ("+",".join("?"*23)+")",
                     (ref,source.key,d.name,d.name.split(".")[-1],d.kind,d.line,d.end_line,private,
                      fmt(sorted(set(d.flags)|suspect)),d.binders,d.target,d.header,d.context,d.doc,
                      hint,"",None,fmt([]),strength,0,key,"",
                      " ".join(all_tags))).lastrowid
    exprs=formula_words(d.target) if d.target else ()
    context,_=terms(" ".join([source.unit,source.module,*source.tracks,d.context]),limit=36)
    db.execute("INSERT INTO lookup(rowid,title,words,concepts,formula,context) VALUES(?,?,?,?,?,?)",
               (ident," ".join(title)," ".join(words)," ".join(all_tags)," ".join(exprs)," ".join(context)))


def build(db):
    db.execute("PRAGMA temp_store=MEMORY")
    db.executescript(SCHEMA)
    count=0
    files=load(LOCK)
    tracks={r["id"] for r in load(ROOT/"catalog/tracks.json")}
    for item in files:
        src=SimpleNamespace(**item)
        path=local(ROOT/src.path)
        require(path.is_relative_to(ROOT/"examples"),"Only explicit examples can be indexed")
        require(src.tracks and set(src.tracks)<=tracks,"Unknown track")
        data=path.read_bytes()
        digest_id=sha(data)
        require(digest_id==src.sha256,"Example content changed")
        src.key=sha(canonical([src.unit,src.path,digest_id]))
        imports,decls=scan(data)
        db.execute("INSERT OR IGNORE INTO text_store VALUES(?,?)",(digest_id,zlib.compress(data,3)))
        db.execute("INSERT INTO files VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (src.key,src.unit,src.path,src.module,digest_id,"|"+"|".join(src.tracks)+"|",
                    src.version,digest_id,fmt(imports),"example",None))
        for declaration in decls:
            add_header(db,src,declaration)
            count+=1
    db.executescript(INDEXES)
    meta=dict(protocol=1,created=now(),passed=True,stats=dict(files=len(files),declarations=count,
              mode="source-only",checked_theorems=0,replayed_theorems=0),sources=digest(LOCK),
              runtime=digest(ROOT/"catalog/runtimes.json"),concepts=digest(ROOT/"catalog/p1-concepts.json"),
              hints=digest(ROOT/"catalog/p1-hints.json"))
    db.execute("INSERT INTO config VALUES(?,?)",("meta",fmt(meta)))
    db.commit()
