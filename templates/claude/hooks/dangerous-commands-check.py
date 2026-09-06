#!/usr/bin/env python3
"""Claude Code PreToolUse hook: guard destructive and concurrency-unsafe shell commands.

Generated from .github source by ai-sync.ps1 — do not edit here; edit the
template under .github/templates/claude/hooks/ and re-run the sync.

Reads Claude's hook payload on stdin: {"tool_name": "...", "tool_input": {...}}.

Two tiers:

  DENY_PATTERNS   — tree-wide git operations. The workspace runs several Claude
                    chats against ONE checkout per repo, and git's working tree
                    and index (.git/index) are shared process-wide. A tree-wide
                    add/commit/stash/restore in one chat silently swallows or
                    destroys another chat's in-flight edits. These are refused
                    outright, not merely confirmed.

  DANGEROUS_PATTERNS — genuinely destructive but sometimes intended; prompt.

Escape hatch: append the marker `# sole-owner` to a command when you have
verified no other chat is live in that repo (e.g. the refresh-staging full
sync). The marker disables the DENY tier for that one command only.
"""
import json
import re
import sys

SOLE_OWNER_MARKER = "# sole-owner"

# --- Tier 1: concurrency-unsafe, refused ------------------------------------
# Each entry: (regex, short reason, suggested replacement)
DENY_PATTERNS = [
    (r'\bgit\s+(?:-C\s+\S+\s+)?add\s+(?:-A\b|--all\b|\.(?:\s|$))',
     "tree-wide 'git add' stages every dirty file in the repo, including other chats' work",
     "git add -- <explicit paths>"),
    (r'\bgit\s+(?:-C\s+\S+\s+)?commit\b(?=[^\n]*?(?:\s-a\b|\s--all\b))',
     "'git commit -a' commits every tracked modification in the tree",
     'git commit -m "..." -- <explicit paths>'),
    (r'\bgit\s+(?:-C\s+\S+\s+)?stash\b(?!\s+(?:list|show))',
     "'git stash' removes ALL uncommitted work in the tree, including another chat's",
     "commit your own paths instead: git commit -m \"wip\" -- <paths>"),
    (r'\bgit\s+(?:-C\s+\S+\s+)?checkout\s+(?:--\s+)?\.(?:\s|$)',
     "'git checkout .' discards every uncommitted change in the tree",
     "git checkout -- <explicit paths>"),
    (r'\bgit\s+(?:-C\s+\S+\s+)?restore\s+(?:--\s+)?\.(?:\s|$)',
     "'git restore .' discards every uncommitted change in the tree",
     "git restore -- <explicit paths>"),
    (r'\bgit\s+(?:-C\s+\S+\s+)?reset\s+--hard\b',
     "'git reset --hard' destroys every uncommitted change in the tree",
     "revert only your own paths: git checkout -- <paths>"),
    (r'\bgit\s+(?:-C\s+\S+\s+)?clean\s+-[a-z]*f',
     "'git clean -f' deletes untracked files, including another chat's new files",
     "delete the specific files you created"),
]


_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1")
_ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
_WRAPPERS = {"sudo", "env", "time", "nohup", "command", "cmd", "cmd.exe", "/c", "call", "start"}
_COMMIT = re.compile(r'\bgit\s+(?:-C\s+\S+\s+)?commit\b')


def strip_heredocs(command):
    """Drop heredoc BODIES — data being written somewhere, not commands to run."""
    lines = command.splitlines()
    out, i = [], 0
    while i < len(lines):
        out.append(lines[i])
        m = _HEREDOC.search(lines[i])
        i += 1
        if not m:
            continue
        tag = m.group(2)
        while i < len(lines) and lines[i].strip() != tag:
            i += 1
        i += 1
    return "\n".join(out)


def split_commands(text):
    """Simple commands, splitting on separators OUTSIDE quotes. A `;`, `&&` or
    newline inside a commit message must not split the command carrying it."""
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
    """True when this simple command's command word is git."""
    toks = segment.strip().split()
    k = 0
    while k < len(toks) and (_ASSIGN.match(toks[k]) or toks[k].lower() in _WRAPPERS):
        k += 1
    if k >= len(toks):
        return False
    head = toks[k].strip("\"'").replace("\\", "/").rsplit("/", 1)[-1].lower()
    return head in ("git", "git.exe")


def blank_quoted(text):
    """`text` with the contents of quoted spans replaced by spaces, same length.
    Lets a search for shell syntax ignore anything inside a commit message —
    `-m "fix: a -- b"` must not read as a pathspec separator."""
    out, quote, i, n = [], None, 0, len(text)
    while i < n:
        c = text[i]
        if quote:
            if c == "\\" and quote == '"' and i + 1 < n:
                out.append("  ")
                i += 2
                continue
            out.append(c if c == quote else " ")
            if c == quote:
                quote = None
            i += 1
            continue
        if c in "'\"":
            quote = c
        out.append(c)
        i += 1
    return "".join(out)


def missing_pathspec(command):
    """True when a `git commit` invocation carries no `--` pathspec separator.

    Path-scoped commits are mandatory here: `git commit -- <paths>` reads those
    paths straight from the working tree and bypasses the shared index, so a
    file another chat happened to `git add` cannot ride along.

    Judged per simple command, and the search for `--` must be able to cross
    newlines: a commit message with a body (a `Feature:` trailer, for one) puts
    the pathspec several lines after the `commit` token, and the original
    `[^\\n]*?` could not reach it — so every well-formed multi-line commit was
    refused as unscoped.
    """
    for seg in split_commands(strip_heredocs(command)):
        if not invokes_git(seg):
            continue
        m = _COMMIT.search(seg)
        if not m:
            continue
        # Match on the raw text (quoted paths must still parse), but look for
        # the pathspec separator in the blanked view, so a `--` inside the
        # message body is not mistaken for one. blank_quoted preserves length,
        # so the match offset stays valid.
        if not re.search(r'\s--\s', blank_quoted(seg)[m.end():]):
            return True
    return False


# --- Tier 2: destructive, confirm -------------------------------------------
DANGEROUS_PATTERNS = [
    r'\brm\s+(-rf?|-fr|--recursive)',
    r'\bgit\s+push\s+.*--force',
    r'\bgit\s+push\s+-f\b',
    r'\bdrop\s+(table|database)\b',
    r'\btruncate\s+table\b',
    r'\bDELETE\s+FROM\b(?!.*\bWHERE\b)',
    r'--no-verify\b',
    r'\bformat\s+[a-z]:',
    r'\bbench\s+drop-site\b',
    r'\bbench\s+destroy-all-sessions\b',
    r'\bbench\s+.*--force\s+restore\b',
    r'\bRemove-Item\b.*-Recurse.*-Force',
]


def emit(decision, reason):
    json.dump({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }, sys.stdout)
    sys.exit(0)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # malformed input -> don't block

    tool_name = data.get("tool_name", data.get("toolName", ""))
    if tool_name not in ("Bash", "PowerShell", "run_in_terminal", "execute_command"):
        sys.exit(0)

    tool_input = data.get("tool_input", data.get("toolInput", {}))
    command = tool_input.get("command", "")

    if SOLE_OWNER_MARKER not in command:
        for pattern, reason, suggestion in DENY_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                emit("deny", (
                    f"CONCURRENCY-UNSAFE GIT COMMAND: {reason}. "
                    f"Several chats share one checkout per repo, so tree-wide git "
                    f"operations are not safe here. Use: {suggestion}. "
                    f"If you have verified you are the only live chat in this repo, "
                    f"re-run the command with a trailing '{SOLE_OWNER_MARKER}' marker."
                ))

        if missing_pathspec(command):
            emit("deny", (
                "UNSCOPED COMMIT: 'git commit' without a '--' pathspec commits whatever "
                "is in the shared index, which another chat may have staged. "
                'Use: git commit -m "..." -- <explicit paths>. '
                f"If you are the only live chat in this repo, append '{SOLE_OWNER_MARKER}'."
            ))

    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, command, re.IGNORECASE):
            emit("ask", (
                f"Potentially destructive command (matches /{pattern}/). "
                "Confirm before running. Remember: code reaches servers via "
                "git push -> pull, never by editing files on the server."
            ))

    sys.exit(0)


def self_test():
    checks = []

    def check(name, cond):
        checks.append((name, bool(cond)))

    one_line = 'git -C apps/jarz_pos commit -m "fix: x" -- a.py'
    multi = ('git -C apps/jarz_pos commit -m "fix: x\n\nFeature: my-topic\n\n'
             'Co-Authored-By: Someone <x@y.z>" -- a.py b.py')

    check("single-line pathspec commit passes", not missing_pathspec(one_line))
    check("multi-line message with a pathspec passes", not missing_pathspec(multi))
    check("multi-line message without a pathspec is caught", missing_pathspec(
        'git -C apps/jarz_pos commit -m "fix: x\n\nFeature: my-topic"'))
    check("bare commit is caught", missing_pathspec("git commit -m 'x'"))
    check("commit -a is caught as unscoped too", missing_pathspec("git commit -am 'x'"))
    check("non-commit git is ignored", not missing_pathspec("git -C apps/jarz_pos push origin main"))
    check("no git at all is ignored", not missing_pathspec("ls -la"))
    check("commit mentioned in an echo is not a commit", not missing_pathspec(
        'echo "run git commit -m x later"'))
    check("commit inside a heredoc body is not a commit", not missing_pathspec(
        "cat > n.md <<'EOF'\ngit commit -m 'x'\nEOF"))
    check("a real unscoped commit after a heredoc is caught", missing_pathspec(
        "cat > n.md <<'EOF'\nhi\nEOF\ngit -C apps/jarz_pos commit -m 'x'"))
    check("scoped commit followed by push passes", not missing_pathspec(multi + " && git push"))
    check("-- inside the message does not count as a pathspec", missing_pathspec(
        'git -C apps/jarz_pos commit -m "fix: a -- b"'))

    # The tier-1 patterns must keep working.
    check("git add -A still denied", any(
        re.search(p, "git add -A", re.IGNORECASE) for p, _, _ in DENY_PATTERNS))
    check("git stash still denied", any(
        re.search(p, "git stash", re.IGNORECASE) for p, _, _ in DENY_PATTERNS))
    check("git stash list still allowed", not any(
        re.search(p, "git stash list", re.IGNORECASE) for p, _, _ in DENY_PATTERNS))

    failed = [n for n, ok in checks if not ok]
    for name, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + name)
    print("%d/%d checks passed" % (len(checks) - len(failed), len(checks)))
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    main()
