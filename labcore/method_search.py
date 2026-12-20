"""Suggest bounded checks from other tracks. A suggestion is never evidence of use."""
import re
from datetime import datetime

from .terms import short, terms

# Require a description of the technique in the result itself, not just in a question.
METHODS = {
    "cache": ("Cache repeated inputs",
              r"к[еэ]шир|мемоизац|memoiz|memois|\bcached\b",
              "Compare repeated and unique inputs with and without caching. Check that the key captures the full input."),
    "prune": ("Prune the search",
              r"отсекл|отсечен[аоы]\b|отброш|отбрасыва|сохраня[ея].{0,30}полн|возврат к предку|prun(?:ed|ing)",
              "State the pruning rule. Compare every answer against an unpruned small case."),
    "counterexample": ("Try a small counterexample",
              r"контрпример (?:при |для |на |к |с |[\w]+=|воспроизвед)|counterexample (?:at|with|for)",
              "Fix the assumptions. Enumerate the smallest instances and verify every premise of any counterexample."),
    "replay": ("Independently check the result",
              r"независим\w* (?:код|программ|генератор|пересч|перебор|свер|перепровер|реализац)|(?:свер|провер|воспроиз)\w*.{0,28}независим\w* (?:код|программ|реализац)|independent(?:ly)? (?:replay|check|verifi|implementation)",
              "Match the input and version. Use a second method and confirm that it rejects a deliberately incorrect example."),
    "enumerate": ("Enumerate small cases",
              r"полны[йм] перебор|независимый перебор|перебрано|исчерпывающ\w+ перебор|exhaustive (?:check|search)",
              "Bound the input size, count the cases and compare with an exhaustive reference."),
    "batch": ("Measure batching costs",
              r"(?:cpu|gpu|metal|cuda).{0,85}(?:парт|пакет|batch|передач|обмен)|(?:парт|пакет|batch).{0,85}(?:cpu|gpu|metal|cuda)",
              "Compare small and large batches with equal outputs. Include setup, transfer and return time."),
    "memory": ("Measure the process tree",
              r"(?=.*\b(?:rss|pgid)\b)(?=.*(?:worker|процесс|дочерн))",
              "Compare the parent peak and its descendants by PID and parent PID. Check for shared memory counted twice."),
    "rounding": ("Check rounding",
              r"точн\w+ (?:дроб|арифметик)|рациональн\w+ арифметик|погрешност\w*.{0,35}(?:границ|оценк)|exact arithmetic",
              "Try exact arithmetic on a boundary case. Compare the sign and size of the margin."),
}


def classify(question, stage):
    q = " ".join(question.casefold().replace("ё","е").split())[:1200]
    def has(pattern):
        return bool(re.search(pattern,q))
    slow = has(r"слишком медлен|не успева|не укладыва|не хватает времени|не завершает|"
               r"не заканчива|слишком дорог|too slow|times? out|timed out|too expensive")
    stuck = stage == "blocked" or slow or has(
        r"тупик|застрял|уперл|не удается|не получается|не сходится|зависает|stuck|dead.end|\bblocked\b|fails? to|failed to")
    choices = []
    if len(re.findall(r"\w+",q))<2:
        return choices, stuck
    disprove = has(r"контрпример|опроверг|counter.?example|falsif|disprove|refute")
    conjecture = has(r"гипотез|верно ли|необходимост|всегда ли|conjecture|always holds")
    if (disprove or (stuck and conjecture)) and not has(r"без контрпример|without (?:a )?counter.?example"):
        choices.append("counterexample")
    verify = has(r"провер|свер|аудит|валидац|verify|verific|check|audit|validat|replay")
    cert = has(r"сертификат|certific|witness|свидетел")
    independent = has(r"независим\w* (?:код|свер|провер|аудит|воспроизв|реализац)|"
                      r"independent(?:ly)? (?:replay|audit|check|validat|verif|implementation)")
    replay = (verify and (cert or stuck or independent)) or (cert and has(r"независим|independent|воспроизв"))
    cases = has(r"перебор|поиск|ветв|состояни|вариант|кандидат|search|branch|\bstates?\b|enumerat|candidate")
    if cases and (slow or has(r"отсек|отсеч|проред|отброс|доминир|prun|dominan|eliminat|сократ|слишком много|too many|взрыв|explosion")):
        choices.append("prune")
    repeats = has(r"повторя|повторн|одинаков|одни и те же|дубликат|repeated|duplicate|recomput|overlapping subproblem|к[еэ]ш|cache|memoiz")
    if (repeats and has(r"вход|запрос|пересчит|вычисл|состояни|подзадач|quer(?:y|ies)|input|\bstates?\b|subproblem|calculation")
            and not has(r"без к[еэ]ша|without cach|disable.{0,5}cach|no repeated|нет повтор|не повторяются")):
        choices.append("cache")
    if has(r"\b(?:cpu|gpu|metal|cuda)\b") and has(r"парти|пакет|batch|передач|обмен|transfer|ускор|speed|slow"):
        choices.append("batch")
    if has(r"памят|memory|\brss\b|oom\b") and has(r"worker|процесс|process|дочерн|пик|peak|утечк|leak|рост rss"):
        choices.append("memory")
    if has(r"округл|погрешност|rounding|floating.point|float(?:32|64)|precision") and (
            verify or stuck or has(r"bound|\bsign\b|interval|error|интервал|знак|оценк|границ")):
        choices.append("rounding")
    finite = has(r"\bконечн\w* (?:случа|числ|семейст|наб|множеств|поиск|перебор)|"
                 r"малых (?:случ|размер|вход|пример|числ)|исчерпыва|exhaust|\bfinite\b|small cases|brute.force")
    scan = has(r"перебор|enumerat|exhaustive search|brute.force")
    checkable = has(r"матриц|фильтр|кандидат|случа|таблиц|профил|candidate|matrix|filter|table|profile")
    if (finite and (cases or verify or cert) and not has(r"\bfinite (?:time|memory)\b") or
            scan and (verify or cert or stuck or checkable)):
        choices.append("enumerate")
    if replay:
        choices.append("replay")
    return choices, stuck


def leads(query, track, stage, candidates, omit, limit):
    if not query or not track or track=="lab-tests" or stage in ("paused","publication","retro"):
        return []
    omit = set(omit)
    choices, stuck = classify(query,stage)
    if not choices:
        return []
    # Rank eligible sources by shared bilingual concepts, not by the subject's name.
    concepts = set(terms(query)[1])
    selected = []
    for method in choices:
        title, pattern, check = METHODS[method]
        matches = []
        for key,when,topic,b in candidates:
            if topic==track or topic=="lab-tests" or key in omit:
                continue
            caution = b["kind"]=="negative"
            if (b["kind"] not in ("experiment","measurement","lesson","counterexample","observation","negative")
                    or (caution and not b.get("retry_if",b.get("next","")).strip())
                    or b.get("provenance")=="reported-only" or b.get("origin")=="openresearch" or "association" in b
                    or not b.get("evidence","").strip() or not b.get("scope","").strip()):
                continue
            if not re.search(pattern,b["finding"],re.I) and not (method=="counterexample" and b["kind"]=="counterexample"):
                continue
            # Prefer a worked independent reproduction over a passing mention of a check.
            direct = method=="replay" and re.search(
                r"независим\w* (?:код|программ|реализац)|independent implementation",b["finding"],re.I)
            common = concepts.intersection(terms(b["question"]+" "+b["finding"])[1])
            score = (not caution, len(common), bool(direct), b["stage"]==stage,
                     b["kind"] in ("experiment","measurement","counterexample"))
            matches.append((score,datetime.fromisoformat(when),key,topic,b))
        if matches:
            _,_,key,topic,b=max(matches)
            selected.append(dict(method=method,title=title,source_track=topic,id=key,
                                 kind=b["kind"],scope=short(b["scope"],120),check=check))
            if b["kind"]=="negative":
                selected[-1]["retry_if"] = short(b.get("retry_if",b.get("next","")),140)
            omit.add(key)
            if len(selected)>=min(limit,2 if stuck else 1):
                break
    return selected
