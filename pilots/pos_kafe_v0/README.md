# pos-kafe pilot: a full-stack POS from one big Indonesian prompt (2026-12-04)

Why: Atha asked for a more serious test: "Argus suruh bikin aplikasi full stack yang agak besar". His prompt (kept verbatim in the PRD job's requests) asks for a POS web app: login with two roles, cashier screen (split catalog/cart, discount, PPN 11%, three payment methods, receipt), product/category CRUD, dashboard, 7-day chart, history, SQLite. Record is factual; limits are named.

## Result
- Repo `~/pos-kafe` (environment `ledger_py312`, registered #846), branch `argus/j20261204_135128_666e`, 9 commits, not pushed. PRD of 9 issues, queue `q20261204T134924Z-5691` DONE (two issues needed one retry each: 5 and 8, issue 9 one).
- **Hidden tests** (`~/pos_eval/test_pos_hidden.py`, written by Claude from the PRD contract before issue 1; sha in `~/pos_eval/eval_hash.txt`): 37 of 37 pass on the final state. No reference implementation: sharpness measured by 4 mutants (3 killed at once; the 4th, `qty >= stock`, survived, a test was added, then killed).
- **Browser check** (Claude's throwaway glue server, headless Chromium, real API): kasir page loads products and categories, cart, discount, PPN toggle, cash change, receipt, stock decrease, "Transaksi Baru"; admin dashboard, product table with red "Stok Menipis", history with "Lihat Struk" render. Screenshots in `~/pos_eval/shots/`.
- Cost about $0.73 of OpenRouter (PRD attempts $0.20, drafts and agents $0.41 plus the last retry, patch readers $0.12+); about 16 Claude reader sessions (Sonnet) on top.

## What does NOT work (proven)
1. **No page is served.** `create_app` has one catch-all that answers JSON; `GET /`, `/login`, `/kasir`, `/struk` give 401 or 404. No entry point (`__main__`, uvicorn is not in the environment). The app cannot be opened in a browser as delivered. The PRD never had an issue for it.
2. **Category CRUD is incomplete.** The PRD's server route only creates a category; no update or delete exists (Atha's prompt asks for CRUD).
3. Unknown cashier id is stored as NULL (issue 5; drafter's workaround for an issue example that called checkout with no users).
4. Cash input has `step="500"`.

## Platform findings (candidates)
- **Output limit, not prompt size:** the first PRD attempts failed with `output_truncated`; 19,805 of 32,000 output tokens were reasoning. Fix: `issue_writer.params reasoning effort low` (#849). Limits raised on the way: queue 8->15 items and cards (#848), total issue text 16,000->28,000, `max_items` 15 and output 32,000 (#847). The input limit 40,000 cannot be raised for OpenRouter Haiku (`check_long_context`: 60,000 is refused at load); refused submits stay in the conversation and the last PRD turn reached 37,700.
- **Any `/api/...` in an issue is read as the viewer's proxy path** (router/prd.py); an own web app must serve endpoints without /api and declare them side ledger, via_proxy false (prompt rule added).
- **Example runner ignores `pythonpath = ["src"]`:** every example that imports the package errors; each apply needed `--allow-failed-examples`.
- **Domain-reader gate:** with a repo that has no domain document, every item is `concerns` (numbers only from the writer). Atha accepted with "Ok A" (his words in each `examples-accept`). Readers that wrote `ok` but cited the writer as source were recorded as `concerns` (the gate refuses an ok that cites the writer alone).
- Patch readers were slow (10+ minutes) on the last issues; both caught real defects (a layout that stacked at tablet width; an unrequested `step=500` on prices).
- The PRD example of item 6 says "revenue 36000" without naming the tax setting (it is right only with PPN off).
