# heldout_v0: would tests written by another model, from the issue text only, catch what the readers and the drafter's tests missed? (2026-12-09)

Atha: "Drafter issue ga bisa bikin tes tersembunyi bro?", then "Menurut lu wajib ga tes simpanan?" and "penulis tes simpanan: GLM". Question: a second drafter of a different family (GLM 5.3 flash, `roles.drafter` in a config copy; the pos-kafe issues 6, 7 and 8 exactly as the pipeline had them, at their base commits; read-only repository tools; the real drafter prompt, so its check applies: the new tests fail by an assert on the base) writes tests that are kept apart from the agent. Ground truth: four real defects found later in the code of those issues: issue 6 accepts a float cash (`100000.0`), issue 7's CSV breaks on a name with a comma, issue 8 answers 500 for a repeated promo name and does not store the promo switch (the per-request connection never commits). Each draft's tests ran against the final code of its issue (FINAL), against the code before the issue (BASE) and against `af3712a` (LATEST, after the four defects were fixed): a test that fails on FINAL and passes on LATEST caught a defect; one that fails on both is suspect.

| issue | tests | red on BASE | caught | failing on FINAL and LATEST | time, cost |
|---|---|---|---|---|---|
| 6 (shift) | 14 | 14 of 14 | **0** of 1 (float cash not tried) | 1: `difference == 20` for closing 120000 against an expected 100000 (it is 20000: the 20 was copied from the issue's other example) | 796 s, $0.048 |
| 7 (CSV) | 28 (2 files) | 13 of 28 new | **0** of 1 (a comma in a name not tried) | 1: `Kopi Susu,2,18000` (2 x 18000 is 36000) | 982 s, $0.056 |
| 8 (promo) | 8 | 8 of 8 | **0** of 2 (repeated name and persistence not tried) | 0 | 446 s, $0.056 |

Readings:
- 0 of 4 known defects caught; 2 of 3 drafts hold a test with a wrong expected number (the very class of mistake the number reader exists for). Tests written from the issue text test what the issue says; the four defects are outside its text (a case the issue never names; a real server with one connection per request).
- The drafts are not useless (8 to 28 tests, red on the base, tools `edit_file` and `search_files` present), but the independence of the model did not buy independence of the blind spot.
- What did find the persistence defect: a test that ran the real server (a browser end to end, then a check with a file database and one connection per request). That kind of check is deterministic and needs no model to guess it.
- Not shown: three issues, one model, no prompt asking for adversarial or black-box tests, no run-to-run variation, no Haiku arm. Not a basis to build a held-out writer; a harness-level probe ("a write through a real route must survive the request's connection") is the candidate.
