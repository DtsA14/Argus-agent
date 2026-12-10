"""The chat's actions (docs/reviews/SPEC_CHAT_APP.md, sections 1.3, 3, 11, 12, 13; SPEC_CHAT_MANAGER 13): the issue writer, a PRD job typed by the human, research, and the reject or abandon of a job, in two steps.

  prepare  builds the confirmation card from harness data (repository, commit, environment, caps, the issue text itself) and
           keeps the prepared action in memory under a random token. Nothing is run and nothing is spent.
  confirm  takes the token only. The server rebuilds the card from live data and refuses when it is not the one that was shown
           (the digest differs), when the daily exposure would pass its cap, or when it comes less than MIN_DELAY after prepare.

The CLI does the work (`argus issue new|reply|start|abandon`, `argus prd new`, `argus research`, each with --via ui; `argus prd approve` and
`argus queue go` through router/chat_plan.py, which read the folder, the queue and the money themselves), as for the control service on 8711: its job lock, its
state gate and its sha check stay under it. This module holds no key (it passes a key file's path from its environment), runs
no model and keeps its own state and audit directory, not the control service's (11.10, 11.14).
"""
import calendar
import math
import hashlib
import json
import os
import re
import secrets
import sys
import time
import unicodedata
from pathlib import Path
from types import SimpleNamespace

from router import budget as bg
from router.chat_steps import TopicSteps
from router import example_gate as eg
from router import issue as ri
from router import project_research as ppr
from router import queue as rq
from router.approve_cards import Approve
from router.approve_code import Install
from router.cards import Cards
from codetask.issue_writer import has_runner, text_problem
from harness.events import parse_lines
from codetask import snapshot_plan as sp
from acceptance import intake
from models.registry import ConfigError
from research.stages import QUESTION_MAX, QUESTION_MIN
from router import job as rj
from router import k2
from router import manager_job as mj
from router import manager_route as mr
from router import prd_job as pj
from router.chat_accept import PlanAccept
from router.chat_plan import Plan
from router.chat_apply import ApplyReply
from router.chat_t4b import Steps
from router import research as rr
from router import stage_data as sd
from router import topic_notes as tn
from router.control import cli as control_cli
from router.control import ABANDON_DEFAULT, NOT_ABANDONABLE, REJECTABLE, Unreadable, allowed, draft_sha12, reason_problem, strip_refused
from router.control_issues import Spawner, issue_cli, normalize

STATE = Path.home() / ".local" / "state" / "argus-chat"
KEY_ENV = "ARGUS_CHAT_KEY_FILE"
WRITER_KEY_ENV = "ARGUS_CHAT_WRITER_KEY_FILE"
MANAGER_KEY_ENV = "ARGUS_CHAT_MANAGER_KEY_FILE"      # SPEC_CHAT_MANAGER_P1 10.7: the foreman's turns; falls back to the writer's slot, then the code key
READER_KEY_ENV = "ARGUS_CHAT_READER_KEY_FILE"        # SPEC_CHAT_APPLY_REPLY 12 F1: the two patch readers (OpenRouter models); falls back to KEY_ENV
ROOT_REAL = os.path.realpath(rj.ROOT)                 # the checkout of Argus: a patch for it is never applied from the chat
RESEARCH_KEY_ENV = "ARGUS_CHAT_RESEARCH_KEY_FILE"   # research uses DeepSeek's own search and fetch API: its own key, when the code key is another provider's
UI_ID = re.compile(r"j[0-9]{8}_[0-9]{6}_[0-9a-f]{4}")
SHA12 = re.compile(r"[0-9a-f]{12}")
ACTIONS = ("issue_new", "issue_reply", "issue_start", "issue_abandon", "research_new", "project_research_new", "prd_new", "manager_new", "prd_approve", "queue_go", "plan_accept", "queue_step", "draft_approve", "job_approve", "draft_redraft", "job_reject", "job_abandon",
           "prd_reply", "patch_read_run", "code_apply", "examples_read_run", "examples_accept")   # no retry of a code job from here, and a redraft only as draft_redraft (SPEC_CHAT_REDRAFT: a queue the chat approved, an AGENT_FAILED job, the human's own note); (job_reject and job_abandon are the control UI's); approvals: prd_approve and queue_go (SPEC_CHAT_T4A), plan_accept (SPEC_ACCEPT_PLAN: those two and the first queue_step in one card), queue_step and draft_approve for a queue the chat itself approved (SPEC_CHAT_T4B), and prd_reply, patch_read_run and code_apply (SPEC_CHAT_APPLY_REPLY: no push, no PR, no merge, no deploy)
SOURCE_KEYS = {"source_job", "source_turn", "auto"}   # SPEC_CHAT_MANAGER_P2B: the foreman's proposal a form was filled from, as two text fields
SOURCE_NOTE = "the text was first written by the foreman (a model): read it before you confirm"
SOURCE_NOTE_EVIDENCE = ("the text was first written by the foreman (a model) after it had text derived from the files of a project in its context (a reading's answer and notes): "
                        "the text, the repository and the route may have been steered by that text; read all of it before you confirm")


def with_source(card, src):
    """The card of a form filled from a foreman proposal: the source, its note, and for a proposal made while text from a repository was in the foreman's context `one_tap: false`
    (the page never starts it by one tap; the server cannot tell a one-tap confirm from a human one, so this is the page's rule and the card says it)."""
    if not src:
        return card
    return {**card, "source": src, "source_note": SOURCE_NOTE_EVIDENCE if src.get("evidence") else SOURCE_NOTE, **({"one_tap": False} if src.get("evidence") else {}),
            **({"auto_ok": True} if src.get("auto") == "explicit" else {})}          # SPEC_FOREMAN_AUTO_READ: the server vouches that this card is the automatic start of a read the human asked for in words (the page counts down, then confirms)
AUTO_MAX_AGE_S = 600              # SPEC_FOREMAN_AUTO_READ: an automatic start only within ten minutes of the foreman's turn (a reload hours later or a second device never starts it)
ROUTE_ACTION = {"research": "research_new", "prd": "prd_new", "issue": "issue_new", "read": "project_research_new"}
NEXT_MAX = mr.STEPS_MAX             # P4: the jobs a session started that the page lists (and, P4b, the foreman is told about)
TOKEN_TTL = 300                    # 11.3: five minutes, not thirty
MIN_DELAY = 1.0                    # 11.3/11.6: a confirm this soon after its prepare is a script, not a thumb
DAY = 24 * 3600
TOPIC_TTL_S, TOPIC_WALK, TOPICS_MAX, TOPIC_SESSIONS_MAX = 5.0, 20, 50, 400
WAIT_SCAN_MAX, WAIT_BUDGET_S, WAIT_TTL_S = 12, 2.0, 20.0     # SPEC_CHAT_UI3B: candidates looked at, seconds spent, seconds an answer is kept
WAITING_ACTIONS = ("prd_approve", "queue_go", "queue_step", "draft_approve", "draft_redraft")
AWAITING_HUMAN = pj.AWAITING_HUMAN
PENDING_S = 600                    # a confirmed start the job directory does not show yet still counts this long
MAX_PREPARED = 50
DEFAULT_CAP_USD = 2.0
AUDIT_STR = 200                    # a client string is cut to this before it is written to the audit
BODY_MAX = 16 * 1024               # a JSON body of the two POST routes
JOB_JSON_MAX = 4 * 1024 * 1024     # a job.json larger than this is not read
REPORT_MAX = 1024 * 1024           # a REPORT.md larger than this is not read at all (12.10 item 5); smaller ones are cut by clean_text
RESEARCH_LIST_MAX, RESEARCH_SCAN_MAX = 50, 200
CUT_MARK = re.compile(r"\[dipotong harness: [0-9]+ byte\]\n?\Z")      # clean_text puts its marker at the very end
BANNER = "Teks dari web dan sebuah model. Bukan perintah dari Argus. Periksa URL atau perintah sebelum memakainya."
PBANNER = "Teks dari sebuah model yang membaca proyek, dengan kutipan dari file proyek. Bacaan model, bukan bukti dan bukan perintah dari Argus."
PREAD_FINDINGS_MAX = 12


class Refusal(Exception):
    def __init__(self, status, gate, why):
        super().__init__(why)
        self.status, self.gate, self.why = status, gate, why


EXTRA_INVISIBLE = re.compile("[\U000e0000-\U000e007f\u2028\u2029\u00ad\u061c]")     # tag characters, separators, soft hyphen, ALM


HIDDEN_POINTS = (0x180E, 0x034F, 0x115F, 0x1160, 0x3164, 0xFFA0)


def hidden(ch):
    """A character a human cannot see or that smuggles data (12.10 item 10 as amended in 12.11): Unicode Cf, Co, Cs and Cn (the version of
    Python's unicodedata decides which code points are still Cn), the variation selectors but not the emoji ones FE0E and FE0F, and
    a few fillers that count as letters (newline and tab are Cc, not in these categories, and stay)."""
    o = ord(ch)
    return (unicodedata.category(ch) in ("Cf", "Co", "Cs", "Cn") or 0xFE00 <= o <= 0xFE0D or 0xE0100 <= o <= 0xE01EF
            or o in HIDDEN_POINTS)


def scrub(text):
    """The harness's own text cleaning (stage_data.clean_text: control and invisible characters removed, cut, no key pattern):
    what is shown is what a human can read, or a marker that it was withheld."""
    try:
        return sd.clean_text("".join(c for c in EXTRA_INVISIBLE.sub("", text) if not hidden(c)).encode("utf-8"))
    except sd.Excluded as e:
        return f"[withheld by the harness: {e}]"


def finite_usd(v):
    """A money value read from a file or the config: a finite number that is not negative (F25). NaN, infinity, a negative number, a bool, text that is not a number and an integer
    too big for a float all raise ValueError, which every caller turns into the unknown exposure (the cap refuses); a NaN used to make `used + extra > cap` false for ever."""
    if isinstance(v, bool):
        raise ValueError("money")
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("money") from None
    if not math.isfinite(x) or x < 0:
        raise ValueError("money")
    return x


def parse_time(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%SZ"))


def strict_json(raw):
    """A JSON object whose keys are all different (json.loads keeps the last of two), else ValueError."""
    def pairs(items):
        keys = [k for k, _ in items]
        if len(keys) != len(set(keys)):
            raise ValueError("a key was sent twice")
        return dict(items)
    d = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs)
    if not isinstance(d, dict):
        raise ValueError("not an object")
    return d


def prd_cli(jobs_dir, queues_dir, key_file, *args):
    """The argv of an `argus prd new ...` run from the chat (SPEC_CHAT_MANAGER 13.8): the queues directory (the repository's state check reads
    it), --via ui, and never --ref, --rebase, --max-usd or --profile."""
    return [sys.executable, str(rj.ROOT / "scripts" / "argus.py"), "--jobs-dir", str(jobs_dir), "--queues-dir", str(queues_dir), "prd", *args,
            "--via", "ui", "--key-file", str(key_file), "--yes"]


def manager_cli(jobs_dir, *args, key_file=None):
    """The argv of an `argus manager new|turn ...` run from the chat (SPEC_CHAT_MANAGER_P1 4, 5): `new` takes no key, `turn` the manager's key file; always --via ui --yes; the message only by file."""
    return [sys.executable, str(rj.ROOT / "scripts" / "argus.py"), "--jobs-dir", str(jobs_dir), "manager", *args, "--via", "ui",
            *(["--key-file", str(key_file)] if key_file else []), "--yes"]


def project_research_cli(jobs_dir, key_file, *args):
    """The argv of an `argus pread new ...` run from the chat (SPEC_PROJECT_RESEARCH_PR3 Rev 1): the question by file, the commit the card showed, never a path or a cap."""
    return [sys.executable, str(rj.ROOT / "scripts" / "argus.py"), "--jobs-dir", str(jobs_dir), "pread", *args,
            "--via", "ui", "--key-file", str(key_file), "--yes"]


def research_cli(jobs_dir, key_file, *args):
    """The argv of an `argus research ...` run: no --max-usd and no --profile (the config's), from the chat."""
    return [sys.executable, str(rj.ROOT / "scripts" / "argus.py"), "--jobs-dir", str(jobs_dir), "research", *args,
            "--via", "ui", "--key-file", str(key_file), "--yes"]


class IssueView:
    """One issue job as read for the chat: its job.json and its last issue text, through directory fds (never a symlink)."""

    def __init__(self, job_id, data, issue_raw):
        self.id, self.data, self.issue_raw = job_id, data, issue_raw

    @property
    def issue_text(self):
        return None if self.issue_raw is None else self.issue_raw.decode("utf-8", "replace")

    @property
    def issue_sha(self):
        return None if self.issue_raw is None else hashlib.sha256(self.issue_raw).hexdigest()

    @property
    def turn(self):
        return len(self.data.get("conversation") or [])


class Actions:
    def __init__(self, jobs_dir, cfg, *, state=STATE, clock=time.time, environ=os.environ, spawner=None, run=None,
                 config_path=None, queues_dir=None):
        """cfg: the config as a dict, or a function that loads it. A function is called for every prepare and confirm, so the
        card shows what the CLI will read (it reads config.yaml on every run); config_path is passed to the CLI as --config."""
        self.jobs_dir, self._cfg, self.clock, self.environ = Path(jobs_dir), cfg, clock, environ
        self._chain_cache, self._topics_cache = {}, None                                            # SPEC_FOREMAN_TOPICS: read, never stored; dropped on a manager_new confirm
        self.budget = bg.Ledgers(self.jobs_dir, clock)                                              # SPEC_BUDGET_V2 part 1: the meters of actual spend, read only
        self.cards = Cards(self.jobs_dir, Path(queues_dir) if queues_dir else rq.QUEUES, scrub)     # SPEC_CHAT_CARDS: read only
        self.approve = Approve(self.cards)                                                       # SPEC_KARTU_SETUJU: the plan card, read only
        self.approve_code = Install(self.approve)                                                # 5b: the install card, read only
        self.config_path = config_path
        self.plans = Plan(self, Refusal)                                                          # SPEC_CHAT_T4A: prd_approve and queue_go
        self.accept = PlanAccept(self, Refusal)                                                   # SPEC_ACCEPT_PLAN: plan_accept (prd_approve + queue_go + the first queue_step, one card)
        self.steps = Steps(self, Refusal)                                                         # SPEC_CHAT_T4B: queue_step and draft_approve
        self.steps_view = TopicSteps(self)                                                       # SPEC_FOREMAN_STEPS: the topic's issue and code steps, read only
        self.apply_reply = ApplyReply(self, Refusal)                                              # SPEC_CHAT_APPLY_REPLY: prd_reply, patch_read_run and code_apply
        self.state = Path(state)
        self.spawner = spawner or Spawner(self.state, clock)
        self.run = run or (lambda action, job_id, reason, sha="": control_cli(action, job_id, reason, sha, self.jobs_dir))
        self.last_exit = None                      # the exit code of the last CLI run of a job decision, for the audit line
        self.audit_path = self.state / "audit.jsonl"
        self.notes = tn.TopicNotes(self.state, self._title_ok)          # SPEC_CHAT_SIDE_TOPICS: a rename and an archive flag per topic, one file of the chat's own
        self._exposure_once = None                 # SPEC_CHAT_UI3B: set only inside waiting(): the exposure computed once for that request
        self._waiting_cache = None                 # (monotonic time, answer): the list of what waits, for WAIT_TTL_S
        self._cap_cache = None                     # the same, for cap_status()
        self.mono = time.monotonic
        self.prepared = {}                         # token -> the prepared action
        self.pending = []                          # (at, ("new"|"start", job id), usd): confirms the job directories may not show yet

    # ---- settings -------------------------------------------------------------------------------------------------

    @property
    def cfg(self):
        try:
            c = self._cfg() if callable(self._cfg) else self._cfg
        except (OSError, ValueError, ConfigError):
            raise Refusal(503, "config", "the config cannot be read") from None
        if not isinstance(c, dict):
            raise Refusal(503, "config", "the config cannot be read")
        return c

    @property
    def writer(self):
        return self.cfg.get("issue_writer") or {}

    def repos(self):
        return self.writer.get("repos") or {}

    def daily_cap(self):
        v = (self.cfg.get("chat") or {}).get("daily_cap_usd", DEFAULT_CAP_USD)
        try:
            return finite_usd(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else DEFAULT_CAP_USD       # an infinite or NaN cap is no cap: the default stands
        except ValueError:
            return DEFAULT_CAP_USD

    def key_file(self, writer, research=False, manager=False):
        """The key file a paid action is given: the writer's turns WRITER_KEY_ENV, research RESEARCH_KEY_ENV, the foreman MANAGER_KEY_ENV then WRITER_KEY_ENV, each when set, else KEY_ENV (the code key)."""
        if manager:
            return self.environ.get(MANAGER_KEY_ENV) or self.environ.get(WRITER_KEY_ENV) or self.environ.get(KEY_ENV) or None
        first = WRITER_KEY_ENV if writer else RESEARCH_KEY_ENV if research else None
        return (self.environ.get(first) if first else None) or self.environ.get(KEY_ENV) or None

    # ---- audit (11.14): one line per prepare and per confirm, the token and the text never in it --------------------------

    def audit(self, **rec):
        self.state.mkdir(parents=True, exist_ok=True)
        rec = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(self.clock())), **rec}
        with open(self.audit_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, sort_keys=True) + "\n")

    # ---- reading ----------------------------------------------------------------------------------------------------

    def read_issue(self, job_id):
        """The IssueView of an issue job, or None (not a job id, not there, not an issue job, a symlink, too large)."""
        if not UI_ID.fullmatch(job_id or ""):
            return None
        try:
            sfd = os.open(self.jobs_dir, os.O_RDONLY | os.O_DIRECTORY)
        except OSError:
            return None
        try:
            jfd = sd._open_dir(job_id, sfd)
            try:
                data = json.loads(sd._read_at(jfd, "job.json", limit=JOB_JSON_MAX))
                try:
                    raw = sd._read_at(jfd, ri.ISSUE, single=True, limit=sd.TEXT_MAX)
                except FileNotFoundError:
                    raw = None
            finally:
                os.close(jfd)
        except (OSError, ValueError):
            return None
        finally:
            os.close(sfd)
        if not isinstance(data, dict) or data.get("kind") != "issue" or not isinstance(data.get("inputs"), dict):
            return None
        return IssueView(job_id, data, raw)

    def thread(self, job_id):
        """What the chat shows of an issue job: the conversation and the issue, scrubbed, and where the writer is."""
        v = self.read_issue(job_id)
        if v is None:
            return None
        d = v.data
        out = self.spawner.outcome(job_id)
        conv = []
        for m in d.get("conversation") or []:
            if isinstance(m, dict) and isinstance(m.get("text"), str):
                conv.append({"from": "human" if m.get("from") == "human" else "writer", "text": scrub(m["text"]),
                             "questions": [scrub(q) for q in (m.get("questions") or []) if isinstance(q, str)][:10],
                             "clashes": [{"file": scrub(str(c.get("file"))), "line": c.get("line"), "why": scrub(str(c.get("why")))}
                                         for c in (m.get("clashes") or []) if isinstance(c, dict)][:10]})
        issue = None
        examples = self.cards.issue_examples(d, v.issue_raw)
        if v.issue_text is not None:          # with the examples on screen the block is not shown twice (SPEC_CHAT_CARDS 4.2): only when they show
            shown = eg.without_block(v.issue_text) if examples and examples.get("calls") else v.issue_text
            issue = {"text": scrub(shown), "sha12": v.issue_sha[:12]}
        return {"id": job_id, "state": d.get("state"), "busy": self.spawner.busy(job_id), "turn": v.turn,
                "repo": d["inputs"].get("repo_name"), "conversation": conv, "issue": issue,
                "examples": examples,
                "handoff": (d.get("handoff") or {}).get("job") if UI_ID.fullmatch(str((d.get("handoff") or {}).get("job"))) else None,
                "last_run": None if out is None else {"code": out["code"], "line": scrub(out["line"] or "")}}

    # ---- research jobs (12.4): read through directory fds, shown as text ----------------------------------------------------

    def _read_research(self, job_id, with_report):
        """(job.json dict, report) of a research job, or None. report: bytes, None (no REPORT.md) or a reason string (too large, not a
        regular file with one name, or unreadable). Everything is opened one name at a time in an already opened directory."""
        if not UI_ID.fullmatch(job_id or ""):
            return None
        try:
            sfd = os.open(self.jobs_dir, os.O_RDONLY | os.O_DIRECTORY)
        except OSError:
            return None
        try:
            jfd = sd._open_dir(job_id, sfd)
            try:
                data = json.loads(sd._read_at(jfd, "job.json", limit=JOB_JSON_MAX))
                report = None
                if with_report and isinstance(data, dict) and data.get("kind") == "research":
                    try:
                        report = sd._read_at(jfd, "REPORT.md", single=True, limit=REPORT_MAX)
                    except FileNotFoundError:
                        report = None
                    except OSError:
                        report = "terlalu besar atau bukan berkas biasa: baca di terminal"
                spent = self._spent(jfd, job_id, data) if with_report and isinstance(data, dict) else None
            finally:
                os.close(jfd)
        except (OSError, ValueError):
            return None
        finally:
            os.close(sfd)
        if not isinstance(data, dict) or data.get("kind") != "research" or not isinstance(data.get("inputs"), dict):
            return None
        return data, report, spent

    @staticmethod
    def _spent(jfd, job_id, data):
        """USD the job's runs have spent, from their ledgers read by fd (no symlink, each at most JOB_JSON_MAX), or None when any of
        them cannot be read: an unknown cost is shown as unknown, never as 0."""
        stages = data.get("stages")
        if not isinstance(stages, dict) or not stages:
            return 0.0
        try:
            rfd = sd._open_dir("runs", jfd)
        except OSError:
            return None
        try:
            total = 0
            for name in sorted(stages):
                if not isinstance(name, str) or not sd.STAGE.match(name):
                    return None
                try:
                    run = sd._open_dir(f"{job_id}-{name}", rfd)
                except FileNotFoundError:
                    continue
                except OSError:
                    return None
                try:
                    try:
                        text = sd._read_at(run, "events.jsonl", limit=JOB_JSON_MAX).decode("utf-8", "replace")
                    except FileNotFoundError:
                        continue
                    total += sd.ledger_nano(parse_lines(text))
                finally:
                    os.close(run)
            return total / 1e9
        except (OSError, ValueError, KeyError, TypeError):
            return None
        finally:
            os.close(rfd)

    def research_thread(self, job_id):
        """What the chat shows of a research job (12.4, 12.10): state, cost, whether e1 checked it (from job.json), the report as
        scrubbed text under the harness's own banner. Before the job exists: starting or refused, from the spawner."""
        got = self._read_research(job_id, True)
        if got is None:
            if not UI_ID.fullmatch(job_id or "") or os.path.lexists(self.jobs_dir / job_id):
                return None                                # a directory that is not a readable research job is no "starting"
            if self.spawner.busy(job_id):
                return {"id": job_id, "state": "starting", "busy": True}
            out = self.spawner.outcome(job_id)
            if out is None:
                return None
            return {"id": job_id, "state": "refused", "busy": False, "line": scrub(out["line"] or "")}
        d, raw, spent = got
        state = d.get("state")
        busy = self.spawner.busy(job_id)
        e1 = (d.get("stages") or {}).get("e1") if isinstance(d.get("stages"), dict) else None
        e1 = e1 if isinstance(e1, dict) else {}
        counts = e1.get("counts") if isinstance(e1.get("counts"), dict) else {}
        report = None
        if isinstance(raw, str):
            report = {"withheld": raw}
        elif raw is not None:
            try:
                text = scrub(raw.decode("utf-8"))
            except UnicodeDecodeError:
                text = "[withheld by the harness: not valid UTF-8]"
            if text.startswith("[withheld by the harness"):
                report = {"withheld": f"{text} Baca di terminal: argus status {job_id}"}
            else:
                report = {"text": text, "cut": bool(CUT_MARK.search(text))}
        checked = state == rr.REPORT_READY and e1.get("status") == "CHECKED"
        q = d["inputs"].get("question")
        out = self.spawner.outcome(job_id)
        return {"id": job_id, "state": state, "busy": busy, "question": scrub(q)[:QUESTION_MAX] if isinstance(q, str) else "",
                "cap_usd": d.get("max_usd") if isinstance(d.get("max_usd"), (int, float)) and not isinstance(d.get("max_usd"), bool) else None, "spent_usd": spent,
                "checked": checked, "counts": {k: v for k, v in counts.items() if isinstance(v, int) and not isinstance(v, bool)},
                "stalled": state in rr.RUNNING and not busy, "banner": BANNER, "report": report,
                "last_run": None if out is None else {"code": out["code"], "line": scrub(out["line"] or "")}}

    # ---- project research jobs (SPEC_PROJECT_RESEARCH_PR3 Rev 1): job.json and report.json through directory fds, every text field scrubbed on its own ------------

    def _read_pread(self, job_id, with_report=True):
        """(job.json dict, report) of a project research job, or None. report: a dict (report.json), None (no report yet) or a reason string (too large, not a
        regular file with one name, not JSON). One name at a time in an already opened directory, as for research."""
        if not UI_ID.fullmatch(job_id or ""):
            return None
        try:
            sfd = os.open(self.jobs_dir, os.O_RDONLY | os.O_DIRECTORY)
        except OSError:
            return None
        try:
            jfd = sd._open_dir(job_id, sfd)
            try:
                data = json.loads(sd._read_at(jfd, "job.json", limit=JOB_JSON_MAX))
                report = None
                if with_report and isinstance(data, dict) and data.get("kind") == "project_research" and data.get("state") == ppr.REPORT_READY:
                    try:
                        report = json.loads(sd._read_at(jfd, "report.json", single=True, limit=REPORT_MAX))
                    except FileNotFoundError:
                        report = None
                    except (OSError, ValueError):
                        report = "terlalu besar atau bukan berkas biasa: baca di terminal"
                spent = self._spent(jfd, job_id, data) if with_report and isinstance(data, dict) else None
            finally:
                os.close(jfd)
        except (OSError, ValueError):
            return None
        finally:
            os.close(sfd)
        if not isinstance(data, dict) or data.get("kind") != "project_research" or not isinstance(data.get("inputs"), dict):
            return None
        return data, report, spent

    @staticmethod
    def _text_field(v, hi):
        return scrub(v)[:hi] if isinstance(v, str) else ""

    @staticmethod
    def _int_field(v):
        return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 10**9 else None

    def project_research_thread(self, job_id):
        """What the chat shows of a project research job: state, money, and for a finished one the report as text, each field scrubbed on its own (one key-like quote
        shows as withheld, the rest of the report stays). Before the job exists: starting or refused, from the spawner."""
        got = self._read_pread(job_id)
        if got is None:
            if not UI_ID.fullmatch(job_id or "") or os.path.lexists(self.jobs_dir / job_id):
                return None
            if self.spawner.busy(job_id):
                return {"id": job_id, "state": "starting", "busy": True}
            out = self.spawner.outcome(job_id)
            if out is None or out.get("action") != "pread":
                return None
            return {"id": job_id, "state": "refused", "busy": False, "line": scrub(out["line"] or "")}
        d, raw, spent = got
        i = d["inputs"]
        snap = d.get("snapshot") if isinstance(d.get("snapshot"), dict) else {}
        counts = snap.get("counts") if isinstance(snap.get("counts"), dict) else {}
        report = None
        if isinstance(raw, str):
            report = {"withheld": raw}
        elif raw is not None and not isinstance(raw, dict):
            report = {"withheld": "bukan berkas laporan yang dikenal: baca di terminal"}
        elif isinstance(raw, dict):
            fs = []
            for f in (raw.get("findings") if isinstance(raw.get("findings"), list) else [])[:PREAD_FINDINGS_MAX]:
                if isinstance(f, dict):
                    fs.append({"file": self._text_field(f.get("file"), 200), "start_line": self._int_field(f.get("start_line")), "end_line": self._int_field(f.get("end_line")),
                               "quote": self._text_field(f.get("quote"), 600), "note": self._text_field(f.get("note"), 300)})
            report = {"answer": self._text_field(raw.get("answer"), 3000), "findings": fs,
                      "unknown": [self._text_field(u, 200) for u in (raw.get("unknown") if isinstance(raw.get("unknown"), list) else [])[:5]],
                      "dropped": self._int_field(raw.get("dropped")), "narrowed": self._int_field(raw.get("narrowed")), "salvaged": self._int_field(raw.get("salvaged")), "files_read": self._int_field(raw.get("files_read")),
                      "summary": self._text_field(raw.get("summary"), 1300) if isinstance(raw.get("summary"), str) and raw.get("summary").strip() else None,
                      "summary_missing": [self._text_field(x, 80) for x in raw["summary_missing"][:12]] if isinstance(raw.get("summary_missing"), list) else None}
        try:                                                       # an unreadable config.yaml must not crash a read: the button is off then
            pr_ok = d.get("state") == ppr.REPORT_READY and (i.get("repo_name") in ((self.cfg.get("issue_writer") or {}).get("repos") or {}) or i.get("repo_name") in k2.text_only_repos(self.cfg))
        except (Refusal, AttributeError, TypeError):
            pr_ok = False
        out = self.spawner.outcome(job_id)
        return {"id": job_id, "state": d.get("state"), "busy": self.spawner.busy(job_id), "repo": self._text_field(i.get("repo_name"), 80), "ref": self._text_field(i.get("ref"), 100),
                "commit": self._text_field(i.get("commit"), 64), "question": self._text_field(i.get("question"), QUESTION_MAX),
                "cap_usd": d.get("max_usd") if isinstance(d.get("max_usd"), (int, float)) and not isinstance(d.get("max_usd"), bool) else None, "spent_usd": spent,
                "counts": {k: v for k, v in counts.items() if isinstance(v, int) and not isinstance(v, bool)}, "banner": PBANNER, "report": report,
                "prd_ok": bool(pr_ok), "last_run": None if out is None else {"code": out["code"], "line": scrub(out["line"] or "")}}

    def pread_list(self):
        """The project research jobs, newest first, for the chat's list (no report text, no money): id, state, project, the first line of the question; and the projects the
        reader may read, for the form. Same bounds as the research list."""
        out, scanned = [], 0
        try:
            names = sorted((n for n in os.listdir(self.jobs_dir) if UI_ID.fullmatch(n)), reverse=True)
        except OSError:
            names = []
        for n in names:
            if scanned >= RESEARCH_SCAN_MAX or len(out) >= RESEARCH_LIST_MAX:
                break
            scanned += 1
            got = self._read_pread(n, False)
            if got is None:
                continue
            d = got[0]
            q = d["inputs"].get("question")
            first = scrub(q.strip().splitlines()[0])[:80] if isinstance(q, str) and q.strip() else n
            out.append({"id": n, "state": d.get("state"), "title": first, "repo": self._text_field(d["inputs"].get("repo_name"), 80), "busy": self.spawner.busy(n)})
        try:
            repos = sorted(str(r) for r in ppr.repos(self.cfg))
        except (Refusal, AttributeError, TypeError, rj.Refused):
            repos = []
        return {"pread": out, "repos": repos}

    def research_list(self):
        out, scanned = [], 0
        try:
            names = sorted((n for n in os.listdir(self.jobs_dir) if UI_ID.fullmatch(n)), reverse=True)
        except OSError:
            return {"research": []}
        for n in names:
            if scanned >= RESEARCH_SCAN_MAX or len(out) >= RESEARCH_LIST_MAX:
                break
            scanned += 1
            got = self._read_research(n, False)
            if got is None:
                continue
            d = got[0]
            q = d["inputs"].get("question")
            first = scrub(q.strip().splitlines()[0][:80]) if isinstance(q, str) and q.strip() else n
            out.append({"id": n, "state": d.get("state"), "title": first,
                        "busy": self.spawner.busy(n)})
        return {"research": out}

    def _repo_names(self):
        try:
            return sorted(str(r) for r in ((self.cfg.get("issue_writer") or {}).get("repos") or {}))
        except Refusal:
            return []                                  # an unreadable config offers no repository, it does not break the page

    def _prd_repo_names(self):
        """The repositories the PRD form offers: the writers' own and the text-only ones (SPEC_K2_STEP1 R5). The issue form keeps `repos`: nothing there may name Argus."""
        names = set(self._repo_names())
        try:
            names |= set(k2.text_only_repos(self.cfg))
        except Refusal:
            pass
        return sorted(names)

    def issues(self):
        out = []
        try:
            names = sorted((n for n in os.listdir(self.jobs_dir) if UI_ID.fullmatch(n)), reverse=True)[:200]
        except OSError:
            return {"issues": [], "repos": [], "prd_repos": []}
        for n in names:
            v = self.read_issue(n)
            if v is None:
                continue
            conv = v.data.get("conversation") or []
            first = next((m.get("text") for m in conv if isinstance(m, dict) and m.get("from") == "human"), "") or ""
            out.append({"id": n, "state": v.data.get("state"), "repo": v.data["inputs"].get("repo_name"),
                        "title": scrub(first.strip().splitlines()[0][:80]) if first.strip() else n})
        return {"issues": out, "repos": self._repo_names(), "prd_repos": self._prd_repo_names()}

    # ---- the card ---------------------------------------------------------------------------------------------------

    def _need_key(self, writer, research=False, manager=False):
        if self.key_file(writer, research, manager) is None:
            first = MANAGER_KEY_ENV if manager else WRITER_KEY_ENV if writer else RESEARCH_KEY_ENV if research else None
            raise Refusal(409, "key", f"{first} (or {KEY_ENV}) is not set for the service" if first else f"{KEY_ENV} is not set for the service")

    @staticmethod
    def runs_code(cfg, environment):
        """SPEC_EXAMPLE_GATE 4(1), D5: the writer's turn is no longer read-only where the environment runs examples; the card says so."""
        if not has_runner(cfg, environment):
            return {}
        return {"runs_code": "kode contoh buatan model dijalankan di sandbox (tanpa jaringan, repo hanya-baca); giliran ini tidak lagi hanya-baca"}

    def build(self, action, params):
        """(card, argv builder inputs) for an action, from live data; Refusal when it cannot be run."""
        if action not in ACTIONS:
            raise Refusal(404, "path", "no such action")
        if {"title", "topic"} & set(params) and action != "manager_new":
            raise Refusal(400, "form", "only a foreman session takes a title or a topic")
        if "note" in params and action != "draft_redraft":
            raise Refusal(400, "form", "only a redraft takes a note")
        if "allow" in params and action != "code_apply":
            raise Refusal(400, "form", "only an install takes a list of examples to allow")
        if SOURCE_KEYS & set(params) and action not in ("research_new", "prd_new", "issue_new", "project_research_new"):
            raise Refusal(400, "form", "only a research, project question, PRD or issue form can start from the foreman's proposal")
        if action in ("job_reject", "job_abandon"):
            return self.build_job(action, params)                # no config, no exposure: a broken config.yaml must not stop a reject (13.7 item 5)
        cfg = self.cfg
        if action in ("research_new", "prd_new"):
            src, params = self.manager_source(action, params)
            card, rp = self.build_research(cfg, params) if action == "research_new" else self.build_prd(cfg, params)
            return with_source(card, src), rp
        if action == "project_research_new":
            src, params = self.manager_source(action, params)         # before the builder: it refuses any key but the repo and the question
            card, rp = self.build_project_research(cfg, params)
            return with_source(card, src), rp
        if action == "manager_new":
            return self.build_manager(cfg, params)
        if action == "prd_approve":
            return self.plans.build_approve(params)
        if action == "queue_go":
            return self.plans.build_go(params)
        if action == "plan_accept":
            return self.accept.build(params)
        if action == "queue_step":
            return self.steps.build_step(params)
        if action == "draft_approve":
            return self.steps.build_approve(params)
        if action == "draft_redraft":
            return self.steps.build_redraft(params)
        if action == "job_approve":                           # SPEC_CHAT_JOB_APPROVE: a standalone code job's draft; not through build_job (that path skips the config on purpose)
            return self.steps.build_job_approve(params)
        if action == "prd_reply":
            return self.apply_reply.build_prd_reply(params)
        if action == "patch_read_run":
            return self.apply_reply.build_read(params)
        if action == "examples_read_run":
            return self.apply_reply.build_examples_read(params)
        if action == "examples_accept":
            return self.apply_reply.build_examples_accept(params)
        if action == "code_apply":
            return self.apply_reply.build_apply(params)
        w = cfg.get("issue_writer") or {}
        if not w:
            raise Refusal(409, "config", "the config has no issue writer")
        repos = w.get("repos") or {}
        turn_cap = float((w.get("turn") or {}).get("cap_usd") or 0)
        if action == "issue_new":
            repo, text = params.get("repo"), normalize(params.get("message") or "")
            if repo not in repos:
                raise Refusal(400, "form", "that repository is not one the writer reads")
            why = ri.message_problem(cfg, text, first=True)
            if why:
                raise Refusal(400, "form", why)
            self._need_key(True)
            src, _rest = self.manager_source(action, params)           # SPEC_FOREMAN_ISSUE_PREPARE: after the form's own checks; None for a form the person typed
            card = {"action": action, "title": "Ask the writer", "repo": repo,
                    "environment": repos[repo].get("environment"), "message": text,
                    "turn_cap_usd": turn_cap, "job_cap_usd": float(w.get("max_usd") or 0),
                    **self.runs_code(cfg, repos[repo].get("environment"))}
            if src:
                card = with_source(card, src)
            return card, {"repo": repo, "message": text}
        v = self.read_issue(params.get("job"))
        if v is None:
            raise Refusal(404, "path", "no such issue job")
        state, busy = v.data.get("state"), self.spawner.busy(v.id)
        base = {"action": action, "job": v.id, "repo": v.data["inputs"].get("repo_name"), "state": state, "turn": v.turn,
                "sha12": (v.issue_sha or "")[:12]}
        if busy:
            raise Refusal(409, "busy", "the writer is still working on this job")
        if action == "issue_reply":
            text = normalize(params.get("message") or "")
            if state not in ri.REPLYABLE:
                raise Refusal(409, "state", f"job {v.id} is {state}: it cannot take a reply")
            why = ri.message_problem(cfg, text, first=False)
            if why:
                raise Refusal(400, "form", why)
            self._need_key(True)
            return ({**base, "title": "Reply to the writer", "message": text, "turn_cap_usd": turn_cap,
                     "counted": self.created_from_ui_in_window(v), **self.runs_code(cfg, v.data["inputs"].get("environment"))},
                    {"job": v.id, "message": text})
        if action == "issue_start":
            if state != ri.AWAITING_HUMAN or v.issue_text is None:
                raise Refusal(409, "state", f"job {v.id} is {state}: an issue is started when the writer waits for the human")
            self._need_key(False)
            if scrub(v.issue_text) != v.issue_text:
                raise Refusal(409, "issue", "the issue holds text the card cannot show as it is (a key-like string or invisible "
                                            "characters): read it and start it from the terminal")
            i = v.data["inputs"]
            first = v.issue_text.strip().splitlines()[0] if v.issue_text.strip() else ""
            return ({**base, "title": "Start a code job", "issue_title": scrub(first), "issue_text": scrub(v.issue_text),
                     "commit": str(i.get("commit"))[:12], "environment": i.get("environment"),
                     "job_cap_usd": float(w.get("code_max_usd") or 0)}, {"job": v.id, "sha": v.issue_sha[:12]})
        reason = (params.get("reason") or "").strip(" ")
        why = reason_problem(reason, required=False)
        if why:
            raise Refusal(400, "form", why)
        if state in (rj.ABANDONED, ri.HANDED_OFF, ri.WRITING):
            raise Refusal(409, "state", f"job {v.id} is {state}: it cannot be discarded now")
        return {**base, "title": "Discard the issue", "reason": reason}, {"job": v.id, "reason": reason}

    # ---- reject and abandon of a job (13): the control service's rules, in the chat's two steps ----------------------------------

    @staticmethod
    def _stage_usd(data):
        """The money a job's stages record in job.json, with no ledger read (the list's cost, 13.7 item 9); None when it is not readable."""
        stages = data.get("stages")
        if not isinstance(stages, dict):
            return None
        total = 0.0
        for st in stages.values():
            u = st.get("usd") if isinstance(st, dict) else None
            if isinstance(u, (int, float)) and not isinstance(u, bool):
                total += u
        return total

    def _read_data(self, job_id, ledgers=True):
        """(job.json dict, spent USD or None) of any job, through directory fds, or None (not an id, not there, not an object).
        ledgers=False: the cost is the stages' own usd of job.json and no ledger is opened."""
        if not UI_ID.fullmatch(job_id or ""):
            return None
        try:
            sfd = os.open(self.jobs_dir, os.O_RDONLY | os.O_DIRECTORY)
        except OSError:
            return None
        try:
            jfd = sd._open_dir(job_id, sfd)
            try:
                data = json.loads(sd._read_at(jfd, "job.json", limit=JOB_JSON_MAX))
                spent = (self._spent(jfd, job_id, data) if ledgers else self._stage_usd(data)) if isinstance(data, dict) else None
            finally:
                os.close(jfd)
        except (OSError, ValueError):
            return None
        finally:
            os.close(sfd)
        return (data, spent) if isinstance(data, dict) else None

    RUN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}")

    def _sha(self, job_id, data=None):
        """The sha12 of the job's last draft, "" when it has none, read through directory fds (13.7 item 9: no symlink at any step). Anything
        that goes wrong reading it is a refusal, never "no draft". Same pick and same hash as the control service's draft_sha12."""
        bad = Refusal(409, "draft", "the draft cannot be read")
        try:
            if data is None:
                got = self._read_data(job_id, ledgers=False)
                if got is None:
                    raise bad
                data = got[0]
            drafts = [st for st in data["stages"].values() if st["kind"] == "draft" and st.get("status") == "DRAFTED"]
            if not drafts:
                return ""
            run = drafts[-1]["run_id"]
            if not isinstance(run, str) or not self.RUN_NAME.fullmatch(run):
                raise bad
            sfd = os.open(self.jobs_dir, os.O_RDONLY | os.O_DIRECTORY)
            try:
                jfd = sd._open_dir(job_id, sfd)
                try:
                    rfd = sd._open_dir("runs", jfd)
                    try:
                        dfd = sd._open_dir(run, rfd)
                        try:
                            raw = sd._read_at(dfd, "draft.json", limit=JOB_JSON_MAX)
                        finally:
                            os.close(dfd)
                    finally:
                        os.close(rfd)
                finally:
                    os.close(jfd)
            finally:
                os.close(sfd)
            return rj.draft_sha_of(json.loads(raw))[:12]
        except Refusal:
            raise
        except Exception:
            raise bad from None

    def build_job(self, action, params):
        if set(params) - {"job", "sha", "reason"}:
            raise Refusal(400, "form", "a decision takes the job, the draft sha and the reason")
        job_id, sha = params.get("job"), params.get("sha")
        if not isinstance(job_id, str) or not UI_ID.fullmatch(job_id):
            raise Refusal(404, "path", "no such job")
        if not isinstance(sha, str) or not (sha == "" or SHA12.fullmatch(sha)):
            raise Refusal(400, "form", "the draft sha must be given: 12 hex characters, or empty when the card showed none")
        got = self._read_data(job_id)
        if got is None:
            raise Refusal(404, "path", "no such job")
        data, spent = got
        kind, state = data.get("kind"), data.get("state")
        if kind == "issue":
            raise Refusal(409, "kind", "an issue job is decided on the issue page")
        verb = "reject" if action == "job_reject" else "abandon"
        if verb not in allowed(state):
            raise Refusal(409, "state", f"job {job_id} is {state}: it cannot be {verb}ed now")
        if self.spawner.busy(job_id):
            raise Refusal(409, "busy", "a run of this service is still working on this job")
        live = self._sha(job_id, data)
        if sha != live:
            raise Refusal(409, "draft", "the draft changed since you read it: open the job again")
        reason = (params.get("reason") or "").strip(" ")
        why = reason_problem(reason, required=verb == "reject")
        if why:
            raise Refusal(400, "form", why)
        title = self._title(data)
        cap = data.get("max_usd")
        card = {"action": action, "title": "Reject the draft" if verb == "reject" else "Abandon the job", "job": job_id,
                "kind": kind if isinstance(kind, str) else None, "state": state, "sha12": live or None,
                "job_title": scrub(title) if isinstance(title, str) else None, "reason": reason,
                "spent_usd": None if spent is None else round(spent, 2),
                "cap_usd": cap if isinstance(cap, (int, float)) and not isinstance(cap, bool) else None}
        return card, {"job": job_id, "sha": live, "reason": reason, "verb": verb}

    @staticmethod
    def _title(data):
        try:
            return sd.job_title(data) if isinstance(data.get("kind"), str) else None
        except Exception:
            return None                                   # a title is a convenience: a malformed record must not break the list

    def _can_approve(self, data, state, job_id):
        """The Approve button of a Decisions row (SPEC_CHAT_JOB_APPROVE): a code job waiting for its draft's approval that is not an item of any queue. A cheap look only: prepare
        makes every refusal and says why. Never raises (a row that cannot be judged has no button)."""
        try:
            if data.get("kind") != "code" or state != rj.AWAITING_APPROVAL or self.spawner.busy(job_id):
                return False
            from router import examples_read as er
            res = er.chain(SimpleNamespace(id=job_id, data=data), self.jobs_dir, self.cards.queues_dir)
            return res.get("standalone") is True
        except Exception:
            return False

    def decision_row(self, job_id, data, spent):
        state = data.get("state")
        try:
            sha, why = self._sha(job_id, data), None
        except Refusal as r:
            sha, why = "", r.why
        title = self._title(data)
        cap = data.get("max_usd")
        return {"id": job_id, "kind": data.get("kind") if isinstance(data.get("kind"), str) else None, "state": state,
                "title": scrub(title) if isinstance(title, str) else None, "sha12": sha or None, "draft_problem": why,
                "spent_usd": spent, "busy": self.spawner.busy(job_id),
                "cap_usd": cap if isinstance(cap, (int, float)) and not isinstance(cap, bool) else None,
                "allowed": [] if why else allowed(state) + (["approve"] if self._can_approve(data, state, job_id) else [])}

    def decisions(self):
        """Jobs waiting for a decision (state in REJECTABLE, any kind): at most 200 directories looked at, 50 rows (13.7 item 9), no ledger
        opened; a record that cannot be shown is counted in `skipped`, it never breaks the list."""
        rows, scanned, skipped = [], 0, 0
        try:
            names = sorted((n for n in os.listdir(self.jobs_dir) if UI_ID.fullmatch(n)), reverse=True)
        except OSError:
            return {"decisions": [], "capped": False, "skipped": 0}
        for n in names:
            if scanned >= RESEARCH_SCAN_MAX or len(rows) >= RESEARCH_LIST_MAX:
                return {"decisions": rows, "capped": True, "skipped": skipped}
            scanned += 1
            got = self._read_data(n, ledgers=False)
            try:
                if got is not None and got[0].get("state") in REJECTABLE and got[0].get("kind") != "issue":
                    rows.append(self.decision_row(n, *got))
            except Exception:
                skipped += 1
        return {"decisions": rows, "capped": False, "skipped": skipped}

    # ---- the daily cap, for the Cost tab (SPEC_CHAT_UI3C) -----------------------------------------------------------------------------

    def budget_status(self):
        """The daily and monthly meters of actual spend (SPEC_BUDGET_V2 part 1): {"off": true} when chat.budget is absent or unusable, else the snapshot. Gates nothing."""
        try:
            lim = bg.settings(self.cfg)
        except bg.BudgetConfigError as e:
            return {"off": True, "problem": str(e)}
        except (KeyError, TypeError, AttributeError, ConfigError):
            return {"off": True, "problem": "the configuration cannot be read"}
        if lim is None:
            return {"off": True}
        return self.budget.snapshot(lim)

    def cap_status(self):
        """{cap_usd, booked_usd, unknown}: the daily cap and the exposure the cap counts (the full limit of every job a UI action started in the last 24 hours, not what
        they spent). The same numbers `check_cap` uses. Never raises: when the exposure cannot be computed, `booked_usd` is null and `unknown` is true (never 0). Kept WAIT_TTL_S seconds."""
        now = self.mono()
        cached = self._cap_cache
        if cached is not None and now - cached[0] < WAIT_TTL_S:
            return cached[1]
        try:
            cap = self.daily_cap()
            try:
                booked, unknown = round(float(self.exposure()), 6), False
            except Exception:
                booked, unknown = None, True
            if not (isinstance(cap, float) and math.isfinite(cap)) or (booked is not None and not math.isfinite(booked)):
                out = {"cap_usd": None, "booked_usd": None, "unknown": True}          # an infinite or NaN number cannot be written as JSON and is no number to show
            else:
                out = {"cap_usd": cap, "booked_usd": booked, "unknown": unknown}
        except Exception:
            out = {"cap_usd": None, "booked_usd": None, "unknown": True}
        self._cap_cache = (now, out)
        return out

    # ---- what waits for the person (SPEC_CHAT_UI3B 1) --------------------------------------------------------------------

    def waiting(self):
        """{waiting, scanned, skipped, capped, cap_unknown}: the buttons the builders offer now (the plan's, the queue's money, a step, a draft), from the same
        `plans.state` and `steps.state` the cards use. Display only: prepare and confirm rebuild and re-check everything. Bounded: WAIT_SCAN_MAX candidates,
        WAIT_BUDGET_S seconds, the exposure computed once, the answer kept WAIT_TTL_S seconds. No reason text and no path is ever copied into a row.
        Never raises: whatever the files hold, the answer says it may be incomplete."""
        t0 = self.mono()
        cached = self._waiting_cache
        if cached is not None and t0 - cached[0] < WAIT_TTL_S:
            return cached[1]
        try:
            out = self._waiting_scan(t0)
        except Exception:
            out = {"waiting": [], "scanned": 0, "skipped": 0, "capped": True, "cap_unknown": False}
        finally:
            self._exposure_once = None
        self._waiting_cache = (t0, out)
        return out

    @staticmethod
    def _id_time(row_id):
        """The time written in a job or queue id as digits (j20261121_150231_cbce, q20261125T074538Z-310a), for one order over both; a forged created_at cannot move a row."""
        return re.sub(r"\D", "", str(row_id)[1:16])

    def _waiting_scan(self, t0):
        rows, skipped = [], 0
        qrows, qtrunc = self.cards._queue_rows()
        listing = self.cards.listing(queue_rows=(qrows, qtrunc))
        capped = not listing.get("rows") and bool(listing.get("truncated"))       # `listing` never raises: an unreadable directory comes back as no rows and truncated. The newest rows are looked at; older ones are weeks old and not a reason to warn.
        blocked = {r.get("prd_job") for r in qrows if r.get("prd_job") and r.get("state") in ("WAITING", "STOPPED", "DONE")}   # the plan is already a running or finished queue: no button to offer
        cands = [("plan", r) for r in listing.get("rows") or [] if r.get("kind") == "prd" and r.get("state") == AWAITING_HUMAN and r.get("id") not in blocked
                 and not r.get("text_only")]                                         # SPEC_K2_STEP1 R4: a PRD about Argus never waits for a plan decision
        cands += [("queue", r) for r in qrows if r.get("state") == "WAITING"]
        cands.sort(key=lambda c: self._id_time(c[1].get("id")), reverse=True)
        if len(cands) > WAIT_SCAN_MAX:
            cands, capped = cands[:WAIT_SCAN_MAX], True
        cap_unknown = False
        try:
            self._exposure_once = ("ok", self._exposure_scan())
        except Exception as e:                          # a Refusal, or a file the scan could not take (a RecursionError is not a ValueError): the exposure is unknown
            self._exposure_once = ("err", e if isinstance(e, Refusal) else Refusal(503, "cap", "the daily exposure cannot be computed"))
            cap_unknown = True
        for kind, r in cands:
            if self.mono() - t0 > WAIT_BUDGET_S:
                capped = True
                break
            try:
                if kind == "plan":
                    st = self.plans.state(r["id"])
                    job, item = None, None
                else:
                    st = self.steps.state(r["id"], with_job=True)
                    job, item = st.get("job"), st.get("item")
                action = st.get("action")
                if action not in WAITING_ACTIONS:
                    continue
                rows.append({"action": action, "card": "plan" if kind == "plan" else "queue", "id": r["id"], "job": job if isinstance(job, str) and UI_ID.fullmatch(job) else None,
                             "repo": r.get("repo") if isinstance(r.get("repo"), str) else None, "title": r.get("title") if isinstance(r.get("title"), str) else None,
                             "item": item if isinstance(item, int) and not isinstance(item, bool) else None})
            except Exception:
                skipped += 1
        return {"waiting": rows, "scanned": len(cands), "skipped": skipped, "capped": capped, "cap_unknown": cap_unknown}

    def decision(self, job_id):
        """One job for the Decide link: its row with what it allows; an issue job is only named, the page opens its thread."""
        got = self._read_data(job_id)
        if got is None:
            return None
        if got[0].get("kind") in ("issue", "prd", "manager"):          # a prd job is read only here: the writer's turns are started from the PRD form, its plan card is the Kartu tab (SPEC_PRD_WRITER D5, opened 2026-11-21)
            return {"id": job_id, "kind": got[0]["kind"], "state": got[0].get("state")}
        return self.decision_row(job_id, *got)

    def build_prd(self, cfg, params):
        """(card, run params) of a new PRD job typed by the human (SPEC_CHAT_MANAGER 13.8): exactly {repo, message}; the repo is one the
        writer reads; the text under the PRD writer's own limits and no key-like or invisible text; the facts from the one function the
        terminal's go-live screen reads (pj.screen_facts). No commit is shown: prepare runs no subprocess (11.10), the job freezes HEAD."""
        if set(params) - {"repo", "message"}:
            raise Refusal(400, "form", "a PRD job takes a repository and a message and nothing else")
        repo, text = params.get("repo"), normalize(params.get("message") or "")
        repos = (cfg.get("issue_writer") or {}).get("repos") or {}
        if repo in k2.text_only_repos(cfg):
            if repo in repos:                      # load_config refuses this; a config that got here anyway is no PRD form's business: the CLI would decide differently from this card
                raise Refusal(409, "config", "that repository is listed both as text only and as one the writers may change; the configuration is not valid")
            return self._build_prd_text_only(cfg, repo, text)
        if repo not in repos:
            raise Refusal(400, "form", "that repository is not one the writer reads")
        try:
            why = pj.message_problem(cfg, text, first=True)
            if why is None and scrub(text) != text:
                why = "the message holds a key-like string or invisible characters"
            if why:
                raise Refusal(400, "form", why)
            cap = float(pj._settings(cfg)["max_usd"])
            pj._preflight(cfg, cap)
            f = pj.screen_facts(cfg, repos[repo].get("environment"))
            path = ri.repo_of(cfg, repo)[0]
        except rj.Refused as e:
            raise Refusal(409, "config", strip_refused(str(e))) from None
        except (KeyError, TypeError, ValueError, AttributeError, ConfigError):
            raise Refusal(409, "config", "the PRD writer's configuration is not complete") from None
        other = self.plans.unfinished_on(path)             # the CLI refuses this too (queue.validate_new), but only after the page said "started": say it here, with the way out
        if other:
            raise Refusal(409, "queue", f"queue {other} on this repository is not finished: finish it or close it (`argus queue close {other} --note ...`) before a new PRD can be asked for")
        self._need_key(True)
        card = {"action": "prd_new", "title": "Ask the PRD writer", "repo": repo, "environment": repos[repo].get("environment"),
                "message": text, "commit": "HEAD when the job is created", "model": f["model"], "turn_cap_usd": f["turn_cap"],
                "job_cap_usd": cap,
                **({"runs_code": self.runs_code(cfg, repos[repo].get("environment"))["runs_code"]} if f["has_runner"] else {}),
                "data_sent": "the repository's files and this conversation go to the model provider; do not put secrets in the message"}
        return card, {"repo": repo, "message": text}

    def _build_prd_text_only(self, cfg, repo, text):
        """(card, run params) of a PRD about a text-only repository (SPEC_K2_STEP1 Rev 1 R3): the card is the F67 card of a project question (commit of the configured ref, counts,
        what is left out, the copy's digest, the screening rules) with the PRD writer's caps. The confirm rebuilds it and compares digests; the CLI binds the commit and the rules
        (`--commit`, `--rules-sha`) and plans again with the key registered. Nothing here can make a queue: the card says so."""
        try:
            why = pj.message_problem(cfg, text, first=True)
            if why is None and scrub(text) != text:
                why = "the message holds a key-like string or invisible characters"
            if why:
                raise Refusal(400, "form", why)
            cap = float(pj._settings(cfg)["max_usd"])
            pj._preflight(cfg, cap)
            path, ref = pj._text_only_repo(cfg, repo)
            model = cfg["roles"][pj._settings(cfg)["role"]]["model"]
            turn_cap = float(pj._settings(cfg)["turn"]["cap_usd"])
        except rj.Refused as e:
            raise Refusal(409, "config", strip_refused(str(e))) from None
        except (KeyError, TypeError, ValueError, AttributeError, ConfigError):
            raise Refusal(409, "config", "the PRD writer's configuration is not complete") from None
        self._need_key(True)
        try:
            sha = ppr.resolve_commit(path, ref)
            plan = sp.plan_snapshot(path, sha)
            branch = ppr.branch_of(path, ref)
        except (intake.IntakeError, OSError, ValueError) as e:
            raise Refusal(409, "project", scrub(str(e))[:200]) from None
        counts = plan.counts()
        held = sum(v for k, v in counts.items() if k != "kept")
        card = {"action": "prd_new", "title": "Ask the PRD writer (text only)", "text_only": True, "repo": repo, "ref": ref, "branch": branch, "commit": sha, "counts": counts,
                "withheld": [scrub(n)[:200] for n in (*plan.withheld_name, *plan.withheld_content)[:20]], "snapshot_sha256": plan.snapshot_sha256, "rules_sha": plan.rules_sha,
                "message": text, "model": model, "turn_cap_usd": turn_cap, "job_cap_usd": cap,
                "data_sent": f"the files of a read-only copy ({counts['kept']} files, {held} left out) and this conversation go to {ppr._provider(cfg, model)}; do not put secrets in the message. "
                             "Text only: this PRD is about Argus itself, so no queue, no code job and no install can come from it; Claude builds it through Atha"}
        return card, {"repo": repo, "message": text, "commit": sha, "rules_sha": plan.rules_sha}

    def manager_source(self, action, params):
        """(source, params without the source fields): source is None for a form the human typed. A form filled from a proposal names the session and the
        turn; both must be there and must be a foreman turn that proposed something (the card then says so, and the digest and the audit carry it).
        Nothing from the proposal is trusted: the text, repo and route are the form's own and go through the action's own checks; `why` never reaches the card."""
        got = {k: params[k] for k in SOURCE_KEYS if k in params}
        rest = {k: v for k, v in params.items() if k not in SOURCE_KEYS}
        if not got:
            return None, rest
        auto = got.pop("auto", None)
        job, turn = got.get("source_job"), got.get("source_turn")
        if not isinstance(job, str) or not isinstance(turn, str) or not re.fullmatch(r"0|[1-9][0-9]{0,2}", turn):
            raise Refusal(400, "form", "a form filled from the foreman names the session and the turn, and nothing else")
        d = self._read_data(job, ledgers=False)
        conv = d[0].get("conversation") if d is not None and d[0].get("kind") == "manager" else None
        i = int(turn)
        e = conv[i] if isinstance(conv, list) and i < len(conv) else None
        p = e.get("propose") if isinstance(e, dict) and e.get("from") == "manager" else None
        if not isinstance(p, dict) or p.get("route") not in ROUTE_ACTION:
            raise Refusal(404, "source", "the foreman proposed no research, project question, PRD or issue job in that turn")
        same_route = ROUTE_ACTION.get(p.get("route")) == action
        edited = (not same_route or normalize(scrub(str(p.get("text") or ""))) != normalize(rest.get("message") or "")
                  or (action in ("prd_new", "issue_new", "project_research_new") and p.get("repo") != rest.get("repo")))
        if auto is not None:                                  # SPEC_FOREMAN_AUTO_READ: the page asks for the automatic start; every condition is checked HERE against the stored turn
            if auto != "explicit" or action != "project_research_new" or p.get("route") != "read" or e.get("auto") != "explicit":
                raise Refusal(409, "source", "this proposal was not marked to start by itself")
            if edited:
                raise Refusal(409, "source", "an automatic start takes the proposal as written: tap Start for an edited one")
            if any(isinstance(x, dict) and x.get("from") == "human" for x in conv[i + 1:]):
                raise Refusal(409, "source", "you wrote again after this proposal: it no longer starts by itself")
            try:
                if self.clock() - parse_time(e["at"]) > AUTO_MAX_AGE_S:
                    raise Refusal(409, "source", "this proposal is too old to start by itself: tap Start")
            except (KeyError, TypeError, ValueError):
                raise Refusal(409, "source", "the time of this proposal cannot be read: tap Start") from None
            if self._source_started(job, i):
                raise Refusal(409, "source", "this proposal was already started")
        return {"from": "manager", "job": job, "turn": i, "edited": edited, **({"evidence": True} if e.get("evidence") is True else {}), **({"auto": "explicit"} if auto is not None else {})}, rest

    def _source_started(self, job, turn):
        """True when the audit holds a confirm ATTEMPT or a confirm for this foreman proposal (a crash between the two counts): an automatic start happens at most once per proposal."""
        try:
            with open(self.audit_path, "rb") as f:
                f.seek(0, os.SEEK_END)
                f.seek(max(0, f.tell() - 262144))
                raw = f.read()
        except OSError:
            return False
        for line in raw.decode("utf-8", "replace").splitlines():
            if job not in line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and r.get("source_job") == job and str(r.get("source_turn")) == str(turn) and (r.get("attempt") == "confirm" or r.get("ok") == "confirm"):
                return True
        return False

    def _evidenced(self, session_id):
        """True when the session holds text derived from a repository (the flag the turn sets): read from the job, never guessed."""
        got = self._read_data(session_id, ledgers=False)
        return got is not None and mj.evidenced(got[0])

    @staticmethod
    def manager_sent(m):
        """What of a repository the foreman's provider may receive (SPEC_FOREMAN_READ_CONTEXT 1): nothing, or the answer and notes of readings of the whitelist."""
        names = m.get("readable_repos") or []
        if not names:
            return "no repository content is sent"
        return (f"no file of a repository is sent, but the answer and the notes of project readings of {', '.join(names)} (model text derived from the files of those repositories) go to the "
                "same provider so a follow-up can be answered; the readings of every other repository are never sent")

    def build_manager(self, cfg, params):
        """(card, run params) of a new foreman session (SPEC_CHAT_MANAGER_P1 5): every number from the one function the CLI reads (manager_job.settings). The one
        confirmation of the session: the turns that follow are inside its budget and are not confirmed again. SPEC_FOREMAN_TOPICS: `{}` as before, `{title}` a new topic (the
        person's own words), `{topic}` the continuation of a topic whose newest session can take no more turns (the card holds the resolved session and the topic's title)."""
        if set(params) - {"title", "topic"} or ("title" in params and "topic" in params):
            raise Refusal(400, "form", "a foreman session takes a title (a new topic), a topic (to continue it) or nothing")
        try:
            m = mj.settings(cfg)
            model = cfg["roles"][m["role"]]["model"]
        except rj.Refused as e:
            raise Refusal(409, "config", strip_refused(str(e))) from None
        except (KeyError, TypeError, AttributeError, ConfigError):
            raise Refusal(409, "config", "the foreman's configuration is not complete") from None
        title, continues, rp = None, None, {}
        if "title" in params:
            t = normalize(params["title"]) if isinstance(params["title"], str) else None
            bad = mr.title_problem(t) if t is not None else "the title is not a text"
            if bad or scrub(t) != t:
                raise Refusal(400, "form", bad or "the title holds text the harness cleans away")
            title, rp = t.strip(), {"title": t.strip()}
        if "topic" in params:
            tid = params["topic"]
            if not isinstance(tid, str) or not UI_ID.fullmatch(tid):
                raise Refusal(400, "form", "a topic is named by the id of one of its sessions")
            title, continues = self._continuation(tid, m)
            rp = {"continues": continues}
        self._need_key(False, manager=True)
        card = {"action": "manager_new", "title": "Start a chat session with the foreman", "model": model, "job_cap_usd": m["session_cap_usd"],
                "turn_cap_usd": m["turn_cap_usd"], "turn_note": "one turn is one model call; a second call only when the first reply is unusable; and when the earlier turns grow long, one more call first summarizes them (shown in the chat): so a turn can cost up to three calls, each within the turn cap",
                "ttl_hours": m["ttl_hours"], "max_turns": m["max_turns"],
                "confirms": "this one confirmation covers the whole session: its turns are not confirmed again, and the foreman can propose but cannot approve, apply, merge or start anything",
                "data_sent": "your messages and the earlier turns of the session go to the model provider (OpenRouter, then DeepSeek) and may be kept by it; " + self.manager_sent(m) + "; do not put secrets in a message"}
        if "title" in params or "topic" in params:
            card["topic_title"] = title
        if continues:
            card["continues"] = continues
            card["carried_note"] = ("a new session of the same topic starts with the summary and the last turns of the earlier session, as data written by you and the foreman; "
                                    "nothing from it is started or approved by itself")
            if self._evidenced(continues):
                card["carried_note"] += ("; the earlier session had text derived from the files of a project in its context, and what the foreman said then may restate it: it goes to "
                                         "the model provider with the rest, and proposals made in this topic always wait for your own Confirm")
        return card, rp

    # ---- SPEC_FOREMAN_TOPICS: a topic is read from the links of its sessions, never stored ----------------------------------------------------------------------

    def _session_info(self, job_id, ledgers=False):
        """{id, data, spent, continues, continued_by} of a foreman session made via the UI, or None (unreadable, another kind, not via the UI)."""
        got = self._read_data(job_id, ledgers=ledgers)
        if got is None:
            return None
        d, spent = got
        if d.get("kind") != "manager" or not any(isinstance(e, dict) and e.get("what") == "created" and e.get("via") == "ui" for e in d.get("log") or []):
            return None
        inp = d.get("inputs") if isinstance(d.get("inputs"), dict) else {}

        def link(k):
            v = inp.get(k)
            return v if isinstance(v, str) and UI_ID.fullmatch(v) else None
        return {"id": job_id, "data": d, "spent": spent, "continues": link("continues"), "continued_by": link("continued_by")}

    def topic_sessions(self, job_id, fresh=False):
        """The sessions of the topic job_id belongs to, oldest first, as {id, state, created_at}: back along `continues`, forward along `continued_by`, each link only when the other end
        links back (a planted link cannot join a topic), at most TOPIC_WALK each way; [] when job_id is no foreman session made via the UI. Kept TOPIC_TTL_S."""
        now = self.mono()
        c = self._chain_cache.get(job_id)
        if c is not None and not fresh and now - c[0] < TOPIC_TTL_S:
            return c[1]
        info = self._session_info(job_id)
        if info is None:
            return []

        def brief(i):
            return {"id": i["id"], "state": i["data"].get("state"), "created_at": i["data"].get("created_at")}
        back, cur, seen = [], info, {job_id}
        for _ in range(TOPIC_WALK):
            prev = cur["continues"]
            if not prev or prev in seen:
                break
            pi = self._session_info(prev)
            if pi is None or pi["continued_by"] != cur["id"]:
                break
            back.append(brief(pi))
            seen.add(prev)
            cur = pi
        fwd, cur = [], info
        for _ in range(TOPIC_WALK):
            nxt = cur["continued_by"]
            if not nxt or nxt in seen:
                break
            ni = self._session_info(nxt)
            if ni is None or ni["continues"] != cur["id"]:
                break
            fwd.append(brief(ni))
            seen.add(nxt)
            cur = ni
        chain = list(reversed(back)) + [brief(info)] + fwd
        self._chain_cache[job_id] = (now, chain)
        return chain

    def _can_take(self, info, m):
        """"yes", "no" or "unknown" for a session read by _session_info(ledgers=True), by the one predicate the CLI's continuation and the page's offer share."""
        spent = info["spent"]
        spent_nano = int(round(spent * 1e9)) if isinstance(spent, (int, float)) and math.isfinite(spent) and spent >= 0 else None
        size = len(json.dumps(info["data"], indent=2, ensure_ascii=False).encode("utf-8"))
        return mj.can_take_turn(info["data"], spent_nano, m, self.clock(), size)

    def _continuation(self, topic_id, m):
        """(title, newest session id) of the topic to continue, read fresh, or a Refusal: no such topic, a session that is busy, one that can still take a turn, one whose spend or state
        cannot be computed, or a session already continued."""
        chain = self.topic_sessions(topic_id, fresh=True)
        if not chain:
            raise Refusal(409, "topic", "no such topic")
        newest = chain[-1]["id"]
        info = self._session_info(newest, ledgers=True)
        if info is None:
            raise Refusal(409, "topic", "the topic's newest session cannot be read")
        if info["continued_by"]:
            raise Refusal(409, "topic", "the topic was already continued")
        if self.spawner.busy(newest):
            raise Refusal(409, "topic", "the session is busy: wait for its turn to end")
        verdict = self._can_take(info, m)
        if verdict == "unknown":
            raise Refusal(503, "topic", "the session's state or spend cannot be computed")
        if verdict == "yes":
            raise Refusal(409, "topic", "the session is still open: write in it")
        return self.topic_title(chain[0]["id"], mj.topic_of(info["data"], newest)["title"]), newest

    def topics(self):
        """The topics, newest first (SPEC_FOREMAN_TOPICS 4): a scan of the job directories that reads the first bytes of each job.json to find a foreman session, then those in full. A session that
        cannot be read is counted, never a reason to refuse. Kept TOPIC_TTL_S and dropped on a manager_new confirm."""
        now = self.mono()
        c = self._topics_cache
        if c is not None and now - c[0] < TOPIC_TTL_S:
            return c[1]
        sess, unreadable = {}, 0
        try:
            names = sorted((n for n in os.listdir(self.jobs_dir) if UI_ID.fullmatch(n)), reverse=True)
        except OSError:
            names = []
        try:
            sfd = os.open(self.jobs_dir, os.O_RDONLY | os.O_DIRECTORY)
        except OSError:
            sfd = None
        if sfd is not None:
            try:
                for n in names:
                    if len(sess) >= TOPIC_SESSIONS_MAX:
                        break
                    try:
                        jfd = sd._open_dir(n, sfd)
                        try:
                            fd = os.open("job.json", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=jfd)
                            try:
                                head = os.read(fd, 300)
                            finally:
                                os.close(fd)
                            if b'"kind": "manager"' not in head:
                                continue
                            d = json.loads(sd._read_at(jfd, "job.json", limit=JOB_JSON_MAX))
                        finally:
                            os.close(jfd)
                    except FileNotFoundError:
                        continue
                    except (OSError, ValueError):
                        unreadable += 1
                        continue
                    if not isinstance(d, dict) or d.get("kind") != "manager" or not any(isinstance(e, dict) and e.get("what") == "created" and e.get("via") == "ui" for e in d.get("log") or []):
                        continue
                    inp = d.get("inputs") if isinstance(d.get("inputs"), dict) else {}
                    sess[n] = {"data": d, "continues": inp.get("continues") if isinstance(inp.get("continues"), str) else None,
                               "continued_by": inp.get("continued_by") if isinstance(inp.get("continued_by"), str) else None}
            finally:
                os.close(sfd)
        roots = [n for n, v in sess.items() if not (v["continues"] in sess and sess[v["continues"]]["continued_by"] == n)]
        try:
            m = mj.settings(self.cfg)
        except (rj.Refused, KeyError, TypeError, AttributeError, ConfigError):
            m = None
        rows = []
        for root in roots:
            chain, cur = [root], root
            for _ in range(TOPIC_WALK):
                nxt = sess[cur]["continued_by"]
                if not nxt or nxt not in sess or sess[nxt]["continues"] != cur or nxt in chain:
                    break
                chain.append(nxt)
                cur = nxt
            latest = chain[-1]
            ld = sess[latest]["data"]
            stamps = [e.get("at") for e in ld.get("conversation") or [] if isinstance(e, dict) and isinstance(e.get("at"), str)] + [ld.get("created_at")]
            times = []
            for st in stamps:
                try:
                    times.append(parse_time(st))
                except (TypeError, ValueError, KeyError):
                    pass
            rows.append((max(times) if times else 0.0, root, chain))
        rows.sort(key=lambda r: (-r[0], r[1]), reverse=False)
        out = []
        for upd, root, chain in rows[:TOPICS_MAX]:
            latest = chain[-1]
            info = self._session_info(latest, ledgers=True)
            verdict = self._can_take(info, m) if info is not None and m is not None else "unknown"
            spent = info["spent"] if info is not None else None
            top = mj.topic_of(sess[root]["data"], root)
            out.append({"id": root, "title": top["title"], "legacy": top["legacy"], "sessions": len(chain), "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(upd)) if upd else None,
                        "latest": {"id": latest, "state": sess[latest]["data"].get("state"), "created_at": sess[latest]["data"].get("created_at"),
                                   "can_take_turn": {"yes": True, "no": False}.get(verdict), "spent_usd": spent if isinstance(spent, (int, float)) and math.isfinite(spent) else None,
                                   "max_usd": sess[latest]["data"].get("max_usd")}})
        res = {"topics": out, "capped": len(rows) > TOPICS_MAX, "unreadable": unreadable}
        self._topics_cache = (now, res)
        return res

    # ---- SPEC_CHAT_SIDE_TOPICS: the drawer's notes ------------------------------------------------------------------------

    @staticmethod
    def _title_ok(t):
        """The New-topic title rules, for a stored title: whole, clean, 1 to TITLE_MAX characters."""
        return isinstance(t, str) and mr.title_problem(t) is None and scrub(t) == t and t == t.strip()

    def topics_view(self):
        """`topics()` with the notes merged on a COPY (Rev 1 item 7): the title of a rename, and `archived` on every row. The file is read at each call: nothing cached here goes stale."""
        base = self.topics()
        notes = self.notes.read()
        rows = []
        for r in base.get("topics") or []:
            n = notes.get(r.get("id")) or {}
            rows.append({**r, "title": n.get("title", r.get("title")), "archived": n.get("archived") is True})
        return {**base, "topics": rows}

    def topic_title(self, root_id, derived):
        """The title shown for a topic: the person's rename, else the derived one."""
        return self.notes.read().get(root_id, {}).get("title", derived)

    def topic_note_check(self, kind, body):
        """(topic id, values) of a rename or an archive request, or a Refusal. Every cheap refusal is here, before the audit line (Rev 1 item 6). Nothing is written."""
        keys = {"topic", "title"} if kind == "topic_rename" else {"topic", "archived"}
        if set(body) != keys:
            raise Refusal(400, "form", "a " + ("rename carries the topic and the title" if kind == "topic_rename" else "archive carries the topic and archived") + " and nothing else")
        tid = body["topic"]
        if not isinstance(tid, str) or not UI_ID.fullmatch(tid):
            raise Refusal(400, "form", "a topic is named by the id of its first session")
        if kind == "topic_rename":
            raw = body["title"]
            if not isinstance(raw, str):
                raise Refusal(400, "form", "the title is not a text")
            t = normalize(raw).strip()
            if t:
                bad = mr.title_problem(t)
                if bad or scrub(t) != t:
                    raise Refusal(400, "form", bad or "the title holds text the harness cleans away")
                if t == "Foreman":
                    raise Refusal(400, "form", "that title is the page's own word for the session")
            vals = {"title": t}
        else:
            if type(body["archived"]) is not bool:
                raise Refusal(400, "form", "archived is true or false")
            vals = {"archived": body["archived"]}
        chain = self.topic_sessions(tid, fresh=True)
        if not chain or chain[0]["id"] != tid:
            raise Refusal(404, "topic", "no such topic")
        if self.notes.damaged():
            raise Refusal(503, "notes", "the topic notes file cannot be read: move it aside (topic_meta.json in the chat's state directory) and try again")
        return tid, vals

    def topic_note_apply(self, kind, tid, vals):
        """The write: {topic, title, archived, changed}. A refusal of the file (damaged, full, unwritable) is a Refusal."""
        exists = lambda i: (self.jobs_dir / i / "job.json").exists()          # noqa: E731
        try:
            if kind == "topic_rename":
                entry, changed = self.notes.update(tid, title=vals["title"] or None, clear_title=not vals["title"], exists=exists)
            else:
                entry, changed = self.notes.update(tid, archived=vals["archived"], exists=exists)
        except tn.Damaged:
            raise Refusal(503, "notes", "the topic notes file cannot be read: move it aside (topic_meta.json in the chat's state directory) and try again") from None
        except tn.Full:
            raise Refusal(409, "notes", "too many renamed or archived topics") from None
        except OSError:
            raise Refusal(503, "notes", "the topic notes file cannot be written") from None
        return {"topic": tid, "title": entry.get("title"), "archived": entry.get("archived") is True, "changed": changed}

    def build_research(self, cfg, params):
        """(card, run params) of a new research job (12.2, 12.10 items 2, 7, 8, 12): everything the CLI's own go-live screen shows,
        from rr.screen_facts, the question under the issue message's text rules, the cap from the config exactly as `start` reads it."""
        if set(params) - {"message"}:
            raise Refusal(400, "form", "a research job takes the question and nothing else")
        rcfg = cfg.get("research_job")
        if not isinstance(rcfg, dict):
            raise Refusal(409, "config", "the config has no research job")
        q = normalize(params.get("message") or "")
        why = text_problem(q, "the question", QUESTION_MAX)
        if why is None and len(q.strip()) < QUESTION_MIN:
            why = f"the question has {len(q.strip())} characters, fewer than {QUESTION_MIN}"
        if why is None and scrub(q) != q:
            why = "the question holds a key-like string or invisible characters"
        if why:
            raise Refusal(400, "form", why)
        try:
            roles = rr.stage_roles(cfg, None)
            cap = float(rcfg.get("max_usd", 1.0))
            need = rr._need(rcfg)
            if not cap + 1e-9 >= need:
                raise rj.Refused(f"the research cap ${cap:.2f} is below the ${need:.2f} the stages need")
            scfg = rj.stage_config(cfg, cap)
            rr._preflight(cfg, roles, cap)
            keys = rj._needs_key(scfg, sorted(set(roles.values())), [rr._web_provider(cfg)])
            facts = rr.screen_facts(scfg, roles)
        except rj.Refused as e:
            raise Refusal(409, "config", strip_refused(str(e))) from None
        except (KeyError, TypeError, ValueError, AttributeError, ConfigError):
            raise Refusal(409, "config", "the research job's configuration is not complete") from None
        if [k[0] for k in keys] != ["deepseek"]:
            raise Refusal(409, "key", "this profile needs more than the one DeepSeek key the chat is given: start it from the terminal")
        self._need_key(False, research=True)
        try:
            models = ", ".join(f"{k} {facts['models'][k]}" for k in rr.STAGE_KINDS)
            c = facts["caps"]
            w = facts["web"]
            fallbacks = "; ".join(f"{k}: " + " -> ".join([facts["models"][k], *facts["fallbacks"][k]]) for k in rr.STAGE_KINDS
                                  if facts["fallbacks"][k])
            card = {"action": "research_new", "title": "Start a research job", "message": q,
                    "profile": rcfg.get("profile") or "default", "stage_models": models,
                    "stage_caps": f"planner ${c['planner']:.2f}, up to {facts['max_workers']} workers at ${c['worker']:.2f} each, "
                                  f"synthesis ${c['synthesis']:.2f}, checker ${c['checker']:.2f}",
                    "web": f"{w['provider']}: search ${w['search_usd']}, fetch ${w['fetch_usd']} per request, at most "
                           f"{w['max_searches']} searches and {w['max_fetches']} fetches per worker",
                    "data_sent": f"the question, the search queries and the URLs go to {w['provider']}, and the prompts to each "
                                 "stage's model provider; do not put secrets in the question",
                    "fallbacks": fallbacks or None,
                    "free_models": (", ".join(facts["free"]) + ": their providers may keep the prompts or train on them")
                    if facts["free"] else None, "job_cap_usd": cap, "facts": facts}
        except (KeyError, TypeError, ValueError):
            raise Refusal(409, "config", "the research job's configuration is not complete") from None
        return card, {"message": q}

    def build_project_research(self, cfg, params):
        """(card, run params) of a question about a project (SPEC_PROJECT_RESEARCH_PR3 Rev 1): the project and the question, nothing else. The card is what the CLI's own
        confirmation will show, from the same functions (router/project_research.py), and binds the commit, the copy's digest and the counts: a project that moved or a
        copy that changed since the card makes the confirm refuse (the card is rebuilt at confirm and its digest compared). The service never reads the key, so the
        copy planned here has no registered key value in it; the CLI plans again with the key: a file that holds the key is withheld there as well (never more shown than
        the card said), and the CLI refuses when its rules are not the card's (`--rules-sha`)."""
        if set(params) - {"repo", "message"}:
            raise Refusal(400, "form", "a question about a project takes the project and the question and nothing else")
        pcfg = cfg.get("project_research")
        if not isinstance(pcfg, dict) or not isinstance(pcfg.get("repos"), dict):
            raise Refusal(409, "config", "the config has no project research")
        repo = params.get("repo")
        if repo not in ppr.repos(cfg):
            raise Refusal(400, "form", "that project is not one the reader may read")
        q = normalize(params.get("message") or "")
        try:
            why = ppr.question_problem(cfg, q)
        except (KeyError, TypeError, ValueError):
            raise Refusal(409, "config", "the project research configuration is not complete") from None
        if why is None and scrub(q) != q:
            why = "the question holds a key-like string or invisible characters"
        if why:
            raise Refusal(400, "form", why)
        try:
            cap = ppr._preflight(cfg)
            role = pcfg["role"]
            turn_cap = float(pcfg["turn"]["cap_usd"])
            keys = rj._needs_key(rj.stage_config(cfg, turn_cap), [role], ())
            model = cfg["roles"][role]["model"]
            path, ref = ppr.repo_of(cfg, repo)
        except rj.Refused as e:
            raise Refusal(409, "config", strip_refused(str(e))) from None
        except (KeyError, TypeError, ValueError, AttributeError, ConfigError):
            raise Refusal(409, "config", "the project research configuration is not complete") from None
        if [k[0] for k in keys] != ["openrouter"]:
            raise Refusal(409, "key", "this model needs a key the chat is not given: start it from the terminal")
        self._need_key(True)
        try:
            sha = ppr.resolve_commit(path, ref)
            plan = sp.plan_snapshot(path, sha)
            branch = ppr.branch_of(path, ref)
        except (intake.IntakeError, OSError, ValueError) as e:
            raise Refusal(409, "project", scrub(str(e))[:200]) from None
        counts = plan.counts()
        held = sum(v for k, v in counts.items() if k != "kept")
        card = {"action": "project_research_new", "title": "Ask about a project", "repo": repo, "ref": ref, "branch": branch, "commit": sha, "sha12": sha[:12],
                "counts": counts, "withheld": [scrub(n)[:200] for n in (*plan.withheld_name, *plan.withheld_content)[:20]], "model": model, "message": q, "job_cap_usd": cap, "turn_cap_usd": turn_cap,
                "snapshot_sha256": plan.snapshot_sha256, "rules_sha": plan.rules_sha,
                "data_sent": f"the files of a read-only copy ({counts['kept']} files, {held} left out) and your question go to {ppr._provider(cfg, model)}; "
                             "nothing else leaves the machine"}
        return card, {"repo": repo, "message": q, "commit": sha, "rules_sha": plan.rules_sha}

    @staticmethod
    def digest(card):
        return hashlib.sha256(json.dumps(card, sort_keys=True, ensure_ascii=True).encode()).hexdigest()

    # ---- exposure (11.8): the full cap of every job a UI action started, from the moment it was confirmed ---------------

    def exposure(self):
        """The exposure of the last 24 hours. waiting() computes it once for its whole request and sets `_exposure_once` (and clears it in `finally`); every other caller gets
        the scan below, as before: prepare and confirm never see a remembered value."""
        once = self._exposure_once
        if once is not None:
            if once[0] == "ok":
                return once[1]
            raise once[1]
        return self._exposure_scan()

    def _exposure_scan(self):
        """USD of exposure in the last 24 hours: the writer, PRD, research and project research jobs created via the UI (their max_usd, at least the configured cap of PRD and research) and the code jobs their
        starts made via the UI (the code cap), read from the job directories of any service, plus this service's own recent
        confirms the directories do not show yet. A job directory that cannot be read means the exposure is unknown: Refusal."""
        now = self.clock()
        total, seen = 0.0, set()
        rcap = self.research_cap()                 # read once: the config is loaded for every call
        pcap = self.prd_cap()
        mcap = self.manager_cap()
        prcap = self.project_cap()
        try:
            names = sorted((n for n in os.listdir(self.jobs_dir) if UI_ID.fullmatch(n)), reverse=True)
        except OSError:
            names = []
        unknown = Refusal(503, "cap", "the daily exposure cannot be computed (a job could not be read)")
        for n in names:
            bad = Refusal(503, "cap", f"the daily exposure cannot be computed (job {n}: its max_usd is not a valid amount, or its log cannot be read)")
            try:
                named = calendar.timegm(time.strptime(n[1:16], "%Y%m%d_%H%M%S"))
            except ValueError:
                continue                           # an id shape with an impossible date is no job this harness made
            if named < now - 2 * DAY:
                break                              # job ids sort by time: nothing older can be inside the window
            try:
                sfd = os.open(self.jobs_dir, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    jfd = sd._open_dir(n, sfd)
                    try:
                        data = json.loads(sd._read_at(jfd, "job.json", limit=JOB_JSON_MAX))
                    finally:
                        os.close(jfd)
                finally:
                    os.close(sfd)
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                raise Refusal(503, "cap", f"the daily exposure cannot be computed (job {n} could not be read)") from None
            if not isinstance(data, dict):
                raise Refusal(503, "cap", f"the daily exposure cannot be computed (job {n} is not a job file)")
            if data.get("kind") == "research":
                try:
                    for entry in data.get("log") or []:
                        if isinstance(entry, dict) and entry.get("what") == "created" and entry.get("via") == "ui" \
                                and parse_time(entry["at"]) >= now - DAY:
                            total += max(finite_usd(data["max_usd"]), rcap)
                            seen.add(("new", n))
                except (KeyError, TypeError, ValueError):
                    raise bad from None
                continue
            if data.get("kind") == "project_research":        # SPEC_PROJECT_RESEARCH_PR3 Rev 1: a question started via the UI is exposure for its whole cap
                try:
                    for entry in data.get("log") or []:
                        if isinstance(entry, dict) and entry.get("what") == "created" and entry.get("via") == "ui" \
                                and parse_time(entry["at"]) >= now - DAY:
                            total += max(finite_usd(data["max_usd"]), prcap)
                            seen.add(("new", n))
                except (KeyError, TypeError, ValueError):
                    raise bad from None
                continue
            if data.get("kind") == "manager":                 # SPEC_CHAT_MANAGER_P1 10.6: a session started via the UI is exposure for its whole cap, its turns add nothing
                try:
                    for entry in data.get("log") or []:
                        if isinstance(entry, dict) and entry.get("what") == "created" and entry.get("via") == "ui" \
                                and parse_time(entry["at"]) >= now - DAY:
                            total += max(finite_usd(data["max_usd"]), mcap)
                            seen.add(("new", n))
                except (KeyError, TypeError, ValueError):
                    raise bad from None
                continue
            if data.get("kind") == "prd":                     # SPEC_CHAT_MANAGER 13.2: a PRD job started via the UI is exposure too
                try:
                    for entry in data.get("log") or []:
                        if isinstance(entry, dict) and entry.get("what") == "created" and entry.get("via") == "ui" \
                                and parse_time(entry["at"]) >= now - DAY:
                            total += max(finite_usd(data["max_usd"]), pcap)
                            seen.add(("new", n))
                except (KeyError, TypeError, ValueError):
                    raise bad from None
                continue
            if data.get("kind") != "issue":
                continue
            try:
                for entry in data.get("log") or []:
                    if isinstance(entry, dict) and entry.get("what") == "created" and entry.get("via") == "ui" \
                            and parse_time(entry["at"]) >= now - DAY:
                        total += finite_usd(data.get("max_usd") or 0)
                        seen.add(("new", n))
                h = data.get("handoff")
                if isinstance(h, dict) and h.get("via") == "ui" and parse_time(h["at"]) >= now - DAY:
                    total += finite_usd(self.writer.get("code_max_usd") or 0)
                    seen.add(("start", n))
            except (KeyError, TypeError, ValueError):
                raise bad from None
        total += self.plans.exposure(now, seen)               # queues approved via the UI (SPEC_CHAT_T4A 4)
        total += self.steps.audited(now)                      # steps of a queue approved more than 24 hours ago: one job cap each (SPEC_CHAT_T4B 5, K4)
        total += self.apply_reply.audited(now)                # replies of the PRD writer and runs of the patch readers: the audit's `attempt` lines of the last 24 hours (SPEC_CHAT_APPLY_REPLY 12 F3)
        for job_id, usd, at in self.plans.audited(now):       # the net under it: a `via` lost from the queue file
            if ("go", job_id) not in seen and os.path.lexists(self.cards.queues_dir / job_id):
                total += usd
                seen.add(("go", job_id))
        for action, cap in (("research_new", rcap), ("prd_new", pcap), ("manager_new", mcap), ("project_research_new", prcap)):
            for job_id, at in self.audited_jobs(now, action):        # the net under the directory count: a `via` lost from the CLI
                if ("new", job_id) not in seen and (os.path.lexists(self.jobs_dir / job_id) or self.spawner.busy(job_id)):
                    total += cap
                    seen.add(("new", job_id))
        self.pending = [(at, key, usd) for at, key, usd in self.pending if now - at < PENDING_S]
        total += sum(usd for _, key, usd in self.pending if key not in seen)
        if not math.isfinite(total) or total < 0:                # whatever fed it, a sum that is not a finite, non-negative number is no exposure: unknown, never a number that passes every check
            raise unknown
        return total

    # ---- the foreman's turns (SPEC_CHAT_MANAGER_P1 5): not a card; the session was confirmed once, each turn is inside its budget ----------------------------

    def manager_turn_check(self, job_id, message):
        """Refuse (Refusal) unless a turn may start now; returns the (data, spent) read. The CLI checks all of it again under the job's lock."""
        if not UI_ID.fullmatch(job_id or ""):
            raise Refusal(400, "form", "not a session id")
        try:
            m = mj.settings(self.cfg)
        except rj.Refused as e:
            raise Refusal(409, "config", strip_refused(str(e))) from None
        except (KeyError, TypeError, AttributeError, ConfigError):
            raise Refusal(409, "config", "the foreman's configuration is not complete") from None
        self._need_key(False, manager=True)
        why = mj.message_problem(m, message)
        if why:
            raise Refusal(400, "form", why)
        got = self._read_data(job_id)
        if got is None or got[0].get("kind") != "manager":
            raise Refusal(404, "job", "no such session")
        d, spent = got
        if not any(isinstance(e, dict) and e.get("what") == "created" and e.get("via") == "ui" for e in d.get("log") or []):
            raise Refusal(409, "job", "this session was not started from the chat")
        if d.get("state") != mj.OPEN:
            raise Refusal(409, "job", f"the session is {d.get('state')}, not open")
        try:
            age = self.clock() - parse_time(d["created_at"])
            max_usd = finite_usd(d["max_usd"])
        except (KeyError, TypeError, ValueError):
            raise Refusal(503, "cap", "the session's age or budget cannot be read") from None
        if age > m["ttl_hours"] * 3600:
            raise Refusal(409, "job", f"the session has expired ({m['ttl_hours']:g} h): start a new one")
        if spent is None:
            raise Refusal(503, "cap", "what the session has spent cannot be read")
        if sum(1 for e in d.get("conversation") or [] if isinstance(e, dict) and e.get("from") == "human") >= m["max_turns"]:
            raise Refusal(409, "job", f"the session has reached its {m['max_turns']} turns: start a new one")
        if max_usd - spent + 1e-12 < m["turn_cap_usd"]:
            raise Refusal(409, "cap", "the session budget cannot fund another turn: start a new one")
        if self.spawner.busy(job_id):
            raise Refusal(409, "busy", "the foreman is still answering the last message")
        return d, spent

    def manager_turn_start(self, job_id, message):
        """Start the turn: the one argv this route ever builds (an expired session is only moved to BLOCKED by the CLI's turn, not here: the route refuses it). The message goes by a 0600 file of the state directory, removed when the run ends."""
        key = self.key_file(False, manager=True)
        path = self.spawner.message_file(message)
        files = [path]
        try:
            steps = [{k: n[k] for k in sorted(mr.STEP_KEYS)} for n in self.next_steps(job_id)]
            extra = []
            if steps:                                       # P4b: the jobs the session started, from the harness, in a second 0600 file of the state directory
                jobs = self.spawner.message_file(json.dumps(steps))
                files.append(jobs)
                extra = ["--jobs-file", str(jobs)]
            argv = self.with_config(manager_cli(self.jobs_dir, "turn", job_id, "--message-file", str(path), *extra, key_file=key))
            self.spawner.spawn(job_id, argv, tuple(files), action="manager_turn", text=message)
        except BaseException:
            for f in files:
                Path(f).unlink(missing_ok=True)          # no run owns the files: they are not left behind
            raise
        return {"job": job_id, "started": True}

    def read_manager(self, job_id):
        """The session as the page reads it: the conversation as data (the model's words carry source "manager"), state, money, expiry; None when it is not a session."""
        got = self._read_data(job_id)
        if got is None or got[0].get("kind") != "manager":
            return None
        d, spent = got
        turn_cap = max_turns = None
        try:
            m = mj.settings(self.cfg)
            turn_cap, max_turns = m["turn_cap_usd"], m["max_turns"]
            left_s = max(0, int(m["ttl_hours"] * 3600 - (self.clock() - parse_time(d["created_at"]))))
        except (rj.Refused, KeyError, TypeError, ValueError, AttributeError, ConfigError):
            left_s = None
        out = []
        try:
            uses = self.steps_view.proposal_uses(job_id)                      # SPEC_FOREMAN_STEPS D5: the proposals already confirmed
        except (OSError, ValueError, TypeError, AttributeError):
            uses = {}
        for n, e in enumerate(d.get("conversation") or []):
            if not isinstance(e, dict):
                continue
            if e.get("from") == "human":
                out.append({"from": "human", "n": n, "at": e.get("at"), "text": scrub(str(e.get("text") or ""))})
            elif e.get("from") == "summary":                 # SPEC_FOREMAN_MEMORY: the model's summary of older turns: text on the page in a fold, never a foreman entry
                c = e.get("covers")
                out.append({"from": "summary", "n": n, "at": e.get("at"), "text": scrub(str(e.get("text") or "")), "carried": e.get("carried") is True,
                            "covers": [x for x in c if isinstance(x, int) and not isinstance(x, bool)][:2] if isinstance(c, list) else None})
            else:
                p = e.get("propose")
                out.append({"from": "manager", "n": n, "source": "manager", **({"evidence": True} if e.get("evidence") is True else {}), **({"auto": "explicit"} if e.get("auto") == "explicit" else {}), "at": e.get("at"), "say": scrub(str(e.get("say") or "")), "calls": e.get("calls"), "usd": e.get("usd"),
                            "error": e.get("error"), "propose": ({k: scrub(str(p.get(k) or "")) if k != "repo" else p.get(k) for k in ("route", "repo", "text", "why")} if isinstance(p, dict) else None),
                            "used": uses.get(str(n)) if isinstance(p, dict) else None})
        sessions = self.topic_sessions(job_id)                                  # SPEC_FOREMAN_TOPICS: the topic this session belongs to, and the server's own answer to "can a turn be sent"
        top = mj.topic_of(d, job_id)
        try:
            verdict = self._can_take({"data": d, "spent": spent}, mj.settings(self.cfg))
        except (rj.Refused, KeyError, TypeError, AttributeError, ConfigError):
            verdict = "unknown"
        idx = next((i for i, x in enumerate(sessions) if x["id"] == job_id), None)
        key = sessions[0]["id"] if sessions and idx is not None and idx < TOPIC_WALK else top["id"]      # SPEC_CHAT_SIDE_TOPICS Rev 1 item 9: the root, unless the walk back was cut
        topic = {"id": top["id"], "title": scrub(self.topic_title(key, top["title"])), "legacy": top["legacy"], "sessions": sessions[-TOPIC_WALK:], "newest": sessions[-1]["id"] if sessions else job_id}
        return {"job": job_id, "state": d.get("state"), "max_usd": d.get("max_usd"), "spent_usd": spent, "expires_in_s": left_s, "turn_cap_usd": turn_cap, "max_turns": max_turns, "next_steps": self.next_steps(job_id),
                "busy": self.spawner.busy(job_id), "topic_steps": self.topic_steps_of(job_id), "topic": topic, "can_take_turn": {"yes": True, "no": False}.get(verdict), "conversation": out}

    def topic_steps_of(self, session):
        """SPEC_FOREMAN_STEPS: the issue and code steps of the topic (a separate list; the foreman's `next_steps` and its jobs file never hold them)."""
        try:
            return self.steps_view.steps(session)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, ArithmeticError, RecursionError):
            return []

    def next_steps(self, session):
        """P4 (SPEC_CHAT_MANAGER_P4): what the jobs this session started are doing and where the person goes next, from the harness only: the jobs are those the chat's own
        audit says were confirmed from a proposal of this session, their state is read from their job.json, the sentence is one of the fixed ones below. No model text,
        no report, no money beyond the stages' recorded cost; a hint is a pointer to a place, never an action."""
        try:
            with open(self.audit_path, "rb") as f:
                f.seek(0, os.SEEK_END)
                f.seek(max(0, f.tell() - (1 << 20)))
                raw = f.read()
        except OSError:
            return []
        sessions = [x["id"] for x in self.topic_sessions(session)] or [session]       # SPEC_FOREMAN_TOPICS: the jobs a topic started stay in its steps after a continuation
        seen, out = set(), []
        try:
            made = {r["prd_job"] for r in self.cards._queue_rows(derive=False)[0] if r.get("prd_job")}      # the plans a queue was made from: they no longer wait in the Queue tab
        except Exception:
            made = set()
        for line in reversed(raw.decode("utf-8", "replace").splitlines()):
            try:
                if not any(x in line for x in sessions):      # cheap: most lines are another session's or none
                    continue
                r = json.loads(line)
                if not (r.get("ok") == "confirm" and r.get("source_job") in sessions and r.get("action") in ("research_new", "prd_new", "project_research_new")):                   # an issue job is no step the foreman is told about (SPEC_FOREMAN_ISSUE_PREPARE rev 1.1)
                    continue
                job = r.get("job")
                if not isinstance(job, str) or not UI_ID.fullmatch(job) or job in seen:
                    continue
                seen.add(job)
                got = self._read_data(job, ledgers=False)
                if got is None:                                  # no job directory: the process may have died at its own checks (a queue on the repository, a bad config); the page said "started"
                    out_run = self.spawner.outcome(job)
                    kind = {"research_new": "research", "prd_new": "prd", "project_research_new": "project_research"}[r["action"]]
                    if out_run is not None and out_run["code"] not in (0, 1):
                        why = scrub(str(out_run.get("line") or "no reason given"))[:200]
                        out.append({"job": job, "kind": kind, "state": mr.REFUSED_STATE, "usd": None, "hint": "none",
                                    "text": f"The process was refused before a job was made, nothing was written and nothing was spent: {why}"})
                        if len(out) >= NEXT_MAX:
                            break
                    continue
                if got[0].get("kind") not in ("research", "prd", "project_research"):
                    continue
                d, usd = got
                kind, state = d["kind"], d.get("state")
                state = state if isinstance(state, str) and mr.STATE_SHAPE.fullmatch(state) else "UNKNOWN"
                if kind == "prd" and state == "AWAITING_HUMAN" and k2.job_text_only(d):
                    state = mr.TEXT_ONLY_STATE
                elif kind == "prd" and state == "AWAITING_HUMAN" and job in made:
                    state = mr.QUEUED_STATE
                hint, text = mr.step_hint(kind, state)
                out.append({"job": job, "kind": kind, "state": state, "usd": usd if isinstance(usd, (int, float)) and math.isfinite(usd) and usd >= 0 else None, "hint": hint, "text": text})
                if len(out) >= NEXT_MAX:
                    break
            except (ValueError, KeyError, TypeError, AttributeError, ArithmeticError):      # one hostile job.json (a huge number) costs its item, not the view
                continue
        return out

    def research_cap(self):
        try:
            return finite_usd((self.cfg.get("research_job") or {}).get("max_usd", 1.0))
        except (TypeError, ValueError):
            raise Refusal(503, "cap", "the daily exposure cannot be computed (the research cap is not a number)") from None

    def project_cap(self):
        try:
            return finite_usd((self.cfg.get("project_research") or {}).get("max_usd", 0.30))
        except (TypeError, ValueError):
            raise Refusal(503, "cap", "the daily exposure cannot be computed (the project research cap is not a number)") from None

    def manager_cap(self):
        try:
            return finite_usd(((self.cfg.get("chat") or {}).get("manager") or {}).get("session_cap_usd", 0.20))
        except (TypeError, ValueError):
            raise Refusal(503, "cap", "the daily exposure cannot be computed (the foreman's session cap is not a number)") from None

    def prd_cap(self):
        try:
            return finite_usd((self.cfg.get("prd_writer") or {}).get("max_usd", 1.5))
        except (TypeError, ValueError):
            raise Refusal(503, "cap", "the daily exposure cannot be computed (the PRD cap is not a number)") from None

    def audited_jobs(self, now, action="research_new"):
        """(job id, time) of the jobs of this action (research, or a PRD) this chat started in the last 24 hours, from its own audit file."""
        try:
            with open(self.audit_path, "rb") as f:
                f.seek(0, os.SEEK_END)
                f.seek(max(0, f.tell() - (1 << 20)))
                raw = f.read()
        except FileNotFoundError:
            return []
        except OSError:
            raise Refusal(503, "cap", "the daily exposure cannot be computed (the audit cannot be read)") from None
        out = []
        for line in raw.decode("utf-8", "replace").splitlines():
            try:
                r = json.loads(line)
                if r.get("action") == action and r.get("ok") == "confirm" and UI_ID.fullmatch(str(r.get("job"))) \
                        and parse_time(r["at"]) >= now - DAY:
                    out.append((r["job"], parse_time(r["at"])))
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
        return out

    def exposure_of(self, card):
        if card["action"] in ("issue_new", "issue_start", "research_new", "prd_new", "manager_new", "project_research_new"):
            return float(card["job_cap_usd"])
        if card["action"] in ("prd_reply", "patch_read_run", "code_apply", "examples_read_run", "examples_accept"):
            return self.apply_reply.exposure_of(card)         # counted from the audit net (a paid reply or reading), 0 for an apply
        if card["action"] in ("queue_step", "draft_approve", "job_approve", "draft_redraft"):
            return self.steps.exposure_of(card)              # 0 inside the 24 hours of its queue's approval (that money is counted), else one job cap
        if card["action"] in ("queue_go", "plan_accept"):
            return float(card["queue_usd"])                  # the money the queue is approved to spend; prd_approve spends none (plan_accept: the same money, once; its first step is inside it)
        if card["action"] == "issue_reply" and not card.get("counted"):
            return float(card["turn_cap_usd"])           # a paid turn on a job whose creation the 24 hours do not hold
        return 0.0

    def created_from_ui_in_window(self, v):
        """True when this issue job's own max_usd is already in exposure(): created via the UI in the last 24 hours."""
        try:
            return any(isinstance(e, dict) and e.get("what") == "created" and e.get("via") == "ui"
                       and parse_time(e["at"]) >= self.clock() - DAY for e in v.data.get("log") or [])
        except (KeyError, TypeError, ValueError):
            return False

    def check_cap(self, card):
        extra = self.exposure_of(card)
        if not math.isfinite(extra) or extra < 0:
            raise Refusal(503, "cap", f"the daily exposure cannot be checked (the amount a {card.get('action')} adds is not a valid number: a configured cap)")
        if extra:
            used = self.exposure()
            # known limit (review F60 finding 5): a `go` that failed after its audit line stays counted for 24 hours as this queue, and a second press counts the money again; it errs on the safe side
            if used + extra > self.daily_cap() + 1e-9:
                raise Refusal(403, "cap", f"the daily cap would be passed (${used:.2f} of ${self.daily_cap():.2f} in use, "
                                          f"this adds ${extra:.2f})")

    # ---- prepare and confirm ----------------------------------------------------------------------------------------

    def prepare(self, action, params):
        """(body, digest): the card and the token, nothing run, nothing spent."""
        card, run_params = self.build(action, params)
        now = self.clock()
        self.prepared = {t: p for t, p in self.prepared.items() if now - p["issued"] <= TOKEN_TTL}
        while len(self.prepared) >= MAX_PREPARED:
            self.prepared.pop(next(iter(self.prepared)))
        self.check_cap(card)                       # 3: refuse at prepare too, not only after the human tapped
        token = secrets.token_urlsafe(32)
        self.prepared[token] = {"action": action, "params": params, "digest": self.digest(card), "issued": now}
        return {"token": token, "card": card, "expires_s": TOKEN_TTL, "min_delay_s": MIN_DELAY,
                "exposure_usd": self.exposure_of(card)}, self.digest(card)

    def confirm(self, token):
        """(action, card, run params, digest) of a confirmed action, or Refusal. A token is spent by the first confirm that is not too soon."""
        now = self.clock()
        self._waiting_cache = None                 # what waits changes with every confirm
        self._cap_cache = None                     # and so does the booked money
        p = self.prepared.get(token) if isinstance(token, str) else None
        if p is None or now - p["issued"] > TOKEN_TTL:
            self.prepared.pop(token, None) if isinstance(token, str) else None
            raise Refusal(403, "token", "no such prepared action, or it expired: prepare it again")
        if now - p["issued"] < MIN_DELAY:
            raise Refusal(429, "delay", "confirmed too soon after the card was shown")
        del self.prepared[token]                   # spent: once
        card, run_params = self.build(p["action"], p["params"])
        if self.digest(card) != p["digest"]:
            raise Refusal(409, "card", "what the card showed changed since it was prepared: prepare it again")
        self.check_cap(card)                       # and again now, with what other confirms and services added meanwhile
        return p["action"], card, run_params, self.digest(card)

    def with_config(self, argv):
        """The argv with --config before the subcommand when the chat was started with one (the CLI then reads the same file)."""
        return argv[:2] + ["--config", str(self.config_path)] + argv[2:] if self.config_path else argv

    def execute(self, action, card, rp):
        """Start the confirmed action; returns the body. The CLI is the real gate."""
        a = action
        if a in ("job_reject", "job_abandon"):
            code, line = self.run(rp["verb"], rp["job"], rp["reason"] or ABANDON_DEFAULT, rp["sha"])
            self.last_exit = code if code is not None else "timeout"
            if code != 0:
                raise Refusal(409, "cli", strip_refused(line or "") or "the command failed")
            return {"job": rp["job"], "done": True}
        if a == "issue_abandon":
            code, line = self.run("abandon", rp["job"], rp["reason"] or "discarded from the phone")
            if code != 0:
                raise Refusal(409, "cli", strip_refused(line) or "the command failed")
            return {"job": rp["job"], "done": True}
        if a in ("prd_approve", "queue_go"):                 # no model and no key: the CLI approves what the card showed (SPEC_CHAT_T4A 5)
            return self.plans.execute(a, card, rp)
        if a == "plan_accept":
            return self.accept.execute(card, rp)
        if a in ("queue_step", "draft_approve", "draft_redraft"):
            return self.steps.execute(a, card, rp)
        if a == "job_approve":
            return self.steps.execute_job(card, rp)
        if a in ("prd_reply", "patch_read_run", "code_apply", "examples_read_run", "examples_accept"):
            return self.apply_reply.execute(a, card, rp)
        if a == "project_research_new":
            new_id = rj.new_job_id()
            message = self.spawner.message_file(rp["message"])
            argv = self.with_config(project_research_cli(self.jobs_dir, self.key_file(True), "new", "--repo", rp["repo"], "--question-file", str(message),
                                                         "--commit", rp["commit"], "--rules-sha", rp["rules_sha"], "--job-id", new_id))
            self.spawner.spawn(new_id, argv, message, action="pread", text=rp["message"])
            self.pending.append((self.clock(), ("new", new_id), self.exposure_of(card)))
            return {"job": new_id, "started": True}
        key = self.key_file(a in ("issue_new", "issue_reply", "prd_new"), research=(a == "research_new"))
        c = self.jobs_dir
        if a == "research_new":
            new_id = rj.new_job_id()
            message = self.spawner.message_file(rp["message"])
            argv = self.with_config(research_cli(c, key, "--question-file", str(message), "--job-id", new_id))
            self.spawner.spawn(new_id, argv, message, action="research", text=rp["message"])
            self.pending.append((self.clock(), ("new", new_id), self.exposure_of(card)))
            return {"job": new_id, "started": True}
        if a == "manager_new":                                # no key: the CLI makes the job, no model is called; the turns take the key
            new_id = rj.new_job_id()
            args, tfile = ["new", "--job-id", new_id], None
            if rp.get("title"):                                 # the person's text goes by a 0600 file, like every other text of theirs
                tfile = self.spawner.message_file(rp["title"])
                args += ["--title-file", str(tfile)]
            if rp.get("continues"):
                args.append(f"--continue-from={rp['continues']}")
            argv = self.with_config(manager_cli(c, *args))
            self.spawner.spawn(new_id, argv, tfile, action="manager")
            self.pending.append((self.clock(), ("new", new_id), self.exposure_of(card)))
            self._chain_cache.clear()
            self._topics_cache = None
            return {"job": new_id, "started": True}
        if a == "prd_new":
            new_id = rj.new_job_id()
            message = self.spawner.message_file(rp["message"])
            bind = ["--commit", rp["commit"], "--rules-sha", rp["rules_sha"]] if rp.get("commit") else []      # a text-only repository: the card's commit and rules
            argv = self.with_config(prd_cli(c, self.cards.queues_dir, key, "new", "--repo", rp["repo"], *bind, "--job-id", new_id,
                                            "--message-file", str(message)))
            self.spawner.spawn(new_id, argv, message, action="prd", text=rp["message"])
            self.pending.append((self.clock(), ("new", new_id), self.exposure_of(card)))
            return {"job": new_id, "started": True}
        if a == "issue_new":
            new_id = rj.new_job_id()
            message = self.spawner.message_file(rp["message"])
            argv = self.with_config(issue_cli(c, key, "new", "--repo", rp["repo"], "--job-id", new_id, "--message-file", str(message)))
            self.spawner.spawn(new_id, argv, message, action="new", text=rp["message"])
            self.pending.append((self.clock(), ("new", new_id), self.exposure_of(card)))
            return {"job": new_id, "started": True}
        if a == "issue_reply":
            message = self.spawner.message_file(rp["message"])
            argv = self.with_config(issue_cli(c, key, "reply", "--message-file", str(message)) + ["--", rp["job"]])
            self.spawner.spawn(rp["job"], argv, message, action="reply", text=rp["message"])
            if self.exposure_of(card):
                self.pending.append((self.clock(), ("reply", rp["job"], self.clock()), self.exposure_of(card)))
            return {"job": rp["job"], "started": True}
        if a == "issue_start":
            argv = self.with_config(issue_cli(c, key, "start", "--sha", rp["sha"]) + ["--", rp["job"]])
            self.spawner.spawn(rp["job"], argv, None, action="start")
            self.pending.append((self.clock(), ("start", rp["job"]), self.exposure_of(card)))
            return {"job": rp["job"], "started": True}
        raise Refusal(500, "action", "no such action is run here")     # SPEC_CHAT_MANAGER 13.9: an action without a branch never starts another one
