#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Benchmark heuristic track: KaPoCE vs GOAT dengan penilaian ala PACE 2021.

Aturan PACE 2021 (heuristic track, batas resmi 10 menit/instance):
  skor instance = 100 * s_min / s, s_min = edit terkecil yang ditemukan siapa pun,
  s = edit milik solver; skor 0 bila tidak ada solusi valid sampai batas waktu;
  skor total = rata-rata skor instance.
Di sini s_min diambil dari solver yang dijalankan (plus --best-known bila diberikan),
jadi angka absolutnya tidak sebanding langsung dengan laporan PACE (yang membandingkan 11 tim).
"""
import argparse
import sys

import bench_common as C


def read_best_known(path):
    bk = {}
    with open(path) as f:
        for line in f:
            p = line.replace(",", " ").split()
            if len(p) >= 2 and p[1].isdigit():
                bk[p[0] if p[0].endswith(".gr") else p[0] + ".gr"] = int(p[1])
    return bk


def inst_score(s, smin):
    if s is None:
        return 0.0
    if s == 0 and smin == 0:
        return 100.0
    return 100.0 * smin / s


def summarize(rows, names, timeout, best_known):
    order, by = C.group_by_instance(rows)
    scores = {s: [] for s in names}
    errs = {s: [] for s in names}
    wins = {s: 0 for s in names}
    table = []
    for inst in order:
        valid = {s: r["edits"] for s, r in by[inst].items() if r["status"] == "OK"}
        cands = list(valid.values())
        if inst in best_known:
            cands.append(best_known[inst])
        smin = min(cands) if cands else None
        any_r = next(iter(by[inst].values()))
        line = [inst, any_r["n"], any_r["m"], smin if smin is not None else "-"]
        for s in names:
            r = by[inst].get(s)
            if r is None:
                line += ["-", "-", "-", "-"]
                continue
            k = valid.get(s)
            sc = inst_score(k, smin) if smin is not None else 0.0
            scores[s].append(sc)
            if k is not None and smin is not None and smin > 0:
                errs[s].append(100.0 * (k / smin - 1))
            line += [r["status"], k if k is not None else "-", "%.2f" % sc, "%.1f" % r["wall_s"]]
        if len(valid) == len(names) and len(set(valid.values())) > 1:
            best = min(valid.values())
            for s, k in valid.items():
                if k == best:
                    wins[s] += 1
        table.append(line)

    out = []
    headers = ["instance", "n", "m", "s_min"]
    for s in names:
        headers += [s + " status", s + " k", s + " skor", s + " t(s)"]
    out.append("=" * 110)
    out.append("HASIL PER INSTANCE - HEURISTIC TRACK (timeout %g s)" % timeout)
    out.append("=" * 110)
    out.append(C.fmt_table(headers, table, left=(0,)))

    stats = []
    for s in names:
        rs = [by[i][s] for i in order if s in by[i]]
        sc = scores[s]
        stats.append({
            "solver": s, "n": len(rs), "avg": sum(sc) / len(sc) if sc else 0.0,
            "best": sum(1 for x in sc if x >= 100.0 - 1e-9),
            "noval": sum(1 for r in rs if r["status"] != "OK"),
            "invalid": sum(r["status"] == "INVALID" for r in rs),
            "noout": sum(r["status"] == "NO_OUTPUT" for r in rs),
            "crash": sum(r["status"] == "CRASH" for r in rs),
            "err": sum(errs[s]) / len(errs[s]) if errs[s] else 0.0,
            "wins": wins[s],
            "t": sum(r["wall_s"] for r in rs) / len(rs) if rs else 0.0,
            "mem": max([r["rss_mb"] for r in rs] or [0]),
        })
    stats.sort(key=lambda d: -d["avg"])
    out.append("")
    out.append("=" * 110)
    out.append("PERINGKAT (skor total PACE = rata-rata skor instance, maks 100)")
    out.append("=" * 110)
    hdr = ["rank", "solver", "skor total", "instance terbaik", "menang langsung", "tanpa solusi valid",
           "invalid", "no output", "crash", "rata2 galat (%)", "rata2 waktu (s)", "mem max (MB)"]
    body = [[i + 1, d["solver"], "%.4f" % d["avg"], "%d/%d" % (d["best"], d["n"]), d["wins"],
             d["noval"], d["invalid"], d["noout"], d["crash"], "%.4f" % d["err"], "%.1f" % d["t"],
             "%.0f" % d["mem"]] for i, d in enumerate(stats)]
    out.append(C.fmt_table(hdr, body, left=(1,)))
    out.append("")
    out.append("Catatan: skor = 100 * s_min / s; s_min dari solver yang dijalankan%s." %
               (" dan file best-known" if best_known else ""))
    out.append("Catatan: 'menang langsung' = instance di mana kedua solver valid dan solver ini lebih sedikit edit.")
    out.append("Catatan: 'rata2 galat' = rata-rata (s / s_min - 1) * 100% pada instance valid dengan s_min > 0.")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Benchmark heuristic track KaPoCE vs GOAT (gaya penilaian PACE 2021).")
    C.add_common_args(ap, default_timeout=20, default_grace=5)
    ap.add_argument("--best-known", metavar="FILE",
                    help="file 'nama_instance jumlah_edit' (satu per baris) sebagai pembanding tambahan")
    args = ap.parse_args()
    bk = read_best_known(args.best_known) if args.best_known else {}
    rows, names, csv_path = C.run_benchmark("heuristic", args)
    C.emit(summarize(rows, names, args.timeout, bk), csv_path, "heuristic")


if __name__ == "__main__":
    main()
