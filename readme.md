# bench-script

Script benchmark untuk membandingkan solver **cluster editing** PACE 2021 milik tim **KaPoCE** dan **GOAT**,
dengan penilaian yang meniru aturan resmi PACE 2021 (exact track dan heuristic track).

## Isi folder

| File                 | Fungsi                                                                                        |
| -------------------- | --------------------------------------------------------------------------------------------- |
| `bench_exact.py`     | Benchmark exact track (peringkat: jumlah instance solved, seri dipecah total waktu)           |
| `bench_heuristic.py` | Benchmark heuristic track (skor PACE: rata-rata `100 * s_min / s`)                            |
| `bench_common.py`    | Modul bersama: pencarian instance, runner, validator, CSV, tabel (jangan dijalankan langsung) |

Ketiga file harus berada di folder yang sama. Hasil run disimpan di `results/` (dibuat otomatis).

## Kebutuhan

- Linux (memakai `os.wait4` untuk mengukur CPU dan memori)
- Python 3.6+, tanpa library tambahan
- Solver sudah dibuild (lihat bagian "Lokasi default")

## Struktur folder yang diasumsikan

Script menebak lokasi lain dari folder induknya (`--root`, default: satu level di atas `bench-script/`):

```
~/Tugas/DAL/
├── bench-script/                      <- script ada di sini
├── kapoce/cluster_editing/
│   ├── build/exact                    <- binary KaPoCE exact
│   ├── build/heuristic                <- binary KaPoCE heuristic
│   └── instances/{exact,heur}/        <- instance .gr
└── goat/
    ├── exact/exe_exact/main_exact
    ├── exact/instances/public/        <- instance exact GOAT
    ├── heuristic/exe_heuristic/main_heuristic
    └── heuristic/instances_heur/      <- instance heuristic GOAT
```

Kalau lokasi berbeda, ubah lewat opsi `--root`, `--kapoce-bin`, `--goat-bin`, `--kapoce-inst-dir`, `--goat-inst-dir`.

## Cara menjalankan

```bash
cd ~/Tugas/DAL/bench-script

# 1. Selalu cek rencana dulu (instance + perintah), tanpa menjalankan solver
python3 bench_exact.py --dry-run
python3 bench_heuristic.py --dry-run

# 2. Uji cepat: 5 instance terkecil
python3 bench_exact.py --limit 5 --timeout 30

# 3. Run sebenarnya
python3 bench_exact.py --timeout 60 --max-size-mb 1
python3 bench_heuristic.py --timeout 30 --max-size-mb 20 --keep-solutions
```

Instance selalu dijalankan **satu per satu** dan diurutkan dari file terkecil, supaya pengukuran waktu adil
dan instance mudah muncul lebih dulu. Untuk run panjang, jalankan di `tmux`/`screen`.

### Opsi

| Opsi                                 | Default                                                                                        | Keterangan                                                                                                                                 |
| ------------------------------------ | ---------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| `--timeout S`                        | exact 60, heuristic 20                                                                         | Batas waktu per instance (detik). Nilai resmi PACE: 1800 (exact), 600 (heuristic)                                                          |
| `--grace S`                          | exact 2, heuristic 5                                                                           | Jeda SIGTERM ke SIGKILL (detik)                                                                                                            |
| `--solvers a,b`                      | `kapoce,goat`                                                                                  | Jalankan sebagian solver saja                                                                                                              |
| `--inst-source`                      | `common`                                                                                       | `common`: hanya instance yang namanya sama **dan** isinya identik di kedua folder. `kapoce` / `goat`: pakai satu folder untuk kedua solver |
| `--only REGEX`                       | -                                                                                              | Filter nama file, mis. `--only 'exact0[0-4]'`                                                                                              |
| `--max-size-mb N`                    | -                                                                                              | Lewati instance yang file `.gr`-nya lebih besar dari N MB                                                                                  |
| `--limit N`                          | -                                                                                              | Hanya N instance pertama (terkecil)                                                                                                        |
| `--out-dir DIR`                      | `bench-script/results`                                                                         | Folder hasil                                                                                                                               |
| `--resume CSV`                       | -                                                                                              | Lanjutkan run yang terputus dari CSV sebelumnya (pasangan solver+instance yang sudah ada dilewati)                                         |
| `--keep-solutions`                   | mati                                                                                           | Simpan output solver di `out-dir/solutions/<solver>/<instance>.sol`                                                                        |
| `--lenient`                          | mati                                                                                           | Abaikan baris output yang bukan `u v` (kalau solver mencetak log ke stdout)                                                                |
| `--dry-run`                          | mati                                                                                           | Tampilkan rencana lalu keluar                                                                                                              |
| `--kapoce-cwd DIR`, `--goat-cwd DIR` | folder binary KaPoCE bila ada `strong.ini` di sana; selain itu folder tempat script dijalankan | Folder kerja saat solver dijalankan. Perlu bila solver membaca file config relatif, mis. KaPoCE butuh `strong.ini`                         |
| `--kapoce-cmd T`, `--goat-cmd T`     | lihat bawah                                                                                    | Template perintah; placeholder `{bin}` dan `{T}` (batas waktu, bilangan bulat)                                                             |
| `--best-known FILE`                  | -                                                                                              | (heuristic) file `nama_instance jumlah_edit` per baris, sebagai pembanding tambahan untuk `s_min`                                          |

Template perintah default:

| Track     | KaPoCE                   | GOAT    |
| --------- | ------------------------ | ------- |
| exact     | `{bin}`                  | `{bin}` |
| heuristic | `{bin} --time-limit={T}` | `{bin}` |

Input dibaca solver dari **stdin** dan output ditulis ke **stdout** (format PACE). Kalau GOAT butuh argumen
lain, mis. `--goat-cmd "{bin} --opsi"`.

## Cara script menilai

### Validasi (kedua track)

Setiap output solver diperiksa ulang oleh script: edit diterapkan ke graf input (symmetric difference), lalu
dicek apakah hasilnya cluster graph (tiap komponen terhubung adalah klik). Jumlah edit **dihitung sendiri**,
bukan dari klaim solver. Output dianggap tidak valid bila ada baris bukan `u v`, simpul di luar rentang,
`u == v`, edit duplikat, atau hasilnya bukan cluster graph.

### Exact track

- Peringkat: jumlah instance **SOLVED** terbanyak; seri dipecah total waktu instance yang solved.
- Solver yang menyentuh batas waktu mendapat status `TIMEOUT`.
- Bila dua solver sama-sama solved tetapi jumlah editnya berbeda, solver dengan edit lebih banyak ditandai
  **TIDAK OPTIMAL**. Di PACE, solver seperti itu didiskualifikasi.

### Heuristic track

- Skor instance = `100 * s_min / s`, dengan `s` = jumlah edit solver dan `s_min` = edit terkecil yang ditemukan
  (dari solver yang dijalankan, plus `--best-known` bila ada).
- Skor 0 bila tidak ada solusi valid. Skor total = rata-rata skor semua instance (maks 100).
- Heuristic diberi batas waktu `--timeout`. Solver menerima **SIGTERM** pada batas waktu dan harus mencetak
  solusi terbaiknya. KaPoCE membatasi waktu sendiri lewat `--time-limit`, jadi SIGTERM baru dikirim setelah
  `timeout + grace` sebagai pengaman.

> **Penting:** `s_min` hanya berasal dari dua solver ini, jadi skor absolut tidak sebanding langsung dengan
> laporan PACE (yang membandingkan 11 tim). Yang bermakna adalah selisih relatif KaPoCE vs GOAT.

## Cara membaca output

### Saat berjalan

```
[  3/50] exact015.gr  (n=120, m=840)
      kapoce  SOLVED    k=412       wall=    0.84s  cpu=    0.83s  mem=   25.1MB
      goat    TIMEOUT   k=-         wall=   60.01s  cpu=   59.90s  mem=  210.4MB
```

`k` adalah jumlah edit (dihitung ulang oleh validator), `wall` waktu dinding, `cpu` user+sys, `mem` memori puncak.
Teks setelah `<-` adalah catatan (alasan invalid, exit code, ujung stderr solver bila gagal).

### Status

| Track     | Status      | Arti                                                                                   |
| --------- | ----------- | -------------------------------------------------------------------------------------- |
| exact     | `SOLVED`    | Selesai sebelum batas waktu, exit code 0, output valid                                 |
| exact     | `TIMEOUT`   | Terkena batas waktu                                                                    |
| heuristic | `OK`        | Ada solusi valid                                                                       |
| keduanya  | `INVALID`   | Ada output tetapi tidak valid (lihat catatan)                                          |
| heuristic | `NO_OUTPUT` | Tidak ada output valid dan output kosong (biasanya tidak mencetak solusi saat SIGTERM) |
| keduanya  | `CRASH`     | Gagal start, atau berhenti dengan exit code bukan 0 tanpa output valid                 |

Catatan: output kosong adalah solusi valid (0 edit) bila graf input memang sudah cluster graph.

### Ringkasan akhir

1. **Hasil per instance**: status, `k`, dan waktu tiap solver per instance. Exact punya kolom `cek optimal`
   (`sama` / `TIDAK OPTIMAL: <solver>` / `-`). Heuristic punya kolom `s_min` dan skor per solver.
2. **Peringkat**
   - Exact: `solved`, total waktu solved, waktu + penalti timeout (tiap instance gagal dihitung sebesar timeout),
     jumlah timeout/invalid/crash, jumlah solusi tidak optimal, memori maksimum.
   - Heuristic: skor total, jumlah instance terbaik, "menang langsung" (instance di mana kedua solver valid dan
     solver ini punya edit lebih sedikit), jumlah tanpa solusi valid, rata-rata galat `(s / s_min - 1) * 100%`,
     rata-rata waktu, memori maksimum.

### File hasil di `results/`

| File                                | Isi                                            |
| ----------------------------------- | ---------------------------------------------- |
| `results_<track>_<timestamp>.csv`   | Data mentah, satu baris per (solver, instance) |
| `summary_<track>_<timestamp>.txt`   | Salinan ringkasan akhir                        |
| `solutions/<solver>/<instance>.sol` | Output solver (hanya bila `--keep-solutions`)  |

Kolom CSV: `track, instance, n, m, solver, status, edits, wall_s, cpu_s, rss_mb, exit_code, signaled, note`.
`signaled` bernilai 1 bila script mengirim SIGTERM ke solver. CSV langsung bisa dibuka di spreadsheet atau
pandas untuk membuat tabel dan grafik laporan.

## Tips

- Untuk instance besar di heuristic (SNAP, jutaan edge), validator Python butuh RAM beberapa GB.
  Pakai `--max-size-mb` untuk membatasi.
- Run terputus? Jalankan ulang perintah yang sama dengan `--resume results/results_<track>_<timestamp>.csv`.
- Ingin membandingkan hanya satu solver dulu (mis. untuk debugging): `--solvers goat`.
- Kalau banyak `INVALID` karena solver mencetak log ke stdout, coba `--lenient`.
- Hasil exact bisa dijadikan `--best-known` untuk heuristic bila instance-nya sama.

## Pemecahan masalah

| Gejala                                                            | Penyebab / solusi                                                                                                                               |
| ----------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| `Executable ... tidak ditemukan`                                  | Path binary salah. Pakai `--kapoce-bin` / `--goat-bin`                                                                                          |
| `Tidak ada nama instance yang sama`                               | Nama file berbeda di kedua folder. Pakai `--inst-source kapoce` atau `goat`                                                                     |
| `PERINGATAN: ... isinya beda di kedua folder`                     | Instance dengan nama sama tetapi isi berbeda dilewati agar perbandingan adil                                                                    |
| GOAT heuristic selalu `NO_OUTPUT`                                 | Solver kemungkinan tidak menangani SIGTERM, atau punya argumen batas waktu sendiri. Cek `--goat-cmd`                                            |
| Semua status `INVALID` dengan catatan `bukan edit 'u v'`          | Solver mencetak teks tambahan ke stdout. Pakai `--lenient`                                                                                      |
| KaPoCE `CRASH` dengan `Could not load config file at: strong.ini` | Biasanya otomatis teratasi bila `strong.ini` ada di folder binary (`build/`). Kalau tidak, pakai `--kapoce-cwd <folder yang berisi strong.ini>` |
| Semua status `CRASH`                                              | Catatan stderr solver ada di kolom `note` CSV. Jalankan manual juga: `cat instance.gr \| ./binary > out.txt` lalu lihat pesan error             |
