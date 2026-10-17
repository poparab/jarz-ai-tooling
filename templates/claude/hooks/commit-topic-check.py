#!/usr/bin/env python3
"""Claude Code PreToolUse hook: every commit must name its topic.

Generated from .github source by ai-sync.ps1 — do not edit here; edit the
template under .github/templates/claude/hooks/ and re-run the sync.

WHY THIS EXISTS
---------------
CLAUDE.md has asked for a `Feature: <slug>` trailer on every commit since the
cross-repo rules were written, and nothing enforced it, so `main` is a flat
list of commits from several chats with no way to tell which belong together.
That costs twice:

  * A cross-repo revert is unfindable. `git log --grep` only works if the
    trailer is actually there, and a backend API plus its Flutter client plus
    its Woo counterpart are three commits in three repos.
  * The release chat cannot enumerate topics. "Deploy what's ready" degrades
    to "deploy every commit since the last deploy", which is exactly how one
    topic's deploy ends up shipping three chats' work.

dangerous-commands-check.py already forces the pathspec form
(`git commit -m "..." -- <paths>`), which keeps another chat's staged file out
of your commit. This adds the other half: the commit says which topic it is.

The decision is DENY rather than ask, on purpose. A missing trailer is not
destructive, so interrupting the user for it would be noise; the denial text
carries the corrected command, Claude reads it and retries. One wasted call,
no human in the loop.

Only commits in the four workspace repos are checked — a commit in some other
repo on this machine is none of this hook's business. A `-F file` message is
read from disk and judged like `-m`. A message this hook cannot read (a missing
`-F` file, a bare `--amend` that reuses the old message, an editor commit) is
allowed: it fails open rather than guessing.

The trailer must sit in the message's LAST paragraph. git only parses the final
paragraph as trailers, so a blank line between `Feature:` and a following
`Co-Authored-By:` hides the topic from `git log --format=%(trailers)` and from
anything that reads trailers properly — three mobile commits shipped that way
on 2026-10-17 (94f1931, 97078e0, b139870), all through `-F`, which this hook
did not read at the time.

Escape hatch: append `# no-topic` for a commit that genuinely has no topic.

Self-check:  python commit-topic-check.py --self-test
"""
import json
import os
import re
import sys

OVERRIDE_MARKER = "# no-topic"

# Path tails that identify the workspace repos. Two segments, because
# `jarz_pos` alone is ambiguous between the backend app and the Flutter app.
REPO_TAILS = (
    "apps/jarz_pos",
    "apps/jarz_woocommerce_integration",
    "jarz_pos_mobile/jarz_pos",
    "jarz_pos_mobile/.github",
)

_GIT_COMMIT = re.compile(r"\bgit\s+(?:-C\s+(\S+)\s+)?commit\b")
_HAS_MESSAGE = re.compile(r"\bgit\s+(?:-C\s+\S+\s+)?commit\b[^\n]*?\s(?:-m|--message)(?:\s|=)")
_AMEND = re.compile(r"\bgit\s+(?:-C\s+\S+\s+)?commit\b[^\n]*?\s--amend\b")
_TRAILER = re.compile(r"^[ 	]*Feature:[ 	]*([A-Za-z0-9][A-Za-z0-9._\-]*)", re.MULTILINE)
_PLACEHOLDER = re.compile(r"^(?:slug|topic|todo|tbd|xxx|name|feature)$", re.IGNORECASE)
_MSG_FILE = re.compile(r"""\s(?:-F|--file)(?:\s+|=)(?:"([^"]+)"|'([^']+)'|(\S+))""")
_GIT_C_DIR = re.compile(r"""\bgit\s+-C\s+(?:"([^"]+)"|'([^']+)'|(\S+))""")
_BLANK_LINE = re.compile(r"\n[ \t]*\r?\n")


def _first_group(match):
    return next((g for g in match.groups() if g), "") if match else ""


def _message_file(seg, cwd=None):
    """Return the text of a `-F <file>` message, or None if it cannot be read."""
    path = _first_group(_MSG_FILE.search(seg))
    if not path or path == "-":
        return None
    candidates = [path]
    if not os.path.isabs(path):
        base = _first_group(_GIT_C_DIR.search(seg)) or cwd or ""
        candidates = [os.path.join(base, path), os.path.join(cwd or "", path)]
    for cand in candidates:
        try:
            with open(cand, encoding="utf-8-sig") as fh:
                return fh.read()
        except Exception:
            continue
    return None


def _judge_message(text):
    """Problem string for a full commit message, or None when the topic is fine."""
    paragraphs = [p for p in _BLANK_LINE.split(text.replace("\r\n", "\n").strip()) if p.strip()]
    found = _TRAILER.search(text)
    if not found:
        return "this commit carries no `Feature:` trailer"
    if _PLACEHOLDER.match(found.group(1)):
        return "the trailer's slug is the placeholder `%s`" % found.group(1)
    if not paragraphs or not _TRAILER.search(paragraphs[-1]):
        return ("the `Feature:` trailer is not in the message's last paragraph (a blank "
                "line separates it from the end), so git does not parse it as a trailer")
    return None


def _judge_inline(seg):
    """Problem string for a `-m` commit segment, or None when the topic is fine."""
    found = _TRAILER.search(seg)
    if not found:
        return "this commit carries no `Feature:` trailer"
    if _PLACEHOLDER.match(found.group(1)):
        return "the trailer's slug is the placeholder `%s`" % found.group(1)
    # The message runs to the next quote; a blank line before it means more
    # paragraphs follow the trailer, which hides it from git's trailer parser.
    rest = re.split(r"[\"']", seg[found.end():], maxsplit=1)[0].rstrip()
    if _BLANK_LINE.search(rest):
        return ("the `Feature:` trailer is not in the message's last paragraph (a blank "
                "line separates it from the end), so git does not parse it as a trailer")
    return None

# --- Is this an INVOCATION, or merely a mention? ---------------------------
# A command that writes, greps or echoes the text of a git commit is not a git
# commit. Matching the regex anywhere in the command text denies things like
#   printf '%s' '{"command":"git -C apps/jarz_pos commit -m \"x\" -- a.py"}' > t.json
# which is exactly the bug deploy-lock-guard.py had to fix when a heredoc that
# merely mentioned deploy_backend.ps1 took the deploy lock. So: strip heredoc
# bodies, split into simple commands without splitting inside quotes, and keep
# only the segments whose command word is actually `git`.
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1")
_ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
_WRAPPERS = {"sudo", "env", "time", "nohup", "command", "cmd", "cmd.exe", "/c", "call", "start"}


def strip_heredocs(command):
    """Drop heredoc BODIES. Their content is data being written somewhere, not
    commands this shell is about to run."""
    lines = command.splitlines()
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        m = _HEREDOC.search(line)
        if not m:
            continue
        tag = m.group(2)
        while i < len(lines) and lines[i].strip() != tag:
            i += 1
        i += 1  # drop the terminator line too
    return "\n".join(out)


def split_commands(text):
    """Simple commands, splitting on shell separators OUTSIDE quotes — so a `;`
    or `&&` inside a commit message never splits the command that carries it."""
    segs, buf, quote, i, n = [], [], None, 0, len(text)
    while i < n:
        c = text[i]
        if quote:
            buf.append(c)
            if c == "\\" and quote == '"' and i + 1 < n:
                buf.append(text[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in "'\"":
            quote = c
            buf.append(c)
            i += 1
            continue
        if c in ";\n|&(){}":
            segs.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    segs.append("".join(buf))
    return [s for s in segs if s.strip()]


def invokes_git(segment):
    """True when this simple command's command word is git, past any leading
    VAR=value assignments and wrappers."""
    toks = segment.strip().split()
    k = 0
    while k < len(toks) and (_ASSIGN.match(toks[k]) or toks[k].lower() in _WRAPPERS):
        k += 1
    if k >= len(toks):
        return False
    head = toks[k].strip("\"'").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return head in ("git", "git.exe")


def commit_segments(command):
    """The simple commands in `command` that really do run `git commit`."""
    return [s for s in split_commands(strip_heredocs(command))
            if invokes_git(s) and _GIT_COMMIT.search(s)]


def norm(p):
    p = str(p or "").replace("\\", "/").strip().strip('"').strip("'")
    return p.lower() if os.name == "nt" else p


def targets_workspace_repo(command, cwd=None):
    """True when this commit lands in one of the four workspace repos."""
    hay = norm(command)
    if any(tail in hay for tail in REPO_TAILS):
        return True
    here = norm(cwd)
    return bool(here) and any(tail in here for tail in REPO_TAILS)


def decide(command, cwd=None):
    """Return a PreToolUse deny payload, or None to allow. Pure."""
    if not command or OVERRIDE_MARKER in command:
        return None

    problem = None
    for seg in commit_segments(command):
        if not targets_workspace_repo(seg, cwd):
            continue
        # A message this hook cannot read is not a message it may judge: a
        # missing `-F` file, an editor commit, or a bare --amend reusing the old one.
        if _HAS_MESSAGE.search(seg):
            problem = _judge_inline(seg)
        else:
            text = _message_file(seg, cwd)
            if text is None:
                continue
            problem = _judge_message(text)
        if problem:
            break
    if problem is None:
        return None

    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "COMMIT HAS NO TOPIC: %s.\n\n"
                "Several chats commit to one `main`, so a commit that does not name "
                "its topic cannot be grouped at release time and cannot be reverted "
                "across repos. Re-run with the trailer as the last line of the "
                "message, using the same slug in every repo this topic touches:\n\n"
                "  git commit -m \"fix(pos): what changed\n\n"
                "  Feature: <short-kebab-slug>\" -- <explicit paths>\n\n"
                "The slug is yours to pick — a few words naming the piece of work "
                "(`consumable-audit`, `courier-carry-over`), not a placeholder. "
                "`/integrate` and `/release` read it back with `git log --grep`.\n\n"
                "Append `%s` if this commit genuinely belongs to no topic."
                % (problem, OVERRIDE_MARKER)
            ),
        }
    }


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool = data.get("tool_name", data.get("toolName", ""))
    if tool not in ("Bash", "PowerShell", "run_in_terminal", "execute_command"):
        sys.exit(0)
    tool_input = data.get("tool_input", data.get("toolInput", {})) or {}
    out = decide(tool_input.get("command", "") or "", data.get("cwd"))
    if out:
        json.dump(out, sys.stdout)
    sys.exit(0)


# --------------------------------------------------------------------------
# Self-test
# --------------------------------------------------------------------------
def self_test():
    checks = []

    def check(name, cond):
        checks.append((name, bool(cond)))

    def denied(cmd, cwd=None):
        return decide(cmd, cwd) is not None

    backend = 'git -C "C:/ERPNext/frappe_docker/development/frappe-bench/apps/jarz_pos" commit'
    mobile = 'git -C "C:/ERPNext/jarz_pos_mobile/jarz_pos" commit'

    # --- missing trailer is denied ---------------------------------------
    check("backend commit without a trailer", denied(backend + ' -m "fix: x" -- a.py'))
    check("mobile commit without a trailer", denied(mobile + ' -m "feat: x" -- lib/a.dart'))
    check("woo commit without a trailer", denied(
        'git -C apps/jarz_woocommerce_integration commit -m "fix: x" -- b.py'))
    check("tooling commit without a trailer", denied(
        'git -C jarz_pos_mobile/.github commit -m "docs: x" -- README.md'))
    check("short -C path is still checked", denied('git -C apps/jarz_pos commit -m "x" -- a.py'))
    check("cwd alone identifies the repo", denied(
        'git commit -m "fix: x" -- a.py', "C:/ERPNext/frappe_docker/development/frappe-bench/apps/jarz_pos"))

    # --- a real trailer passes -------------------------------------------
    good = backend + ' -m "fix(pos): thing\n\nFeature: consumable-audit" -- jarz_pos/services/x.py'
    check("trailer on its own line passes", not denied(good))
    check("trailer with a dotted slug passes", not denied(
        backend + ' -m "x\n\nFeature: b2b.pricing" -- a.py'))
    check("trailer inline before the pathspec passes", not denied(
        backend + ' -m "x\n\nFeature: my-topic" -- jarz_pos/a.py jarz_pos/b.py'))

    # --- placeholders are denied -----------------------------------------
    check("placeholder <slug> is denied", denied(backend + ' -m "x\n\nFeature: slug" -- a.py'))
    check("placeholder TODO is denied", denied(backend + ' -m "x\n\nFeature: TODO" -- a.py'))

    # --- out of scope -----------------------------------------------------
    check("commit in another repo is ignored", not denied('git -C /some/other/repo commit -m "x" -- a.py'))
    check("non-commit git is ignored", not denied('git -C apps/jarz_pos push origin main'))
    check("git log mentioning commit is ignored", not denied(
        'git -C apps/jarz_pos log --oneline -5'))
    check("empty command is ignored", not denied(""))
    check("editor commit (no -m) is allowed", not denied('git -C apps/jarz_pos commit -- a.py'))
    check("commit -F with an unreadable file is allowed", not denied(
        'git -C apps/jarz_pos commit -F no-such-msg-file.txt -- a.py'))
    check("bare --amend is allowed", not denied('git -C apps/jarz_pos commit --amend --no-edit'))
    check("override marker allows", not denied(backend + ' -m "chore: x" -- a.py ' + OVERRIDE_MARKER))

    # A trailer must start its own line: prose in the body that merely says
    # "Feature:" does not satisfy the rule.
    check("prose mentioning a trailer does not satisfy it", denied(
        backend + ' -m "fix: restore the Feature: trailer guard" -- a.py'))
    check("prose plus a real trailer passes", not denied(
        backend + ' -m "fix: restore the Feature: trailer guard'
        + "\n\n" + 'Feature: my-topic" -- a.py'))

    # --- mentions are not invocations -------------------------------------
    # The shape that denied this hook's own end-to-end test on 2026-09-06:
    # a command whose ARGUMENT contains commit text is not a commit.
    check("json payload written to a file", not denied(
        "printf '%s' '{\"tool_input\":{\"command\":\"" + backend + " -m x -- a.py\"}}' > t1.json"))
    check("echo of a commit line", not denied(
        'echo "run ' + backend + ' -m \\"fix\\" -- a.py later"'))
    check("grep for commits", not denied(
        'grep -rn "git commit -m" apps/jarz_pos/'))
    check("heredoc body mentioning a commit", not denied(
        "cat > note.md <<'EOF'\n" + backend + " -m \"fix: x\" -- a.py\nEOF"))
    check("git log --grep is not a commit", not denied(
        'git -C apps/jarz_pos log --grep "commit" --oneline'))
    check("piping a payload into a hook", not denied(
        "echo '{\"command\":\"" + backend + " -m x -- a.py\"}' | python hook.py"))
    check("real commit after && is still caught", denied(
        'git -C apps/jarz_pos fetch origin && ' + backend + ' -m "fix: x" -- a.py'))
    check("real commit after a heredoc is still caught", denied(
        "cat > note.md <<'EOF'\nhello\nEOF\n" + backend + ' -m "fix: x" -- a.py'))
    check("semicolon inside the message does not split it", not denied(
        backend + ' -m "fix: a; b\n\nFeature: my-topic" -- a.py'))
    check("&& inside the message does not split it", not denied(
        backend + ' -m "fix: a && b\n\nFeature: my-topic" -- a.py'))

    # --- the trailer must close the message -------------------------------
    coauthor = "Co-Authored-By: Claude <noreply@anthropic.com>"
    check("trailer then co-author in one block passes", not denied(
        backend + ' -m "fix: x\n\nFeature: my-topic\n' + coauthor + '" -- a.py'))
    check("blank line between trailer and co-author is denied", denied(
        backend + ' -m "fix: x\n\nFeature: my-topic\n\n' + coauthor + '" -- a.py'))
    check("trailing newline before the closing quote passes", not denied(
        backend + ' -m "fix: x\n\nFeature: my-topic\n" -- a.py'))
    check("PowerShell here-string passes", not denied(
        backend + " -m @'\nfix: x\n\nFeature: my-topic\n" + coauthor + "\n'@ -- a.py"))

    # --- -F message files are read ----------------------------------------
    import tempfile
    tmp = tempfile.mkdtemp(prefix="topic-check-")
    try:
        def msg(name, body):
            with open(os.path.join(tmp, name), "w", encoding="utf-8", newline="") as fh:
                fh.write(body)
            return os.path.join(tmp, name).replace("\\", "/")
        ok = msg("ok.txt", "fix: x\n\nbody\n\nFeature: my-topic\n" + coauthor + "\n")
        gap = msg("gap.txt", "fix: x\n\nFeature: my-topic\n\n" + coauthor + "\n")
        none = msg("none.txt", "fix: x\n\njust a body\n")
        crlf = msg("crlf.txt", "fix: x\r\n\r\nFeature: my-topic\r\n" + coauthor + "\r\n")
        rel = msg("rel.txt", "fix: x\n\nFeature: my-topic\n")
        check("-F with a good file passes", not denied(backend + ' -F "%s" -- a.py' % ok))
        check("-F with a blank line before co-author is denied", denied(backend + ' -F "%s" -- a.py' % gap))
        check("-F with no trailer is denied", denied(backend + ' -F "%s" -- a.py' % none))
        check("-F with CRLF endings passes", not denied(backend + ' -F "%s" -- a.py' % crlf))
        check("--file=path is read", denied(backend + ' --file=%s -- a.py' % gap))
        check("-F relative to a good file passes", not denied(
            'git -C apps/jarz_pos commit -F rel.txt -- a.py', tmp))
        check("-F relative resolves against cwd", denied(
            'git -C apps/jarz_pos commit -F gap.txt -- a.py', tmp))
    finally:
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)

    # --- payload shape ----------------------------------------------------
    out = decide(backend + ' -m "fix: x" -- a.py')
    check("denies with the PreToolUse deny shape",
          out["hookSpecificOutput"]["permissionDecision"] == "deny"
          and out["hookSpecificOutput"]["hookEventName"] == "PreToolUse")
    check("denial text shows the corrected form", "Feature: <short-kebab-slug>" in
          out["hookSpecificOutput"]["permissionDecisionReason"])

    failed = [n for n, ok in checks if not ok]
    for name, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + name)
    print("%d/%d checks passed" % (len(checks) - len(failed), len(checks)))
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    try:
        main()
    except Exception:
        sys.exit(0)  # fail open, always
