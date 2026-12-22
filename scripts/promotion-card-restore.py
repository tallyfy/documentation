#!/usr/bin/env python3
"""Keep main's Related articles cards where staging's cards quote a held page (#673).

staging's pipeline writes each card from the title and description of the page it links. A page held
as on main (#640) keeps main's own title and description on a promotion branch, but a card that links
it, on a page that isn't held, still carries staging's words. A full promotion would then publish
those words on tallyfy.com, for example "Tallyfy has no star or Favorites" beside a page that says how
to use them.

Run it on a promotion branch, after `promotion-hold-check.py --restore-as-on-main`:

  python3 scripts/promotion-card-restore.py            put main's card block back on each such page,
                                                       in one commit
  python3 scripts/promotion-card-restore.py --check    change nothing; exit 1 if any page needs it
  python3 scripts/promotion-card-restore.py --self-test

For each page the branch changes, it reads every card the branch has and main doesn't. If the page a
card links has a different title or description on this branch than on staging, or isn't on this branch,
the page's whole "Related articles" block goes back to main's. A page that is new to main has no block to
go back to, so only those cards are taken out of it. The rest of the page is left alone.

Exit codes: 0 done or nothing to do, 1 --check found a page (or a self-test case failed), 2 could not run.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

DOCS = "src/content/docs"
HEADING = "## Related articles"
CARD = re.compile(r"<LinkTitleCard .*?</LinkTitleCard>", re.S)
HREF = re.compile(r'href="/products/([^"#?]*)')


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
    """What a card is made from, or None when the page isn't on that ref."""
    for path in (f"{DOCS}/{slug}.mdx", f"{DOCS}/{slug}/index.mdx"):
        text = git(repo, "show", f"{ref}:{path}", missing_ok=True)
        if text is None:
            continue
        parts = text.replace("\r\n", "\n").split("---\n", 2)
        if len(parts) < 3:
            raise CannotRun(f"{path} on {ref} has no frontmatter")
        found = []
        for key in ("title", "description"):
            match = re.search(rf"(?ms)^{key}:(.*?)(?=^\S|\Z)", parts[1])
            found.append(" ".join(match.group(1).split()) if match else "")
        return tuple(found)
    return None


def pages_to_restore(repo, main, staging):
    """[(path, new text, [slugs])] for each page whose new cards quote a page that differs."""
    changed = git(repo, "diff", "--name-only", "--no-renames", "--diff-filter=AM", main, "HEAD", "--", DOCS)
    result = []
    for path in changed.splitlines():
        on_main = git(repo, "show", f"{main}:{path}", missing_ok=True)
        main_cards = split_cards(on_main)[1] if on_main is not None else ""
        body, cards = split_cards(git(repo, "show", f"HEAD:{path}"))
        known = set(CARD.findall(main_cards))
        differ, dropped = [], cards
        for card in CARD.findall(cards):
            link = HREF.search(card)
            if card in known or not link:
                continue
            slug = link.group(1).strip("/")
            here = title_and_description(repo, "HEAD", slug)
            if here is None or here != title_and_description(repo, staging, slug):
                differ.append(slug)
                dropped = dropped.replace(card + "\n", "").replace(card, "")
        if differ and on_main is not None:
            result.append((path, body + main_cards, differ))
        elif differ:
            result.append((path, body + dropped if CARD.search(dropped) else body.rstrip() + "\n", differ))
    return result


def run(repo, main, staging, check):
    if git(repo, "status", "--porcelain", "--untracked-files=no").strip():
        raise CannotRun("the tree has uncommitted changes")
    branch = git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    if not check and branch in ("main", "staging"):
        raise CannotRun(f"refusing to commit on {branch}; run it on a promotion branch")
    pages = pages_to_restore(repo, main, staging)
    for path, _, slugs in pages:
        print(f"  {path}: a new card quotes {', '.join(slugs)}")
    if not pages:
        print("No new card quotes a page that differs from staging's copy. Nothing to do.")
        return 0
    if check:
        print(f"{len(pages)} page(s) carry such a card. Run this script without --check.")
        return 1
    for path, text, _ in pages:
        with open(os.path.join(repo, path), "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
    git(repo, "commit", "-q", "-m",
        f"Keep main's Related articles cards on {len(pages)} page(s) for this promotion",
        "--", *[path for path, _, _ in pages])
    print(f"Put main's cards back, or took such a card out of a new page, on {len(pages)} page(s), in one commit.")
    return 0


def self_test():
    def page(title, description, body, *cards):
        block = "".join(f'<LinkTitleCard header="x" href="/products/{slug}/" > {words} </LinkTitleCard>\n'
                        for slug, words in cards)
        return f"---\ntitle: {title}\ndescription: >-\n  {description}\n---\n{body}\n\n{HEADING}\n\n{block}"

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
        old_star = page("Stars", "Star a process.", "How to star.")
        same = page("Search", "Find things.", "How to search.")
        quotes_held = page("A", "a", "Same text.", ("pro/stars", "Star a process."))
        both = page("B", "b", "Old text.", ("pro/stars", "Star a process."))
        fine = page("C", "c", "Same text.")
        write({"pro/stars.mdx": old_star, "pro/search/index.mdx": same, "a.mdx": quotes_held,
               "b.mdx": both, "c.mdx": fine})
        git(repo, "switch", "-q", "-c", "staging")
        fine_new = page("C", "c", "Same text.", ("pro/search", "Find things."))
        write({"pro/stars.mdx": page("Stars", "There is no star.", "No star."),
               "a.mdx": page("A", "a", "Same text.", ("pro/stars", "There is no star.")),
               "b.mdx": page("B", "b", "New text.", ("pro/stars", "There is no star.")),
               "c.mdx": fine_new, "pro/gone.mdx": page("Gone", "g", "Held off main."),
               "d.mdx": page("D", "d", "New page.", ("pro/stars", "There is no star."),
                             ("pro/search", "Find things.")),
               "e.mdx": page("E", "e", "New page.", ("pro/stars", "There is no star."))})
        git(repo, "switch", "-q", "-c", "promote")
        os.remove(os.path.join(repo, DOCS, "pro/gone.mdx"))
        write({"pro/stars.mdx": old_star})

        def text(name):
            return git(repo, "show", f"HEAD:{DOCS}/{name}")

        before = git(repo, "rev-parse", "HEAD")
        results = [("--check finds the pages and commits nothing",
                    run(repo, "main", "staging", True) == 1 and git(repo, "rev-parse", "HEAD") == before),
                   ("the restore runs", run(repo, "main", "staging", False) == 0),
                   ("a page that changed only in such a card is main's copy again", text("a.mdx") == quotes_held),
                   ("a page with new text keeps the text and gets main's cards",
                    text("b.mdx") == both.replace("Old text.", "New text.")),
                   ("a card that links an unchanged page still ships", text("c.mdx") == fine_new),
                   ("a new page loses only the card that quotes a differing page",
                    text("d.mdx") == page("D", "d", "New page.", ("pro/search", "Find things."))),
                   ("a new page whose every card quotes one loses the whole block",
                    HEADING not in text("e.mdx") and "New page." in text("e.mdx")),
                   ("--check passes afterwards", run(repo, "main", "staging", True) == 0)]
        write({"c.mdx": page("C", "c", "Same text.", ("pro/gone", "g"))})
        results.append(("a card that links a page not on the branch is found",
                        [item[0] for item in pages_to_restore(repo, "main", "staging")] == [f"{DOCS}/c.mdx"]))
        git(repo, "switch", "-q", "staging")
        try:
            run(repo, "main", "main", False)
            refused = False
        except CannotRun:
            refused = True
        results.append(("it refuses to commit on staging", refused))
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
