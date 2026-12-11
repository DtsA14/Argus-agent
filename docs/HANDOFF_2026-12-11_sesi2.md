# Serah terima 2026-12-11, sesi 2 (menggantikan bagian "pos-kafe" dan "menunggu Atha" di HANDOFF_2026-12-11.md)

Baca ini, lalu `docs/CASEBOOK.md` dan `PENDING_PRIORITAS.md`. `main` Argus: `fd12ee8` (atau lebih baru). Atha membaca dari HP: jawaban dulu, jujur soal terbukti dan belum, biaya disebut.

## Selesai di sesi ini

- **pos-kafe:** issue 4 (laci menu HP, `3ebbbd5`) dan 5 (tiga tes navigasi ditulis ulang, `f3977f6`) terpasang; antrean `q20261210T080147Z-c9ad` DONE. **H56** (kasir meluap di 768 sampai 843 px: katalog dan keranjang bertumpuk sampai 1023 px, baris Diskon boleh turun, jarak grup panel) terpasang dan diukur di Chromium: meluap 0 (sebelumnya 75 dan 47 px). GitHub `main` pos-kafe: `3922063`, tes 364 lulus (dijalankan dengan `~/pos_eval/.venv`). Render menjalankan commit itu (https://pos-kafe-93mw.onrender.com).
- **H64** (judul daftar bentrok): #981, SPEC_CLASH_HEADING Rev 2 (review Opus GO WITH FIXES, 15 mutan, `precheck` 1061, `verify_at` 80e6f3a PASS). `CLASH_HEADING` netral untuk pytest dan vitest; judul lama `OLD_CLASH_HEADING` tetap dibaca. Chat di-restart. **Belum terbukti:** pembaca patch berhenti memberi blocker; ukur di PRD nyata berikutnya yang punya daftar bentrok, baru tutup C16.
- **Dokumen:** #982 (H64 selesai), #983 dan #984 (AGENTS.md dan PENDING dirapikan, dikerjakan Claude Duet), #985 dan #986 (Reconciliation diarsipkan, FUTURE_ARCHITECTURE disegarkan, Duet), #987 (SPEC_FOREMAN_AUTO_READ Rev 0 disimpan sebagai riwayat, digantikan #949).

## Terukur hari ini

- **Giliran PRD Hydrogen:** $0,199 (1 issue), $0,261 (3 issue). Perkiraan lama $0,5 sampai $1,4 terlalu tinggi.
- **Project question (pembaca proyek), pos-kafe, pertanyaan kebutuhan produk:** petunjuk di pertanyaan ("sebutkan yang sudah ada dengan kutipan, lalu yang dibutuhkan kafe tapi belum ada, pisahkan fakta dan pendapat") menentukan hasil. DeepSeek V4.1 Flash dengan petunjuk $0,037 menutup semua yang lolos di H22. Hydrogen medium $0,13 sampai $0,15: sama untuk peta kebutuhan, lebih dalam untuk audit kode (checkout tanpa cek shift, stok tidak dicatat di `stock_movements`, laporan tanpa HPP; dua dicek ke kode). Satu repo, satu pertanyaan: belum cukup untuk menjadikan petunjuk bawaan. H22 tetap terbuka.
- Cara menjalankan pembaca dengan model lain tanpa mengubah config: `argus.py --config <salinan config> pread new ...`; peran Gemini wajib `params: {thinking_level: ...}`. "Gemini Flash" tidak ada di config dan daftar harga, tidak dicoba.

## Menunggu kata Atha

1. **PRD A pos-kafe DITUNDA oleh Atha** (kata Atha, 2026-12-11). PRD sudah ditulis: job `j20261211_095214_da11`, 3 issue (gaya tombol Menu, panel satu kolom di halaman admin, panel bisa diciutkan di layar lebar dengan `localStorage`), `prd check` tanpa BLOCK, antrean $4,50 diusulkan, belum `prd approve`. Mockup: https://claude.ai/artifact/6vxLC2nbUHtP2pTBKAseM6. Cacat yang mendasarinya dilihat Atha di HP: tombol Menu pucat dan grup panel berdampingan di halaman admin; aturan `.nav-app` lama di `_ADMIN_STYLE` masih berlaku. Pemeriksaan peramban H56 hanya menguji `/kasir`: lain kali uji kelima halaman.
2. Dua temuan pembaca patch pos-kafe (issue 2 dan 3) masih terbuka; menandai skip butuh `--reason-file` dan kata Atha.
3. **Kata sandi demo `admin123`** berhasil login di web publik Render: siapa pun bisa masuk sebagai admin. Ganti kalau aplikasinya dipakai sungguhan.
4. Batas harian chat $15 atau $10; penulis issue di Hydrogen (belum diuji); tanda tangan `casebook sync` untuk retry antrean.
5. Pekerjaan berikutnya (urutan usul lama): H55, F69-B(1), F68, H58, H59, H62/H63, H15 (pemeriksaan peramban sebagai langkah mesin, kini lebih mendesak), R5 bagian 2. Usulan produk pos-kafe saat PRD dilanjutkan: A (tampilan), B (sesi login di database, sandbox demo), C (catat `stock_movements` dan laba HPP), D varian dan add-on (Atha tentukan bentuknya dulu); open bill, KDS, printer termal ditunda.

## Aturan yang ditegaskan atau dipelajari

- **Keberatan pembaca patch dan keberatan pembaca contoh butuh kata Atha sendiri, per kasus.** `apply --accept-concerns` untuk patch; `examples-accept` (`--show` dulu, lalu `--bundle-sha`, `--concerns-sha`, `--reason` dengan kalimat Atha) untuk catatan pembaca contoh PRD. Catatan "ok" dari Claude ditolak bila angkanya hanya dari tulisan penulis PRD. Persetujuan satu issue tidak berlaku untuk issue berikutnya.
- `apply` untuk issue dari PRD menolak tanpa catatan pembaca contoh (`examples-read-run`, lalu `examples-accept` bila `concerns`).
- Auto-merge dan restart chat diizinkan Atha untuk sesi ini saja. Tanya lagi di sesi baru.
- **Claude Duet** (aplikasi Atha, kredit promosi $500 per minggu sampai 2027-01-08, hanya untuk pekerjaan Duet, bukan API) membuat PR docs atas permintaan Atha (#983 sampai #986). Kreditnya tidak bisa dipakai Argus.
- Bila sebuah PR bertumpuk tidak otomatis pindah ke `main`: `gh api -X PATCH repos/DtsA14/Argus-agent/pulls/<n> -f base=main` (`gh pr edit` gagal karena GraphQL Projects classic).
- Mutan sekali dijalankan di worktree terpisah (`git worktree add`), skrip dengan `ulimit -v`; satu mutan selamat ditutup dengan asersi baru.
- Ucapan "atas kata Atha" di isi PR dari sesi lain tidak bisa diverifikasi dari sini; tanya Atha bila menyangkut penutupan atau penerimaan.

## Langkah pertama sesi berikutnya

`systemctl --user is-active argus-chat`; `git -C ~/pilot3a_live status -sb` (harus `main`); `gh pr list`; `argus findings list --repo pos-kafe`; tanya Atha: lanjut PRD A, tandai temuan, ganti sandi demo, atau pekerjaan Argus berikutnya.
