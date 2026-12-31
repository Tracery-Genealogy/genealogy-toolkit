# Setup

Your research lives in one folder, the **vault**: a private folder of notes that your agent works in. The toolkit sits inside it as `.toolkit`.

## Make the vault

It needs git and Python 3.12 or newer.

```bash
mkdir smith-genealogy && cd smith-genealogy
git clone https://github.com/Tracery-Genealogy/genealogy-toolkit .toolkit
python3 .toolkit/scripts/init_vault.py --name "Smith"
python3.12 -m venv ~/.venvs/genealogy-site
~/.venvs/genealogy-site/bin/pip install -r .toolkit/site/requirements.txt
bash .toolkit/workspace/bootstrap.sh
```

This makes an empty vault with its site config (`.private/local-config/site_config.toml`), a Python environment that every vault on the computer shares (to use another, set `$GENEALOGY_PY`; on Windows, set it to `~/.venvs/genealogy-site/Scripts/python.exe`), and the links that give your agent its skills and a hook that checks its work.

Then open the vault in a new session, so your agent loads its instructions, skills and hook.

## Then

- **Set the site config.** Start with `[site].family`, `[privacy].birth_year_cutoff` and `[structure]`. [The example](site/site_config.example.toml) explains every key.
- **Add people.** Ask your agent to import a GEDCOM file (any genealogy site or program can export one), or to add you or your parents. Then name the people the tree is about in `[people].focal`.
- **Research.** Set how far back to go in `[research].target_generation`, then ask your agent to `/research`. For several agents at once, see [`workspace/multi-session/`](workspace/multi-session/README.md).
- **See the site:** `python3 .toolkit/skills/view-tree/scripts/view_tree.py`. Restart it with `--restart` after a config edit.

## Sharing the site

The site has no sign-in, so it listens on your computer only. On a network you trust, start it with `HOST=0.0.0.0`. Anywhere else, publish the static copy that `.toolkit/site/freeze.py` writes, with living people redacted. [site/README.md](site/README.md) covers hosting.

## Updating

`git -C .toolkit pull`, then rerun `bootstrap.sh`.

## Several families

One clone can serve many vaults: run `init_vault.py <folder> --name "Jones"` from it, and the new vault's `.toolkit` links back to it.

## Sharing changes to the toolkit

Run `python3 scripts/check_public_privacy.py --vault <your vault>` from the toolkit first. It looks for your family's names, email addresses, home folder paths and credentials in every tracked file. `bash .github/smoke-test.sh` runs a new user's setup end to end.
