"""F50: the live progress line of a running step (the drafter, the agent, the two patch readers, the issue writer), read from the harness's own files only.

Everything is counted from the event files a run writes (`runs/<run>/events.jsonl`, the job's `patch_read_ledger.jsonl`): numbers of events by their fixed names, the last tool by its fixed
name, the seconds since the stage started. No model text, no file name, no target of a tool reaches the line. Files are read through directory descriptors and never through a link (the
way the rest of the chat reads a job), at most MAX_BYTES of each; a file that cannot be read gives no line. Nothing here writes anything.
"""
import json
import os
import stat

from router import stage_data as sd

MAX_BYTES = 3 * 1024 * 1024
READ_TOOLS = ("read_file", "search_files", "list_files", "list_dir", "glob", "grep")
DOING = {"edit_file": "editing the code", "run_validation": "running the tests", "read_file": "reading the code", "search_files": "reading the code"}


def when(seconds):
    s = max(0, int(seconds))
    return f"{s // 60} min {s % 60} s" if s >= 60 else f"{s} s"


def _tail_lines(dir_fd, name):
    """The JSON objects of the lines of a regular file (never a link), the last MAX_BYTES of it when it is larger (a cut first line is skipped); [] when it cannot be read."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dir_fd)
    except OSError:
        return []
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return []
        start = max(0, st.st_size - MAX_BYTES)
        os.lseek(fd, start, os.SEEK_SET)
        raw = os.read(fd, MAX_BYTES + 1)
    except OSError:
        return []
    finally:
        os.close(fd)
    lines = raw.decode("utf-8", "replace").splitlines()
    if start:
        lines = lines[1:]
    out = []
    for ln in lines:
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if isinstance(e, dict):
            out.append(e)
    return out


class Progress:
    def __init__(self, a):
        self.a = a

    def _open(self, job_id, *sub):
        """The directory fds of jobs/<job_id>[/runs/<run>] opened one name at a time, or None; the caller closes them with `_close`."""
        fds = []
        try:
            fds.append(os.open(self.a.jobs_dir, os.O_RDONLY | os.O_DIRECTORY))
            for name in (job_id, *sub):
                fds.append(sd._open_dir(name, fds[-1]))
            return fds
        except OSError:
            self._close(fds)
            return None

    @staticmethod
    def _close(fds):
        for fd in fds:
            try:
                os.close(fd)
            except OSError:
                pass

    def _open_stage(self, data):
        """(kind, run_id, seconds since it started) of the stage that is running (no status yet, the newest), or None."""
        from router.chat_actions import parse_time
        stages = data.get("stages") if isinstance(data.get("stages"), dict) else {}
        best = None
        for name, st in stages.items():
            if isinstance(st, dict) and st.get("status") is None and isinstance(st.get("run_id"), str) and self.a.RUN_NAME.fullmatch(st["run_id"]):
                if best is None or (len(name), name) > (len(best[0]), best[0]):
                    best = (name, st)
        if best is None:
            return None
        st = best[1]
        try:
            since = max(0.0, self.a.clock() - parse_time(st["started_at"]))
        except (KeyError, TypeError, ValueError):
            since = None
        return st.get("kind"), st["run_id"], since

    def _events(self, job_id, run_id):
        fds = self._open(job_id, "runs", run_id)
        if fds is None:
            return []
        try:
            return _tail_lines(fds[-1], "events.jsonl")
        finally:
            self._close(fds)

    def code(self, code_id, data, state):
        """The line of a code job in DRAFTING or AGENT_RUNNING, from its running stage's events; None when there is none to show."""
        try:
            got = self._open_stage(data)
            if got is None:
                return None
            kind, run_id, since = got
            ev = self._events(code_id, run_id)
            if not ev:
                return None
            tools = [e.get("tool") for e in ev if e.get("event") == "tool_call"]
            calls = sum(1 for e in ev if e.get("event") == "llm_call")
            t = f" {when(since)} so far:" if since is not None else ""
            if state == "DRAFTING" and kind == "draft":
                files = sum(1 for x in tools if x in READ_TOOLS)
                return {"line": f"Writing the tests and the plan.{t} looked at {files} files, {calls} model calls."}
            if state == "AGENT_RUNNING" and kind == "agent":
                edits, runs = tools.count("edit_file"), tools.count("run_validation")
                last = DOING.get(tools[-1]) if tools else None
                return {"line": f"Writing the code{' (' + last + ')' if last else ''}.{t} {edits} edits, tests run {runs} times, {calls} model calls."}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None
        return None

    def readers(self, code_id, since_s=None):
        """The line while the two patch readers read (the job's own readings ledger): which reader is going; None when the ledger says nothing."""
        try:
            fds = self._open(code_id)
            if fds is None:
                return None
            try:
                ev = _tail_lines(fds[-1], "patch_read_ledger.jsonl")
            finally:
                self._close(fds)
            started = [e for e in ev if e.get("event") == "llm_call_started"]
            done = [e for e in ev if e.get("event") == "llm_call"]
            if not started:
                return {"line": "The two patch readers are getting ready."}
            # SPEC_READER_NO_VERDICT_RETRY: a reader asked again makes a second call of the same model: count readers by model, and "both have read" only when no call is in flight
            named = all(e.get("model") for e in started + done)
            n_started = len({e["model"] for e in started}) if named else len(started)
            n_done = len({e["model"] for e in done}) if named else len(done)
            in_flight = len(started) > len(done)
            which = min(2, max(n_started, 1))
            return {"line": f"Reader {which} of 2 is reading the patch." if (n_done < 2 or in_flight) else "Both readers have read the patch."}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None

    def writer(self, issue_id, data):
        """The line while the issue writer works (a WRITING issue): its running stage's events."""
        try:
            got = self._open_stage(data)
            if got is None:
                return None
            _kind, run_id, since = got
            ev = self._events(issue_id, run_id)
            if not ev:
                return None
            calls = sum(1 for e in ev if e.get("event") == "llm_call")
            t = f" {when(since)} so far:" if since is not None else ""
            return {"line": f"The writer is reading the repository and drafting the issue.{t} {calls} model calls."}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None
