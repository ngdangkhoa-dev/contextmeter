"""Core scanning and token-estimation logic for ContextMeter.

Token counts are HEURISTIC ESTIMATES, not the output of any vendor's
tokenizer. The estimator is deliberately simple and documented:

- Plain (mostly ASCII) text:      tokens ~= chars / 4.0
- Text with a high share of non-ASCII characters (e.g. Vietnamese or
  other heavily accented / CJK text): tokens ~= chars / 3.2
  (diacritics and multi-byte scripts tokenize less efficiently in
  practice, so each character "costs" more.)
"""

from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass, field

ASCII_DIVISOR = 4.0
NONASCII_DIVISOR = 3.2
NONASCII_RATIO_THRESHOLD = 0.02  # >2% non-ASCII chars -> dense-script file
MAX_FILE_BYTES = 2 * 1024 * 1024  # files larger than 2 MB are skipped

ALWAYS_EXCLUDE_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
}

CONTEXT_BUDGETS = (128_000, 200_000, 1_000_000)

# Files that are usually safe to leave out of an AI prompt, with reasons.
CUT_PATTERNS = [
    ("package-lock.json", "lock file — generated, rarely useful to an AI"),
    ("yarn.lock", "lock file — generated, rarely useful to an AI"),
    ("pnpm-lock.yaml", "lock file — generated, rarely useful to an AI"),
    ("Pipfile.lock", "lock file — generated, rarely useful to an AI"),
    ("poetry.lock", "lock file — generated, rarely useful to an AI"),
    ("Cargo.lock", "lock file — generated, rarely useful to an AI"),
    ("composer.lock", "lock file — generated, rarely useful to an AI"),
    ("Gemfile.lock", "lock file — generated, rarely useful to an AI"),
    ("*.min.js", "minified bundle — generated output"),
    ("*.min.css", "minified bundle — generated output"),
    ("*.map", "source map — generated output"),
    ("*.csv", "data file — usually sample a few rows instead"),
    ("*.tsv", "data file — usually sample a few rows instead"),
]


@dataclass
class FileInfo:
    relpath: str
    size_bytes: int
    tokens: int
    nonascii: bool


@dataclass
class ScanResult:
    root: str
    files: list[FileInfo] = field(default_factory=list)
    binary_files: int = 0
    oversized: list[tuple[str, int]] = field(default_factory=list)  # (relpath, size)

    @property
    def total_tokens(self) -> int:
        return sum(f.tokens for f in self.files)

    @property
    def total_files(self) -> int:
        return len(self.files)


def estimate_tokens(text: str) -> tuple[int, bool]:
    """Return (estimated_tokens, is_nonascii_dense) for a decoded string."""
    if not text:
        return 0, False
    nonascii = sum(1 for ch in text if ord(ch) > 127)
    dense = (nonascii / len(text)) > NONASCII_RATIO_THRESHOLD
    divisor = NONASCII_DIVISOR if dense else ASCII_DIVISOR
    return int(len(text) / divisor + 0.5), dense


def is_binary(data: bytes) -> bool:
    """A file is treated as binary if its head contains a NUL byte."""
    return b"\x00" in data[:8192]


def load_gitignore_patterns(root: str) -> list[str]:
    """Very small subset of .gitignore: names, dir names, * globs, comments.

    Negations (!) and anchored paths are intentionally not supported;
    ContextMeter documents this as a *basic* .gitignore.
    """
    patterns: list[str] = []
    path = os.path.join(root, ".gitignore")
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    line = line.strip()
                    if not line or line.startswith("#") or line.startswith("!"):
                        continue
                    patterns.append(line.rstrip("/"))
        except OSError:
            pass
    return patterns


def _ignored(name: str, relpath: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(relpath, pat):
            return True
        if fnmatch.fnmatch(relpath, pat + "/*"):
            return True
    return False


def scan(root: str) -> ScanResult:
    root = os.path.abspath(root)
    patterns = load_gitignore_patterns(root)
    result = ScanResult(root=root)

    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        dirnames[:] = [
            d
            for d in dirnames
            if d not in ALWAYS_EXCLUDE_DIRS
            and not _ignored(d, os.path.join(rel_dir, d) if rel_dir != "." else d, patterns)
        ]
        for name in filenames:
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            if _ignored(name, rel, patterns):
                continue
            try:
                size = os.path.getsize(full)
            except OSError:
                continue
            if size > MAX_FILE_BYTES:
                result.oversized.append((rel, size))
                continue
            try:
                with open(full, "rb") as fh:
                    data = fh.read()
            except OSError:
                continue
            if is_binary(data):
                result.binary_files += 1
                continue
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                result.binary_files += 1
                continue
            tokens, dense = estimate_tokens(text)
            result.files.append(
                FileInfo(relpath=rel, size_bytes=size, tokens=tokens, nonascii=dense)
            )

    result.files.sort(key=lambda f: f.tokens, reverse=True)
    result.oversized.sort(key=lambda t: t[1], reverse=True)
    return result


def group_by_top_dir(files: list[FileInfo]) -> list[tuple[str, int, int]]:
    """[(top_level_name, tokens, file_count)] sorted by tokens desc."""
    groups: dict[str, list[int]] = {}
    for f in files:
        parts = f.relpath.split(os.sep)
        top = parts[0] if len(parts) > 1 else "(root)"
        g = groups.setdefault(top, [0, 0])
        g[0] += f.tokens
        g[1] += 1
    return sorted(
        ((k, v[0], v[1]) for k, v in groups.items()), key=lambda t: t[1], reverse=True
    )


def group_by_extension(files: list[FileInfo]) -> list[tuple[str, int, int]]:
    """[(extension, tokens, file_count)] sorted by tokens desc."""
    groups: dict[str, list[int]] = {}
    for f in files:
        ext = os.path.splitext(f.relpath)[1].lower() or "(no ext)"
        g = groups.setdefault(ext, [0, 0])
        g[0] += f.tokens
        g[1] += 1
    return sorted(
        ((k, v[0], v[1]) for k, v in groups.items()), key=lambda t: t[1], reverse=True
    )


def cut_suggestions(files: list[FileInfo]) -> list[tuple[str, int, str]]:
    """[(relpath, tokens, reason)] for files usually not worth pasting."""
    out: list[tuple[str, int, str]] = []
    for f in files:
        name = os.path.basename(f.relpath)
        reason = None
        for pat, why in CUT_PATTERNS:
            if fnmatch.fnmatch(name, pat):
                reason = why
                break
        if reason is None and f.tokens >= 20_000 and os.path.splitext(name)[1].lower() in {
            ".json",
            ".md",
            ".txt",
        }:
            reason = "very large data/doc file — consider excerpting instead of pasting whole"
        if reason is not None and f.tokens > 0:
            out.append((f.relpath, f.tokens, reason))
    out.sort(key=lambda t: t[1], reverse=True)
    return out


def budget_rows(total_tokens: int) -> list[tuple[int, float]]:
    """[(budget, percent_of_budget_used)] for the common context sizes."""
    return [
        (b, (total_tokens / b * 100.0) if b else 0.0) for b in CONTEXT_BUDGETS
    ]


def bar(percent: float, width: int = 30) -> str:
    filled = int(round(min(percent, 100.0) / 100.0 * width))
    return "█" * filled + "░" * (width - filled)
