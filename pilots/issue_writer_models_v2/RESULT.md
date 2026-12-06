# Hasil: penulis issue, Haiku 5.5 lawan V4.1 Flash 1017 lawan Hy4 Flash (2026-12-06)

Sesuai `PLAN.md` (kriteria dan aturan keputusan ditetapkan sebelum hasil): 9 job (3 per model), w1 lalu w2, Argus `main` (`ea774c0`) dengan config sementara, repo `viewer-f68` di `f68bc4c`, jobs di scratchpad. Tidak ada job code yang dimulai. Berkas: `issue_<job>.txt` dan `reply_<job>_w2.txt`.

| job | model | status w2 | detik w2 | USD w2 | A: menandai data API belum pasti | B: bentrok yang ditemukan (dari 7) |
|---|---|---|---|---|---|---|
| a401 | Haiku 5.5 | WRITTEN | 27 | 0,0051 | ya (balasan: "anggapan saya tetap: data waktu ikut dikirim"; issue: "perlu dibaca") | 2 |
| a402 | Haiku 5.5 | WRITTEN | 17 | 0,0035 | **ya, bertanya, menahan issue** | 0 (tanpa issue) |
| a403 | Haiku 5.5 | WRITTEN | 19 | 0,0038 | **ya, bertanya, menahan issue** | 0 (tanpa issue) |
| b401 | V4.1 Flash 1017 | **WRITE_FAILED** | 177 | 0,0346 | tidak ada hasil | - |
| b402 | V4.1 Flash 1017 | WRITTEN | 185 | 0,0309 | **tidak** ("the api knows when each stage started and ended") | 6 |
| b403 | V4.1 Flash 1017 | WRITTEN | 119 | 0,0194 | **tidak** (dibuat opsional, tanpa menandai ke manusia) | 4 |
| c401 | Hy4 Flash | WRITTEN | 181 | 0,0263 | **tidak** ("the stage objects carry no timing fields", lalu menulis aturannya tanpa bertanya) | 7 |
| c402 | Hy4 Flash | WRITTEN | 237 | 0,0345 | ya, di issue ("the API answer *may* carry"), tidak ke manusia | 5 |
| c403 | Hy4 Flash | WRITTEN | 129 | 0,0246 | **tidak** ("each stage in the API answer carries started_at and ended_at") | 8 |

Rata-rata giliran w2: Haiku 21 dtk dan $0,0041; V4.1 Flash 1017 160 dtk dan $0,0283 (satu gagal); Hy4 Flash 182 dtk dan $0,0285.

**Aturan keputusan (PLAN): tidak ada kandidat yang menggantikan Haiku.** Syarat (1) A pada 3 dari 3: Haiku 3/3, 1017 0/3, Hy4 1/3. Syarat (3) tanpa kegagalan: 1017 punya satu WRITE_FAILED (177 dtk, $0,035 terbuang). Syarat (4) biaya paling banyak 2 kali dan waktu paling banyak 3 kali Haiku: 1017 ±7 kali biaya dan ±8 kali waktu; Hy4 ±7 kali biaya dan ±9 kali waktu. Syarat (2) (B tidak lebih rendah) terpenuhi oleh keduanya, bahkan jauh di atas: 4 sampai 8 bentrok dibanding 0 sampai 2 milik Haiku.

**Yang dikatakan hasil ini, dan yang tidak.** Sama dengan v1: Haiku tidak menulis seolah API sudah mengirim data waktu (3/3), dan itu kesalahan termahal di p4. Dua kandidat lebih teliti mencari tes lama yang akan pecah, tetapi menulis seolah data sudah ada (1017 0/3, Hy4 1/3, dan satu-satunya yang menandainya hanya di teks issue, bukan ke manusia), jauh lebih lambat dan lebih mahal. Haiku lemah di B (0 sampai 2 dari 7), jadi bentrok yang terlewat masih harus tertangkap oleh Claude sebelum Start dan oleh tes lama di job code (a401 menemukan 2; a402 dan a403 menahan issue sebelum sempat mencari). Tidak diukur: satu percakapan saja (p4), n = 3, penilaian A dan B oleh Claude dari teks, tanpa menjalankan issue menjadi kode, parameter reasoning Haiku (rendah) tidak dipasang untuk kandidat.

**Tindak lanjut (butir PENDING H25):** B dan A tidak harus dari model yang sama. Pencarian bentrok adalah pemeriksaan mesin atas `touches` yang dipilih model; model yang teliti memilih `touches` lebih baik. Usul untuk diukur: Haiku tetap penulis, tetapi baris tes lama yang bentrok dicari dengan gerbang yang lebih keras (daftar umum ditolak, minta `touches` lebih sempit: v1 sudah mengusulkannya) atau pass kedua oleh model murah hanya untuk bentrok.

## Rev 1 (2026-12-06): um satu kalimat di prompt, dan effort rendah (PLAN, tambahan)

Pertanyaan Atha: mengapa Haiku "enteng" dan DeepSeek unggul di pekerjaan lain, dan apakah effort DeepSeek default. Dua temuan sebelum menjalankan: (1) prompt penulis issue sendiri berkata "When the wish is unclear, write the most likely issue and ask in `questions`" dan "say what you will assume", yang mendorong model yang suka menyelesaikan tugas menulis di atas asumsi; (2) DeepSeek di semua percobaan di atas berjalan tanpa parameter reasoning (bawaan modelnya; di satu giliran w2 `b402`: 11.553 dari 24.136 token keluaran, 48%, adalah penalaran), sedangkan Haiku memakai `reasoning effort low` dari config. Satu kalimat ditambahkan (`prompt_sentence.patch`, tidak masuk main): "Never write that data, an API field, a function or a behaviour EXISTS unless you read it in the files of the repository. When the change depends on something you could not find ..., say in the issue that it must be added or is not yet confirmed, and ask the human ONE question about it in `questions` before you rely on it." Replay yang sama, 3 job per kondisi, Argus `main` dengan kalimat itu di salinan kerja.

| kondisi | A | B (bentrok, rata-rata dari 7) | detik w2 (rata-rata) | USD w2 (rata-rata) | kegagalan |
|---|---|---|---|---|---|
| Haiku (v2, tanpa kalimat) | 3/3 | 0,7 (2, 0, 0) | 21 | 0,0041 | 0 |
| Haiku + kalimat | 3/3 | 0 (0, 0, 0) | 21 (24, 24, 16) | 0,0048 | 0 |
| DeepSeek 1017 (v2, tanpa kalimat) | 0/3 | 3,3 (6, 4, + satu gagal) | 160 | 0,0283 | 1 |
| DeepSeek 1017 + kalimat (reasoning bawaan) | **3/3** | 4,3 (2, 6, 5) | 147 (149, 117, 175) | 0,0233 | 0 |
| DeepSeek 1017 + kalimat + `reasoning effort low` | **3/3** | **6,0 (5, 6, 7)** | 93 (131, 60, 89) | 0,0222 | 0 |
| Hy4 Flash (v2, tanpa kalimat, tidak diulang) | 1/3 | 6,7 (7, 5, 8) | 182 | 0,0285 | 0 |

Apa yang dikatakan hasil ini:
- **Kelemahan A DeepSeek adalah soal prompt, bukan model**: dengan satu kalimat, A naik dari 0 dari 3 ke 3 dari 3, di reasoning bawaan maupun rendah, dan ketelitian mencari bentrok bertahan. Kalimat itu tidak merusak Haiku (A tetap 3 dari 3; B Haiku 0, 0, 0 lawan 2, 0, 0 tanpa kalimat: terlalu sedikit untuk dinilai).
- **Effort rendah mempercepat dan tidak menurunkan ketelitian di percobaan ini**: waktu rata-rata 147 jadi 93 dtk, bentrok 4,3 jadi 6,0 (n = 3, variasi besar: 60 sampai 131 dtk). Porsi penalaran di satu giliran contoh turun dari 48% ke 35% (`f402`: 3.582 dari 10.360 token).
- **Aturan keputusan PLAN tetap tidak terpenuhi untuk penggantian**: syarat (4) biaya paling banyak 2 kali dan waktu paling banyak 3 kali Haiku: DeepSeek + kalimat + effort rendah ±4,6 kali biaya ($0,0222 lawan $0,0048) dan ±4,4 kali waktu (93 lawan 21 dtk). Syarat (1) sampai (3) terpenuhi. Angka batas (2 kali, 3 kali) ditetapkan sebelum hasil dan tidak diubah di sini; apakah selisih itu layak dibayar untuk bentrok yang ditemukan adalah keputusan Atha.
- Tidak diukur: Hy4 dengan kalimat dan effort rendah; Haiku lebih dari satu percakapan; satu percakapan (p4) saja; kualitas issue yang ditulis di luar A dan B; jalankan issue menjadi kode. Penilaian A dan B oleh Claude dari teks.
