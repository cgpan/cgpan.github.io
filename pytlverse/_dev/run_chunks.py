#!/usr/bin/env python
"""Run the ``{run}`` Python chunks of the chapters and store what they print in outputs/<slug>.json.

    python run_chunks.py --repo PATH/TO/pytlverse              # every chapter that has {run} chunks
    python run_chunks.py --repo PATH/TO/pytlverse ate otr      # only these chapters

``--repo`` is a checkout of https://github.com/cgpan/pytlverse: the chunks run with that folder as the working
directory (so ``examples/data/...`` resolves) and its ``src`` first on the import path. Each chapter runs in its own
fresh interpreter, and its chunks share one namespace in order, like a notebook. The wall time of every chunk is
stored with its output and shown on the page. Run this on an otherwise idle machine; then run build.py.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as _dt
import io
import json
import os
import platform
import re
import subprocess
import sys
import time
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
FENCE_RE = re.compile(r"^(\s*)```([A-Za-z0-9_+-]*)\s*(\{[^}]*\})?\s*$")


def chunk_hash(code: str) -> str:
    import hashlib

    return hashlib.sha1(code.strip().encode("utf-8")).hexdigest()[:12]


def run_chunks_of(slug: str) -> list[str]:
    """The code of the chapter's ``{run}`` fences, in order."""
    text = (HERE / "chapters" / f"{slug}.md").read_text(encoding="utf-8")
    lines = text.split("\n")
    out, i = [], 0
    while i < len(lines):
        m = FENCE_RE.match(lines[i])
        if m:
            indent, attrs = m.group(1), m.group(3) or ""
            body = []
            i += 1
            while i < len(lines) and lines[i].strip() != "```":
                body.append(lines[i][len(indent):] if lines[i].startswith(indent) else lines[i])
                i += 1
            if "run" in attrs.strip("{} ").split():
                out.append("\n".join(body))
        i += 1
    return out


def worker(slug: str, repo: Path) -> None:
    os.chdir(repo)
    sys.path.insert(0, str(repo / "src"))
    chunks = run_chunks_of(slug)
    import pandas as pd

    pd.set_option("display.width", 100)
    pd.set_option("display.max_columns", 30)
    import pytlverse

    ns: dict = {"__name__": "__main__"}
    records = []
    for k, code in enumerate(chunks, 1):
        buf = io.StringIO()
        t0 = time.perf_counter()
        with warnings.catch_warnings(record=True) as caught, contextlib.redirect_stdout(buf):
            warnings.simplefilter("always")
            exec(compile(code, f"<{slug} chunk {k}>", "exec"), ns)  # noqa: S102 - our own chapter code
        secs = time.perf_counter() - t0
        records.append({"hash": chunk_hash(code), "output": buf.getvalue(), "seconds": round(secs, 3)})
        sys.__stdout__.write(f"  [{slug}] chunk {k}/{len(chunks)}: {secs:.2f} s\n")
        for w in caught:
            sys.__stdout__.write(f"    warning: {w.category.__name__}: {str(w.message)[:200]}\n")
        sys.__stdout__.flush()
    opts = pytlverse.get_options()
    meta = {
        "slug": slug, "run_at": _dt.datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(), "pytlverse": pytlverse.__version__,
        "platform": platform.platform(), "processor": platform.processor(), "cpu_count": os.cpu_count(),
        "profile_at_end": getattr(opts, "profile", None), "n_jobs_at_end": getattr(opts, "n_jobs", None),
    }
    out = HERE / "outputs" / f"{slug}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"meta": meta, "chunks": records}, indent=1), encoding="utf-8")
    try:
        from pytlverse.parallel import shutdown_engine

        shutdown_engine()
    except Exception:  # noqa: BLE001
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("slugs", nargs="*")
    ap.add_argument("--repo", required=True, type=Path, help="a checkout of the pytlverse repository")
    ap.add_argument("--worker", default=None, help=argparse.SUPPRESS)
    a = ap.parse_args()
    repo = a.repo.resolve()
    if a.worker:
        worker(a.worker, repo)
        return
    slugs = a.slugs or sorted(p.stem for p in (HERE / "chapters").glob("*.md") if run_chunks_of(p.stem))
    for slug in slugs:
        n = len(run_chunks_of(slug))
        print(f"{slug}: {n} chunk(s)", flush=True)
        if not n:
            continue
        t0 = time.perf_counter()
        subprocess.run([sys.executable, str(Path(__file__).resolve()), "--repo", str(repo), "--worker", slug],
                       check=True)
        print(f"{slug}: done in {time.perf_counter() - t0:.1f} s", flush=True)


if __name__ == "__main__":
    main()
