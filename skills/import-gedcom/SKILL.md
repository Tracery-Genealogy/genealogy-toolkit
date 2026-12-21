---
name: import-gedcom
description: Import a GEDCOM file (a tree exported from Ancestry, FamilySearch, MyHeritage, Gramps or another genealogy program) into this vault as person files. Use for `/import-gedcom` or requests to import, load or bring in a .ged file or an existing family tree.
---

# Import a GEDCOM

```bash
python3 .toolkit/scripts/gedcom_to_vault.py <file.ged> . --dry-run
```

Run it from the vault's root. Read the dry run's report with the user before writing: how many people, how many marked living, any names that collide with files already there. Then run it without `--dry-run`. Match `--living-cutoff` to the site config's `[privacy].birth_year_cutoff` if that isn't 1940. Existing person files are skipped unless `--force`.

The script's header says what it maps and what it leaves for curation. After the import:

- Set `[people].focal` in `.private/local-config/site_config.toml` to the file stems of the person or couple the tree is about.
- Run the guards (`bash .toolkit/scripts/run-guards.sh`). Every person listed as having no branch is the expected starting state; anything else needs fixing.
- The files land flat in `People/`. As you set each person's `branch`, move their file to `People/<branch>/<Surname>/`; links don't change, since they name the file, not its folder.
- The import's citations are leads, not sources: each is flagged in the person's Evidence for a source note of its own (`guidance/conventions.md`). Don't raise anyone's confidence on them alone.
- Show the user the tree (`/view-tree`).
