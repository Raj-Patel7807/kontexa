"""Parse unified diffs into files with numbered lines."""

import re
from dataclasses import dataclass, field

_HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_GIT_HEADER = re.compile(r'^diff --git "?a/(.+?)"? "?b/(.+?)"?$')


@dataclass
class DiffFile:
    """One changed file. `lines` maps new line numbers of the shown hunks to their text."""

    path: str
    old_path: str | None = None
    added: set[int] = field(default_factory=set)
    lines: dict[int, str] = field(default_factory=dict)
    deletions: int = 0
    deleted: bool = False
    rendered: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        """The hunks with new-file line numbers, as shown to the model."""
        return "\n".join(self.rendered)


def parse_diff(diff: str) -> list[DiffFile]:
    """Parse a unified diff, with or without git headers. Binary files have no lines."""
    files: list[DiffFile] = []
    number = old_left = new_left = 0  # position and size of the rest of the current hunk
    for raw in diff.replace("\r\n", "\n").split("\n"):
        if old_left <= 0 and new_left <= 0:
            if raw.startswith("diff --git "):
                match = _GIT_HEADER.match(raw)
                files.append(DiffFile(path=match.group(2) if match else ""))
            elif raw.startswith("--- "):
                if not files or files[-1].rendered:
                    files.append(DiffFile(path=""))
                files[-1].old_path = _clean_path(raw[4:])
            elif raw.startswith("+++ ") and files:
                new = _clean_path(raw[4:])
                files[-1].deleted = new is None
                files[-1].path = new or files[-1].old_path or files[-1].path
            elif raw.startswith("deleted file") and files:
                files[-1].deleted = True
            elif files and (hunk := _HUNK.match(raw)):
                old_left = int(hunk.group(1) or 1)
                number = int(hunk.group(2))
                new_left = int(hunk.group(3) or 1)
                files[-1].rendered.append(raw)
            continue
        current = files[-1]
        if raw.startswith("+"):
            current.added.add(number)
            current.lines[number] = raw[1:]
            current.rendered.append(f"{number}|+{raw[1:]}")
            number += 1
            new_left -= 1
        elif raw.startswith("-"):
            current.deletions += 1
            current.rendered.append(f"    |-{raw[1:]}")
            old_left -= 1
        elif not raw.startswith("\\"):  # "\\ No newline at end of file" is not a line
            current.lines[number] = raw[1:]
            current.rendered.append(f"{number}| {raw[1:]}")
            number += 1
            old_left -= 1
            new_left -= 1
    return [f for f in files if f.path]


def _clean_path(value: str) -> str | None:
    value = value.split("\t")[0].strip().strip('"')
    return None if value == "/dev/null" else re.sub(r"^[ab]/", "", value)
