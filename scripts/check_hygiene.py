#!/usr/bin/env python3
"""Repository hygiene, markdown link, and prose check script."""

from __future__ import annotations

import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent

SKIP_DIRS = {".git", "out", "cache", "broadcast", ".oss-readiness", "__pycache__"}
TEXT_SUFFIXES = {".md", ".sol", ".py", ".yml", ".yaml", ".toml", ".txt", ".cff"}
TEXT_FILENAMES = {"Makefile", ".gitignore", "CODEOWNERS"}

EM_DASH = "\u2014"
EN_DASH = "\u2013"
SMART_QUOTES_RE = re.compile("[\u201c\u201d\u2018\u2019]")

BANNED_PROSE_PHRASES = (
    "provably safe",
    "unhackable",
    "seamlessly",
    "revolutionary",
    "paradigm",
    "delve",
    "tapestry",
)


def iter_repo_files(root: pathlib.Path) -> list[pathlib.Path]:
    files: list[pathlib.Path] = []
    for path in sorted(root.rglob("*")):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.is_file() and (path.suffix in TEXT_SUFFIXES or path.name in TEXT_FILENAMES):
            files.append(path)
    return files


def strip_code(markdown: str) -> str:
    without_fences = re.sub(r"```.*?```", "", markdown, flags=re.DOTALL)
    return re.sub(r"`[^`\n]+`", "``", without_fences)


def check_punctuation_and_prose(path: pathlib.Path, content: str, errors: list[str]) -> None:
    rel = path.relative_to(REPO_ROOT)
    for line_no, line in enumerate(content.splitlines(), 1):
        if EM_DASH in line:
            errors.append(f"{rel}:{line_no}: contains em dash")
        if EN_DASH in line:
            errors.append(f"{rel}:{line_no}: contains en dash")
        if SMART_QUOTES_RE.search(line):
            errors.append(f"{rel}:{line_no}: contains smart/curly quote")

    if path.suffix == ".md":
        # Strip quoted meta-mentions (e.g. 'Never write "provably safe"') before checking banned phrases.
        unquoted = re.sub(r'"[^"\n]{1,40}"', '""', strip_code(content)).lower()
        for phrase in BANNED_PROSE_PHRASES:
            if phrase in unquoted:
                errors.append(f"{rel}: contains banned prose phrase {phrase!r}")


def check_markdown_links(path: pathlib.Path, content: str, errors: list[str]) -> None:
    rel = path.relative_to(REPO_ROOT)
    prose = strip_code(content)

    for match in re.finditer(r"(?<!!)\[([^\]]+)\]\(([^)]+)\)", prose):
        target = match.group(2).strip()
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue

        target_path = target.split("#", 1)[0]
        if not target_path:
            continue

        resolved = (path.parent / target_path).resolve()
        try:
            resolved.relative_to(REPO_ROOT)
        except ValueError:
            errors.append(f"{rel}: relative link escapes repository root: {target}")
            continue

        if not resolved.exists():
            errors.append(f"{rel}: broken relative link {target!r} -> {resolved.relative_to(REPO_ROOT)}")


def main() -> int:
    errors: list[str] = []
    files = iter_repo_files(REPO_ROOT)

    for path in files:
        content = path.read_text(encoding="utf-8")
        check_punctuation_and_prose(path, content, errors)
        if path.suffix == ".md":
            check_markdown_links(path, content, errors)

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        print(f"Hygiene check failed with {len(errors)} error(s).", file=sys.stderr)
        return 1

    print(f"Hygiene check passed across {len(files)} file(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
