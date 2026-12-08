#!/usr/bin/env python3
"""ARK task-space helper (stdlib only, Linux/macOS/Windows).

  python tools/taskspace.py check [--top N]
  python tools/taskspace.py large add PATH --why TEXT [--origin TEXT] [--not-important]
  python tools/taskspace.py large push  [--store STORE] [PATH ...]
  python tools/taskspace.py large verify [--store STORE] [PATH ...]
  python tools/taskspace.py large fetch [--store STORE] [PATH ...]
  python tools/taskspace.py large list

STORE is a folder (local or mounted, e.g. /mnt/nas/<you>/taskspace-large/<project>)
or an scp target user@host:/path. Default: env ARK_TS_LARGE_STORE, else the
`store` line in .taskspace (one `key = value` per line, not tracked if it names a host).
Only rows with important=yes are copied; other rows only record where a file came from.
"""
import argparse, csv, datetime, hashlib, os, re, shlex, shutil, subprocess, sys

FIELDS = ["path", "bytes", "sha256", "important", "why", "origin", "copies", "added"]
MANIFEST = "LARGE_FILES.tsv"


def root():
    out = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    if out.returncode:
        sys.exit("not inside a git repository")
    return out.stdout.strip()


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load(r):
    p = os.path.join(r, MANIFEST)
    if not os.path.exists(p):
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def save(r, rows):
    with open(os.path.join(r, MANIFEST), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        for row in sorted(rows, key=lambda x: x["path"]):
            w.writerow({k: row.get(k, "") for k in FIELDS})


def rel(r, p):
    return os.path.relpath(os.path.abspath(p), r).replace(os.sep, "/")


def store_of(r, arg):
    s = _store_raw(r, arg)
    return s if is_remote(s) else os.path.abspath(s)


def _store_raw(r, arg):
    s = arg or os.environ.get("ARK_TS_LARGE_STORE") or config(r, "store")
    if not s:
        sys.exit("no store: pass --store, set ARK_TS_LARGE_STORE, or add `store = ...` to .taskspace")
    return s


def is_remote(s):
    # user@host:/path or host:/path, but not a Windows drive like E:/ or E:\
    return bool(re.match(r"^[A-Za-z0-9._-]+(@[A-Za-z0-9._-]+)?:", s)) and not re.match(r"^[A-Za-z]:[\\/]", s)


def remote_parts(s):
    host, path = s.split(":", 1)
    return host, path.rstrip("/")


def put(src, store, relpath):
    if is_remote(store):
        host, base = remote_parts(store)
        dst = f"{base}/{relpath}"
        subprocess.run(["ssh", host, "mkdir -p " + shlex.quote(os.path.dirname(dst))], check=True)
        subprocess.run(["scp", "-q", src, f"{host}:{shlex.quote(dst)}"], check=True)
    else:
        dst = os.path.join(store, *relpath.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + ".part"
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)


def remote_sha(store, relpath):
    if is_remote(store):
        host, base = remote_parts(store)
        out = subprocess.run(["ssh", host, "sha256sum " + shlex.quote(f"{base}/{relpath}")], capture_output=True, text=True)
        return out.stdout.split()[0] if out.returncode == 0 and out.stdout else None
    p = os.path.join(store, *relpath.split("/"))
    return sha256(p) if os.path.exists(p) else None


def get(store, relpath, dst):
    os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
    tmp = dst + ".part"
    if is_remote(store):
        host, base = remote_parts(store)
        subprocess.run(["scp", "-q", f"{host}:{shlex.quote(base + '/' + relpath)}", tmp], check=True)
    else:
        shutil.copyfile(os.path.join(store, *relpath.split("/")), tmp)
    os.replace(tmp, dst)


def pick(rows, paths, r):
    if not paths:
        return rows
    want = {rel(r, p) for p in paths}
    return [x for x in rows if x["path"] in want]


TEXT_EXT = {".md", ".txt", ".py", ".sh", ".ps1", ".json", ".yaml", ".yml", ".toml", ".csv", ".tsv", ".tex", ".bib",
            ".js", ".ts", ".html", ".css", ".go", ".java", ".c", ".cpp", ".h", ".ipynb", ".cfg", ".ini", ".xml", ".svg", ".rst"}


def config(r, key, default=None):
    p = os.path.join(r, ".taskspace")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            k, _, v = line.partition("=")
            if k.strip() == key:
                return v.strip()
    return default


def max_mb(r):
    return int(os.environ.get("ARK_TS_MAX_MB") or config(r, "max_mb", "5"))


def is_text(p):
    if os.path.splitext(p)[1].lower() in TEXT_EXT or os.path.basename(p) in (".gitignore", ".gitattributes", ".taskspace"):
        return True
    try:
        with open(p, "rb") as f:
            return b"\0" not in f.read(8192)
    except OSError:
        return False


def cmd_check(a):
    r = root()
    max_b = max_mb(r) * 1048576
    tracked = subprocess.run(["git", "-c", "core.quotepath=off", "ls-files", "-z"], cwd=r, capture_output=True).stdout.decode().split("\0")
    sizes = []
    for f in filter(None, tracked):
        p = os.path.join(r, f)
        if os.path.isfile(p):
            sizes.append((os.path.getsize(p), f))
    total = sum(s for s, _ in sizes)
    binary = sum(s for s, f in sizes if not is_text(os.path.join(r, f)))
    print(f"tracked: {len(sizes)} files, {total / 1e6:.1f} MB; binary {binary / 1e6:.1f} MB ({100 * binary / (total or 1):.0f}%)")
    if total and binary / total > 0.5:
        print("  note: the repo should be mostly text; keep only binary files that matter (figures you cite, final PDFs)")
    for s, f in sorted(sizes, reverse=True)[: a.top]:
        print(f"  {s / 1e6:9.1f} MB  {f}")
    listed = {x["path"] for x in load(r)} | {f for _, f in sizes}
    big = []
    for dp, dn, fn in os.walk(r):
        dn[:] = [d for d in dn if d != ".git"]
        for f in fn:
            p = os.path.join(dp, f)
            try:
                s = os.path.getsize(p)
            except OSError:
                continue
            if s > max_b and rel(r, p) not in listed:
                big.append((s, rel(r, p)))
    print(f"untracked files over {max_b // 1048576} MB not in {MANIFEST}: {len(big)}, {sum(s for s, _ in big) / 1e9:.2f} GB")
    for s, f in sorted(big, reverse=True)[: a.top]:
        print(f"  {s / 1e9:9.2f} GB  {f}")
    print("  (fine if rebuildable; final videos, talk decks and large figures: large add PATH --why ...)")


def cmd_add(a):
    r = root()
    rows = load(r)
    p = rel(r, a.path)
    full = os.path.join(r, p)
    if not os.path.isfile(full):
        sys.exit(f"no such file: {p}")
    rows = [x for x in rows if x["path"] != p]
    rows.append({"path": p, "bytes": str(os.path.getsize(full)), "sha256": sha256(full),
                 "important": "no" if a.not_important else "yes", "why": a.why, "origin": a.origin or "",
                 "copies": "", "added": datetime.date.today().isoformat()})
    save(r, rows)
    chk = subprocess.run(["git", "check-ignore", "-q", p], cwd=r)
    if chk.returncode != 0:
        print(f"note: {p} is not ignored by .gitignore; add a rule so git does not take it")
    print(f"added {p} to {MANIFEST}" + ("" if a.not_important else " (important: run `large push`)"))


def cmd_push(a):
    r = root(); store = store_of(r, a.store); rows = load(r); n = 0
    for x in pick(rows, a.paths, r):
        if x["important"] != "yes":
            continue
        full = os.path.join(r, x["path"])
        if not os.path.isfile(full):
            print(f"missing locally, skipped: {x['path']}"); continue
        if sha256(full) != x["sha256"]:
            sys.exit(f"{x['path']} changed since it was added; run `large add` again first")
        if remote_sha(store, x["path"]) != x["sha256"]:
            put(full, store, x["path"])
            if remote_sha(store, x["path"]) != x["sha256"]:
                sys.exit(f"checksum mismatch after copy: {x['path']}")
        copies = set(filter(None, x["copies"].split(";"))); copies.add(store); x["copies"] = ";".join(sorted(copies)); n += 1
        print(f"ok {x['path']}")
    save(r, rows)
    print(f"{n} important file(s) present in {store}; commit {MANIFEST}")


def cmd_verify(a):
    r = root(); store = store_of(r, a.store); bad = 0
    for x in pick(load(r), a.paths, r):
        if x["important"] != "yes":
            continue
        s = remote_sha(store, x["path"])
        state = "ok" if s == x["sha256"] else ("MISSING" if s is None else "MISMATCH")
        bad += state != "ok"
        print(f"{state:8} {x['path']}")
    sys.exit(1 if bad else 0)


def cmd_fetch(a):
    r = root(); store = store_of(r, a.store)
    for x in pick(load(r), a.paths, r):
        if x["important"] != "yes":
            print(f"not stored (origin: {x['origin'] or '?'}): {x['path']}"); continue
        full = os.path.join(r, x["path"])
        if os.path.isfile(full) and sha256(full) == x["sha256"]:
            print(f"have  {x['path']}"); continue
        get(store, x["path"], full)
        if sha256(full) != x["sha256"]:
            sys.exit(f"checksum mismatch after fetch: {x['path']}")
        print(f"fetched {x['path']}")


def cmd_list(a):
    for x in load(root()):
        print(f"{x['important']:3} {int(x['bytes']) / 1e9:8.2f} GB  {x['path']}  — {x['why']}")


def main():
    ap = argparse.ArgumentParser(description="ARK task-space helper")
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("check"); c.add_argument("--top", type=int, default=10); c.set_defaults(fn=cmd_check)
    lg = sp.add_parser("large").add_subparsers(dest="sub", required=True)
    x = lg.add_parser("add"); x.add_argument("path"); x.add_argument("--why", required=True); x.add_argument("--origin")
    x.add_argument("--not-important", action="store_true"); x.set_defaults(fn=cmd_add)
    for name, fn in (("push", cmd_push), ("verify", cmd_verify), ("fetch", cmd_fetch)):
        y = lg.add_parser(name); y.add_argument("paths", nargs="*"); y.add_argument("--store"); y.set_defaults(fn=fn)
    lg.add_parser("list").set_defaults(fn=cmd_list)
    a = ap.parse_args(); a.fn(a)


if __name__ == "__main__":
    main()
