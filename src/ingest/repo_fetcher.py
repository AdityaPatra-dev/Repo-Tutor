"""
RepoTutor Ingestion — Repository Fetcher
----------------------------------------
Salvaged & hardened from PocketFlow-Tutorial-Codebase-Knowledge's FetchRepo:
- Clones public GitHub URLs (or reads a local repo)
- Pins analysis to an exact Git commit SHA (`git rev-parse HEAD`)
- Filters out binaries, caches, lockfiles, and sensitive files (.env, keys, secrets)
- Extracts tech_stack, entry_points, setup_commands, and test_commands
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from src.config import FileEntry

SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    "env",
    "dist",
    "build",
    ".next",
    ".nuxt",
    "target",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".codegraph",
    "coverage",
    ".eggs",
}

SENSITIVE_FILENAMES = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    ".env.test",
    "secrets.json",
    "secrets.yaml",
    "secrets.yml",
    "credentials.json",
}

SENSITIVE_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".keystore", ".jks"}

LOCKFILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "Pipfile.lock",
    "Cargo.lock",
}

BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg",
    ".mp4", ".mp3", ".wav", ".mov", ".avi", ".mkv",
    ".pdf", ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z",
    ".whl", ".so", ".dylib", ".dll", ".exe", ".bin", ".pyc", ".pyo",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
}

LANGUAGE_MAP = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".go": "go",
    ".rs": "rust",
    ".java": "java",
    ".md": "markdown",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".toml": "toml",
    ".json": "json",
    ".sh": "shell",
    ".sql": "sql",
}

MAX_FILE_BYTES = 500_000


@dataclass
class FetchedRepo:
    repo_url: str
    project_name: str
    local_path: Path
    commit_sha: str
    files: list[FileEntry]
    file_contents: dict[str, str]
    tech_stack: list[str]
    entry_points: list[str]
    setup_commands: list[str]
    test_commands: list[str]


def _derive_project_name(repo_url_or_path: str) -> str:
    cleaned = repo_url_or_path.rstrip("/")
    name = cleaned.split("/")[-1]
    if name.endswith(".git"):
        name = name[:-4]
    return name or "repository"


def _get_commit_sha(repo_dir: Path) -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except (subprocess.SubprocessError, OSError):
        pass
    return "uncommitted-local"


def _is_sensitive_or_skipped(rel_path: str, fname: str) -> bool:
    if fname in SENSITIVE_FILENAMES or fname.startswith(".env."):
        return True
    if fname.startswith("id_rsa") or fname.startswith("id_ed25519"):
        return True
    ext = Path(fname).suffix.lower()
    if ext in SENSITIVE_EXTENSIONS or ext in BINARY_EXTENSIONS:
        return True
    if fname in LOCKFILES:
        return True
    if rel_path.startswith(".git/") or "/.git/" in rel_path:
        return True
    return False


def _detect_stack_and_commands(
    local_path: Path,
    file_contents: dict[str, str],
) -> tuple[list[str], list[str], list[str], list[str]]:
    stack: list[str] = []
    entry_points: list[str] = []
    setup_cmds: list[str] = []
    test_cmds: list[str] = []

    langs = {
        LANGUAGE_MAP[Path(p).suffix.lower()]
        for p in file_contents
        if Path(p).suffix.lower() in LANGUAGE_MAP
    }
    for lang in ("python", "typescript", "javascript", "go", "rust", "java"):
        if lang in langs:
            stack.append(lang.capitalize())

    # Python manifests
    if "pyproject.toml" in file_contents:
        text = file_contents["pyproject.toml"]
        setup_cmds.append("pip install -e .")
        for pkg, label in [
            ("fastapi", "FastAPI"),
            ("flask", "Flask"),
            ("django", "Django"),
            ("pydantic", "Pydantic"),
            ("sqlalchemy", "SQLAlchemy"),
            ("pytest", "pytest"),
            ("typer", "Typer"),
            ("rich", "Rich"),
            ("networkx", "NetworkX"),
            ("tree-sitter", "Tree-sitter"),
        ]:
            if pkg in text.lower() and label not in stack:
                stack.append(label)
        if "pytest" in text.lower() or any("test_" in p for p in file_contents):
            test_cmds.append("pytest")

    elif "requirements.txt" in file_contents:
        text = file_contents["requirements.txt"].lower()
        setup_cmds.append("pip install -r requirements.txt")
        for pkg, label in [
            ("fastapi", "FastAPI"),
            ("flask", "Flask"),
            ("django", "Django"),
            ("pydantic", "Pydantic"),
            ("openai", "OpenAI SDK"),
            ("anthropic", "Anthropic SDK"),
            ("pytest", "pytest"),
        ]:
            if pkg in text and label not in stack:
                stack.append(label)
        if "pytest" in text or any("test_" in p for p in file_contents):
            test_cmds.append("pytest")

    # Node / TS manifests
    if "package.json" in file_contents:
        try:
            pkg_json = json.loads(file_contents["package.json"])
            deps = {
                **pkg_json.get("dependencies", {}),
                **pkg_json.get("devDependencies", {}),
            }
            setup_cmds.append("npm install")
            for pkg, label in [
                ("react", "React"),
                ("next", "Next.js"),
                ("remotion", "Remotion"),
                ("express", "Express"),
                ("vite", "Vite"),
                ("tailwindcss", "Tailwind CSS"),
            ]:
                if pkg in deps and label not in stack:
                    stack.append(label)
            scripts = pkg_json.get("scripts", {})
            if "test" in scripts:
                test_cmds.append("npm test")
            main_entry = pkg_json.get("main")
            if isinstance(main_entry, str) and main_entry in file_contents:
                entry_points.append(main_entry)
        except json.JSONDecodeError:
            pass

    if "Dockerfile" in file_contents:
        stack.append("Docker")

    # Heuristic entry points
    common_entries = [
        "main.py", "app.py", "cli.py", "server.py", "flow.py",
        "src/main.py", "src/cli.py", "src/app.py", "src/index.ts", "index.ts", "index.js",
    ]
    for candidate in common_entries:
        if candidate in file_contents and candidate not in entry_points:
            entry_points.append(candidate)

    # Fallback: any file with `if __name__ == "__main__":`
    for path, content in file_contents.items():
        if path.endswith(".py") and 'if __name__ == "__main__"' in content:
            if path not in entry_points and not path.startswith("tests/"):
                entry_points.append(path)

    return stack, entry_points[:8], setup_cmds, test_cmds


def fetch_repository(
    repo_url_or_path: str,
    workspace_dir: Path,
    project_name: Optional[str] = None,
) -> FetchedRepo:
    """Clone (if URL) or open local directory, pin commit SHA, and load clean source files."""
    name = project_name or _derive_project_name(repo_url_or_path)
    is_remote = repo_url_or_path.startswith(("http://", "https://", "git@"))

    if is_remote:
        local_path = workspace_dir / name / "repo"
        if not (local_path / ".git").exists():
            local_path.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["git", "clone", "--depth", "1", repo_url_or_path, str(local_path)],
                check=True,
                capture_output=True,
                text=True,
            )
        repo_url = repo_url_or_path
    else:
        local_path = Path(repo_url_or_path).resolve()
        if not local_path.is_dir():
            raise FileNotFoundError(f"Repository path not found: {local_path}")
        repo_url = str(local_path)

    commit_sha = _get_commit_sha(local_path)

    files: list[FileEntry] = []
    file_contents: dict[str, str] = {}

    for root, dirnames, filenames in os.walk(local_path):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in SKIP_DIRS and not d.startswith(".") and not d.endswith(".egg-info")
        )
        for fname in sorted(filenames):
            full = Path(root) / fname
            rel_path = full.relative_to(local_path).as_posix()
            if _is_sensitive_or_skipped(rel_path, fname):
                continue
            try:
                if full.stat().st_size > MAX_FILE_BYTES:
                    continue
                raw = full.read_bytes()
                if b"\x00" in raw[:4096]:
                    continue
                text = raw.decode("utf-8", errors="replace")
            except OSError:
                continue

            ext = full.suffix.lower()
            lang = LANGUAGE_MAP.get(ext, "text")
            line_count = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
            files.append(FileEntry(path=rel_path, language=lang, line_count=line_count))
            file_contents[rel_path] = text

    stack, entry_points, setup_cmds, test_cmds = _detect_stack_and_commands(
        local_path, file_contents
    )

    return FetchedRepo(
        repo_url=repo_url,
        project_name=name,
        local_path=local_path,
        commit_sha=commit_sha,
        files=files,
        file_contents=file_contents,
        tech_stack=stack,
        entry_points=entry_points,
        setup_commands=setup_cmds,
        test_commands=test_cmds,
    )
