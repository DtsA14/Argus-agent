# Spec: gerbang draft menolak `min_tests` yang lebih besar dari jumlah tes yang benar-benar jalan (H14)

Status: **draf spec, menunggu review Opus (baca saja)**. Jalur ketat: mengubah gerbang draft (`acceptance/draft.py`).
Asal: PENDING H14 (kasus 1: draft issue 3 POS phase 3 menulis `min_tests: 19` untuk berkas yang punya 13) dan kasus 2: draft issue 1 antrean pos-kafe w5 (2026-12-08) menulis `min_tests: 18` untuk `tests/test_db.py` yang punya 15 tes (12 lama + 3 baru). Dua run agen (`a1`, `a2`) gagal dengan `validation:db: 15 tests ran, contract requires at least 18`, tanpa agen mana pun yang bisa lulus. Atha (2026-12-08): "Benerin dulu H14 bro, karena kemungkinan terjadi lagi di issue2 berikutnya".

## 1. Masalah

`min_tests` diisi model drafter (`codetask/drafter.py` `min_tests: int`, "The least number of tests this validation must run"). Pemeriksaan draf (`acceptance/draft.py::check`) tidak membandingkannya dengan jumlah tes yang benar-benar jalan. Validasi yang punya tes baru berstatus `fail` di baseline dengan sengaja, jadi alasan "N tests ran, contract requires at least M" tidak tampak sebagai masalah. Draf diterima, manusia menyetujui, agen berjalan dan tidak mungkin lulus: setiap run hangus ($0,05 sampai $0,10) dan antrean berhenti.

## 2. Perubahan

Di `baseline_problems` (`acceptance/draft.py`), untuk setiap validasi yang berjalan di baseline (draf tes sudah terpasang, `validate(spec, ws, ...)`), bila `evidence.tests_run` adalah bilangan bulat dan `spec["min_tests"]` adalah bilangan bulat lebih besar darinya, tambahkan masalah dan jangan jalankan `red_by_assertion` untuk validasi itu (seperti masalah lain di sana):

`validation {id}: min_tests is {min} but the validation runs only {tests_run} tests on the baseline, the new tests included; tests are protected, so no change to the code can make it run more. Set min_tests to at most {tests_run} (the number of tests the validation really runs).`

Cabang `if not new:` (validasi tanpa tes baru) tidak berubah: di sana baseline harus `pass`, dan `tests_run < min_tests` sudah membuatnya gagal dengan alasan yang sama. Gerbang baru melengkapi cabang validasi yang punya tes baru, yang sengaja merah.

`tests_run` dari bukti validasi: pytest (`acceptance/validation.py` ~509) dan vitest (~569); `None` (keluaran tidak terbaca) berarti gerbang tidak berlaku. Masalah ini masuk ke `problems` laporan (`report["ok"]` salah), jadi drafter menerimanya di pengajuan berikutnya seperti masalah draf lain (jatah submit tidak berubah).

## 3. Yang TIDAK berubah

`min_tests` yang lebih kecil atau sama dengan `tests_run` (termasuk jauh lebih kecil: itu longgar, bukan mustahil); `max_skipped`, `must_pass`, kontrak, `collection_problems`, `red_by_assertion`, `reference_problems`, drafter dan promptnya, agen, kontrak yang sudah dibekukan dan job yang sudah disetujui. Tidak ada kunci memo, versi prompt, atau skema baru. Bukti `baseline[id]` di `check_report.json` tidak berubah bentuk.

## 4. Mengapa aman (tidak menolak draf yang benar)

Baseline menjalankan perintah validasi yang SAMA dengan yang dijalankan harness saat penerimaan, di ruang kerja yang berisi berkas tes yang SAMA (berkas tes dilindungi: agen tidak bisa menambah atau mengubah tes). Jumlah tes yang dikumpulkan tidak bergantung pada perbaikan kode, kecuali pengumpulan dinamis yang bergantung pada kode produksi (parametrize dari kode, skipif). Untuk kasus langka itu penolakan memberi drafter pesan yang jelas dan angka yang bisa diturunkan; drafter diminta menurunkan `min_tests` ke jumlah yang terlihat, dan itu tidak melemahkan kontrak karena `must_pass` tetap mengunci tes yang wajib.

## 5. Tes (di `tests/test_draft.py`, `validate` dipalsukan seperti tes baseline di sekitarnya)

1. Validasi dengan tes baru, `min_tests` 18, `tests_run` 15: satu masalah dengan angka 18 dan 15 dan nama validasinya; `red_by_assertion` tidak dijalankan untuk validasi itu.
2. `min_tests` 15, `tests_run` 15: tanpa masalah dari gerbang ini. `min_tests` 10, `tests_run` 15: tanpa masalah.
3. `tests_run` `None`, bukan bilangan bulat, atau bool: gerbang tidak berlaku. `min_tests` bukan bilangan bulat: tidak berlaku.
4. Dua validasi, hanya satu yang berlebih: satu masalah, bernama validasi itu.
5. Validasi tanpa tes baru dengan `tests_run` kurang dari `min_tests`: masalahnya tetap dari cabang `no new test` (satu pesan, tidak ganda).
6. Lewat `check` penuh dengan draf contoh dan `min_tests` dinaikkan melewati jumlah nyata: `report["ok"]` salah dan masalahnya ada di `problems`.
7. Dua tes yang ada (`test_draft.py`, `test_drafter_form_fixes.py`, `test_vitest_validation.py`) tetap lulus tanpa perubahan.

## 6. Mutan (sekali)

Gerbang dihapus; `>` jadi `>=` (menolak min sama dengan jumlah); `>` jadi `<`; memakai `collected` yang salah atau `failures` alih-alih `tests_run`; berlaku untuk bool atau float; berlaku saat `tests_run` `None`; tidak menghentikan `red_by_assertion`; pesan tanpa angka; hanya validasi pertama yang diperiksa; berlaku di cabang `if not new` sehingga masalah ganda.

## 7. Risiko

Rendah. Perubahan hanya menolak draf yang pasti gagal. Risiko sisa: draf yang tadinya diterima dan kebetulan lulus karena pengumpulan dinamis kini ditolak (sangat langka); drafter diberi jalan keluar jelas.
