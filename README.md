# genealogy-toolkit

Research your family history with an AI agent, and keep it straight.

Your tree lives in a **vault**: a folder of plain markdown files, one per person and one per record, that you own and can open in any editor. An agent researches in it under the rules in [`AGENT-INSTRUCTIONS.md`](AGENT-INSTRUCTIONS.md). Guard scripts check every change it makes, and a site turns the vault into a family-history website you can browse on your computer or publish.

![The demo family's tree: each person's places, badges, and how sure the research is](docs/screenshots/tree.png)

## What you need

- **An AI agent that can work in a folder on your computer**: read and write its files, run commands, and search the web for records. It learns the vault's format from `AGENTS.md`, which the setup writes.
- **Python 3.12 or newer** for the site and the guards.
- **macOS or Linux.** On Windows, use WSL: the vault relies on symlinks and bash scripts.
- Optional: [Obsidian](https://obsidian.md) to read and edit the vault yourself, and git to keep its history.

## Quickstart

```bash
mkdir smith-genealogy && cd smith-genealogy
git clone https://github.com/Tracery-Genealogy/genealogy-toolkit .toolkit
python3 .toolkit/scripts/init_vault.py --name "Smith"
python3.12 -m venv ~/.venvs/genealogy-site
~/.venvs/genealogy-site/bin/pip install -r .toolkit/site/requirements.txt
bash .toolkit/workspace/bootstrap.sh
```

Then open the folder with your agent and ask it to import your tree from a GEDCOM file, research someone, or show you the site. [SETUP.md](SETUP.md) has the details.

To see a finished vault first, serve the invented family in [`examples/demo-vault/`](examples/demo-vault/):

```bash
cd .toolkit/examples/demo-vault && python3 ../../skills/view-tree/scripts/view_tree.py
```

![A person's page](docs/screenshots/person.png)

## How it keeps the research honest

- **The person files are the tree.** Each links to its parents, and each parent link says how well it is proven.
- **Every fact cites a record**, and each record has a note of its own. Confidence is explicit: confirmed, probable or uncertain.
- **Searches that found nothing are logged**, so nobody repeats them, and conflicting records are kept side by side, not silently resolved.
- **Two dozen guards** check the vault after each change: broken links, uncited facts, impossible dates, a child stored twice.
- **Living people are private.** The site shows them as a name only, and a published site is plain HTML files.

## What's in it

```
AGENT-INSTRUCTIONS.md   what an agent reads first: the vault's format and hard rules
guidance/               the conventions (sources, citing, parents, confidence) and the guards
vault-templates/        person, source, context and hypothesis notes
vault-skeleton/         an empty vault
examples/demo-vault/    an invented family, filled in
scripts/                the guards, vault setup and GEDCOM import
site/                   the family-history site
skills/                 view-tree and import-gedcom, for agents that use skills
workspace/              links the skills and hooks into a vault
```

## Have it done for you

[Tracery Genealogy](https://tracerygenealogy.com/) researches and hosts family trees built on this toolkit.

## Contributions

This repository doesn't take issues or pull requests. To report a security problem, see [SECURITY.md](SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).
