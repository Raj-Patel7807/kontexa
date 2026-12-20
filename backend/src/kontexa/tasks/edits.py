"""Apply model edits to a working tree, strictly inside the approved scope."""

from pathlib import Path

from kontexa.tasks.planner import path_problem
from kontexa.tasks.schemas import ChangeSet

MAX_NEW_FILE_CHARS = 200_000


class EditError(Exception):
    """An edit could not be applied. The message is sent back to the model."""


def resolve(root: Path, path: str) -> Path:
    """Absolute path of a repository file, refusing everything outside the tree."""
    if problem := path_problem(path):
        raise EditError(f"{path} {problem}.")
    target = root / path
    if not target.resolve().is_relative_to(root.resolve()):
        raise EditError(f"{path} is outside the repository.")
    return target


def read_text(path: Path) -> str:
    """Read UTF-8 text without newline translation."""
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as exc:
        raise EditError(f"{path.name} is not a UTF-8 text file.") from exc


def apply_changes(root: Path, changes: ChangeSet, allowed: set[str]) -> list[str]:
    """Apply all changes or none. Returns the touched paths."""
    pending: dict[Path, str | None] = {}
    touched: list[str] = []

    def claim(path: str) -> Path:
        if path not in allowed:
            raise EditError(
                f"{path} is not part of the approved plan. Allowed: {', '.join(sorted(allowed))}"
            )
        target = resolve(root, path)
        if path not in touched:
            touched.append(path)
        return target

    for edit in changes.edits:
        target = claim(edit.path)
        current = pending[target] if target in pending else None
        if current is None:
            if target in pending or not target.is_file():
                raise EditError(f"{edit.path} does not exist. Use new_files to create it.")
            current = read_text(target)
        pending[target] = _replace_once(edit.path, current, edit.search, edit.replace)
    for new in changes.new_files:
        if len(new.content) > MAX_NEW_FILE_CHARS:
            raise EditError(f"{new.path} is too large.")
        pending[claim(new.path)] = new.content
    for path in changes.deleted_files:
        target = claim(path)
        if not target.is_file():
            raise EditError(f"{path} does not exist, so it cannot be deleted.")
        pending[target] = None
    if not pending:
        raise EditError("No changes were returned.")

    for target, content in pending.items():
        if content is None:
            target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode("utf-8"))
    return touched


def _replace_once(path: str, content: str, search: str, replace: str) -> str:
    if not search.strip():
        raise EditError(f"An edit of {path} has an empty search text.")
    if "\r\n" in content:  # models write \n; keep the file's own line endings
        search = search.replace("\r\n", "\n").replace("\n", "\r\n")
        replace = replace.replace("\r\n", "\n").replace("\n", "\r\n")
    count = content.count(search)
    if count != 1:
        problem = "was not found" if count == 0 else f"occurs {count} times"
        raise EditError(
            f"In {path} the search text {problem}. Copy a longer exact passage:\n{search[:400]}"
        )
    return content.replace(search, replace)
