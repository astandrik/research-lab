"""One Lean LSP process group per interactive session. A barrier after every edit."""
import json
import os
import queue
import signal
import subprocess
import threading
import time

from .core import local, log_event, require, sha


def stop_group(child):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(child.pid, sig)
        except ProcessLookupError:
            break
        try:
            child.wait(timeout=2)
        except subprocess.TimeoutExpired:
            continue
    child.wait(timeout=4)


class Server:
    def __init__(self, job, engine=None, *, no_delay=False):
        self.job = job
        self.engine = engine
        self.no_delay = no_delay
        self.uri = job.file.as_uri()
        self.messages = queue.Queue()
        self.counter = self.version = self.skipped = 0
        self.last = self.child = None
        self.diagnostics = []
        self.fatal = False
        self.publications = 0

    def read(self):
        try:
            while True:
                headers = {}
                while True:
                    line = self.child.stdout.readline()
                    if not line:
                        raise EOFError("Lean server exited")
                    if not line.strip():
                        break
                    key, value = line.decode("ascii").split(":", 1)
                    headers[key.lower()] = value.strip()
                size = int(headers["content-length"])
                require(0 < size <= 64_000_000, "Invalid LSP message length")
                self.messages.put(json.loads(self.child.stdout.read(size)))
        except Exception as exc:
            self.messages.put(exc)

    def send(self, **msg):
        raw = json.dumps({"jsonrpc": "2.0", **msg}, ensure_ascii=False).encode()
        self.child.stdin.write(f"Content-Length: {len(raw)}\r\n\r\n".encode() + raw)
        self.child.stdin.flush()

    def notification(self, method, params):
        if params.get("uri") == self.uri and method == "textDocument/publishDiagnostics":
            if params.get("version") != self.version:
                self.skipped += 1
                return
            self.publications += 1
            self.diagnostics = params["diagnostics"]
        elif method == "$/lean/fileProgress":
            doc = params.get("textDocument", {})
            if doc.get("uri") == self.uri and doc.get("version", self.version) == self.version:
                self.fatal |= any(x.get("kind") == 2 for x in params.get("processing", []))

    def request(self, method, params, timeout=180):
        self.counter += 1
        self.send(id=self.counter, method=method, params=params)
        until = time.monotonic() + timeout
        while True:
            try:
                item = self.messages.get(timeout=max(0, until - time.monotonic()))
            except queue.Empty as e:
                raise TimeoutError(method) from e
            if isinstance(item, Exception):
                raise RuntimeError(f"Lean stream: {item}") from item
            if "method" in item:
                if "id" in item:
                    self.send(id=item["id"], error={"code": -32601, "message": "Unsupported"})
                else:
                    self.notification(item["method"], item.get("params") or {})
            elif item.get("id") == self.counter:
                if "error" in item:
                    raise RuntimeError(str(item["error"]))
                return item["result"]

    def __enter__(self):
        job = self.job
        self.started = time.perf_counter()
        with local(job.folder / "server.stderr").open("ab") as err:
            exe, env = self.engine or (job.runtime.lean, job.runtime.env(job.folder))
            cmd = [exe, "-j1"]
            if self.no_delay:
                cmd.append("-Dserver.reportDelayMs=0")
            self.child = subprocess.Popen([*cmd, "--server"],
                                          cwd=job.folder, env=env,
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=err, start_new_session=True)
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()
        try:
            self.request("initialize", {
                "processId": os.getpid(), "rootUri": job.folder.as_uri(),
                "capabilities": {"textDocument": {"publishDiagnostics": {"versionSupport": True}}}})
            self.send(method="initialized", params={})
        except BaseException:
            self.close()
            raise
        return self

    def check(self):
        start = time.perf_counter() if self.version else self.started
        data = self.job.data()
        key = sha(data)
        require(self.child.poll() is None, "Server has exited")
        if key == self.last:
            return {**self.result, "changed": False, "seconds": None}
        self.version += 1
        self.diagnostics, self.publications, self.fatal = [], 0, False
        doc = {"uri": self.uri, "version": self.version}
        text = data.decode("utf-8")
        if self.version == 1:
            self.send(method="textDocument/didOpen", params={
                "textDocument": {**doc, "text": text, "languageId": "lean4"},
                "dependencyBuildMode": "never"})
        else:
            self.send(method="textDocument/didChange", params={
                "textDocument": doc, "contentChanges": [{"text": text}]})
        self.request("textDocument/waitForDiagnostics", doc)
        elapsed = time.perf_counter() - start
        require(self.job.data() == data, "File changed while checking. Repeat in a fresh session.")
        require(self.publications > 0, "No diagnostics for the current revision")
        errors = [d for d in self.diagnostics if d.get("severity") == 1]
        warnings = [d for d in self.diagnostics if d.get("severity") == 2]
        details = [dict(line=d["range"]["start"]["line"]+1, severity=d.get("severity"),
                        message=d.get("message", "")[:1200]) for d in (errors + warnings)[:8]]
        placeholder = any("declaration uses" in d.get("message","") and
                          "sorry" in d.get("message","") for d in warnings)
        self.last = key
        self.result = dict(op="lsp", engine="local-m5" if self.engine else "stock",
                           job=self.job.meta["job"], lean=self.job.runtime.version,
                           sha256=key, changed=True, version=self.version, seconds=round(elapsed, 6),
                           ok=not errors and not self.fatal and not placeholder,
                           placeholder=placeholder, errors=len(errors), warnings=len(warnings),
                           fatal=self.fatal, notifications=self.publications, ignored=self.skipped,
                           diagnostics=details)
        if self.no_delay:
            self.result["report_delay_ms"] = 0
        log_event(self.job.folder, {k:v for k,v in self.result.items() if k != "diagnostics"})
        return self.result

    def goal(self, line, column):
        data = self.job.data()
        require(self.last == sha(data), "Check the new revision first")
        lines = data.decode().splitlines()
        require(1 <= line <= len(lines) and 1 <= column <= len(lines[line-1]) + 1,
                "Line and column start at 1, in Unicode characters")
        offset = len(lines[line-1][:column-1].encode("utf-16-le")) // 2
        goal = self.request("$/lean/plainGoal", {"textDocument": {"uri": self.uri},
                                                "position": {"line": line-1, "character": offset}})
        require(sha(self.job.data()) == self.last, "Stale goal")
        return dict(op="goal", version=self.version, sha256=self.last, line=line, column=column,
                    goals=None if goal is None else goal["goals"])

    def close(self):
        try:
            if self.child.poll() is None:
                if self.version:
                    self.send(method="textDocument/didClose", params={"textDocument": {"uri": self.uri}})
                self.request("shutdown", None, timeout=4)
                self.send(method="exit")
                self.child.wait(timeout=4)
        except (OSError, RuntimeError, subprocess.TimeoutExpired):
            pass
        finally:
            stop_group(self.child)
            self.reader.join(timeout=3)
            self.child.stdin.close()
            self.child.stdout.close()

    def __exit__(self, *_):
        self.close()
