# Spec: petunjuk setelah `max_steps` yang SUDAH menulis (H45, versi sempit)

Status: **review Opus: GO WITH CHANGES (2026-12-08), perubahan sudah dimasukkan di bawah; dibangun langsung**. Jalur ketat: mengubah teks yang dilihat agen kode.
Asal: Opus (2026-12-08) menilai H45 sebagian besar sudah dibangun; yang kurang hanya cabang ini. Atha: "Beresin dulu perbaikan sesuai urutan opus. 2 dan 3".

## 1. Masalah

Percobaan agen kode yang berakhir `max_steps` SETELAH menulis berkas tidak mendapat petunjuk apa pun, jadi percobaan berikutnya membaca ulang berkas-berkas penuh. Job ffe1 (2026-12-07): percobaan 2 membaca ulang 24 kali dan 15 pencarian, edit pertama di panggilan 42 dari 44, hanya 3 edit sempat dilakukan.

`codetask/agent.py` `_context_hint` memberi petunjuk hanya untuk: `output_truncated`; `max_steps` TANPA menulis (SPEC_AGENT_BUDGET_GAPS 2.1, yang menulis "attempt yang menulis lalu habis langkah tidak diberi petunjuk ini"); `context_limit` (menulis atau tidak). Catatan yang sudah ada dan tidak berubah: `end()` merekam `read` (sampai `READ_MAX` = 20 jalur) dan `wrote`; `stopped()` dan `feedback_from()` membawanya; `_ended(s)` sudah menulis "it changed files".

## 2. Perubahan (satu cabang di `_context_hint`)

Bila `end == "max_steps"` dan `wrote` benar (truthy), kembalikan:

- `kept=True` (percobaan berikutnya dalam run yang sama, ruang kerja dipertahankan): `"It used all of its steps after changing files. Its changes are kept in the workspace: start with RunValidation and read only the line ranges its output points to, not whole files again. Make each change as soon as you know where it goes."` lalu `RANGES`.
- `kept=False` (run yang dibawa ulang, mulai dari asli tanpa perubahan): `"It used all of its steps after changing files. This run starts again from the original, without its changes: read only what the change needs, then write it in small EditFile steps."` lalu `RANGES`.

Daftar berkas yang dibaca TIDAK dimasukkan (review Opus): isi `read` adalah argumen `path` mentah dari panggilan ReadFile model (dicatat sebelum alat berjalan, termasuk jalur yang ditolak atau tidak ada), hanya jumlahnya dibatasi (20), tanpa batas panjang atau karakter; memasukkannya ke prompt memperlebar lubang yang sudah ada di cabang `context_limit`, dan menyuruh "baca per rentang" sambil menyebut berkas utuh yang dibaca saling bertentangan. Lubang yang sudah ada itu dicatat sebagai H53, tidak diubah di sini.

Urutan cabang di fungsi: `output_truncated`, `max_steps` tanpa menulis (`wrote is False`, tidak berubah), BARU `max_steps` dengan `wrote` truthy (tidak bisa bersamaan dengan `wrote is False`), lalu `context_limit` seperti sekarang.

## 3. Yang TIDAK berubah

`wrote` yang `None` (catatan lama tanpa kolom itu) tetap tanpa petunjuk. Cabang `max_steps` tanpa menulis (`MAX_STEPS_HINT`), `TRUNCATED_HINT`, cabang `context_limit`, `_ended`, `stopped`, `feedback_from`, `READ_MAX`, batas langkah dan token, stagnasi, dan semua angka konfigurasi. Tidak ada kunci memo, versi prompt, atau skema checkpoint baru: petunjuk dibangun dari `stopped` yang sudah dibekukan.

## 3b. Efek yang diterima dan dicatat (review Opus)

- **Resume setelah deploy:** `llm_step_key` mengunci isi pesan, dan `task_prompt` dibangun ulang dari `feedback.stopped` yang dibekukan. Job kode yang sedang berada di percobaan sesudah percobaan `max_steps`+menulis dan di-resume setelah deploy akan kehilangan memo dari langkah 0 dan membeli ulang panggilan (aturan crash-resume di AGENTS.md; BUDGET_GAPS 2.1 punya paparan yang sama). Mitigasi: restart chat dan deploy hanya bila tidak ada job kode berjalan atau tertahan.
- **`scripts/audit_run.py`:** membangun ulang run LAMA dengan `task_prompt` hari ini, jadi run lama yang berakhir `max_steps`+menulis (contoh job ffe1) akan menampilkan MISMATCH pada prompt percobaan berikutnya. Diterima: itu alat audit, bukan jalur uang, dan run baru cocok. Tidak ada fallback tambahan.

## 4. Tes (di `tests/test_agent_context.py`, model dipalsukan seperti tes di sekitarnya)

1. Percobaan yang menulis lalu `max_steps`: prompt percobaan berikutnya memuat kalimat `kept=True` dan `RANGES` sebagai item terakhir, dan tidak memuat `MAX_STEPS_HINT` ("without changing any file").
2. Run yang dibawa ulang (`initial_feedback` dengan `end=max_steps`, `wrote=True`): kalimat `kept=False`, tanpa "kept in the workspace".
3. `wrote=None`: tanpa petunjuk. `wrote=False`: tetap `MAX_STEPS_HINT`. `context_limit` dengan `wrote=True`: tetap teks lama. `output_truncated` dengan `wrote=True`: hanya `TRUNCATED_HINT`.
4. Prompt tidak memuat satu pun jalur dari `read` (tidak ada daftar).
5. `audit_run` untuk run baru dengan `max_steps`+menulis (kept) dan untuk run bawaan: 0 mismatch.
6. `test_no_max_steps_hint_after_a_write_or_for_another_end` ditambah: teks baru ADA di `calls[steps]` setelah percobaan yang menulis.
Dijalankan juga: `tests/test_read_outline.py` (memakai `RANGES`).

## 5. Mutan (dijalankan sekali)

Cabang dihapus; `wrote` dibalik; `kept` ditukar (teks `kept=False` di jalur run yang sama); teks `context_limit` dipakai untuk `max_steps`+menulis; `RANGES` hilang; `RANGES` ganda; cabang berlaku untuk `wrote=None`; cabang berlaku untuk `end` lain; daftar `read` ditambahkan ke prompt. Setara dan dicatat: `wrote is True` menggantikan truthy.

## 6. Risiko

Rendah: hanya teks petunjuk, hanya setelah percobaan yang berakhir `max_steps` dan menulis. Efek yang diharapkan (tebakan, belum diukur): percobaan kedua mulai mengedit lebih awal. Pengukuran nyata hanya saat antrean pos-kafe berjalan.
