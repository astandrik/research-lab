"""Conservative source discovery. This scanner never grants proof status or elaborates Lean."""
from dataclasses import dataclass
from bisect import bisect_right
import re

# Mask strings, nested block comments and line comments while preserving offsets.
SPECIAL = re.compile(r'/\-|--|"')
BLOCK = re.compile(r'/-|-/')
STRING = re.compile(r'["\\]')
PREFIX = r"(?P<prefix>(?:@\[[^\]\n]+\][ \t]*|(?:noncomputable|public|private|protected|unsafe|partial|local|scoped|nonrec|meta)[ \t]+)*)"
DECLS = {"lemma","theorem","def","abbrev","structure","class","inductive","opaque","axiom","instance"}
COMMAND = re.compile(
    r"(?m)^(?P<indent>[ \t]*)"+PREFIX+
    r"(?P<kind>theorem|lemma|abbrev|def|opaque|structure|class|inductive|axiom|instance|"
    r"namespace|section|end|open|set_option|universe|variable|variables|include|omit|"
    r"import|notation|attribute|syntax|macro|example|deriving|run_cmd|#\w+)(?=[ \t\r\n]|$)")
IDENT = re.compile(r"(?:«[^\n»]+»|[^\W\d][\w'₀-₉ᵃ-ᵣ⁰-⁹⁻]*)(?:\.(?:«[^\n»]+»|[\w'₀-₉ᵃ-ᵣ⁰-⁹⁻]+))*")
BOUNDARY = re.compile(r"(?m)^[ \t]*\|(?=[ \t][^\n]*=>)|\b(?:where|let|have)\b|:=|[()⦃⦄\[\]{}⟨⟩:]")
MAX_HEADER = 12288


def compact(s):
    return " ".join(s.split())


def masked(text):
    parts=[]
    docs=[]
    pos=0
    while (m:=SPECIAL.search(text,pos)):
        i,j=m.span()
        parts.append(text[pos:i])
        if m[0]=="--":
            j=text.find("\n",j)
            if j<0:
                j=len(text)
        elif m[0]=="/-":
            depth=1
            while depth:
                close=BLOCK.search(text,j)
                if close is None:
                    j=len(text)
                    break
                j=close.end()
                depth+=1 if close[0]=="/-" else -1
            if text.startswith("/--",i):
                docs.append((j,compact(text[i+3:min(i+1200,j-2)])[:640]))
        else:
            while j<len(text):
                nxt=STRING.search(text,j)
                if nxt is None:
                    j=len(text)
                    break
                if nxt[0]=='"':
                    j=nxt.end()
                    break
                j=nxt.end()+1
        j=min(j,len(text))
        parts.append(re.sub(r"[^\n]"," ",text[i:j]))
        pos=j
    parts.append(text[pos:])
    return "".join(parts),docs


def head_and_target(raw):
    level=0
    split=None
    local_assignments=0
    end=len(raw)
    for m in BOUNDARY.finditer(raw):
        tok=m[0]
        if tok in ("(","{","[","⟨","⦃"):
            level+=1
        elif tok in (")","}","]","⟩","⦄"):
            level=max(0,level-1)
        elif not level and tok in ("let","have"):
            local_assignments+=1
        elif not level and tok==":=" and local_assignments:
            local_assignments-=1
        elif not level and (tok==":=" or tok=="where" or tok.strip()=="|"):
            end=m.start()
            break
        elif not level and tok==":" and split is None and raw[m.end():m.end()+1]!=":":
            split=m.start()
    header=compact(raw[:end])
    if split is not None and split<end:
        return header,compact(raw[:split]),compact(raw[split+1:end]),end
    return header,header,"",end


@dataclass(frozen=True)
class Entry:
    name: str
    kind: str
    line: int
    end_line: int
    visibility: str
    binders: str
    target: str
    header: str
    context: str
    doc: str
    flags: tuple


def scan(data):
    text=data.decode("utf-8-sig")
    cleaned,docs=masked(text)
    cmds=list(COMMAND.finditer(cleaned))
    # Newline counting is incremental. Generated proof data may include multi-megabyte literals.
    imports=[]
    variables=[]
    scopes=[]
    prefix=""
    entries=[]
    pos=0
    current_line=1
    doc_ends=[d[0] for d in docs]
    for idx,cmd in enumerate(cmds):
        start=cmd.start()
        current_line+=cleaned.count("\n",pos,start)
        pos=start
        stop=cmds[idx+1].start() if idx+1<len(cmds) else len(cleaned)
        kind=cmd["kind"]
        first=cleaned[cmd.end():min(stop,cmd.end()+1800)].split("\n",1)[0].strip()
        if kind=="import":
            imports.extend(p for p in first.split() if p!="all" and IDENT.fullmatch(p))
            continue
        if kind in ("namespace","section"):
            scopes.append((prefix,len(variables)))
            if kind=="namespace" and first:
                prefix+=first.split()[0]+"."
            continue
        if kind=="end":
            if scopes:
                prefix,lim=scopes.pop()
                variables[lim:]=[]
            continue
        if kind in ("variable","variables","include","omit"):
            variables.append(kind+" "+compact(cleaned[cmd.end():min(stop,cmd.end()+1800)]))
            continue
        if kind not in DECLS:
            continue
        # Disallow unnamed instances. A typeclass name before "where" is not a declaration name.
        if kind=="instance" and not re.match(r"^[\w'.]+(?:\s+[^:]*)?\s*:",first):
            continue
        offset=cmd.end()
        while offset<stop and cleaned[offset].isspace():
            offset+=1
        match=IDENT.match(cleaned,offset,stop)
        if not match:
            continue
        name=match[0]
        if name in ("where","extends","with","deriving"):
            continue
        full=name[7:] if name.startswith("_root_.") else prefix+name
        first_chunk=cleaned[match.end():min(stop,match.end()+MAX_HEADER)]
        header,binders,target,bound=head_and_target(first_chunk)
        flags=set()
        if bound>=MAX_HEADER:
            flags.add("clipped")
        if kind in ("theorem","lemma") and not target:
            flags.add("unparsed")
        if kind=="axiom":
            flags.add("axiom")
        if "unsafe" in cmd["prefix"]:
            flags.add("unsafe")
        body=cleaned[match.end()+bound:stop]
        for word in ("sorry","admit","sorryAx","native_decide","unsafe"):
            if word in body and re.search(r"(?<![\w'])"+word+r"(?![\w'])",body):
                flags.add(word)
        if not header and not target:
            flags.add("inferred")
        loc=bisect_right(doc_ends,start)-1
        doc=docs[loc][1] if loc>=0 and start-doc_ends[loc]<360 and not cleaned[doc_ends[loc]:start].strip() else ""
        mods=cmd["prefix"].split()
        visibility="private" if "private" in mods or "local" in mods else "public"
        line=current_line+cleaned.count("\n",start,offset)
        last=current_line+cleaned.count("\n",start,stop)
        if stop>start and cleaned[stop-1]=="\n":
            last-=1
        context=compact(" ".join(variables))[-2300:]
        entries.append(Entry(full,kind,line,max(last,line),visibility,binders,target,header,context,doc,tuple(sorted(flags))))
    return tuple(dict.fromkeys(imports)),entries
