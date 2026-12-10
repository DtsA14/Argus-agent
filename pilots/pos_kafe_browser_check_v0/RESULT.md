# pos_kafe_browser_check_v0: a browser check of the issue 3 patch (pos-kafe cashier side panel), 2026-12-10

Atha: "Ok jalankan pemeriksaan peramban". The patch of job `j20261210_172246_2c3c` (agent a1, DONE, both readers asked: Hy4 ok, DeepSeek concerns/blocker on procedure) was applied to a clone of pos-kafe at `a5a2b6f` in a scratch folder (the real repository was not touched) and rendered in Chromium (Playwright) for the roles kasir and admin at 1280, 1024, 768, 767 and 390 px, against the same pages before the patch. `check.py` builds both trees, starts the app on 127.0.0.1 and measures; `split.py` measures the two columns of the split screen. Run `check.py` and `split.py` with `~/pos_eval/.venv-pw/bin/python` (Playwright); the server runs under `~/pos_eval/.venv-run`. Needs the job's `changes.patch` at the path named in `check.py` (edit it for another job).

| | result |
|---|---|
| JavaScript errors | none, before and after |
| panel entries | kasir 3 (`/kasir`, `/kasir#panel-shift`, `/riwayat`), admin 10; `/kasir` marked `aktif`; no `/admin` or `/produk` link for a kasir |
| catalog (9), cart, Bayar, PPN, shift panel, Keluar | present at every width |
| 1280, 1024, 390 px | two columns side by side (1280, 1024) and stacked panel (390): no overflow |
| 767 px | the shell is one column (the `@media (max-width: 767px)` rule), no overflow |
| **768 px** | **horizontal overflow 75 px (scroll width 843 on 768)**: the panel takes 240 px, the catalog shrinks to 297 px and the cart to 183 px, the "Diskon" row of the cart is cut at the right edge |
| the two groups of the panel | stacked, not side by side (the H56 worry did not happen); the gap above the heading "MANAJEMEN" is tight |

The overflow follows the issue's own rule 3 ("two columns at 768 px and above, one column only under 767 px"): the agent built what was written, and the written breakpoint leaves 768 to about 843 px too narrow. The PRD writer set the breakpoint without seeing a screen. Not run: Safari/WebKit, a real phone, printing.
