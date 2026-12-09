"""SPEC_DRAFT_EXACT_SHAPE: the exact shapes a drafted test asserts (advisory; the draft review shows them, nothing is refused).

pos-kafe, 2026-12-07 to 2026-12-09: a drafted test asserted `keys == ["product_name", "unit_price", "qty", "line_total"]`; a later issue added a key to that dict and the
old test, protected from the agent, made the issue impossible until a person loosened it (issue 8: three failed attempts). A test that asserts an EXACT list, set or dict of
names is a trap for every later issue that extends the thing; the drafter's prompt now says to assert that names are contained, and this module lists the ones that still are.

Pure: it parses text with `ast`, runs nothing, reads nothing else, and never raises (anything unreadable is "no finding"). It is a heuristic and says so: a shape that the issue
itself fixes is a fine exact assert, and a comparison it cannot see (a helper, a loop) is not listed."""
import ast
import re
import textwrap

MIN_NAMES = 3                  # a literal of fewer names is more often a fixed answer ({"id": 1, "ok": True}) than a shape that grows
SHOWN_MAX = 10
CONSTANT = re.compile(r"(?:EXPECTED_\w+|\w*_(?:KEYS|COLUMNS|FIELDS|TABLES))")


def _names(node):
    """The strings of a list, tuple, set or dict (keys) literal of at least MIN_NAMES plain strings, else None."""
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        elts = list(node.elts)
    elif isinstance(node, ast.Dict):
        elts = [k for k in node.keys if k is not None]
    else:
        return None
    if len(elts) >= MIN_NAMES and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in elts):
        return [e.value for e in elts]
    return None


def hits(code):
    """[(line, test name, description)] of the `==` comparisons of the test functions of `code` against an exact literal of names or a constant named like one
    (EXPECTED_*, *_KEYS, *_COLUMNS, *_FIELDS, *_TABLES); in line order, at most SHOWN_MAX; [] for text that does not parse or is not text."""
    try:
        tree = ast.parse(textwrap.dedent(code))        # code a draft inserts into a class is still indented (drafter._appended)
        out, seen = [], set()
        for fn in ast.walk(tree):
            if not (isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name.startswith("test")):
                continue
            for node in ast.walk(fn):
                if not (isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], ast.Eq)):
                    continue
                other = {id(node.left): node.comparators[0], id(node.comparators[0]): node.left}
                for side in (node.left, node.comparators[0]):
                    if isinstance(other[id(side)], ast.Subscript) and isinstance(other[id(side)].slice, ast.Slice):
                        continue                    # `keys[:4] == [...]`: the old names first, the way the prompt asks for it
                    names = _names(side)
                    if names is not None:
                        what = f"an exact list, set or dict of {len(names)} names ({', '.join(names[:4])}{', ...' if len(names) > 4 else ''})"
                    elif isinstance(side, ast.Name) and CONSTANT.fullmatch(side.id):
                        what = f"the constant {side.id} as an exact shape"
                    else:
                        continue
                    if node.lineno not in seen:
                        seen.add(node.lineno)
                        out.append((node.lineno, fn.name, what))
                    break
        return sorted(out)[:SHOWN_MAX]
    except Exception:             # advisory: any failure is "no finding"
        return []
