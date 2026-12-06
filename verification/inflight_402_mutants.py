"""Mutants of SPEC_INFLIGHT_402 (run once, after the review; the reviewer's list adapted to the code as built)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
L, C = "harness/llm.py", "config.yaml"
M = [
    ("M1 the phrase without the status", L, 'return http_status(exc) == 402 and INFLIGHT_MARK in str(exc).lower()', 'return INFLIGHT_MARK in str(exc).lower()'),
    ("M2 the status without the phrase", L, 'return http_status(exc) == 402 and INFLIGHT_MARK in str(exc).lower()', 'return http_status(exc) == 402'),
    ("M3 a case-sensitive phrase", L, 'INFLIGHT_MARK in str(exc).lower()', 'INFLIGHT_MARK in str(exc)'),
    ("M4 no gateway check", L, 'return self.gateway is not None and not self.gateway["free"] and is_inflight_402(exc)', 'return is_inflight_402(exc) and (self.gateway is None or not self.gateway["free"])'),
    ("M5 no free-model check", L, 'return self.gateway is not None and not self.gateway["free"] and is_inflight_402(exc)', 'return self.gateway is not None and is_inflight_402(exc)'),
    ("M6 the call path ignores it", L, "                transient = self._transient(exc)\n                status_code = http_status(exc)", "                transient = is_transient(exc)\n                status_code = http_status(exc)"),
    ("M7 counted as a rate limit", L, 'kind = "inflight" if inflight else ("rate" if rate else "other")', 'kind = "rate" if (inflight or rate) else "other"'),
    ("M8 counted as another error", L, 'kind = "inflight" if inflight else ("rate" if rate else "other")', 'kind = "other" if inflight else ("rate" if rate else "other")'),
    ("M9 the loop bound unchanged", L, "range(1, self.attempts + self.rl_attempts + self.if_attempts - 1)", "range(1, self.attempts + self.rl_attempts)"),
    ("M10 the delay is the short one", L, "if (rate or inflight) else (self.base_delay, math.inf)", "if rate else (self.base_delay, math.inf)"),
    ("M11 the gateway 402 is charged worst case", L, "if self.gateway is not None and status_code in GATEWAY_REFUSED:", "if self.gateway is not None and status_code in (401, 429):"),
    ("M12 the sentence reverted", L, "or the credits do not cover \"\n                      \"the calls in flight (add credits, or run fewer calls at once)\"", "\"\n                      \"\""),
    ("M13 the old cause words dropped", L, "the credit limit of the API key, or the account balance, is used up (check both)", "credits are used up (check both)"),
    ("M14 inflight_attempts not validated", L, '("rate_limit_attempts", rl_attempts), ("inflight_attempts", if_attempts)', '("rate_limit_attempts", rl_attempts)'),
    ("M15 the config default changed", C, "  inflight_attempts: 6\n", "  inflight_attempts: 2\n"),
    ("M16 the phrase changed", L, 'INFLIGHT_MARK = "in-flight requests"', 'INFLIGHT_MARK = "inflight requests"'),
    ("M17 Retry-After ignored for it", L, "        wait = retry_after_seconds(exc)\n        if wait is not None and not", "        wait = None if inflight else retry_after_seconds(exc)\n        if wait is not None and not"),
]
TESTS = ["tests/test_inflight_402.py", "tests/test_rate_limit_retry.py", "tests/test_provider_failure_reason.py", "-q", "-x", "-p", "no:cacheprovider"]
bad = 0
only = set(sys.argv[1:])
for name, f, old, new in M:
    if only and name.split()[0] not in only:
        continue
    p = ROOT / f
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP: pattern count", src.count(old), flush=True); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *TESTS], cwd=ROOT, capture_output=True, text=True, timeout=900)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED", flush=True); bad += 0 if killed else 1
print("survivors/skips:", bad)
