# e2e_pos_kafe: a browser end-to-end check of pos-kafe (2026-12-09)

`run_e2e.py` drives the real pages of pos-kafe in Chromium (Playwright). It was written by Claude outside Argus because Argus's sandbox has no browser and because three defects of this app were found only by a real server or a real browser, never by the tests a model wrote: a promo switch that answered 200 and stored nothing, a CSS rule that never matched its table, and a cashier cart that showed the promo only after payment.

## Run it

```
python run_e2e.py --app ~/pos-kafe --app-python <python with fastapi and uvicorn> --shots <dir>
python run_e2e.py --base http://127.0.0.1:8765 --user admin --password-env POS_PASSWORD
```
`--app` starts the checkout on a temp database (seeded) at 127.0.0.1 on a free port and stops it afterwards. `--base` points at an app that is already running; a password is read from an environment variable whose NAME you give, never from the command line. Exit code 0 when every check passes; screenshots of the products page, the cashier and the cashier at phone width go to `--shots`. Needs `playwright` with its chromium (`playwright install chromium`; here: `~/pos_eval/.venv-pw`, chromium in `~/.cache/ms-playwright`) and, for `--app`, the app's dependencies (here: `~/pos_eval/.venv-run`). Chromium runs with `--no-sandbox` (this server restricts user namespaces).

## What it checks (15 checks)
Login; the product table; adding a product (low-stock badge), editing it, a reload (it was stored), deleting it and a reload; a category with Ubah and Hapus; a stock count up (+7, green `rgb(4, 120, 87)`) and down (red `rgb(185, 28, 28)`) read from the computed colour of the table cell; the stock movements after a reload; a promo created, switched off and the switch still off after a reload; the shift panel; the cart subtotal with an item discount (36.000 - 2.000); no horizontal scroll at 390 px; no JavaScript error.

## Proof that it catches what it was made for (same day, same script)
| pos-kafe commit | result | failing checks |
|---|---|---|
| `f534de9` (now) | 15 of 15 | none |
| `968cb1a` (before the colour fix) | 13 of 15 | the green and the red of the change column |
| `cf0228c` (before the promo persistence fix) | 12 of 15 | the green, the red, and "the promo switch is still OFF after a reload" |

## What it does not do
It is not run by Argus and not by `verify_at`: someone runs it before a push or a release. It covers the cashier and the products page; the history, the report page and the CSV download are not clicked (the CSV and the reports are covered by Argus's own HTTP tests and `tests/test_persistence.py` in pos-kafe). It starts from the seed data, so a change of the seed names ("Kopi Susu", the low stock of the first product) needs the script updated. Selectors are the ids of `pages.py`.

## Tools tried and not kept
`vercel-labs/agent-browser` 0.45.0 worked (snapshots of about 2,000 tokens, the colour read in a real browser) but its documented action policy `deny: ["eval"]` blocks nothing (the action is named `evaluate`; only `default: deny` with an allow list works) and `close` leaves chrome processes; it is unrestricted by default. Stagehand and Browser Use make their own model calls (outside `LLMCaller`'s ledger) and need a network the sandbox does not have. Playwright with Chromium stays.
