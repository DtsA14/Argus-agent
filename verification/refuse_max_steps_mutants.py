"""Mutants of SPEC_QUEUE_REFUSE_MAX_STEPS_RETRY (run once, after the review)."""
import subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
Q, C = "router/queue.py", "router/cards.py"
M = [
    ("M1 != max_steps", Q, 'result["attempt"].get("end") == "max_steps"', 'result["attempt"].get("end") != "max_steps"'),
    ("M2 also context_limit", Q, 'result["attempt"].get("end") == "max_steps"', 'result["attempt"].get("end") in ("max_steps", "context_limit")'),
    ("M3 handler True", Q, "    except (OSError, ValueError, TypeError, KeyError, AttributeError):\n        return False\n\n\ndef retry", "    except (OSError, ValueError, TypeError, KeyError, AttributeError):\n        return True\n\n\ndef retry"),
    ("M5 first agent stage", Q, "_, st = rj.last_agent(job)\n        return ended_at", "st = job.data['stages']['a1']\n        return ended_at"),
    ("M7 no raise", Q, "            if _used_all_steps(job):\n                raise Refused(", "            if False:\n                raise Refused("),
    ("M8 budget not excluded", Q, 'result.get("status") != "FAILED_BUDGET" and ', ""),
    ("M9 hint without AGENT_FAILED", Q, "if state == rj.AGENT_FAILED and _used_all_steps(job):          #", "if _used_all_steps(job):          #"),
    ("M10 no hint override", Q, "            if state == rj.AGENT_FAILED and _used_all_steps(job):          #", "            if False:          #"),
    ("M11 hint without queue close", Q, "then argus queue close", "then close"),
    ("M12 card no override", C, "if self._used_all_steps(job.get(\"job\")):", "if False:"),
    ("M13 card budget", Q, 'isinstance(result.get("attempt"), dict) and result["attempt"]', 'isinstance(result.get("attempt"), dict) and result["attempt"]'),
]
TESTS = ["tests/test_queue.py", "tests/test_chat_cards.py", "-k", "max_steps or all_its_steps or budget_stop or last_agent_stage or ends_and_for_a_result or result_that_is_a_link or failed_agent or agent_failed or stopped_card"]
bad = 0
for name, f, old, new in M:
    if name.startswith("M13"):
        continue
    p = ROOT / f
    src = p.read_text()
    if src.count(old) != 1:
        print(name, "SKIP: pattern count", src.count(old)); bad += 1; continue
    p.write_text(src.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *TESTS, "-q", "-x"], cwd=ROOT, capture_output=True, text=True, timeout=600)
        killed = r.returncode != 0
    finally:
        p.write_text(src)
    print(name, "KILLED" if killed else "SURVIVED"); bad += 0 if killed else 1
print("survivors/skips:", bad)
