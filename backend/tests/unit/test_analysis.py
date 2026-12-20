"""Static rules, diffs, citations and edits."""

import io
import tarfile
from pathlib import Path

import pytest

from kontexa.analysis.diff import parse_diff
from kontexa.analysis.static_rules import run_static_rules
from kontexa.core.secrets import find_secrets, redact_credentials
from kontexa.github.client import FULL_NAME
from kontexa.retrieval.grounding import verify_citations
from kontexa.retrieval.search import Evidence, query_terms
from kontexa.sandbox.commands import detect_commands
from kontexa.sandbox.docker import _archive
from kontexa.tasks.edits import EditError, apply_changes
from kontexa.tasks.planner import path_problem
from kontexa.tasks.schemas import ChangeSet, Edit, NewFile

BAD_PYTHON = {
    "mutable-default": "def f(a=[]):\n    pass\n",
    "swallowed-exception": "try:\n    f()\nexcept Exception:\n    pass\n",
    "bare-except": "try:\n    f()\nexcept:\n    log()\n",
    "dynamic-evaluation": "eval(data)\n",
    "shell-true": "run(cmd, shell=True)\n",
    "sql-injection": 'db.execute(f"SELECT * FROM t WHERE id = {x}")\n',
    "is-literal": "if x is 5:\n    pass\n",
    "unreachable-code": "def f():\n    return 1\n    g()\n",
    "unsafe-yaml-load": "yaml.load(text)\n",
    "tls-verification-disabled": "requests.get(url, verify=False)\n",
    "hardcoded-secret": 'db_password = "hunter2hunter2"\n',
    "hardcoded-credential": 'key = "AKIA' + "Q7" * 8 + '"\n',
}


@pytest.mark.parametrize("rule", BAD_PYTHON)
def test_python_rules_find_the_defect(rule: str) -> None:
    assert [f.rule_id for f in run_static_rules("python", BAD_PYTHON[rule])] == [rule]


def test_python_rules_accept_correct_code() -> None:
    code = (
        "def f(a=None, *, b=()):\n"
        "    try:\n        return g(a)\n    except KeyError:\n        pass\n"
        'db.execute("SELECT 1 WHERE id = :id", {"id": 1})\n'
        'db.execute("SELECT 1 " "FROM t")\n'
        "x is None\nx is True\n"
        'password = "changeme"\npassword = os.environ["DB_PASSWORD"]\n'
        "yaml.load(text, Loader=SafeLoader)\n"
    )
    assert run_static_rules("python", code) == []


@pytest.mark.parametrize(
    ("rule", "code"),
    [
        ("dynamic-evaluation", "eval(input);"),
        ("swallowed-exception", "try { f(); } catch (e) {}"),
        ("async-for-each", "items.forEach(async (x) => { await f(x); });"),
        ("nan-comparison", "if (x === NaN) {}"),
        ("sql-injection", "db.query(`SELECT * FROM t WHERE id = ${id}`);"),
    ],
)
def test_javascript_rules(rule: str, code: str) -> None:
    assert [f.rule_id for f in run_static_rules("typescript", f"\n{code}\n")] == [rule]
    assert run_static_rules("typescript", f"// {code}\n") == []


def test_diff_lines_are_numbered_like_the_new_file() -> None:
    diff = (
        "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,3 @@\n a\n+b\n c\n@@ -10 +11 @@\n-- old\n+new\n"
        "\\ No newline at end of file\n"
        "--- a/y.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-gone\n"
    )
    first, second = parse_diff(diff)
    assert first.added == {2, 11} and first.deletions == 1
    assert first.lines == {1: "a", 2: "b", 3: "c", 11: "new"}
    assert second.path == "y.py" and second.deleted


def test_secrets_are_found_and_redacted_without_moving_lines() -> None:
    text = "a\n-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----\nb"
    assert [(s.kind, s.line) for s in find_secrets(text)] == [("Private key", 2)]
    redacted = redact_credentials(text)
    assert "abc" not in redacted and redacted.count("\n") == text.count("\n")


def test_citations_must_lie_inside_the_evidence() -> None:
    evidence = [Evidence("1", "a.py", "python", 10, 20, None, "")]
    text, citations = verify_citations("[a.py:12-14] [a.py:19-25] [b.py:1] [a.py:14-12]", evidence)
    assert [(c["start_line"], c["end_line"]) for c in citations] == [(12, 14)]
    assert text == "[a.py:12-14] a.py (unverified) b.py (unverified) a.py (unverified)"


def test_query_terms_drop_filler_words() -> None:
    assert query_terms("How does the parseToken function work?") == ["parsetoken", "parse", "token"]


@pytest.mark.parametrize("name", ["../etc", "a/..", "a", "a/b/c", "a b/c", ""])
def test_invalid_repository_names(name: str) -> None:
    assert not FULL_NAME.fullmatch(name)


@pytest.mark.parametrize(
    "path",
    ["../x", "/etc/passwd", "a/../../b", "C:/x", "a\\b", ".git/config", ".github/workflows/ci.yml",
     ".env", "app/.env.production", "deploy/key.pem", "a//b", ""],
)  # fmt: skip
def test_paths_the_agent_may_not_touch(path: str) -> None:
    assert path_problem(path)


def test_ordinary_paths_are_allowed() -> None:
    assert path_problem("src/app.py") is None
    assert path_problem(".env.example") is None


def _changes(**fields: list) -> ChangeSet:
    return ChangeSet(**{"edits": [], "new_files": [], "deleted_files": [], "note": ""} | fields)


def test_edits_are_all_or_nothing(tmp_path: Path) -> None:
    file = tmp_path / "a.py"
    file.write_bytes(b"one\r\ntwo\r\n")
    good = Edit(path="a.py", search="one\ntwo", replace="1\n2")
    with pytest.raises(EditError, match="not found"):
        apply_changes(
            tmp_path,
            _changes(edits=[good, Edit(path="a.py", search="three", replace="")]),
            {"a.py"},
        )
    assert file.read_bytes() == b"one\r\ntwo\r\n"
    apply_changes(tmp_path, _changes(edits=[good]), {"a.py"})
    assert file.read_bytes() == b"1\r\n2\r\n"


def test_ambiguous_edits_and_foreign_files_are_refused(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("x\nx\n")
    with pytest.raises(EditError, match="occurs 2 times"):
        apply_changes(
            tmp_path, _changes(edits=[Edit(path="a.py", search="x", replace="y")]), {"a.py"}
        )
    with pytest.raises(EditError, match="not part of the approved plan"):
        apply_changes(tmp_path, _changes(new_files=[NewFile(path="b.py", content="")]), {"a.py"})


def test_pyproject_install_steps(tmp_path: Path) -> None:
    def install(text: str) -> str:
        (tmp_path / "pyproject.toml").write_text(text)
        plan = detect_commands(tmp_path, {})
        assert plan and plan.install
        return plan.install

    project = '[project]\nname = "a"\ndependencies = ["httpx>=0.27"]\n'
    extras = project + '[project.optional-dependencies]\ntest = ["respx"]\n'
    assert install("[tool.ruff]\n").endswith("install -q pytest")
    assert "-e" not in install(project) and "'httpx>=0.27'" in install(project)
    assert "respx" in install(extras)
    assert "-e '.[test]'" in install(extras + "[build-system]\nrequires = []\n")
    assert install(project + "[dependency-groups]\ndev = []\n").endswith("--group dev")


def test_command_detection(tmp_path: Path) -> None:
    assert detect_commands(tmp_path, {}) is None
    (tmp_path / "package.json").write_text('{"scripts": {"test": "vitest run"}}')
    plan = detect_commands(tmp_path, {})
    assert plan and (plan.toolchain, plan.install, plan.test) == ("node", None, "npm test")
    plan = detect_commands(tmp_path, {"test_command": "npm run unit"})
    assert plan and plan.test == "npm run unit"
    (tmp_path / "package.json").unlink()
    (tmp_path / "requirements.txt").write_text("")
    plan = detect_commands(tmp_path, {})
    assert plan and plan.toolchain == "python" and "requirements.txt" in (plan.install or "")


def test_sandbox_archive_is_root_owned_and_without_git_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("token")
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("x = 1\n")
    read = tarfile.TarFile.gettarinfo

    def as_worker(self: tarfile.TarFile, *args: object, **kwargs: object) -> tarfile.TarInfo:
        item = read(self, *args, **kwargs)  # type: ignore[arg-type]
        item.uid = item.gid = 1001
        return item

    monkeypatch.setattr(tarfile.TarFile, "gettarinfo", as_worker)
    with tarfile.open(fileobj=io.BytesIO(_archive(tmp_path))) as archive:
        members = archive.getmembers()
    assert {m.name for m in members} == {"app", "app/main.py"}
    assert {(m.uid, m.gid) for m in members} == {(0, 0)}
