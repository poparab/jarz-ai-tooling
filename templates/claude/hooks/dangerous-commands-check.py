#!/usr/bin/env python3
"""Claude Code PreToolUse hook: prompt before running dangerous shell commands.

Generated from .github source by ai-sync.ps1 — do not edit here; edit the
template under .github/templates/claude/hooks/ and re-run the sync.

Reads Claude's hook payload on stdin: {"tool_name": "...", "tool_input": {...}}.
Emits an "ask" PermissionDecision when a command matches a dangerous pattern;
otherwise stays silent (exit 0 = allow).
"""
import json
import re
import sys

DANGEROUS_PATTERNS = [
    r'\brm\s+(-rf?|-fr|--recursive)',
    r'\bgit\s+push\s+.*--force',
    r'\bgit\s+push\s+-f\b',
    r'\bgit\s+reset\s+--hard',
    r'\bgit\s+clean\s+-[a-z]*f',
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

    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, command, re.IGNORECASE):
            json.dump({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": (
                        f"Potentially destructive command (matches /{pattern}/). "
                        "Confirm before running. Remember: code reaches servers via "
                        "git push -> pull, never by editing files on the server."
                    ),
                }
            }, sys.stdout)
            sys.exit(0)

    sys.exit(0)


if __name__ == "__main__":
    main()
