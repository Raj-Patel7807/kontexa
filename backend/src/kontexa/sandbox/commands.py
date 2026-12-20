"""Detect how a repository installs its dependencies and runs its tests."""

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CommandPlan:
    """Shell commands for a toolchain from settings.sandbox_images."""

    toolchain: str
    install: str | None
    test: str


_VENV = "/workspace/.kontexa-venv"


def detect_commands(root: Path, overrides: dict) -> CommandPlan | None:
    """Commands from the repository settings, completed by what the project files suggest."""
    detected = _detect(root)
    install = overrides.get("install_command") or (detected.install if detected else None)
    test = overrides.get("test_command") or (detected.test if detected else None)
    if not test:
        return None
    toolchain = detected.toolchain if detected else _guess_toolchain(test)
    return CommandPlan(toolchain, install, test)


def _guess_toolchain(command: str) -> str:
    starts = {
        "npm": "node",
        "npx": "node",
        "yarn": "node",
        "pnpm": "node",
        "node": "node",
        "go": "go",
        "cargo": "rust",
        "mvn": "java",
    }
    return starts.get(command.split()[0], "python")


def _detect(root: Path) -> CommandPlan | None:
    def has(name: str) -> bool:
        return (root / name).is_file()

    if has("package.json"):
        if plan := _node(root):
            return plan
    if any(has(name) for name in ("pyproject.toml", "setup.py", "requirements.txt", "pytest.ini")):
        return _python(root)
    if has("go.mod"):
        return CommandPlan("go", "go mod download", "go test ./...")
    if has("Cargo.toml"):
        return CommandPlan("rust", "cargo fetch", "cargo test --offline")
    if has("pom.xml"):
        return CommandPlan("java", "mvn -q -B dependency:go-offline", "mvn -q -B -o test")
    if any(root.glob("tests/test_*.py")) or any(root.glob("test_*.py")):
        return _python(root)
    return None


def _node(root: Path) -> CommandPlan | None:
    try:
        manifest = json.loads((root / "package.json").read_text("utf-8"))
        script = manifest.get("scripts", {}).get("test", "")
    except (ValueError, AttributeError):
        return None
    if not script or "no test specified" in script:
        return None
    if (root / "pnpm-lock.yaml").is_file():
        return CommandPlan("node", "npx --yes pnpm@9 install --frozen-lockfile", "npm test")
    if (root / "yarn.lock").is_file():
        return CommandPlan("node", "yarn install --frozen-lockfile", "yarn test")
    locked = (root / "package-lock.json").is_file()
    needs_install = locked or any(manifest.get(k) for k in ("dependencies", "devDependencies"))
    install = ("npm ci" if locked else "npm install") + " --no-audit --no-fund"
    return CommandPlan("node", install if needs_install else None, "npm test")


def _python(root: Path) -> CommandPlan:
    steps = [f"python -m venv {_VENV}", f"{_VENV}/bin/pip install -q pytest"]
    for name in ("requirements.txt", "requirements-dev.txt", "requirements_dev.txt"):
        if (root / name).is_file():
            steps.append(f"{_VENV}/bin/pip install -q -r {name}")
    pyproject = root / "pyproject.toml"
    text = pyproject.read_text("utf-8", "replace") if pyproject.is_file() else ""
    if "[project]" in text or "[tool.poetry]" in text or (root / "setup.py").is_file():
        steps.append(f"{_VENV}/bin/pip install -q -e .")
        for extra in ("test", "tests", "dev"):
            if f"\n{extra} = [" in text and "[project.optional-dependencies]" in text:
                steps.append(f"{_VENV}/bin/pip install -q -e '.[{extra}]'")
        if "[dependency-groups]" in text and "\ndev = [" in text:
            steps.append(f"{_VENV}/bin/pip install -q --group dev")
    return CommandPlan(
        "python", " && ".join(steps), f"{_VENV}/bin/python -m pytest -q -p no:cacheprovider"
    )
