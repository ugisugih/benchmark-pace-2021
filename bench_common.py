#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Helper bersama untuk bench_exact.py dan bench_heuristic.py (hanya stdlib Python 3).

Isi: pencarian instance, runner subprocess (waktu, CPU, memori), validator
cluster graph mandiri, penulisan CSV, dan tabel teks.
"""

import argparse
import csv
import datetime
import hashlib
import os
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.dirname(SCRIPT_DIR)          # ~/Tugas/DAL kalau script ada di ~/Tugas/DAL/bench-script
CSV_FIELDS = ["track", "instance", "n", "m", "solver", "status", "edits",
              "wall_s", "cpu_s", "rss_mb", "exit_code", "signaled", "note"]


# ----------------------------------------------------------------------------
# Instance & validator
# ----------------------------------------------------------------------------
def read_header(path):
    """Baca 'p cep n m' dari file .gr. Return (n, m) atau (None, None)."""
    with open(path, "r", errors="replace") as f:
        for line in f:
            if not line.strip() or line[0] == "c":
                continue
            if line[0] == "p":
                p = line.split()
                return int(p[2]), int(p[3])
            break
    return None, None


def load_graph(path):
    """Return (n, set_of_edge_keys) dengan key = u*(n+1)+v, u<v (vertex 1-based)."""
    n = None
    edges = set()
    with open(path, "r", errors="replace") as f:
        for line in f:
            if not line.strip() or line[0] == "c":
                continue
            if line[0] == "p":
                n = int(line.split()[2])
                continue
            a, b = line.split()[:2]
            u, v = int(a), int(b)
            if u > v:
                u, v = v, u
            edges.add(u * (n + 1) + v)
    return n, edges


def validate(graph, sol_path, lenient=False):
    """Cek bahwa output solver adalah himpunan edit yang menghasilkan cluster graph.

    Return (ok, jumlah_edit, pesan). Jumlah edit dihitung sendiri, bukan dari klaim solver.
    """
    n, base = graph
    N = n + 1
    edits = set()
    try:
        fh = open(sol_path, "r", errors="replace")
    except OSError as e:
        return False, None, "tidak bisa baca output: %s" % e
    with fh:
        for ln, line in enumerate(fh, 1):
            s = line.strip()
            if not s or s[0] in "c#%":
                continue
            parts = s.split()
            try:
                if len(parts) != 2:
                    raise ValueError
                u, v = int(parts[0]), int(parts[1])
            except ValueError:
                if lenient:
                    continue
                return False, None, "baris %d bukan edit 'u v': %r" % (ln, s[:40])
            if u == v or not (1 <= u <= n and 1 <= v <= n):
                return False, None, "baris %d pasangan simpul tidak valid: %d %d" % (ln, u, v)
            if u > v:
                u, v = v, u
            key = u * N + v
            if key in edits:
                return False, None, "baris %d edit duplikat: %d %d" % (ln, u, v)
            edits.add(key)

    res = base ^ edits                      # graf hasil edit (symmetric difference)
    parent = list(range(N))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for key in res:
        a, b = divmod(key, N)
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    size = [0] * N
    cnt = [0] * N
    for v in range(1, N):
        size[find(v)] += 1
    for key in res:
        cnt[find(key // N)] += 1
    for r in range(1, N):
        if size[r] and cnt[r] != size[r] * (size[r] - 1) // 2:
            return False, len(edits), ("hasil bukan cluster graph (komponen %d simpul punya %d edge, "
                                       "seharusnya %d)" % (size[r], cnt[r], size[r] * (size[r] - 1) // 2))
    return True, len(edits), "ok"


# ----------------------------------------------------------------------------
# Runner
# ----------------------------------------------------------------------------
def run_once(cmd, inp, out_path, signal_at, grace, cwd=None, err_path=None):
    """Jalankan satu solver: stdin=inp, stdout=out_path.

    SIGTERM dikirim pada detik `signal_at`, SIGKILL `grace` detik setelahnya.
    Waktu wall dihitung sampai proses benar-benar berhenti; CPU/memori dari wait4().
    """
    t0 = time.monotonic()
    termed = False
    killed = False
    try:
        ferr = open(err_path, "wb") if err_path else subprocess.DEVNULL
        with open(inp, "rb") as fin, open(out_path, "wb") as fout:
            proc = subprocess.Popen(cmd, stdin=fin, stdout=fout, stderr=ferr, cwd=cwd,
                                    start_new_session=True)
            while True:
                pid, st, ru = os.wait4(proc.pid, os.WNOHANG)
                if pid:
                    break
                el = time.monotonic() - t0
                try:
                    if not termed and el >= signal_at:
                        os.killpg(proc.pid, signal.SIGTERM)
                        termed = True
                    elif termed and not killed and el >= signal_at + grace:
                        os.killpg(proc.pid, signal.SIGKILL)
                        killed = True
                except ProcessLookupError:
                    pass
                time.sleep(0.005)
            proc.returncode = 0
        if err_path:
            ferr.close()
    except OSError as e:
        return {"start_error": str(e), "wall": 0.0, "cpu": 0.0, "rss_mb": 0.0,
                "exit": None, "termed": False, "killed": False}
    wall = time.monotonic() - t0
    code = -os.WTERMSIG(st) if os.WIFSIGNALED(st) else os.WEXITSTATUS(st)
    return {"start_error": None, "wall": wall, "cpu": ru.ru_utime + ru.ru_stime,
            "rss_mb": ru.ru_maxrss / 1024.0, "exit": code, "termed": termed, "killed": killed}


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def add_common_args(ap, default_timeout, default_grace):
    ap.add_argument("--root", default=DEFAULT_ROOT,
                    help="folder induk yang berisi kapoce/ dan goat/ (default: %(default)s)")
    ap.add_argument("--timeout", type=float, default=default_timeout,
                    help="batas waktu per instance, detik (default: %(default)s)")
    ap.add_argument("--grace", type=float, default=default_grace,
                    help="jeda antara SIGTERM dan SIGKILL, detik (default: %(default)s)")
    ap.add_argument("--solvers", default="kapoce,goat", help="solver yang dijalankan (default: %(default)s)")
    ap.add_argument("--inst-source", choices=["common", "kapoce", "goat"], default="common",
                    help="common = instance yang namanya sama dan isinya identik di kedua folder; "
                         "kapoce/goat = pakai folder itu saja untuk kedua solver (default: %(default)s)")
    ap.add_argument("--kapoce-inst-dir")
    ap.add_argument("--goat-inst-dir")
    ap.add_argument("--kapoce-bin")
    ap.add_argument("--goat-bin")
    ap.add_argument("--kapoce-cwd", help="folder kerja saat menjalankan KaPoCE (tempat file config, mis. strong.ini)")
    ap.add_argument("--goat-cwd", help="folder kerja saat menjalankan GOAT")
    ap.add_argument("--kapoce-cmd", help="template perintah, placeholder {bin} dan {T}")
    ap.add_argument("--goat-cmd", help="template perintah, placeholder {bin} dan {T}")
    ap.add_argument("--only", help="regex nama file instance, mis. 'exact0[0-4]'")
    ap.add_argument("--max-size-mb", type=float, help="lewati instance yang file .gr-nya lebih besar dari ini")
    ap.add_argument("--limit", type=int, help="jalankan paling banyak N instance (terkecil dulu)")
    ap.add_argument("--out-dir", default=os.path.join(SCRIPT_DIR, "results"))
    ap.add_argument("--resume", metavar="CSV", help="lanjutkan dari CSV hasil run sebelumnya")
    ap.add_argument("--keep-solutions", action="store_true", help="simpan output solver ke out-dir/solutions/")
    ap.add_argument("--lenient", action="store_true", help="abaikan baris output yang bukan 'u v'")
    ap.add_argument("--dry-run", action="store_true", help="hanya tampilkan rencana, tidak menjalankan solver")


def _tstr(T):
    return str(int(T))


def build_specs(track, args):
    r = args.root
    kb_dir = os.path.join(r, "kapoce", "cluster_editing")
    if track == "exact":
        spec = {
            "kapoce": dict(bin=args.kapoce_bin or os.path.join(kb_dir, "build", "exact"),
                           tmpl=args.kapoce_cmd or "{bin}",
                           inst=args.kapoce_inst_dir or os.path.join(kb_dir, "instances", "exact")),
            "goat": dict(bin=args.goat_bin or os.path.join(r, "goat", "exact", "exe_exact", "main_exact"),
                         tmpl=args.goat_cmd or "{bin}",
                         inst=args.goat_inst_dir or os.path.join(r, "goat", "exact", "instances", "public")),
        }
    else:
        spec = {
            "kapoce": dict(bin=args.kapoce_bin or os.path.join(kb_dir, "build", "heuristic"),
                           tmpl=args.kapoce_cmd or "{bin} --time-limit={T}",
                           inst=args.kapoce_inst_dir or os.path.join(kb_dir, "instances", "heur")),
            "goat": dict(bin=args.goat_bin or os.path.join(r, "goat", "heuristic", "exe_heuristic", "main_heuristic"),
                         tmpl=args.goat_cmd or "{bin}",
                         inst=args.goat_inst_dir or os.path.join(r, "goat", "heuristic", "instances_heur")),
        }
    spec["kapoce"]["cwd"] = args.kapoce_cwd
    spec["goat"]["cwd"] = args.goat_cwd
    # KaPoCE membaca strong.ini dari folder kerja: default ke folder binary bila file itu ada di sana
    kbin_dir = os.path.dirname(os.path.abspath(spec["kapoce"]["bin"]))
    if not spec["kapoce"]["cwd"] and os.path.isfile(os.path.join(kbin_dir, "strong.ini")):
        spec["kapoce"]["cwd"] = kbin_dir
    for s in spec.values():
        s["self_limited"] = "{T}" in s["tmpl"]
    return spec


def make_cmd(spec, T):
    return shlex.split(spec["tmpl"].format(bin=shlex.quote(spec["bin"]), T=_tstr(T)))


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def discover(specs, args):
    def lst(d):
        if not os.path.isdir(d):
            sys.exit("Folder instance tidak ditemukan: %s" % d)
        return {f: os.path.join(d, f) for f in os.listdir(d) if f.endswith(".gr")}

    K = lst(specs["kapoce"]["inst"])
    G = lst(specs["goat"]["inst"])
    items = []
    if args.inst_source == "kapoce":
        items = [(n, {"kapoce": p, "goat": p}) for n, p in K.items()]
    elif args.inst_source == "goat":
        items = [(n, {"kapoce": p, "goat": p}) for n, p in G.items()]
    else:
        common = sorted(set(K) & set(G))
        if not common:
            sys.exit("Tidak ada nama instance yang sama.\n  kapoce (%d file), contoh: %s\n  goat   (%d file), contoh: %s\n"
                     "Pakai --inst-source kapoce atau goat untuk memakai satu folder saja."
                     % (len(K), sorted(K)[:3], len(G), sorted(G)[:3]))
        for n in common:
            if os.path.getsize(K[n]) != os.path.getsize(G[n]) or _sha(K[n]) != _sha(G[n]):
                print("PERINGATAN: %s isinya beda di kedua folder, dilewati." % n, file=sys.stderr)
                continue
            items.append((n, {"kapoce": K[n], "goat": G[n]}))
        skipped = len(set(K) ^ set(G))
        if skipped:
            print("Info: %d file hanya ada di salah satu folder (diabaikan)." % skipped, file=sys.stderr)
    if args.only:
        rx = re.compile(args.only)
        items = [it for it in items if rx.search(it[0])]
    if args.max_size_mb is not None:
        items = [it for it in items if os.path.getsize(it[1]["kapoce"]) <= args.max_size_mb * 1024 * 1024]
    items.sort(key=lambda it: (os.path.getsize(it[1]["kapoce"]), it[0]))
    if args.limit:
        items = items[:args.limit]
    if not items:
        sys.exit("Tidak ada instance yang cocok dengan filter.")
    return items


# ----------------------------------------------------------------------------
# Eksekusi benchmark
# ----------------------------------------------------------------------------
def classify(track, res, graph_loader, out_path, args):
    """Tentukan status, jumlah edit, catatan dari hasil satu run."""
    if res["start_error"]:
        return "CRASH", None, "gagal start: " + res["start_error"]
    code = res["exit"]
    if track == "exact":
        if res["termed"]:
            return "TIMEOUT", None, ""
        if code != 0:
            return "CRASH", None, "exit code %s" % code
        ok, k, msg = validate(graph_loader(), out_path, args.lenient)
        return ("SOLVED", k, "") if ok else ("INVALID", k, msg)
    ok, k, msg = validate(graph_loader(), out_path, args.lenient)
    if ok:
        return "OK", k, ("exit code %s" % code if code not in (0, None) and not res["termed"] else "")
    if not res["termed"] and code not in (0, None):
        return "CRASH", None, "exit code %s; %s" % (code, msg)
    empty = os.path.getsize(out_path) == 0
    return ("NO_OUTPUT" if empty else "INVALID"), k, msg


def stderr_tail(path, limit=160):
    """Ambil ujung stderr solver (tanpa kode warna ANSI) untuk catatan di CSV."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 2000))
            txt = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    txt = re.sub(r"\x1b\[[0-9;]*m", "", txt)
    txt = " ".join(txt.split())
    return txt[-limit:]


def load_rows(path):
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            for k in ("n", "m", "edits"):
                r[k] = int(r[k]) if r[k] not in ("", "None") else None
            for k in ("wall_s", "cpu_s", "rss_mb"):
                r[k] = float(r[k]) if r[k] else 0.0
            rows.append(r)
    return rows


def run_benchmark(track, args):
    names = [s.strip() for s in args.solvers.split(",") if s.strip()]
    specs = build_specs(track, args)
    for s in names:
        if s not in specs:
            sys.exit("Solver tidak dikenal: %s (pilihan: kapoce, goat)" % s)
        if not (os.path.isfile(specs[s]["bin"]) and os.access(specs[s]["bin"], os.X_OK)):
            sys.exit("Executable %s tidak ditemukan / tidak executable: %s\n  -> pakai --%s-bin PATH" %
                     (s, specs[s]["bin"], s))
    instances = discover(specs, args)
    T = args.timeout

    print("Track     : %s" % track)
    print("Timeout   : %g s per instance (grace %g s)" % (T, args.grace))
    print("Instance  : %d file (sumber: %s)" % (len(instances), args.inst_source))
    for s in names:
        sp = specs[s]
        print("%-9s : %s%s" % (s, " ".join(make_cmd(sp, T)),
                                "   [membatasi waktu sendiri]" if sp["self_limited"] else "")
              + ("   (cwd: %s)" % sp["cwd"] if sp.get("cwd") else ""))
    if args.dry_run:
        for name, _ in instances:
            print("  ", name)
        sys.exit(0)

    os.makedirs(args.out_dir, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    rows, done = [], set()
    if args.resume:
        csv_path = args.resume
        rows = load_rows(csv_path)
        done = {(r["solver"], r["instance"]) for r in rows}
        print("Resume    : %d hasil dimuat dari %s" % (len(rows), csv_path))
    else:
        csv_path = os.path.join(args.out_dir, "results_%s_%s.csv" % (track, ts))
    new_file = not os.path.exists(csv_path)
    csv_f = open(csv_path, "a", newline="")
    writer = csv.DictWriter(csv_f, fieldnames=CSV_FIELDS)
    if new_file:
        writer.writeheader()
    sol_dir = os.path.join(args.out_dir, "solutions")
    print("CSV       : %s\n" % csv_path)

    total = len(instances)
    for idx, (name, paths) in enumerate(instances, 1):
        n, m = read_header(paths["kapoce"])
        print("[%3d/%d] %s  (n=%s, m=%s)" % (idx, total, name, n, m))
        graph_cache = []

        def graph_loader(p=paths["kapoce"]):
            if not graph_cache:
                graph_cache.append(load_graph(p))
            return graph_cache[0]

        for s in names:
            if (s, name) in done:
                continue
            sp = specs[s]
            cmd = make_cmd(sp, T)
            signal_at = T + (args.grace if sp["self_limited"] else 0)
            if args.keep_solutions:
                os.makedirs(os.path.join(sol_dir, s), exist_ok=True)
                out_path = os.path.join(sol_dir, s, name.replace(".gr", ".sol"))
            else:
                fd, out_path = tempfile.mkstemp(prefix="bench_", suffix=".out", dir=args.out_dir)
                os.close(fd)
            efd, err_path = tempfile.mkstemp(prefix="bench_", suffix=".err", dir=args.out_dir)
            os.close(efd)
            try:
                res = run_once(cmd, paths[s], out_path, signal_at, args.grace,
                               cwd=sp.get("cwd"), err_path=err_path)
                status, k, note = classify(track, res, graph_loader, out_path, args)
                if status in ("CRASH", "INVALID", "NO_OUTPUT"):
                    tail = stderr_tail(err_path)
                    if tail:
                        note = (note + " | " if note else "") + "stderr: " + tail
            finally:
                for tmp in (err_path,) + (() if args.keep_solutions else (out_path,)):
                    if os.path.exists(tmp):
                        os.remove(tmp)
            row = {"track": track, "instance": name, "n": n, "m": m, "solver": s, "status": status,
                   "edits": k, "wall_s": round(res["wall"], 3), "cpu_s": round(res["cpu"], 3),
                   "rss_mb": round(res["rss_mb"], 1), "exit_code": res["exit"],
                   "signaled": int(res["termed"]), "note": note}
            rows.append(row)
            writer.writerow(row)
            csv_f.flush()
            print("      %-7s %-9s k=%-9s wall=%8.2fs  cpu=%8.2fs  mem=%7.1fMB%s" %
                  (s, status, k if k is not None else "-", res["wall"], res["cpu"], res["rss_mb"],
                   ("   <- " + note) if note else ""))
            sys.stdout.flush()
        graph_cache.clear()
    csv_f.close()
    return rows, names, csv_path


# ----------------------------------------------------------------------------
# Output teks
# ----------------------------------------------------------------------------
def fmt_table(headers, rows, left=()):
    w = [len(str(h)) for h in headers]
    srows = [[str(c) for c in r] for r in rows]
    for r in srows:
        for i, c in enumerate(r):
            w[i] = max(w[i], len(c))

    def line(r):
        return "  ".join(c.ljust(w[i]) if i in left else c.rjust(w[i]) for i, c in enumerate(r))

    return "\n".join([line(headers), "  ".join("-" * x for x in w)] + [line(r) for r in srows])


def group_by_instance(rows):
    order, by = [], {}
    for r in rows:
        if r["instance"] not in by:
            by[r["instance"]] = {}
            order.append(r["instance"])
        by[r["instance"]][r["solver"]] = r
    return order, by


def emit(text, csv_path, track):
    print("\n" + text)
    path = os.path.splitext(csv_path)[0].replace("results_", "summary_") + ".txt"
    with open(path, "w") as f:
        f.write(text + "\n")
    print("\nRingkasan disimpan: %s\nCSV mentah        : %s" % (path, csv_path))
