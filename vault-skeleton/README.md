# Vault skeleton

A self-contained starting point for a new genealogy vault. It contains the folder structure and the blank core documents the kit expects, with **no family data**.

```
01_User_Notes/    your own free-form notes (plans, accounts, requests); kit never touches it
02_Backlog/       cross-person jobs: _Shared.md plus one <Branch>/_<Branch>.md per configured branch
03_Research_Accounts/  per-site access + method notes (use vault-templates/account.md);
                       may be a link to a folder several vaults share
04_Records_To_Order/   offline/paid record requests; cull when obtained
Context/          shared-background notes (place, surname, community, ...)
Hypotheses/       contested-claim / brick-wall notes
Source_Notes/<category>/   markdown sidecar notes for each source, by category
Source_Files/<category>/   the scanned document binaries, by category
```

## Don't copy this by hand — use the init script

The full setup walkthrough (scaffold this skeleton, write your site config, generate the vault's `AGENTS.md`) lives in the toolkit's [SETUP.md](../SETUP.md). The one command:

```bash
python3 .toolkit/scripts/init_vault.py --name "My Family"
```

The note templates are not part of this skeleton; they live in [`../vault-templates/`](../vault-templates/). Create notes by copying the appropriate template from there. For a filled-in vault to learn from, see [`../examples/demo-vault/`](../examples/demo-vault/).
