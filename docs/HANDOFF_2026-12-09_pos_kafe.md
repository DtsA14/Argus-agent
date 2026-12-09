# Serah-terima 2026-12-09: antrean pos-kafe (issue 1-4 selesai, 5-8 belum)

Untuk sesi baru yang pendek. Baca ini dulu; jangan baca ulang seluruh riwayat.

## Tugas sesi baru

1. **Lanjutkan issue 5 sampai 8** antrean `q20261208T182021Z-8b70` (urutan di bagian "Cara menjalankan satu issue"). Batas dari Atha (berikan ulang di sesi baru, satu kalimat): setujui draft dan apply hanya bila bersih; berhenti dan lapor bila ada keraguan, kegagalan kedua pada satu issue, atau biaya satu issue mendekati $1.00; tidak push atau merge pos-kafe; berhenti di issue 8.
2. **Catat setiap temuan pembaca patch yang `concerns` ke dokumen ini**, di bagian "Temuan yang belum dibenerin": nomor issue, job, kutipan keberatan pembaca (dari `jobs/<job>/patch_read_*.json`), hasil pengujian Claude atas klaim itu, dan keputusan Atha (diterima atau tidak, dengan kata eksplisit). Catat juga temuan Claude sendiri dari membaca patch dan nit yang tidak memblokir. Commit dokumen lewat PR docs.
3. Setelah issue 8: tulis serah-terima berikutnya dengan pola yang sama.

## Posisi

- Antrean `q20261208T182021Z-8b70` (dari PRD w5, sha `2aed2115c52c`, repo `pos-kafe`, 8 issue, maks $5.00, $1.00 per job): **issue 1-4 APPLIED**, status antrean WAITING, **issue 5 berikutnya**. Uang sudah dilepas Atha (`queue go`); `queue step` memulai drafter item berikutnya.
- Commit di pos-kafe (branch `argus/j20261208_184552_b7bc`, **belum di-push, belum di-deploy**; push dan merge pos-kafe hak Atha): `2f431d0` (issue 1, label meja dan pelanggan), `d0339b1` (issue 2, catatan per item), `7c6ca7d` (issue 3, void dan refund), `b2f3246` (issue 4, tambah kasir dan ganti sandi). Dasar `746adf3`. Suite pos-kafe di image sandbox (`docker run --rm --network none -e PATH=/usr/local/bin:/usr/bin:/bin -v <pos-kafe>:/ws:ro -w /ws 0c58c92bd679 python3 -m pytest -q -p no:cacheprovider`): 256 lulus.
- Biaya nyata issue 1 $0.085, 2 $0.067, 3 $0.350 (dua run), 4 $0.110. Sisa antrean jauh di bawah $5.00.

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
- **Issue 6 (belum dibangun):** PRD w5 sudah memakai selisih 20 yang benar (w4 menulis 20020).
- Tidak ada temuan untuk issue 1 dan 4 (dua pembaca `ok`).

## Pekerjaan harness yang tercatat (PENDING_PRIORITAS.md)

H42-H55 dan seterusnya. Terpenting: **`retry --continue`** (run baru memakai ruang kerja percobaan terakhir; bukti: issue 3 lulus semua validasi tetapi kehabisan token sebelum `Finish`, dua kali), H45 (percobaan kedua membaca ulang; petunjuk kini mencakup `max_steps` setelah menulis, belum `reservation_exhausted`), H49 (gerbang pembaca angka mahal), H52 (revisi satu issue membasikan semua bacaan).

## Yang berubah hari ini (jangan ulang)

PR #896-#906: gerbang draft `min_tests` (H14, #901), penghentian dini bila `min_tests` mustahil (#902), petunjuk setelah `max_steps` yang sudah menulis (#899), dan config: `budget.max_tokens` 20.000.000, `code_task.max_steps` 90, `large_usd.attempt_tokens` 6.500.000, `drafter.attempt_usd` 0.35, `drafter.max_steps` 32. Koreksi: yang mengikat di issue 3 adalah batas token per percobaan (2.445.082 token di langit-langit 2,5 juta), bukan `attempt_usd`. Koreksi (kode `router/job.py`, `retry`): `retry` butuh sisa jatah job minimal `attempt_usd` 0.45 (jatah agen = min(`agent_max_usd` 0.75, sisa job)), jadi boleh selama job belum memakai lebih dari $0.55; `redraft` butuh `drafter.attempt_usd` 0.35 (sebelumnya 0.70, itu yang menghalangi). Tidak ada angka uang yang perlu diubah; jangan menurunkan `agent_max_usd` (menyempitkan ruang percobaan kedua). Batas per job $1.00 terkunci di antrean; bila perlu lebih longgar, ubah di antrean berikutnya.
