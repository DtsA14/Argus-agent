"""The chat app of the phone (docs/reviews/SPEC_CHAT_APP.md, sections 3, 11, 12, 13): the jobs' state, the issue writer, a PRD job typed by the human (P2a), research, and
the reject and abandon of a job, all through GET reads and the two POST routes prepare and confirm.

  argus chat serve [--port 8711|8712]   forever, on 127.0.0.1 only (systemd --user argus-chat); 8712 while it is built, 8711 after C4b

Trusted code (written in the strict lane, never by an Argus agent). It shows the jobs' state, cost and stages from the same
allowlisted projection the staging snapshot uses (router/stage_data.py `_one`: read through directory fds, never through
a symlink, every value checked, no key pattern), and serves a page that renders them as text. Every action is a card the
server builds from live data and a one-time token (`prepare`, then `confirm`); the CLI behind it stays the real gate. It
holds no key itself (key files are named in the service's environment) and runs no model.

Checks on every request, GET included (11.1, 11.2, 13.4): the Host is exactly 127.0.0.1:PORT (and localhost:8711 on 8711 only, because
the viewer's Decide link says so; no cookie is ever set or read); on /api/* Sec-Fetch-Site is absent, same-origin or none (same-site
and cross-site are refused). Host, Origin and the CSP are bound to the port by server(), not module state.
"""
import hashlib
import io
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from pathlib import Path

from router import stage_data as sd
from router.chat_actions import ACTIONS, AUDIT_STR, UI_ID, Refusal, strict_json

BIND, PORT = "127.0.0.1", 8712                    # SPEC_CHAT_APP 2: 8712 while the chat is built, 8711 at C4 (one value)
PORTS = (8711, 8712)                              # SPEC_CHAT_APP 13.4: 8712 while the chat is built, 8711 after C4b; nothing else
HOSTS = (f"{BIND}:{PORT}",)
ORIGINS = (f"http://{BIND}:{PORT}",)                  # the one origin a POST may come from (11.2)
POST_ROUTES = {"/api/prepare": "prepare", "/api/confirm": "confirm", "/api/manager/turn": "manager_turn", "/api/topics/rename": "topic_rename", "/api/topics/archive": "topic_archive"}   # the only POST routes; any other POST is a 405 (the turn route: SPEC_CHAT_MANAGER_P1 5)
PARAMS = {"repo", "message", "job", "reason", "sha", "ack", "auto_next", "queue", "source_job", "source_turn", "auto", "title", "topic", "note", "items", "allow"}
BODY_MAX = 16 * 1024                        # never "localhost": the viewer is localhost:8710 and shares its cookie jar
UI_ID = re.compile(r"j[0-9]{8}_[0-9]{6}_[0-9a-f]{4}")
TOTAL_S = 10                                       # a whole request, not one read: a client dripping a byte per 8 s is cut at this
VIEWER_ORIGIN = "http://localhost:8710"             # the viewer: another origin on purpose (11.2: `localhost`, not 127.0.0.1, so its cookie jar and site are not the chat's)
LIST_MAX = 100                                     # the single-threaded server reads at most this many job.json per request
STATIC_DIR = Path(__file__).resolve().parent / "chat_static"
STATIC_TYPES = {"index.html": "text/html; charset=utf-8", "app.js": "text/javascript; charset=utf-8",
                "app.css": "text/css; charset=utf-8"}
# The shipped files are pinned (like the viewer's sw.js): changing one means changing this line in the same change.
STATIC_SHA256 = {
    "index.html": "4e9e04ef267a07f17cd7273529263258d4e26ced578f8667fa1326e7a2850a50",
    "app.js": "dc4562520609e94d3a3dfe27036809ede408f9a33d6d3b82b3fdcf65d3cbdb1f",
    "app.css": "47c8acd47aeddc12d1d13010ea9a9a23360e61311f868dcacd7a1289abf3318c",
}


def names_for(port):
    """The host names the chat answers to on a port (13.4): 127.0.0.1 always; `localhost` too on 8711 only, because the viewer's
    Decide link is http://localhost:8711/jobs/<id> (control answers to both today)."""
    if port not in PORTS:
        raise ValueError(f"the chat serves on {PORTS} only, not {port}")
    return (BIND, "localhost") if port == 8711 else (BIND,)


def csp(port=PORT):
    script = " ".join(f"http://{n}:{port}/static/app.js" for n in names_for(port))
    return (f"default-src 'none'; script-src {script}; style-src 'self'; connect-src 'self'; "
            "img-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'; worker-src 'none'; "
            "require-trusted-types-for 'script'; trusted-types 'none'")


def headers_for(port=PORT):
    return {
        "Content-Security-Policy": csp(port),
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "same-origin",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-origin",
        "Cross-Origin-Opener-Policy": "same-origin",
    }


HEADERS = headers_for()


def load_static():
    """{name: bytes} of the shipped files; refuses to start when one is not the pinned one."""
    out = {}
    for name in STATIC_TYPES:
        data = (STATIC_DIR / name).read_bytes()
        if STATIC_SHA256 and hashlib.sha256(data).hexdigest() != STATIC_SHA256.get(name):
            raise RuntimeError(f"chat_static/{name} is not the pinned file")
        out[name] = data
    return out


REPO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


def repo_of(source, names=None):
    """The repository a job was made for, only when it has the shape of a registered name: inputs.repo_name of the job file, else (a code job has
    only the path) the last part of inputs.repo when it is one of `names`, the repositories the config registers. Read from the job file itself, not
    from the projection (which drops inputs); a label the page groups by, never a path."""
    inputs = source.get("inputs") if isinstance(source, dict) else None
    if not isinstance(inputs, dict):
        return None
    name = inputs.get("repo_name")
    if isinstance(name, str) and REPO_NAME.fullmatch(name):
        return name
    path = inputs.get("repo")
    if names and isinstance(path, str) and len(path) <= 4096:
        base = os.path.basename(path.rstrip("/"))
        if REPO_NAME.fullmatch(base) and base in names:
            return base
    return None


def card(raw, name, repo=None):
    """One job of the list: the projected job's few fields (the projection already checked every value and the title)."""
    stages = raw.get("stages") or {}
    done_usd = sum(s["usd"] for s in stages.values() if isinstance(s.get("usd"), (int, float)))
    return {"id": name, "repo": repo, "kind": raw.get("kind"), "state": raw.get("state"), "created_at": raw.get("created_at"),
            "title": raw.get("title"), "max_usd": raw.get("max_usd"), "stages_usd": round(done_usd, 6),
            "stages": len(stages), "stages_unknown": sum(1 for s in stages.values() if not isinstance(s.get("usd"), (int, float))),
            "viewer": f"{VIEWER_ORIGIN}/jobs/{name}"}   # a fixed origin and the directory name that matched UI_ID, never text


class Chat:
    def __init__(self, jobs_dir, clock=time.time, actions=None):
        self.jobs_dir, self.clock, self.actions = Path(jobs_dir), clock, actions   # actions: router/chat_actions.Actions (C2), else read only
        self.static = load_static()

    def _source(self):
        return os.open(self.jobs_dir, os.O_RDONLY | os.O_DIRECTORY)

    def names(self):
        """Every directory name that has the UI job shape, newest first (nothing else reaches the disk)."""
        try:
            return sorted((n for n in os.listdir(self.jobs_dir) if UI_ID.fullmatch(n)), reverse=True)
        except OSError:
            return []

    def _repo_names(self):
        """The repositories the config registers (the chat's actions hold it); none when the chat is read only."""
        try:
            return set(self.actions._repo_names()) if self.actions is not None else set()
        except Exception:
            return set()

    def _made_into_queues(self):
        """The ids of the PRD jobs a queue was made from (`argus prd approve`): the job itself stays AWAITING_HUMAN (there is no "approved" state), so the list
        says so on its own. Display only, no state is read or written; never raises (a queue directory that cannot be read means no label)."""
        try:
            rows = self.actions.cards._queue_rows(derive=False)[0] if self.actions is not None else []
            return {r["prd_job"] for r in rows if r.get("prd_job")}
        except Exception:
            return set()

    def threads(self):
        out, skipped = [], 0
        names = self._repo_names()
        made = self._made_into_queues()
        try:
            sfd = self._source()
        except OSError:
            return {"threads": [], "skipped": 0}
        try:
            for name in self.names()[:LIST_MAX]:
                try:
                    jfd = sd._open_dir(name, sfd)
                    try:
                        raw = json.loads(sd._read_at(jfd, "job.json", limit=sd.READ_MAX))
                    finally:
                        os.close(jfd)
                    c = card(sd.project_job(raw, name), name, repo_of(raw, names))
                    if c.get("kind") == "prd" and c.get("state") == "AWAITING_HUMAN" and name in made:
                        c["queued"] = True        # a queue exists for this plan: it no longer waits for a plan decision (the same rule as the waiting list)
                    out.append(c)
                except (OSError, ValueError, sd.Excluded):
                    skipped += 1                   # never with a value: a job that cannot be shown is counted
        finally:
            os.close(sfd)
        return {"threads": out, "skipped": skipped}

    def thread(self, job_id):
        """The detail of one job (projected job, its cost from its ledgers), or None. Known limit (Opus review 2026-11-14): `_one`
        reads more than is shown (every ledger, and the draft files it then drops), unbounded per file up to READ_MAX; nothing of it
        is exposed. 11.13 asks for a fixed file list and about 256 KB per text: do that before C3 (research reports)."""
        if not UI_ID.fullmatch(job_id or ""):
            return None
        try:
            sfd = self._source()
        except OSError:
            return None
        try:
            got = sd._one(sfd, job_id, [], [])
        finally:
            os.close(sfd)
        if got is None:
            return None
        job, _runs, nano, _files = got
        return {"job": {**card(job, job_id), "stages": job.get("stages", {}), "log": job.get("log", [])},
                "spent_usd": nano / 1e9}

    def status(self):
        t = self.threads()["threads"]
        by = {}
        for c in t:
            by[c["state"]] = by.get(c["state"], 0) + 1
        total = len(self.names())
        return {"jobs": total, "shown": len(t), "capped": total > LIST_MAX, "by_state": by, "now": int(self.clock())}


class _DeadlineRaw(io.RawIOBase):
    """The socket as a raw file whose every recv waits only for what is left of TOTAL_S: a client that drips a byte per
    8 s inside one line is cut when the whole request has taken too long (the socket timeout alone is per recv)."""

    def __init__(self, sock, deadline):
        self.sock, self.deadline = sock, deadline

    def readable(self):
        return True

    def readinto(self, b):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("the request took too long")
        self.sock.settimeout(left)
        return self.sock.recv_into(b)


_SERIAL = threading.Lock()


def _serial(fn):
    """What a request does (its routes, its actions, the state they share) runs one request at a time, as it did when the
    server took one connection at a time: only the waiting for a client to send its request is no longer in the line."""
    def run(self):
        with _SERIAL:
            return fn(self)
    run.__name__ = fn.__name__
    run.serial = True
    return run


class _Server(ThreadingMixIn, HTTPServer):
    """A connection that has sent nothing (a browser's spare one) waits in its own thread, so it does not hold up the
    page (F39). The work itself stays serial: see _serial."""
    daemon_threads = True


class Handler(BaseHTTPRequestHandler):
    server_version = "argus-chat"
    timeout = 10
    sys_version = ""
    chat = None
    hosts, origins, hdrs = HOSTS, ORIGINS, HEADERS          # bound per port by server() (13.4), never module state at request time

    def setup(self):
        super().setup()
        self.deadline = time.monotonic() + TOTAL_S
        self.rfile = io.BufferedReader(_DeadlineRaw(self.connection, self.deadline), 65536)

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.request_version == "HTTP/0.9":              # an HTTP/0.9 answer has no headers at all: none is given
            self.close_connection = True
            return False
        return True

    def __getattr__(self, name):                             # every method but GET, TRACE and CONNECT included (11.1)
        if name.startswith("do_"):
            return self._not_allowed
        raise AttributeError(name)

    def end_headers(self):
        for k, v in self.hdrs.items():
            self.send_header(k, v)
        super().end_headers()

    def log_message(self, *a):
        pass

    def _send(self, status, body, ctype="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj, sort_keys=True).encode(), "application/json")

    def _refuse(self, status, why):
        self._json(status, {"refused": why})

    def _host_ok(self):
        """Exactly one Host header, and it is ours (SPEC_PWA_VIEWER A: two Host headers are a 421): the first of two must
        not stand in for the second, which a proxy or a rebinding page may have chosen."""
        hosts = self.headers.get_all("Host") or []
        return len(hosts) == 1 and hosts[0] in self.hosts

    @_serial
    def do_GET(self):
        if not self._host_ok():                              # every method, every route (11.1): reads are private too
            return self._refuse(421, "wrong host")
        path = self.path
        if path.startswith("/api/"):
            sites = self.headers.get_all("Sec-Fetch-Site") or []
            if len(sites) > 1 or (sites and sites[0] not in ("same-origin", "none")):
                return self._refuse(403, "not a request of the chat's own page")
            return self._api(path)
        names = {"/": "index.html", "/static/app.js": "app.js", "/static/app.css": "app.css"}
        if UI_ID.fullmatch(path[len("/jobs/"):]) and path.startswith("/jobs/"):
            path = "/"                                       # the Decide link of the viewer (13.3): the same shell, no disk read
        if path in names:
            return self._send(200, self.chat.static[names[path]], STATIC_TYPES[names[path]])
        return self._refuse(404, "not found")

    def _api(self, path):
        a = self.chat.actions
        if a is not None and path == "/api/issues":
            return self._json(200, a.issues())
        m = re.fullmatch(r"/api/issues/([^/?#%]+)", path)
        if a is not None and m:
            got = a.thread(m.group(1))
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        m = re.fullmatch(r"/api/manager/([^/?#%]+)", path)
        if a is not None and m:                                     # SPEC_CHAT_MANAGER_P1 5: one session, read only
            got = a.read_manager(m.group(1))
            return self._json(200, got) if got is not None else self._refuse(404, "no such session")
        m = re.fullmatch(r"/api/draft/([^/?#%]+)", path)
        if a is not None and m:                                     # SPEC_CHAT_UI3D: the detail of a job's last draft, read only
            got = a.steps.draft_detail(m.group(1))
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        if a is not None and path == "/api/cap":                    # SPEC_CHAT_UI3C: the daily cap and the booked exposure, read only
            return self._json(200, a.cap_status())
        if a is not None and path == "/api/topics":                 # SPEC_FOREMAN_TOPICS: the topics, read from the links of the foreman sessions, read only
            return self._json(200, a.topics_view())
        if a is not None and path == "/api/budget":                 # SPEC_BUDGET_V2 part 1: the daily and monthly meters of actual spend, read only
            return self._json(200, a.budget_status())
        if a is not None and path == "/api/waiting":                # SPEC_CHAT_UI3B: what waits for the person, read only
            return self._json(200, a.waiting())
        if a is not None and path == "/api/decisions":
            return self._json(200, a.decisions())
        m = re.fullmatch(r"/api/decisions/([^/?#%]+)", path)
        if a is not None and m:
            got = a.decision(m.group(1))
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        if a is not None and path == "/api/cards":                  # SPEC_CHAT_CARDS: read only, GET only
            return self._json(200, a.cards.listing())
        m = re.fullmatch(r"/api/cards/prd/([^/?#%]+)", path)
        if a is not None and m:
            got = a.cards.prd(m.group(1))
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        m = re.fullmatch(r"/api/prd-room/([^/?#%]+)", path)            # SPEC_PRD_ROOM: the PRD room of one PRD job, read only, GET only
        if a is not None and m:
            got = a.cards.prd_room(m.group(1))
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        m = re.fullmatch(r"/api/cards/queue/([^/?#%]+)", path)
        if a is not None and m:
            got = a.cards.queue(m.group(1))
            if got is not None:
                got["t4b"] = a.steps.state(m.group(1))                  # SPEC_CHAT_T4B: the button the same builders would let through
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        m = re.fullmatch(r"/api/approve/prd/([^/?#%]+)", path)         # SPEC_KARTU_SETUJU: the plan card, read only, GET only
        if a is not None and m:
            got = a.approve.plan(m.group(1))
            if got is not None:
                got["t4"] = a.plans.state(m.group(1))                    # SPEC_CHAT_T4A 10 item 10: the button the same builders would let through
                got["accept"] = a.accept.state(m.group(1))               # SPEC_ACCEPT_PLAN: the one-card button
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        m = re.fullmatch(r"/api/approve/code/([^/?#%]+)", path)        # SPEC_KARTU_SETUJU 5b: the install card, read only, GET only
        if a is not None and m:
            got = a.approve_code.code(m.group(1))
            if got is not None:
                got["apply"] = a.apply_reply.state(m.group(1))                  # SPEC_CHAT_APPLY_REPLY: the button the same builders would let through
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        m = re.fullmatch(r"/api/diff/([^/?#%]+)", path)                         # SPEC_CHAT_APPLY_REPLY 12 F7: the whole patch as text, or why it cannot be shown whole; GET only
        if a is not None and m:
            try:
                full, text, why = a.apply_reply.patch_text(m.group(1))
            except Refusal as e:
                return self._refuse(e.status, e.why)
            return self._json(200, {"job": m.group(1), "sha": full, "sha12": (full or "")[:12], "text": text, "why": why})
        if a is not None and path == "/api/pread":
            return self._json(200, a.pread_list())
        m = re.fullmatch(r"/api/pread/([^/?#%]+)", path)
        if a is not None and m:
            got = a.project_research_thread(m.group(1))
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        if a is not None and path == "/api/research":
            return self._json(200, a.research_list())
        m = re.fullmatch(r"/api/research/([^/?#%]+)", path)
        if a is not None and m:
            got = a.research_thread(m.group(1))
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        if path == "/api/status":
            return self._json(200, self.chat.status())
        if path == "/api/threads":
            return self._json(200, self.chat.threads())
        m = re.fullmatch(r"/api/threads/([^/?#%]+)", path)
        if m:
            got = self.chat.thread(m.group(1))
            return self._json(200, got) if got is not None else self._refuse(404, "not found")
        return self._refuse(404, "not found")

    @_serial
    def do_POST(self):
        a = self.chat.actions
        if a is None or self.path not in POST_ROUTES:
            return self._not_allowed()
        route = POST_ROUTES[self.path]
        rec = {"route": route}
        try:
            self._post(a, route, rec)
        except Refusal as r:
            self.close_connection = True
            self._audit(a, **rec, refused=r.gate, why=r.why)
            self._refuse(r.status, r.why)
        except Exception as e:                               # never a bare traceback to the client, and the connection ends
            self.close_connection = True
            if rec.get("executed"):                          # the action ran and its answer could not be written: say so
                self._audit(a, **{k: v for k, v in rec.items() if k != "executed"}, note="the reply could not be written",
                            why=type(e).__name__)
            else:
                self._audit(a, **rec, refused="error", why=type(e).__name__)
            self._refuse(500, "the chat could not do that")

    def _audit(self, a, **rec):
        """One audit line; a client's text is cut first (the job id, the reason of a refusal), never the token or a message."""
        rec = {k: (v[:AUDIT_STR] if isinstance(v, str) else v) for k, v in rec.items()}
        try:
            a.audit(**rec)
            return True
        except OSError:
            return False

    def _post(self, a, route, rec):
        """The gates in order (11.1, 11.10, 11.14); the body is read only after the cheap ones passed."""
        if not self._host_ok():
            raise Refusal(421, "host", "wrong host")
        if self.headers.get("Origin") not in self.origins or len(self.headers.get_all("Origin") or []) != 1:
            raise Refusal(403, "origin", "this request did not come from the chat's own page")
        sites = self.headers.get_all("Sec-Fetch-Site") or []
        if len(sites) > 1 or (sites and sites[0] not in ("same-origin", "none")):
            raise Refusal(403, "origin", "a cross-site request")
        if (self.headers.get_all("Content-Type") or []) != ["application/json"]:
            raise Refusal(415, "type", "the body must be application/json")
        try:
            length = int(self.headers.get("Content-Length") or "")
        except ValueError:
            raise Refusal(411, "length", "a Content-Length is required") from None
        if not 0 < length <= BODY_MAX:
            raise Refusal(413, "length", "the body is empty or too large")
        try:
            body = strict_json(self.rfile.read(length))
        except (ValueError, UnicodeDecodeError, OSError) as e:
            raise Refusal(400, "form", f"not a JSON object with different keys ({type(e).__name__})") from None
        if route == "prepare":
            self._prepare(a, body, rec)
        elif route == "manager_turn":
            self._manager_turn(a, body, rec)
        elif route in ("topic_rename", "topic_archive"):
            self._topic_note(a, route, body, rec)
        else:
            self._confirm(a, body, rec)

    def _topic_note(self, a, kind, body, rec):
        """A rename or an archive of a topic in the drawer (SPEC_CHAT_SIDE_TOPICS 3): one tap, no card, no token, no CLI, no money. Every cheap refusal first, then the `attempt` line (no write
        without it), then the write of the chat's own notes file, then the `ok` line. The audit holds the topic and, for a rename, the title's length and sha256: never the text."""
        rec.update(action=kind)
        if isinstance(body.get("topic"), str):
            rec["topic"] = body["topic"][:AUDIT_STR] if UI_ID.fullmatch(body["topic"]) else "bad"
        tid, vals = a.topic_note_check(kind, body)
        if kind == "topic_rename":
            rec.update(title_chars=len(vals["title"]), title_sha256=hashlib.sha256(vals["title"].encode("utf-8")).hexdigest())
        else:
            rec.update(archived=vals["archived"])
        if not self._audit(a, **rec, attempt=kind):
            raise Refusal(503, "audit", "the audit could not be written: nothing was changed")
        out = a.topic_note_apply(kind, tid, vals)
        rec["executed"] = True
        self._audit(a, **{**rec, "ok": kind, "changed": out["changed"]})
        self._json(200, out)

    def _manager_turn(self, a, body, rec):
        """One message to the foreman (SPEC_CHAT_MANAGER_P1 5): exactly {session, message}; every gate of the route, ONE audit line BEFORE the run starts (no text), then the one argv
        `argus manager turn JOB --message-file F --via ui --key-file K --yes`. No token, no card, no confirm: the session was confirmed once."""
        if set(body) != {"session", "message"} or not all(isinstance(body[k], str) for k in body):
            raise Refusal(400, "form", "a turn carries the session and the message and nothing else")
        rec.update(action="manager_turn", job=body["session"][:AUDIT_STR])
        a.manager_turn_check(body["session"], body["message"])
        if not self._audit(a, **rec, attempt="manager_turn"):
            raise Refusal(503, "audit", "the audit could not be written: nothing was run")
        out = a.manager_turn_start(body["session"], body["message"])
        rec["executed"] = True
        self._audit(a, **{**rec, "ok": "manager_turn"})
        self._json(200, out)

    def _prepare(self, a, body, rec):
        action = body.get("action")
        params = {k: v for k, v in body.items() if k != "action"}
        if set(params) - PARAMS or any(not isinstance(v, str) for v in params.values()):
            raise Refusal(400, "form", "unknown or non-text fields")
        rec.update(action=action if isinstance(action, str) else None, job=params.get("job") or None)
        if action in ("queue_step", "draft_approve", "draft_redraft") and isinstance(params.get("queue"), str):
            rec["queue"] = params["queue"][:AUDIT_STR]
        if "sha" in params:
            if action in ACTIONS and not action.startswith("job_") and action != "code_apply":       # code_apply: the sha12 the human was shown, an equality check (SPEC_CHAT_APPLY_REPLY 12 F4, F6)
                raise Refusal(400, "form", "only a decision of a job takes a draft sha")
            rec["sha"] = params["sha"]
        if "source_job" in params:
            rec["source_job"] = params["source_job"] if UI_ID.fullmatch(params["source_job"]) else "bad"     # a new free-text channel: only an id is written
            rec["source_turn"] = int(params["source_turn"]) if params.get("source_turn", "").isascii() and params.get("source_turn", "").isdigit() and len(params["source_turn"]) <= 3 else -1
        if "auto" in params:                                                        # SPEC_FOREMAN_AUTO_READ: the audit says the page asked for an automatic start
            rec["via_auto"] = "explicit" if params["auto"] == "explicit" else "bad"
        if "topic" in params:                                                       # SPEC_FOREMAN_TOPICS: only a validated id is written; the title stays in the card and its digest
            rec["topic"] = params["topic"] if UI_ID.fullmatch(params["topic"]) else "bad"
        out, digest = a.prepare(action, params)
        if not self._audit(a, **rec, ok="prepare", digest=digest):
            a.prepared.pop(out["token"], None)             # a token that was never given out is not kept either
            raise Refusal(503, "audit", "the audit could not be written: nothing was prepared")
        self._json(200, out)

    def _confirm(self, a, body, rec):
        if set(body) != {"token"} or not isinstance(body["token"], str):
            raise Refusal(400, "form", "a confirm carries the token and nothing else")
        action, card, rp, digest = a.confirm(body["token"])
        rec.update(action=action, job=card.get("job"), digest=digest)
        if action == "queue_go":                                          # the audit net of the daily cap reads these (SPEC_CHAT_T4A 10 item 6); the reason only as a hash
            rec.update(queue=card["queue"], usd=card["queue_usd"])
            if card.get("reason"):
                rec["reason_sha256"] = hashlib.sha256(card["reason"].encode()).hexdigest()
        if action == "plan_accept":                                       # SPEC_ACCEPT_PLAN 6: the attempt line says the money the card asks for; the line before the second command carries the queue
            rec.update(usd=card["queue_usd"], stage=",".join(card["stage"]), auto_next=card["auto_next"])
            if card.get("queue"):
                rec["queue"] = card["queue"]
            if card.get("reason"):
                rec["reason_sha256"] = hashlib.sha256(card["reason"].encode()).hexdigest()
        if action in ("queue_step", "draft_approve", "draft_redraft"):    # SPEC_CHAT_T4B 5: the audit net of the daily cap reads usd (non-zero only outside the 24 hours)
            rec.update(queue=card["queue"], item=card["item"], usd=a.exposure_of(card))
            if action == "draft_redraft":                                 # SPEC_CHAT_REDRAFT: the note only as a hash and a length, never its text (the card and its digest hold it)
                rec.update(note_sha256=hashlib.sha256(card["human_note"].encode()).hexdigest(), note_chars=len(card["human_note"]), after=card["after"])
            if card.get("draft_sha"):
                rec["sha"] = card["draft_sha"][:12]
            r = card.get("readers") if isinstance(card.get("readers"), dict) else {}
            if action == "draft_approve" and r.get("auto") is True:       # F59: the readers' money is in usd above; this says why
                rec.update(readers_auto=True, readers_cap_usd=r.get("cap_usd"))
        if action == "project_research_new":                              # SPEC_PROJECT_RESEARCH_PR3 Rev 1: the audit net of the daily cap reads usd; the project and the commit say what was asked
            rec.update(repo=card["repo"], commit=card["commit"][:12], usd=a.exposure_of(card))
        if action == "prd_new" and card.get("counts"):                    # SPEC_K2_STEP1 PR 2b: a PRD about a text-only repository: the audit says which repository and commit went to the provider
            rec.update(repo=card["repo"], commit=card["commit"][:12])
        if action == "job_approve":                                       # SPEC_CHAT_JOB_APPROVE rev 1: the audit net of the daily cap reads usd (non-zero only for a start the cap does not book)
            rec.update(usd=a.exposure_of(card))
            r = card.get("readers") if isinstance(card.get("readers"), dict) else {}
            if r.get("auto") is True:                                     # SPEC_AUTO_PATCH_READERS 3.4/3.6: the readers' money is in usd above; this says why
                rec.update(readers_auto=True, readers_cap_usd=r.get("cap_usd"))
        if action == "code_apply" and card.get("allow_failed"):           # SPEC_CHAT_ALLOW_FAILED_EXAMPLES Rev 1, 6: the ids the human accepted as failed (the reason stays a hash, below)
            rec.update(allow=list(card["allow_failed"]))
        if action == "code_apply" and card.get("then_step"):              # SPEC_ACCEPT_PLAN 4: the confirmed card says the next issue's drafter starts after the install
            rec.update(then_queue=card["then_step"]["queue"], then_item=card["then_step"]["item"])
        if action == "examples_accept":                                      # SPEC_CHAT_EXAMPLES_READ 9 (Rev 3, 5): no money; the items and the reason only as a hash, never its text
            rec.update(usd=0.0, items=[x["n"] for x in card["items"]], reason_sha256=hashlib.sha256(card["reason"].encode()).hexdigest())
        if action in ("prd_reply", "patch_read_run", "code_apply", "examples_read_run"):          # SPEC_CHAT_APPLY_REPLY 12 F3: the audit net of the daily cap reads usd of a reply or a reading; the reason only as a hash
            rec.update(usd=a.exposure_of(card))
            if card.get("reason"):
                rec["reason_sha256"] = hashlib.sha256(card["reason"].encode()).hexdigest()
        if card.get("sha12"):
            rec["sha"] = card["sha12"]
        if card.get("continues"):                                         # SPEC_FOREMAN_TOPICS: the session the new one continues (an id)
            rec["continues"] = card["continues"]
        if card.get("source"):                                            # SPEC_CHAT_MANAGER 13.6: the audit tells a form from a proposal from one the human typed
            rec.update(source="manager", source_job=card["source"]["job"], source_turn=card["source"]["turn"], edited=card["source"]["edited"], evidence=card["source"].get("evidence") is True, **({"via_auto": "explicit"} if card["source"].get("auto") == "explicit" else {}))
        if not self._audit(a, **rec, attempt="confirm"):
            raise Refusal(503, "audit", "the audit could not be written: nothing was run")
        a.last_exit = None
        try:
            out = a.execute(action, card, rp)
        finally:
            if a.last_exit is not None:
                rec["exit"] = a.last_exit
        rec["executed"] = True
        if action == "plan_accept":                                       # where it got to, in the line after the run
            rec.update(queue=out.get("queue"), released=out.get("released"), started=out.get("started"), stopped_at=out.get("stopped_at"))
        self._audit(a, **{**rec, "ok": "confirm", "job": out.get("job")})
        self._json(200, out)

    def _not_allowed(self):
        if not self._host_ok():
            return self._refuse(421, "wrong host")
        self.close_connection = True                         # a body we never read must not be taken for the next request
        self.send_response(405)
        self.send_header("Allow", "GET")
        self.send_header("Content-Length", "0")
        self.end_headers()



def server(chat, port=PORT, public=PORT):
    """port: where to bind (0 in tests); public: the port the chat is known by (13.4), which decides Host, Origin and the CSP."""
    hosts = tuple(f"{n}:{public}" for n in names_for(public))
    handler = type("Bound", (Handler,), {"chat": chat, "hosts": hosts, "origins": tuple(f"http://{h}" for h in hosts),
                                         "hdrs": headers_for(public)})
    return _Server((BIND, port), handler)


def serve(jobs_dir, cfg=None, config_path=None, load=None, port=PORT, queues_dir=None):
    """cfg: the config at start, only to decide whether the issue writer's actions are on; they read the config again for every
    prepare and confirm (load, or the file of config_path), so a card shows what the CLI will read. A config that cannot be
    read at start leaves the chat read only (C1), it does not stop it."""
    from router.chat_actions import Actions
    actions = Actions(jobs_dir, load or (lambda: cfg), config_path=config_path, queues_dir=queues_dir)   # always (13.7 item 5): reject and abandon need no config
    chat = Chat(jobs_dir, actions=actions)
    try:
        actions.budget.warm()                                       # the first read of every ledger happens here, not inside the first request
    except Exception as e:                                          # the meters are read only: a failure here must not stop the chat
        print(f"budget meters not warmed: {type(e).__name__}", flush=True)
    srv = server(chat, port=port, public=port)
    print(f"argus chat on http://{BIND}:{port} (jobs {jobs_dir})", flush=True)
    srv.serve_forever()
