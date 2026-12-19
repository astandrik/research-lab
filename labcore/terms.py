"""Deterministic bilingual concept tags and shape keys. Matches are leads, not proof of equivalence."""
import re
import unicodedata
from functools import lru_cache
from .core import ROOT, load, sha

GLOSSARY=load(ROOT/"catalog/p1-concepts.json")
HINTS=load(ROOT/"catalog/p1-hints.json")
PUNCT={"∣":"dvd","%":"mod","^":"power","∏":"product","∑":"sum","≥":"ge","≤":"le",
       "↔":"iff","∃":"exists","∀":"forall","≡":"modeq","∧":"and","∨":"or","≠":"neq","→":"arrow"}
LETTERS=str.maketrans({"ℕ":" Nat ","ℤ":" Int ","ℝ":" Real ","ℚ":" Rat ","ℂ":" Complex "})
WORDS=re.compile(r"[^\W_]+|[∣%^∏∑≥≤↔∃∀≡∧∨≠→]")
IDENT=re.compile(r"[\w'₀-₉]+|[^\s]")
RU=re.compile(r"[а-я]")
SPLIT=re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=[0-9])|(?<=[0-9])(?=[A-Za-z])")
EXACT={}
STEMS=[]
for name,synonyms in GLOSSARY.items():
    for s in synonyms.split():
        word=s.casefold().replace("ё","е")
        if RU.search(word):
            STEMS.append((word,name))
        else:
            EXACT[word]=name


@lru_cache(maxsize=30000)
def concept(word):
    if RU.search(word):
        return tuple(dict.fromkeys(v for prefix,v in STEMS if word.startswith(prefix)))
    return (EXACT[word],) if word in EXACT else ()


def normalize(s):
    return (unicodedata.normalize("NFC",s).replace("<->","↔").replace("->","→")
            .replace(">=","≥").replace("<=","≤").replace("!=","≠").translate(LETTERS))


def terms(text,limit=100):
    words={}
    tags={}
    for w in WORDS.findall(SPLIT.sub(" ",normalize(text))):
        word=PUNCT.get(w,w).casefold().replace("ё","е")
        if len(word)>1 or word.isnumeric():
            words[word[:64]]=None
            for term in concept(word):
                tags[term]=None
        if len(words)>=limit:
            break
    return tuple(words),tuple(tags)


def shape(s):
    """Whitespace-free key including operators and literals. Rename single-letter identifiers only."""
    if not s.strip():
        return ""
    names={}
    vals=[]
    for w in IDENT.findall(normalize(s)):
        if w in ("forall","exists"):
            w={"forall":"∀","exists":"∃"}[w]
        if w[0].isalpha() and (len(w)==1 or (w[1:].isdigit() and len(w)<4)):
            w=names.setdefault(w,"?"+str(len(names)))
        vals.append(w)
    return " ".join(vals)


def pattern(s):
    if not s.strip():
        return ""
    return sha(shape(s).encode())[:24]


def formula_words(s):
    # Index ordered fragments as well as words so several formulae with the same constants differ.
    v=shape(s).split()[:160]
    return tuple(dict.fromkeys("p"+sha(" ".join(triple).encode())[:12] for triple in zip(v,v[1:],v[2:])))[:54]


def short(s,limit):
    return s if len(s)<=limit else s[:limit-1]+"…"
