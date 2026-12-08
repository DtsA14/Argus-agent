# Spec: berhenti setelah verdict pertama bila `min_tests` mustahil dipenuhi (gagal cepat)

Status: **draf, menunggu review Opus (baca saja)**. Jalur ketat: mengubah keputusan penghentian run agen (`codetask/run.py`).
Asal: Atha (2026-12-08): "Harsunya ga usah nunggu setengah jam lebih buat ngejalanin satu run udah bisa ketauan kalo emang prosesnya ga bener", "Ya udah kerjain sekalian". Kejadian: job j20261208_165658_ae62: kontrak `db` min_tests 18, berkas `tests/test_db.py` punya 15 tes; verdict percobaan PERTAMA sudah menulis "15 tests ran, contract requires at least 18", tapi harness menjalankan 3 percobaan dan 2 run (sekitar 25 menit, $0,26) untuk kegagalan yang sama. Gerbang draft H14 (SPEC_DRAFT_MIN_TESTS_GATE) mencegah draf baru; spec ini adalah lapis kedua untuk kontrak yang sudah terlanjur dibekukan atau lolos gerbang.

## 1. Aturan

Di node `acceptance` (`codetask/run.py`), sesudah verdict dan sesudah semua cabang yang sudah ada yang menghentikan run lebih dulu (lulus, `blocked`, `llm_failed`, `test_conflict`, `test_detection`, `draft_test_conflict`), dan SEBELUM cabang `max_iterations` / `stagnant` / `admission`: bila ada validasi `V` dalam kontrak yang memenuhi SEMUA:

1. kriteria `validation:<V.id>` ada di verdict dan statusnya bukan `pass`;
2. `evidence.tests_run` dan `V.min_tests` keduanya bilangan bulat (bukan bool) dan `tests_run < min_tests`;
3. `evidence.errors` kosong/0 dan `evidence.consistent` tidak `False` (hitungan bisa dipercaya: bukan kesalahan pengumpulan);
4. setiap jalur pada argumen `V` (setelah `-m pytest` untuk python, setelah `run` untuk vitest; bagian sebelum `::` bila node id) adalah berkas yang cocok glob terlindungi (`contract.scope.protected` + `repo_protected` yang dibekukan di setup, fungsi `acceptance.contract.matches`). Jalur yang bukan berkas terlindungi (direktori, glob lain, tak cocok) membuat `V` TIDAK memenuhi syarat.

maka run berhenti dengan `FAILED_ACCEPTANCE` (status yang sudah ada), `verdict` dan `failures` seperti biasa, dan alasan:
`unmeetable_contract: validation {V.id} runs {tests_run} tests but the contract requires at least {min_tests}; its test files are protected, so no change to the code can add tests. The draft's min_tests is wrong: redraft with a note, or abandon`.

## 2. Mengapa aman

Berkas tes terlindungi tidak bisa diubah agen (`scope:protected` menggagalkan perubahan), jadi jumlah tes yang dikumpulkan perintah itu tetap sama di semua percobaan, kecuali pengumpulan dinamis yang bergantung pada kode produksi (parametrize dari kode, skipif): sangat langka, dan syarat 3 menolak hitungan yang mungkin terlalu rendah. Bila ada keraguan (jalur bukan berkas terlindungi, hitungan tidak ada), aturan tidak berlaku dan perilaku lama jalan. Tidak ada status, kode `blocked`, kunci memo, versi prompt, atau skema checkpoint baru. Router sudah memperlakukan `FAILED_ACCEPTANCE` sebagai `AGENT_FAILED` dan mengizinkan `redraft` bila bukan konflik tes lama atau `test_detection` (`router/job.py::_redraft_refusal`).

## 3. Yang TIDAK berubah

Semua cabang penghentian yang ada dan urutannya; `max_iterations`, `stagnation_rounds`, `admission`; `feedback_from`; verdict yang ditulis; bukti kriteria; kegagalan lain yang bukan jumlah tes (itu tetap diulang oleh agen).

## 4. Tes (model dipalsukan, gaya `tests/test_agent_context.py` / tes stagnasi yang ada)

1. Percobaan pertama menghasilkan verdict gagal hanya karena `tests_run` 15 < `min_tests` 18 pada berkas terlindungi: run berhenti setelah satu percobaan dengan alasan di atas (bukan `max_iterations`).
2. Sama, tapi jalur validasi adalah direktori atau berkas writable: tidak berhenti dini (percobaan berikutnya jalan).
3. `errors` > 0, `consistent` False, `tests_run` None atau bool: tidak berhenti dini.
4. Dua validasi, hanya satu yang mustahil: berhenti, alasan menyebut validasi itu.
5. `tests_run` ≥ `min_tests` (kegagalan lain): tidak berhenti dini.
6. Node id (`tests/test_db.py::test_x`) pada berkas terlindungi: berlaku.
7. `repo_protected` (bukan dari kontrak) mencakup berkasnya: berlaku.
8. Tes stagnasi, `max_iterations`, dan konflik yang ada tetap lulus tanpa perubahan.

## 5. Mutan (sekali)

Aturan dihapus; `<` jadi `<=` atau `>`; syarat jalur terlindungi dihapus; syarat `errors` atau `consistent` dihapus (setara satu per satu bila ada tumpang tindih; kombinasi mematikan); bool diterima; `tests_run` None dibaca 0; diletakkan SESUDAH `max_iterations`/`stagnant` (tidak lagi berhenti dini); diletakkan sebelum cabang `test_conflict`/`test_detection` sehingga menimpanya; hanya validasi pertama diperiksa; alasan tanpa nama validasi; status diubah dari `FAILED_ACCEPTANCE`.

## 6. Risiko dan nilai

Risiko rendah: hanya menghentikan lebih awal run yang pasti gagal. Nilai: satu run gagal karena angka salah di kontrak berhenti setelah satu percobaan (sekitar 6 menit dan $0,05) alih-alih 3 percobaan (sekitar 25 menit dan $0,26 per run).
