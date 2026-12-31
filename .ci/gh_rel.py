#!/usr/bin/env python3
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = "rzzrz/muyu-private-inputs"
ENV = dict(os.environ, GODEBUG="http2client=0", GH_HOST="github.com")


def run(cmd, timeout=120):
    try:
        return subprocess.run(cmd, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        return subprocess.CompletedProcess(cmd, 124, exc.stdout or "", f"timeout after {timeout}s")


def release_exists(tag):
    return run(["gh", "release", "view", tag, "-R", REPO], timeout=40).returncode == 0


def ensure_release(tag):
    if release_exists(tag):
        return 0
    r = run(["gh", "release", "create", tag, "-R", REPO, "--title", tag, "--notes", "UniXNU muyu P35 build artifacts and runtime inputs"], timeout=60)
    print(f"ensure release {tag}: rc={r.returncode} {r.stderr.strip()[:200]}", flush=True)
    return 0 if release_exists(tag) else 1


def asset_names(tag):
    r = run(["gh", "release", "view", tag, "-R", REPO, "--json", "assets"], timeout=40)
    if r.returncode != 0:
        return None
    return {a["name"] for a in json.loads(r.stdout or "{}").get("assets", [])}


def cmd_upload(tag, files):
    ensure_release(tag)
    failed = []
    for f in files:
        p = Path(f)
        if not p.is_file():
            print(f"MISSING FILE SKIP: {p}", flush=True)
            failed.append(str(p))
            continue
        timeout = 1200 if p.stat().st_size > 20 * 1024 * 1024 else 240
        ok = False
        for attempt in range(3):
            r = run(["gh", "release", "upload", tag, "-R", REPO, "--clobber", str(p)], timeout=timeout)
            if r.returncode == 0:
                print(f"UPLOAD OK: {p.name} ({p.stat().st_size} B) attempt={attempt+1}", flush=True)
                ok = True
                break
            print(f"UPLOAD FAIL: {p.name} attempt={attempt+1} rc={r.returncode} {r.stderr.strip()[:300]}", flush=True)
        if not ok:
            failed.append(str(p))
    return 1 if failed else 0


def cmd_download(tag, name, out_path, optional=False):
    names = asset_names(tag)
    if names is None or name not in names:
        print(f"ASSET NOT PRESENT: {name} on {tag}", flush=True)
        return 1
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(out.parent)) as td:
        for attempt in range(3):
            timeout = 1200 if name.endswith((".tar.gz", ".img")) else 600
            r = run(["gh", "release", "download", tag, "-R", REPO, "-p", name, "--dir", td, "--clobber"], timeout=timeout)
            cand = Path(td) / name
            if r.returncode == 0 and cand.is_file():
                shutil.move(str(cand), str(out))
                print(f"DOWNLOAD OK: {name} -> {out} ({out.stat().st_size} B)", flush=True)
                return 0
            print(f"DOWNLOAD FAIL: {name} attempt={attempt+1} rc={r.returncode} {r.stderr.strip()[:300]}", flush=True)
    return 1


def main():
    cmd = sys.argv[1]
    if cmd == "ensure":
        sys.exit(ensure_release(sys.argv[2]))
    if cmd == "upload":
        sys.exit(cmd_upload(sys.argv[2], sys.argv[3:]))
    if cmd == "download":
        sys.exit(cmd_download(sys.argv[2], sys.argv[3], sys.argv[4], optional="--optional" in sys.argv[5:]))
    sys.exit(2)


if __name__ == "__main__":
    main()
