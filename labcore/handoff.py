"""Prepare a bounded, data-only exchange. No client connections, sending or evaluation of replies."""
import json
from collections import Counter

from .core import ROOT, canonical, dump, load, local, log_event, require, sha

QUESTIONS = {
    "double": {
        "target": "Demo.double_even",
        "domain": "All natural numbers n with 0 <= n < 128. Every n is applicable.",
        "claim": "(n + n) % 2 = 0.",
        "statistic": "Histogram of (n + n) % 2 over all applicable n.",
        "size": 128,
    }
}


def reference(case):
    require(case == "double", "Unknown finite check")
    counts=Counter((n+n) % 2 for n in range(QUESTIONS[case]["size"]))
    return {str(value):count for value,count in counts.items()}


def packet(job):
    case = job.case
    spec = QUESTIONS[case]
    require(spec["target"] in job.spec["theorems"], "Unknown theorem")
    body = dict(schema=1, task="finite-replay", case=case, source_sha256=sha(job.data()),
                baseline=job.meta["source"], lean=job.runtime.version, lock=job.runtime.lock,
                contract=load(ROOT/"catalog/contracts.json")[case]["sha256"], **spec)
    return {"request_id":sha(canonical(body)), **body}


def template(question):
    return dict(schema=1, request_id=question["request_id"], source_sha256=question["source_sha256"],
                method="", enumerated=0, applicable=0, histogram={}, violations=0, first_violation=None)


def prompt(question):
    return f"""# Independent bounded calculation

Work only with the mathematical question in request.json. Use your own implementation.
Do not read the main research, modify another workspace, publish, contact anyone or start follow-up work.

{question['domain']}

Test this claim. {question['claim']}

{question['statistic']} Use decimal string keys and include occupied bins only.
Count all enumerated inputs, applicable inputs and violations. If there is a violation, give
the first explicit tuple in first_violation and stop for review. Otherwise leave it null.
In method describe the algorithm and exact arithmetic briefly. Return just a JSON object
with exactly the keys and fixed identifiers in response-template.json. No code, links or attachments.
A finite calculation does not establish the general theorem. Do not work beyond the stated domain.
"""


def prepare(job):
    req = packet(job)
    directory = local(job.folder / "exchange" / req["request_id"])
    if not directory.exists():
        directory.mkdir(mode=0o700, parents=True)
        dump(directory / "request.json", req)
        dump(directory / "response-template.json", template(req))
        (directory / "QUESTION.md").write_text(prompt(req))
        log_event(job.folder, {"op":"request", "request_id":req["request_id"],
                               "sha256":req["source_sha256"]})
    require(load(directory/"request.json") == req and
            load(directory/"response-template.json") == template(req) and
            local(directory/"QUESTION.md").read_text() == prompt(req), "Modified packet")
    return req, directory


def checked_json(path):
    require(local(path).is_file() and path.stat().st_size <= 16384, "Reply missing or over 16 KiB")
    def unique(pairs):
        require(len(dict(pairs)) == len(pairs), "Duplicate JSON key")
        return dict(pairs)
    try:
        answer = json.loads(path.read_bytes(), object_pairs_hook=unique)
        require(isinstance(answer, dict), "Expected a single JSON object")
        return answer
    except RecursionError as exc:
        raise ValueError("Reply nested too deeply") from exc


def compare(req, answer):
    require(isinstance(answer,dict) and answer.keys() == template(req).keys(), "Unexpected fields")
    for key in ("schema", "request_id", "source_sha256"):
        require(type(answer[key]) is type(template(req)[key]) and answer[key] == template(req)[key],
                f"Incorrect {key} or stale input")
    require(isinstance(answer["method"],str) and 8 <= len(answer["method"].strip()) <= 600,
            "Brief method description required")
    for key in ("enumerated","applicable","violations"):
        require(type(answer[key]) is int and 0 <= answer[key] <= req["size"], f"Invalid {key}")
    require(answer["violations"]==0 and answer["first_violation"] is None,
            "Counterexample reported. Keep the data and review it manually before continuing.")
    bins = answer["histogram"]
    require(isinstance(bins,dict) and bins and all(type(n) is int and n>0 for n in bins.values()),
            "Expected positive integer frequencies")
    require(answer["enumerated"] == req["size"] and sum(bins.values()) == answer["applicable"],
            "Incorrect domain size or number of hits")
    truth = reference(req["case"])
    require(bins==truth, "Histogram differs from local replay")
    require(set(truth)=={"0"}, "Local check disagrees with the claim")
    return dict(scope="finite-only", enumerated=req["size"], applicable=sum(truth.values()),
                histogram=truth, violations=0)


def review(job, request_id, fixture=False):
    req = packet(job)
    require(request_id == req["request_id"], "Stale request or different context")
    folder = local(job.folder / "exchange" / req["request_id"])
    require(canonical(load(folder / "request.json"))==canonical(req), "Modified request")
    reply = checked_json(folder / "reply.json")
    result = compare(req, reply)
    require(packet(job)==req, "Source changed while reviewing")
    source = "local-simulation" if fixture else "user-supplied-unattributed"
    receipt = dict(request_id=request_id, sha256=req["source_sha256"], answer=sha(canonical(reply)),
                   provenance=source, **result)
    dest = local(folder / "review.json")
    if dest.exists():
        require(load(dest)==receipt, "A different reply was already reviewed. Preserve both for review.")
        return dict(**receipt, repeated=True)
    dump(dest, receipt)
    log_event(job.folder, dict(op="review", **receipt))
    return dict(**receipt, repeated=False)
