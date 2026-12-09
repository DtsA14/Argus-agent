# Serah-terima 2026-12-09, sesi 2 (setelah /clear)

Untuk sesi baru. Baca ini dulu, lalu `docs/HANDOFF_2026-12-09_pos_kafe.md` (antrean pos-kafe) dan memori. Jangan baca ulang riwayat.

## Posisi dalam lima baris

- **pos-kafe:** issue 1-8 selesai, ditambah lima perbaikan lewat jalur Argus; `main` GitHub (`DtsA14/pos-kafe`) di `af3712a`. Di `~/pos-kafe` ada satu commit lokal lagi, `968cb1a` (tes persistensi), **belum di-push**.
- **Argus `main`:** pagar tulis-utuh 40 persen (#924), `drafter.always_tools` (#925), peringatan bentuk-persis (advisori), coder effort `low`, batas input coder 250.000, plus spek dan catatan pilot.
- **Sedang menunggu kata Atha:** **PR #934 (H42)**, branch `fix/loosen-reason-gate`, commit `1e2b16e`. `verify_at` PASS (10.244 lulus, 1 dilewati karena `py_mini_racer` tidak ada), mutan selesai. Merge hanya atas kata Atha. Setelah merge: **restart `argus-chat`** (page, router, pin `app.js`), periksa dulu tidak ada drafter yang jalan (pola `[x]`, `KillMode=process`).
- **Diukur dan dicatat hari ini:** effort low (coder aman, drafter tidak membantu), pembaca angka (Hy4 + DeepSeek default), drafter Hy4, tes simpanan oleh model (GLM): lihat `pilots/glm_effort_v0`, `pilots/hy4_drafter_v0`, `pilots/heldout_v0`.
- **Render** (service `pos-kafe`, nge-track `main`; URL dan akses ada di dashboard Atha, tidak ditulis di sini): belum dicek setelah deploy terbaru; akses demo bawaan aplikasi bersifat publik dan database direset tiap restart (lihat README pos-kafe untuk akun seed).

## Yang jadi hari ini (semua di `main` Argus kecuali dicatat)

| Apa | Bukti |
|---|---|
| Coder reasoning effort `low` (config `roles.coder.params`), drafter tetap default | 8 job di `~/argus-experiments/effort_v0`: coder low 178 dtk dan $0.016 lawan 507 dtk dan $0.046, 0 dari 4 gagal patokan lawan 2 dari 4 |
| Batas input coder 250.000 (sama dengan drafter) | issue 8 mati `context_limit` di estimasi 141 ribu (input asli 78 ribu) |
| Pagar draf: berkas tulis-utuh maksimal 40 persen output satu panggilan (`REWRITE_PERCENT`, #924) | `pages.py` 30.076 token lolos batas 32.000; 13 mutan, verify PASS |
| `drafter.always_tools: [edit_file, search_files]` ke tiap draf profil USD (#925) | redraft d2 issue 8 menjatuhkan `edit_file`; 14 mutan, verify PASS; profil `default` dikecualikan (sekitar 500 token per panggilan) |
| Aturan drafter "jangan assert bentuk persis" + bagian "Exact shapes in the new tests" di kartu draf (advisori) | `codetask/exact_shapes.py`; Opus H42b: miss issue 8 itu soal waktu/dasar, akarnya drafter menulis jebakan |
| Spek siap bangun: `SPEC_EXAMPLES_READ_RUN.md` Rev 2 (pembaca angka = pasangan Hy4 + DeepSeek default, tanpa `low`, tanpa mengubah TEMPLATE) | review Opus Rev 0 (1 blocker: perubahan template menstale antrean live) sudah diambil; Q4 diputuskan Atha |
| H42 (#934, belum merge): daftar clash di issue = syarat alasan Atha sendiri di langkah uang, bukan penolakan | spek `SPEC_LOOSEN_GATE.md` Rev 2; dua review Opus |

## Keputusan yang masih menunggu Atha

1. **Merge #934** (H42) lalu restart chat.
2. **Push `968cb1a`** (tes persistensi pos-kafe) dan sekalian cek Render setelah deploy; ulang `~/pos_eval/e2e_live.py` dan `e2e_live_ui.py` (tambah pemeriksaan "tersimpan setelah muat ulang" untuk promo).
3. **Aturan prompt drafter tingkat 2** (tes rute yang menulis harus memakai file database dan baca ulang lewat koneksi baru): diusulkan, belum dikerjakan.
4. **Bangun `examples-read-run`** (spek Rev 2 siap; jalur ketat: review diff Opus, mutan sekali, precheck, `verify_at`).
5. **F32 lampiran file/gambar:** tingkat A (teks/log saja), B (gambar dibaca model terpisah jadi ringkasan teks), C (gambar penuh di foreman). Saran: A lalu B; belum ada jawaban.
6. **`argus fix <job>`** dari temuan pembaca patch: saran, jangan; cukup buka `retry` dengan temuan pembaca untuk job di luar antrean dan taruh di kartu apply; belum ada jawaban.
7. **`issue_writer.turn.max_steps` 20:** sekali `WRITE_FAILED` (kehabisan langkah); naikkan hanya kalau terulang (config, butuh kata Atha).
8. **Izin auto-merge sesi ini belum diperbarui:** tanya Atha tiap sesi baru; merge dokumen/pilot boleh langsung (aturan memori).

## Langkah pertama sesi baru

1. Baca memori dan dokumen ini; cek `git -C ~/pilot3a_live log --oneline -3`, `gh pr view 934`, `git -C ~/pos-kafe status`.
2. Tanya Atha: merge #934? Push pos-kafe? Lanjut ke mana (butir 3 atau 4)?
3. Sebelum apa pun yang berat: `bash scripts/precheck.sh` dan pastikan tidak ada job jalan (`ps` dengan pola `[x]`). Jangan menyebut sesuatu "sedang jalan" sebelum benar-benar meluncurkannya (satu slip hari ini: `verify_at` H42 diumumkan sebelum dijalankan).

## Pelajaran dan kebiasaan yang berlaku

- **Jalur Argus untuk perbaikan kecil di repo luar:** `argus issue new --repo pos-kafe --message-file F` (permintaan bahasa biasa) -> baca issue (`jobs/<j>/issue.txt`) -> `issue reply` bila ambigu -> `issue start <job> --sha <12 hex>` -> cek draf (`DRAFT_REVIEW.md`: alat `edit_file`/`search_files`, scope, tes lama tidak berubah) -> `approve --sha` -> `patch-read-run` -> suite penuh di salinan sandbox -> `apply --read-sha`. Biaya sekitar $0.10-0.25 per perbaikan kecil.
- **Tes tersembunyi buatan Claude** (di luar jangkauan Argus): `~/argus-experiments/pos_fix4/hidden_test_fix4.py`, `hidden_test_promo_persist.py`, `hidden_e2e.py` (server lokal + browser, venv `~/pos_eval/.venv-pw` dan `.venv-run`). Nama berkas harus eksplisit di perintah pytest (tidak cocok pola `test_*.py`).
- **Eksperimen tanpa menyentuh config live:** `argus --config <salinan> --jobs-dir <dir> --queues-dir <dir> code ...`; salinan config menambah `prices` dan `gateway_models` untuk model baru.
- **Review Opus (read-only):** sub-agen model `opus`, prompt "write the mutant list, do not run it", batas waktu; hasilnya data, bukan izin. Mutan sekali setelah review; mutan yang selamat kadang menunjukkan celah nyata (hari ini: parser fail-open).
- **Hook dan pemeriksa:** `cd` ke direktori run (`jobs/.../runs/...`) ditolak; pakai path absolut. `pkill -f` ditolak; cari PID lalu `kill`. Perintah berbelit dengan substitusi bersarang bisa ditolak pemeriksa keamanan. Kredensial dan URL layanan jangan ditulis ke dokumen yang di-push (pemeriksa menolak itu hari ini).
- **Effort:** Hy4 mengabaikan `reasoning.effort`; DeepSeek mematuhinya (reasoning -25 persen, tapi satu balasan kosong); GLM `low` kehilangan 2 dari 12 cacat. Jangan pakai `low` untuk pembaca angka.
- **Tes simpanan dari model lain** (GLM, dari teks issue): 0 dari 4 cacat nyata tertangkap, 2 dari 3 draf punya angka harapan salah. Yang menemukan bug promo adalah tes dengan server nyata. Tes persistensi di repo (`tests/test_persistence.py`) adalah kandidat yang dipilih.
- **Isu pos-kafe yang sudah diperbaiki lewat Argus:** float kas, nama promo kembar, CSV berkutip, pratinjau promo di keranjang, promo tidak tersimpan. Nit tersisa: nama promo kini tidak peka huruf besar-kecil (tambahan di luar issue).
