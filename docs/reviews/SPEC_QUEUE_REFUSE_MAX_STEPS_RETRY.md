# SPEC: `queue retry` refuses a failed agent that used all its steps (PENDING H11, 2026-12-05)

## 1. Problem (measured, POS phase 2)
Issue 1 of queue 2a (6 routes + menu + login) ended AGENT_FAILED twice with `end: max_steps` (30 of 30 steps: 59 read_file, 36 search_files, 4 edits on a 3,100-line `pages.py`). `queue retry` after AGENT_FAILED gives the new drafter the issue alone (`retry_note` empty, `findings: ""`), so the second job was the same task with the same limits and failed the same way: about $0.22 wasted. The answer was to split the issue in the PRD (4 smaller issues, all passed).

## 2. Change (router/queue.py only)
- `_used_all_steps(job)`: reads `result.json` of the job's LAST agent stage (`rj.last_agent`); True only when `attempt.end == "max_steps"` (the last attempt of that stage). Unreadable / missing / other end -> False.
- `retry()`, AGENT_FAILED branch, after the existing BLOCKED checks: if `_used_all_steps` -> `Refused` ("used all its steps (max_steps) ... split the issue in the PRD"), nothing changed (the check is before `abandon` and before any write).
- `derive()` hint for such an item: no `argus queue retry` line; instead "split the issue in the PRD, then argus queue close ... --note".
Not changed: REJECTED retries (they carry new findings), other AGENT_FAILED ends (context_limit, output_truncated, finished, budget, ...), `redraft`/`resume`, job.py, agent.py, MAX_RETRIES.

## 3. Must not
- Must not refuse a retry for any other end, or when the result file is unreadable (the retry then goes on as before).
- Must not change the queue or the job when refusing.
- Must not offer the retry command in the status/hint for such an item.

## 4. Tests (tests/test_queue.py, 4 functions, 8 cases)
max_steps refused (queue and old job byte-identical, hint split+close, no retry line); other ends and no result -> retried; damaged result.json -> retried; only the last attempt counts (`attempt` is the last one).

## 5. Real check
`_used_all_steps` on the real POS job j20261205_024650_9847 must be True.

## 6. Questions
1. Is `attempt.end` always the LAST attempt of the stage, and is `result.json` the right file (`last_agent`)? Could a stage with several attempts (`attempts: 2`) end `max_steps` in the first and succeed-then-fail in the second (then the last one decides, which is intended)?
2. A human may want a retry anyway (bigger step limit in config): is there a reason to keep a documented way (an `--allow-max-steps` flag), or is "redo from the PRD" enough? (Proposed: enough; no flag.)
3. Other callers of `queue retry`'s AGENT_FAILED path (chat button, `chat_queue*`, Accept plan) that would show the old hint or break?
4. Mutant list (write only).
