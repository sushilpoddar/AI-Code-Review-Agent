"""Build a rich service context from a local folder before reviewing a PR."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# Files that give the best high-level understanding of a service
HIGH_VALUE_NAMES = {
    "readme.md", "readme.rst", "readme.txt",
    "architecture.md", "design.md", "overview.md",
    "main.py", "app.py", "server.py", "index.py", "run.py",
    "main.go", "main.ts", "index.ts", "index.js", "app.ts", "app.js",
    "main.rs", "lib.rs",
    "setup.py", "pyproject.toml", "setup.cfg",
    "package.json", "go.mod", "cargo.toml", "pom.xml", "build.gradle",
    "docker-compose.yml", "docker-compose.yaml",
    "dockerfile",
    "schema.sql", "schema.prisma", "models.py",
    "requirements.txt", "pipfile",
    "config.py", "settings.py", "configuration.py",
    "routes.py", "urls.py", "router.ts", "router.js",
}

# Extensions worth reading for context (small enough to skim)
CONTEXT_EXTENSIONS = {
    ".py", ".go", ".ts", ".js", ".rs", ".java", ".rb",
    ".yaml", ".yml", ".toml", ".json", ".sql", ".md", ".txt",
}

SKIP_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__",
    ".mypy_cache", ".pytest_cache", "dist", "build", ".idea", ".vscode",
    "coverage", ".coverage", "htmlcov",
}

MAX_FILE_CHARS = 3000   # per file
MAX_TOTAL_CHARS = 20000 # total context budget


@dataclass
class ContextFile:
    path: str           # relative path shown to the model
    content: str
    priority: int       # lower = more important


@dataclass
class ServiceContext:
    root: str
    files: list[ContextFile] = field(default_factory=list)
    summary: str = ""

    def as_text(self) -> str:
        if not self.files:
            return ""
        parts = [f"## Service Context\nRoot: {self.root}\n"]
        for f in self.files:
            parts.append(f"### {f.path}\n```\n{f.content}\n```")
        return "\n\n".join(parts)

    def is_empty(self) -> bool:
        return len(self.files) == 0


def _priority(rel_path: str) -> int:
    name = Path(rel_path).name.lower()
    if name in HIGH_VALUE_NAMES:
        return 0
    if name.startswith("readme"):
        return 0
    ext = Path(rel_path).suffix.lower()
    if ext in {".md", ".txt"}:
        return 1
    if name in {"config.py", "settings.py", "models.py", "schema.sql"}:
        return 1
    if ext in {".toml", ".yaml", ".yml", ".json"}:
        return 2
    return 3


def _collect_files(root: Path) -> list[tuple[str, Path]]:
    """Walk root and return (rel_path, abs_path) for reviewable files."""
    collected: list[tuple[str, Path]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        # Prune skipped dirs in-place so os.walk won't descend into them
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fname in filenames:
            abs_path = Path(dirpath) / fname
            rel_path = str(abs_path.relative_to(root))
            ext = abs_path.suffix.lower()
            name_lower = fname.lower()
            if ext in CONTEXT_EXTENSIONS or name_lower in HIGH_VALUE_NAMES:
                collected.append((rel_path, abs_path))
    return collected


def build_context(folder: str, max_total_chars: int = MAX_TOTAL_CHARS) -> ServiceContext:
    """
    Read a service folder and return a ServiceContext with the most
    informative files, trimmed to fit within the token budget.
    """
    root = Path(folder).resolve()
    if not root.exists():
        raise FileNotFoundError(f"Context folder not found: {folder}")
    if not root.is_dir():
        raise ValueError(f"Context path is not a directory: {folder}")

    raw_files = _collect_files(root)

    # Sort by priority then alphabetically so important files come first
    raw_files.sort(key=lambda x: (_priority(x[0]), x[0]))

    ctx = ServiceContext(root=str(root))
    total_chars = 0

    for rel_path, abs_path in raw_files:
        if total_chars >= max_total_chars:
            break
        try:
            content = abs_path.read_text(errors="replace")
        except Exception:
            continue

        # Truncate individual files that are too long
        if len(content) > MAX_FILE_CHARS:
            content = content[:MAX_FILE_CHARS] + f"\n... [truncated, {len(content)} chars total]"

        remaining = max_total_chars - total_chars
        if len(content) > remaining:
            content = content[:remaining] + "\n... [truncated to fit context budget]"

        ctx.files.append(ContextFile(
            path=rel_path,
            content=content,
            priority=_priority(rel_path),
        ))
        total_chars += len(content)

    return ctx
