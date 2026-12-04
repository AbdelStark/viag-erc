#!/usr/bin/env python3
"""Repository hygiene, markdown link, prose, and EIP-1/eipw check script."""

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

EXPECTED_EIP_PREAMBLE = [
    "eip",
    "title",
    "description",
    "author",
    "discussions-to",
    "status",
    "type",
    "category",
    "created",
    "requires",
]

EXPECTED_EIP_H2 = [
    "Abstract",
    "Motivation",
    "Specification",
    "Rationale",
    "Backwards Compatibility",
    "Reference Implementation",
    "Security Considerations",
    "Copyright",
]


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
    is_erc_draft = rel == pathlib.Path("erc/erc-draft.md")
    prose = strip_code(content)

    for match in re.finditer(r"(?<!!)\[([^\]]+)\]\(([^)]+)\)", prose):
        target = match.group(2).strip()
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue

        target_path = target.split("#", 1)[0]
        if not target_path:
            continue

        if is_erc_draft and re.fullmatch(r"\./eip-[0-9]+\.md", target_path):
            continue

        resolved = (path.parent / target_path).resolve()
        try:
            resolved.relative_to(REPO_ROOT)
        except ValueError:
            errors.append(f"{rel}: relative link escapes repository root: {target}")
            continue

        if not resolved.exists():
            errors.append(f"{rel}: broken relative link {target!r} -> {resolved.relative_to(REPO_ROOT)}")


def check_erc_draft(path: pathlib.Path, content: str, errors: list[str]) -> None:
    rel = path.relative_to(REPO_ROOT)
    parts = content.split("---\n", 2)
    if len(parts) != 3 or parts[0] != "":
        errors.append(f"{rel}: missing or malformed YAML frontmatter delimiters")
        return

    preamble, body = parts[1], parts[2]
    keys: list[str] = []
    kv: dict[str, str] = {}
    for line in preamble.strip().splitlines():
        if ":" not in line:
            errors.append(f"{rel}: invalid preamble line {line!r}")
            continue
        k, v = line.split(":", 1)
        keys.append(k.strip())
        kv[k.strip()] = v.strip()

    if keys != EXPECTED_EIP_PREAMBLE:
        errors.append(f"{rel}: preamble keys {keys} != expected {EXPECTED_EIP_PREAMBLE}")

    title = kv.get("title", "")
    desc = kv.get("description", "")
    if not (2 <= len(title) <= 44) or ":" in title or title.endswith("."):
        errors.append(f"{rel}: invalid EIP-1 title {title!r} (len={len(title)})")
    if not (2 <= len(desc) <= 140) or ":" in desc or desc.endswith("."):
        errors.append(f"{rel}: invalid EIP-1 description {desc!r} (len={len(desc)})")
    for field_name, val in (("title", title), ("description", desc)):
        if re.search(r"(?i)standar\w*\b|\beip\b|\berc\b", val):
            errors.append(f"{rel}: {field_name} contains forbidden word ('standard', 'EIP', or 'ERC')")

    body_no_fences = re.sub(r"```.*?```", "", body, flags=re.DOTALL)
    if re.search(r"^# ", body_no_fences, re.MULTILINE):
        errors.append(f"{rel}: body must not contain top-level H1 heading")

    h2s = re.findall(r"^## (.+)$", body_no_fences, re.MULTILINE)
    if h2s != EXPECTED_EIP_H2:
        errors.append(f"{rel}: H2 sections {h2s} != expected {EXPECTED_EIP_H2}")

    for inline_code in re.findall(r"`([^`\n]+)`", body_no_fences):
        if re.search(r"(?i)(eip|erc)-[0-9]+", inline_code):
            errors.append(f"{rel}: backticked proposal reference `{inline_code}` violates eipw markdown-no-backticks")

    for label, url in re.findall(r"\[([^\]]+)\]\(([^)]+)\)", body_no_fences):
        if url.startswith(("http://", "https://")) and not url.startswith("https://www.rfc-editor.org/rfc/"):
            errors.append(f"{rel}: external link [{label}]({url}) violates eipw markdown-rel-links")

    seen: set[str] = set()
    body_marked = re.sub(r"\]\(\./eip-[0-9]+\.md\)", "](EIP_LINK)", body_no_fences)
    proposal_re = re.compile(r"(\[(?:EIP|ERC)-([0-9]+)\]\(EIP_LINK\))|(?:(?<!\[)\b(EIP|ERC)-([0-9]+)\b)")
    for m in proposal_re.finditer(body_marked):
        if m.group(1):
            num = m.group(2)
            if num in seen:
                errors.append(f"{rel}: proposal {num} linked more than once (eipw markdown-link-first)")
            seen.add(num)
        else:
            num = m.group(4)
            if num not in seen:
                errors.append(f"{rel}: proposal {m.group(3)}-{num} not linked on first mention")

    if "Copyright and related rights waived via [CC0](../LICENSE.md)." not in body_no_fences:
        errors.append(f"{rel}: missing exact CC0 copyright waiver")


def main() -> int:
    errors: list[str] = []
    files = iter_repo_files(REPO_ROOT)

    for path in files:
        content = path.read_text(encoding="utf-8")
        check_punctuation_and_prose(path, content, errors)
        if path.suffix == ".md":
            check_markdown_links(path, content, errors)

    erc_draft = REPO_ROOT / "erc" / "erc-draft.md"
    if erc_draft.exists():
        check_erc_draft(erc_draft, erc_draft.read_text(encoding="utf-8"), errors)
    else:
        errors.append("erc/erc-draft.md: required ERC specification file missing")

    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        print(f"Hygiene check failed with {len(errors)} error(s).", file=sys.stderr)
        return 1

    print(f"Hygiene check passed across {len(files)} file(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
