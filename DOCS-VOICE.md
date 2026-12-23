# Documentation voice

The one rule: **say the thing.** Do not tell the reader that what follows is significant, hard,
secret or surprising. Write the fact and let them decide.

This page is the one home of the writing rules here, and it is enough for anybody who writes an
article. Tallyfy's own team also has an internal writing guide with a skill named `voice`. If the two
ever disagree about documentation, open an issue so that both can be mended.

`scripts/ai-tell-check.py` enforces a part of this page, from the rules in `.github/ai-tells.txt`, as
the `ai-tell-gate` job that blocks `sync` in the pipeline. `scripts/prose-double-hyphen-check.py` looks
for a double hyphen in every pull request. The rest is up to the writer.

How a page is built is in `REFERENCE/claude-md/writing-style.md` and
`REFERENCE/claude-md/platform-and-technical.md`. How simple it has to be is in `CLAUDE.md`, "Write for
business readers, not engineers". What these rules said before, and how each was measured, is in
`REFERENCE/claude-md/history.md`.

## How to explain a step

1. Start with the goal: "To open an archived process, ...".
2. Then the place and the button, each by its label in bold and without quotes, spelled as the
   screen spells it.
3. Then what the reader sees or can do when it is done: "The task now shows both names."

Put one act in each step, in the order they are done. In a numbered list the goal stands above the
first step. A screenshot or a link shows the rest, so don't describe a picture that stands beside the
text. If there are two ways to the same end, name both, in one sentence each.

## How to explain an idea

- When people get a setting wrong because the idea behind it is new, explain the idea before the
  clicks. Say what a template is, and only then where its deadline is set.
- Define a term in one flat sentence the first time: "A process is a template that you have launched."
  After that, use the word with no gloss.
- Say what a thing can't do as flatly as what it can, at the place where the reader would try it.
- Give a rule its reason in the same sentence when a reader would question it. The others need none.
- Use one case with small numbers for a rule that is difficult to picture. One case is enough for an
  article.
- Make a comparison in one plain sentence: "A template is a recipe."

## How an article opens, runs and ends

- It opens on what the thing is or what the reader can do with it. It doesn't say what the article
  will cover or why the subject matters.
- A paragraph holds one thought. That is often one or two sentences, and five at most.
- It ends on the last step, the last limit or the link to the next page. It has no summary, no lesson
  and no neat closing line, and neither has a section.
- It says what works today. A planned feature, a greeting, a joke and "I" stay out, and so does a claim
  from experience, such as "in our experience". The page is about the product.

## Sentences and words

- Make one point in a sentence. A sentence of more than two dozen words usually holds two, so make it
  two. Length has no target, and no sentence is short for effect.
- Use everyday words: "use" for `utilize` or `leverage`, "lets you" for `facilitates` or `empowers`,
  "makes it simpler" for `streamlines`. If you need a technical term, explain it in the same sentence.
- Leave out praise such as `seamless`, `robust` or `world-class`, and say what the feature does.
- Say who does what: "Tallyfy sends an email", in the present tense. Keep the verb close to its
  subject. "This" and "that" need something just before them to point at.
- Say flatly what you know, and claim no more than the product does. "Nobody", "never" and "always"
  need a limit such as "in most teams". An instruction may keep them: "Never share your password."
- Give a limit, a price, a version and a setting exactly.
- Write a contraction where you would say one. There is no quota. Keep the long form where the word
  carries weight, as in "Do not delete".
- Write "X, not Y" only when readers mix the two up. Once is enough in a short article, and once for
  every 600 words in a long one. "Instead of" is plainer than "rather than", and "as well as" is
  plainer than "not only this but also that".
- A row of three is for three real things, once for every 400 words or so.
- An ending such as ", leading to a second email" is fine, because it names something that happens. An
  ending that claims a benefit goes.
- When the reader could miss a fact, write "Note that" and then the fact, or use a note box.

`scripts/simplicity-check.py` also refuses every word in its `BLACKLIST`, wherever it stands in the
part for business readers. Read the list there.

## Headings, lists and bold labels

- A heading is in sentence case. It names the topic or asks the question the reader came with, and
  then the text under it answers. It gives no verdict. There is no quota for question headings.
- Write running text. A list is for things to pick from, tick off or do in order. A table is for
  comparing.
- A list item or a paragraph may open on a label in bold when the reader scans for the label.

## Marks

- These are out: the em dash, the en dash, `--`, the semicolon, curly quotes, the ellipsis character
  and emoji. Write two sentences, or use a comma or brackets.
- A hyphen with a space on each side is fine after an opening phrase or before a reason. Most
  sentences have none.
- No comma before the last "and" in a row of words: "simple, fair and predictable".
- Pick one word instead of two with a slash between them.
- No exclamation mark. American spelling.
- Leave code, error messages and quotations as they are.

## It blocks. It does not rewrite.

`scripts/generate-related-articles.py` silently maps `comprehensive` to `complete`. That is right
for the card text it generates and wrong for an article body, because the author never finds out
and the next article repeats it. A blocked build teaches. A silent rewrite does not.

## What is skipped, and why you will see it printed on every run

The `## Related articles` block and every `<CardGrid>` are excluded. They regenerate from the
Tallyfy Answers API on each pipeline run, so a finding inside one is a finding a human cannot fix
and CI would overwrite. Also excluded: code fences, inline code, JSX tags, imports, comments,
image alt, table rows, link URLs, and all frontmatter **except** `description:`, which ships to
search results and to Answers and is therefore prose a reader sees.

## The twelve classes

| Class | The move |
|---|---|
| manufactured-revelation | promises a revelation, defers the fact |
| difficulty-framing | says a thing is hard instead of saying what it is |
| manufactured-exclusivity | flatters the reader for knowing what you are about to tell them |
| self-answered-question | asks a question purely to answer it in the next breath |
| false-contrast | denies a straw alternative to make the real subject look larger |
| false-intimacy | performs a conversation that is not happening |
| conclusion-signposting | announces a summary, or calls a point the key one |
| inflation-verb | a marketing verb where a plain one would do |
| vague-attribution | borrows authority from a source that is never named |
| participial-tail | a finished sentence with a decorative clause bolted on |
| glyph-tell | em dash, en dash, smart quote, ellipsis character, invisible space |
| register-labelling | announces that what follows is plain instead of writing it plainly |

## FORBIDDEN. Everything in this section is banned, and appears here only as the ban.

Do not copy these. They are the only place in this file where they are allowed to appear, and
running the checker over this file must report findings in this section and nowhere else.

- Here's the catch, the thing, the trick, the kicker. Also the part worth knowing.
- What nobody knew. What most people miss. What vendors don't tell you.
- The hard part. The tricky part. This is where it gets interesting.
- The result? Now what? Why? followed immediately by your own answer.
- In conclusion, or to summarize, or all in all.
- The key insight, or the key takeaway, in place of the insight.
- Studies show, research suggests, experts agree, with nobody named.
- Let's dive in. Let's unpack this. Sound familiar?
- Think of it as, or you might be wondering, or you've got this.
- It's important to note, or worth noting, or worth knowing, or notably.
- Revolutionize, unleash, usher in, demystify. In today's fast-paced world.
- A sentence finished, then a clause bolted on the end, ensuring the reader gets one more claim.
- In plain English, in plain terms, in plain language, in simple terms, put plainly, simply put.
- Strip away the jargon, forget the technical jargon, skip the jargon.
- A heading that ends by promising the section is plain.

For a few of these the check only warns, such as `most people miss`, `studies show` and `experts agree`.
It can't find every line above either. Take them all out.

## Write this instead

Each of these is the same information with the promise removed.

- Instead of promising a catch: state the exception. "Deadlines set from another step's
  completion shift when that step shifts."
- Instead of framing difficulty: state the constraint. "Recording a step needs Editor access."
- Instead of a question you answer yourself: join the two halves. "External BI tools give you a
  complete picture, because they mix Tallyfy data with your other systems."
- Instead of a summary: stop at the last point.
- Instead of vague authority: name the source, or drop the claim. CLAUDE.md already bans
  invented statistics, and an unnamed study is the same failure with the number hidden.
- Instead of a participial tail: make it its own sentence, or cut it. Most of them are an empty
  benefit claim.
- Instead of labelling the register: delete the label. The sentence underneath is already plain,
  which is why the label reads as filler. "Twelve kinds of problem:" says everything the longer
  version said.
- Instead of building every paragraph as topic sentence, explanation, example and a closing
  sentence that restates the topic: open on the fact the reader needs and stop once it is given.
  Repeated down a page, that four-beat shape reads as machine-written even when every sentence
  passes. The checker cannot see it, so the writer has to (added 2026-10-22, owner decision, #391).

Good sentences that people mistake for tells, and which the checker deliberately leaves alone:
"Here's how to create a template." "Here's where to click." A question in a heading. A checklist
of questions put to the reader. A run of questions in one paragraph. `9 - 5` as a range.

## Running it

```bash
python3 scripts/ai-tell-check.py --self-test                    # proves it can go red AND green
python3 scripts/ai-tell-check.py --files path/to/article.mdx    # one article, while writing
python3 scripts/ai-tell-check.py --files path/to/article.mdx --strict   # WARN blocks too
python3 scripts/ai-tell-check.py --dir src/content/docs         # the whole corpus, as CI runs it
```

Exit 0 clean, 1 findings, **2 the checker itself could not run**. "I found no problems" and "I
could not look" never share an exit code.

## The baseline, and why it can only shrink

`.github/ai-tells-baseline.txt` held the 50 findings that already existed in 19 of 505 files when
the gate was switched on, so a regression guard could start guarding without first rewriting other
people's articles. All of them are fixed, and the file has had no entry since 2026-10-22. If it ever
gets one again, fix the sentence and then delete the line: an entry that no longer matches anything
is a hard failure, so the file cannot become a permanent allowlist.

## Changing a rule

Don't add a rule to `.github/ai-tells.txt` yourself. A command writes that file from the team's
internal writing guide, and it takes out a line that the guide doesn't know. Open an issue that names
the phrase, an article that has it and what to write in its place.

The team changes the guide and runs the command. The command only updates the lines that the file
already has. So for a new rule, first put a line with six fields in the file, with the name of the
guide's entry as its id. What the other five fields say doesn't matter, because the command writes them.

Change the checker in the same commit: a fixture in `FIXTURES` and the id in `REQUIRED_RULE_IDS`. A rule
with no fixture is a hard failure, because nothing would prove it can fire. An id that is missing from
`REQUIRED_RULE_IDS` only prints a note, so read the output.

Measure a new rule against every article before you commit. A rule that fires on a large share of the
corpus gets the whole gate switched off, so tuning it down is part of writing it. Put the measurement in
`REFERENCE/claude-md/history.md`, since the rule file holds no comments of its own.
