#!/usr/bin/env python3
"""Fail when the public toolkit appears to contain private workspace details.

The check compares tracked toolkit text with person names in a private vault
(the one it is run from, or each --vault). It also catches email addresses,
absolute home paths, private-key headers, and common credential shapes. The
private names are read at runtime; they are never copied into this repository.
--root checks every file in a folder instead (a release copy, say).
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
from pathlib import Path


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Home folders on macOS, Linux and Windows; not the same words inside a URL.
HOME_PATH = re.compile(r"(?<![\w.])(?:/Users/[A-Za-z0-9._-]+|/home/[a-z][a-z0-9._-]+)|\b[A-Za-z]:\\Users\\[A-Za-z0-9._ -]+")
SECRET = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bgh[pousr]_[A-Za-z0-9]{20,}\b"
    r"|\bgithub_pat_[A-Za-z0-9_]{20,}\b"
)


def tracked_files(repo: Path) -> list[Path]:
    raw = subprocess.check_output(
        ["git", "-C", str(repo), "ls-files", "-z"], text=True
    )
    return [repo / rel for rel in raw.split("\0") if rel]


def all_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*") if p.is_file() and ".git" not in p.relative_to(root).parts)


def private_names(vault: Path) -> set[str]:
    names: set[str] = set()
    people = vault / "People"
    if not people.is_dir():
        return names
    for path in people.rglob("*.md"):
        text = path.read_text(errors="ignore")
        match = re.search(r'^name:\s*["\']?([^"\'\n]+)', text, re.MULTILINE)
        if not match:
            continue
        name = re.sub(r"\s+", " ", match.group(1).strip()).lower()
        if len(name.split()) >= 2:
            names.add(name)
    return names


def allowed_email(value: str) -> bool:
    lower = value.lower()
    return (
        lower.endswith("@example.com")
        or lower.endswith("@example.test")
        or lower.endswith("@users.noreply.github.com")
        or lower == "noreply@anthropic.com"
    )


def default_vault() -> Path:
    """The vault this was run from: the nearest folder at or above the working
    directory that holds People/. A toolkit cloned into a vault as .toolkit finds
    that vault whether the check is run from the vault or from the toolkit."""
    cwd = Path(os.environ.get("PWD") or Path.cwd())
    for parent in (cwd, *cwd.parents):
        if (parent / "People").is_dir():
            return parent
    return cwd


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--vault",
        type=Path,
        action="append",
        help="private vault to compare; repeatable (default: the vault this is run from)",
    )
    parser.add_argument(
        "--root",
        type=Path,
        help="check every file in this folder, not the files this repo tracks",
    )
    args = parser.parse_args()

    repo = (args.root or Path(__file__).resolve().parents[1]).resolve()
    names: set[str] = set()
    for vault in args.vault or [default_vault()]:
        found = private_names(vault.resolve())
        if not found:
            print(f"privacy check: no private People directory found at {vault}; generic checks only")
        names |= found

    findings: list[str] = []
    for path in (all_files(repo) if args.root else tracked_files(repo)):
        try:
            raw = path.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        rel = path.relative_to(repo)
        normalized_raw = re.sub(r"[_-]+", " ", raw.lower())
        normalized_raw = re.sub(r"\s+", " ", normalized_raw)
        matched_names = [] if rel.name == "LICENSE" else [
            name for name in names if name in normalized_raw
        ]
        for number, line in enumerate(raw.splitlines(), 1):
            for email in EMAIL.findall(line):
                if not allowed_email(email):
                    findings.append(f"{rel}:{number}: email address: {email}")
            for home in HOME_PATH.findall(line):
                findings.append(f"{rel}:{number}: machine-specific path: {home}")
            if SECRET.search(line):
                findings.append(f"{rel}:{number}: possible credential or private key")

        # The copyright holder's name in LICENSE is intentional attribution.
        for name in matched_names:
            for number, line in enumerate(raw.splitlines(), 1):
                normalized = re.sub(r"[_-]+", " ", line.lower())
                normalized = re.sub(r"\s+", " ", normalized)
                if name in normalized:
                    findings.append(f"{rel}:{number}: matches a private-vault person name")
                    break

    if findings:
        print("privacy check: FAIL")
        for finding in findings:
            print(f"  {finding}")
        return 1

    print("privacy check: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
