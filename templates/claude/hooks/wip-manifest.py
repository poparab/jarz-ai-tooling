#!/usr/bin/env python3
"""Claude Code hook: a shared, machine-readable manifest of work in flight.

Generated from .github source by ai-sync.ps1 — do not edit here; edit the
template under .github/templates/claude/hooks/ and re-run the sync.

WHY THIS EXISTS
---------------
Several chats run against this workspace at once and none of them can see the
others. Everything that has gone wrong here is one shape: two writers, one
mutable resource, and the loser is never told.

  * 2026-08-27 — a production deploy planned at 4349631 shipped 778bb30
    because another chat pushed 1m49s after the plan run.
  * 2026-08-25 — `git add -A` swept another chat's in-progress
    deploy_web.ps1 fix into an unrelated feature commit.
  * Routinely — `main` holds three topics' work, so a topic chat that deploys
    ships all of it under one topic's name.

The existing guards are all DEFENSIVE: deploy-lock-guard.py refuses the second
deploy, concurrent-edit-guard.py asks at the moment two chats touch one file,
dangerous-commands-check.py refuses tree-wide git. Each fires at the point of
collision. None of them lets a chat find out what else is live BEFORE it starts
work, and none of them lets a release chat enumerate what is actually pending.

This hook adds the missing piece: one shared file, `.claude/locks/wip.json`,
that every session writes and every session reads at boot.

  --start    SessionStart. Registers this session and injects a briefing:
             which peer sessions are live and in which repos, what each repo's
             branch / ahead / dirty state is, and whether a deploy is in
             flight. This is the whole point — a chat that knows a peer is two
             commits deep in jarz_pos does not stage its files.

  --observe  PostToolUse on Bash|PowerShell. Learns from git commands that
             actually ran: a `git commit` with a `Feature:` trailer records
             the topic, a `git push` flips that repo to `pushed`, a deploy
             script marks the session as the release chat. No ceremony — the
             session never has to declare anything by hand.

  --report   Print the same briefing on demand, for a human or for /integrate
             and /release. No session registration, no side effects.

  --cut      Record an integration cut: "<repo> is verified as far as <sha>,
             covering these topics". /release deploys THAT sha with -Commit,
             instead of whatever origin/main has become since. This is the
             2026-08-27 failure closed at the source — a plan made at 4349631
             shipped 778bb30 because the deploy target was a moving branch tip
             rather than a pinned, reviewed commit.

Liveness is (owner process still exists) AND (seen within TTL_HOURS), the same
two-signal test deploy-lock-guard.py uses for its lock holder; a session that
dies mid-topic ages out instead of blocking anyone forever.

The manifest is advisory. It never denies a tool call — its whole value is that
it is read at boot, when the work is still cheap to redirect. Fails OPEN on
every error: a broken manifest must never be able to stop a session starting.

Self-check:  python wip-manifest.py --self-test
"""
import json
import os
import re
import subprocess
import sys
import time

TTL_HOURS = 12
MANIFEST_NAME = "wip.json"
# Test hook: point the manifest somewhere else (used by --self-test only).
MANIFEST_PATH_ENV = "WIP_MANIFEST_PATH"
# Test hook: skip the git probes, which need the real workspace.
NO_GIT_ENV = "WIP_MANIFEST_NO_GIT"

GIT_TIMEOUT = 8
MAX_DIRTY_SHOWN = 4
MAX_UNPUSHED_SHOWN = 4
MAX_PEERS_SHOWN = 6

# (label, path relative to the workspace root). jarz_pos_mobile/ is a plain
# directory holding TWO repos: the Flutter app in jarz_pos/ and the AI tooling
# in .github/ (poparab/jarz-ai-tooling), which is the canonical source for
# CLAUDE.md, the agents, the skills and these hooks.
REPOS = [
    ("jarz_pos", "frappe_docker/development/frappe-bench/apps/jarz_pos"),
    ("jarz_woo", "frappe_docker/development/frappe-bench/apps/jarz_woocommerce_integration"),
    ("mobile", "jarz_pos_mobile/jarz_pos"),
    ("ai_tooling", "jarz_pos_mobile/.github"),
]

DEPLOY_SCRIPTS = ("deploy_backend", "deploy_web", "release_router")

SHELL_LIKE = {
    "python", "python.exe", "python3", "python3.exe", "pythonw.exe", "py.exe",
    "bash", "bash.exe", "sh", "sh.exe", "zsh", "dash",
    "cmd.exe", "powershell.exe", "pwsh", "pwsh.exe", "conhost.exe",
}


# --------------------------------------------------------------------------
# Manifest file
# --------------------------------------------------------------------------
def workspace_root():
    # <workspace>/.claude/hooks/this-file.py -> <workspace>
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def manifest_path():
    override = os.environ.get(MANIFEST_PATH_ENV)
    if override:
        return override
    return os.path.join(workspace_root(), ".claude", "locks", MANIFEST_NAME)


def load_manifest():
    try:
        with open(manifest_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("sessions"), dict):
            data.setdefault("cuts", {})
            return data
    except Exception:
        pass
    return {"sessions": {}, "cuts": {}}


def record_cut(manifest, label, sha, topics=None, session=None, now=None):
    """Mark a repo as verified up to `sha`. Pure, so --self-test can drive it."""
    now = now if now is not None else time.time()
    manifest.setdefault("cuts", {})[label] = {
        "sha": sha,
        "topics": sorted(set(topics or [])),
        "ts": now,
        "by": str(session or "")[-8:],
    }
    return manifest


def save_manifest(payload):
    target = manifest_path()
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = "%s.%d.tmp" % (target, os.getpid())
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=1, sort_keys=True)
        os.replace(tmp, target)
    except Exception:
        pass


# --------------------------------------------------------------------------
# Process liveness (same two-signal test as deploy-lock-guard.py)
# --------------------------------------------------------------------------
def _win_process_table():
    """{pid: (ppid, exe_name)} from a Toolhelp32 snapshot, or None."""
    try:
        import ctypes
        import ctypes.wintypes as w

        class PE32(ctypes.Structure):
            _fields_ = [
                ("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("th32ProcessID", w.DWORD),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)), ("th32ModuleID", w.DWORD),
                ("cntThreads", w.DWORD), ("th32ParentProcessID", w.DWORD),
                ("pcPriClassBase", ctypes.c_long), ("dwFlags", w.DWORD),
                ("szExeFile", ctypes.c_char * 260),
            ]

        k32 = ctypes.windll.kernel32
        snap = k32.CreateToolhelp32Snapshot(0x2, 0)
        if snap in (0, -1):
            return None
        try:
            pe = PE32()
            pe.dwSize = ctypes.sizeof(PE32)
            table = {}
            if not k32.Process32First(snap, ctypes.byref(pe)):
                return None
            while True:
                table[int(pe.th32ProcessID)] = (int(pe.th32ParentProcessID),
                                                pe.szExeFile.decode(errors="replace"))
                if not k32.Process32Next(snap, ctypes.byref(pe)):
                    break
            return table
        finally:
            k32.CloseHandle(snap)
    except Exception:
        return None


def _posix_parent(pid):
    out = subprocess.check_output(["ps", "-o", "ppid=,comm=", "-p", str(pid)], text=True).split()
    return int(out[0]), os.path.basename(out[1])


def owner_process():
    """(pid, exe) of the nearest ancestor that is not a shell/interpreter —
    i.e. the Claude session process."""
    try:
        pid = os.getpid()
        if os.name == "nt":
            table = _win_process_table()
            if not table:
                return None, None
            for _ in range(16):
                ent = table.get(pid)
                if not ent:
                    return None, None
                ppid, exe = ent
                if exe.lower() not in SHELL_LIKE:
                    return pid, exe
                pid = ppid
            return None, None
        for _ in range(16):
            ppid, exe = _posix_parent(pid)
            if exe.lower() not in SHELL_LIKE:
                return pid, exe
            if ppid <= 1:
                return None, None
            pid = ppid
    except Exception:
        pass
    return None, None


def process_alive(pid, exe=None):
    """True unless the process is PROVABLY gone (or its pid was reused by a
    different image). Every doubt resolves to 'alive'."""
    try:
        pid = int(pid)
    except Exception:
        return True
    if pid <= 0:
        return True
    if os.name == "nt":
        table = _win_process_table()
        if table is None:
            return True
        ent = table.get(pid)
        if not ent:
            return False
        if exe and ent[1].lower() != str(exe).lower():
            return False
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except Exception:
        return True
    return True


def entry_live(entry, now=None):
    now = now if now is not None else time.time()
    try:
        age_h = (now - float(entry.get("last_seen", 0))) / 3600.0
    except Exception:
        return False
    if age_h > TTL_HOURS:
        return False
    owner = entry.get("owner_pid")
    if owner is None:
        return True  # no liveness signal recorded: TTL only
    return process_alive(owner, entry.get("owner_exe"))


def prune(manifest, now=None):
    """Drop sessions whose process is gone or that aged past TTL_HOURS."""
    live = {}
    for sid, entry in (manifest.get("sessions") or {}).items():
        if isinstance(entry, dict) and entry_live(entry, now):
            live[sid] = entry
    manifest["sessions"] = live
    return manifest


# --------------------------------------------------------------------------
# Command classification (pure: no stdin/stdout, so --self-test can drive it)
# --------------------------------------------------------------------------
# A trailer starts its own line. The closing quote and the pathspec usually
# follow it on the SAME line, so do not anchor on end-of-line — but DO anchor on
# line start, or prose in the commit body ("the Feature: trailer CLAUDE.md asks
# for") is scraped as a topic. That happened on the first real commit.
_FEATURE_TRAILER = re.compile(r"^[ 	]*Feature:[ 	]*([A-Za-z0-9][A-Za-z0-9._\-]*)", re.MULTILINE)
_GIT_COMMIT = re.compile(r"\bgit\s+(?:-C\s+(\S+)\s+)?commit\b")
_GIT_PUSH = re.compile(r"\bgit\s+(?:-C\s+(\S+)\s+)?push\b")
_GIT_WORKTREE = re.compile(r"\bgit\s+(?:-C\s+(\S+)\s+)?worktree\s+add\b")
_DEPLOY = re.compile(r"\b(?:%s)\.ps1" % "|".join(DEPLOY_SCRIPTS), re.IGNORECASE)

# --- Is this an INVOCATION, or merely a mention? ---------------------------
# A command that writes, greps or echoes the text of a git command is not that
# command. Matching anywhere in the command text would record a push from
# `grep -rn "git push" .`, the same false positive that once let a heredoc
# mentioning deploy_backend.ps1 take the deploy lock. Strip heredoc bodies,
# split into simple commands without splitting inside quotes, and look only at
# each segment's command word.
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1")
_ASSIGN = re.compile(r"^[A-Za-z_]\w*=")
_WRAPPERS = {"sudo", "env", "time", "nohup", "command", "cmd", "cmd.exe", "/c", "call", "start"}
_PS_HOSTS = {"powershell", "powershell.exe", "pwsh", "pwsh.exe"}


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
        i += 1  # drop the terminator line too
    return "\n".join(out)


def split_commands(text):
    """Simple commands, splitting on separators OUTSIDE quotes — so a `;` or
    `&&` inside a commit message never splits the command carrying it."""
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


def command_head(segment):
    """The command word of a simple command, past VAR=value and wrappers."""
    toks = segment.strip().split()
    k = 0
    while k < len(toks) and (_ASSIGN.match(toks[k]) or toks[k].lower() in _WRAPPERS):
        k += 1
    if k >= len(toks):
        return ""
    return toks[k].strip("\"'").replace("\\", "/").rsplit("/", 1)[-1].lower()


def is_deploy_segment(segment):
    """A real deploy invocation: a PowerShell host running one of the scripts,
    or the script itself as the command word. Not a mention of its name."""
    if not _DEPLOY.search(segment):
        return False
    if "-PlanOnly" in segment or "-WhatIf" in segment:
        return False
    head = command_head(segment)
    return head in _PS_HOSTS or _DEPLOY.match(head) is not None or head.endswith(".ps1")


def _norm(p):
    p = str(p or "").replace("\\", "/").strip().strip('"').strip("'")
    return p.lower() if os.name == "nt" else p


def repo_alias(rel):
    """The shortest unambiguous tail of a repo path — the last two segments.
    Commands name repos as `apps/jarz_pos` or an absolute path ending the same
    way, so matching the tail catches both. `jarz_pos` alone would be ambiguous
    (it is also the tail of jarz_pos_mobile/jarz_pos); two segments never are."""
    return "/".join(_norm(rel).split("/")[-2:])


def repo_for(text, cwd=None):
    """Which repo a command acts on: the first repo whose path tail appears in
    the command text, else the repo containing cwd. None when neither.

    Longest tail first, so `jarz_pos_mobile/.github` is not shadowed by a repo
    whose tail happens to be a prefix of it."""
    hay = _norm(text)
    for label, rel in sorted(REPOS, key=lambda r: -len(repo_alias(r[1]))):
        if repo_alias(rel) in hay:
            return label
    here = _norm(cwd)
    if here:
        # Longest path first so jarz_pos_mobile/.github wins over its parent.
        for label, rel in sorted(REPOS, key=lambda r: -len(r[1])):
            root = _norm(os.path.join(workspace_root(), rel))
            if here == root or here.startswith(root + "/"):
                return label
    return None


def read_command(command, cwd=None):
    """What this command tells us about the session. Returns a dict of updates
    or None when the command says nothing worth recording."""
    if not command:
        return None
    out = {}
    for seg in split_commands(strip_heredocs(command)):
        if is_deploy_segment(seg):
            out["role"] = "release"
        if command_head(seg) not in ("git", "git.exe"):
            continue
        for rx, status in ((_GIT_PUSH, "pushed"), (_GIT_COMMIT, "working"),
                           (_GIT_WORKTREE, "working")):
            m = rx.search(seg)
            if not m:
                continue
            label = repo_for(m.group(1) or seg, cwd)
            if not label:
                continue
            # A push after a commit on the same line is still a push.
            prior = out.get("repo_status", {}).get(label)
            if prior == "pushed" and status == "working":
                continue
            out.setdefault("repo_status", {})[label] = status
        slug = _FEATURE_TRAILER.search(seg)
        if slug:
            out["topic"] = slug.group(1)
    return out or None


def apply_update(manifest, session, update, now=None):
    """Fold one read_command() result into the manifest. Pure."""
    now = now if now is not None else time.time()
    entry = manifest.setdefault("sessions", {}).setdefault(session, {})
    entry.setdefault("short", str(session)[-8:])
    entry.setdefault("started", now)
    entry["last_seen"] = now
    if not update:
        return manifest
    if update.get("role"):
        entry["role"] = update["role"]
    if update.get("topic"):
        topics = entry.setdefault("topics", [])
        if update["topic"] not in topics:
            topics.append(update["topic"])
    for label, status in (update.get("repo_status") or {}).items():
        repos = entry.setdefault("repos", {})
        repos[label] = {"status": status, "ts": now}
    return manifest


# --------------------------------------------------------------------------
# Repo state
# --------------------------------------------------------------------------
def git(rel, *args, **kw):
    """stdout of a git command in `rel`, stripped. Pass raw=True to keep leading
    whitespace: `git status --porcelain` encodes the status in the first two
    COLUMNS, so stripping turns ' M lib/x.dart' into 'M lib/x.dart' and the
    column slice then eats the first character of the path."""
    if os.environ.get(NO_GIT_ENV):
        return ""
    root = os.path.join(workspace_root(), rel)
    try:
        out = subprocess.run(
            ["git", "--no-optional-locks", "-C", root] + list(args),
            capture_output=True, text=True, timeout=GIT_TIMEOUT,
        ).stdout
        return out if kw.get("raw") else out.strip()
    except Exception:
        return ""


def repo_snapshot(label, rel, cut_sha=None):
    branch = git(rel, "rev-parse", "--abbrev-ref", "HEAD")
    if not branch:
        return None
    counts = git(rel, "rev-list", "--left-right", "--count", "origin/%s...HEAD" % branch)
    behind = ahead = 0
    parts = counts.split()
    if len(parts) == 2:
        try:
            behind, ahead = int(parts[0]), int(parts[1])
        except Exception:
            pass
    dirty = [ln[3:] for ln in git(rel, "status", "--porcelain", raw=True).splitlines() if ln.strip()]
    unpushed = []
    if ahead:
        unpushed = git(rel, "log", "--oneline", "-%d" % min(ahead, MAX_UNPUSHED_SHOWN),
                       "origin/%s..HEAD" % branch).splitlines()
    # How far origin has moved past the last integration cut. Anything > 0 is
    # code that is on main but has not been through /integrate, so a deploy
    # aimed at the branch tip would ship it unreviewed.
    since_cut = None
    if cut_sha:
        n = git(rel, "rev-list", "--count", "%s..origin/%s" % (cut_sha, branch))
        try:
            since_cut = int(n)
        except Exception:
            since_cut = None
    return {
        "label": label, "branch": branch, "ahead": ahead, "behind": behind,
        "dirty": dirty, "unpushed": unpushed, "since_cut": since_cut,
    }


def deploy_lock_state():
    path = os.path.join(workspace_root(), ".claude", "locks", "deploy.lock")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            held = json.load(fh)
    except Exception:
        return None
    if not isinstance(held, dict):
        return None
    age_min = (time.time() - float(held.get("ts", 0))) / 60.0
    if age_min > 45:
        return None
    return "%s -> %s, held by %s, %d min ago" % (
        held.get("script", "a deploy"), held.get("environment", "?"),
        str(held.get("session", "?"))[-8:], int(age_min))


# --------------------------------------------------------------------------
# Briefing
# --------------------------------------------------------------------------
def _ago(ts, now):
    mins = max(0, int((now - float(ts or 0)) / 60))
    if mins < 60:
        return "%dm ago" % mins
    return "%dh ago" % (mins // 60)


def briefing(manifest, me, snapshots, lock, now=None):
    """The SessionStart context block. Pure, so --self-test can assert it."""
    now = now if now is not None else time.time()
    cuts = manifest.get("cuts") or {}
    lines = ["## Work in flight (.claude/locks/wip.json)", ""]

    peers = [(sid, e) for sid, e in (manifest.get("sessions") or {}).items() if sid != me]
    peers.sort(key=lambda kv: -float(kv[1].get("last_seen", 0)))
    if peers:
        lines.append("**Live peer sessions — their uncommitted work is in the same tree as yours:**")
        for sid, e in peers[:MAX_PEERS_SHOWN]:
            repos = e.get("repos") or {}
            where = ", ".join("%s:%s" % (k, v.get("status", "?")) for k, v in sorted(repos.items()))
            topics = ", ".join(e.get("topics") or [])
            bits = [b for b in (where or "no repo yet", topics and "topic %s" % topics,
                                e.get("role") == "release" and "RELEASE CHAT" or "") if b]
            lines.append("- `%s` — %s (seen %s)" % (
                e.get("short", sid[-8:]), "; ".join(bits), _ago(e.get("last_seen"), now)))
        lines.append("")
        lines.append("Do not stage, stash, checkout or clean a path one of them may own. "
                     "Commit path-scoped (`git commit -m \"...\" -- <paths>`), as CLAUDE.md requires.")
    else:
        lines.append("**No other live session.** You are the only chat in this workspace right now.")
    lines.append("")

    lines.append("**Repo state:**")
    for s in snapshots:
        if not s:
            continue
        flags = []
        if s["ahead"]:
            flags.append("%d unpushed" % s["ahead"])
        if s["behind"]:
            flags.append("%d behind" % s["behind"])
        if s["dirty"]:
            flags.append("%d dirty" % len(s["dirty"]))
        lines.append("- `%s` on `%s`%s" % (
            s["label"], s["branch"], (" — " + ", ".join(flags)) if flags else " — clean, in sync"))
        for ln in s["unpushed"][:MAX_UNPUSHED_SHOWN]:
            lines.append("    unpushed: %s" % ln)
        for p in s["dirty"][:MAX_DIRTY_SHOWN]:
            lines.append("    dirty: %s" % p)
        if len(s["dirty"]) > MAX_DIRTY_SHOWN:
            lines.append("    dirty: ... and %d more" % (len(s["dirty"]) - MAX_DIRTY_SHOWN))
    lines.append("")

    lines.append("**Integration cuts — the only SHAs `/release` may deploy:**")
    for s in snapshots:
        if not s:
            continue
        cut = cuts.get(s["label"])
        if not cut:
            lines.append("- `%s` — no cut recorded; run `/integrate` before shipping it"
                         % s["label"])
            continue
        tail = ""
        if s.get("since_cut"):
            tail = " — %d commit(s) on origin since the cut, NOT yet integrated" % s["since_cut"]
        lines.append("- `%s` verified at `%s` (topics: %s, cut %s)%s" % (
            s["label"], cut.get("sha", "?")[:9], ", ".join(cut.get("topics") or []) or "none",
            _ago(cut.get("ts"), now), tail))
    lines.append("")

    lines.append("**Deploy lock:** " + (lock if lock else "free"))
    lines.append("")
    lines.append("You are a TOPIC chat unless the user says otherwise: do the work, commit "
                 "path-scoped to `main` with a `Feature: <slug>` trailer, push, and STOP. "
                 "Deploying is the release chat's job — run `/integrate` to land a topic and "
                 "`/release` to ship.")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Hook entry points
# --------------------------------------------------------------------------
def snapshots_for(manifest):
    cuts = manifest.get("cuts") or {}
    return [repo_snapshot(label, rel, (cuts.get(label) or {}).get("sha"))
            for label, rel in REPOS]


def report():
    """Print the briefing on demand. No registration, no side effects — safe to
    run from /integrate, /release, or by hand to answer 'what is in flight?'."""
    # The SessionStart path hands this text to Claude as JSON (ascii-escaped, so
    # safe), but --report prints to a Windows console that defaults to cp1252 and
    # renders every em dash as a replacement char. See the PS 5.1 encoding trap.
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    manifest = prune(load_manifest())
    print(briefing(manifest, None, snapshots_for(manifest), deploy_lock_state()))
    sys.exit(0)


def cut():
    """`--cut <repo-label> <sha> [--topics a,b]` — record an integration cut."""
    args = [a for a in sys.argv[1:] if a != "--cut"]
    topics = []
    if "--topics" in args:
        i = args.index("--topics")
        topics = [t.strip() for t in args[i + 1].split(",") if t.strip()] if i + 1 < len(args) else []
        del args[i:i + 2]
    if len(args) < 2:
        print("usage: wip-manifest.py --cut <repo-label> <sha> [--topics a,b]", file=sys.stderr)
        print("repo labels: " + ", ".join(l for l, _ in REPOS), file=sys.stderr)
        sys.exit(2)
    label, sha = args[0], args[1]
    known = dict(REPOS)
    if label not in known:
        print("unknown repo label %r; expected one of: %s"
              % (label, ", ".join(known)), file=sys.stderr)
        sys.exit(2)
    full = git(known[label], "rev-parse", sha) or sha
    manifest = record_cut(prune(load_manifest()), label, full, topics)
    save_manifest(manifest)
    print("cut recorded: %s @ %s%s" % (
        label, full[:9], (" topics: " + ", ".join(sorted(set(topics)))) if topics else ""))
    sys.exit(0)


def start():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    session = data.get("session_id", data.get("sessionId", "")) or "unknown"
    now = time.time()

    manifest = prune(load_manifest(), now)
    entry = manifest.setdefault("sessions", {}).setdefault(session, {})
    entry["short"] = str(session)[-8:]
    entry.setdefault("started", now)
    entry.setdefault("role", "topic")
    entry["last_seen"] = now
    owner_pid, owner_exe = owner_process()
    if owner_pid:
        entry["owner_pid"] = owner_pid
        entry["owner_exe"] = owner_exe
    save_manifest(manifest)

    text = briefing(manifest, session, snapshots_for(manifest), deploy_lock_state(), now)
    json.dump({"hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": text,
    }}, sys.stdout)
    sys.exit(0)


def observe():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool = data.get("tool_name", data.get("toolName", ""))
    if tool not in ("Bash", "PowerShell", "run_in_terminal", "execute_command"):
        sys.exit(0)
    tool_input = data.get("tool_input", data.get("toolInput", {})) or {}
    command = tool_input.get("command", "") or ""
    session = data.get("session_id", data.get("sessionId", "")) or "unknown"
    update = read_command(command, data.get("cwd"))
    if update is None:
        sys.exit(0)
    manifest = prune(load_manifest())
    save_manifest(apply_update(manifest, session, update))
    sys.exit(0)


# --------------------------------------------------------------------------
# Self-test
# --------------------------------------------------------------------------
def self_test():
    import tempfile

    checks = []

    def check(name, cond):
        checks.append((name, bool(cond)))

    os.environ[NO_GIT_ENV] = "1"
    tmpdir = tempfile.mkdtemp(prefix="wip-manifest-")
    os.environ[MANIFEST_PATH_ENV] = os.path.join(tmpdir, "wip.json")
    try:
        # --- command classification --------------------------------------
        commit = ('git -C "C:/ERPNext/frappe_docker/development/frappe-bench/apps/jarz_pos" '
                  'commit -m "fix(pos): thing\n\nFeature: consumable-audit" -- jarz_pos/services/x.py')
        u = read_command(commit)
        check("commit sets working", (u or {}).get("repo_status", {}).get("jarz_pos") == "working")
        check("commit reads the Feature trailer", (u or {}).get("topic") == "consumable-audit")

        push = 'git -C "C:/ERPNext/jarz_pos_mobile/jarz_pos" push origin main'
        check("push sets pushed", (read_command(push) or {}).get("repo_status", {}).get("mobile") == "pushed")

        both = commit + " && " + push
        u = read_command(both)
        check("commit+push records both repos",
              (u or {}).get("repo_status", {}).get("jarz_pos") == "working"
              and (u or {}).get("repo_status", {}).get("mobile") == "pushed")

        check("ai_tooling wins over its parent path",
              (read_command('git -C "C:/ERPNext/jarz_pos_mobile/.github" push') or {})
              .get("repo_status", {}).get("ai_tooling") == "pushed")
        check("short -C path is attributed",
              (read_command('git -C apps/jarz_pos push') or {})
              .get("repo_status", {}).get("jarz_pos") == "pushed")
        check("mobile tail is not confused with backend",
              (read_command('git -C jarz_pos_mobile/jarz_pos push') or {})
              .get("repo_status", {}).get("mobile") == "pushed")

        deploy = ('powershell -NoProfile -File "C:/ERPNext/jarz_pos_mobile/jarz_pos/scripts/'
                  'deploy_backend.ps1" -Environment staging -Commit abc -Yes')
        check("deploy marks the release role", (read_command(deploy) or {}).get("role") == "release")
        check("-PlanOnly is not a release", (read_command(deploy + " -PlanOnly") or {}).get("role") is None)

        check("unrelated command says nothing", read_command("ls -la") is None)
        check("git status says nothing", read_command("git -C x status --short") is None)
        check("empty says nothing", read_command("") is None)

        # Prose in the commit BODY mentioning the trailer is not a topic. The
        # first real commit recorded a bogus topic "trailer" from the sentence
        # "the Feature: trailer CLAUDE.md has asked for".
        prose = (commit.replace("Feature: consumable-audit",
                                "reinstates the Feature: trailer CLAUDE.md asks for"))
        check("prose mentioning a trailer is not a topic",
              (read_command(prose) or {}).get("topic") is None)
        check("a real trailer under prose still wins",
              (read_command(commit.replace("fix(pos): thing",
                                           "fix(pos): add the Feature: trailer guard"))
               or {}).get("topic") == "consumable-audit")

        # --- mentions are not invocations ---------------------------------
        check("grep for a push records nothing",
              read_command('grep -rn "git -C apps/jarz_pos push" .') is None)
        check("echoing a commit records nothing",
              read_command('echo "' + commit.replace('"', '\\"') + '"') is None)
        check("heredoc body records nothing",
              read_command("cat > note.md <<'EOF'\n" + push + "\nEOF") is None)
        check("a deploy mentioned in an echo is not a release",
              (read_command('echo "run deploy_backend.ps1 later"') or {}).get("role") is None)
        check("cat of the deploy script is not a release",
              (read_command('cat scripts/deploy_backend.ps1') or {}).get("role") is None)
        check("a real push after a heredoc is still recorded",
              (read_command("cat > n.md <<'EOF'\nhi\nEOF\n" + push) or {})
              .get("repo_status", {}).get("mobile") == "pushed")

        # --- manifest folding --------------------------------------------
        m = {"sessions": {}}
        apply_update(m, "sess-a", read_command(commit), now=1000)
        check("apply records repo", m["sessions"]["sess-a"]["repos"]["jarz_pos"]["status"] == "working")
        check("apply records topic", m["sessions"]["sess-a"]["topics"] == ["consumable-audit"])
        apply_update(m, "sess-a", read_command(commit), now=1001)
        check("topic is not duplicated", m["sessions"]["sess-a"]["topics"] == ["consumable-audit"])
        apply_update(m, "sess-a", read_command('git -C apps/jarz_pos push origin main'), now=1002)
        check("push upgrades the status", m["sessions"]["sess-a"]["repos"]["jarz_pos"]["status"] == "pushed")

        # --- liveness / pruning ------------------------------------------
        now = time.time()
        m = {"sessions": {
            "live": {"short": "live", "last_seen": now, "owner_pid": None},
            "old": {"short": "old", "last_seen": now - (TTL_HOURS + 1) * 3600, "owner_pid": None},
            "dead": {"short": "dead", "last_seen": now, "owner_pid": 4000000000, "owner_exe": "claude.exe"},
        }}
        prune(m, now)
        check("live session kept", "live" in m["sessions"])
        check("aged-out session pruned", "old" not in m["sessions"])
        check("dead owner pid pruned", "dead" not in m["sessions"])

        # --- porcelain parsing (the leading status columns are load-bearing) --
        check("porcelain slice keeps the whole path",
              " M lib/src/a.dart"[3:] == "lib/src/a.dart")
        check("stripping porcelain would eat a character",
              " M lib/src/a.dart".strip()[3:] == "ib/src/a.dart")

        # --- round trip through the file ---------------------------------
        save_manifest({"sessions": {"x": {"short": "x", "last_seen": now}}})
        check("manifest round-trips", load_manifest()["sessions"]["x"]["short"] == "x")

        # --- briefing ------------------------------------------------------
        m = {"sessions": {
            "me": {"short": "me", "last_seen": now},
            "peer": {"short": "1030f99c", "last_seen": now - 120,
                     "repos": {"jarz_pos": {"status": "working"}}, "topics": ["consumable-audit"]},
        }}
        snaps = [{"label": "jarz_pos", "branch": "main", "ahead": 1, "behind": 0,
                  "dirty": ["a.py", "b.py"], "unpushed": ["6731416 test(consumable): ..."]}]
        text = briefing(m, "me", snaps, None, now)
        check("briefing names the peer", "1030f99c" in text)
        check("briefing names the peer's repo", "jarz_pos:working" in text)
        check("briefing shows unpushed commits", "6731416" in text)
        check("briefing shows the dirty count", "2 dirty" in text)
        check("briefing reports a free lock", "**Deploy lock:** free" in text)
        check("briefing states the topic-chat rule", "TOPIC chat" in text)
        alone = briefing({"sessions": {"me": {"short": "me", "last_seen": now}}}, "me", snaps, None, now)
        check("briefing handles a solo session", "No other live session" in alone)
        held = briefing(m, "me", snaps, "deploy_backend -> staging, held by abcd1234, 3 min ago", now)
        check("briefing reports a held lock", "held by abcd1234" in held)
        check("briefing flags an uncut repo", "no cut recorded" in briefing(m, "me", snaps, None, now))

        # --- integration cuts ---------------------------------------------
        m2 = record_cut({"sessions": {}}, "jarz_pos", "6731416abc", ["consumable-audit"],
                        session="sess-rel", now=now)
        check("cut records the sha", m2["cuts"]["jarz_pos"]["sha"] == "6731416abc")
        check("cut records the topics", m2["cuts"]["jarz_pos"]["topics"] == ["consumable-audit"])
        record_cut(m2, "jarz_pos", "6731416abc", ["consumable-audit", "consumable-audit"], now=now)
        check("cut de-duplicates topics", m2["cuts"]["jarz_pos"]["topics"] == ["consumable-audit"])
        prune(m2, now)
        check("pruning sessions leaves cuts alone", m2["cuts"]["jarz_pos"]["sha"] == "6731416abc")
        save_manifest(m2)
        check("cuts survive a round trip", load_manifest()["cuts"]["jarz_pos"]["sha"] == "6731416abc")

        cut_snaps = [dict(snaps[0], since_cut=3)]
        text2 = briefing(m2, "me", cut_snaps, None, now)
        check("briefing shows the cut sha", "6731416ab" in text2)
        check("briefing warns about commits past the cut", "NOT yet integrated" in text2)
        clean = briefing(m2, "me", [dict(snaps[0], since_cut=0)], None, now)
        check("a repo level with its cut carries no warning", "NOT yet integrated" not in clean)
    finally:
        os.environ.pop(MANIFEST_PATH_ENV, None)
        os.environ.pop(NO_GIT_ENV, None)
        try:
            os.remove(os.path.join(tmpdir, "wip.json"))
        except Exception:
            pass
        try:
            os.rmdir(tmpdir)
        except Exception:
            pass

    failed = [n for n, ok in checks if not ok]
    for name, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + name)
    print("%d/%d checks passed" % (len(checks) - len(failed), len(checks)))
    return 1 if failed else 0


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        sys.exit(self_test())
    # --report and --cut are operator commands, not hooks: they must report a
    # real failure rather than swallow it, so they run outside the fail-open.
    if "--report" in sys.argv:
        report()
    if "--cut" in sys.argv:
        cut()
    try:
        if "--observe" in sys.argv:
            observe()
        else:
            start()
    except Exception:
        sys.exit(0)  # fail open, always
