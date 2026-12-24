# What must I know before I change how an article looks?

One page. How to word an article is in [`DOCS-VOICE.md`](../DOCS-VOICE.md), and how to write a diagram is in
[`D2-DIAGRAMS.md`](../D2-DIAGRAMS.md).

## The same in every Tallyfy repo

Work in this order: the design system (a token or a rule), then a shared component, then a sample, then
the screen. Stop at the first level that can meet the need. Fix a fault where it is drawn, then look at
two other screens that use it.

The look in light: warm paper #f3eee2, ink #18241d, soft ink #4b5750. The main button is #297f3e with
white words. The bird in our logo is green #3fb65b, orange #ee7616 and blue #2e5c9b, and none of those
three fills a main button. Only the app has accents, and a member picks one: green #3fb65b, orange
#ec6a36 or blue #367cec. Body text is Inter. No weight is above 600. Space comes from the 4, 8, 12, 16,
24, 32 and 48 px steps, and larger gaps use 64 and 96 px. A repo can use a few other steps, and its own
part below names them.
These values are for checking a picture. In code use the token's name, never its value.

One main action a view. Color never carries a meaning alone. Every control shows its focus with a 2 px
ring, except a text field or a dropdown, which draws its own edge at 2 px and no ring. Text reads 4.5 to 1
against its ground, or 3 to 1 when it is large.

Look at the rendered page before you say a change is done, and read its sizes first. Say PASS, FAIL or
COULD NOT MEASURE. Name the sample entries you checked and changed.

## This repo: the articles of the manual

- This repo holds articles and no styles. It has no token file, no component folder and no sample page of its
  own. All three are in tallyfy/support-docs, the repo that draws the site. Change the look there, never here.
  - The token file is `src/styles/tfx/tokens.css`. The names start with `--tfx-`.
  - The component folder is `src/components/`.
  - The sample page is the Kitchen Sink. Look at it to see how a component is drawn before you use it in an
    article. The page is unlisted, so never link to it. That repo's `docs/DESIGN-BRIEF.md` says where it is.
- An article takes a component by its name, right after the frontmatter:
  `import { CardGrid, LinkTitleCard } from "~/components";`. If no component does what the article needs, that
  is a change in support-docs.
- Write no color and no font into an article. The site gives every heading, table, callout and link its look,
  in light and in dark.
- A diagram gets its colors from the site too. When one shape needs a color of its own, take it from "D2
  Diagram Color Palette" in `D2-DIAGRAMS.md`.
- A picture needs alt text that says what it shows. The site draws the mat round it. The rules for screenshots
  are in `ASSET_MANAGEMENT_GUIDE.md`.

## Check it

- No check here draws a page. Look at the article at https://staging.tallyfy.com/products/ after the merge to
  `staging`, at 1440 px in light and dark and at 390 px in light. Until then, say COULD NOT MEASURE.
- `python3 scripts/markdown-lint.py --dir="$PWD"` reads the frontmatter and the component imports.
- `python3 scripts/a11y-lint.py --dir="$PWD"` reads the heading levels, the alt text, and whether a diagram
  moves.
- `bash scripts/validate-d2.sh` fails when a diagram does not compile or uses a color that is not in the
  palette. It needs D2 installed.
