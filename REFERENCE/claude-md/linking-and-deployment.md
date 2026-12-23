> Source of truth for the linking rules and the deployment pipeline. Moved word for word from `../../CLAUDE.md` on 2026-10-21
> (owner decision 2026-10-20). Edit here; that CLAUDE.md keeps only a pointer. A section
> the text below names by title is found through that CLAUDE.md, which keeps its heading
> or names it in a pointer.
> Dated 2026-10-21 (#384): three bold labels below became level 4 headings, with the same
> words, so CLAUDE.md can name them in pointers.

# The linking rules and the deployment pipeline

## LINKING & REFERENCES

### Internal Links
- **Format**: Absolute paths without .mdx extension
- **Example**: `/products/pro/tracking-and-tasks/processes/`
- **Public Production URL**: Base URL is `https://tallyfy.com/products/`
- **Public Staging URL**: Base URL is `https://staging.tallyfy.com/products/`

### Deployment Pipeline Architecture

**Branch-to-deployment mapping:**

| This repo branch | Syncs to support-docs branch | CF Pages environment | Worker | Public URL |
|---|---|---|---|---|
| `staging` (default) | `staging` | preview | `tallyfy-products-v2` | `staging.tallyfy.com/products/*` |
| `main` | `production` | production | `tallyfy-products` | `tallyfy.com/products/*` |

**How it works:**
1. Push to this repo triggers `generate-ids.yml` → then `documentation-pipeline.yml`
2. Pipeline processes content. **On `staging`**: IDs, snippets, related articles, lastUpdated dates are all auto-regenerated. **On `main`**: only validation + Answers upload + deleted-file cleanup + sync run; the 3 regen jobs early-exit (see tallyfy/documentation#56).
   Dated 2026-11-06 (#464): the `repo-screenshots` job also runs on both. On `staging` it uploads screenshots committed under `screenshots/launchbrightly/` and commits their inventory rows; on `main` it only checks them.
   Dated 2026-11-06 (#464): a `push-gate` job runs first in both workflows and stops the run, with one issue, when a GitHub App other than github-actions[bot] and tallyfy-workhorse[bot] put commits on the branch outside a merged pull request. See "The push gate" in `asset-management.md`.
   Dated 2026-11-17 (#548): one exception passes, LaunchBrightly's merge of its own pull request #N into `staging` when the newest `pr-validate.yml` run on its head that has the job "LaunchBrightly PR guard (#N into staging)" shows that job passed. Everything else above still stops the run, and three things now stop that passed before: on `staging`, a person's merge of a LaunchBrightly pull request whose guard has not passed, and a person's merge whose pull request cannot be found; and any push or merge whose maker the gate cannot read. See "The push gate" in `asset-management.md`.
   Dated 2026-11-18 (#555): a person's merge of a LaunchBrightly pull request is held to its guard when GitHub makes the merge, or when the head pushed straight to `staging` names an app other than the two allowed; earlier commits of such a push that name such an app still stop, as a merge commit's do. Commits that name no such app, pushed straight to `staging` by a person, are a person's push, which the gate trusts as before.
   Dated 2026-11-19 (#560): every pull request LaunchBrightly opened that reaches `staging` is held to its guard, whatever its commits name: a merged one by its merge commit, and an unmerged one whose head is on `staging` stops the run until GitHub marks it merged. So a person's command-line push of one of their pull request heads is held to its guard even when its commits name no app. Measured that day: GitHub records such a push as the pull request's merge, with the pushed head, or a pushed local merge commit, as its merge commit, and the activity API logs a push.
   Dated 2026-11-19 (#563): that check reads the open pull requests first and then the closed ones, fresh, so one GitHub marks merged between the two reads is still judged by its guard. One of theirs closed without merging whose head is on `staging` stops the run as before, now saying so; a re-run does not clear it, a person accepts it on the gate's issue.
3. Sync job rsyncs `src/content/docs/` to `support-docs` on the mapped branch
4. Cloudflare Pages auto-builds and deploys `support-docs`
5. Cloudflare Workers strip `/products` prefix and proxy to the Pages deployment

**Important:** There is NO auto-promotion from `staging` to `main`. Merging to `main` is a manual step to push content to production. The `staging` branch is the active working branch (default HEAD).

⚠️ **Runs take turns now, and a third push can still drop work (#296).** Since #311 (2026-10-02), `documentation-pipeline.yml` and `generate-ids.yml` carry a concurrency group per branch with `cancel-in-progress: false`, so runs take turns. GitHub keeps one waiting run per group, so a third push while one run works and one waits drops the waiting one. Whole-tree jobs are covered by the next run, but `generate-ids`, `generate-snippets` and `check-deleted-files` lose that commit's work (#296 stays open for that case). Until it is decided, still prefer merging into `staging` one at a time.
Dated 2026-10-03 (owner decision 218): those three now reconcile the whole tree on every run, with no stored state, so the run that replaces a dropped one does the dropped run's work. Read only before the change, staging held one page still on the all-zero placeholder id since 2026-01-15 (`pro/integrations/mcp-server/google-gemini/index.mdx`), the staging index held 3 entries for no page and the production index 1. A first run on the whole tree therefore had 1 id and 0 descriptions to write on staging, and 4 index deletes: the 3 orphans plus the placeholder page's old entry once that page has its id.

#### Deploying staging to production

**Current practice (2026-09-23): a full promotion is a pull request from `staging` into `main`, merged as a true merge commit after an independent check of the running staging site.** #283 (`d4fab7fc`) and #294 (`6fcb47e6`) both landed that way, each with two parents in `git rev-list --parents -n1`. Merge with `gh pr merge <n> --repo tallyfy/documentation --merge`. A subset ship, such as #263 or #268, is a different operation: a squash pull request into `main` carrying only named changes. The commands below are the underlying git, kept for reference; steps 4 and 5 still apply after the pull request merges.

**After the line-ending change (#215), merge an older branch with `-X renormalize`.** Every `.mdx` file is stored with LF line endings since #215. A branch cut before that change still has CRLF on the card lines of about 590 pages, and so does `main` until the first full promotion after it. A plain merge of such a branch reports a conflict on every page whose card lines that branch also changed, for example by a newer card run or a card copy. `git merge -X renormalize <branch>` treats the two line endings as the same and leaves only the real content conflicts. `gh pr merge --merge` cannot pass that option, so do that merge locally first. For a promotion, merge `main` into `staging` with `-X renormalize` and push it, then open the promotion pull request, which merges with no conflict. To read that promotion's diff by hand, use `git diff --ignore-cr-at-eol --stat origin/main origin/staging`: it leaves out the pages whose only change is their line endings, and a deleted page still shows. For an older work branch, merge `staging` into it the same way before its pull request. Measured on 2026-12-03: merging `main` into the renormalized tree gave 35 conflicted pages plainly and 5 with the option, the same 5 as before the change. Measured again on 2026-12-04, on the branch rebuilt on that day's `staging`: `main` was an ancestor of `staging` by then, so merging it gave no conflict, plainly or with the option. Afterwards, `git ls-files --eol 'src/content/docs/*.mdx' | grep -c -v 'i/lf'` must print 0; if it does not, run `git add --renormalize src/content/docs` and commit.

**After a promotion that carried a restore commit, merge `main` back into `staging` with `-s ours` (#627).** A promotion branch can carry commits that `staging` never gets. #627's branch carried two: a restore commit that kept `main`'s copy of 45 pages held on `staging`, hand-ported 8 and deleted the two-factor page, and a commit that set the ported pages' dates. A plain merge of `main` into `staging`, with or without `-X renormalize`, applies both to `staging`, putting the older copies back and deleting the two-factor page there. Merge back with `git merge -s ours origin/main` instead: it records `main` as merged and keeps `staging`'s tree. It also drops anything else that only `main` has, so first check that `git log --oneline origin/staging..origin/main` lists only the promotion's merge and its branch's own commits. Before you push, prove the merge: `git rev-parse HEAD^{tree} origin/staging^{tree}` prints one SHA twice, `git rev-list --parents -n1 HEAD` names two parents, and `git merge-base --is-ancestor origin/main HEAD` exits 0. Merge its pull request with `--merge`, never a squash, so `main`'s history lands in `staging`. If a promotion is ever reverted on `main`, revert that revert before the next promotion, or merge `main` back into `staging` with `-s ours` again after it. Otherwise the revert is a change only `main` made, and the next promotion keeps `main`'s reverted copies of those pages. Measured on 2026-12-04, after #627: a plain merge of `main` into `staging` gave a tree that differed from `staging`'s in 54 paths, the 53 kept or ported pages and the deleted two-factor page, while the `-s ours` merge back kept `staging`'s tree. The revert case was checked the same day in a scratch repository: with neither fix the next promotion kept the reverted copy, and each fix brought `staging`'s copy through.

**A subset ship that changes a page's `description` also copies that page's cards onto `main` (owner decision 2026-11-07, #500).** The card teasers in `## Related articles` come from each linked page's description, and the pipeline regenerates them only on `staging`, never on `main`. So after a subset ship changes a description, every card on `main` that links to that page keeps the old text, and tallyfy.com shows it until a full promotion. #484 and #488 left seven such cards saying "automated reminders" and "native notifications" after the pages were corrected; #493 fixed them. This step is the one exception to never editing Related articles by hand, and it applies only on `main`:
- For each page whose `description` the ship changes, find every `LinkTitleCard` line on `main` whose `href` is that page. Check the page's `description` is identical on `main` and `staging` once the ship is in, so no staging-only text is published. Also check staging's cards for that page are current: each teaser should equal what `scripts/generate-related-articles.py` makes from that description, which cuts it to two sentences or 100 characters (a cut ends in "..."), turns braces into square brackets and swaps a few words. A teaser that still shows an older description means staging's cards haven't caught up, because a card run failed or the search index was still updating when it ran. Wait for the next green staging pipeline run, check again, and copy only once the check passes.
- Replace each such line with the line `staging`'s generator wrote for the same `href`, byte for byte, keeping the file's line endings. Where staging has rebuilt a file's whole card block, so that line no longer exists there, copy that file's whole `## Related articles` block from `staging` instead; #493 did this for the reminders page. Until the first full promotion after #215, always copy the whole block: `staging`'s card lines are LF and `main`'s are CRLF, so one copied line, with either ending, makes the next promotion conflict on that page.
- Before you copy a line or a block, check every page it links to: each must exist on your branch (`main` once the ship is in) and have the same `title` and `description` there as on `staging`, because the generator builds a card's header from the title and its teaser from the description, and checks links only against `staging`. If a linked page fails, leave that card or block as it is on `main` and say so in the pull request.
- Check it adds no conflict to the next full promotion. Make the card copy its own last commit. Run `git merge-tree --write-tree --name-only <base> origin/staging` and the same with your branch in place of `<base>`; your branch must list no conflicted path that `<base>` doesn't (losing one is fine). In the ship's own pull request, `<base>` is your branch without the card commit, because the ship itself can add conflicted paths (#488 took `main` from 5 to 7). In a main-only pull request, `<base>` is `origin/main`. Teaser-only edits inside a block staging rebuilt add a path, which is how #493's first head was caught; if yours adds one, copy that file's whole block instead, or leave that file.
- Do it in the ship's own pull request. A separate main-only pull request, as #493 was, is only for cards that an earlier ship already left stale.

**A subset ship also carries the date of each page it changes (#492).** The pipeline never rewrites `lastUpdated` on `main` (#56), and a subset ship cherry-picks a page's content without the commit in which staging's date job moved its date, so tallyfy.com kept showing the old date. Measured 2026-11-09 on the 21 pull requests merged into `main` since 2026-10-28: 167 of the 168 page changes they made left the page's date behind. So, on the promotion branch, after the cherry-picks and any card copy, run:

```bash
python scripts/update-last-modified.py --promotion-base origin/main
```

- It rewrites only the `lastUpdated` line, and only on pages whose content the branch changes. The date is that page's newest authored change in the branch's own history, by the same rule as staging's date job with the Related articles block left out. A cherry-pick keeps its commit's author date, so the page gets the staging change's own date, the one staging.tallyfy.com shows. A page that only a card copy, a rewrap or a date edit touched keeps its date, and so does every page the branch doesn't change. A page that already shows a later date keeps it, so shipping an older staging change after a newer one never moves a date back.
- Commit the result on its own. The `promotion-dates` job in `pr-validate.yml` runs the same command with `--check` on every pull request into `main`, and fails while a changed page lacks its date. It reads the pull request's own commits, so build the branch with `git cherry-pick`: a page copied with `git checkout origin/staging -- <file>` gets the date of the commit that copied it.
- A full promotion needs nothing. The merge brings staging's dates, and the check passes.
- The cost: a page that staging edits again before the next full promotion, or before `main` is merged back into `staging` as #460 did, then conflicts on its `lastUpdated` line, because both branches changed it. Take staging's side, as step 3 below says. A merge back soon after the ship avoids the conflict. Dated 2026-12-04 (#627): after a full promotion that carried a restore commit, make the merge back with `git merge -s ours origin/main`, as "After a promotion that carried a restore commit" above says, because a plain merge back reverts the held pages on `staging`.

```bash
# 1. Ensure staging is clean and pipeline has passed
git checkout staging && git pull

# 2. Merge staging into main
git checkout main && git pull
git merge staging

# 3. Merge conflicts on auto-generated fields (lastUpdated, related articles)
#    should NOT occur under the current pipeline (see tallyfy/documentation#56):
#    staging is the sole owner of auto-regen, so main inherits the staging-frozen
#    values via merge and never regenerates them. If a conflict does appear, accept
#    the staging side — it's the regen source-of-truth.
git push origin main

# 4. Wait for pipeline to complete on main branch
#    - Check: https://github.com/tallyfy/documentation/actions
#    - Pipeline syncs to support-docs 'production' branch
#    - Cloudflare Pages auto-builds from support-docs

# 5. Purge Cloudflare cache (if needed for immediate visibility)
#    - Use Cloudflare dashboard or API with cloudflare_credentials.json

# 6. Return to staging
git checkout staging
```

**Whether a promote reached the live site: read `canonical_deployment`, never the newest deployment.**

Step 4 above ends at "Cloudflare Pages auto-builds from support-docs", and that is where the two
failures below live. Both were measured on 2026-09-19 and both make a working promote look broken or
a broken one look finished.

**A Pages production build can hang after cloning and never start.** Deployment `5ea5ff83` sat in
`build/active` for 22 minutes and published nothing. Nothing failed, so nothing said so, and the
deployment list showed a build in progress exactly as a healthy one does. Cancelling it and letting
the next commit build was what published.

⚠️ **The only usable signal is ELAPSED TIME against this project's own normal build, which was
5 to 7 minutes on that day. Two things that look like tells are NOT tells, and both were misread
here before the run finished.** A build whose log ends at `Success: Finished cloning repository
files` is normal: the build step has not flushed yet. So is a `modified_on` frozen seconds after
creation. Measured the same afternoon, deployment `bd71a9cc` read BOTH ways at about 4 minutes and
deployed successfully at about 7, so a retry fired against it on that reading was unnecessary and
both builds of the same commit then succeeded. **Wait out the project's normal duration with a
margin before calling a build hung, and derive that duration from its own recent deployments rather
than from this paragraph.**

**What the public sees is the project's `canonical_deployment`, which is not the same thing as its
`latest_deployment`.** Throughout that hang the canonical deployment was `e219dc2a` from 2026-09-17
while the latest was the hung `5ea5ff83`, so the live site was two days behind the branch and every
page read normally. Ask the Pages project for both and compare the canonical commit against the
commit you promoted:

```
GET /accounts/{account}/pages/projects/support-docs
  .result.canonical_deployment.short_id
  .result.canonical_deployment.deployment_trigger.metadata.commit_hash
  .result.latest_deployment.short_id
```

Same credentials as step 5 above. **Cancel a hung build rather than waiting it out**
(`POST /accounts/{account}/pages/projects/support-docs/deployments/{id}/cancel`), because cancelling
leaves the canonical deployment untouched while leaving it queued does not: a build that finishes
after a later one republishes the older tree. Then a new commit, or a retry, starts a fresh build.

**Note the direction: it fails toward "the promote did not work".** The page is unchanged, the
pipeline was green, and the next move a person reaches for is to promote again or to hunt a sync bug
that is not there.

🔴 **And the `sync` job runs `rsync -av --delete src/content/docs/` into support-docs, so a
promote REVERTS anything published there that `main` does not have, and DELETES any page that exists
only there.** Measured the same day: a subset promote of
three unrelated pages produced support-docs commit `c7ed9c24c`, which also took
`src/content/docs/pro/settings/org-settings/system-log.mdx` back by +13 / -67, undoing a correction
that had reached production through a support-docs promotion two days earlier. In that file,
`18 months` went from 7 hits to 0 and `not Administrator` from 0 to 1. Restored by #265, and it
never reached a customer only because the build that would have published it was the hung one above.

**So before any promote, check that `main` is not behind what is published.** This file already says
not to ship content through the support-docs promotion, which is the other half of the same rule;
the mechanical guard for that half is `tallyfy/support-docs#270`.

#### Holding a path back from production (`.github/promotion-holds.txt`)

Sometimes content is ready to write but not ready to publish, usually because the screen it
describes isn't in production yet. Put the path on hold instead of relying on someone
remembering. Nine SSO pages went live on 2026-06-18 and stayed live for seven weeks against a
screen that didn't exist, because the only thing holding them back was a sentence in a GitHub
issue (#88, #118).

- Add a line to `.github/promotion-holds.txt`: `<id>  <glob>  <reason>`. The `promotion-hold-gate`
  job then fails any promotion whose tree contains a matching file, before `sync` can copy
  anything to support-docs.
- The check is presence-based, not diff-based - it fails if the promoted tree *contains* the
  path, whether or not this promotion changed it. A full promotion here lands as a merge commit
  from a `staging` to `main` pull request (#283, #294 and earlier), and the
  `workflow_run` event carries no previous-main SHA, so a diff-based check would have no base
  and would pass when it couldn't compute an answer.
- ⚠️ **A hold blocks a PUBLICATION and cannot block a DELETION.** This follows from the line
  above and is exactly backwards from what most people assume when they reach for a hold. The
  candidate set is `git ls-tree` of the promoted commit (`check()` in `promotion-hold-check.py`, matched
  in `matching_paths()`), and a file being deleted is absent from that tree, so it matches no glob and the
  gate passes green while the deletion ships. Measured 2026-08-13 with the checker's own
  fixture builder, both directions on one invocation: same hold list, same branch, held path
  present → `rc=1` blocked, held path absent → `rc=0` ships (tallyfy/documentation#135). There
  is no mechanism here for holding a deletion back: read the promotion's diff by hand, or do
  not promote. Covering deletions would need a previous-`main` base to diff against, which is
  the thing the presence-based design deliberately avoided. Dated 2026-12-10 (#640): an
  `as-on-main` line holds back the deletion of one exact page, because it pins the page's copy
  instead of diffing; see "Holding pages as on main (#640)" below.
- ⚠️ **The hold only guards the road through this repo.** Production content can also be
  published by merging `support-docs` `staging` into `support-docs` `production`. That is a
  merge in another repository which this pipeline never observes, `support-docs` `staging`
  already carries an rsynced copy of this repo's `staging` content, and Cloudflare Pages builds
  that branch on push. So that road publishes this repo's unpromoted content with the gate
  never invoked, and it is a road in routine use (`support-docs#227`, merged 2026-08-12,
  carried 74 files under `src/content/docs`). **Never use the `support-docs` promotion to ship
  content ahead of this repo's `main`.** Promote here first, let the pipeline sync, and keep
  the `support-docs` merge for framework changes. Tracked as tallyfy/documentation#135.
- ✅ **That second road is now gated too, as of 2026-08-13.** The `sync` job emits the hold
  list into `support-docs/promotion-holds.txt` (via `--emit-effective-holds`, so a hold
  released by a `[release-hold:]` marker does not fail a build over there), and
  `support-docs/scripts/promotion-hold-build-gate.mjs` is chained first into that repo's
  `npm run build`, failing the build on the `production` branch when a held path is present.
  It is a build step and not a workflow on purpose: Cloudflare Pages builds that repo on push
  through its git integration, so a workflow reacting to the push would go red **after**
  publication. Pages will not publish a failed build, which is what makes the build the only
  real gate on that road. The two gates share glob semantics deliberately, and that agreement
  is measured rather than assumed: `fnmatch.fnmatchcase` and the JS translation returned
  identical matches over 8 globs x 704 real content paths on 2026-08-13.
- Release a hold by deleting its line (a reviewable diff), or for one promotion only by naming
  it in the merge commit: `git merge --no-ff staging -m "Promote staging to main [release-hold: <id>] <why>"`.
  A plain `git merge` fast-forwards and carries no message of yours, so the marker needs `--no-ff`.
  With a pull request promotion, put the marker in the merge commit instead:
  `gh pr merge <n> --merge --subject "Promote staging to main [release-hold: <id>] <why>"`. The gate
  reads the whole message of the promoted commit (`git log -1 --format=%B`), so subject or body both work.
- Check it locally before pushing: `python3 scripts/promotion-hold-check.py --self-test`. The
  same self-test runs in CI on every promotion, so the gate proves it can go red rather than
  only ever being seen passing.
- An edit to a page `main` already has cannot be held, so content that waits on a launch is
  tracked by a pinned issue instead. Before any promotion or subset ship, read the repo's pinned
  issues and leave out every commit they name. Dated 2026-11-14: #537 names squash commit
  9acbec4de4 (#540, next app version pages), held until the new app launches.
- Dated 2026-12-10 (#640): an edit to a page `main` already has can now be held, and so can a
  deletion, by an `as-on-main` line. The next section says how.

#### Holding pages as on main (#640)

When `staging` rewrites a page for an app customers don't use yet, an `as-on-main` line in
`.github/promotion-holds.txt` keeps production's own copy of that page. A promotion whose copy of
a listed page differs from the listed one fails the `promotion-hold-gate` job, so `sync` copies
nothing to support-docs. Unlike a presence hold, this covers a page `main` already has, a page it
doesn't have yet, and a deletion.

- The line is `as-on-main <exact path> <blob>`. The blob is `main`'s copy when the line was
  written, or `absent` when `main` had no such page. The gate compares the promoted tree's copy
  with it, so it needs no previous-`main` base. There is no release marker: only removing the line
  releases the page. The lines live in the same file, which the gate already reads from `staging`,
  so no workflow changed.
- Write the lines with `scripts/promotion-hold-check.py`, never by hand. Each command below is run
  from a checkout after `git fetch origin`. A change to the list reaches `staging` by pull request.
- **The order rule.** The checker that reads these lines must be on `main` before the first line
  reaches `staging`. `main`'s older checker reads an `as-on-main` line as a presence hold, or
  rejects it as a duplicate id or a short reason. Either way every run on `main` stops at the gate
  and nothing publishes, LaunchBrightly pictures included. It fails closed, but it stops every ship.
- **The support-docs road.** The `sync` job writes the `as-on-main` lines into the list it sends
  to support-docs, after the presence holds and sorted by path, and support-docs' production build
  fails when a held page is not `main`'s copy (`tallyfy/support-docs#404`). So a merge of
  support-docs `staging` into `production` cannot publish the rewritten pages. Never ship content
  that way all the same, as the section above says. The list `sync` sends is read from `staging`
  on both roads, so the support-docs gate must be on support-docs `production` before the first
  `as-on-main` line reaches `staging` here. The gate before it reads such a line as a presence
  hold named `as-on-main`, and fails every support-docs production build.

**1. Hold the pages.** On the branch that carries the rewrite, or on a branch off `staging`
before it, pin every page the rewrite changes:

```bash
python3 scripts/promotion-hold-check.py --pin-as-on-main origin/staging...<rewrite branch>
```

The three-dot range is what the rewrite branch changes since it left `staging`. Each page gets
its copy on `origin/main` (`--pin-from` changes that), or `absent`. Commit the list. The lines
must reach `staging` no later than the pages they hold. A page already held is re-pinned, and
every other line in the file is kept.

**2. Promote in full with a restore commit.** A promotion can no longer be `staging` itself,
because the restore commit must never land on `staging`:

```bash
git switch -c promote/<date> origin/staging
git merge --no-ff -X ours origin/main   # only when main has commits staging lacks
python3 scripts/promotion-hold-check.py --restore-as-on-main
python3 scripts/promotion-card-restore.py
git push -u origin HEAD
```

The restore writes one commit that puts back `main`'s copy of every held page, removes every
page held as `absent`, and removes every path on a presence hold that `main` doesn't have, as
#627's restore commit did by hand for the two-factor page. It then runs the whole check on the
result and prints the merge-back. It refuses to run on `main` or `staging`, on a dirty tree, when
`main` has moved past a pin, or when a path on a presence hold is on `main` already, because no
commit can make that promotion pass. Run it last, after any other change to the branch. The
`promotion-dates` check, and `update-last-modified.py --promotion-base`, skip a page whose copy
on the branch is byte for byte `main`'s, so a restored page needs no date and gets none: a date
written on it would break its pin. To ship a
presence-held path with a `[release-hold: <id>]` marker instead, put that path back after the
restore. Open the pull request into `main`, merge it with `--merge`, and then
merge `main` back into `staging` with `-s ours`, as "After a promotion that carried a restore
commit" says. Skip that merge-back and a later promotion keeps `main`'s copy of those pages even
after the list is emptied.

Dated 2026-12-22 (#673): `promotion-card-restore.py` fixes a Related articles card on a page that
isn't held when the page it links is. A card is written from the page it links, so `staging`'s card for
a held page carries `staging`'s words, and no hold covers the page the card sits on. The promotion of
2026-12-22 would have put 34 such pages on tallyfy.com, with "Tallyfy has no star or Favorites" and
"self-serve" single sign-on among the cards. The script follows the rule #500 set for subset ships: a
card goes to `main` only when it says what the linked page says there. It reads the pages the branch
changes, and writes such a card again from the linked page's title and description on the branch. A card
whose page isn't on the branch is taken out. When that would leave a page with no card, which the Markdown
lint refuses, the script stops and names the page. It leaves a page that is `main`'s copy alone, so a card
that is already out of date on `main` needs a subset ship.
It writes one commit, `--check` only reports, and it goes after the restore, because it compares the
restored pages. Merge `main` in first when `git log origin/staging..origin/main` lists anything, or
the pull request conflicts wherever a subset ship and `staging` changed the same line. `-X ours` keeps
`staging`'s side of a conflict, so read each conflicted page that isn't held before you push.

**3. A subset ship that changes a held page.** A fix true for both apps still reaches `main` by a
subset ship off `main`. If the ship changes a held page, re-pin that page to the ship's copy on
`staging` first, or the gate refuses the ship:

```bash
python3 scripts/promotion-hold-check.py --repin-as-on-main origin/main...<ship branch> --pin-from <ship branch>
```

Use three dots, as in step 1. They name what the ship changes since it left `main`. Two dots
would also name a held page that `main` changed after the ship branched, and pin it to the ship's
older copy. It touches only pages already held, so the ship's other pages stay unheld. When the ship changes
no held page it says so and writes nothing, which also answers whether the ship needs a re-pin.
The same applies to a LaunchBrightly picture ship that edits a held page.

**4. Move day.** When customers move to the new app, remove every line, except a line whose
comment in the list says its page waits for something else. Name each of those pages with
`--keep-as-on-main`, once per page:

```bash
python3 scripts/promotion-hold-check.py --empty-as-on-main --keep-as-on-main <path>
```

A name the list does not hold is refused, and then nothing is removed. Merge that into
`staging`, then promote in full as in step 2. While a presence hold is active,
the restore still removes its paths, and while a kept line is left, the restore still puts back
`main`'s copy of its page. With neither left, the restore makes no commit and the
promotion can be `staging` itself. After the promotion merges,
`git diff --stat <promoted staging commit> origin/main -- src/content/docs/` must list only paths
on a presence hold or a kept line, and pages whose cards `promotion-card-restore.py` fixed. Leave a
kept page alone: it ships when its own line is deleted, as its comment says. Leave a page with fixed
cards alone too, because `staging`'s copy has a card that isn't true on tallyfy.com yet. That script's commit
lists them. Any other page in the list kept `main`'s copy because a merge-back was skipped;
ship it by a pull request into `main` that checks it out from `staging`. Until that promotion, reverting the
emptying commit on `staging` brings the lines back exactly as they were.

**Proof.** `python3 scripts/promotion-hold-check.py --self-test` runs 24 cases for these lines,
each with a red and a green arm: a changed, deleted or added held page refused; held pages as on
`main` with an unheld fix passing; the restore end to end, with and without a presence-held path;
the stale-pin, published-hold and wrong-branch refusals; the subset-ship re-pin; the move-day
undo, with and without a kept page; and the list sent to support-docs, which carries every pin after a body that pins leave
unchanged, whatever their order or the source commit.

#### Verifying deployment
- Staging: `curl -s https://staging.tallyfy.com/products/pro/ | head -50`
- Production: `curl -s https://tallyfy.com/products/pro/ | head -50`
- Dated 2026-12-03 (#184): the two lines above show that each site answers, not which build it serves. To see whether your change reached staging, count a phrase you added on its page, on both sites. Set `P` to the phrase and `U` to the page's path after `/products/`:

  ```bash
  P='a phrase you added'; U='pro/launching/troubleshooting-launch-permissions'; Q="zq-made-up-$RANDOM"; for H in staging.tallyfy.com tallyfy.com; do B=$(curl -sf "https://$H/products/$U/") && [ -n "$B" ] && echo "$H phrase=$(printf '%s' "$B" | /usr/bin/grep -oF -e "$P" | wc -l | tr -d ' ') made-up=$(printf '%s' "$B" | /usr/bin/grep -oF -e "$Q" | wc -l | tr -d ' ') chars=${#B}" || echo "$H COULD NOT FETCH"; done
  ```

  Your change is on staging when `phrase` is at least 1 on staging.tallyfy.com. It has not reached production while `phrase` is 0 on tallyfy.com, and right after a promotion that can also be the cache (see "Cache purge timing" below). `made-up` is a phrase no page has, so it must be 0 on both sites; anything else means the count is broken. `COULD NOT FETCH` means that site returned no page, so the counts say nothing. Pick a phrase with no quote marks or ampersands, which the page's HTML may encode. Measured 2026-12-03 on that page with `P='Whoever launches'`, which only staging had: `staging.tallyfy.com phrase=3 made-up=0 chars=355282` and `tallyfy.com phrase=0 made-up=0 chars=355117`. A phrase only production had, `how to fix the most common issues`, counted 0 and 1, and a page that does not exist printed `COULD NOT FETCH` for both sites.
- Check CF Pages build: GitHub Actions logs show sync status
- **Verifying a PROD (main) deploy:** `gh run list` mislabels the `workflow_run`-triggered main pipeline as `[staging]` (it runs in the default-branch context), so don't trust its branch label. Instead confirm: (1) what the run's `sync` job did, and (2) when it committed, that the CF Pages `support-docs` production deployment for that commit reached `deploy/success`.

  **Step 1 has two correct outcomes, and only one of them makes a commit.** Read the `sync` job's own log, never the whole run's, because several jobs in this workflow print the same `No changes to commit` words. And match only what the step printed when it ran. GitHub prints each step's whole script at the top of that step's log, so the script's own `echo "No changes to commit"` and `git commit -m "Sync docs from tallyfy/documentation"` lines are in every `sync` log, whatever the run did. A plain grep for either phrase matches on every run and cannot tell a commit from a no-op.

  ```bash
  JOB=$(gh run view <run-id> --repo tallyfy/documentation --json jobs --jq '.jobs[] | select(.name=="sync") | .databaseId')
  LOG=$(mktemp)
  [ -n "$JOB" ] && gh run view --job "$JOB" --repo tallyfy/documentation --log > "$LOG" && [ -s "$LOG" ] || echo "COULD NOT READ THE SYNC LOG"
  /usr/bin/grep -E 'Z \[production [0-9a-f]{7,}\] Sync docs from tallyfy/documentation$' "$LOG" && echo COMMITTED
  /usr/bin/grep -E 'Z No changes to commit$' "$LOG" && echo NO-OP
  ```

  Both patterns start at the `Z ` that ends each log line's timestamp and run to the end of the line. git's own commit line, `[production 5574fe3] Sync docs from tallyfy/documentation`, and the `echo` output sit straight after the timestamp. Every printed script line has a colour code (`^[[36;1m`) in between, so the script never matches. Exactly one of the two should print. If neither does, this log cannot tell you, so do not guess. A staging run commits to `staging` and prints `[staging <sha>]`, so the first pattern stays silent on it by design: swap in `staging` to check a staging sync. The printed script also carries `TARGET_BRANCH=production` or `TARGET_BRANCH=staging`, which tells you which branch the run was for when `gh run list` will not. Measured 2026-09-23 UTC on six real `sync` logs: the plain grep matched both phrases in all six, and these patterns (branch name set to each run's target) gave the right answer in all six. That was four commits, runs 35806223175 and 34427272145 to `production` and 35804809862 and 35779685248 to `staging`, and two no-ops from 2026-08-12, 31621930044 to `production` and 31614981833 to `staging`.

  - **It committed.** support-docs `production` has a new `Sync docs from tallyfy/documentation` commit whose body carries a `Source commit: <sha>` trailer naming the documentation `main` tip the job checked out (`gh api 'repos/tallyfy/support-docs/commits?sha=production&per_page=1' --jq '.[0].commit.message'`). Check your promotion is in it with `git merge-base --is-ancestor <promotion sha> <trailer sha>`, since another push to `main` can land before the job checks out. Then do step 2 for that commit.
  - **It printed `No changes to commit`.** Nothing the run would write differs from what `production` already carries, so there is no commit, no push and no Pages build. That is a correct no-op, not a failed deploy, and step 2 has nothing new to find: the newest deployment is the previous one. Confirm instead that the page you changed already serves the new content.
  - **It printed `DO NOT PUBLISH:`** (since #311). The publish guard found a commit after the gated one that was not the pipeline's own generated commit, so this run published nothing and the run for that push publishes it. That is correct, not a failed deploy. Read it with `/usr/bin/grep -E 'Z (PUBLISH|DO NOT PUBLISH): ' "$LOG"`; a run that publishes prints `PUBLISH:` first.

  **PR #273 reached `main` on 2026-09-23, in the promotion PR #283 (`d4fab7fc`), so a production run can be a no-op again.** Before that, `main`'s copy of `scripts/promotion-hold-check.py`, which the `sync` job runs from its `main` checkout, wrote a per-promotion `# Source commit:` line into `promotion-holds.txt`. While that copy was on `main`, the file changed on every run, so every production run committed. The #283 sync, support-docs `5574fe3f`, removed the line, and the next production sync, `885bfba6` for promotion #294, did not touch the file. The `Source commit:` trailer on the sync commit comes from the workflow file, which a `workflow_run` workflow reads from the default branch, `staging`.

  ⚠️ **Step 2 cannot be done with `gh`, and the failure looks exactly like a failed deploy.** `gh` only ever talks to GitHub, so it routes a Cloudflare path there and answers `Not Found (HTTP 404)` with a `documentation_url` of `docs.github.com`. That reads as "the deployment isn't there", and the natural response is to re-run a publish that already succeeded. This file prescribed `gh api 'accounts/<account_id>/pages/...'` until 2026-08-14; it never worked (tallyfy/documentation#139). Use `curl`:

  ```bash
  AID=$(jq -r .account_id ../cloudflare_credentials.json)
  TOK=$(jq -r .api_token   ../cloudflare_credentials.json)
  curl -s -H "Authorization: Bearer $TOK" \
    "https://api.cloudflare.com/client/v4/accounts/$AID/pages/projects/support-docs/deployments?env=production&per_page=1" \
    | jq -r '"success=\(.success) rows=\(.result | length)", (.result[] | "\(.short_id) \(.latest_stage.name)/\(.latest_stage.status) skipped=\(.is_skipped) \(.created_on)")'
  ```

  Dated 2026-11-07 (tallyfy/work-queue#4779): the jq line above now prints `success=` and `rows=` before the deployment. Until then it printed only the deployment, so a failed read (no network, a wrong token) printed nothing or only a jq error, the same as a project with no deployment. Trust the row only after `success=true rows=1`.

  Read `is_skipped` as well as the stage. A skipped build (commit message carrying `[skip ci]` or a sibling marker) still appears in the deployments list with a `github:push` trigger and looks like a real build, but its stages never start. Two controls, both cheap: `?env=preview` must return *different* rows (the `staging` ones), and a fabricated project name must return `success: false` rather than an empty-looking pass.

  **A sync commit can get no deployment at all, and then the newest deployment is the old one (2026-11-05, tallyfy/work-queue#4779).** Run 42061445501's `sync` pushed support-docs `f08e49b2` to `production` at 16:11:05Z and the run was green, but Pages never created a deployment for it. The newest production deployment stayed `48ba5bfb` from 2026-11-02, so the curl above printed a finished `deploy/success` row, and tallyfy.com served the old tree for about three hours. So match the commit, not only the stage: the production deployment's `deployment_trigger.metadata.commit_hash` must equal the full SHA of the sync commit.

  ```bash
  SYNC=<full SHA of the support-docs sync commit>
  [ ${#SYNC} -eq 40 ] && curl -s -H "Authorization: Bearer $TOK" \
    "https://api.cloudflare.com/client/v4/accounts/$AID/pages/projects/support-docs/deployments?env=production&per_page=10" \
    | jq -r --arg s "$SYNC" '"success=\(.success) rows=\(.result | length)", (.result[] | select(.deployment_trigger.metadata.commit_hash == $s) | "\(.short_id) \(.deployment_trigger.type) \(.latest_stage.name)/\(.latest_stage.status)")'
  # Control, same header: a made-up project must print "control success=false rows=0".
  curl -s -H "Authorization: Bearer $TOK" "https://api.cloudflare.com/client/v4/accounts/$AID/pages/projects/zq-made-up-$RANDOM/deployments?env=production&per_page=10" | jq -r '"control success=\(.success) rows=\(.result | length)"'
  ```

  Only `success=true rows=10` with no deployment line under it counts as a miss. Anything else means the read failed, so do not start a build: no output at all (a short SHA, which the length test refuses, or no network), `success=false`, or a jq error. The read covers the 10 newest production deployments, which went back about 31 hours on 2026-11-07, so run it soon after the sync. A pushed commit normally gets its `github:push` deployment within seconds: 2.5 to 4.1 seconds after the commit on each of the 12 other production pushes from 2026-11-02 to 2026-11-07. So a miss after the project's normal build time means Pages missed the push, and nothing builds it until the next push. Derive that build time from the project's recent deployments, as for a hung build above. Then start a deployment by hand. Pages writes need the legacy key: the Bearer `api_token` got `Authentication error` (10000) on this call that day, as it does on a retry (`~/GitHub/REFERENCE/CREDENTIALS.md`).

  ```bash
  AID=$(jq -r .account_id ../cloudflare_credentials.json)
  EMAIL=$(jq -r .account_email ../cloudflare_credentials.json)
  KEY=$(jq -r .api_key ../cloudflare_credentials.json)
  curl -s -X POST -H "X-Auth-Email: $EMAIL" -H "X-Auth-Key: $KEY" -F branch=production \
    "https://api.cloudflare.com/client/v4/accounts/$AID/pages/projects/support-docs/deployments" \
    | jq '{success, id: .result.short_id, commit: .result.deployment_trigger.metadata.commit_hash, errors}'
  ```

  Never print `$EMAIL`, `$KEY` or the raw response. The call builds the branch tip, so check that the returned commit is the sync commit or a later one, then wait for `deploy/success` and for `canonical_deployment` to name it. On 2026-11-05 that was `cf7fd6e7`, an `ad_hoc` deployment, canonical at 19:08:43Z. Before the POST, check the legacy headers work with a read: with them, a GET of `support-docs` deployments returned `success: true` on 2026-11-07, and a made-up project returned `success: false` (error 8000007). The same miss shows on GitHub, which `gh` can read: Pages writes a `Cloudflare Pages` check run on each support-docs commit it builds, whose `external_id` is the deployment id, and `f08e49b2` had none until the hand-started build. A build skipped by the project's watch paths (`public/*`, `src/*`, `documentation_assets.csv` on 2026-11-07) writes none either.
- **Cache purge timing:** purge tallyfy.com only AFTER the Pages build is `deploy/success` (purging mid-build re-caches the old bundle). Purge needs the legacy `X-Auth-Email` + `X-Auth-Key` headers (the Bearer token lacks Zone:Cache Purge); purge the specific changed `/products/...` URLs for a surgical refresh.
- **Core Concepts Linking Pattern**: 
  - Link sparingly to core concepts from the reference list when first mentioned in article body
  - Format: `[templates](/products/pro/documenting/templates/)`, `[tasks](/products/pro/tracking-and-tasks/tasks/)`
  - Dated 2026-10-29 (#433): until then this example used an `mdc:` prefix (`mdc:products/pro/documenting/templates`). Eight article links copied it, and `scripts/validate-internal-links.py` checks only links that start `/products/`, so none was caught.
  - Only link when it adds value for understanding the current topic
- Link only first occurrence in a section
- Use descriptive anchor text (not "click here")
- Add "See also" sections when helpful
- Verify all links are valid
- Don't over-link (distracts readers)

### External Link Requirements
**All links to domains NOT ending in tallyfy.com must be nofollow and open in new tab:**

**Astro Starlight Format**:
```markdown
[Link Text](https://example.com)<a href="https://example.com" rel="nofollow noopener noreferrer" target="_blank"><sup>[1]</sup></a>
```

**Example**:
```markdown
Learn more at [Google Analytics](https://analytics.google.com)<a href="https://analytics.google.com" rel="nofollow noopener noreferrer" target="_blank"><sup>[1]</sup></a>
```

**Note**: The superscript number should increment for each external link on the page
