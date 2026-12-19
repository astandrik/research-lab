"""Run a separate Lean process and keep time(1) and diagnostics separate."""
from functools import lru_cache
import re
import sys
import subprocess
import time

from .core import log_event, now, require, sha
from .lsp import stop_group

BAD = re.compile(r"(?i)\b(?:sorryAx|panic at|uncaught exception|internal error|stack overflow)\b"
                 r"|declaration uses [^\n]*sorry|(?:^|: )error(?:\(|:)", re.MULTILINE)


@lru_cache(maxsize=1)
def memory_metrics_available():
    """time -lp can fail in a restricted session even when its child succeeds."""
    if sys.platform != "darwin":
        return False
    try:
        return _mac_metrics()
    except (OSError, subprocess.SubprocessError):
        return False


def _mac_metrics():
    probe = subprocess.run(["/usr/bin/time","-lp","/usr/bin/true"], capture_output=True,
                           env={"PATH":"/usr/bin:/bin","LANG":"C"},timeout=5)
    return (probe.returncode==0 and b"maximum resident set size" in probe.stderr
            and b"peak memory footprint" in probe.stderr)


def invoke(cmd, cwd, env, timeout=240):
    detailed=memory_metrics_available()
    stamp = now()
    start = time.perf_counter()
    process = subprocess.Popen(["/usr/bin/time", "-lp", *cmd] if detailed else cmd, cwd=cwd, env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = process.communicate(timeout=timeout)
    except BaseException:
        stop_group(process)
        raise
    wall = time.perf_counter() - start
    stderr = err.decode(errors="replace")
    if not detailed:
        body=out.decode(errors="replace")+stderr
        return dict(at=stamp,seconds=round(wall,6),exit=process.returncode,
                    ok=process.returncode==0 and not BAD.search(body),
                    rss_bytes=None,footprint_bytes=None,metrics="wall-only",
                    log_sha256=sha(body.encode())),body
    match = re.search(r"^real\s+\d+\.\d+\s*\nuser\s+.*\nsys\s+.*\n", stderr, re.MULTILINE)
    require(match, "Expected macOS /usr/bin/time -lp")
    body = out.decode(errors="replace") + stderr[:match.start()]
    metrics = stderr[match.start():]
    def memory(key):
        found=re.search(r"^\s*(\d+)\s+"+key,metrics,re.MULTILINE)
        require(found,"Missing system measurement: "+key)
        return int(found[1])
    result = dict(at=stamp, seconds=round(wall, 6), exit=process.returncode,
                  ok=process.returncode == 0 and not BAD.search(body),
                  rss_bytes=memory("maximum resident set size"),
                  footprint_bytes=memory("peak memory footprint"), log_sha256=sha(body.encode()))
    return result, body


def check(job, engine=None):
    data = job.data()
    exe, env = engine or (job.runtime.lean, job.runtime.env(job.folder))
    try:
        record, body = invoke([exe, "-j1", job.file.name], job.folder, env)
    except (OSError, subprocess.TimeoutExpired):
        if not engine:
            raise
        return check(job)
    if engine and (record["exit"] < 0 or "PANIC" in body or "internal error" in body):
        return check(job)
    record["engine"] = "local-m5" if engine else "stock"
    require(job.data() == data, "Source changed while checking")
    record.update(op="cli", job=job.meta["job"], sha256=sha(data), lean=job.runtime.version)
    log_event(job.folder, record)
    return record, body
