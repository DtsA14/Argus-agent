"""SPEC_EXAMPLE_PYTHONPATH (PENDING H7): the example runner puts the repository's own pytest `pythonpath` on the path, so an example can import a `src` layout
package as the repository's tests do. Anything odd (outside the root, absolute, missing, damaged file) is ignored."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_examples import good, runner  # noqa: E402
from codetask import examples as ex  # noqa: E402


def tree(tmp_path, pyproject, *, pkg_dir="src"):
    root = tmp_path / "tree"
    (root / pkg_dir / "demo_pkg").mkdir(parents=True)
    (root / pkg_dir / "demo_pkg" / "__init__.py").write_text("def answer():\n    return 42\n")
    if pyproject is not None:
        (root / "pyproject.toml").write_text(pyproject)
    return str(root)


def run(root):
    e = good(setup="from demo_pkg import answer", run="answer()", expect=42)
    return ex.run_pass([e], runner(root), root=root, python=sys.executable)["e1"]


def test_a_src_layout_package_imports_when_pyproject_names_src(tmp_path):
    r = run(tree(tmp_path, '[tool.pytest.ini_options]\npythonpath = ["src"]\n'))
    assert r["ok"] is True and r["value"] == 42


def test_without_pyproject_the_package_in_src_is_not_importable_as_before(tmp_path):
    r = run(tree(tmp_path, None))
    assert r["ok"] is False and r["error"] == "ModuleNotFoundError"


def test_a_pythonpath_that_leaves_the_root_is_ignored(tmp_path):
    outside = tmp_path / "outside"
    (outside / "demo_pkg").mkdir(parents=True)
    (outside / "demo_pkg" / "__init__.py").write_text("def answer():\n    return 42\n")
    for i, bad in enumerate(('"../outside"', f'"{outside}"', '"src/../../outside"')):
        root = tmp_path / f"w{i}"
        root.mkdir()
        (root / "pyproject.toml").write_text(f"[tool.pytest.ini_options]\npythonpath = [{bad}]\n")
        r = run(str(root))
        assert r["ok"] is False and r["error"] == "ModuleNotFoundError", bad


def test_a_missing_directory_a_string_or_a_damaged_file_is_ignored(tmp_path):
    for i, text in enumerate(('[tool.pytest.ini_options]\npythonpath = ["nope"]\n', '[tool.pytest.ini_options]\npythonpath = "src"\n',
                              '[tool.pytest.ini_options]\npythonpath = [1, null]\n'.replace("null", "2"), "this is not toml [[[")):
        r = run(tree(tmp_path / f"c{i}", text))
        assert r["ok"] is False and r["error"] == "ModuleNotFoundError", text


def test_a_pythonpath_is_taken_only_up_to_eight_entries(tmp_path):
    many = ", ".join(['"d%d"' % i for i in range(8)] + ['"src"'])
    r = run(tree(tmp_path, f"[tool.pytest.ini_options]\npythonpath = [{many}]\n"))
    assert r["ok"] is False


def test_a_flat_package_at_the_root_still_imports_and_the_root_comes_first(tmp_path):
    root = tree(tmp_path, '[tool.pytest.ini_options]\npythonpath = ["src"]\n')
    (Path(root) / "demo_pkg").mkdir()
    (Path(root) / "demo_pkg" / "__init__.py").write_text("def answer():\n    return 7\n")
    assert run(root)["value"] == 7
