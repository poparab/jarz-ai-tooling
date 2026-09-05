#!/usr/bin/env python3
"""Claude Code PermissionDenied hook: record every auto-mode denial with its exact input.

Generated from .github source by ai-sync.ps1 - do not edit here; edit the template under
.github/templates/claude/hooks/ and re-run the sync.

WHY: the UI shows a denial as "Blocked by classifier" plus Claude's one-line description of
the command, never the command itself, so nobody could see WHICH shape was refused. Between
2026-08-25 and 2026-09-05 that hid 283 denials, most of them the same three command shapes
missing from the allow list. This appends one JSON line per denial to
.claude/locks/denials.jsonl so the next chat (or the owner) can read the exact command and
add the matching rule instead of guessing.

Never blocks anything, never retries anything, fails open on every error.
"""
import json
import os
import sys
import time

MAX_LEN = 4000


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    path = os.path.join(root, ".claude", "locks", "denials.jsonl")
    tool_input = data.get("tool_input") or {}
    if isinstance(tool_input, dict):
        tool_input = {k: (v[:MAX_LEN] if isinstance(v, str) else v) for k, v in tool_input.items()}
    rec = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "session": (data.get("session_id") or "")[-8:],
        "agent": data.get("agent_type"),
        "tool": data.get("tool_name"),
        "reason": data.get("reason"),
        "input": tool_input,
    }
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
