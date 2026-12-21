---
name: view-tree
description: Serve this vault's family tree site locally, to view it in a browser, and keep it running. Use for `/view-tree` or requests to run, open, view, preview, serve, restart or stop the tree site or family-history website, normally at localhost:5050.
---

# View the tree

```bash
python3 "<skill-dir>/scripts/view_tree.py"
```

(`python` or `py` on Windows.) It serves the vault it is run from, leaves a running site alone, and prints the address, log file and stop command; relay them. Pass `--restart` when asked, or after the site's code changed; `--stop` to stop it. If it fails, relay the error and the log tail it prints. The script's header lists the overrides.

After the vault changes, **Refresh data** in the site's settings menu reloads it; after a site config edit, `--restart`; template and CSS edits show on a page reload. The site keeps running after the session ends, but not after a reboot.
