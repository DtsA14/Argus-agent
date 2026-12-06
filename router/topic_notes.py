"""The notes of the topic drawer (SPEC_CHAT_SIDE_TOPICS 2, Rev 1 items 2-4): a rename and an archive flag per topic, in one file the chat owns.

`{"v": 1, "topics": {"<topic id>": {"title": "<text>", "archived": true}}}` in `<chat state dir>/topic_meta.json`. The session job.json files are never touched. Reads never
raise (a missing file is empty; a damaged one is empty AND `damaged()` says so, and a write over it is refused). A write is: flock, read again, change one entry, a 0600 `.part`
written and fsynced, `os.replace`, fsync of the directory.
"""
import fcntl
import json
import os
import re
import stat

FILE = "topic_meta.json"
SIZE_MAX = 256 * 1024                  # SAFETY: a larger file is damaged (read at most this + 1 bytes)
ENTRIES_MAX = 200                      # SAFETY: renamed or archived topics kept; a new id past it is refused
UI_ID = re.compile(r"j[0-9]{8}_[0-9]{6}_[0-9a-f]{4}")


class Damaged(Exception):
    """The file exists and cannot be trusted: a write would destroy what is there."""


class Full(Exception):
    """The entry limit."""


def _clean(raw, title_ok):
    """{id: {"title"?, "archived"?}} from a parsed object, one entry at a time: whatever is not exactly right is left out."""
    out = {}
    topics = raw.get("topics") if isinstance(raw, dict) else None
    if not isinstance(topics, dict):
        return out
    for tid, e in topics.items():
        if not isinstance(tid, str) or not UI_ID.fullmatch(tid) or not isinstance(e, dict):
            continue
        item = {}
        t = e.get("title")
        if isinstance(t, str) and title_ok(t):
            item["title"] = t
        if e.get("archived") is True:
            item["archived"] = True
        if item:
            out[tid] = item
    return out


class TopicNotes:
    def __init__(self, directory, title_ok):
        """`directory`: the chat's state directory, given by the caller at call time (never a module constant). `title_ok(text) -> bool`: the title rules of the chat."""
        self.dir = str(directory)
        self.path = os.path.join(self.dir, FILE)
        self.title_ok = title_ok

    # ---- reading ------------------------------------------------------------------------------------------------------

    def _load(self):
        """(entries, damaged): the file as it is now."""
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            return {}, False
        except OSError:
            return {}, True                                                   # a symlink, a directory, no permission: not a file to trust
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return {}, True
            data = os.read(fd, SIZE_MAX + 1)
        except OSError:
            return {}, True
        finally:
            os.close(fd)
        if len(data) > SIZE_MAX:
            return {}, True
        try:
            raw = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError, RecursionError):
            return {}, True
        v = raw.get("v") if isinstance(raw, dict) else None
        if not isinstance(raw, dict) or not isinstance(v, int) or isinstance(v, bool) or v != 1 or not isinstance(raw.get("topics"), dict):
            return {}, True
        return _clean(raw, self.title_ok), False

    def read(self):
        """{id: {"title"?, "archived"?}}; never raises; {} when the file is missing or damaged."""
        try:
            return self._load()[0]
        except Exception:
            return {}

    def damaged(self):
        try:
            return self._load()[1]
        except Exception:
            return True

    # ---- writing ------------------------------------------------------------------------------------------------------

    def update(self, tid, *, title=None, clear_title=False, archived=None, exists=None):
        """Change one topic's entry and return (entry now, changed). `title` sets it, `clear_title` removes it, `archived` True/False sets or clears the flag. `exists(id) -> bool`
        says which ids still have a job directory (the others are dropped on the write). Raises Damaged (the file cannot be trusted), Full (a new id past ENTRIES_MAX) or OSError."""
        if not UI_ID.fullmatch(tid):
            raise ValueError("not a topic id")
        os.makedirs(self.dir, mode=0o700, exist_ok=True)
        lock = os.open(os.path.join(self.dir, FILE + ".lock"), os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            entries, damaged = self._load()
            if damaged:
                raise Damaged()
            before = dict(entries.get(tid) or {})
            cur = dict(before)
            if clear_title:
                cur.pop("title", None)
            elif title is not None:
                cur["title"] = title
            if archived is True:
                cur["archived"] = True
            elif archived is False:
                cur.pop("archived", None)
            if cur == before:
                return cur, False
            if cur:
                if tid not in entries and len(entries) >= ENTRIES_MAX:
                    if exists is not None:                                    # pruning first: an id whose job directory is gone is not in use
                        entries = {k: v for k, v in entries.items() if exists(k)}
                    if len(entries) >= ENTRIES_MAX:
                        raise Full()
                entries[tid] = cur
            else:
                entries.pop(tid, None)
            if exists is not None:
                entries = {k: v for k, v in entries.items() if k == tid or exists(k)}
            self._write(entries)
            return cur, True
        finally:
            os.close(lock)                                                    # closing the descriptor drops the flock

    def _write(self, entries):
        part = self.path + ".part"
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        try:
            os.fchmod(fd, 0o600)                                              # a stale .part keeps its old mode otherwise
            data = json.dumps({"v": 1, "topics": entries}, ensure_ascii=False, sort_keys=True).encode("utf-8")
            while data:
                data = data[os.write(fd, data):]
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(part, self.path)
        dfd = os.open(self.dir, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
