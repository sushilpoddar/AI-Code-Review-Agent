"""Utilities for parsing diffs and extracting reviewable code."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class DiffChunk:
    filename: str
    content: str
    line_count: int = field(init=False)

    def __post_init__(self) -> None:
        self.line_count = self.content.count("\n") + 1


# Extensions we want to review (skip binary / generated / lock files)
REVIEWABLE_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".go", ".java", ".rb", ".php",
    ".c", ".cpp", ".h", ".hpp", ".cs", ".rs", ".swift", ".kt", ".scala",
    ".sh", ".bash", ".yaml", ".yml", ".json", ".toml", ".tf", ".sql",
    ".html", ".css", ".scss",
}

SKIP_PATTERNS = re.compile(
    r"(package-lock\.json|yarn\.lock|\.lock|\.min\.js|\.map|__pycache__|\.pyc)",
    re.IGNORECASE,
)


def _is_reviewable(filename: str) -> bool:
    if SKIP_PATTERNS.search(filename):
        return False
    ext = Path(filename).suffix.lower()
    return ext in REVIEWABLE_EXTENSIONS or ext == ""


def parse_github_diff(raw_diff: str, max_chars: int = 12000) -> list[DiffChunk]:
    """Split a unified diff into per-file chunks, skipping uninteresting files."""
    chunks: list[DiffChunk] = []
    current_file: str | None = None
    current_lines: list[str] = []

    for line in raw_diff.splitlines(keepends=True):
        if line.startswith("diff --git "):
            if current_file and current_lines and _is_reviewable(current_file):
                chunks.append(DiffChunk(current_file, "".join(current_lines)))
            current_file = _extract_filename(line)
            current_lines = []
        elif current_file is not None:
            current_lines.append(line)

    if current_file and current_lines and _is_reviewable(current_file):
        chunks.append(DiffChunk(current_file, "".join(current_lines)))

    # Merge small chunks and split large ones so each stays under max_chars
    return _normalize_chunks(chunks, max_chars)


def _extract_filename(diff_header: str) -> str:
    """Extract 'b/path/to/file' filename from 'diff --git a/... b/...'."""
    match = re.search(r"b/(.+)$", diff_header.strip())
    return match.group(1) if match else "unknown"


def _normalize_chunks(chunks: list[DiffChunk], max_chars: int) -> list[DiffChunk]:
    result: list[DiffChunk] = []
    for chunk in chunks:
        if len(chunk.content) <= max_chars:
            result.append(chunk)
        else:
            # Split oversized chunks by lines
            lines = chunk.content.splitlines(keepends=True)
            current: list[str] = []
            char_count = 0
            part = 1
            for line in lines:
                if char_count + len(line) > max_chars and current:
                    result.append(DiffChunk(f"{chunk.filename} (part {part})", "".join(current)))
                    part += 1
                    current = []
                    char_count = 0
                current.append(line)
                char_count += len(line)
            if current:
                result.append(DiffChunk(f"{chunk.filename} (part {part})", "".join(current)))
    return result


def read_local_file(path: str, max_chars: int = 12000) -> list[DiffChunk]:
    """Read a local file or directory into DiffChunks."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Path not found: {path}")

    files: list[Path] = []
    if p.is_dir():
        for ext in REVIEWABLE_EXTENSIONS:
            files.extend(p.rglob(f"*{ext}"))
    else:
        files = [p]

    chunks: list[DiffChunk] = []
    for f in files:
        if SKIP_PATTERNS.search(str(f)):
            continue
        try:
            content = f.read_text(errors="replace")
        except Exception:
            continue
        chunks.extend(_normalize_chunks([DiffChunk(str(f), content)], max_chars))
    return chunks


def read_diff_file(path: str, max_chars: int = 12000) -> list[DiffChunk]:
    """Read a .diff / .patch file."""
    content = Path(path).read_text(errors="replace")
    return parse_github_diff(content, max_chars)


def count_total_lines(chunks: list[DiffChunk]) -> int:
    return sum(c.line_count for c in chunks)
