"""Copy a locally installed, trusted Lean SDK into this checkout. No downloads."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from labcore.core import STATE, RUNTIMES, canonical, dump, local, require, sha
from labcore.p1_sources import digest


def copy_folder(source, dest):
    require(source.resolve(strict=True) == source and source.is_dir(), "Expected a real directory")
    require(not dest.is_relative_to(source), "The SDK cannot contain the destination")
    if sys.platform == "darwin":
        subprocess.run(["/bin/cp", "-cR", source, dest], check=True)
    else:
        shutil.copytree(source, dest, symlinks=True)
    for path in dest.rglob("*"):
        if path.is_symlink():
            require(path.resolve(strict=True).is_relative_to(dest), "External link in local copy")


def git_revision(path):
    return subprocess.check_output(
        ["git", "--no-optional-locks", "-C", path, "rev-parse", "HEAD"],
        text=True, timeout=20).strip()


def libraries(root, pin):
    require(pin["mathlib"] and git_revision(root) == pin["mathlib"], "Unexpected Mathlib revision")
    yield "mathlib", root / ".lake/build/lib/lean"
    for name, rev in pin["dependencies"].items():
        require(name.isidentifier(), "Invalid package name")
        package = root / ".lake/packages" / name
        lib = package / ".lake/build/lib/lean"
        if lib.is_dir():
            require(git_revision(package) == rev, "Unexpected package revision for " + name)
            yield name, lib


def install(version, sdk, mathlib=None):
    pin = RUNTIMES[version]
    base = local(STATE / "runtime")
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = local(base / version)
    require(not target.exists(), "Runtime already present. Use a fresh checkout to change it.")
    with tempfile.TemporaryDirectory(dir=base, prefix="build-") as tmp:
        root = Path(tmp) / "runtime"
        root.mkdir(mode=0o700)
        copy_folder(sdk.resolve(strict=True), root / "sdk")
        exe = local(root / "sdk/bin/lean")
        home = Path(tmp) / "home"
        home.mkdir(mode=0o700)
        env = {"PATH": "/usr/bin:/bin", "HOME": str(home), "TMPDIR": str(home),
               "LEAN_SYSROOT": str(root / "sdk"), "LEAN_NUM_THREADS": "1"}
        def probe(flag):
            return subprocess.check_output([exe, flag], cwd=home, env=env, timeout=30, text=True).strip()
        require(probe("--githash") == pin["commit"], "Unexpected compiler revision")
        release = probe("--version")
        require("version " + version + "," in release, "Unexpected compiler version")
        files = ["sdk/bin/lean", "sdk/bin/leanchecker"]
        if version == "4.38.0-rc1":
            files.append("sdk/bin/leanexport")
        for name in ("libleanshared.dylib", "libleanshared.so"):
            if (root / "sdk/lib/lean" / name).is_file():
                files.append("sdk/lib/lean/" + name)
        paths = []
        if mathlib is not None:
            (root / "lib").mkdir()
            for name, lib in libraries(mathlib.resolve(strict=True), pin):
                copy_folder(lib, root / "lib" / name)
                paths.append(name)
            files.append("lib/mathlib/Mathlib.olean")
        count = sum(1 for _ in (root / "lib/mathlib/Mathlib").rglob("*.olean"))
        require(not paths or count > 0, "Missing Mathlib module tree")
        manifest = dict(version=version, commit=pin["commit"], release=release,
                        mathlib=pin["mathlib"] if paths else None, paths=paths, modules=count,
                        fingerprints={name: digest(root / name) for name in files})
        dump(root / "ready.json", manifest)
        (root / "lock").write_text(sha(canonical(manifest)) + "\n")
        require(not target.exists(), "Another installation finished first")
        root.rename(target)
    print(json.dumps({"installed": version, "mathlib_modules": count, "commit": pin["commit"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", choices=RUNTIMES)
    parser.add_argument("--sdk", type=Path, required=True, help="Directory containing bin/lean")
    parser.add_argument("--mathlib", type=Path, help="Optional trusted, prebuilt pinned Mathlib checkout")
    args = parser.parse_args()
    try:
        install(args.version, args.sdk, args.mathlib)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(2, str(exc) + "\n")
