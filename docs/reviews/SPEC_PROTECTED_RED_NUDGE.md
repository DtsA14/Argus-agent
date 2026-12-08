# Spec: tes terlindungi yang merah (H43, versi aman): dorongan ke `ReportConflict` dan label di penghentian macet

Status: **DITOLAK, TIDAK DIBANGUN (review Opus 2026-12-08: DO NOT BUILD)**. Disimpan sebagai catatan. Alasan di bagian 8. Jalur ketat: mengubah teks yang dilihat agen dan alasan penghentian run.
Asal: Atha (2026-12-08): "Beresin dulu perbaikan sesuai urutan opus. 2 dan 3". Usul Opus untuk nomor 3 ("berhenti BLOCKED setelah percobaan 1 bila satu-satunya kriteria gagal adalah tes terlindungi") **tidak dibangun**: lihat bagian 1.

## 1. Mengapa bukan blokir otomatis

`SPEC_REPORT_CONFLICT_V3.md` bagian 1 (C1) menolak dengan sengaja tes lama yang merah karena exception dilempar **di kode produksi** (berkas `path` writable): dari bukti harness itu "tidak bisa dibedakan dari bug agen". Contoh: `test_sales.py::RESULT_KEYS` merah karena agen menambah kunci hasil `checkout`; agen bisa memperbaikinya di percobaan kedua. Memblokir setelah satu percobaan membuang issue yang sebenarnya selesai di percobaan kedua. Gerbang yang benar sudah ada: `ReportConflict` (sekali per run) lalu `acceptance/conflict.py::verify` (tes lama, berkas tidak disentuh agen, terlindungi, bukan tes draf, red check) memberi `BLOCKED test_conflict`.

## 2. Masalah yang masih nyata

Job ffe1 (2026-12-07): kriteria yang gagal sama di dua percobaan (`regression` pada tes terlindungi), `stagnation_rounds 2` menghentikan run dengan alasan "stagnant: the same criteria failed 2 attempts in a row". Dua hal hilang: (a) agen tidak pernah diberi tahu, di percobaan berikutnya, bahwa node yang merah ada di berkas terlindungi dan bahwa `ReportConflict` ada untuk kasus itu (aturan di system prompt hanya satu kalimat umum, jauh dari hasil validasi); (b) manusia melihat "stagnant" tanpa petunjuk bahwa penyebabnya mungkin tes lama yang perlu dilonggarkan, jadi `retry` buta mengulang kegagalan yang sama.

## 3. Perubahan

**3.1 Dorongan di umpan balik percobaan berikutnya.** Di node acceptance (`codetask/run.py`), bila verdict gagal dan `ReportConflict` tersedia untuk run ini (belum dipakai) dan ada node merah (`evidence.failed_nodes` kriteria layer C) yang berkasnya cocok glob terlindungi (`contract.scope.protected` + `repo_protected` yang dibekukan, fungsi `matches` dari `acceptance/contract`), maka `feedback_from` menerima daftar itu (`protected_red`, sampai 5 berkas unik, urut tetap) dan `task_prompt` menambah SATU baris sesudah daftar kriteria yang belum terpenuhi:
`"Failing tests in protected files (you may not change them): a.py, b.py. Fix the code so they pass. Only if the behaviour the issue asks for makes them impossible to pass, write the correct change and call ReportConflict alone in its reply with these files (once per run)."`
Baris ini hanya fakta dari harness (nama berkas dari hasil validasi), tanpa teks dari berkas atau dari model. Bila `ReportConflict` sudah dipakai atau tidak ada dalam allowlist, baris tidak ditambahkan.

**3.2 Label di penghentian macet.** Di `run.py`, pada penghentian `stagnant`, bila SEMUA node merah di verdict terakhir berkasnya terlindungi: alasan menjadi `"stagnant: the same criteria failed N attempts in a row; every failing test is in a protected file (a.py, b.py): an old test may contradict the issue; loosen it (human) or retry"`. Status dan jenis penghentian tidak berubah (`FAILED_ACCEPTANCE`, `stagnant`); hanya teks alasan. Tidak ada penghentian baru.

## 4. Yang TIDAK berubah

Tidak ada blokir otomatis; `ReportConflict`, `conflict.verify`, `stagnation_rounds`, `max_iterations`, penilaian macet per kriteria, batas langkah dan token, `stopped`, `_context_hint`. Checkpoint lama tanpa `protected_red` memberi prompt seperti sebelumnya. Kunci memo: isi pesan percobaan berikutnya berubah hanya bila ada node merah terlindungi (resume setelah deploy di tengah percobaan seperti itu membeli ulang panggilan: sama dengan paparan SPEC_AGENT_STEPS_WROTE_HINT 3b).

## 5. Tes (model dipalsukan)

Percobaan 1 gagal dengan node merah di berkas terlindungi: prompt percobaan 2 memuat baris dorongan dengan berkasnya, dan agen yang memanggil `ReportConflict` mendapat jalur konfirmasi yang ada (tes lama tidak berubah). Node merah di berkas writable: tanpa baris. Campuran: baris hanya untuk berkas terlindungi. `ReportConflict` sudah dipakai atau tidak tersedia: tanpa baris. Lebih dari 5 berkas: dipotong. Penghentian macet dengan semua merah terlindungi: label; dengan satu merah writable: teks lama persis. Run lama tanpa `protected_red`: prompt sama. `audit_run` membangun ulang prompt yang sama (run baru).

## 6. Mutan (sekali)

Dorongan tanpa pemeriksaan terlindungi; dorongan untuk node writable; dorongan bila `ReportConflict` sudah dipakai; label bila satu merah writable (any, bukan all); label menimpa jenis penghentian; daftar tanpa batas 5; berkas bukan unik; node dari layer lain; glob `repo_protected` diabaikan.

## 7. Nilai (jujur)

Tidak menghemat satu percobaan penuh (percobaan 2 tetap jalan). Yang diharapkan (TEBAKAN, belum diukur): agen melapor konflik di percobaan 2 alih-alih berputar, sehingga hasilnya `BLOCKED test_conflict` yang jelas, dan manusia tahu tes mana yang dilonggarkan. Efeknya kecil bila tes lama sudah dilonggarkan di muka (H42, sudah dikerjakan untuk pos-kafe). Pertanyaan untuk review: apakah ini layak dibangun sama sekali.

## 8. Hasil review Opus (2026-12-08): jangan dibangun

- **Cacat fatal 3.1 (dorongan):** `codetask/drafter.py:255` dan `:319` menulis "A new test must be protected", jadi tes baru milik draf sendiri selalu cocok glob terlindungi. Setelah percobaan 1 yang gagal biasa, node merah hampir selalu tes draf itu. Dorongan akan muncul hampir setiap kali, dan label "tes lama mungkin bertentangan" muncul di hampir setiap run macet. Lebih buruk: laporan yang dipicunya dan menyebut tes draf menghentikan run dengan `draft_test_conflict` (`run.py:437`). ERROR pytest di berkas terlindungi (mis. ImportError akibat agen) juga memicu dorongan, laporan ditolak `verify`, dan jatah satu laporan hangus. SPEC_REPORT_CONFLICT_V3 C1 sudah bilang kasus itu tidak bisa dibedakan dari bug agen.
- **Perbaikan yang diperlukan agar aman:** kecualikan tes draf (`intake.approved_tests(record)`) di tiap verdict, tanpa dorongan bila tidak ada record, tanpa dorongan bila ada kriteria non-C yang gagal. Itu biaya jalur ketat besar untuk perubahan perilaku yang hanya tebakan.
- **Premis lain:** `failed_nodes` memang ada ("file::node", pytest FAIL dan ERROR, vitest FAIL saja, maksimum 50). Nama yang benar di allowlist adalah `report_conflict` (huruf kecil). `scripts/audit_run.py:64` tidak punya glob terlindungi atau status konflik, jadi percobaan yang diberi dorongan tampil MISMATCH kecuali daftarnya dicatat di event.
- **Nilai:** satu kejadian (ffe1), H42 sudah melonggarkan tes pos-kafe di muka, dan tidak menghemat uang. Tidak ada kode router, UI, atau antrean yang membaca teks "stagnant"; hanya tes.
- **Pengganti (jalur ringan, bila Atha mau):** petunjuk hanya-tampilan di layar kegagalan router: baca `verdict_N.json` dan kontrak beku, daftar node merah di berkas terlindungi yang BUKAN tes draf, tampilkan "tes terlindungi lama merah: X; pertimbangkan melonggarkan, atau retry". Tidak pernah mengubah `stop_reason`, prompt, atau gerbang. Satu tes yang gagal di kode lama.
- **Sementara:** dicatat di PENDING H54 dan menunggu kasus nyata kedua.
