"""SPEC_PRD_CHECKS_H8_H10, H10: a call written in an issue is compared with the signature of the function in the repository at the PRD's commit.

A WARN, never a BLOCK, and never an exception: whatever cannot be read (no repository, a git failure, a syntax error, a name defined twice, a decorated function, a
class of that name, a call that does not parse) adds nothing. Only two kinds of mismatch are reported: more positional arguments than the function takes, and a
keyword the function does not have; a missing argument is often prose (`dispatch()`), so it is not reported. Files under tests/ and test_*.py / conftest.py are not
definitions (a test helper may share a name with the code). Reads through git at the commit, never a working tree."""
import ast
import re

from acceptance import intake
from router import issue as ri

FILES_MAX, FILE_BYTES, TOTAL_BYTES = 2000, 1 << 20, 20 << 20
FINDINGS_MAX = 10
LS = re.compile(rb"^(\d{6}) (\w+) ([0-9a-f]{40}) +(\d+|-)\t(.+)$", re.S)
LEFT = r"(?<![A-Za-z0-9_.@~\\$-])"
NAME_CALL = re.compile(LEFT + r"([A-Za-z_][A-Za-z0-9_]*)\(")
TEST_DIRS = {"tests", "test"}


def _is_test(path):
    parts = path.split("/")
    base = parts[-1]
    return any(p in TEST_DIRS for p in parts[:-1]) or base.startswith("test_") or base.endswith("_test.py") or base == "conftest.py"


def _python_blobs(path, commit):
    """[(path, sha)] of the regular .py blobs of the commit that are not tests; [] when over a cap (the whole check is then skipped)."""
    out = intake.git(path, "ls-tree", "-r", "-z", "-l", "--full-tree", commit, clean=True)
    blobs, total = [], 0
    for entry in out.split(b"\0"):
        m = LS.match(entry) if entry else None
        if not m or m.group(2) != b"blob" or m.group(1) not in (b"100644", b"100755"):
            continue
        name = m.group(5).decode("utf-8", errors="replace")
        if not name.endswith(".py") or _is_test(name):
            continue
        size = int(m.group(4))
        if size > FILE_BYTES:
            continue
        total += size
        blobs.append((name, m.group(3).decode()))
        if len(blobs) > FILES_MAX or total > TOTAL_BYTES:
            return []
    return blobs


def _contents(path, blobs):
    """{sha: bytes} through one `git cat-file --batch`."""
    shas = sorted({s for _, s in blobs})
    raw = intake.git(path, "cat-file", "--batch", data=("\n".join(shas) + "\n").encode(), clean=True)
    out, pos = {}, 0
    while pos < len(raw):
        end = raw.index(b"\n", pos)
        head = raw[pos:end].split()
        if len(head) != 3 or head[1] != b"blob":
            return {}
        n = int(head[2])
        out[head[0].decode()] = raw[end + 1:end + 1 + n]
        pos = end + 1 + n + 1
    return out


def definitions(path, commit):
    """{name: (file, line, ast.arguments)} of the module-level functions defined exactly once, undecorated, with no class of that name anywhere."""
    blobs = _python_blobs(path, commit)
    if not blobs:
        return {}
    data = _contents(path, blobs)
    seen, classes = {}, set()
    for name, sha in blobs:
        try:
            tree = ast.parse(data[sha].decode("utf-8"))
        except (KeyError, UnicodeDecodeError, SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                classes.add(node.name)
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                seen.setdefault(node.name, []).append((name, node.lineno, node.args, bool(node.decorator_list)))
    return {n: v[0][:3] for n, v in seen.items() if len(v) == 1 and not v[0][3] and n not in classes and not n.startswith("__")}


def _call_at(text, start):
    """The source of the call whose '(' is at text[start - 1 ...]: up to the matching ')' on the same stretch of text, or None."""
    depth, quote = 0, None
    for i in range(start - 1, min(len(text), start + 400)):
        c = text[i]
        if quote:
            if c == quote:
                quote = None
            continue
        if c in "'\"":
            quote = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                return text[start - 1:i + 1]
    return None


def _mismatch(call_src, args):
    """A reason, or None: the call (text after the name) against ast.arguments."""
    try:
        call = ast.parse("f" + call_src, mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    if not isinstance(call, ast.Call) or any(isinstance(a, ast.Starred) for a in call.args) or any(k.arg is None for k in call.keywords):
        return None
    positional = [*args.posonlyargs, *args.args]
    if len(call.args) > len(positional) and args.vararg is None:
        takes = "no argument" if not positional else f"at most {len(positional)} positional argument(s)"
        return f"gives {len(call.args)} positional argument(s) but the function takes {takes}"
    names = {a.arg for a in [*args.args, *args.kwonlyargs]}
    for k in call.keywords:
        if k.arg not in names and args.kwarg is None:
            return f"uses the keyword `{k.arg}`, which the function does not have"
    return None


def findings(cfg, repo, commit, texts):
    """[(item number, text)] WARN findings for the calls written in the issue texts; [] on anything unexpected (never raises)."""
    try:
        path, _env = ri.repo_of(cfg, repo)
        defs = definitions(path, commit)
        if not defs:
            return []
        out = []
        for i, text in enumerate(texts, 1):
            seen = set()
            for m in NAME_CALL.finditer(text):
                name = m.group(1)
                if name not in defs:
                    continue
                src = _call_at(text, m.end())
                if src is None or (name, src) in seen:
                    continue
                seen.add((name, src))
                file, line, args = defs[name]
                why = _mismatch(src, args)
                if why:
                    out.append((i, f"item {i}: `{name}{src}` {why}: {file}:{line} `def {name}({ast.unparse(args)})`; if the issue means to change the signature, say so; otherwise fix the call"))
                    if len(out) >= FINDINGS_MAX:
                        return out
        return out
    except Exception:                                   # a check that only advises must never stop a PRD
        return []
