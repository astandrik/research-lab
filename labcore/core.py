"""Local, single-writer Lean jobs. Never invoke elan or Lake in a research checkout."""
from contextlib import contextmanager
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / ".lab"
CASES = json.loads((ROOT / "catalog/cases.json").read_bytes())
RUNTIMES = json.loads((ROOT / "catalog/runtimes.json").read_bytes())


def require(test, message):
    if not test:
        raise ValueError(str(message))


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def local(path):
    require(path.is_absolute() and path.is_relative_to(ROOT) and ".." not in path.parts,
            "Path outside the laboratory")
    require(not path.is_symlink() and path.resolve() == path, f"Unexpected link: {path}")
    return path


def dump(path, data):
    local(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write((json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode())
    os.replace(f.name, path)


def load(path):
    return json.loads(local(path).read_bytes())


def log_event(folder, event):
    log = local(folder / "events.jsonl")
    with log.open("ab") as stream:
        stream.write(canonical({"when": now(), **event}) + b"\n")


def label(name):
    require(isinstance(name, str) and re.fullmatch("[a-z][a-z0-9-]{0,47}", name),
            "Use 1-48 lower case letters, digits and hyphens, starting with a letter")
    return name


def seed(case):
    spec = CASES[case]
    data = local(ROOT / spec["file"]).read_bytes()
    require(sha(data) == spec["sha256"], "Original example has changed")
    return data


class Runtime:
    def __init__(self, version):
        require(version in RUNTIMES, "Unrecognised toolchain")
        self.version = version
        self.base = local(STATE / "runtime" / version)
        manifest = local(self.base / "ready.json")
        require(manifest.is_file(), "Install the trusted Lean SDK with scripts/install_runtime.py first")
        self.pin = load(manifest)
        expected = RUNTIMES[version]
        require(self.pin["version"] == version and self.pin["commit"] == expected["commit"]
                and self.pin["mathlib"] in (None, expected["mathlib"]), "Unexpected runtime identity")
        require(set(self.pin["paths"]) <= set(expected["dependencies"]) | {"mathlib"}
                and bool(self.pin["paths"]) == bool(self.pin["mathlib"]), "Unexpected library roots")
        self.sdk = self.base / "sdk"
        self.lean = local(self.sdk / "bin/lean")
        self.libs = [local(self.base / "lib" / name) for name in self.pin["paths"]]
        require(all(path.is_dir() for path in self.libs), "Incomplete LEAN_PATH")
        self.lock = sha(canonical(self.pin))
        require(self.lock == local(self.base / "lock").read_text().strip(), "Runtime manifest changed")
        self.attached = ()

    def env(self, folder, extra=()):
        home = local(folder / "home")
        home.mkdir(exist_ok=True, mode=0o700)
        temp = local(home / "tmp")
        temp.mkdir(exist_ok=True)
        return {
            "PATH": f"{self.sdk}/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            "HOME": str(home), "TMPDIR": str(temp), "LANG": "en_US.UTF-8",
            "XDG_CACHE_HOME": str(home / "cache"), "ELAN_HOME": str(home / "elan"),
            "LAKE_HOME": str(home / "lake"), "LAKE_CACHE_DIR": str(home / "artifacts"),
            "LAKE_ARTIFACT_CACHE": "false", "LEAN_NUM_THREADS": "1",
            "LEAN_SYSROOT": str(self.sdk),
            "LEAN_PATH": os.pathsep.join(str(x) for x in (*extra, *self.libs, *self.attached)),
        }

    def doctor(self):
        for rel, expected in self.pin["fingerprints"].items():
            with local(self.base / rel).open("rb") as f:
                require(hashlib.file_digest(f, "sha256").hexdigest() == expected, rel)
        count = sum(1 for _ in (self.base / "lib/mathlib/Mathlib").rglob("*.olean"))
        require(count == self.pin["modules"], "Incomplete Mathlib tree")
        with tempfile.TemporaryDirectory(dir=STATE) as tmp:
            actual = subprocess.check_output([self.lean, "--version"], cwd=tmp,
                                             env=self.env(Path(tmp)), text=True, timeout=30)
        require(actual.strip() == self.pin["release"], "Unexpected Lean build")
        return dict(lean=self.version, mathlib=self.pin["mathlib"], modules=count,
                    lock=self.lock, fingerprints=len(self.pin["fingerprints"]), ok=True)


class Job:
    @classmethod
    def create(cls, name, case, version):
        require(case in CASES, "Unknown case")
        data = seed(case)
        runtime = Runtime(version)
        folder = local(STATE / "jobs" / label(name))
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        src = folder / (CASES[case]["module"] + ".lean")
        src.write_bytes(data)
        meta = dict(job=name, case=case, created=now(), lean=version, lock=runtime.lock,
                    source=sha(data), file=str(src.relative_to(ROOT)))
        dump(folder / "job.json", meta)
        log_event(folder, {"op": "new", **meta})
        return cls(name)

    def __init__(self, name):
        self.folder = local(STATE / "jobs" / label(name))
        self.meta = load(self.folder / "job.json")
        self.case = self.meta["case"]
        if self.case == "local":
            base = local(self.folder / "baseline.lean.txt").read_bytes()
            module="LabProof"+name[5:] if self.meta.get("using",{}).get("unit")=="local" else "Trial"
            require(re.fullmatch(r"Trial|LabProof[0-9a-f]{12}",module),"Unexpected local module name")
            self.spec = dict(module=module, imports=[], theorems=[self.meta["target"]])
        else:
            base = seed(self.case)
            self.spec = CASES[self.case]
        self.runtime = Runtime(self.meta["lean"])
        if "using" in self.meta:
            from .borrow import checked_dir
            require(self.case=="local","Existing fixed modules cannot take extra imports")
            self.runtime.attached=(checked_dir(self),)
        self.file = local(self.folder / (self.spec["module"] + ".lean"))
        require(self.meta["job"] == name and self.runtime.lock == self.meta["lock"] and
                self.meta["file"] == str(self.file.relative_to(ROOT)) and
                self.meta["source"] == sha(base), "Job manifest mismatch")

    def data(self):
        require(local(self.file).stat().st_size <= 2_000_000, "Input too large")
        return self.file.read_bytes()

    def stamp(self):
        return {**self.meta, "sha256": sha(self.data())}

    @contextmanager
    def exclusive(self):
        with local(self.folder / "writer.lock").open("a") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as e:
                raise ValueError("Job already in use. Quit the other session first.") from e
            yield

    def deps(self):
        if "using" in self.meta:
            from .borrow import checked_dir
            checked_dir(self)
        out = subprocess.check_output([self.runtime.lean, "-j1", "--deps", self.file.name],
                                      cwd=self.folder, env=self.runtime.env(self.folder),
                                      text=True, timeout=60)
        paths = [Path(x.strip()).resolve(strict=True) for x in out.splitlines() if x.strip()]
        names = [str(p.relative_to(self.runtime.base)) for p in paths if p.is_relative_to(self.runtime.base)]
        additional = [p for p in paths if not p.is_relative_to(self.runtime.base)]
        require(paths, "No dependencies")
        if "using" in self.meta:
            rel=self.meta["using"]["module"].replace(".","/")+".olean"
            require(additional==[self.runtime.attached[0]/rel],"Expected the selected module exactly once")
            names.append("borrow/"+rel)
        else:
            require(not additional,"Unexpected import path")
        for mod in self.spec["imports"]:
            require("lib/mathlib/" + mod.replace(".", "/") + ".olean" in names,
                    f"Missing expected import {mod}")
        return names
