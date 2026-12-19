"""Optional, local M5 diagnostics. The verifier and benchmark use the pinned SDK."""
import os
import platform
from .core import STATE, load, local
from .p1_parse import scan

BASE=STATE/"m5"


def diagnostic(job,mode):
    rt=job.runtime
    if (os.getenv("RESEARCH_LAB_DIAGNOSTICS")!="1" or rt.version!="4.33.1" or rt.attached or os.getenv("RESEARCH_LAB_STOCK")=="1"
            or platform.machine()!="arm64" or not (BASE/"diagnostic-sdk.json").is_file()):
        return None
    try:
        profile=load(BASE/"diagnostic-sdk.json")
        if (profile["device"]!="Apple M5 Max" or profile["lock"]!=rt.lock or
                mode not in profile["enabled"] or scan(job.data())[0]!=("Mathlib",)):
            return None
        marks=profile["files"]
        if not {"diagnostic-sdk/bin/lean","diagnostic-sdk/lib/lean/libleanshared.dylib"} <= marks.keys():
            return None
        if not any(n.endswith(".tacticindex") for n in marks) or not any(n.endswith(".lazyparts") for n in marks):
            return None
        for name,mark in marks.items():
            stat=local(BASE/name).stat()
            if [stat.st_size,stat.st_mtime_ns]!=mark:
                return None
        sdk=local(BASE/"diagnostic-sdk")
        ix=local(BASE/"indexes")
        env=rt.env(job.folder)
        env.update(PATH=f"{sdk}/bin:/usr/bin:/bin",LEAN_SYSROOT=str(sdk),LEAN_LAZY_PARTS="all",
                   LEAN_LAZY_PARTS_INDEX_DIR=str(ix/"lazy"),LEAN_TACTIC_INDEX_DIR=str(ix/"tactics"),
                   LEAN_SEARCH_INDEX_CACHE_DIR=str(ix/"search"))
        return sdk/"bin/lean",env
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return None
