"""Command-line interface for ContextMeter."""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from .core import (
    bar,
    budget_rows,
    cut_suggestions,
    group_by_extension,
    group_by_top_dir,
    scan,
)


def _fmt(n: int) -> str:
    return f"{n:,}"


def render_text(result, top_n: int) -> str:
    lines: list[str] = []
    total = result.total_tokens
    lines.append(f"ContextMeter — scanning: {result.root}")
    lines.append(
        "NOTE: token counts are heuristic ESTIMATES (chars/4, or chars/3.2 for "
        "non-ASCII-dense text), not any vendor's real tokenizer."
    )
    lines.append("")
    lines.append(f"Text files counted : {_fmt(result.total_files)}")
    lines.append(f"Binary files skipped: {_fmt(result.binary_files)}")
    lines.append(f"Estimated tokens   : {_fmt(total)}")
    lines.append("")

    lines.append(f"TOP {top_n} hungriest files:")
    lines.append(f"  {'tokens':>10}  {'share':>6}  path")
    for f in result.files[:top_n]:
        share = (f.tokens / total * 100.0) if total else 0.0
        lines.append(f"  {_fmt(f.tokens):>10}  {share:5.1f}%  {f.relpath}")
    lines.append("")

    lines.append("By top-level directory:")
    for name, tokens, count in group_by_top_dir(result.files):
        share = (tokens / total * 100.0) if total else 0.0
        lines.append(f"  {_fmt(tokens):>10}  {share:5.1f}%  {name} ({count} files)")
    lines.append("")

    lines.append("By file extension:")
    for ext, tokens, count in group_by_extension(result.files):
        share = (tokens / total * 100.0) if total else 0.0
        lines.append(f"  {_fmt(tokens):>10}  {share:5.1f}%  {ext} ({count} files)")
    lines.append("")

    lines.append("Against common context budgets:")
    for budget, pct in budget_rows(total):
        lines.append(f"  {_fmt(budget):>9} tokens: {pct:6.2f}% used  {bar(pct)}")
    lines.append("")

    cuts = cut_suggestions(result.files)
    if cuts:
        saved = sum(t for _, t, _ in cuts)
        lines.append(f"CONSIDER EXCLUDING ({_fmt(saved)} tokens could be saved):")
        for rel, tokens, reason in cuts:
            lines.append(f"  {_fmt(tokens):>10}  {rel} — {reason}")
        lines.append("")

    if result.oversized:
        lines.append("TOO LARGE — skipped (> 2 MB each):")
        for rel, size in result.oversized:
            lines.append(f"  {size / (1024 * 1024):6.2f} MB  {rel}")
        lines.append("")

    return "\n".join(lines)


def to_json(result, top_n: int) -> dict:
    total = result.total_tokens
    cuts = cut_suggestions(result.files)
    return {
        "tool": "contextmeter",
        "version": __version__,
        "estimate": True,
        "method": {
            "ascii_divisor": 4.0,
            "nonascii_divisor": 3.2,
            "note": "Heuristic character-based estimate, not a vendor tokenizer.",
        },
        "root": result.root,
        "total_tokens": total,
        "total_files": result.total_files,
        "binary_files_skipped": result.binary_files,
        "top_files": [
            {
                "path": f.relpath,
                "tokens": f.tokens,
                "size_bytes": f.size_bytes,
                "share_percent": round(f.tokens / total * 100.0, 2) if total else 0.0,
                "nonascii_dense": f.nonascii,
            }
            for f in result.files[:top_n]
        ],
        "by_directory": [
            {"name": name, "tokens": tokens, "files": count}
            for name, tokens, count in group_by_top_dir(result.files)
        ],
        "by_extension": [
            {"extension": ext, "tokens": tokens, "files": count}
            for ext, tokens, count in group_by_extension(result.files)
        ],
        "budgets": [
            {"budget": b, "percent_used": round(p, 2)} for b, p in budget_rows(total)
        ],
        "cut_suggestions": [
            {"path": rel, "tokens": tokens, "reason": reason}
            for rel, tokens, reason in cuts
        ],
        "cut_savings_tokens": sum(t for _, t, _ in cuts),
        "oversized_skipped": [
            {"path": rel, "size_bytes": size} for rel, size in result.oversized
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="contextmeter",
        description="Estimate how many tokens a folder would cost if fed to an AI.",
    )
    parser.add_argument(
        "path", nargs="?", default=".", help="folder to scan (default: current directory)"
    )
    parser.add_argument("--json", action="store_true", help="print full JSON to stdout")
    parser.add_argument(
        "--top", type=int, default=15, metavar="N", help="rows in the top-files table (default: 15)"
    )
    parser.add_argument("--version", action="version", version=f"contextmeter {__version__}")
    args = parser.parse_args(argv)

    if not os.path.isdir(args.path):
        print(f"error: not a directory: {args.path}", file=sys.stderr)
        return 2

    result = scan(args.path)
    if args.json:
        print(json.dumps(to_json(result, args.top), indent=2, ensure_ascii=False))
    else:
        print(render_text(result, args.top))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
