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
