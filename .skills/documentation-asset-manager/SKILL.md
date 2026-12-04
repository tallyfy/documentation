---
name: documentation-asset-manager
description: Manages docs images on Cloudflare R2 (screenshots.tallyfy.com), covering upload, captions that become alt text, and the documentation_assets.csv inventory audit and sync. Captioning is a separate step that runs only inside a Claude Code session. Use when managing docs screenshots, captions or the asset inventory.
paths: ["**/documentation/**", "src/content/docs/**", "screenshots/**", "scripts/asset_management/**"]
version: 3.0.0
author: Tallyfy Dev Team
---

# Documentation Asset Manager (repo pointer)

This skill manages Tallyfy documentation image assets: upload and inventory, then captioning as a separate second phase (uploading does not caption). The maintained implementation is in this repo at **`scripts/asset_management/`** (single source of truth). Run it directly:

```bash
cd scripts/asset_management
python3 orchestrator.py audit --out /tmp/docs-audit.md   # read-only audit
python3 orchestrator.py sync --dry-run                    # safe-auto inventory sync (preview)
python3 orchestrator.py upload --file shot.png --key "tallyfy/pro/x.png" --articles "id1"
python3 orchestrator.py caption --url "https://screenshots.tallyfy.com/tallyfy/pro/x.png" \
  --alt "<alt text>" --descriptive "<descriptive caption>" --seo "<SEO caption>"
python3 orchestrator.py stats | verify | replace
```

Dated 2026-12-03 (#529): until then the `caption` line above passed only `--url`. That command
asked a stub for the text, so it exited 1 every time and never wrote a caption. Now you read the
image in a Claude Code session, write the three captions (`ImageCaptioner.PROMPTS` says what
each holds), and pass them in.

⚠️ **`upload` does not caption, and never did.** It uploads and inventories; the row's three
caption columns are left empty, so the image ships with empty alt text until you run `caption`
for it in a Claude Code session. Treat the two as one task. Until 2026-08-12 both commands
claimed otherwise, and `caption` in particular printed a success tick while writing nothing
(tallyfy/documentation#117).

`audit`, `sync` and `caption` need no R2 credentials. `upload` and `replace` do, and so does
`stats`: all three build the R2 uploader before they run, so without credentials they stop with
"Failed to initialize orchestrator" and exit 1, even though `stats` never talks to R2.
`config.py` loads the credentials, and `verify` lists any that are missing.
Dated 2026-12-03 (#529): until then `caption` built the R2 uploader too, so it needed them.

The inventory is `documentation_assets.csv` at the repo root (26 columns since 2026-11-05, #462; the full list is under "CSV Schema" in `REFERENCE/claude-md/asset-management.md`). Captions reach the published docs at build time through the support-docs remark plugin, which reads `production_url` and the three `ai_caption_*` columns. This is the build-time alt-text injection.

Full architecture, CSV schema, captioning rules, and the build-time alt-text injection are documented in this repo's **`CLAUDE.md` → "DOCUMENTATION ASSET MANAGEMENT"**. The one-off asset-sync Large Job that captioned the backlog is finished and its working folder is gone, so there is no runner to hand work to. Find any image still missing a caption with `python3 orchestrator.py audit`, then read it in a Claude Code session, write its three captions and save them with `python3 orchestrator.py caption --url ... --alt ... --descriptive ... --seo ...`. This file is a pointer only - do not add a duplicate script fork here.
Dated 2026-12-03 (#529): until then this line named `caption --url ...` alone, which could not write.
