#!/usr/bin/env python3
"""Hook: Block dangerous terminal commands unless user confirms."""
import json
import sys
import re

DANGEROUS_PATTERNS = [
    r'\brm\s+(-rf?|--recursive)',
    r'\bgit\s+push\s+--force',
    r'\bgit\s+reset\s+--hard',
    r'\bdrop\s+(table|database)',
    r'\btruncate\s+table',
    r'\bDELETE\s+FROM\b.*(?!WHERE)',
    r'\b--no-verify\b',
    r'\bformat\s+[a-z]:',
    r'\bbench\s+drop-site\b',
    r'\bbench\s+destroy-all-sessions\b',
    r'\bbench\s+--force\s+restore\b',
]

def main():
    data = json.load(sys.stdin)
    tool_name = data.get("toolName", "")

    # Only check terminal/execute tools
    if tool_name not in ("run_in_terminal", "execute_command", "run_terminal_command"):
        json.dump({"decision": "allow"}, sys.stdout)
        return

    tool_input = data.get("toolInput", {})
    command = tool_input.get("command", "")

    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, command, re.IGNORECASE):
            json.dump({
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": f"Potentially dangerous command detected: matches '{pattern}'. Please confirm."
                }
            }, sys.stdout)
            return

    json.dump({"decision": "allow"}, sys.stdout)

if __name__ == "__main__":
    main()
