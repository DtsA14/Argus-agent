# Serah-terima 2026-12-09: antrean pos-kafe (issue 1-6 selesai, 7-8 belum)

Untuk sesi baru yang pendek. Baca ini dulu; jangan baca ulang seluruh riwayat.

## Tugas sesi baru

1. **Lanjutkan issue 7 sampai 8** antrean `q20261208T182021Z-8b70` (urutan di bagian "Cara menjalankan satu issue"). Batas dari Atha (berikan ulang di sesi baru, satu kalimat): setujui draft dan apply hanya bila bersih; berhenti dan lapor bila ada keraguan, kegagalan kedua pada satu issue, atau biaya satu issue mendekati $1.00; tidak push atau merge pos-kafe; berhenti di issue 8.
2. **Catat setiap temuan pembaca patch yang `concerns` ke dokumen ini**, di bagian "Temuan yang belum dibenerin": nomor issue, job, kutipan keberatan pembaca (dari `jobs/<job>/patch_read_*.json`), hasil pengujian Claude atas klaim itu, dan keputusan Atha (diterima atau tidak, dengan kata eksplisit). Catat juga temuan Claude sendiri dari membaca patch dan nit yang tidak memblokir. Commit dokumen lewat PR docs.
3. Setelah issue 8: tulis serah-terima berikutnya dengan pola yang sama.

## Posisi

- Antrean `q20261208T182021Z-8b70` (dari PRD w5, sha `2aed2115c52c`, repo `pos-kafe`, 8 issue, maks $5.00, $1.00 per job): **issue 1-6 APPLIED**, status antrean WAITING, **issue 7 berikutnya**. Uang sudah dilepas Atha (`queue go`); `queue step` memulai drafter item berikutnya.
- Commit di pos-kafe (branch `argus/j20261208_184552_b7bc`, **belum di-deploy**; 2026-12-09 Atha bilang "timpa aja gpp" untuk Render, jadi gue push `main` dan branch itu sampai `d6b107b` (issue 1-5, fast-forward dari `5698579`); issue 6 belum di-push; push dan merge pos-kafe tetap hak Atha, per kata): `2f431d0` (issue 1, label meja dan pelanggan), `d0339b1` (issue 2, catatan per item), `7c6ca7d` (issue 3, void dan refund), `b2f3246` (issue 4, tambah kasir dan ganti sandi), `d6b107b` (issue 5, stok masuk dan hitung stok), `d90f01d` (issue 6, shift kasir dan panel kas). Dasar `746adf3`. Suite pos-kafe di image sandbox (`docker run --rm --network none -e PATH=/usr/local/bin:/usr/bin:/bin -v <pos-kafe>:/ws:ro -w /ws 0c58c92bd679 python3 -m pytest -q -p no:cacheprovider`): 289 lulus (setelah issue 6).
- Biaya nyata issue 5 $0.160 (drafter 0.084, agen 0.076; pembaca 0.034), issue 6 $0.24 (drafter 0.074, agen 0.097, pembaca 0.046), issue 1 $0.085, 2 $0.067, 3 $0.350 (dua run), 4 $0.110. Sisa antrean jauh di bawah $5.00.

## Cara menjalankan satu issue (urutan)

Perintah yang butuh kunci memakai bentuk `--key-file openrouter=<file kunci Argus milik Atha> --yes` pada `scripts/argus.py` saja (hook menolak bentuk lain; jangan menulis atau membaca jalur kuncinya).

1. `argus queue step <antrean> --item N --key-file ... --yes` (drafter, sekitar 3-7 menit).
2. Baca `jobs/<job>/runs/<job>-d1/DRAFT_REVIEW.md`: tes lama tidak boleh dihapus atau dilemahkan, `min_tests` pas, validasi `regression` mencakup tes issue sebelumnya, peringatan "old tests may break" adalah heuristik (positif palsu pernah terjadi di issue 4). Lalu `argus approve <job> --sha <sha> --key-file ... --yes` (agen, sekitar 3-15 menit).
3. Saat `REVIEW_READY`: baca `runs/<job>-a?/review/changes.patch` (inti kode, hak akses, rendering aman), jalankan `argus patch-read-run <job> --cap-usd 0.20 --key-file ... --yes` (pembaca kedua, DeepSeek, butuh 126-208 detik dan pernah lebih: **jangan beri batas waktu perintah di bawah 600 detik, atau jalankan di latar belakang**; satu kali dibunuh di detik 280, panggilan yang terbunuh tetap dicatat dengan biaya terburuknya sekitar $0.065 dan mengisi batas $0.20. Bila terbunuh, jalankan lagi: bacaan pertama tetap sah), lalu `argus apply <job> --read-sha <12 hex> --reader argus --note "..."`. `apply` hanya membuat commit lokal.
4. Pantau dengan skrip kecil yang membaca `job.json` (status `AWAITING_APPROVAL`, `REVIEW_READY`, `AGENT_FAILED` adalah langkah manusia). Jangan mengandalkan format teks `queue status`: itu yang membuat pemantau buta saat draft menunggu.

Aturan yang berlaku (harus diberikan ulang oleh Atha di sesi baru): setujui draft dan apply hanya bila bersih; berhenti dan lapor bila ada keraguan, kegagalan kedua pada satu issue, atau biaya satu issue mendekati $1.00; tidak push atau merge pos-kafe; `queue go` hanya diketuk Atha; penerimaan `concerns` pembaca patch (`--accept-concerns`) hanya dengan kata eksplisit Atha (classifier menolak bila gue menafsirkan).

## Temuan yang belum dibenerin (simpan untuk topik baru)

- **Issue 2:** `_clean_label` ganda di `src/pos_kafe/sales.py` (identik dengan milik issue 1; yang kedua menimpa). Hapus satu.
- **Issue 3:** `status TEXT NOT NULL DEFAULT selesai` tanpa kutip di `db.py` (dua tempat: `SCHEMA_STATEMENTS` dan `_TRANSACTION_VOID_COLUMNS`), padahal issue menulis `DEFAULT 'selesai'`. Berfungsi di SQLite 3.45.1 (diuji create dan ALTER), satu pembaca patch menulis `concerns`, Atha menerima. Merapikan kutip membuat `tests/test_void.py::test_init_db_gives_transactions_the_three_void_columns` gagal karena tes draf itu menegaskan nilai default `selesai` tanpa kutip: perbaikan butuh mengubah tes itu menjadi `'selesai'` (tes terlindungi, keputusan Atha).
- **Issue 3 (produk):** transaksi yang dibatalkan hilang dari riwayat (`list_transactions` hanya baris `selesai`, sesuai teks PRD), jadi kolom "Batal" tidak pernah terlihat di daftar; hanya struk (`get_transaction`) menampilkan "Batal".
- **Issue 5:** dua pembaca `ok`. Nit (Claude reader): warna hijau/merah kolom "Perubahan" ditulis di bawah `.form-stok` padahal tabelnya di luar form, jadi kemungkinan tidak tampil (CSS di `pages.py`). `GET /stock-movements` boleh dibaca kasir (sesuai teks issue; hanya POST admin). Baca-ubah stok di `record_stock_movement` terjadi sebelum blok transaksi (celah balapan kecil di satu proses; tidak diuji).
- **Issue 6 (concerns diterima Atha, 2026-12-09, kata: "Ok terima concern dan masukin ke handoff"):** job `j20261209_041819_86f6`. Pembaca 1 (hy4-flash) `ok`; pembaca 2 (DeepSeek 1017) `concerns`, severity `blocker`: "sales._clean_cash accepts float values whose .is_integer() is true (e.g. opening_cash=100000.0) and stores them as integers. The issue requires opening_cash and closing_cash to be integers; those non-int floats should raise ValueError." Uji Claude: klaim benar (`open_shift(..., 100000.0)` disimpan 100000; 100000.5, True dan '100' ditolak). Penilaian Claude: nit, bukan blocker (nilai tetap bulat; layar mengirim angka bulat; `sales.py:171` memakai aturan sama untuk `amount_paid`). Diterapkan dengan `--accept-concerns` (kata Atha). Perbaikan bila mau: tolak float di `_clean_cash` (butuh retry agen; tes terlindungi).
- **Issue 6 (catatan Claude):** `/shift/close` memakai waktu jam server saat tutup; penjualan yang dibuat setelah tutup tidak masuk. Selisih 20 (119980 vs 120000) benar.
- Tidak ada temuan untuk issue 1 dan 4 (dua pembaca `ok`).

## Pekerjaan harness yang tercatat (PENDING_PRIORITAS.md)

H42-H55 dan seterusnya. Terpenting: **`retry --continue`** (run baru memakai ruang kerja percobaan terakhir; bukti: issue 3 lulus semua validasi tetapi kehabisan token sebelum `Finish`, dua kali), H45 (percobaan kedua membaca ulang; petunjuk kini mencakup `max_steps` setelah menulis, belum `reservation_exhausted`), H49 (gerbang pembaca angka mahal), H52 (revisi satu issue membasikan semua bacaan).

## Yang berubah hari ini (jangan ulang)

PR #896-#906: gerbang draft `min_tests` (H14, #901), penghentian dini bila `min_tests` mustahil (#902), petunjuk setelah `max_steps` yang sudah menulis (#899), dan config: `budget.max_tokens` 20.000.000, `code_task.max_steps` 90, `large_usd.attempt_tokens` 6.500.000, `drafter.attempt_usd` 0.35, `drafter.max_steps` 32. Koreksi: yang mengikat di issue 3 adalah batas token per percobaan (2.445.082 token di langit-langit 2,5 juta), bukan `attempt_usd`. Koreksi (kode `router/job.py`, `retry`): `retry` butuh sisa jatah job minimal `attempt_usd` 0.45 (jatah agen = min(`agent_max_usd` 0.75, sisa job)), jadi boleh selama job belum memakai lebih dari $0.55; `redraft` butuh `drafter.attempt_usd` 0.35 (sebelumnya 0.70, itu yang menghalangi). Tidak ada angka uang yang perlu diubah; jangan menurunkan `agent_max_usd` (menyempitkan ruang percobaan kedua). Batas per job $1.00 terkunci di antrean; bila perlu lebih longgar, ubah di antrean berikutnya.

## Uji effort low untuk drafter dan coder (mulai 2026-12-09, Atha: "uji dulu drafter dan coder default vs low")

Ukur issue 5-6: model 79-97% waktu (drafter 471 dari 575 detik, agen 283 dari 356 detik), sandbox 1-3 detik per run; reasoning 69% (drafter) dan 80% (agen) dari token output. Peran `coder` dan `drafter` belum memakai effort low (yang low: penulis PRD, penulis issue, e1). Uji: 4 kombinasi (drafter default/low x coder default/low) x 2 ulangan pada issue 6 yang sama di commit `d6b107b`, config tiruan di `~/argus-experiments/effort_v0/` (config live tidak disentuh), job di `~/argus-experiments/effort_v0/jobs`. Patokan netral: 17 tes `tests/test_shift.py` dari drafter asli dan suite penuh. **Hasil (8 job, issue 6, 2 ulangan per kombinasi; biaya seluruh uji sekitar $0.48):**

| | rata-rata waktu | rata-rata biaya | patokan (17 tes asli + suite) | reasoning |
|---|---|---|---|---|
| coder default (4 job) | 507 dtk, 53-79 panggilan | $0.046 | 2 dari 4 gagal (DD2: 1 tes; LD1: 2 tes, menerima teks `'100000'` sebagai kas) | 38-67 rb token |
| coder low (4 job) | 178 dtk, 23-47 panggilan | $0.016 | 0 dari 4 gagal | 4-11 rb token |
| drafter default (4 job) | 343 dtk | $0.031 | - | 19-50 rb token |
| drafter low (4 job) | 310 dtk | $0.026 | - | 15-47 rb token (turun sebagian saja) |

Bacaan: coder low sekitar 3x lebih cepat dan 3x lebih murah, dan tidak terlihat lebih buruk di 4 job ini; drafter low tidak terbukti lebih cepat (reasoning hanya turun sebagian, satu job 544 dtk). Batas bacaan: satu issue, 4 job per sisi, patokan ditulis oleh drafter default (condong ke gaya itu), tidak ada pembaca patch yang dijalankan, kegagalan patokan muncul di sisi default saja. Bukan dasar cukup untuk ubah config; langkah berikut bila Atha mau: ulang di 1-2 issue lain, lalu PR config `roles.coder.params` (strict, kata Atha). Data mentah: `~/argus-experiments/effort_v0/` (`evaluate.py`, `jobs/`). Perubahan config nyata tetap PR strict-lane atas kata Atha.
