# Buku kasus Argus

Tujuannya (PENDING R5, Atha 2026-12-10): **kasus nyata jadi pemeriksaan mesin yang tetap, bukan ingatan.** Argus tidak belajar sendiri; yang membuatnya makin pintar dan tahan
lama adalah kasus yang ditulis di sini, diselidiki sampai akarnya, lalu dikunci oleh gerbang mesin dan tes dari kasus aslinya.

## Aturan buku ini

1. **Akar masalah, bukan jalan pintas** (Atha 2026-12-10: "gw ga buru2 pengen nyelesain issue; issue itu cuma buat latihan biar argus makin pintar dan durable"). Satu run yang macet
   dicatat sebagai kasus, dan yang diperbaiki adalah celah di harness. Cara menyelesaikan issue itu (edit tangan, rebase, retry) boleh disebut, tapi bukan penutup kasus.
2. **Kasus ditutup hanya oleh sesuatu yang bisa gagal.** Urutan kekuatan penutup, dari yang paling kuat: (a) gerbang mesin + tes perilaku; (b) tes perilaku saja;
   (c) aturan prompt, termasuk tes yang hanya memastikan teks aturannya ada (itu mencegah aturan terhapus, bukan membuktikan model patuh); (d) config; (e) praktik atau ingatan
   (paling lemah, tidak menutup kasus). **Aturan prompt baru menutup kasus bila sudah terukur di satu run nyata** (model benar-benar patuh); sebelum itu statusnya "sebagian".
3. **Satu kasus = satu kejadian nyata** (job, tanggal, apa yang terlihat). Tulis gejala, akar, penutup, dan pengunci (PR, spek, tes). Jangan menulis "kemungkinan" sebagai akar. Pengecualian satu-satunya: bagian "Dicegah sebelum terjadi" di bawah, untuk celah yang ditemukan spek atau review sebelum ada kegagalan; baris di sana wajib berlabel begitu dan tetap butuh tes pengunci.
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
| C1 | pos-kafe issue 3: draf Hydrogen ditolak "changed test tests/test_pages.py is larger than 50000 bytes", lalu mundur ke `append` dan meninggalkan dua tes lama yang pasti gagal | **CAP + LIM.** `changed_tests` hanya punya `content` (seluruh berkas) dan `append`; mengubah dua tes di tengah berkas 49.309 byte memaksa kirim ~53,8 KB, dan batas mengukur seluruh `content`, bukan apa yang diubah (`acceptance/changed.py:641-643`, `MAX_BLOCK_BYTES` :32) | bentuk `replace` + `changed_bytes` (semua byte: pernyataan, teks di antaranya, tajuk kelas); `SPEC_CHANGED_REPLACE` Rev 1, `tests/test_changed_replace.py`, H60. Merge #972 (99c7efc). Catatan 1 | tertutup (#972, `verify_at` PASS 5489c3f) |
| C2 | chat menampilkan "PRD dimulai", padahal prosesnya ditolak CLI (ada antrean belum selesai); job tidak pernah ada | **TAMPIL + GATE.** kartu tidak menolak lebih awal (CLI baru menolak di `queue.validate_new`) dan status topik tidak menampilkan proses yang mati sebelum ada folder job | kartu menolak lewat `chat_plan.unfinished_on` (`router/chat_actions.py:1033`); status `REFUSED` di langkah topik (`router/manager_route.py:77`); #952, `tests/test_chat_prd_new.py`, `tests/test_chat_manager_next.py` | tertutup |
| C3 | tombol Install tidak muncul di chat untuk issue 1 dan 2 pos-kafe; keduanya dipasang lewat terminal | **GATE.** `_check_h` menutup kartu "kartu cacat" (`router/approve_code.py:249`) walau keberatan pembaca angka sudah diterima tertulis. Diagnosis awal hanya menemukan gerbang (b), karena `build_apply` berhenti di gerbang merah pertama (`router/chat_apply.py:522-526`) | (h) "tidak berlaku" bila rantai pembaca = `accepted` (`approve_code.py:247`); H57, #963, `SPEC_GATE_H_ACCEPTED` Rev 1, `tests/test_gate_h_accepted.py` (12 mutan dari review Opus). Gerbang (b) dilewati dengan id gagal + alasan: #956 | tertutup |
| C4 | redraft membaca ulang seluruh repo (lama dan mahal), catatan Atha kalah dari teks issue | **CAP.** drafter berikutnya tidak menerima draf sebelumnya maupun apa yang sudah ia pelajari | draf sebelumnya sebagai data berpagar (F69-A, #962, `SPEC_REDRAFT_FROM_PREVIOUS` Rev 1, `tests/test_redraft_from_previous.py`) dan `notes` drafter (F69-C, #966, `SPEC_DRAFTER_NOTES` Rev 1, `tests/test_drafter_notes.py`, 19 mutan) | tertutup |
| C5 | PRD panel samping pos-kafe: issue 2 merusak satu tes lama dan PRD menaruh penulisan ulangnya di issue 5; validasi `target` menjalankan seluruh berkas tes dan `tests/**` terlindungi dari coder, jadi issue 2 tidak bisa lulus (`AGENT_FAILED`, $0,17). Terpisah: kalimat `LOOSEN` di issue dibaca drafter sebagai perintah membiarkan tes lama | **MODEL + GATE.** dua akar (H55): penulis PRD menaruh penulisan ulang di issue lain; drafter membaca `LOOSEN` sebagai "manusia dulu". Tidak ada gerbang mesin yang menolak PRD seperti itu | aturan prompt penulis PRD (e0ab6eb) dan drafter (9a3420b), keduanya #958; tesnya (`tests/test_prd_writer.py`, `tests/test_drafter.py`) hanya memastikan aturannya ada di prompt. Gerbang H55 belum dibangun. Catatan 2 | sebagian |
| C6 | job issue 3 pos-kafe: sisa $0,642 setelah draf pertama Hydrogen ($0,358); redraft kedua hanya boleh $0,19 sebelum job BLOCKED di persetujuan (butuh $0,45) | **LIM.** `job_max_usd: 1.00` (`config.yaml:387`) dihitung dari ledger W2b: drafter terburuk $0,29 + satu percobaan agen $0,45 (`config.yaml:179-180`); `drafter.attempt_usd` naik ke 0,55 (#969) tanpa pagu job ditinjau | belum; usul H61 (butuh kata Atha). Baris H60 dan H61 baru ada di cabang `feat/changed-replace` | terbuka |
| C7 | `verify_at` merah dua kali setelah ganti model, padahal `precheck` hijau: 4 tes (drafter Gemini, 6942ae9) dan 28 tes (penulis PRD Hydrogen, 519745c) | **PROSES + LIM.** tes menyematkan angka config (effort, timeout/kunci, kelas gateway, `attempt_usd` 0,35; pagu job PRD 1,50, pagu harian chat 2,0) alih-alih membacanya; `precheck` memilih tes dari berkas yang berubah (`scripts/precheck.sh:19-20`), bukan dari nilai config | 4 tes drafter diperbaiki (1079495, #969); fixture PRD dan pagu harian membaca config (`PRD_JOB_USD`, `prd_job`): d4b247f di cabang `feat/prd-writer-hydrogen`, `verify_at` 17:40Z PASS, belum merge. Aturan "cari tes yang menyematkan angka" hanya ingatan | sebagian; kelasnya terbuka |
| C16 | issue 3 pos-kafe (job `j20261210_172246_2c3c`): pembaca patch DeepSeek memberi `concerns`/blocker: tes baru di berkas lain, dan dua tes lama ditulis ulang padahal "manusia yang melonggarkan"; Hy4 menjawab `ok` | **TAMPIL + MODEL.** dua instruksi Argus saling bertentangan: judul daftar bentrok yang ditulis harness (`codetask/issue_writer.py:51`, "A human loosens these existing tests first") lawan aturan drafter (`codetask/drafter.py:336`, #958: tes seperti itu ditulis ulang di draf ini) | belum; H64 (jalur ketat: teks dibaca parser dan dipin sha; butuh kata Atha). Penutup yang kuat: judul yang benar untuk jalur sekarang dan tes yang memastikan judul dan aturan drafter tidak bertentangan | terbuka |
| C17 | issue 3 pos-kafe, dilihat di peramban: halaman kasir meluap 75 px di lebar 768 sampai sekitar 843 px (baris Diskon terpotong); tes, agen, dan kedua pembaca tidak melihatnya | **MODEL + GATE.** penulis PRD menetapkan titik putus tata letak (aturan 3 issue: dua kolom di 768 px ke atas, satu kolom di bawah 767) tanpa pernah melihat layar, dan Argus tidak punya pemeriksaan peramban di alurnya | skrip pengukuran dapat diulang (`pilots/pos_kafe_browser_check_v0`); H56 (perbaikan CSS), H15 (pemeriksaan peramban sebagai langkah mesin, belum dibangun). Belum ditutup: hanya praktik manual | terbuka |
| C18 | PRD tentang Argus (job `j20261211_173646_9864`, 2026-12-11): `w1` `WRITE_FAILED` $0,531. Tiga pengiriman penuh (tiap kali sekitar 6.500 sampai 6.900 token keluaran) ditolak "reply has N characters, more than 1200" (1984, 1398, 1252 karakter), 33 pembacaan, `max_steps` 36. Lanjutan `prd reply` (`w2`) berhasil $0,3135, 25 langkah, 2 pengiriman, dengan balasan pendek | **CAP + MODEL.** `SubmitPRD` hanya menerima seluruh folder (`codetask/prd_writer.py:68`, `TOP_KEYS`); tidak ada alat revisi seperti `ReviseDraft` milik drafter, jadi penolakan kecil (panjang `reply`) memaksa kirim ulang semuanya. Pesan penolakan tidak menyebut berapa karakter yang harus dipangkas, dan model tidak menghitung karakter. Folder yang ditolak tidak disimpan; yang terbawa ke giliran berikutnya hanya `notes`. Repo besar (3773 berkas) membuat 30 dari 36 langkah habis untuk membaca | Belum ada. Usul H65 `ReviseSubmit`: ubah hanya bidang yang ditolak dari pengiriman terakhir (pola `ReviseDraft`, #962 dan #972); jalur ketat. Praktik yang menyelesaikan run ini (balasan pendek lewat `prd reply`) bukan penutup | terbuka |

Catatan:

1. C1: jumlah tes (54) dan mutan (21 di putaran pertama; skrip putaran kedua 32) dari skrip sesi, tidak tersimpan di repo. Belum dihitung ulang di sini.
2. C5: #934 (gerbang H42, lihat C13) sudah meminta alasan manusia sebelum `queue go`; alasan itu mengakui bentrok, tidak menulis ulang tesnya. Penutupnya hanya aturan prompt: tes #958 memastikan teksnya ada, bukan bahwa model patuh; belum terukur di run nyata (aturan 2). #957 bukan bagian C5 (issue 1, contoh `same`).

## Dicegah sebelum terjadi (bukan kegagalan run)

Celah yang ditemukan spek atau review sebelum ada kegagalan nyata. Bukti yang dituntut lebih ringan (spek atau review yang menyebutnya, dan tes pengunci), tapi tidak ada job yang gagal di belakangnya: jangan mencampurnya dengan tabel kasus di atas.

| # | Gejala yang dicegah | Akar | Penutup dan pengunci | Status |
|---|---|---|---|---|
| C8 | drafter Gemini dari chat akan gagal: chat memberi satu `--key-file` per tahap, kunci itu milik penyedia lain; `live()` menolaknya, tahap dua penyedia juga ditolak | **CAP.** pemuatan kunci mengira satu berkas untuk satu penyedia per tahap | `provider_key_files` (`router/job.py:376`, dipanggil :446) membaca `ARGUS_KEY_FILE_<PENYEDIA>`; pemeriksaan berkas dan bentuk kunci yang sudah ada tetap berlaku (#969, `SPEC_PROVIDER_KEY_ENV`, `tests/test_provider_key_env.py`, 9 mutan). | tertutup |
| C9 | rancangan awal `changed_bytes` (Rev 0) mengukur per pernyataan: komentar dan teks di antara pernyataan tidak terhitung | **GATE (desain).** ketemu oleh review Opus sebelum kode, bukan oleh tes | ukur semua byte (R1 di `SPEC_CHANGED_REPLACE` Rev 1); tes batas komentar tetap utuh (`tests/test_append_tests.py:224`). Merge #972. | tertutup (#972) |

## Kasus dari butir H yang ditelusuri ke kode (2026-12-10)

| # | Gejala | Akar | Penutup dan pengunci | Status |
|---|---|---|---|---|
| C10 | penulis PRD DeepSeek (2026-12-10) membalas "placeholder" tanpa item setelah satu penolakan bentrok; giliran itu diterima sebagai selesai | **GATE.** `items_gate` menerima balasan tanpa item, apa pun isinya (`codetask/prd_writer.py:206-211` sebelum ba58fd7) | balasan tanpa item di bawah `REPLY_MIN = 20` karakter ditolak (`prd_writer.py:26`, :209); #953, `tests/test_prd_writer.py`. Dulu digabung di C2 | tertutup |
| C11 | H14, pos-kafe issue 3 (dicatat 2026-12-06, #860): draf menulis `min_tests: 19` untuk berkas 13 tes; agen 3 percobaan ($0,106) gagal `validation:target` tanpa bisa lulus | **GATE.** gerbang draf tidak membandingkan `min_tests` dengan jumlah tes yang dijalankan validasi di dasar; tes terlindungi, jadi angka itu mustahil | gerbang `acceptance/draft.py:450-455` (#901, `SPEC_DRAFT_MIN_TESTS_GATE`, 6 tes baru di `tests/test_draft.py`); 13 mutan, 10 terbunuh, tiga penjaga hanya terbunuh bersama (`verification/draft_min_tests_gate_mutants.log`) | tertutup |
| C12 | H28, 2026-12-06, tiga PRD POS paralel: OpenRouter 402 "in-flight requests" (saldo masih $0,18) ditulis "credit limit ... used up", job WRITE_FAILED | **CAP + TAMPIL.** harness memperlakukan setiap 402 sebagai final dan memberinya teks kredit habis | `is_inflight_402` (`harness/llm.py:244-250`), ditunggu `llm.inflight_attempts` (:288) hanya untuk model gateway berbayar (:503); #884, `SPEC_INFLIGHT_402`, `tests/test_inflight_402.py` | tertutup |
| C13 | H42, 2026-12-07, antrean pos-kafe: issue 1, 2, 3, 8 menambah kolom, `tests/test_db.py::EXPECTED_TABLES` pasti gagal; issue bilang "A human loosens these existing tests first", tidak ada yang melonggarkan sebelum `queue go`; perbaikan sesudahnya sekitar 40 menit | **GATE.** `queue go` tidak membaca daftar bentrok di issue | `go` ditolak tanpa alasan manusia sendiri (`router/queue.py:316`); #934, `SPEC_LOOSEN_GATE` Rev 2, `tests/test_loosen_gate.py`. Gerbang ini meminta alasan, tidak menulis ulang tes (C5) | tertutup sebagai gerbang alasan |
| C14 | H7, pilot POS 2026-12-04/05: semua contoh fase 1 `ModuleNotFoundError: pos_kafe`; RunExample penulis PRD ikut gagal, `apply` butuh `--allow-failed-examples` | **CAP.** runner contoh tidak memakai `pythonpath` pytest repo (layout `src`), berbeda dari env repo | runner membaca `[tool.pytest.ini_options] pythonpath` (`codetask/examples.py:220-223`); #856, `SPEC_EXAMPLE_PYTHONPATH`, `tests/test_examples_pythonpath.py`. Sisa: `tautology_problem` masih menebak `src` (`examples.py:174`) | tertutup, sisa kecil |
| C15 | H26, 2026-12-06, `pilots/prd_writer_models_v0`: 2 dari 6 draf pertama memakai 32.000 token keluaran, `stop_reason tool_calls`, lalu `invalid_tool_call`; model hanya mendengar "Rejected: invalid" | **GATE.** `is_truncated` (`harness/llm.py:221-226`) hanya membaca `stop_reason`, `finish_reason` dan `truncated`; `output_tokens >= max_tokens` tidak dihitung terpotong | belum. Tidak ada tes pengunci: tes `is_truncated` yang ada (`tests/test_orchestrator_llm.py:100`) hanya memeriksa penanda itu | terbuka |

## Peta butir H (klasifikasi Claude, belum ditinjau Atha)

Ringkas per kelas: GATE 20; TAMPIL 8; CAP 7; MODEL 7; LIM 6; PROSES 4; INFRA 2. Status dibaca dari kolom status `PENDING_PRIORITAS.md` (diperiksa ulang 2026-12-10); kolom PR adalah PR yang disebut di baris itu, bukan selalu pengunci. Kelas H35, H49, H53 diubah saat tinjauan 2026-12-10 (catatan di bawah tabel).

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
| H35 | CAP | terbuka | Konteks penulis PRD membengkak karena tiap submit yang ditolak tetap di percakapan | #892 |
| H36 | TAMPIL | terbuka | Halaman job PRD dan issue tanpa baris kemajuan dan penanda dini | - |
| H37 | MODEL | terbuka | Penulis PRD memutuskan sendiri "tampilan di luar lingkup" | - |
| H38 | TAMPIL | sebagian | Tombol "Use as PRD input" mengisi jawaban riset mentah tanpa permintaan kerja. F80 (2026-12-12): tombolnya pindah ke chat foreman (`Jadikan bahan PRD`) dan isiannya diakhiri baris permintaan PRD untuk ditulis Atha; ditutup setelah satu PRD nyata dari isian ini | tes node `chat_ui_smoke_prd_fill.js` (F80) |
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
| H49 | GATE | terbuka | Gerbang pembaca angka membakar limit tanpa menemukan banyak: 32 pembacaan Sonnet (satu pu... | - |
| H50 | MODEL | terbuka | Angka salah di teks Tests issue 6 PRD pos-kafe w4 | - |
| H51 | MODEL | terbuka | #stok-jumlah di issue 5 punya min=0 padahal terima barang butuh >=1 | - |
| H52 | GATE | terbuka | Revisi satu issue membasikan bacaan semua issue PRD | - |
| H53 | GATE | terbuka | Daftar read di ringkasan percobaan memuat argumen path mentah dari model | - |
| H54 | GATE | terbuka | Tes terlindungi merah: dorongan ke ReportConflict dan label macet ditolak | - |
| H55 | GATE | sebagian | Tes lama yang dirusak issue N harus ditulis ulang di issue N, bukan di issue akhir PRD | #934 |
| H56 | PROSES | terbuka | Perbaikan CSS panel samping sesudah issue 5 (Atha memilih B, 2026-12-10) | - |
| H57 | GATE | tertutup | Gerbang (h) kartu pasang menutup walau angka item sudah diterima tertulis | #955, #956, #963 |
| H58 | CAP | terbuka | Chat tidak melacak proses yang dimulai dari terminal | - |
| H59 | LIM | terbuka | Pembaca patch DeepSeek memakai usaha berpikir bawaan: 274 dtk dan 39.744 token berpikir t... | - |

Catatan tabel H:

- **Kelas diubah:** H35 LIM -> CAP (barisnya sendiri bilang menaikkan batas, #892, bukan akarnya; akarnya submit yang ditolak tetap di konteks). H49 LIM -> GATE (limit Atha habis adalah gejala; akarnya aturan 3 yang membuat 16/16 `concerns` dan penampil yang menolak `import datetime`). H53 TAMPIL -> GATE (jalur mentah masuk ke prompt percobaan berikutnya, bukan hanya tampilan).
- **Status diperbarui:** H57 kini `[x]` di berkasnya (#963). H42 masih `[ ]` di berkasnya, padahal gerbang alasan sudah di main (#934, C13): baris itu tampak basi.
- **Tidak ada di tabel:** H1, H4, H5, H12, H13 (pilot, environment, config, sisa aplikasi, praktik) dan H42b (nomornya berakhiran huruf). H42b kejadian nyata (2026-12-09, clash check sekali di dasar PRD, tidak diulang di `queue step`); kelas usul GATE + MODEL.
- **Satu butir, dua akar:** H10 (GATE: cek AST; MODEL: aturan prompt H10b), H16 (MODEL: salah hitung yang konsisten; GATE: belum ada hitung ulang mesin), H28 (CAP: tidak menunggu; TAMPIL: teks "kredit habis"), H33 (TAMPIL: teks kartu; CAP: tidak ada tombol), H49 (aturan 3; penampil angka), H55 (penulis PRD; drafter membaca `LOOSEN`), H57 (gerbang (h); diagnosis berhenti di merah pertama).

## Pola yang berulang

- **Kemampuan yang hilang memaksa solusi manual** (C1, C4, C8, C14, H3, H17, H35, H45): drafter, retry, atau penyedia tidak punya jalur resmi, jadi manusia atau agen memakai jalan pintas dan celahnya muncul lagi.
- **Batas yang mengukur hal yang salah** (C1, C6, H6, H30, H44, H46): ukuran berkas bukan ukuran perubahan; batas job bukan biaya drafter; paparan dari batas atas bukan dari pengeluaran.
- **Angka config tersebar di tes** (C7, dua kali dalam satu hari): ganti model, 4 lalu 28 tes lama merah di `verify_at`. Tes yang butuh angka harus membacanya dari config.
- **Pemeriksaan yang berhenti di merah pertama menyembunyikan merah kedua** (C3): saat menyelidiki gerbang, baca semua, bukan yang pertama.
- **Aturan prompt tanpa gerbang mesin** (C5, H10b, H55): model bisa mengabaikan; kasus baru tertutup bila mesin menolaknya.
- **Gerbang yang meminta alasan, bukan perubahan** (C13, lalu C5): `queue go` kini menuntut alasan untuk tes yang harus dilonggarkan, tapi tes lamanya tetap merah. Penutup yang kuat memeriksa hasilnya (tes ditulis ulang di issue yang merusaknya), bukan pengakuan manusia.
- **Satu penanda penyedia dibaca sebagai kesimpulan** (C12, C15): 402 dianggap kredit habis; `stop_reason` yang bukan `max_tokens` dianggap tidak terpotong. Sebelum menyimpulkan, baca penanda kedua (teks pesan, `output_tokens` terhadap batas).
- **Model menandai kesalahan sendiri dengan jujur bila diberi tempat** (C1: catatan Hydrogen menulis persis apa yang tidak bisa ia lakukan): beri kolom untuk itu (`notes`, `unverifiable`) alih-alih menebak.

## Cara menambah kasus

0. Cari kandidat: `argus casebook sync` lalu `argus casebook list --by-signature` (satu baris per jenis kegagalan, dengan hitungannya: yang berulang paling berharga). Kandidat ada di `casebook/candidates.json` di samping direktori job; ia bukan kasus. Setelah akarnya ditemukan dan kasusnya ditulis di sini, `argus casebook mark ID --case C<n>`; penolakan normal yang bukan celah: `argus casebook mark ID --noise --reason-file F` (alasan 10 sampai 500 karakter). `SPEC_CASEBOOK_SYNC`.
1. Tulis kejadiannya: job, tanggal, apa yang terlihat (salin pesan harness apa adanya).
2. Cari akar sampai ke kode (file:baris) dan sebut kelasnya. Bila belum ketemu, tulis "akar belum ditemukan" dan jangan menutup.
3. Pilih penutup dari urutan kekuatan (aturan 2). Jalur ketat bila kodenya bisa merusak (AGENTS.md).
4. Catat PR, spek, dan nama tes pengunci; tambah baris H di `PENDING_PRIORITAS.md` bila belum ada. Kode yang baru ada di cabang ditulis "dibangun, belum merge", bukan tertutup.
5. Bila penutupnya hanya praktik, kasus tetap terbuka.
