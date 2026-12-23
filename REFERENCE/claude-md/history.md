# What the writing rules said before, and when they changed

> Old wording and old measurements of the writing rules. The rules that count today are in
> `../../DOCS-VOICE.md`. Newest first. Add a dated part here when a rule changes, and never
> reword an old one.

## 2026-12-23: one page holds the writing rules (#716)

`DOCS-VOICE.md` became the one page for how an article is worded. Until then `CLAUDE.md` and
`writing-style.md` had word lists and rules of their own, and some of them asked for what the check
in CI refuses. What went out of each file is in git:

| File | Last commit with the old text |
|---|---|
| `CLAUDE.md`, "Humanizing Rules Integration" | `bbe4a71d2` |
| `REFERENCE/claude-md/writing-style.md` | `3be2e0b08` |
| `DOCS-VOICE.md` | `3be2e0b08` |
| `.github/ai-tells.txt` | `6bc3ae1b7` |

What changed in the rules:

- There is no quota any more for contractions, for short and long sentences, or for asides. The old
  pages asked for at least one contraction in an article, three in a longer one, and a mix of
  sentences from 3 to 30 words.
- A question that the writer answers in the next sentence is out everywhere. `writing-style.md`
  still showed two as good examples.
- "Think of it as" and "You might be wondering" are out. A comparison is one plain sentence.
- "In order to", "prior to", "hurdle", "looking to", "it turns out" and "supercharge" are ordinary
  words again. The check in CI no longer marks the last four.
- "Most people miss" and "studies show" became warnings in that check. Take them out all the same.

## 2026-12-23: the skill `docs-pangram-check` went (#716)

It scanned a finished page with Pangram, a paid AI-text detector, and rewrote what the detector
flagged. Tallyfy no longer has an account there (owner decision 2026-12-21). The last commit that has
the skill is `3d0a6639a`.

## 2026-09-03: a word list finds nothing

`CLAUDE.md` said this until 2026-12-23, below its list of banned words:

> ⚠️ **The blacklist above is fully satisfied and catches nothing.** Measured across all 505
> eligible articles on 2026-09-03: **all 26** zero-tolerance entries appear **zero** times in the
> prose a reader sees. (One raw file carries "stakeholders", inside a fenced example block.)
> Control on the same sweep: 258 files contain "template", so the probe was not blind. A green
> result against that list therefore says nothing about whether an article reads as
> machine-written.
>
> What the owner actually objects to is a **move, not a vocabulary item**: a sentence that promises
> significance and defers the fact. He named three, and none of them contains a banned word, so no
> word list could ever have found them: *"This is the part worth knowing before you build"*,
> *"the hard part"*, *"what nobody knew"*.

`DOCS-VOICE.md` said this until the same day, under "Why a word list was not enough":

> CLAUDE.md carries a 26 word blacklist. Measured across all 505 eligible articles on 2026-09-03,
> **all 26 appear zero times** in the prose a reader sees. (One raw file carries "stakeholders",
> inside a fenced example block.) The rule was fully satisfied and caught nothing.
>
> The owner then named three phrasings he never wants to read, and **none of them contains a
> banned word**, so no word list could ever have found them. What he objects to is a move, not a
> vocabulary item: a sentence that promises significance and defers the fact. So the checker looks
> at shapes.

## The comments of `.github/ai-tells.txt` until 2026-12-23

A command writes that file now, and leaves these comments out. They say how each rule was measured,
and why it is as wide or as narrow as it is. Two of the rules they explain are gone from the list
(`difficulty-hurdle` and `inflation-looking-to`), and so is `revelation-turns-out`. For the rules that
stood between the comments, read the file at commit `6bc3ae1b7`.

```text
# AI rhetorical tells - the rule list
#
# WHAT THIS IS
# One rule per line, enforced by scripts/ai-tell-check.py, which runs as the `ai-tell-gate` job
# in .github/workflows/documentation-pipeline.yml and blocks `sync` - the job that puts an
# article in front of a reader.
#
# WHY IT IS DATA AND NOT CODE
# So a rule can be argued with in a diff. Adding, demoting or deleting one is then a reviewable
# change with an author and a date, instead of a line buried in a script.
#
# FORMAT - six pipe-separated fields:
#
#   id | class | severity | scope | pattern | name
#
#   id        lowercase letters, digits and hyphens. Unique. Named in every report and in
#             REQUIRED_RULE_IDS, so removing one is a deliberate code change and not a quiet edit.
#   class     one of the taxonomy classes in DOCS-VOICE.md. A class this checker does not know
#             is a HARD failure, so a typo cannot create a category nobody reviews.
#   severity  ERROR blocks the publish. WARN is printed and does not block.
#   scope     prose | description | both. `description` is the frontmatter description value,
#             which ships to search results and to Tallyfy Answers, so it is prose a reader sees.
#   pattern   a Python regex, matched case-insensitively, OR `builtin:<name>` for a shape a
#             single regex cannot express. A builtin with no implementation is a HARD failure.
#   name      what the move IS, in words, for the report line. At least 12 characters.
#
# A line that does not parse is a HARD FAILURE, never a skipped line. A missing file is fatal
# too, so the mechanism cannot be removed quietly. Every rule must also have a fixture in
# FIXTURES inside the checker, or it is a hard failure - a rule nothing proves can fire is
# indistinguishable from one that has quietly stopped matching.
#
# TUNING IS THE WHOLE JOB, AND THESE ARE MEASURED ON THE REAL 505 ARTICLES
# A gate firing on a large share of the corpus gets switched off in a week, so every rule here
# was widened from the owner's complaint and then narrowed until it separated. Measured
# 2026-09-03 on all 505 eligible articles. The four that needed it most:
#
#   naive rule           raw file   prose only   tuned rule fires in
#   any "Here's"         130 files  130 files    1 file
#   any ", <word>ing"    292 files  221 files    6 files
#   any "?"              327 files  305 files    8 files
#   any "not just"        61 files   61 files    6 files
#
# TWO COLUMNS BECAUSE THE ANSWER DEPENDS ON WHERE YOU LOOK, and the difference is the point.
# "raw file" counts the whole .mdx; "prose only" counts what this checker actually reads, after
# the generated `## Related articles` and <CardGrid> blocks are excluded. Those blocks alone
# account for 106 of the 327 files carrying a question mark, and a finding in one of them is a
# finding a human cannot fix.
#
# "Here's how to fix it" and "Here's where to click" are GOOD documentation sentences. The
# discriminator is the abstract significance noun after the definite article, never the word
# "here's". A question in an H2 is legitimate documentation structure; a question in body prose
# that the next sentence answers is the banned move.
#
# The participle rule is an ALLOWLIST for the same reason. `,\s+\w+ing` matches 432 times across
# 221 files here, and the top of that list is "including" (30), "pricing" (10), "nothing" (6),
# "billing" (5), "onboarding" (5) and "during" (4) - four of which are not even verbs. That is
# syncing-scripts#583 exactly, where the same spelling flagged billing, pricing and onboarding
# in 288 files while catching 0 of the 7 phrases it was written for.
#
# Run it before you push:
#   python3 scripts/ai-tell-check.py --self-test
#   python3 scripts/ai-tell-check.py --files src/content/docs/pro/.../index.mdx --strict
#
# ---------------------------------------------------------------------------------------
# MANUFACTURED REVELATION
# A sentence that promises significance and defers the fact. The owner named two of these by
# name: "This is the part worth knowing before you build" and "what nobody knew".
# ---------------------------------------------------------------------------------------
# DIFFICULTY FRAMING
# Telling the reader something is hard, in place of telling them what it is. "the hard part" is
# the owner's third named phrasing, and it was live in this corpus when the gate was written.
#
# "hurdle" added 2026-10-22 (tallyfy/documentation#392). It calls a problem an obstacle in place
# of saying what the problem is. Measured on all 508 eligible articles that day: 4 hits in 4
# files ("the first hurdle", "faces these hurdles", "several hurdles", "the blank page hurdle").
# Every one is the tell and none is a literal hurdle, so all four went into the baseline.
# ---------------------------------------------------------------------------------------
# MANUFACTURED EXCLUSIVITY
# Flattering the reader for knowing what the article is about to tell them.
# ---------------------------------------------------------------------------------------
# SELF-ANSWERED QUESTIONS
# A question the writer asks himself purely to answer in the next breath. Headings are exempt:
# this repo teaches through question headings and that is correct documentation structure.
# ---------------------------------------------------------------------------------------
# FALSE CONTRAST
# Setting up a straw alternative so the real subject looks larger. Demoted to WARN: "not just"
# has an ordinary sense and hits 62 of 505 files unmodified, which is exactly the level at
# which people switch a gate off.
# ---------------------------------------------------------------------------------------
# FALSE INTIMACY
# Performing a conversation with the reader that is not happening.
# ---------------------------------------------------------------------------------------
# CONCLUSION SIGNPOSTING
# Announcing a summary in place of writing one.
#
# "It's important to note" added 2026-10-22 (tallyfy/documentation#392). The same move as "the
# key thing to remember": a label on a point in place of the point. Straight and curly
# apostrophes and "it is" are all matched, as in the rules above. Measured on all 508 eligible
# articles that day: 0 hits, and 0 for "important to" followed by any word.
# ---------------------------------------------------------------------------------------
# INFLATION VERBS
# Marketing verbs where a plain one would do. Split by how certain the tell is: the hard list
# has no ordinary documentation sense, the soft list does and is a WARN.
#
# Three more added 2026-10-22 (tallyfy/documentation#392), each ERROR because, as written, none
# has an ordinary documentation sense. Measured on all 508 eligible articles that day: 0 hits
# for each.
#   bespoke       a marketing word for "custom".
#   looking to    sales talk for "want to". The bare phrase also has an ordinary sense ("looking
#                 to the right", "looking to Tallyfy for answers"), so the rule fires only when
#                 the next word is lowercase and is not an article, a pronoun or a direction.
#                 The corpus has 22 "looking" and no "looking to" at all, so those exclusions
#                 are proven by CLEAN_CONTROL in the checker rather than by the corpus. One
#                 false positive is accepted: "looking to managers for help" would fire.
#                 Excluding "<word> for" would also drop real hits such as "looking to plan
#                 for", and the corpus has no case of either.
#   today's fast-paced   the scene-setting opener. The match stops at "fast-paced", so any noun
#                 after it is caught: world, business world, market, environment.
# ---------------------------------------------------------------------------------------
# VAGUE ATTRIBUTION
# Borrowing authority from a source that is never named.
# ---------------------------------------------------------------------------------------
# PARTICIPIAL TAILS
# A finished sentence with a decorative "..., ensuring X" clause bolted on. An ALLOWLIST of tell
# participles inside the checker, never a bare \w+ing suffix match - that spelling flagged
# billing, pricing and onboarding across 288 files in syncing-scripts#583 while catching 0 of
# the 7 phrases it was written for.
# ---------------------------------------------------------------------------------------
# GLYPH TELLS
# CLAUDE.md already bans em-dashes in all content and nothing enforced it. The invisible family
# is the reliable machine tell: measured on the sales side 2026-08-01, one model put at least
# one of U+2011, U+2019 and U+202F in 23 of 23 bodies while scoring "54% clean".
# A NAMED LIST, never a blanket non-ASCII ban: an accented name belongs in the docs.
```
