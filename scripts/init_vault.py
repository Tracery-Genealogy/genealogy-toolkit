#!/usr/bin/env python3
"""Create a new, empty genealogy vault from the skeleton, with its config and AGENTS.md.

Usage:
    python3 .toolkit/scripts/init_vault.py [<vault-dir>] [--name "My Family"]

<vault-dir> is the vault's root: one folder that is the Obsidian vault, your private
repo and the folder your assistant opens. It defaults to the folder this toolkit is
cloned into as .toolkit (see SETUP.md):

    <surname>-genealogy/            <- <vault-dir>
    ├── AGENTS.md                   guidance for your assistant
    ├── .toolkit/                   this repo: a clone, or a link to one kept elsewhere
    ├── .private/local-config/site_config.toml
    └── People/  Source_Notes/  Context/  ...

What it does:
  1. Copies toolkit-root/vault-skeleton/ into <vault-dir> (folder structure and
     blank core docs). Note templates live in the
     toolkit's vault-templates/, not in the vault.
  2. Writes <vault-dir>/.private/local-config/site_config.toml from
     toolkit-root/site/site_config.example.toml, with [vault].path pointed at the
     vault's root and titles set from --name. The tooling finds it there on its own.
  3. Links <vault-dir>/.toolkit to this toolkit, unless the toolkit already sits there.
  4. Writes a .gitignore and, from toolkit-root/AGENTS.md.template, an AGENTS.md,
     unless the folder already has them.

Nothing here is family-specific; edit the generated config to describe your tree.
Runs on any Python 3.x (no third-party deps).
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
from pathlib import Path

# toolkit-root/scripts/init_vault.py -> parents[1] == toolkit root. Kept as it was
# reached (a .toolkit link stays a link) to find the vault it sits in; resolved to
# read its own files.
TOOLKIT_AS_RUN = Path(os.path.abspath(__file__)).parents[1]
TOOLKIT_ROOT = Path(__file__).resolve().parents[1]
SKELETON = TOOLKIT_ROOT / "vault-skeleton"
EXAMPLE_CONFIG = TOOLKIT_ROOT / "site" / "site_config.example.toml"
AGENTS_TEMPLATE = TOOLKIT_ROOT / "AGENTS.md.template"

GITIGNORE = """.DS_Store
*.swp
*.swo
*~
.obsidian/
__pycache__/
*.pyc

# Made by .toolkit/workspace/bootstrap.sh, and the assistants' scratch space
.toolkit
.claude/
.agents/
.agent/
.codex/

# The static site freeze.py writes
.build/
"""

# Files in the skeleton that should not be copied into a live vault.
_SKIP = {"README.md"}


def _copy_skeleton(vault: Path) -> None:
    # Dot entries (.toolkit, .git, .obsidian) may already be there; research may not.
    if vault.exists() and any(not p.name.startswith(".") for p in vault.iterdir()):
        sys.exit(f"error: {vault} already holds files; a new vault needs an empty folder.")
    shutil.copytree(
        SKELETON, vault,
        ignore=shutil.ignore_patterns(*_SKIP),
        dirs_exist_ok=True,
    )


def _write_config(vault: Path, name: str) -> Path:
    """Write the site config into the vault's .private/local-config/ and return its path."""
    if not EXAMPLE_CONFIG.is_file():
        sys.exit(f"error: missing {EXAMPLE_CONFIG}")
    config_dir = vault / ".private" / "local-config"
    config_path = config_dir / "site_config.toml"

    text = EXAMPLE_CONFIG.read_text(encoding="utf-8")
    subs = [
        # [vault].path is relative to the config file's folder.
        (r'(?m)^(path\s*=\s*).*$', 'path = "../.."'),
        (r'(?m)^(family\s*=\s*)"[^"]*"', f'family = "{name}"'),
        # No focal people yet: the example's are placeholders, not files in this vault.
        (r'(?m)^(focal\s*=\s*)\[[^\]]*\]', 'focal = []'),
        (r'(?m)^(excluded\s*=\s*)\[[^\]]*\]', 'excluded = []'),
    ]
    for pattern, repl in subs:
        text = re.sub(pattern, repl, text, count=1)
    # One branch, named for the family, in place of the example's four: add more as
    # the tree grows (the example config shows the shapes).
    start, end = text.find("[structure]\n"), text.find("# --- attributes tags")
    if start != -1 and end != -1:
        key = '"' + name.replace('"', "") + '"'
        text = text[:start] + (
            "[structure]\n"
            f"side_order = [{key}]\n"
            f"branch_order = [{key}]\n\n"
            "[structure.branch_to_side]\n"
            f"{key} = {key}\n\n") + text[end:]

    config_dir.mkdir(parents=True, exist_ok=True)
    if config_path.exists():
        out = config_path.with_suffix(".toml.new")
        out.write_text(text, encoding="utf-8")
        print(f"note: {config_path} already exists; wrote {out} instead (merge by hand).")
    else:
        config_path.write_text(text, encoding="utf-8")
        print(f"wrote starter config: {config_path}")
    return config_path


def _link_toolkit(vault: Path) -> None:
    """Make <vault>/.toolkit reach this toolkit, unless it already does."""
    link = vault / ".toolkit"
    if link.exists():
        if link.resolve() != TOOLKIT_ROOT:
            print(f"note: {link} is another toolkit checkout; left it untouched.")
        return
    link.symlink_to(os.path.relpath(TOOLKIT_AS_RUN, vault))
    print(f"linked {link} -> {os.readlink(link)}")


def _write_once(dest: Path, text: str, what: str) -> None:
    if dest.exists():
        print(f"note: {dest} already exists; left it untouched.")
        return
    dest.write_text(text, encoding="utf-8")
    print(f"wrote {what}: {dest}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Create a new vault from the skeleton.")
    ap.add_argument("target", nargs="?",
                    help="the new vault's root (default: the folder holding this toolkit as .toolkit)")
    ap.add_argument("--name", default="My", help='family name for titles (default: "My")')
    args = ap.parse_args()

    if not SKELETON.is_dir():
        sys.exit(f"error: skeleton not found at {SKELETON}")
    if args.target:
        vault = Path(args.target).expanduser().resolve()
    elif TOOLKIT_AS_RUN.name == ".toolkit":
        vault = TOOLKIT_AS_RUN.parent
    else:
        sys.exit("error: name the new vault's folder (this toolkit is not a vault's .toolkit).")

    _copy_skeleton(vault)
    print(f"created vault: {vault}")
    config_path = _write_config(vault, args.name)
    _link_toolkit(vault)
    _write_once(vault / ".gitignore", GITIGNORE, ".gitignore")
    if AGENTS_TEMPLATE.is_file():
        _write_once(vault / "AGENTS.md", AGENTS_TEMPLATE.read_text(encoding="utf-8"), "guidance")

    print(
        "\nNext steps, from the vault's root:\n"
        "  1. Wire up your assistant:  bash .toolkit/workspace/bootstrap.sh\n"
        "  2. Add your focal person/couple under People/<branch>/<surname>/\n"
        "     (use .toolkit/vault-templates/person.md).\n"
        f"  3. Edit {config_path}: set [people].focal to those\n"
        "     file names and the [structure] side/branch taxonomy.\n"
        "  4. Start the site:  python3 .toolkit/skills/view-tree/scripts/view_tree.py\n"
        "  5. Run the guards after edits:  bash .toolkit/scripts/run-guards.sh\n"
        "  6. Keep it private and backed up:  git init, then push to a private repo."
    )


if __name__ == "__main__":
    main()
