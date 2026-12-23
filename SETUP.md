# Setup

The README's quickstart is the whole setup. This page says what each step does, and what to do next.

Your research lives in one folder, the **vault**: the folder your agent opens, and Obsidian if you use it, and your private git repo if you make one. The toolkit sits inside it as `.toolkit`, which the vault's `.gitignore` leaves out. Anything else that isn't research has a dot name too.

```
smith-genealogy/                      <- the vault
├── AGENTS.md                         <- what your agent reads first
├── People/  Source_Notes/  Source_Files/  Context/  Hypotheses/  ...
├── .private/local-config/site_config.toml   <- the site config
└── .toolkit/                         <- this repo
```

## 1. Make the vault

```bash
mkdir smith-genealogy && cd smith-genealogy
git clone https://github.com/Tracery-Genealogy/genealogy-toolkit .toolkit
python3 .toolkit/scripts/init_vault.py --name "Smith"
```

This copies in an empty vault and writes the site config (`.private/local-config/site_config.toml`), a `.gitignore`, and an `AGENTS.md` that points your agent at [`AGENT-INSTRUCTIONS.md`](AGENT-INSTRUCTIONS.md).

## 2. Make the Python environment

Once per computer, outside any synced folder:

```bash
python3.12 -m venv ~/.venvs/genealogy-site
~/.venvs/genealogy-site/bin/pip install -r .toolkit/site/requirements.txt
```

Any Python from 3.12 up works. To use one somewhere else, set `$GENEALOGY_PY`, where your agent starts too.

## 3. Wire up your agent

```bash
bash .toolkit/workspace/bootstrap.sh
```

This links the skills where agents look for them and adds a hook that runs the guards after any turn that changed the vault. An agent without hooks should run `bash .toolkit/scripts/run-guards.sh` after each change. When several agents will work the vault at once, [`workspace/multi-session/`](workspace/multi-session/README.md) is one way to keep each told only about its own files.

## Then

- **Set the site config.** Start with `[site].family`, `[privacy].birth_year_cutoff` and `[structure]`. [The example](site/site_config.example.toml) explains every key.
- **Add people.** Ask your agent to import a GEDCOM file (any genealogy site or program can export one), or to add you or your parents. Then name the people the tree is about in `[people].focal`.
- **Research.** Set how far back to go in `[research].target_generation`, then ask your agent to `/research`. An agent without skills reads [`guidance/research.md`](guidance/research.md) and runs `scripts/pipeline.py --next` itself.
- **See the site:** `python3 .toolkit/skills/view-tree/scripts/view_tree.py`. Restart it with `--restart` after a config edit.

## Sharing the site

The site has no sign-in, so it listens on your computer only. On a network you trust, start it with `HOST=0.0.0.0`. Anywhere else, publish the static copy that `.toolkit/site/freeze.py` writes, with living people redacted. [site/README.md](site/README.md) covers hosting.

## Updating

`git -C .toolkit pull`, then rerun `bootstrap.sh`.

## Several families

One clone can serve many vaults: run `init_vault.py <folder> --name "Jones"` from it, and the new vault's `.toolkit` links back to it. An agent that won't follow an import outside the folder it opened needs a link to `AGENT-INSTRUCTIONS.md` in the folder above the families, named for what it reads (`AGENTS.md`, `CLAUDE.md`).

## Sharing changes to the toolkit

Run `python3 scripts/check_public_privacy.py --vault <your vault>` from the toolkit first. It looks for your family's names, email addresses, home folder paths and credentials in every tracked file. `bash .github/smoke-test.sh` runs a new user's setup end to end, as CI does on Linux.
