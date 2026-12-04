#!/usr/bin/env python3
"""Fail a staging -> main promotion that carries a held path.

Background: tallyfy/documentation#88 asked for exactly this and said so itself - "only a
path-based CI check on promotions to main would actually hold". #118 is the issue that built
it. Nine SSO pages published for seven weeks against a screen that did not exist, because the
only thing holding them back was a sentence in an issue.

Three modes, all used by the `promotion-hold-gate` job in documentation-pipeline.yml:

  --self-test     Build throwaway git repositories and prove the checker goes RED on a held
                  path and GREEN once that path is gone. Runs on every invocation in CI, so
                  the gate's ability to fail is asserted on every promotion rather than
                  assumed. A check only ever seen passing is indistinguishable from one that
                  cannot fail.
  --check-wiring  Prove the gate is still wired into the jobs that publish. A red gate that
                  does not block `sync` is decoration.
  (default)       The check itself, against a promoted commit.

Exit codes: 0 pass, 1 a hold was violated (or a self-test/wiring assertion failed), 2 the
checker could not run - a broken checker is never a pass.
"""

import argparse
import fnmatch
import os
import re
import shlex
import subprocess
import sys
import tempfile

HOLD_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MIN_REASON_CHARS = 10
# `[release-hold: <id>]` naming ONE hold. Deliberately not a bare keyword: a marker that
# releases everything would get typed by muscle memory, and a keyword that matches anywhere
# in free text fires from inside a sentence that meant the opposite.
RELEASE_RE = re.compile(r"\[release-hold:\s*([a-z0-9][a-z0-9-]*)\s*\]")


class CheckerError(Exception):
    """The checker could not answer. Never treated as a pass.

    `kind` names the cause, set where the error is raised, so a self-test arm can tell one
    cause from another instead of passing on whichever error happened to come first (#272).
    """

    def __init__(self, message, *, kind="unspecified"):
        super().__init__(message)
        self.kind = kind


def log(msg):
    print(msg, flush=True)


def annotate(level, msg):
    """GitHub Actions annotation, so a failure is visible in the run summary, not just logs."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level}::{msg}", flush=True)


def git(repo, *args):
    proc = subprocess.run(
        ["git", "-C", repo, *args], capture_output=True, text=True
    )
    if proc.returncode != 0:
        raise CheckerError(
            f"git {' '.join(args)} failed (rc={proc.returncode}): {proc.stderr.strip()}",
            kind="git-failed",
        )
    return proc.stdout


# --------------------------------------------------------------------------------------
# hold list


class Hold:
    def __init__(self, hold_id, glob, reason, line_no):
        self.id = hold_id
        self.glob = glob
        self.reason = reason
        self.line_no = line_no


def parse_holds(path):
    """Parse the hold list. Any malformed line is fatal.

    A hold that silently fails to parse is the exact failure this whole control exists to
    prevent, so there is no lenient path here and no skipping.
    """
    if not os.path.isfile(path):
        raise CheckerError(
            f"hold list not found at {path}. The list is required even when it holds "
            f"nothing - a missing list must be loud, not silently permissive.",
            kind="hold-list-missing",
        )
    try:
        with open(path, encoding="utf-8") as fh:
            raw = fh.read()
    except OSError as exc:
        raise CheckerError(f"cannot read hold list at {path}: {exc}", kind="hold-list-unreadable")

    holds = []
    seen = {}
    for line_no, line in enumerate(raw.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        parts = stripped.split(None, 2)
        if len(parts) < 3:
            raise CheckerError(
                f"{path}:{line_no}: expected three fields '<id> <glob> <reason>', got "
                f"{len(parts)}: {stripped!r}",
                kind="hold-line-malformed",
            )
        hold_id, glob, reason = parts[0], parts[1], parts[2].strip()
        if not HOLD_ID_RE.match(hold_id):
            raise CheckerError(
                f"{path}:{line_no}: id {hold_id!r} must be lowercase letters, digits and "
                f"hyphens",
                kind="hold-id-invalid",
            )
        if hold_id in seen:
            raise CheckerError(
                f"{path}:{line_no}: duplicate id {hold_id!r}, already defined on line "
                f"{seen[hold_id]}. An override names one id, so ids must be unique.",
                kind="hold-id-duplicate",
            )
        if len(reason) < MIN_REASON_CHARS:
            raise CheckerError(
                f"{path}:{line_no}: hold {hold_id!r} needs a real reason beside it "
                f"(at least {MIN_REASON_CHARS} characters), got {reason!r}",
                kind="hold-reason-short",
            )
        seen[hold_id] = line_no
        holds.append(Hold(hold_id, glob, reason, line_no))
    return holds


def matching_paths(holds, tracked_paths):
    """Map each hold to the tracked files it matches. fnmatch `*` spans `/` by design."""
    hits = {}
    for hold in holds:
        matched = [p for p in tracked_paths if fnmatch.fnmatchcase(p, hold.glob)]
        if matched:
            hits[hold.id] = (hold, sorted(matched))
    return hits


def released_ids(commit_message):
    return set(RELEASE_RE.findall(commit_message or ""))


# --------------------------------------------------------------------------------------
# the check


def check(repo, commit, holds_path, branch, require_on_branch=True):
    """Return 0 to pass, 1 to fail. Raises CheckerError when it cannot answer."""
    holds = parse_holds(holds_path)
    log(f"Hold list {holds_path}: {len(holds)} active hold(s).")
    for hold in holds:
        log(f"  - {hold.id}: {hold.glob}  ({hold.reason})")

    if branch != "main":
        log(
            f"Branch is {branch!r}, not 'main'. Holds are enforced on promotions to "
            f"production only, so nothing to enforce here."
        )
        return 0

    # Assert the commit really is on main before trusting the tree. A probe that takes a
    # name and hands back an object must confirm the object is the one it was asked for -
    # otherwise the gate could pass on a tree that was never promoted.
    if require_on_branch:
        proc = subprocess.run(
            ["git", "-C", repo, "merge-base", "--is-ancestor", commit, "origin/main"],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise CheckerError(
                f"{commit} is not an ancestor of origin/main (rc={proc.returncode}). "
                f"Refusing to pass on a tree that cannot be shown to be the promoted one. "
                f"{proc.stderr.strip()}",
                kind="not-on-main",
            )
        log(f"Verified {commit[:9]} is on origin/main.")

    tracked = [p for p in git(repo, "ls-tree", "-r", "--name-only", commit).splitlines() if p]
    if not tracked:
        raise CheckerError(
            f"{commit} lists zero tracked files. A hold check over an empty file set passes "
            f"every assertion made about it and proves nothing.",
            kind="empty-tree",
        )
    log(f"Promoted tree {commit[:9]}: {len(tracked)} tracked path(s).")

    if not holds:
        log("No active holds. Nothing can be violated.")
        return 0

    hits = matching_paths(holds, tracked)
    if not hits:
        log("PASS: the promoted tree contains no held path.")
        return 0

    message = git(repo, "log", "-1", "--format=%B", commit)
    released = released_ids(message)

    violations = []
    for hold_id, (hold, files) in sorted(hits.items()):
        if hold_id in released:
            log("")
            log(f"RELEASED: hold {hold_id!r} released by this promotion's commit message.")
            log(f"  reason on file : {hold.reason}")
            log(f"  files it covers: {len(files)}")
            for path in files[:20]:
                log(f"    {path}")
            if len(files) > 20:
                log(f"    ... and {len(files) - 20} more (not truncated silently: {len(files)} total)")
            annotate(
                "warning",
                f"Promotion hold {hold_id} was deliberately released by the commit message. "
                f"{len(files)} held file(s) are being published.",
            )
        else:
            violations.append((hold, files))

    unknown = released - {h.id for h in holds}
    for ghost in sorted(unknown):
        annotate(
            "warning",
            f"Commit message releases hold {ghost!r}, which is not in the hold list. "
            f"Nothing was released by it.",
        )

    if not violations:
        log("")
        log("PASS: every matched hold was deliberately released by this promotion.")
        return 0

    log("")
    log("FAIL: this promotion carries paths that are on hold.")
    for hold, files in violations:
        log("")
        log(f"  hold   : {hold.id}   ({holds_path}:{hold.line_no})")
        log(f"  pattern: {hold.glob}")
        log(f"  reason : {hold.reason}")
        log(f"  matched: {len(files)} file(s)")
        for path in files[:20]:
            log(f"    {path}")
        if len(files) > 20:
            log(f"    ... and {len(files) - 20} more (not truncated silently: {len(files)} total)")
        annotate(
            "error",
            f"Promotion blocked by hold '{hold.id}': {len(files)} held file(s) present. "
            f"{hold.reason}",
        )
    log("")
    log("To proceed, either delete the hold from the list (a reviewable diff), or release it")
    log("for this promotion only:")
    log("  git merge --no-ff staging -m \"Promote staging to main [release-hold: <id>] <why>\"")
    return 1


# --------------------------------------------------------------------------------------
# self-test: the red/green control, run on every invocation


def _build_fixture(tmp, files, hold_lines, commit_message="fixture commit"):
    repo = os.path.join(tmp, "repo")
    os.makedirs(repo, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True)
    subprocess.run(["git", "-C", repo, "config", "user.email", "t@example.com"], check=True)
    subprocess.run(["git", "-C", repo, "config", "user.name", "Fixture"], check=True)
    for rel in files:
        path = os.path.join(repo, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write("fixture\n")
    subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", repo, "commit", "-q", "-m", commit_message], check=True
    )
    holds_path = os.path.join(tmp, "holds.txt")
    with open(holds_path, "w", encoding="utf-8") as fh:
        fh.write("# fixture hold list\n" + "\n".join(hold_lines) + "\n")
    sha = subprocess.run(
        ["git", "-C", repo, "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return repo, sha, holds_path


HELD_PAGE = "src/content/docs/pro/settings/how-to-configure-sso.mdx"
OTHER_PAGE = "src/content/docs/pro/tracking-and-tasks/tasks/index.mdx"
FIXTURE_HOLD = "sso-screens  src/content/docs/pro/*sso*  Screen not in production yet."


def self_test():
    """Prove the checker fails on a held path and passes without it. Both directions.

    Neither half means anything alone. A red-only control cannot distinguish a working gate
    from one that fails on everything; a green-only control cannot distinguish a working gate
    from one that cannot fail.
    """
    cases = []

    def case(name, expected, fn):
        try:
            actual = fn()
        except CheckerError as exc:
            actual = f"CheckerError:{exc.kind}: {exc}"
        ok = actual == expected
        cases.append((name, expected, actual, ok))
        log(f"  [{'ok' if ok else 'FAILED'}] {name}: expected {expected!r}, got {actual!r}")

    with tempfile.TemporaryDirectory() as tmp_red:
        repo, sha, holds = _build_fixture(
            tmp_red, [HELD_PAGE, OTHER_PAGE], [FIXTURE_HOLD]
        )
        case(
            "RED - promotion carrying a held path is blocked",
            1,
            lambda: check(repo, sha, holds, "main", require_on_branch=False),
        )

    with tempfile.TemporaryDirectory() as tmp_green:
        repo, sha, holds = _build_fixture(tmp_green, [OTHER_PAGE], [FIXTURE_HOLD])
        case(
            "GREEN - same promotion with the held path removed passes",
            0,
            lambda: check(repo, sha, holds, "main", require_on_branch=False),
        )

    with tempfile.TemporaryDirectory() as tmp_rel:
        repo, sha, holds = _build_fixture(
            tmp_rel,
            [HELD_PAGE, OTHER_PAGE],
            [FIXTURE_HOLD],
            commit_message="Promote staging to main [release-hold: sso-screens] shipping now",
        )
        case(
            "RELEASE - a commit message naming the hold releases it",
            0,
            lambda: check(repo, sha, holds, "main", require_on_branch=False),
        )

    with tempfile.TemporaryDirectory() as tmp_wrong:
        repo, sha, holds = _build_fixture(
            tmp_wrong,
            [HELD_PAGE, OTHER_PAGE],
            [FIXTURE_HOLD],
            commit_message="Promote staging to main [release-hold: some-other-hold]",
        )
        case(
            "RELEASE is specific - naming a different hold releases nothing",
            1,
            lambda: check(repo, sha, holds, "main", require_on_branch=False),
        )

    with tempfile.TemporaryDirectory() as tmp_staging:
        repo, sha, holds = _build_fixture(
            tmp_staging, [HELD_PAGE, OTHER_PAGE], [FIXTURE_HOLD]
        )
        case(
            "SCOPE - the same held tree on staging is not blocked",
            0,
            lambda: check(repo, sha, holds, "staging", require_on_branch=False),
        )

    with tempfile.TemporaryDirectory() as tmp_bad:
        repo, sha, _ = _build_fixture(tmp_bad, [OTHER_PAGE], [])
        # Without this the commit is on no origin/main, so check() raises an ANCESTRY error
        # whatever parse_holds does, and both arms below pass on a parser that refuses nothing.
        # With it, the only CheckerError available is the one they are about.
        subprocess.run(
            ["git", "-C", repo, "update-ref", "refs/remotes/origin/main", "HEAD"], check=True
        )
        bad = os.path.join(tmp_bad, "malformed.txt")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("sso-screens src/content/docs/pro/*sso*\n")  # no reason
        case(
            "FAIL CLOSED - a malformed hold line is fatal, never skipped",
            "CheckerError:hold-line-malformed",
            lambda: _error_kind(check, repo, sha, bad, "main"),
        )
        case(
            "FAIL CLOSED - a missing hold list is fatal",
            "CheckerError:hold-list-missing",
            lambda: _error_kind(
                check, repo, sha, os.path.join(tmp_bad, "nope.txt"), "main"
            ),
        )

    # The cause the two arms above used to pass on (#272). Each error now names its kind, so an
    # arm that expects a parse error and gets this one fails.
    with tempfile.TemporaryDirectory() as tmp_off_main:
        repo, sha, holds = _build_fixture(tmp_off_main, [OTHER_PAGE], [FIXTURE_HOLD])
        # origin/main exists and holds another history, so merge-base answers "not an
        # ancestor" (rc 1), which is the answer a real off-main commit gets, and not "no such
        # ref" (rc 128).
        other_root = subprocess.run(
            ["git", "-C", repo, "commit-tree", "-m", "another history", sha + "^{tree}"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        subprocess.run(
            ["git", "-C", repo, "update-ref", "refs/remotes/origin/main", other_root], check=True
        )

        def _off_main_rc():
            try:
                check(repo, sha, holds, "main")
            except CheckerError as exc:
                found = re.search(r"\(rc=(\d+)\)", str(exc))
                return found.group(1) if found else str(exc)
            return "passed"

        case(
            "FAIL CLOSED - a commit that is not on origin/main is refused, and says so",
            "CheckerError:not-on-main",
            lambda: _error_kind(check, repo, sha, holds, "main"),
        )
        case(
            "FAIL CLOSED - that refusal is git's 'not an ancestor' (rc 1), not a missing ref",
            "1",
            _off_main_rc,
        )

    # WHICH copy of the list the gate reads decides the verdict, and the two copies differ by
    # design: a hold is written on the authoring branch, and a promote branched off the target
    # never carries it. Same tree, same commit, two lists, two answers. Measured on the real
    # thing 2026-09-20: run 35532856946 promoted 0a6b25249 to main and logged "0 active
    # hold(s) ... No active holds. Nothing can be violated." while vault-screen was live on
    # staging. See tallyfy/documentation#270.
    def _verdicts_for_both_lists():
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha, authoring = _build_fixture(
                tmp, [HELD_PAGE, OTHER_PAGE], [FIXTURE_HOLD]
            )
            promoted = os.path.join(tmp, "promoted-tree-holds.txt")
            with open(promoted, "w", encoding="utf-8") as fh:
                fh.write("# the target branch's own copy, which the hold was never written to\n")
            return (
                check(repo, sha, authoring, "main", require_on_branch=False),
                check(repo, sha, promoted, "main", require_on_branch=False),
            )

    case(
        "SOURCE - one promotion, two hold lists, two verdicts",
        (1, 0),
        _verdicts_for_both_lists,
    )

    # The gate must not refuse everything once it reads the authoring branch's list. A subset
    # promote carries a handful of files off the target branch, and the held glob matches none
    # of them, so it has to pass with the full list in force. A gate that blocks every
    # promotion is as useless as one that blocks none, and it fails in the direction where
    # nothing ships at all.
    with tempfile.TemporaryDirectory() as tmp_subset:
        repo, sha, holds = _build_fixture(
            tmp_subset,
            [OTHER_PAGE, "src/content/docs/pro/launching/index.mdx"],
            [
                FIXTURE_HOLD,
                "vault-screen  src/content/docs/pro/integrations/vault/*  Not in production.",
            ],
        )
        case(
            "SUBSET - a clean subset promote still passes with every hold in force",
            0,
            lambda: check(repo, sha, holds, "main", require_on_branch=False),
        )

    # The wiring assertion that keeps both readers pointed at the authoring branch. Each shape
    # below is one an UNBOUND check accepts: naming the branch in a comment, fetching the wrong
    # branch, splitting --holds onto another step, or passing the promoted tree's own copy with
    # the flag present. The last is the one to care about, because it is #270 wearing the fix,
    # and a guard that accepts it reports that the hole is closed while it is open.
    _FETCH_STEP = {
        "env": {"AUTHORING_BRANCH": AUTHORING_BRANCH},
        "run": 'git fetch --no-tags origin "refs/heads/$AUTHORING_BRANCH"\n'
               'git show "FETCH_HEAD:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"',
    }
    _CHECK_STEP = {
        "run": 'python promotion-hold-check.py --commit "$HEAD_SHA" --branch "$HEAD_BRANCH" \\\n'
               '  --holds "$RUNNER_TEMP/holds.txt"'
    }
    _GOOD_GATE = {"steps": [_FETCH_STEP, _CHECK_STEP]}
    _GATE_BEFORE_270 = {
        "steps": [
            {"run": 'python promotion-hold-check.py --commit "$HEAD_SHA" --branch "$HEAD_BRANCH"'}
        ]
    }
    _GATE_WRONG_BRANCH = {
        "steps": [
            {
                "env": {"AUTHORING_BRANCH": AUTHORING_BRANCH},
                "run": "git fetch --no-tags origin main\n"
                       'git show "FETCH_HEAD:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"',
            },
            _CHECK_STEP,
        ]
    }
    _GATE_SPLIT_HOLDS = {
        "steps": [
            _FETCH_STEP,
            {"run": 'python promotion-hold-check.py --commit "$HEAD_SHA" --branch "$HEAD_BRANCH"'},
            {"run": 'echo --holds "$RUNNER_TEMP/holds.txt"'},
        ]
    }
    _GATE_PROMOTED_COPY = {
        "steps": [
            _FETCH_STEP,
            {
                "run": 'python promotion-hold-check.py --commit "$HEAD_SHA" '
                       "--branch \"$HEAD_BRANCH\" --holds .github/promotion-holds.txt"
            },
        ]
    }
    _GATE_COMMENT_ONLY = {
        "steps": [
            {
                "env": {"AUTHORING_BRANCH": AUTHORING_BRANCH},
                # The comment is the COMPLETE, correct command. Only comment-stripping separates
                # this from the good shape, so the arm tests the code rather than the fixture.
                "run": '# git show "FETCH_HEAD:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"\n'
                       "# git fetch --no-tags origin refs/heads/staging\n"
                       "echo nothing",
            },
            _CHECK_STEP,
        ]
    }

    _GATE_EXPLICIT_WRONG_REF = {
        "steps": [
            {
                "run": 'git show "origin/main:.github/promotion-holds.txt" '
                       '> "$RUNNER_TEMP/holds.txt"'
            },
            _CHECK_STEP,
        ]
    }
    _GATE_ORIGIN_SLASH_REF = {
        "steps": [
            {
                "run": 'git show "origin/staging:.github/promotion-holds.txt" '
                       '> "$RUNNER_TEMP/holds.txt"'
            },
            _CHECK_STEP,
        ]
    }

    _GATE_REFETCHES_TARGET = {
        "steps": [
            {
                "run": "git fetch --no-tags origin refs/heads/staging\n"
                       "git fetch --no-tags origin main\n"
                       'git show "FETCH_HEAD:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"',
            },
            _CHECK_STEP,
        ]
    }
    _GATE_FETCHES_TARGET_AFTER = {
        "steps": [
            {
                "run": "git fetch --no-tags origin refs/heads/staging\n"
                       'git show "FETCH_HEAD:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"\n'
                       "git fetch --no-tags origin main",
            },
            _CHECK_STEP,
        ]
    }
    _GATE_TRAILING_COMMENT = {
        "steps": [
            {
                "run": "git fetch --no-tags origin main   # staging is the authoring branch\n"
                       'git show "FETCH_HEAD:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"',
            },
            _CHECK_STEP,
        ]
    }
    _GATE_LOOKALIKE_BRANCH = {
        "steps": [
            {
                "run": 'git show "origin/staging-archive:.github/promotion-holds.txt" '
                       '> "$RUNNER_TEMP/holds.txt"'
            },
            _CHECK_STEP,
        ]
    }
    _GATE_TWO_SOURCES = {
        "steps": [
            _FETCH_STEP,
            {
                "run": 'git show "origin/main:.github/promotion-holds.txt" '
                       '> "$RUNNER_TEMP/holds.txt"'
            },
            _CHECK_STEP,
        ]
    }
    _GATE_NO_CHECKER = {"steps": [_FETCH_STEP, {"run": "echo done"}]}
    _GATE_FETCH_HEAD_UNFETCHED = {
        "steps": [
            {
                "run": 'git show "FETCH_HEAD:.github/promotion-holds.txt" '
                       '> "$RUNNER_TEMP/holds.txt"'
            },
            _CHECK_STEP,
        ]
    }

    def _source_verdict(job):
        return 1 if check_hold_source(job, "--commit", GATE_JOB) else 0

    case(
        "SOURCE GREEN - fetch from the authoring branch and hand that file over is accepted",
        0,
        lambda: _source_verdict(_GOOD_GATE),
    )
    case(
        "SOURCE RED - the shape this job had before #270 is refused",
        1,
        lambda: _source_verdict(_GATE_BEFORE_270),
    )
    case(
        "SOURCE RED - fetching the list from the TARGET branch is refused",
        1,
        lambda: _source_verdict(_GATE_WRONG_BRANCH),
    )
    case(
        "SOURCE RED - --holds on a step other than the checker call is refused",
        1,
        lambda: _source_verdict(_GATE_SPLIT_HOLDS),
    )
    case(
        "SOURCE RED - --holds pointing at the promoted tree's own copy is refused",
        1,
        lambda: _source_verdict(_GATE_PROMOTED_COPY),
    )
    case(
        "SOURCE RED - a comment naming the branch, with no git command, is refused",
        1,
        lambda: _source_verdict(_GATE_COMMENT_ONLY),
    )

    case(
        "SOURCE RED - origin/<authoring> is refused, since a tag named origin/<authoring> reads first",
        1,
        lambda: _source_verdict(_GATE_ORIGIN_SLASH_REF),
    )
    case(
        "SOURCE RED - an explicit ref naming the TARGET branch is refused",
        1,
        lambda: _source_verdict(_GATE_EXPLICIT_WRONG_REF),
    )

    case(
        "SOURCE RED - fetching the target branch AFTER the authoring one is refused",
        1,
        lambda: _source_verdict(_GATE_REFETCHES_TARGET),
    )
    case(
        "SOURCE GREEN - a fetch AFTER the show cannot change it, so it is allowed",
        0,
        lambda: _source_verdict(_GATE_FETCHES_TARGET_AFTER),
    )
    case(
        "SOURCE RED - a trailing comment claiming the authoring branch is refused",
        1,
        lambda: _source_verdict(_GATE_TRAILING_COMMENT),
    )
    case(
        "SOURCE RED - a branch merely CONTAINING the authoring name is refused",
        1,
        lambda: _source_verdict(_GATE_LOOKALIKE_BRANCH),
    )
    case(
        "SOURCE RED - writing the list twice is refused rather than guessed",
        1,
        lambda: _source_verdict(_GATE_TWO_SOURCES),
    )
    case(
        "SOURCE RED - FETCH_HEAD with no fetch before it at all is refused",
        1,
        lambda: _source_verdict(_GATE_FETCH_HEAD_UNFETCHED),
    )
    case(
        "SOURCE RED - fetching the list and never invoking the checker is refused",
        1,
        lambda: _source_verdict(_GATE_NO_CHECKER),
    )

    # #272: shapes the guard above accepted while the job would read another branch's list, or
    # a file other than the one shown. One RED case per shape, then the correct shapes that the
    # narrowing must keep, the shipped lines first.
    _FETCH = 'git fetch --no-tags origin "refs/heads/$AUTHORING_BRANCH"'
    _SHOW = 'git show "FETCH_HEAD:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"'
    _FETCH_AND_SHOW = _FETCH + "\n" + _SHOW
    _CALL = _CHECK_STEP["run"]
    _OTHER_LIST = '"$RUNNER_TEMP/main-holds.txt"'

    def _gate(*runs):
        """A gate job whose steps run these scripts in order."""
        return {"steps": [{"env": {"AUTHORING_BRANCH": AUTHORING_BRANCH}, "run": r} for r in runs]}

    case(
        "SOURCE RED - a write to the shown file on a line that opens a two-line quote is refused",
        1,
        lambda: _source_verdict(_gate(
            _FETCH_AND_SHOW,
            'cp "$RUNNER_TEMP/main-holds.txt" "$RUNNER_TEMP/holds.txt"; echo "copied,\ndone"',
            _CALL,
        )),
    )
    case(
        "SOURCE RED - a write to the shown file on the line that closes a two-line quote is refused",
        1,
        lambda: _source_verdict(_gate(
            _FETCH_AND_SHOW,
            'echo "copying,\ndone"; cp "$RUNNER_TEMP/main-holds.txt" "$RUNNER_TEMP/holds.txt"',
            _CALL,
        )),
    )
    case(
        "SOURCE RED - a write glued to ; or && with no space is refused",
        (1, 1),
        lambda: tuple(
            _source_verdict(_gate(_FETCH_AND_SHOW, write, _CALL))
            for write in (
                'true;>"$RUNNER_TEMP/holds.txt"',
                'true&&(cp "$RUNNER_TEMP/main-holds.txt" "$RUNNER_TEMP/holds.txt")',
            )
        ),
    )
    case(
        "SOURCE RED - a fetch that appends to FETCH_HEAD (--append, -a, -qa) is refused",
        (1, 1, 1),
        lambda: tuple(
            _source_verdict(_gate(
                "git fetch --no-tags origin main\n"
                f"git fetch {flag} origin refs/heads/staging\n" + _SHOW, _CALL
            ))
            for flag in ("--append", "-a", "-qa")
        ),
    )
    case(
        "SOURCE RED - a fetch of main earlier on the show's own line is refused",
        1,
        lambda: _source_verdict(_gate(_FETCH + "\ngit fetch origin main && " + _SHOW, _CALL)),
    )
    case(
        "SOURCE RED - a script that sets AUTHORING_BRANCH itself is refused (export, read, printf -v)",
        (1, 1, 1, 1, 1),
        lambda: tuple(
            _source_verdict(_gate(setting + "\n" + _FETCH_AND_SHOW, _CALL))
            for setting in (
                "AUTHORING_BRANCH=main",
                "export AUTHORING_BRANCH=main",
                "read -r AUTHORING_BRANCH < branch.txt",
                "while read -r AUTHORING_BRANCH; do break; done < branch.txt",
                "printf -v AUTHORING_BRANCH main",
            )
        ),
    )
    case(
        "SOURCE RED - the checker run in the background with & is refused",
        1,
        lambda: _source_verdict(_gate(
            _FETCH_AND_SHOW, _CALL + ' &\ncp "$RUNNER_TEMP/main-holds.txt" "$RUNNER_TEMP/holds.txt"\nwait'
        )),
    )
    case(
        "ERROR - a CheckerError raised without a kind still has one, so main() exits 2",
        "unspecified",
        lambda: CheckerError("no kind given").kind,
    )
    case(
        "SOURCE RED - a write after a heredoc whose text has an apostrophe is refused",
        1,
        lambda: _source_verdict(_gate(
            _FETCH_AND_SHOW,
            "cat <<'EOF'\nstaging's list is next\nEOF\n"
            'cp "$RUNNER_TEMP/main-holds.txt" "$RUNNER_TEMP/holds.txt"',
            _CALL,
        )),
    )
    case(
        "SOURCE RED - a fetch run in the background with & is refused",
        1,
        lambda: _source_verdict(_gate(_FETCH + " &\n" + _SHOW, _CALL)),
    )
    case(
        "SOURCE RED - a second fetch through /usr/bin/git on the same line is refused",
        1,
        lambda: _source_verdict(_gate(
            _FETCH + " && /usr/bin/git fetch --no-tags origin main\n" + _SHOW, _CALL
        )),
    )
    case(
        "SOURCE RED - a write after an escaped quote and a # on the same line is refused",
        1,
        lambda: _source_verdict(_gate(
            _FETCH_AND_SHOW,
            'echo "a \\" # " ; cp "$RUNNER_TEMP/main-holds.txt" "$RUNNER_TEMP/holds.txt"',
            _CALL,
        )),
    )
    case(
        "SOURCE RED - a write after a heredoc ended by a quoted word with a hyphen is refused",
        1,
        lambda: _source_verdict(_gate(
            _FETCH_AND_SHOW,
            "cat <<'END-NOTE'\nstaging's list is next\nEND-NOTE\n"
            'cp "$RUNNER_TEMP/main-holds.txt" "$RUNNER_TEMP/holds.txt"',
            _CALL,
        )),
    )
    case(
        "SOURCE RED - a fetch that writes no FETCH_HEAD (--dry-run, --no-write-fetch-head) is refused",
        (1, 1),
        lambda: tuple(
            _source_verdict(_gate(
                "git fetch --no-tags origin main\n"
                f"git fetch {flag} origin refs/heads/staging\n" + _SHOW, _CALL
            ))
            for flag in ("--dry-run", "--no-write-fetch-head")
        ),
    )
    case(
        "SOURCE RED - a refspec fetching main into a ref named after staging is refused (#272 1)",
        1,
        lambda: _source_verdict(
            _gate("git fetch --no-tags origin main:refs/remotes/origin/staging\n" + _SHOW, _CALL)
        ),
    )
    case(
        "SOURCE RED - fetching a tag named after staging is refused, bare or as a refspec (#272 2)",
        (1, 1),
        lambda: (
            _source_verdict(_gate("git fetch --no-tags origin tags/staging\n" + _SHOW, _CALL)),
            _source_verdict(_gate(
                "git fetch origin refs/tags/staging:refs/remotes/origin/staging\n" + _SHOW, _CALL
            )),
        ),
    )
    case(
        "SOURCE RED - showing the list from a tag named after staging is refused (#272 2)",
        1,
        lambda: _source_verdict(_gate(
            'git show "refs/tags/staging:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"',
            _CALL,
        )),
    )
    # A tag named staging is read before the branch when the branch is named bare, on the
    # fetch side and on the show side (measured with git 2.50.1, #272), so only spellings a tag
    # cannot stand in for are accepted.
    case(
        "SOURCE RED - the bare branch name is refused, since a tag of that name is read first "
        "(#272 2)",
        (1, 1, 1, 1),
        lambda: (
            _source_verdict(_gate("git fetch --no-tags origin staging\n" + _SHOW, _CALL)),
            _source_verdict(_gate(
                'git fetch --no-tags origin "$AUTHORING_BRANCH"\n' + _SHOW, _CALL
            )),
            _source_verdict(_gate(
                "git fetch origin staging:refs/remotes/origin/staging\n" + _SHOW, _CALL
            )),
            _source_verdict(_gate(
                'git show "staging:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"', _CALL
            )),
        ),
    )
    # `git show FETCH_HEAD:` reads the first ref fetched, so a fetch must ask for the branch
    # alone: `main refs/heads/staging` reads main's list (measured with git 2.50.1, #272).
    case(
        "SOURCE RED - a fetch that asks for another ref too, or for none, is refused (#272)",
        (1, 1, 1),
        lambda: (
            _source_verdict(_gate(
                "git fetch --no-tags origin main refs/heads/staging\n" + _SHOW, _CALL
            )),
            _source_verdict(_gate(
                "git fetch --no-tags origin refs/heads/staging && git fetch --no-tags origin main\n"
                + _SHOW,
                _CALL,
            )),
            _source_verdict(_gate("git fetch --no-tags origin\n" + _SHOW, _CALL)),
        ),
    )
    # A redirect's file is not a ref, but a real second ref beside a redirect still is. An empty
    # word is no redirect: git fetches the remote's HEAD for it (measured with git 2.50.1).
    case(
        "SOURCE RED - a second ref beside a redirect, or after an empty word, is refused (#272)",
        (1, 1, 1),
        lambda: (
            _source_verdict(_gate(
                "git fetch --no-tags origin refs/heads/staging 2>/dev/null main\n" + _SHOW, _CALL
            )),
            _source_verdict(_gate(
                "git fetch --no-tags origin refs/heads/staging main > /dev/null\n" + _SHOW, _CALL
            )),
            _source_verdict(_gate(
                'git fetch --no-tags origin "" main refs/heads/staging\n' + _SHOW, _CALL
            )),
        ),
    )
    case(
        "SOURCE RED - cp over the shown file before the checker reads it is refused (#272 3)",
        1,
        lambda: _source_verdict(
            _gate(_FETCH_AND_SHOW, f'cp {_OTHER_LIST} "$RUNNER_TEMP/holds.txt"', _CALL)
        ),
    )
    case(
        "SOURCE RED - `: >` emptying the shown file before the checker reads it is refused (#272 4)",
        1,
        lambda: _source_verdict(_gate(_FETCH_AND_SHOW, ': > "$RUNNER_TEMP/holds.txt"', _CALL)),
    )
    case(
        "SOURCE RED - mv over the shown file before the checker reads it is refused (#272 5)",
        1,
        lambda: _source_verdict(
            _gate(_FETCH_AND_SHOW, f'mv {_OTHER_LIST} "$RUNNER_TEMP/holds.txt"', _CALL)
        ),
    )
    case(
        "SOURCE RED - >, >>, tee and rm on the shown file are refused too",
        (1, 1, 1, 1),
        lambda: tuple(
            _source_verdict(_gate(_FETCH_AND_SHOW, write, _CALL))
            for write in (
                # A `#` inside a word is not a comment to the shell, so it must not end the line.
                'echo held#0 > "$RUNNER_TEMP/holds.txt"',
                f'cat {_OTHER_LIST} >> "$RUNNER_TEMP/holds.txt"',
                f'cat {_OTHER_LIST} | tee "$RUNNER_TEMP/holds.txt"',
                # Unquoted, as people often write it, so the path must stay one word.
                "rm -f $RUNNER_TEMP/holds.txt",
            )
        ),
    )
    case(
        "SOURCE RED - a write on the show's own line or the call's own line is refused",
        (1, 1, 1, 1),
        lambda: (
            _source_verdict(_gate(
                _FETCH_AND_SHOW + f'; cp {_OTHER_LIST} "$RUNNER_TEMP/holds.txt"', _CALL
            )),
            _source_verdict(_gate(
                _FETCH_AND_SHOW, f'cp {_OTHER_LIST} "$RUNNER_TEMP/holds.txt" && ' + _CALL
            )),
            _source_verdict(_gate(_FETCH_AND_SHOW, _CALL + ' > "$RUNNER_TEMP/holds.txt"')),
            # The line is cut after the checker, not after the first python command on it.
            _source_verdict(_gate(
                _FETCH_AND_SHOW,
                "python -m pip install pyyaml && " + _CALL + ' > "$RUNNER_TEMP/holds.txt"',
            )),
        ),
    )
    case(
        "SOURCE RED - a write joined by &&, ||, & or |&, or in a subshell, is refused",
        (1, 1, 1, 1, 1),
        lambda: tuple(
            _source_verdict(_gate(_FETCH_AND_SHOW, write, _CALL))
            for write in (
                f'test -s "$RUNNER_TEMP/holds.txt" && cp {_OTHER_LIST} "$RUNNER_TEMP/holds.txt"',
                f'false || cp {_OTHER_LIST} "$RUNNER_TEMP/holds.txt"',
                f'true & cp {_OTHER_LIST} "$RUNNER_TEMP/holds.txt"',
                f'cat {_OTHER_LIST} |& tee "$RUNNER_TEMP/holds.txt"',
                f'(cp {_OTHER_LIST} "$RUNNER_TEMP/holds.txt")',
            )
        ),
    )
    case(
        "SOURCE RED - a write that also reads from `<` is still refused",
        (1, 1),
        lambda: tuple(
            _source_verdict(_gate(_FETCH_AND_SHOW, write, _CALL))
            for write in (
                f'tee "$RUNNER_TEMP/holds.txt" < {_OTHER_LIST}',
                f'cp {_OTHER_LIST} "$RUNNER_TEMP/holds.txt" < /dev/null',
            )
        ),
    )
    case(
        "SOURCE RED - a write joined to the checker by |, |& or & runs alongside it, so is refused",
        (1, 1, 1),
        lambda: tuple(
            _source_verdict(_gate(_FETCH_AND_SHOW, _CALL + write))
            for write in (
                ' | tee "$RUNNER_TEMP/holds.txt"',
                ' |& tee "$RUNNER_TEMP/holds.txt"',
                f' & cp {_OTHER_LIST} "$RUNNER_TEMP/holds.txt"',
            )
        ),
    )
    case(
        "SOURCE RED - $RUNNER_TEMP and ${RUNNER_TEMP} are the same file, either way round",
        (1, 1),
        lambda: (
            _source_verdict(
                _gate(_FETCH_AND_SHOW, f'cp {_OTHER_LIST} "${{RUNNER_TEMP}}/holds.txt"', _CALL)
            ),
            _source_verdict(_gate(
                _FETCH + '\ngit show "FETCH_HEAD:.github/promotion-holds.txt" '
                '> "${RUNNER_TEMP}/holds.txt"',
                f'cp {_OTHER_LIST} "$RUNNER_TEMP/holds.txt"',
                'python promotion-hold-check.py --commit "$HEAD_SHA" --holds "${RUNNER_TEMP}/holds.txt"',
            )),
        ),
    )

    # The two shipped jobs, line for line as documentation-pipeline.yml runs them on
    # 2026-12-03. --check-wiring proves the real file; this pins the lines in the self-test.
    _SHIPPED_GATE = {
        "steps": [
            {"run": "python scripts/promotion-hold-check.py --self-test"},
            {
                "run": "python -m pip install --upgrade pyyaml\n"
                       "python scripts/promotion-hold-check.py --check-wiring\n"
            },
            {
                "env": {"AUTHORING_BRANCH": "staging"},
                "run": 'git fetch --no-tags origin "refs/heads/$AUTHORING_BRANCH"\n'
                       'git show "FETCH_HEAD:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"\n'
                       'test -s "$RUNNER_TEMP/holds.txt"\n'
                       'echo "Hold list taken from origin/$AUTHORING_BRANCH:"\n'
                       'cat "$RUNNER_TEMP/holds.txt"\n',
            },
            {
                "env": {
                    "HEAD_SHA": "${{ github.event.workflow_run.head_sha }}",
                    "HEAD_BRANCH": "${{ github.event.workflow_run.head_branch }}",
                },
                "run": "python scripts/promotion-hold-check.py --commit \"$HEAD_SHA\" "
                       "--branch \"$HEAD_BRANCH\" \\\n"
                       '  --holds "$RUNNER_TEMP/holds.txt"\n',
            },
        ]
    }
    _SHIPPED_SYNC = {
        "steps": [
            {
                "run": "git fetch --no-tags origin refs/heads/staging\n"
                       'git show "FETCH_HEAD:.github/promotion-holds.txt" '
                       '> "$RUNNER_TEMP/source-holds.txt"\n'
                       'test -s "$RUNNER_TEMP/source-holds.txt"\n'
                       "python scripts/promotion-hold-check.py \\\n"
                       "  --commit HEAD \\\n"
                       '  --holds "$RUNNER_TEMP/source-holds.txt" \\\n'
                       "  --emit-effective-holds target-repo/promotion-holds.txt\n"
                       "test -s target-repo/promotion-holds.txt \\\n"
                       '  || { echo "::error::effective hold list is missing or empty after '
                       'emit"; exit 1; }\n'
                       "python scripts/promotion-hold-check.py \\\n"
                       "  --holds target-repo/promotion-holds.txt --branch staging --commit HEAD \\\n"
                       '  || { echo "::error::emitted hold list does not parse"; exit 1; }\n'
                       'echo "effective hold list synced: '
                       '$(wc -l < target-repo/promotion-holds.txt) line(s)"\n'
            }
        ]
    }
    case(
        "SOURCE GREEN - the shipped gate and sync lines are accepted",
        (0, 0),
        lambda: (
            _source_verdict(_SHIPPED_GATE),
            1 if check_hold_source(_SHIPPED_SYNC, "--emit-effective-holds", PUBLISH_JOB) else 0,
        ),
    )

    # Every correctly written shape the guard accepted before #272, which it must still accept.
    # The actual value is the list of shapes refused, so a failure names them.
    _CORRECT_SHAPES = {
        "fetch refs/heads/${AUTHORING_BRANCH}":
            _gate('git fetch --no-tags origin "refs/heads/${AUTHORING_BRANCH}"\n' + _SHOW, _CALL),
        "fetch refs/heads/$AUTHORING_BRANCH unquoted":
            _gate("git fetch --no-tags origin refs/heads/$AUTHORING_BRANCH\n" + _SHOW, _CALL),
        "fetch without --no-tags":
            _gate('git fetch origin "refs/heads/$AUTHORING_BRANCH"\n' + _SHOW, _CALL),
        "fetch with --depth=1":
            _gate("git fetch --depth=1 origin refs/heads/staging\n" + _SHOW, _CALL),
        # The 1 is the value of --depth, not a second ref.
        "fetch with --depth 1":
            _gate("git fetch --depth 1 origin refs/heads/staging\n" + _SHOW, _CALL),
        "options after the ref": _gate(
            "git fetch origin refs/heads/staging --no-tags --depth=1\n" + _SHOW, _CALL
        ),
        "a retry loop around the fetch": _gate(
            "for i in 1 2 3; do git fetch --no-tags origin refs/heads/staging && break; sleep 5; "
            "done\n" + _SHOW,
            _CALL,
        ),
        "the word fetch in another command on the fetch's line": _gate(
            "git fetch --no-tags origin refs/heads/staging && echo fetch done\n" + _SHOW, _CALL
        ),
        "fetch refs/heads/staging": _gate("git fetch origin refs/heads/staging\n" + _SHOW, _CALL),
        "fetch +refs/heads/staging:refs/remotes/origin/staging": _gate(
            "git fetch origin +refs/heads/staging:refs/remotes/origin/staging\n" + _SHOW, _CALL
        ),
        "fetch refs/heads/staging:refs/remotes/origin/staging": _gate(
            "git fetch origin refs/heads/staging:refs/remotes/origin/staging\n" + _SHOW, _CALL
        ),
        "fetch and show in separate steps": _gate(_FETCH, _SHOW, _CALL),
        "a cd first": _gate('cd "$GITHUB_WORKSPACE"\n' + _FETCH_AND_SHOW, _CALL),
        "unrelated git commands around the fetch": _gate(
            'git config --global --add safe.directory "$GITHUB_WORKSPACE"\n'
            + _FETCH + "\ngit rev-parse FETCH_HEAD\n" + _SHOW,
            _CALL,
        ),
        "the target fetched before the authoring branch": _gate(
            "git fetch --no-tags origin main\n" + _FETCH_AND_SHOW, _CALL
        ),
        "the target fetched after the show": _GATE_FETCHES_TARGET_AFTER,
        "show from refs/remotes/origin/staging": _gate(
            'git show "refs/remotes/origin/staging:.github/promotion-holds.txt" '
            '> "$RUNNER_TEMP/holds.txt"',
            _CALL,
        ),
        "show from refs/heads/staging": _gate(
            'git show "refs/heads/staging:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"',
            _CALL,
        ),
        "no space after >": _gate(
            _FETCH + '\ngit show "FETCH_HEAD:.github/promotion-holds.txt" >"$RUNNER_TEMP/holds.txt"',
            _CALL,
        ),
        "--holds=PATH": _gate(
            _FETCH_AND_SHOW,
            'python promotion-hold-check.py --commit "$HEAD_SHA" --branch "$HEAD_BRANCH" '
            '--holds="$RUNNER_TEMP/holds.txt"',
        ),
        "a heredoc with an apostrophe before the fetch": _gate(
            "cat >> \"$GITHUB_STEP_SUMMARY\" <<'EOF'\nReading staging's hold list.\nEOF\n"
            + _FETCH_AND_SHOW,
            _CALL,
        ),
        "the branch echoed as name=value before the fetch": _gate(
            'echo "AUTHORING_BRANCH=$AUTHORING_BRANCH"\n'
            'echo "Hold list for ${AUTHORING_BRANCH}:"\n' + _FETCH_AND_SHOW,
            _CALL,
        ),
        "a << inside quotes, before a fetch, show and wrapped call in one step": _gate(
            'echo "Hold list <<staging>> follows"\n' + _FETCH_AND_SHOW + "\n" + _CALL
        ),
        "a shift and a here-string, before a fetch, show and wrapped call in one step": _gate(
            'echo $((1 << 2))\ncat <<< "x"\n' + _FETCH_AND_SHOW + "\n" + _CALL
        ),
        "a heredoc whose text prints AUTHORING_BRANCH=value, before the fetch": _gate(
            'cat >> "$GITHUB_STEP_SUMMARY" <<EOF\nAUTHORING_BRANCH=$AUTHORING_BRANCH\nEOF\n'
            + _FETCH_AND_SHOW,
            _CALL,
        ),
        "fetch and show on one line": _gate(
            "git fetch --no-tags origin refs/heads/staging && " + _SHOW, _CALL
        ),
        "the checker's output sent to a file with &>": _gate(
            _FETCH_AND_SHOW, _CALL + ' &>"$RUNNER_TEMP/check.log"'
        ),
        "${RUNNER_TEMP} on the --holds side only": _gate(
            _FETCH_AND_SHOW,
            'python promotion-hold-check.py --commit "$HEAD_SHA" --holds "${RUNNER_TEMP}/holds.txt"',
        ),
        "${RUNNER_TEMP} on both sides": _gate(
            _FETCH + '\ngit show "FETCH_HEAD:.github/promotion-holds.txt" > "${RUNNER_TEMP}/holds.txt"',
            'python promotion-hold-check.py --commit "$HEAD_SHA" --holds "${RUNNER_TEMP}/holds.txt"',
        ),
        "a heredoc between the show and the call": _gate(
            _FETCH_AND_SHOW,
            "cat > \"$RUNNER_TEMP/summary.md\" <<'EOF'\nHold list taken from staging.\nEOF",
            _CALL,
        ),
        "reads of the shown file between the show and the call": _gate(
            _FETCH_AND_SHOW,
            'cat "$RUNNER_TEMP/holds.txt" >> "$GITHUB_STEP_SUMMARY"\n'
            'wc -l < "$RUNNER_TEMP/holds.txt"\n'
            'cp "$RUNNER_TEMP/holds.txt" "$RUNNER_TEMP/holds-copy.txt"\n'
            'cat "$RUNNER_TEMP/holds.txt" | tee -a "$GITHUB_STEP_SUMMARY"',
            _CALL,
        ),
        "tee reading the shown file from `<`": _gate(
            _FETCH_AND_SHOW,
            'tee -a "$GITHUB_STEP_SUMMARY" < "$RUNNER_TEMP/holds.txt"\n'
            'tee "$RUNNER_TEMP/holds-copy.txt" < "$RUNNER_TEMP/holds.txt" > /dev/null',
            _CALL,
        ),
        "a tidy-up after the call, on its own line": _gate(
            _FETCH_AND_SHOW, _CALL, 'rm -f "$RUNNER_TEMP/holds.txt"'
        ),
        "a tidy-up after the call, joined by &&": _gate(
            _FETCH_AND_SHOW, _CALL + ' && rm -f "$RUNNER_TEMP/holds.txt"'
        ),
        "a tidy-up after the call, joined by ;": _gate(
            _FETCH_AND_SHOW, _CALL + '; rm -f "$RUNNER_TEMP/holds.txt"'
        ),
        "the show and the call on one line": _gate(_FETCH + "\n" + _SHOW + " && " + _CALL),
        "fetch heads/staging": _gate("git fetch --no-tags origin heads/staging\n" + _SHOW, _CALL),
        "show from heads/staging": _gate(
            'git show "heads/staging:.github/promotion-holds.txt" > "$RUNNER_TEMP/holds.txt"',
            _CALL,
        ),
        "show from remotes/origin/staging": _gate(
            'git show "remotes/origin/staging:.github/promotion-holds.txt" '
            '> "$RUNNER_TEMP/holds.txt"',
            _CALL,
        ),
        "quoted text holding > before the shown path": _gate(
            _FETCH_AND_SHOW, 'echo "Hold list ->" "$RUNNER_TEMP/holds.txt"', _CALL
        ),
        "a quoted string over two lines": _gate(
            _FETCH_AND_SHOW, 'echo "Hold list shown above,\nchecked below."', _CALL
        ),
        # A redirect names a file, not a ref (#272).
        "fetch with 2>&1": _gate(_FETCH + " 2>&1\n" + _SHOW, _CALL),
        "fetch with > /dev/null": _gate(
            "git fetch --no-tags origin refs/heads/staging > /dev/null\n" + _SHOW, _CALL
        ),
        "fetch with 2>/dev/null and a retry after ||": _gate(
            "git fetch -q --no-tags origin refs/heads/staging 2>/dev/null"
            " || git fetch --no-tags origin refs/heads/staging\n" + _SHOW,
            _CALL,
        ),
        "fetch with &>/dev/null": _gate(
            "git fetch --no-tags origin refs/heads/staging &>/dev/null\n" + _SHOW, _CALL
        ),
        "fetch with its errors kept in a file": _gate(
            'git fetch --no-tags origin refs/heads/staging 2>"$RUNNER_TEMP/fetch.err"\n' + _SHOW,
            _CALL,
        ),
    }
    case(
        f"SOURCE GREEN - all {len(_CORRECT_SHAPES)} other correct shapes are still accepted",
        [],
        lambda: [name for name, job in _CORRECT_SHAPES.items() if _source_verdict(job)],
    )

    # main()'s --holds plumbing, driven through argv rather than by calling check() directly.
    # Nothing else executes it: a main() that parsed --holds and then read the promoted tree's
    # copy anyway passed every other arm here and --check-wiring at the same time.
    def _main_honours_holds():
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha, authoring = _build_fixture(
                tmp, [HELD_PAGE, OTHER_PAGE], [FIXTURE_HOLD]
            )
            # main() requires the commit to be on origin/main, which a fixture has no remote for.
            subprocess.run(
                ["git", "-C", repo, "update-ref", "refs/remotes/origin/main", "HEAD"], check=True
            )
            promoted = os.path.join(tmp, "promoted-tree-holds.txt")
            with open(promoted, "w", encoding="utf-8") as fh:
                fh.write("# the target branch's own copy, which the hold was never written to\n")
            argv = ["--repo", repo, "--commit", sha, "--branch", "main", "--holds"]
            return (main(argv + [authoring]), main(argv + [promoted]))

    case(
        "CLI - main() honours --holds rather than the promoted tree's own copy",
        (1, 0),
        _main_honours_holds,
    )

    # The effective hold list handed to support-docs. Both directions matter: a hold that is
    # still active must survive the trip, and one released for this promotion must not, or the
    # other side's build fails on content this side deliberately shipped.
    def _emit_and_parse(commit_message):
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha, holds = _build_fixture(
                tmp, [HELD_PAGE, OTHER_PAGE], [FIXTURE_HOLD], commit_message=commit_message
            )
            out = os.path.join(tmp, "emitted.txt")
            emit_effective_holds(repo, sha, holds, out)
            # Parsed with the same parser, so a malformed emission is caught here rather than
            # in a Cloudflare build log where nobody is watching.
            return [h.id for h in parse_holds(out)]

    case(
        "EMIT - an active hold survives into the effective list",
        ["sso-screens"],
        lambda: _emit_and_parse("Promote staging to main"),
    )
    case(
        "EMIT - a hold released by this promotion is dropped from it",
        [],
        lambda: _emit_and_parse("Promote staging to main [release-hold: sso-screens] shipping"),
    )
    case(
        "EMIT - releasing a DIFFERENT hold drops nothing",
        ["sso-screens"],
        lambda: _emit_and_parse("Promote staging to main [release-hold: some-other-hold]"),
    )

    # tallyfy/documentation#171. The `sync` job writes this file to support-docs `staging` on
    # one road and to `production` on the other, and those two roads are never the same commit.
    # So the emitted BODY must not depend on which commit produced it, or the two branches
    # always differ and every merge between them conflicts - on a file that is a security gate.
    # This case FAILS on the pre-#171 emitter, which wrote a `# Source commit:` line, so it is a
    # real discriminator rather than an assertion that happens to hold.
    def _emit_bytes(commit_message):
        with tempfile.TemporaryDirectory() as tmp:
            repo, sha, holds = _build_fixture(
                tmp, [HELD_PAGE, OTHER_PAGE], [FIXTURE_HOLD], commit_message=commit_message
            )
            out = os.path.join(tmp, "emitted.txt")
            emit_effective_holds(repo, sha, holds, out)
            with open(out, encoding="utf-8") as fh:
                return fh.read()

    def _two_roads_identical():
        # Two different commits, same effective hold set: what the two roads look like on a
        # normal cycle. Asserted non-empty first, because two failed emissions would both be
        # the empty string and compare equal, which is a pass for the wrong reason.
        a = _emit_bytes("Sync from staging")
        b = _emit_bytes("Promote staging to main: a different commit entirely")
        if not a or not b:
            return "EMPTY EMISSION - cannot compare"
        return a == b

    case(
        "EMIT-IDENTICAL - two different source commits emit byte-identical bodies (#171)",
        True,
        _two_roads_identical,
    )

    def _release_still_changes_bytes():
        # The substitution arm for the case above. An emitter "fixed" by writing a constant
        # body would pass that one and fail this one, so the pair pins the body to the
        # effective hold SET rather than to nothing at all.
        plain = _emit_bytes("Promote staging to main")
        released = _emit_bytes("Promote staging to main [release-hold: sso-screens] shipping")
        if not plain or not released:
            return "EMPTY EMISSION - cannot compare"
        return plain != released

    case(
        "EMIT-IDENTICAL - a release marker still CHANGES the bytes (not a constant body)",
        True,
        _release_still_changes_bytes,
    )

    failed = [c for c in cases if not c[3]]
    log("")
    if failed:
        annotate("error", f"promotion-hold-check self-test FAILED ({len(failed)} case(s))")
        log(f"SELF-TEST FAILED: {len(failed)} of {len(cases)} case(s).")
        return 1
    log(f"SELF-TEST PASSED: {len(cases)} of {len(cases)} case(s), red and green both proven.")
    return 0


def _error_kind(fn, *args):
    try:
        fn(*args)
    except CheckerError as exc:
        return f"CheckerError:{exc.kind}"
    return "no error"


# --------------------------------------------------------------------------------------
# effective hold list, for the OTHER road into production


def emit_effective_holds(repo, commit, holds_path, out_path):
    """Write the hold list as it stands AFTER this promotion's release markers are applied.

    support-docs enforces holds at build time, because publishing that site is the Cloudflare
    Pages git integration and a merge of its `staging` into `production` never touches this
    pipeline (tallyfy/documentation#135). Its gate needs the hold list, and the `sync` job is
    what puts it there.

    It must be the EFFECTIVE list, not this file verbatim. A hold released for one promotion
    only, via `[release-hold: <id>]`, stays on its line in this file by design - the release is
    scoped to the promotion, not to the list. Copying the raw file would therefore hand
    support-docs a hold that this repo's own gate has already allowed past, and its production
    build would fail on content we deliberately shipped. Resolving the marker here keeps one
    source of truth for what "held" means and leaves the other side a plain list to match.

    THE BODY IS A PURE FUNCTION OF THE EFFECTIVE HOLD SET, AND IT MUST STAY ONE. Nothing about
    WHICH promotion produced it may appear here. The `sync` job writes this same file to
    support-docs `staging` on one road and to `production` on the other, and those two roads are
    never the same commit, so any per-promotion value in the body guarantees the two branches
    differ and guarantees a merge conflict on a SECURITY gate file. That is
    tallyfy/documentation#171: it cost three pull requests whose only content was clearing the
    conflict (support-docs #238, #239, #240), and routine conflicts in a gate file train people
    to resolve by eye. Provenance now travels in the sync COMMIT MESSAGE, which cannot conflict.
    A release marker is separately durable: it lives in the promotion's own commit message in
    `main`'s history forever. Asserted by the two EMIT-IDENTICAL cases in the self-test.
    """
    holds = parse_holds(holds_path)
    # Still resolved, because `released_ids` reads that commit's message. It is deliberately
    # NOT written into the body - see the paragraph above.
    resolved = git(repo, "rev-parse", commit).strip()
    message = git(repo, "log", "-1", "--format=%B", resolved)
    released = released_ids(message)
    effective = [h for h in holds if h.id not in released]
    dropped = [h.id for h in holds if h.id in released]

    lines = [
        "# GENERATED - do not edit here.",
        "#",
        "# Written by the `sync` job in tallyfy/documentation's documentation-pipeline.yml,",
        "# from .github/promotion-holds.txt in that repo. Edit it there; an edit here is",
        "# overwritten by the next sync.",
        "#",
        "# Enforced by scripts/promotion-hold-build-gate.mjs, chained into `npm run build`, so",
        "# a held path cannot reach production down the support-docs road either (#135).",
        "#",
        "# This body carries NO per-promotion value, deliberately: it is written to two branches",
        "# that are never the same commit, so anything of that kind here forces a conflict on",
        "# every merge between them (tallyfy/documentation#171). The producing commit is named in",
        "# the sync commit message instead.",
    ]
    lines.append("#")
    if effective:
        for hold in effective:
            lines.append(f"{hold.id}  {hold.glob}  {hold.reason}")
    else:
        lines.append("# ACTIVE HOLDS - none.")

    out_dir = os.path.dirname(os.path.abspath(out_path))
    if out_dir and not os.path.isdir(out_dir):
        raise CheckerError(
            f"cannot write effective hold list, no such directory: {out_dir}",
            kind="emit-dir-missing",
        )
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    log(
        f"Effective hold list written to {out_path}: {len(effective)} hold(s)"
        + (f", {len(dropped)} released by this promotion" if dropped else "")
    )
    return 0


# --------------------------------------------------------------------------------------
# wiring guard: a red gate that blocks nothing is decoration


GATE_JOB = "promotion-hold-gate"
PUBLISH_JOB = "sync"
UPSTREAM_SUCCESS_TERM = "github.event.workflow_run.conclusion == 'success'"
# The branch content is authored on, and therefore the branch whose copy of the hold list
# governs. A hold gets written on staging; a promote that branches off main never carries it,
# so reading the list out of the PROMOTED tree asks the promotion to police itself. Measured
# on run 35532856946 (#270): the gate read main's copy, found 0 active holds, and passed a
# tree it had no list to judge. Both terms below are asserted, because passing --holds with a
# file fetched from the wrong place would satisfy the second on its own.
AUTHORING_BRANCH = "staging"
HOLDS_FILE = "promotion-holds.txt"
# Jobs that may legitimately run without waiting for the gate, each with the reason it is
# harmless. Anything NOT listed here must depend on the gate, so adding a job forces a
# decision instead of silently escaping the gate. Derived from the workflow file itself, so
# it grows with the file rather than freezing at today's job list.
WIRING_EXEMPT = {
    GATE_JOB: "the gate itself",
    "ai-tell-gate": "the other root gate (tallyfy/documentation#191); read-only, publishes "
                    "nothing, and it must stay a ROOT job - giving it `needs` here would let a "
                    "failure elsewhere SKIP it, which is the exact defect both gates exist to "
                    "avoid",
    "validate-markdown": "read-only lint, publishes nothing",
    "generate-snippets": "early-exits on main; writes only to staging",
    "update-last-modified": "early-exits on main; writes only to staging",
    "generate-related-articles": "early-exits on main; writes only to staging",
    "check-deleted-files": "only removes Answers entries whose page is no longer in the tree; "
                           "cannot publish held content",
    "repo-screenshots": "uploads content-hashed images no page shows until sync, and only "
                        "verifies on main (#464)",
    "push-gate": "reads the GitHub API and can only stop the run; publishes nothing (#464)",
}


def _strip_comment(line, quote=None):
    """Drop a shell comment, whole-line or trailing, without touching a # inside quotes.

    Whole-line stripping alone is not enough: a trailing comment lets a command claim in words
    to read the authoring branch while reading the target branch, and the claim is the part a
    reader believes. `quote` is the quote still open from an earlier line, if any. A backslash
    outside single quotes escapes the next character, as in _open_quote.
    """
    out = []
    escaped = False
    for ch in line:
        if escaped:
            escaped = False
            out.append(ch)
            continue
        if ch == "\\" and quote != "'":
            escaped = True
            out.append(ch)
            continue
        if quote:
            out.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
            out.append(ch)
            continue
        if ch == "#" and (not out or out[-1].isspace()):
            break
        out.append(ch)
    return "".join(out)


def _names_branch(ref, branch):
    """`refs/remotes/origin/staging` yes. `staging`, `origin/staging`, `origin/staging-archive`,
    `tags/staging` and `upstream/staging` no.

    Four spellings name the branch: `heads/<branch>`, `refs/heads/<branch>`,
    `remotes/origin/<branch>` and `refs/remotes/origin/<branch>`. No tag can stand in for any of
    them, because git looks each one up before `refs/tags/<that spelling>`. The bare name is
    refused because a tag can: git looks up `refs/tags/<branch>` before `refs/heads/<branch>`, so
    in a clone holding a tag named staging, `git show staging:...` reads the tag (measured with
    git 2.50.1, #272). `origin/<branch>` is refused for the same reason: git looks up
    `refs/tags/origin/<branch>` before `refs/remotes/origin/<branch>`, so a tag named
    `origin/staging` stands in for it. A substring test accepts `origin/staging-archive`, and a
    suffix test accepts `tags/staging` and `upstream/staging`, another remote's branch. Each of
    those may hold a different list.
    """
    return ref in (
        "heads/" + branch,
        "refs/heads/" + branch,
        "remotes/origin/" + branch,
        "refs/remotes/origin/" + branch,
    )


# Options of `git fetch` that may take their value as the next word, as in `--depth 1`. That
# word is a value, not a ref. Taken from `git fetch -h` (git 2.50.1).
FETCH_VALUE_OPTIONS = (
    "--upload-pack", "-j", "--jobs", "--depth", "--shallow-since", "--shallow-exclude",
    "--deepen", "--refmap", "-o", "--server-option", "--negotiation-tip", "--filter",
)


def _fetch_sources(words):
    """The refs one `git fetch` asks the remote for, given the command's words.

    The words after `fetch`, options and their values left out, are the remote and then the
    refspecs. Each refspec gives its source, the left side of `src:dst`, which is the ref the
    remote sends: `main:refs/remotes/origin/staging` fetches main, whatever the right side
    calls it (#272). ['git', 'fetch', '--depth', '1', 'origin', '+main:x'] gives ['main'].
    """
    positional, value_next = [], False
    for word in words[words.index("fetch") + 1:]:
        if value_next:
            value_next = False
        elif word in FETCH_VALUE_OPTIONS:
            value_next = True
        elif not word.startswith("-"):
            positional.append(word)
    return [refspec.lstrip("+").split(":", 1)[0] for refspec in positional[1:]]


def _keeps_old_fetch_head(words):
    """True when a `git fetch`, given as its words, leaves an earlier fetch first in FETCH_HEAD:
    `--dry-run` and `--no-write-fetch-head` write nothing to it, and `--append`, `-a` or a group
    such as `-qa` adds to it."""
    return any(
        word in ("--dry-run", "--no-write-fetch-head", "--append")
        or re.fullmatch(r"-[0-9A-Za-z]*a[0-9A-Za-z]*", word)
        for word in words[words.index("fetch") + 1:]
    )


def _fetches_branch(command, branch):
    """True when every `git fetch` on a command line fetches the branch and nothing else.

    The branch must be spelled `refs/heads/<branch>` or `heads/<branch>`. A bare `<branch>` is
    refused: git looks for a tag of that name on the remote before the branch, so if a tag
    named staging is ever pushed, `git fetch origin staging` fetches the tag and FETCH_HEAD
    holds its list (measured with git 2.50.1, #272). `refs/heads/` and `heads/` are looked up
    before `refs/tags/`, so no tag can stand in for them, and a tag spelled out
    (`tags/staging`, `refs/tags/staging`) is refused too.

    One ref per fetch: `git show FETCH_HEAD:` reads the first ref fetched, so
    `git fetch origin main refs/heads/staging` reads main's list. A second fetch on the same
    line, as in `... && git fetch origin main`, is judged the same way. A fetch that names no
    ref is refused, since what it leaves in FETCH_HEAD depends on how the clone is configured.
    So is a fetch with `--dry-run` or `--no-write-fetch-head`, which write nothing to
    FETCH_HEAD, or `--append` (`-a`), which adds to it: either way FETCH_HEAD still starts with
    what an earlier fetch left there. A fetch run in the background with `&` is refused too,
    since the show may run before it writes FETCH_HEAD. `/usr/bin/git fetch` is read as a fetch.
    Redirects such as `2>&1` or `> /dev/null` are dropped first: they name files, not refs.
    """
    branch_refs = ("refs/heads/" + branch, "heads/" + branch)
    fetched = False
    for words, separator in _simple_commands(command):
        words = _without_redirects(words, _is_redirect)
        if "fetch" not in words or not any(
            os.path.basename(word) == "git" for word in words[:words.index("fetch")]
        ):
            continue
        sources = _fetch_sources(words)
        if not sources or _keeps_old_fetch_head(words) or separator == "&":
            return False
        if any(source not in branch_refs for source in sources):
            return False
        fetched = True
    return fetched


# Words that join simple commands on one line. A redirect such as `>&` or `&>` is a word of its
# own, so it is not among them.
SHELL_SEPARATORS = (";", "&&", "||", "|", "|&", "&", "(", ")")
# The separators after which the next command waits for the one before it to finish. After
# `|`, `|&` or `&` the next command runs at the same time, and brackets only group.
SHELL_SEQUENCE = (";", "&&", "||")
# Every operator bash reads, longest first. The lexer joins a run of operator characters into
# one word, so `true;>"$f"` arrives as 'true', ';>', '$f', and `;>` must be split to be seen.
SHELL_OPERATORS = (
    "&>>", "<<<", "&&", "||", "|&", ">>", ">&", "&>", "<<", "<&", "<>", ">|",
    ";", "|", "&", "(", ")", ">", "<",
)


def _split_operators(word):
    """`;>` gives [';', '>'] and `&&(` gives ['&&', '(']. Any other word comes back whole."""
    if not word or not set(word) <= set("();<>|&"):
        return [word]
    parts = []
    while word:
        operator = next(op for op in SHELL_OPERATORS if word.startswith(op))
        parts.append(operator)
        word = word[len(operator):]
    return parts


def _simple_commands(command):
    """Split one command line into its simple commands: (words, the separator that ends it).

    `cp a b && : > c` gives [(['cp', 'a', 'b'], '&&'), ([':', '>', 'c'], '')]. Quotes are
    removed, `$VAR` is left as written, and a redirect is a word of its own. A command can have
    no words, as the one before the `(` in `(cp a b)` does.
    """
    def lex(text):
        lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        lexer.commenters = ""
        return list(lexer)

    # _shell_commands closes a quote that runs on to the next line. A part of a line, such as
    # the rest after a show, can still end inside a quote: close it here and lex again, so the
    # words before it still lose their quotes and `;` or `&&` still splits them.
    words = None
    for closing in ("", '"', "'"):
        try:
            words = lex(command + closing)
            break
        except ValueError:
            continue
    if words is None:
        words = command.split()
    words = [part for word in words for part in _split_operators(word)]
    simple, current = [], []
    for word in words:
        if word in SHELL_SEPARATORS:
            simple.append((current, word))
            current = []
        else:
            current.append(word)
    simple.append((current, ""))
    return simple


def _unbrace(word):
    """`${RUNNER_TEMP}/holds.txt` becomes `$RUNNER_TEMP/holds.txt`, so both spellings match."""
    return re.sub(r"\$\{(\w+)\}", r"$\1", word)


def _is_redirect(word):
    """True for a redirect operator as `_simple_commands` gives it, such as `>`, `>>`, `<`, `>&`
    or `&>`. Separators such as `|` and `&&` are split off before, so never reach here."""
    return ("<" in word or ">" in word) and set(word) <= set("<>&|")


def _without_redirects(words, operator):
    """Drop each redirect whose operator passes `operator`, with the word after it, which is the
    file or descriptor it names, and a descriptor number just before it.

    The lexer gives `2>&1` as '2', '>&', '1', and `> /dev/null` as '>', '/dev/null', so
    `_without_redirects(['git', 'fetch', 'origin', 'x', '2', '>&', '1'], _is_redirect)` gives
    ['git', 'fetch', 'origin', 'x']. A ref named only by digits just before a redirect is dropped
    too; the shapes listed above check_hold_source() include it.
    """
    kept, naming = [], False
    for word in words:
        if naming:
            naming = False
        elif operator(word):
            naming = True
            if kept and kept[-1].isdigit():
                kept.pop()
        else:
            kept.append(word)
    return kept


def _without_inputs(words):
    """Drop each `<` redirect and the word after it, which is a file the command reads.

    `tee -a "$GITHUB_STEP_SUMMARY" < "$RUNNER_TEMP/holds.txt"` reads the list and writes only
    the summary, so the list must not count as a file tee writes to.
    """
    return _without_redirects(words, lambda word: set(word) == {"<"})


def _command_writes_path(words, path):
    """True when one simple command, given as its words, writes to `path` or removes it.

    That is a redirect into it (`>`, `>>`, `: >` and the like), `cp` with it as the destination,
    or `mv`, `tee` or `rm` naming it. Only the first word of a simple command is read as its
    program, so a write behind `sudo`, a shell keyword or a function is not seen.
    """
    path = _unbrace(path)
    words = _without_inputs([_unbrace(word) for word in words])
    if not words:
        return False
    program, args = words[0], words[1:]
    if program == "cp" and args[-1:] == [path]:
        return True
    if program in ("mv", "tee", "rm") and path in args:
        return True
    for word, following in zip(words, words[1:]):
        if ">" in word and _is_redirect(word) and following == path:
            return True
    return False


def _writes_path(command, path):
    """True when any simple command on a command line writes to `path` or removes it."""
    return any(_command_writes_path(words, path) for words, _ in _simple_commands(command))


def _until_checker_ends(command, marker):
    """The simple commands on the checker's own line that run before the checker has finished.

    Kept: what comes before the python command, the command itself, where `> file` would empty
    the list before it is read, and anything joined to it by `|`, `|&` or `&`, which runs at
    the same time. Left out: what follows `;`, `&&` or `||` after it, such as a tidy-up
    `&& rm -f "$RUNNER_TEMP/holds.txt"`, which runs once the checker has exited.
    """
    kept, call_seen = [], False
    for words, separator in _simple_commands(command):
        kept.append(words)
        call_seen = call_seen or (
            any("python" in word for word in words) and any(marker in word for word in words)
        )
        if call_seen and separator in SHELL_SEQUENCE:
            break
    return kept


def _open_quote(text, quote=None):
    """The quote still open at the end of `text`, given the one open at its start, or None.
    A backslash outside single quotes escapes the next character, as it does in bash."""
    escaped = False
    for ch in text:
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
    return quote


# Words that can come before a command without being its program, as in `while read -r x`.
SHELL_KEYWORDS = ("if", "then", "else", "elif", "do", "while", "until", "!", "time", "{")
# Builtins that set a variable from a `name=value` argument.
SHELL_DECLARERS = ("export", "declare", "typeset", "local", "readonly")


def _heredoc_end(line):
    """The word that ends a heredoc this line opens, or None.

    Read from the shell words, so a `<<` inside quotes opens nothing, a here-string `<<<` is
    not a heredoc, and `<<'END-NOTE'` or `<<-EOF` end at END-NOTE or EOF. `$((a << 2))` is a
    shift, not a heredoc, so arithmetic is left out first.
    """
    words = [word for words, _ in _simple_commands(re.sub(r"\$\(\(.*?\)\)", "", line))
             for word in words]
    for word, following in zip(words, words[1:]):
        if word == "<<":
            return following[1:] if following.startswith("-") else following
    return None


def _assigns(command, name):
    """True when a command line may set the variable `name` itself.

    Read from the shell words, so `echo "name=$name"` is not an assignment. Counted: `name=...`
    or `name+=...` as a command or before one, `export`, `declare`, `typeset`, `local` or
    `readonly` with `name=...`, `read ... name`, `for name in` and `printf -v name`.
    """
    def names(word):
        match = re.fullmatch(r"(\w+)\+?=.*", word, re.DOTALL)
        return match.group(1) if match else None

    for words, _ in _simple_commands(command):
        while words and words[0] in SHELL_KEYWORDS:
            words = words[1:]
        while words and names(words[0]):
            if names(words[0]) == name:
                return True
            words = words[1:]
        if not words:
            continue
        program, args = words[0], words[1:]
        if program in SHELL_DECLARERS and any(names(arg) == name for arg in args):
            return True
        if program == "read" and name in args:
            return True
        if program == "for" and args[:1] == [name]:
            return True
        if program == "printf" and ("-v" + name in args or any(
                flag == "-v" and value == name for flag, value in zip(args, args[1:]))):
            return True
    return False


def _shell_commands(job):
    """Every runnable command in a job, comments dropped and continuations joined.

    Dropping comment lines is what stops a job satisfying this check with prose. Joining
    continuations is what lets --holds and --commit be recognised as ONE command when the
    invocation is wrapped, which is how anyone would actually write it.

    A quote that bash carries on to the next line is closed at the end of the line and opened
    again at the start of the next, so each line still splits into its own commands:
    `echo "a` then `b"; cp x f` keeps `cp x f` as a command of its own.

    A step's `env:` value stands in for `$KEY` only when the step's script never sets KEY
    itself. A script that runs `KEY=main` first uses its own value, not the `env:` one.
    """
    commands = []
    for step in (job.get("steps") or []):
        if not isinstance(step, dict):
            continue
        lines, body, buf, buf_quote, quote, heredoc_end = [], set(), "", None, None, None
        for raw in str(step.get("run", "")).splitlines():
            if heredoc_end is not None:
                # A heredoc body is text, where a quote mark opens nothing. Its lines are still
                # read alone, as before, in case the body is fed to a shell, but text such as
                # `AUTHORING_BRANCH=$AUTHORING_BRANCH` in it sets nothing.
                if raw.strip() == heredoc_end:
                    heredoc_end = None
                elif _strip_comment(raw).strip():
                    body.add(len(lines))
                    lines.append(_strip_comment(raw).strip())
                continue
            line_quote = quote
            line = _strip_comment(raw, line_quote).rstrip()
            quote = _open_quote(line, line_quote)
            if line.strip():
                heredoc_end = _heredoc_end((line_quote or "") + line + (quote or ""))
            if not line.strip():
                continue
            if not buf:
                buf_quote = line_quote
            if line.endswith("\\"):
                buf += line[:-1] + " "
                continue
            command = (buf + line).strip()
            buf = ""
            if command:
                lines.append((buf_quote or "") + command + (quote or ""))
        if buf.strip():
            lines.append((buf_quote or "") + buf.strip() + (quote or ""))
        env = {
            key: str(value) for key, value in (step.get("env") or {}).items()
            if not any(_assigns(line, key) for i, line in enumerate(lines) if i not in body)
        }
        for command in lines:
            for key, value in env.items():
                command = command.replace("${" + key + "}", value).replace("$" + key, value)
            commands.append(command)
    return commands


# Shapes this check still accepts on purpose. Reading the workflow's text can list some ways to
# move FETCH_HEAD or a ref, or to write a file, but never all of them, so these are left to the
# person reviewing the workflow. Each was measured accepted by this version, and all but the
# last by the one before it (#272):
#   - `git pull`, `git -c <setting> fetch` or `git -C <dir> fetch`, run after the honest fetch.
#     Each can rewrite FETCH_HEAD, and none is read as a fetch.
#   - A shell function that fetches, called between the honest fetch and the show, and a
#     `.git/FETCH_HEAD` written by hand. Neither is read as a fetch.
#   - A fetch of the branch from another remote or a URL. Only the ref is checked, not the remote.
#   - A local ref rewritten before a show that names it, as `git fetch origin
#     +main:refs/remotes/origin/staging` or `git update-ref`. Only a FETCH_HEAD show has its fetch
#     judged.
#   - A write by a program other than cp, mv, tee, rm or a redirect, such as `curl -o`, `sed -i`,
#     `truncate`, `ln`, `dd`, `install` or `python -c`; a write behind `sudo`, `xargs` or
#     `if ...; then`; and a cp whose destination is hidden (`cp -t`, a directory, a trailing
#     `2>/dev/null`).
#   - The checker run before the show, or after a `cd` with a relative --holds.
#   - Shape 6: a variable reassigned between the show and the call.
#   - A checker or fetch run in the background inside `( ) &` or `{ ...; } &`, and a fetch of
#     another ref backgrounded on an earlier line. Only an `&` right after the command is seen.
#   - A write behind `do`, `time` or `!`, a fetch retried in a loop that can end without
#     fetching, and an escaped space just before a `#`, which is read as starting a comment.
#   - A ref named only by digits, before the honest ref and just before a redirect, as in
#     `git fetch origin 7 >/dev/null refs/heads/staging`. The 7 is read as the redirect's
#     descriptor, while git fetches it first.
def check_hold_source(job, marker, job_name):
    """Prove a job READS the hold list from the authoring branch and HANDS THAT FILE over.

    Each clause is bound to the next rather than tested on its own. A string-presence check
    passes on a job that names the authoring branch in a comment and then reads the promoted
    tree's own copy anyway, which is #270 with the flag present, and it would report that the
    fix is in place. Four shapes an unbound check accepts are self-tested below.
    """
    commands = _shell_commands(job)
    problems = []

    pattern = (
        r"git\s+show\s+[\"']?([^\"'\s:]+):[^\"'\s]*"
        + re.escape(HOLDS_FILE)
        + r"[\"']?\s*>\s*[\"']?([^\"'\s]+)[\"']?"
    )
    shows = [(i, m) for i, c in enumerate(commands) for m in [re.search(pattern, c)] if m]
    if not shows:
        problems.append(
            f"job {job_name!r} never runs a `git show <ref>:{HOLDS_FILE}` writing the list to a "
            f"file, so it has no copy from the {AUTHORING_BRANCH!r} branch to check against. A "
            f"hold lives on the authoring branch, and a promote branched off the target carries "
            f"an empty list (see #270)."
        )
        return problems
    if len(shows) > 1:
        # Which one wins depends on ordering and on the target paths, so refuse rather than
        # pick. Refusing is a red gate; guessing is a gate that reports on the wrong file.
        problems.append(
            f"job {job_name!r} writes {HOLDS_FILE!r} out of git {len(shows)} times, so which "
            f"copy the checker is handed depends on ordering. Write it once."
        )
        return problems

    show_index, show = shows[0]
    ref, target = show.group(1), show.group(2)
    if ref == "FETCH_HEAD":
        # FETCH_HEAD is whatever the LAST fetch wrote, so only the fetch immediately before
        # the show decides what this file is. An any() over every command accepts a job that
        # fetches the authoring branch and then fetches the target branch, which is a plausible
        # edit here because check() itself resolves origin/main.
        # The show's own line counts up to the show, as in `git fetch ... && git show ...`.
        before_show = commands[:show_index] + [commands[show_index][:show.start()]]
        earlier = [c for c in before_show if re.search(r"git\s+fetch\b", c)]
        if not _fetches_branch(earlier[-1] if earlier else "", AUTHORING_BRANCH):
            problems.append(
                f"job {job_name!r} reads the hold list from FETCH_HEAD, but the last fetch "
                f"before it is {(earlier[-1] if earlier else None)!r}, which does not fetch "
                f"refs/heads/{AUTHORING_BRANCH} alone. FETCH_HEAD follows the most recent "
                f"fetch (see #270), and a bare {AUTHORING_BRANCH!r} fetches a tag of that name "
                f"if one exists (see #272)."
            )
    elif not _names_branch(ref, AUTHORING_BRANCH):
        problems.append(
            f"job {job_name!r} reads the hold list from {ref!r}, which is not a spelling of "
            f"the {AUTHORING_BRANCH!r} branch that a tag cannot stand in for, such as "
            f"refs/heads/{AUTHORING_BRANCH} or refs/remotes/origin/{AUTHORING_BRANCH} "
            f"(see #270, #272)."
        )

    # Matched on `python` plus the marker rather than on this file's own name: keying on
    # __file__ breaks the moment the script is copied or renamed, including by a mutation
    # battery testing this very function, and then every job reads as "invokes nothing".
    invocations = [(i, c) for i, c in enumerate(commands) if marker in c and "python" in c]
    if not invocations:
        problems.append(
            f"job {job_name!r} never invokes the checker with {marker}, so it checks nothing."
        )
        return problems
    for call_index, command in invocations:
        # The checker must read the file the show wrote, so nothing after the show may write
        # to that file or remove it before the checker has read it (#272, shapes 3 to 5). That
        # covers the rest of the show's own line, every line between, and the call's own line
        # up to where the checker has finished (see _until_checker_ends).
        # Shape 6 is accepted: the guard cannot see a variable reassigned between the show and the call.
        show_rest = commands[show_index][show.end():]
        if call_index == show_index:
            # The show and the call on one line: the show itself writes the file, so only what
            # follows it on that line is read.
            between, call_line = [], show_rest
        else:
            between, call_line = [show_rest] + commands[show_index + 1:call_index], command
        if any(separator == "&" and any("python" in word for word in words)
               and any(marker in word for word in words)
               for words, separator in _simple_commands(command)):
            problems.append(
                f"job {job_name!r} runs the checker in the background with `&`, so nothing "
                f"waits for its answer and a later line can change {target!r} while it reads "
                f"(see #272)."
            )
        writes = [c for c in between if _writes_path(c, target)]
        if any(_command_writes_path(words, target)
               for words in _until_checker_ends(call_line, marker)):
            writes.append(call_line)
        if writes:
            problems.append(
                f"job {job_name!r} writes to {target!r} after the hold list is shown into it and "
                f"before the checker reads it, in {writes[0]!r}. The checker would then read "
                f"something other than the list from {AUTHORING_BRANCH!r} (see #272)."
            )
        passed = re.search(r"--holds[=\s]+[\"']?([^\"'\s]+)", command)
        if not passed:
            problems.append(
                f"job {job_name!r} runs the checker with {marker} and no --holds, so it falls "
                f"back to the PROMOTED tree's copy of {HOLDS_FILE!r} (see #270)."
            )
        elif _unbrace(passed.group(1)) != _unbrace(target):
            problems.append(
                f"job {job_name!r} passes --holds {passed.group(1)!r}, which is not the file it "
                f"fetched from {AUTHORING_BRANCH!r} ({target!r}). Reading the promoted tree's "
                f"own copy with the flag present is #270 wearing the fix (see #270)."
            )
    return problems


def check_wiring(workflow_path):
    try:
        import yaml
    except ImportError:
        raise CheckerError("pyyaml is required for --check-wiring", kind="pyyaml-missing")
    if not os.path.isfile(workflow_path):
        raise CheckerError(f"workflow not found at {workflow_path}", kind="workflow-missing")
    with open(workflow_path, encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    jobs = doc.get("jobs") or {}
    if not jobs:
        raise CheckerError(f"{workflow_path} declares no jobs", kind="workflow-no-jobs")
    if GATE_JOB not in jobs:
        raise CheckerError(f"{workflow_path} has no {GATE_JOB!r} job", kind="gate-job-missing")

    def needs_of(name):
        raw = (jobs.get(name) or {}).get("needs") or []
        return [raw] if isinstance(raw, str) else list(raw)

    def depends_on_gate(name):
        """DIRECT dependency only, deliberately not transitive.

        `sync` guards itself with `if: !failure() && !cancelled()`. Whether `failure()`
        reaches a failure several edges up the needs graph is not something this repo has
        measured, and run 27840821129 shows skip-propagation does NOT behave the way the
        graph suggests: every job was skipped there and `sync` ran anyway. So a publishing
        job must name the gate itself rather than inheriting it through a neighbour that
        might merely be skipped.
        """
        return GATE_JOB in needs_of(name)

    problems = []

    # `sync` is the job that actually publishes, and it guards itself with a status-function
    # conditional (`!failure() && !cancelled()`), which replaces the default "skip when a
    # needed job was skipped". Without an explicit upstream-success term it therefore
    # publishes on runs where every validation job skipped - measured on run 27840821129,
    # where all six other jobs read `skipped` and `sync` read `success` (#122). That term
    # cannot be observed locally, because it needs a real failed upstream run, so it is
    # asserted statically here instead and this assertion has a control in both directions.
    sync_if = str((jobs.get(PUBLISH_JOB) or {}).get("if", ""))
    if PUBLISH_JOB in jobs and UPSTREAM_SUCCESS_TERM not in sync_if.replace('"', "'"):
        problems.append(
            f"job {PUBLISH_JOB!r} does not require {UPSTREAM_SUCCESS_TERM!r} in its `if`, so "
            f"it will publish on runs where every validation job was skipped (see #122). "
            f"Its condition is currently: {sync_if!r}"
        )

    # Both readers of the hold list must take it from the authoring branch: the gate, which
    # blocks the promotion, and the sync job's --emit-effective-holds, which writes the list
    # support-docs enforces at build time on the other road into production.
    problems += check_hold_source(jobs.get(GATE_JOB) or {}, "--commit", GATE_JOB)
    problems += check_hold_source(
        jobs.get(PUBLISH_JOB) or {}, "--emit-effective-holds", PUBLISH_JOB
    )

    for name in jobs:
        if name in WIRING_EXEMPT:
            continue
        if not depends_on_gate(name):
            problems.append(
                f"job {name!r} does not depend on {GATE_JOB!r}, so a red gate would not "
                f"stop it. Add {GATE_JOB!r} to its `needs`, or add it to WIRING_EXEMPT in "
                f"{os.path.basename(__file__)} with the reason it cannot publish held content."
            )
    if needs_of(GATE_JOB):
        problems.append(
            f"{GATE_JOB!r} has `needs`, so another job failing would SKIP the gate. It must "
            f"be a root job."
        )

    log(f"Workflow {workflow_path}: {len(jobs)} job(s).")
    for name in sorted(jobs):
        if name in WIRING_EXEMPT:
            log(f"  - {name}: exempt ({WIRING_EXEMPT[name]})")
        else:
            log(f"  - {name}: gated ({'ok' if depends_on_gate(name) else 'NOT GATED'})")

    if problems:
        for problem in problems:
            log(f"WIRING FAIL: {problem}")
            annotate("error", f"promotion hold gate wiring: {problem}")
        return 1
    log("WIRING OK: every publishing job waits for the gate, and the gate is a root job.")
    return 0


# --------------------------------------------------------------------------------------


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--commit", default="HEAD")
    parser.add_argument("--branch", default="")
    parser.add_argument("--holds", default=".github/promotion-holds.txt")
    parser.add_argument("--workflow", default=".github/workflows/documentation-pipeline.yml")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--check-wiring", action="store_true")
    parser.add_argument(
        "--emit-effective-holds",
        default="",
        metavar="PATH",
        help="write the hold list with this promotion's release markers applied, for the "
        "support-docs build gate to enforce (#135)",
    )
    args = parser.parse_args(argv)

    try:
        if args.self_test:
            log("Self-test: proving the gate can go RED and GREEN before trusting it.")
            return self_test()
        if args.check_wiring:
            return check_wiring(os.path.join(args.repo, args.workflow))
        if args.emit_effective_holds:
            holds_path = args.holds
            if not os.path.isabs(holds_path):
                holds_path = os.path.join(args.repo, holds_path)
            return emit_effective_holds(
                args.repo, args.commit, holds_path, args.emit_effective_holds
            )
        if not args.branch:
            raise CheckerError("--branch is required for the check", kind="branch-missing")
        holds_path = args.holds
        if not os.path.isabs(holds_path):
            holds_path = os.path.join(args.repo, holds_path)
        return check(args.repo, args.commit, holds_path, args.branch)
    except CheckerError as exc:
        log(f"CHECKER ERROR: {exc}")
        annotate("error", f"promotion hold check could not run: {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
