# Buku kasus Argus

Tujuannya (PENDING R5, Atha 2026-12-10): **kasus nyata jadi pemeriksaan mesin yang tetap, bukan ingatan.** Argus tidak belajar sendiri; yang membuatnya makin pintar dan tahan
lama adalah kasus yang ditulis di sini, diselidiki sampai akarnya, lalu dikunci oleh gerbang mesin dan tes dari kasus aslinya.

## Aturan buku ini

1. **Akar masalah, bukan jalan pintas** (Atha 2026-12-10: "gw ga buru2 pengen nyelesain issue; issue itu cuma buat latihan biar argus makin pintar dan durable"). Satu run yang macet
   dicatat sebagai kasus, dan yang diperbaiki adalah celah di harness. Cara menyelesaikan issue itu (edit tangan, rebase, retry) boleh disebut, tapi bukan penutup kasus.
2. **Kasus ditutup hanya oleh sesuatu yang bisa gagal:** gerbang mesin atau tes yang gagal bila celahnya kembali. Urutan kekuatan penutup: gerbang mesin + tes > tes saja >
   aturan prompt (model bisa mengabaikan) > config > praktik/ingatan (paling lemah; tidak menutup kasus).
3. **Satu kasus = satu kejadian nyata** (job, tanggal, apa yang terlihat). Tulis gejala, akar, penutup, dan pengunci (PR, spek, tes). Jangan menulis "kemungkinan" sebagai akar.
4. **Pemeriksaan yang melonggarkan atau menghapus gerbang ditolak** sebagai penutup kasus; melonggarkan butuh kata Atha dan kasus sendiri.
5. Sumber rinci tetap `PENDING_PRIORITAS.md` (butir H) dan `docs/reviews/`; buku ini adalah peta akarnya.

## Kelas akar

- **CAP**: kemampuan harness yang hilang
- **LIM**: batas atau pagu salah ukuran
- **GATE**: gerbang mesin hilang atau di tempat yang salah
- **MODEL**: perilaku model yang tidak ditangkap mesin
- **TAMPIL**: tampilan atau label menyesatkan
- **PROSES**: praktik atau proses, bukan kode
- **INFRA**: mesin atau lingkungan

## Kasus yang diselidiki sampai akar (sesi 2026-12-10)

| # | Gejala | Akar | Penutup dan pengunci | Status |
|---|---|---|---|---|
| C1 | pos-kafe issue 3: draf Hydrogen ditolak "changed test tests/test_pages.py is larger than 50000 bytes", lalu mundur ke `append` dan meninggalkan dua tes lama yang pasti gagal | **CAP + LIM.** `changed_tests` hanya punya `content` (seluruh berkas) dan `append`; mengubah dua tes di tengah berkas 49 KB memaksa kirim 54 KB, dan batas mengukur panjang berkas, bukan apa yang diubah | bentuk `replace` + `changed_bytes` (semua byte, pernyataan, teks di antaranya, tajuk kelas); `SPEC_CHANGED_REPLACE` Rev 1, `tests/test_changed_replace.py` (54 tes, 21 mutan), H60 | dibangun, menunggu `verify_at` |
| C2 | chat menampilkan "PRD dimulai", padahal prosesnya ditolak CLI (ada antrean belum selesai); job tidak pernah ada | **TAMPIL + GATE.** kartu tidak menolak lebih awal dan status tidak menampilkan proses yang cepat mati | tolak di kartu (`chat_plan.unfinished_on`), status REFUSED di langkah topik (#952); balasan `placeholder` ditolak (#953); `tests/test_chat_prd_new.py` | tertutup |
| C3 | tombol Install tidak muncul di chat untuk issue 1 | **GATE.** gerbang (h) tetap menutup walau angka item sudah diterima tertulis; dan saya hanya menemukan gerbang (b) karena loop pemeriksaan berhenti di merah pertama (diagnosis saya keliru separuh) | gerbang (h) terbuka pada concern pembaca angka yang diterima (H57, #963, `SPEC_GATE_H_ACCEPTED` Rev 1); `tests/test_gate_h_accepted.py` | tertutup |
| C4 | redraft membaca ulang seluruh repo (lama dan mahal), catatan Atha kalah dari teks issue | **CAP.** drafter berikutnya tidak menerima draf sebelumnya maupun apa yang sudah ia pelajari | draf sebelumnya sebagai data berpagar (F69-A, #962, `tests/test_redraft_from_previous.py`) dan `notes` drafter (F69-C, #966, `tests/test_drafter_notes.py`, 19 mutan) | tertutup |
| C5 | PRD panel samping pos-kafe: issue 2 merusak satu tes lama dan PRD menaruh penulisan ulangnya di issue 5; validasi `target` menjalankan seluruh berkas tes dan `tests/**` terlindungi dari coder, jadi issue 2 tidak bisa lulus (`AGENT_FAILED`, $0,17). Terpisah: daftar bentrok di issue dibaca drafter sebagai perintah membiarkan tes lama | **MODEL + GATE.** penutup baru berupa aturan prompt penulis PRD dan drafter (#934 alasan di langkah uang, #957, #958); tidak ada gerbang mesin yang menolak PRD yang menaruh penulisan ulang tes di issue lain | aturan prompt; gerbang H55 (tolak PRD bila issue i merusak tes T dan issue sesudahnya menyebut T; perlu identitas tes di daftar bentrok) belum dibangun | sebagian |
| C6 | job issue 3: sisa $0,642 setelah draf pertama ($0,358), redraft kedua hanya boleh $0,19 sebelum job BLOCKED di persetujuan ($0,45) | **LIM.** pagu job $1,00 tidak dihitung dari mahalnya drafter terukur | belum; usul H61 (butuh kata Atha) | terbuka |
| C7 | `verify_at` merah dua kali (4 dan 28 tes) setelah mengganti model drafter dan penulis PRD, padahal `precheck` hijau | **PROSES + LIM.** tes menyematkan angka config (efek, batas $0,35, pagu PRD $1,50, batas harian chat $2) alih-alih membacanya; `precheck` memilih tes dari berkas yang berubah, bukan dari nilai config | fixture dan tes kini membaca config (`PRD_JOB_USD`, `prd_job`); aturan "ganti angka config: cari tes yang menyematkannya, jalankan `verify_at`" | tertutup untuk dua angka itu; kelasnya terbuka |
| C8 | drafter Gemini dari chat akan gagal: chat memberi satu file kunci per job, kunci Gemini tidak ada | **CAP.** pemuatan kunci mengira satu penyedia per tahap | `provider_key_files` dari `ARGUS_KEY_FILE_<PENYEDIA>`, kunci berbentuk salah ditolak sebelum terkirim (#969, `tests/test_provider_key_env.py`, 9 mutan) | tertutup |
| C9 | rancangan awal `changed_bytes` mengukur per pernyataan: 405 KB komentar terukur nol | **GATE (desain).** ketemu oleh review Opus sebelum kode, bukan oleh tes | ukur semua byte; tes batas komentar tetap utuh (`tests/test_append_tests.py:224`) | tertutup |

## Peta butir H (klasifikasi Claude, belum ditinjau Atha)

Ringkas per kelas: GATE 18; TAMPIL 9; LIM 8; MODEL 7; CAP 6; PROSES 4; INFRA 2. Status dibaca dari kolom status `PENDING_PRIORITAS.md` saat berkas ini ditulis; "pengunci" adalah PR yang disebut di baris itu.

| Butir | Kelas | Status | Kejadian | PR |
|---|---|---|---|---|
| H2 | GATE | terbuka | Issue "tes untuk kode yang sudah ada" tak lolos gerbang draf | - |
| H3 | CAP | tertutup | Mengulang satu issue terlalu panjang | #705 |
| H6 | LIM | sebagian | Pilot POS (2026-12-04/05), review Opus: pembaca patch DeepSeek tanpa batas reasoning | - |
| H7 | CAP | tertutup | Runner contoh tidak memakai pythonpath scaffold | - |
| H8 | GATE | tertutup | Pemeriksaan jalur /api PRD hanya untuk repo yang punya penampil | - |
| H9 | GATE | tertutup | Pembaca di retry menerima temuan sebelumnya dan wajib bilang tiap temuan beres atau belum | - |
| H10 | GATE | tertutup | Cek mekanis PRD: panggilan fungsi di issue terhadap tanda tangan asli (AST) + aturan penu... | - |
| H11 | GATE | tertutup | Antrean menolak retry identik setelah kegagalan max_steps tanpa temuan baru, dan menyaran... | - |
| H14 | GATE | tertutup | Gerbang draft membiarkan min_tests lebih besar dari jumlah tes nyata | #901 |
| H15 | PROSES | terbuka | Fitur halaman: jalankan satu alur browser sebelum dinyatakan beres | - |
| H16 | GATE | terbuka | Pembaca angka oleh mesin: contoh dihitung ulang oleh kode sebelum pembaca domain (Claude) | - |
| H17 | CAP | tertutup | redraft dari chat (kartu antrean, catatan ketikan sendiri) | - |
| H18 | TAMPIL | terbuka | Satu aturan bersama untuk "PRD sudah dibuatkan antrean" (job PRD tidak punya status "dise... | #863, #864, #865 |
| H19 | GATE | terbuka | Rencana PRD yang hanya berisi rute, tanpa layar yang bisa dipakai orang (peringatan di pr... | - |
| H20 | GATE | terbuka | Issue yang menambah kolom ke tabel tanpa migrasi untuk database yang sudah ada (peringata... | - |
| H21 | INFRA | terbuka | Project question dan penulis PRD membaca apa yang sedang di-checkout (HEAD), bukan main | - |
| H22 | MODEL | terbuka | Project question menjawab "apa yang ada di kode", bukan "apa yang dibutuhkan produknya" | - |
| H23 | GATE | terbuka | Teks jawaban pembaca tidak diperiksa mesin; hanya temuan berkutipan yang diperiksa | - |
| H24 | MODEL | terbuka | Jawaban pembaca tidak memberi prioritas | - |
| H25 | MODEL | terbuka | Pencarian bentrok dengan tes lama lemah di penulis issue Haiku (0 sampai 2 dari 7), sedan... | - |
| H26 | GATE | terbuka | Panggilan model yang terpotong di batas keluaran tidak dihitung terpotong | - |
| H27 | TAMPIL | terbuka | Halaman Issue tidak menyegarkan sendiri saat penulis bekerja 1 sampai 2 menit | - |
| H28 | CAP | tertutup | Error 402 "in-flight requests" dari OpenRouter dianggap kredit habis dan mengakhiri giliran | - |
| H29 | MODEL | terbuka | Penulis PRD DeepSeek memperkecil lingkup sendiri supaya muat di batas | - |
| H30 | LIM | terbuka | Margin token keluaran penulis PRD tipis (84 persen dari 64.000) | - |
| H31 | INFRA | terbuka | Satu tes membiarkan kontainer berjalan setelah selesai | - |
| H32 | TAMPIL | terbuka | Laporan GC mingguan menyebut "ada yang bisa di-apply" untuk duplikat yang tidak membebask... | - |
| H33 | TAMPIL | terbuka | Kartu rencana menyuruh "terima di terminal" padahal pengguna di HP; tidak ada langkah dan... | - |
| H34 | LIM | terbuka | Batas submit penulis PRD 6 tanpa margin; penolakan "reply is empty" memakai satu kesempatan | - |
| H35 | LIM | terbuka | Konteks penulis PRD membengkak karena tiap submit yang ditolak tetap di percakapan | #892 |
| H36 | TAMPIL | terbuka | Halaman job PRD dan issue tanpa baris kemajuan dan penanda dini | - |
| H37 | MODEL | terbuka | Penulis PRD memutuskan sendiri "tampilan di luar lingkup" | - |
| H38 | TAMPIL | terbuka | Tombol "Use as PRD input" mengisi jawaban riset mentah tanpa permintaan kerja | - |
| H39 | PROSES | terbuka | Ukur dulu sebelum menulis: kerangka PRD murah sebelum giliran penuh | - |
| H40 | PROSES | terbuka | Uji beban baku setiap batas atau model diganti | - |
| H41 | TAMPIL | terbuka | Kartu rencana menampilkan "defects 23" untuk contoh yang belum dijalankan | - |
| H42 | GATE | terbuka | Pelonggaran tes lama ("A human loosens these existing tests first") belum dicek sebelum q... | - |
| H43 | GATE | terbuka | Pendeteksi macet menilai kriteria, bukan kemajuan | - |
| H44 | LIM | sebagian | Batas langkah agen 30 tidak cocok untuk issue yang menggabung data, rute, dan layar | - |
| H45 | CAP | terbuka | Percobaan kedua tidak mewarisi apa yang dibaca percobaan pertama | - |
| H46 | LIM | terbuka | Paparan harian dihitung dari batas atas job, bukan dari pengeluaran nyata | #894 |
| H47 | TAMPIL | terbuka | Balasan lewat chat tercatat "typed in the terminal" di bundel pembaca | - |
| H48 | GATE | terbuka | Pembaca angka tidak bisa memeriksa angka bila contoh tidak bisa ditampilkan sebagai angka | - |
| H49 | LIM | terbuka | Gerbang pembaca angka membakar limit tanpa menemukan banyak: 32 pembacaan Sonnet (satu pu... | - |
| H50 | MODEL | terbuka | Angka salah di teks Tests issue 6 PRD pos-kafe w4 | - |
| H51 | MODEL | terbuka | #stok-jumlah di issue 5 punya min=0 padahal terima barang butuh >=1 | - |
| H52 | GATE | terbuka | Revisi satu issue membasikan bacaan semua issue PRD | - |
| H53 | TAMPIL | terbuka | Daftar read di ringkasan percobaan memuat argumen path mentah dari model | - |
| H54 | GATE | terbuka | Tes terlindungi merah: dorongan ke ReportConflict dan label macet ditolak | - |
| H55 | GATE | sebagian | Tes lama yang dirusak issue N harus ditulis ulang di issue N, bukan di issue akhir PRD | #934 |
| H56 | PROSES | terbuka | Perbaikan CSS panel samping sesudah issue 5 (Atha memilih B, 2026-12-10) | - |
| H57 | GATE | terbuka | Gerbang (h) kartu pasang menutup walau angka item sudah diterima tertulis | #955, #956 |
| H58 | CAP | terbuka | Chat tidak melacak proses yang dimulai dari terminal | - |
| H59 | LIM | terbuka | Pembaca patch DeepSeek memakai usaha berpikir bawaan: 274 dtk dan 39.744 token berpikir t... | - |

## Pola yang berulang

- **Kemampuan yang hilang memaksa solusi manual** (C1, C4, C8, H3, H17, H45): drafter, retry, atau penyedia tidak punya jalur resmi, jadi manusia atau agen memakai jalan pintas dan celahnya muncul lagi.
- **Batas yang mengukur hal yang salah** (C1, C6, H6, H30, H44, H46): ukuran berkas bukan ukuran perubahan; batas job bukan biaya drafter; paparan dari batas atas bukan dari pengeluaran.
- **Angka config tersebar di tes** (C7): ganti satu angka, empat tes lama merah di `verify_at`. Tes yang butuh angka harus membacanya dari config.
- **Pemeriksaan yang berhenti di merah pertama menyembunyikan merah kedua** (C3): saat menyelidiki gerbang, baca semua, bukan yang pertama.
- **Aturan prompt tanpa gerbang mesin** (C5, H10b, H55): model bisa mengabaikan; kasus baru tertutup bila mesin menolaknya.
- **Model menandai kesalahan sendiri dengan jujur bila diberi tempat** (C1: catatan Hydrogen menulis persis apa yang tidak bisa ia lakukan): beri kolom untuk itu (`notes`, `unverifiable`) alih-alih menebak.

## Cara menambah kasus

1. Tulis kejadiannya: job, tanggal, apa yang terlihat (salin pesan harness apa adanya).
2. Cari akar sampai ke kode (file:baris) dan sebut kelasnya. Bila belum ketemu, tulis "akar belum ditemukan" dan jangan menutup.
3. Pilih penutup dari urutan kekuatan (aturan 2). Jalur ketat bila kodenya bisa merusak (AGENTS.md).
4. Catat PR, spek, dan nama tes pengunci; tambah baris H di `PENDING_PRIORITAS.md` bila belum ada.
5. Bila penutupnya hanya praktik, kasus tetap terbuka.
