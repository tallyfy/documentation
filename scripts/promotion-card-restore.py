#!/usr/bin/env python3
"""Rewrite a promotion's Related articles cards that carry staging's words for a page main keeps (#673).

staging's pipeline writes each card from the page it links. A page held as on main (#640) keeps main's
own title and description on a promotion branch, but a card that links it, on a page that isn't held,
still carries staging's words. A full promotion would then publish those words on tallyfy.com, for
example "Tallyfy has no star or Favorites" beside a page that says how to use them.

Run it on a promotion branch, after `promotion-hold-check.py --restore-as-on-main`:

  python3 scripts/promotion-card-restore.py            fix each such card, in one commit
  python3 scripts/promotion-card-restore.py --check    change nothing; exit 1 if any page needs it
  python3 scripts/promotion-card-restore.py --self-test

It reads the cards of each page the branch changes. A card main already has on that page stays. When the
page a card links has another title or description on this branch than on staging, the card becomes main's
own card for that link, or, when main has none, a card made from the linked page's title and description on
this branch. A card whose page isn't on this branch is taken out. Everything else on the page stays. When
that leaves a page with no card, which markdown-lint.py refuses, it stops and names the page.

Exit codes: 0 done or nothing to do, 1 --check found a page (or a self-test case failed), 2 could not run.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import textwrap

import frontmatter

DOCS = "src/content/docs"
HEADING = "## Related articles"
CARD = re.compile(r"<LinkTitleCard .*?</LinkTitleCard>", re.S)
HREF = re.compile(r'href="/products/([^"#?]*)')
SECTION = re.compile(r'<LinkTitleCard (?:header="<b>([^"<]* > ))?')  # "Billing > " before a page's title
CARD_CHARS = 100  # the length generate-related-articles.py cuts a card's text to


class CannotRun(Exception):
    pass


def git(repo, *args, missing_ok=False):
    done = subprocess.run(["git", "-C", repo, *args], capture_output=True)
    if done.returncode:
        if missing_ok:
            return None
        raise CannotRun(f"git {' '.join(args)}: {done.stderr.decode().strip()}")
    return done.stdout.decode("utf-8")


def split_cards(text):
    """The page up to its Related articles heading, and the block from that heading on."""
    at = text.find(HEADING)
    return (text, "") if at < 0 else (text[:at], text[at:])


def title_and_description(repo, ref, slug):
    """What a card says about a page, or None when the page isn't on that ref."""
    for path in (f"{DOCS}/{slug}.mdx", f"{DOCS}/{slug}/index.mdx"):
        text = git(repo, "show", f"{ref}:{path}", missing_ok=True)
        if text is None:
            continue
        fields = frontmatter.loads(text).metadata
        if not fields.get("title"):
            raise CannotRun(f"{path} on {ref} has no title")
        return str(fields["title"]), str(fields.get("description") or fields["title"])
    return None


def card_for(slug, title, description, section):
    """A card in the form generate-related-articles.py writes, whose text can't break the page."""
    words = re.sub(r"[.,;:!?]+\.\.\.$", "...", textwrap.shorten(description, CARD_CHARS, placeholder="..."))
    for old, new in (("{", "["), ("}", "]"), ("<", "&lt;")):
        words = words.replace(old, new)
    header = section + title.replace('"', "")
    return f'<LinkTitleCard header="<b>{header}</b>" href="/products/{slug}/" > {words} </LinkTitleCard>'


def cards_by_slug(cards):
    return {link.group(1).strip("/"): card for card in CARD.findall(cards) if (link := HREF.search(card))}


def pages_to_fix(repo, main, staging):
    """[(path, new text, [slugs])] for each changed page with a card that has to change."""
    changed = git(repo, "diff", "--name-only", "--no-renames", "--diff-filter=AM", main, "HEAD", "--", DOCS)
    result = []
    for path in changed.splitlines():
        main_cards = cards_by_slug(split_cards(git(repo, "show", f"{main}:{path}", missing_ok=True) or "")[1])
        body, cards = split_cards(git(repo, "show", f"HEAD:{path}"))
        fixed, slugs = cards, []
        for slug, card in cards_by_slug(cards).items():
            here = title_and_description(repo, "HEAD", slug)
            if here is None:
                fixed = fixed.replace(card + "\n", "").replace(card, "")
                slugs.append(slug)
                continue
            if card == main_cards.get(slug) or here == title_and_description(repo, staging, slug):
                continue
            if slug in main_cards and here == title_and_description(repo, main, slug):
                wanted = main_cards[slug]
            else:
                wanted = card_for(slug, *here, SECTION.search(card).group(1) or "")
            if card != wanted:
                fixed = fixed.replace(card, wanted)
                slugs.append(slug)
        if not slugs:
            continue
        if not CARD.search(fixed):
            raise CannotRun(f"{path} would have no card left, and markdown-lint.py needs one. "
                            f"None of its cards links a page on this branch: {', '.join(slugs)}. "
                            "Give it a card by hand, commit, and run this again")
        result.append((path, body + fixed, slugs))
    return result


def run(repo, main, staging, check):
    if git(repo, "status", "--porcelain", "--untracked-files=no").strip():
        raise CannotRun("the tree has uncommitted changes")
    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if not check and branch in ("main", "staging"):
        raise CannotRun(f"refusing to commit on {branch}; run it on a promotion branch")
    pages = pages_to_fix(repo, main, staging)
    for path, _, slugs in pages:
        print(f"  {path}: {', '.join(slugs)}")
    if not pages:
        print("Every card matches the page it links on this branch. Nothing to do.")
        return 0
    if check:
        print(f"{len(pages)} page(s) have a card to fix, for the links above. Run this script without --check.")
        return 1
    for path, text, _ in pages:
        with open(os.path.join(repo, path), "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    git(repo, "commit", "-q", "-m",
        f"Fix Related articles cards on {len(pages)} page(s) for this promotion",
        "--", *[path for path, _, _ in pages])
    print(f"Fixed the cards on {len(pages)} page(s), in one commit.")
    return 0


def self_test():
    def card(slug, words, title="x"):
        return f'<LinkTitleCard header="<b>{title}</b>" href="/products/{slug}/" > {words} </LinkTitleCard>\n'

    def page(title, description, body, *cards):
        return (f"---\ntitle: {title}\ndescription: >-\n  {description}\n---\n{body}\n\n"
                f"{HEADING}\n\n{''.join(cards)}")

    def refuses(function):
        try:
            function()
        except CannotRun as problem:
            return str(problem)
        return ""

    with tempfile.TemporaryDirectory() as repo:
        def write(files):
            for name, text in files.items():
                full = os.path.join(repo, DOCS, name)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8", newline="") as handle:
                    handle.write(text)
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "-m", "x")

        git(repo, "init", "-q", "-b", "main")
        for key, value in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
            git(repo, "config", key, value)
        star, no_star = card("pro/stars", "Star a process."), card("pro/stars", "There is no star.", "Track > No stars")
        search, old = card("pro/search", "Find things."), card("pro/old", "Old page.")
        made = card("pro/stars", "Star a process.", "Track > Stars")
        long = "Star a process, " + "and then another one, " * 8
        held = page("Stars", "Star a process.", "How to star.", search)
        on_main = page("A", "a", "Same text.", star)
        write({"pro/stars.mdx": held, "pro/search/index.mdx": page("Search", "Find things.", "How.", star),
               "pro/old.mdx": page("Old", "Old page.", "Old.", search),
               "a.mdx": on_main, "b.mdx": page("B", "b", "Old text.", star, old), "c.mdx": page("C", "c", "Text.", old)})
        git(repo, "switch", "-q", "-c", "staging")
        os.remove(os.path.join(repo, DOCS, "pro/old.mdx"))
        c_new = page("C", "c", "Text.", search)
        write({"pro/stars.mdx": page("No stars", "There is no star.", "No star.", search),
               "a.mdx": page("A", "a", "Same text.", no_star),
               "b.mdx": page("B", "b", "New text.", search, no_star), "c.mdx": c_new,
               "d.mdx": page("D", "d", "New page.", no_star)})
        git(repo, "switch", "-q", "-c", "promote")
        write({"pro/stars.mdx": held})

        def text(name):
            return git(repo, "show", f"HEAD:{DOCS}/{name}")

        before = git(repo, "rev-parse", "HEAD")
        results = [("--check finds the pages and commits nothing",
                    run(repo, "main", "staging", True) == 1 and git(repo, "rev-parse", "HEAD") == before),
                   ("the fix runs", run(repo, "main", "staging", False) == 0),
                   ("a page that changed only in such a card is main's copy again", text("a.mdx") == on_main),
                   ("a changed page gets main's card and keeps its other cards, without main's card for a deleted page",
                    text("b.mdx") == page("B", "b", "New text.", search, star)),
                   ("a card that links an unchanged page still ships", text("c.mdx") == c_new),
                   ("a new page gets a card made from the page main keeps",
                    text("d.mdx") == page("D", "d", "New page.", made)),
                   ("--check passes afterwards", run(repo, "main", "staging", True) == 0),
                   ("a long description is cut at a word, and braces and tags can't break the page",
                    card_for("x", 'A "b"', long, "") == card("x", "Star a process, and then another one, and then "
                                                             "another one, and then another one, and then...", "A b").rstrip()
                    and "> [a] &lt;b> <" in card_for("x", "t", "{a} <b>", ""))]
        write({"c.mdx": page("C", "c", "Text.", search, card("pro/gone", "g"))})
        run(repo, "main", "staging", False)
        results.append(("a card that links a page not on the branch is taken out", text("c.mdx") == c_new))
        write({"c.mdx": page("C", "c", "Text.", card("pro/gone", "g"))})
        results.append(("it stops, naming the page, when no card would be left",
                        "c.mdx would have no card left" in refuses(lambda: run(repo, "main", "staging", False))))
        git(repo, "switch", "-q", "staging")
        results.append(("it refuses to commit on staging",
                        "refusing to commit" in refuses(lambda: run(repo, "main", "main", False))))
    for name, passed in results:
        print(f"{'PASS' if passed else 'FAIL'}: {name}")
    failed = [name for name, passed in results if not passed]
    print(f"SELF-TEST {'FAILED' if failed else 'PASSED'}: {len(results) - len(failed)} of {len(results)} case(s).")
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="change nothing; exit 1 if a page needs it")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--main-ref", default="origin/main")
    parser.add_argument("--staging-ref", default="origin/staging")
    parser.add_argument("--repo", default=".")
    args = parser.parse_args()
    try:
        return self_test() if args.self_test else run(args.repo, args.main_ref, args.staging_ref, args.check)
    except CannotRun as problem:
        print(f"Could not run: {problem}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
