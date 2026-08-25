#!/usr/bin/env python3
"""Claude Code PreToolUse hook: detect two chats editing the same file.

Generated from .github source by ai-sync.ps1 — do not edit here; edit the
template under .github/templates/claude/hooks/ and re-run the sync.

Several Claude chats run against ONE checkout per repo. Chats in different
repos cannot collide (domain isolation guarantees it), and chats editing
different files in one repo are safe as long as commits are path-scoped
(enforced by dangerous-commands-check.py). The one genuinely unsafe case is
two chats editing the SAME file, where the second write silently clobbers the
first.

Rather than make each chat declare ownership up front — ceremony that costs
time and gets skipped — this keeps a passive ledger of path -> (session, time)
and speaks up only on a real collision:

    a DIFFERENT session touched this exact path within TTL_HOURS
    AND the path is still uncommitted

The second condition matters: once the other chat has committed its work, the
ledger entry is stale and editing is perfectly safe, so no prompt is raised.
Git is only consulted on the rare candidate-collision path, so the common case
costs one small JSON read and write.

Fails open on every error — never block editing because the ledger misbehaved.
"""
import json
import os
import subprocess
import sys
import time

TTL_HOURS = 8
EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "create_file", "replace_string_in_file")


def workspace_root():
    # <workspace>/.claude/hooks/this-file.py -> <workspace>
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def ledger_path():
    return os.path.join(workspace_root(), ".claude", "locks", "edit-ledger.json")


def norm(path):
    try:
        p = os.path.abspath(path).replace("\\", "/")
    except Exception:
        p = path.replace("\\", "/")
    return p.lower() if os.name == "nt" else p


def repo_root_for(path):
    d = os.path.dirname(os.path.abspath(path))
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def is_uncommitted(path):
    """True when git reports the path as modified/untracked in its repo."""
    root = repo_root_for(path)
    if not root:
        return False
    try:
        out = subprocess.run(
            ["git", "-C", root, "status", "--porcelain", "--", path],
            capture_output=True, text=True, timeout=5,
        )
        return bool(out.stdout.strip())
    except Exception:
        return False  # cannot tell -> do not nag


def load_ledger():
    try:
        with open(ledger_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_ledger(ledger):
    """Atomic-ish write. A lost race costs one ledger entry, never an edit."""
    target = ledger_path()
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = "%s.%d.tmp" % (target, os.getpid())
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(ledger, fh, indent=1, sort_keys=True)
        os.replace(tmp, target)
    except Exception:
        pass


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)

    tool_name = data.get("tool_name", data.get("toolName", ""))
    if tool_name not in EDIT_TOOLS:
        sys.exit(0)

    tool_input = data.get("tool_input", data.get("toolInput", {}))
    filepath = tool_input.get("file_path", tool_input.get("filePath", ""))
    session = data.get("session_id", data.get("sessionId", "")) or "unknown"
    if not filepath:
        sys.exit(0)

    key = norm(filepath)
    now = time.time()
    cutoff = now - TTL_HOURS * 3600

    ledger = load_ledger()
    prior = ledger.get(key)

    collision = None
    if (
        isinstance(prior, dict)
        and prior.get("session")
        and prior["session"] != session
        and float(prior.get("ts", 0)) > cutoff
    ):
        if is_uncommitted(filepath):
            collision = prior

    # Prune expired entries, then claim this path for the current session.
    ledger = {
        k: v for k, v in ledger.items()
        if isinstance(v, dict) and float(v.get("ts", 0)) > cutoff
    }
    ledger[key] = {"session": session, "ts": now}
    save_ledger(ledger)

    if collision:
        age_min = int((now - float(collision["ts"])) / 60)
        rel = os.path.relpath(filepath, workspace_root()).replace("\\", "/")
        json.dump({
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "ask",
                "permissionDecisionReason": (
                    f"CONCURRENT EDIT: another Claude session ({collision['session'][-8:]}) "
                    f"edited {rel} {age_min} min ago and those changes are still "
                    f"uncommitted. Editing now may silently overwrite that work. "
                    f"Either let the other chat commit its paths first, or confirm "
                    f"you are taking over this file."
                ),
            }
        }, sys.stdout)
        sys.exit(0)

    sys.exit(0)


if __name__ == "__main__":
    main()
