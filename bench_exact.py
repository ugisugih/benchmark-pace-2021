#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Benchmark exact track: KaPoCE vs GOAT dengan penilaian ala PACE 2021.

Aturan PACE 2021 (exact track, batas resmi 30 menit/instance):
  * peringkat = jumlah instance yang terselesaikan; seri dipecah oleh total waktu;
  * solver yang memberi solusi tidak optimal didiskualifikasi.
Script ini memvalidasi setiap output sendiri (harus cluster graph, jumlah edit dihitung ulang),
dan menandai solusi yang tidak optimal dengan membandingkan antar solver.
"""
import argparse
import sys

import bench_common as C


def summarize(rows, names, timeout):
    order, by = C.group_by_instance(rows)
    out = []

    # --- cek optimalitas silang
    suboptimal = {s: 0 for s in names}
    checks = {}
    for inst in order:
        solved = {s: r for s, r in by[inst].items() if r["status"] == "SOLVED"}
        if len(solved) >= 1:
            ref = min(r["edits"] for r in solved.values())
            bad = [s for s, r in solved.items() if r["edits"] > ref]
            for s in bad:
                suboptimal[s] += 1
            if bad:
                checks[inst] = "TIDAK OPTIMAL: " + ",".join(bad)
            elif len(solved) >= 2:
                checks[inst] = "sama"
            else:
                checks[inst] = "-"
        else:
            checks[inst] = "-"

    # --- tabel per instance
    headers = ["instance", "n", "m"]
    for s in names:
        headers += [s + " status", s + " k", s + " t(s)"]
    headers.append("cek optimal")
    table = []
    for inst in order:
        any_r = next(iter(by[inst].values()))
        line = [inst, any_r["n"], any_r["m"]]
        for s in names:
            r = by[inst].get(s)
            if r is None:
                line += ["-", "-", "-"]
            else:
                line += [r["status"], r["edits"] if r["edits"] is not None else "-", "%.2f" % r["wall_s"]]
        line.append(checks[inst])
        table.append(line)
    out.append("=" * 100)
    out.append("HASIL PER INSTANCE - EXACT TRACK (timeout %g s)" % timeout)
    out.append("=" * 100)
    out.append(C.fmt_table(headers, table, left=(0,)))

    # --- ranking ala PACE
    stats = []
    for s in names:
        rs = [by[i][s] for i in order if s in by[i]]
        solved = [r for r in rs if r["status"] == "SOLVED"]
        tsum = sum(r["wall_s"] for r in solved)
        stats.append({
            "solver": s, "total": len(rs), "solved": len(solved), "tsum": tsum,
            "tpen": tsum + timeout * (len(rs) - len(solved)),
            "timeout": sum(r["status"] == "TIMEOUT" for r in rs),
            "invalid": sum(r["status"] == "INVALID" for r in rs),
            "crash": sum(r["status"] == "CRASH" for r in rs),
            "subopt": suboptimal[s],
            "mem": max([r["rss_mb"] for r in rs] or [0]),
        })
    stats.sort(key=lambda d: (-d["solved"], d["tsum"]))
    out.append("")
    out.append("=" * 100)
    out.append("PERINGKAT (kriteria PACE: jumlah solved, seri -> total waktu)")
    out.append("=" * 100)
    hdr = ["rank", "solver", "solved", "total waktu solved (s)", "waktu + penalti timeout (s)",
           "timeout", "invalid", "crash", "tidak optimal", "mem max (MB)"]
    body = [[i + 1, d["solver"], "%d/%d" % (d["solved"], d["total"]), "%.2f" % d["tsum"], "%.2f" % d["tpen"],
             d["timeout"], d["invalid"], d["crash"], d["subopt"], "%.0f" % d["mem"]]
            for i, d in enumerate(stats)]
    out.append(C.fmt_table(hdr, body, left=(1,)))
    out.append("")
    dq = [d["solver"] for d in stats if d["subopt"] or d["invalid"]]
    if dq:
        out.append("PERHATIAN: %s memberi output tidak valid / tidak optimal -> pada PACE akan didiskualifikasi."
                   % ", ".join(dq))
    out.append("Catatan: 'tidak optimal' dinilai relatif terhadap solusi terbaik di antara solver yang dijalankan.")
    out.append("Catatan: waktu = wall-clock; 'waktu + penalti' menghitung tiap instance gagal sebagai %g s." % timeout)
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description="Benchmark exact track KaPoCE vs GOAT (gaya penilaian PACE 2021).")
    C.add_common_args(ap, default_timeout=60, default_grace=2)
    args = ap.parse_args()
    rows, names, csv_path = C.run_benchmark("exact", args)
    C.emit(summarize(rows, names, args.timeout), csv_path, "exact")


if __name__ == "__main__":
    main()
