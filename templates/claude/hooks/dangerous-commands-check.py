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


def missing_pathspec(command):
    """True when a `git commit` invocation carries no `--` pathspec separator.

    Path-scoped commits are mandatory here: `git commit -- <paths>` reads those
    paths straight from the working tree and bypasses the shared index, so a
    file another chat happened to `git add` cannot ride along.
    """
    if not re.search(r'\bgit\s+(?:-C\s+\S+\s+)?commit\b', command):
        return False
    if re.search(r'\bgit\s+(?:-C\s+\S+\s+)?commit\b[^\n]*?\s--\s', command):
        return False
    return True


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


if __name__ == "__main__":
    main()
