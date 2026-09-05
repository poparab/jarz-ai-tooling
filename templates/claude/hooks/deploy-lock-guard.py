#!/usr/bin/env python3
"""Claude Code hook: serialise deploys across concurrent chats.

Generated from .github source by ai-sync.ps1 — do not edit here; edit the
template under .github/templates/claude/hooks/ and re-run the sync.

WHY THIS EXISTS
---------------
Editing collisions are solved by isolation (one worktree per chat). Deploy
collisions are not, because isolation does not help: there is exactly ONE
`main`, ONE staging server and ONE production server, and every chat shares
them. Two chats deploying at once is not a merge conflict — it is two writers
racing one mutable resource, and the loser never finds out.

Three observed failure modes this closes:

  1. deploy_backend.ps1 deploys `upstream/main` HEAD. On 2026-08-27 a
     production deploy planned at 4349631 shipped 778bb30 because another
     chat pushed 1m49s after the plan run. Production went a commit ahead of
     staging — a change reached prod having never run on staging.
  2. backend-tests CI syncs the branch under test into the LIVE staging app
     volume, so a deploy started mid-CI is refused (Assert-AppRepoIntegrity)
     or, worse, false-greens and skips the restart.
  3. deploy_web.ps1 builds the local working tree, so two chats building at
     once ship each other's half-finished code.

HOW IT WORKS
------------
A single global lock file, `.claude/locks/deploy.lock`, held by one session at
a time. PreToolUse acquires (or denies); PostToolUse releases; PermissionDenied
also releases, because PreToolUse runs BEFORE the auto-mode classifier decides
and PostToolUse only runs when the tool actually executed. Without the
PermissionDenied release a denied deploy command kept the lock for the whole
TTL (observed 2026-09-05: lock written 01:54:19Z by a command the classifier
refused at 01:54:18.9Z; every other chat's deploy was blocked for 45 min).

TTL_MINUTES is only a backstop for a chat that dies mid-deploy — the normal
path releases on completion. As a second backstop the lock records the pid of
the Claude session process that took it (the nearest ancestor that is not a
shell or interpreter — the hook's own pid is useless, it exits immediately),
and a lock whose owner process no longer exists is treated as stale.

The lock is deliberately GLOBAL, not per-environment: a staging deploy and a
production deploy running concurrently is precisely the parity inversion in
failure mode 1, so those two must not overlap either.

WHAT COUNTS AS A DEPLOY
-----------------------
Only an actual INVOCATION of deploy_backend.ps1 / deploy_web.ps1 /
release_router.ps1: the `-File` argument of powershell/pwsh (or an `& '…'`
inside its `-Command`), the call operator `& "…ps1"`, or the script path as the
command itself (`./scripts/x.ps1`, absolute path, bare name). A mention inside
a heredoc body, a grep pattern, a `cat`/`sed`/`git log` argument or a
`python -c` string is NOT a deploy. The first version matched the script name
anywhere in the command text, so on 2026-09-05 a `python - <<'EOF'` heredoc
that edited template files took the lock and a transcript grep was then
denied with DEPLOY ALREADY IN FLIGHT.

Read-only runs (-PlanOnly / -WhatIf) never take the lock — planning while
someone else deploys is safe and useful.

Fails OPEN on every internal error. A misbehaving lock file must never be able
to block a deploy outright; the cost of a missed lock is the status quo.

Self-check:  python deploy-lock-guard.py --self-test
"""
import json
import os
import re
import sys
import tempfile
import time

TTL_MINUTES = 45
LOCK_NAME = "deploy.lock"
# Test hook: point the lock somewhere else (used by --self-test only).
LOCK_PATH_ENV = "DEPLOY_LOCK_GUARD_LOCK_PATH"

# Scripts that MUTATE a server or produce a shipping artifact. release_router
# is included because it dispatches the two below.
DEPLOY_SCRIPTS = ("deploy_backend", "deploy_web", "release_router")
_SCRIPT = r"(?:%s)\.ps1" % "|".join(DEPLOY_SCRIPTS)

# A single command-line token that IS one of the deploy scripts: bare name, a
# relative or absolute path ending in it, quoted or not. `foo_deploy_web.ps1`
# and `deploy_web.ps1.bak` do not match.
_SCRIPT_TOKEN = re.compile(
    r'^(?:"(?:[^"]*[\\/])?%s"|\'(?:[^\']*[\\/])?%s\'|(?:[^\s"\']*[\\/])?%s)$'
    % (_SCRIPT, _SCRIPT, _SCRIPT),
    re.IGNORECASE,
)

POWERSHELL_HOSTS = {"powershell", "powershell.exe", "pwsh", "pwsh.exe"}
# Prefixes that merely wrap the real command.
WRAPPERS = {"cmd", "cmd.exe", "/c", "call", "start", "time", "nohup"}

# Read-only modes: planning never mutates anything, so it never takes the lock.
READ_ONLY_FLAGS = [
    r"-PlanOnly\b",
    r"-WhatIf\b",
]

OVERRIDE_MARKER = "# sole-deployer"

# Processes that sit between the hook and the Claude session process. The
# lock owner is the nearest ancestor NOT in this set (observed chain on the
# workspace machine: python.exe -> bash.exe x3 -> claude.exe).
SHELL_LIKE = {
    "python", "python.exe", "python3", "python3.exe", "pythonw.exe", "py.exe",
    "bash", "bash.exe", "sh", "sh.exe", "zsh", "dash",
    "cmd.exe", "powershell.exe", "pwsh", "pwsh.exe", "conhost.exe",
}


# --------------------------------------------------------------------------
# Lock file
# --------------------------------------------------------------------------
def workspace_root():
    # <workspace>/.claude/hooks/this-file.py -> <workspace>
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def lock_path():
    override = os.environ.get(LOCK_PATH_ENV)
    if override:
        return override
    return os.path.join(workspace_root(), ".claude", "locks", LOCK_NAME)


def load_lock():
    try:
        with open(lock_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def save_lock(payload):
    target = lock_path()
    try:
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = "%s.%d.tmp" % (target, os.getpid())
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=1, sort_keys=True)
        os.replace(tmp, target)
    except Exception:
        pass


def clear_lock():
    try:
        os.remove(lock_path())
    except Exception:
        pass


# --------------------------------------------------------------------------
# Command classification
# --------------------------------------------------------------------------
_HEREDOC_START = re.compile(r"(?<!<)<<(-?)\s*(?:'([A-Za-z_]\w*)'|\"([A-Za-z_]\w*)\"|([A-Za-z_]\w*))(?!<)")


def strip_heredocs(text):
    """Drop every heredoc body (`<<EOF` … `EOF`). Text inside one is data, not
    a command. Over-stripping on a false `<<` only fails open."""
    lines = text.split("\n")
    out = []
    i = 0
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        m = _HEREDOC_START.search(line)
        if not m:
            continue
        strip_tabs = m.group(1) == "-"
        delim = m.group(2) or m.group(3) or m.group(4)
        while i < len(lines):
            body = lines[i].rstrip("\r")
            i += 1
            if (body.lstrip("\t") if strip_tabs else body) == delim:
                break
    return "\n".join(out)


def split_segments(text):
    """Split on unquoted newlines, `;`, `|`, `&`. Quoted text (either quote
    style) is opaque, so a `-c "a; b"` string stays one segment."""
    segs, buf = [], []
    quote = None
    i, n = 0, len(text)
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
        if c in "\"'":
            quote = c
            buf.append(c)
        elif c in "\n;|&":
            segs.append("".join(buf))
            buf = []
        else:
            buf.append(c)
        i += 1
    segs.append("".join(buf))
    return [s for s in (s.strip() for s in segs) if s]


def first_token(text):
    """(token, remainder). A quoted token is returned with its quotes."""
    text = text.lstrip()
    while text[:2] == "$(" or text[:1] in ("(", "{"):
        text = text[2:] if text[:2] == "$(" else text[1:]
        text = text.lstrip()
    if not text:
        return "", ""
    if text[0] in "\"'":
        end = text.find(text[0], 1)
        if end == -1:
            return text, ""
        return text[: end + 1], text[end + 1:]
    m = re.match(r"\S+", text)
    tok = m.group(0)
    return tok.rstrip(")}"), text[m.end():]


def _host_name(token):
    return os.path.basename(token.strip("\"'")).lower()


def find_invocations(command, _depth=0):
    """Return the text of every command segment that actually EXECUTES a
    deploy script (for a `powershell -Command "…"` the inner string, since it
    carries the flags). Empty list when the command merely mentions one."""
    if _depth > 2:
        return []
    found = []
    for seg in split_segments(strip_heredocs(command)):
        tok, rest = first_token(seg)
        while tok and tok.lower() in WRAPPERS:
            tok, rest = first_token(rest)
        if not tok:
            continue
        if _host_name(tok) in POWERSHELL_HOSTS:
            m = re.search(r"(?:^|\s)-f(?:ile)?\s+(\"[^\"]*\"|'[^']*'|\S+)", rest, re.IGNORECASE)
            if m and _SCRIPT_TOKEN.match(m.group(1)):
                found.append(seg)
                continue
            m = re.search(r"(?:^|\s)-c(?:ommand)?\s+(?:\"([^\"]*)\"|'([^']*)'|(.+))", rest, re.IGNORECASE)
            if m:
                inner = m.group(1) or m.group(2) or m.group(3) or ""
                if find_invocations(inner, _depth + 1):
                    found.append(inner)
            continue
        if tok == "&":
            tok, rest = first_token(rest)
        if _SCRIPT_TOKEN.match(tok):
            found.append(seg)
    return found


def is_read_only(segment):
    return any(re.search(p, segment, re.IGNORECASE) for p in READ_ONLY_FLAGS)


def deploy_invocations(command):
    return [s for s in find_invocations(command) if not is_read_only(s)]


def is_deploy_command(command):
    return bool(deploy_invocations(command))


def describe_target(segment):
    m = re.search(r"-Environment\s+(\w+)", segment, re.IGNORECASE)
    env = m.group(1).lower() if m else "unknown"
    m = re.search(r"(deploy_backend|deploy_web|release_router)\.ps1", segment, re.IGNORECASE)
    script = m.group(1) if m else "deploy"
    return script, env


# --------------------------------------------------------------------------
# Lock owner liveness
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
    import subprocess
    out = subprocess.check_output(["ps", "-o", "ppid=,comm=", "-p", str(pid)], text=True).split()
    return int(out[0]), os.path.basename(out[1])


def owner_process():
    """(pid, exe) of the nearest ancestor that is not a shell/interpreter —
    i.e. the Claude session process. (None, None) when it cannot be found,
    in which case the lock falls back to TTL-only expiry."""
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
    different image). Every doubt resolves to 'alive' so the lock is honoured."""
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


def holder_alive(held):
    """Old-format locks (no owner_pid) carry no liveness signal: TTL only."""
    owner = held.get("owner_pid")
    if owner is None:
        return True
    return process_alive(owner, held.get("owner_exe"))


# --------------------------------------------------------------------------
# Decisions (pure: no stdin/stdout, so --self-test can drive them)
# --------------------------------------------------------------------------
def decide_release(command, session):
    """Free the lock if this command is a deploy AND this session holds it. The
    holder check means a denied chat cannot free someone else's lock just by
    trying and failing. Runs on PostToolUse and on PermissionDenied."""
    if not is_deploy_command(command):
        return False
    held = load_lock()
    if held and held.get("session") == session:
        clear_lock()
        return True
    return False


def decide_acquire(command, session):
    """Return a PreToolUse deny payload, or None to allow (lock taken)."""
    invocations = deploy_invocations(command)
    if not invocations:
        return None

    script, env = describe_target(invocations[0])
    now = time.time()
    held = load_lock()

    if held and OVERRIDE_MARKER not in command and held.get("session") != session:
        age_min = (now - float(held.get("ts", 0))) / 60.0
        if age_min < TTL_MINUTES and holder_alive(held):
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": (
                        f"DEPLOY ALREADY IN FLIGHT: session {str(held.get('session', '?'))[-8:]} "
                        f"started {held.get('script', 'a deploy')} -> "
                        f"{held.get('environment', '?')} {int(age_min)} min ago.\n\n"
                        f"There is one `main`, one staging server and one production "
                        f"server, so two deploys cannot run at once: the second pulls "
                        f"whatever HEAD is at that moment and silently ships the other "
                        f"chat's commits. Wait for that deploy to finish, then re-run.\n\n"
                        f"A -PlanOnly run is always allowed and never takes the lock. "
                        f"The lock is released when that command finishes or is denied, "
                        f"when its Claude process exits, or after {TTL_MINUTES} min; "
                        f"append '{OVERRIDE_MARKER}' once you have verified no other "
                        f"deploy is running."
                    ),
                }
            }

    owner_pid, owner_exe = owner_process()
    save_lock({
        "session": session,
        "script": script,
        "environment": env,
        "ts": now,
        "pid": os.getpid(),
        "owner_pid": owner_pid,
        "owner_exe": owner_exe,
    })
    return None


# --------------------------------------------------------------------------
# Hook entry points
# --------------------------------------------------------------------------
def read_payload():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool_name = data.get("tool_name", data.get("toolName", ""))
    if tool_name not in ("Bash", "PowerShell", "run_in_terminal", "execute_command"):
        sys.exit(0)
    tool_input = data.get("tool_input", data.get("toolInput", {})) or {}
    command = tool_input.get("command", "") or ""
    session = data.get("session_id", data.get("sessionId", "")) or "unknown"
    return command, session


def release():
    command, session = read_payload()
    decide_release(command, session)
    sys.exit(0)


def acquire():
    command, session = read_payload()
    out = decide_acquire(command, session)
    if out:
        json.dump(out, sys.stdout)
    sys.exit(0)


# --------------------------------------------------------------------------
# Self-test
# --------------------------------------------------------------------------
_REAL_BACKEND = (
    'powershell -NoProfile -ExecutionPolicy Bypass -File '
    '"C:\\ERPNext\\jarz_pos_mobile\\jarz_pos\\scripts\\deploy_backend.ps1" '
    '-Environment staging -Commit 4349631 -Yes'
)
_HEREDOC_EDIT = (
    "python - <<'EOF'\n"
    "import pathlib, re\n"
    "p = pathlib.Path(r'C:\\ERPNext\\jarz_pos_mobile\\.github\\templates\\CLAUDE.md')\n"
    "s = p.read_text(encoding='utf-8')\n"
    "s = s.replace('deploy_backend.ps1 -Environment staging', '" + _REAL_BACKEND.replace("'", "\\'") + "')\n"
    "s = s.replace('release_router.ps1', 'deploy_web.ps1')\n"
    "p.write_text(s, encoding='utf-8')\n"
    "EOF"
)


def self_test():
    checks = []

    def check(name, cond):
        checks.append((name, bool(cond)))

    # --- real invocations match ------------------------------------------
    check("bash powershell -File (CLAUDE.md shape)", is_deploy_command(_REAL_BACKEND))
    check("pwsh -File", is_deploy_command('pwsh -File ./scripts/deploy_web.ps1 -Environment production -Commit abc'))
    check("lower-case -file", is_deploy_command('powershell -file "C:\\x\\release_router.ps1" -Environment staging'))
    check("call operator", is_deploy_command('& "C:\\ERPNext\\jarz_pos_mobile\\jarz_pos\\scripts\\deploy_web.ps1" -Environment staging -Commit abc'))
    check("call operator single-quoted", is_deploy_command("& 'C:\\Program Files\\x\\deploy_backend.ps1' -Environment production -Yes"))
    check("relative path", is_deploy_command('.\\scripts\\release_router.ps1 -Environment staging'))
    check("posix relative path", is_deploy_command('./scripts/deploy_backend.ps1 -Environment staging -Commit abc -Yes'))
    check("bare name", is_deploy_command('deploy_backend.ps1 -Environment production -Commit abc -Yes'))
    check("after cd ;", is_deploy_command('cd C:\\ERPNext\\jarz_pos_mobile\\jarz_pos; .\\scripts\\deploy_web.ps1 -Environment staging -Commit abc'))
    check("after &&", is_deploy_command('git fetch && ' + _REAL_BACKEND))
    check("powershell -Command with call operator", is_deploy_command('powershell -Command "& \'C:\\x\\deploy_backend.ps1\' -Environment staging -Commit abc -Yes"'))
    check("cmd /c wrapper", is_deploy_command('cmd /c ' + _REAL_BACKEND))
    check("heredoc followed by a real deploy", is_deploy_command(_HEREDOC_EDIT + "\n" + _REAL_BACKEND))
    check("describe_target", describe_target(deploy_invocations(_REAL_BACKEND)[0]) == ("deploy_backend", "staging"))

    # --- mentions do not --------------------------------------------------
    check("heredoc mention (2026-09-05 shape)", not is_deploy_command(_HEREDOC_EDIT))
    check("heredoc with -PlanOnly text inside then real deploy", is_deploy_command(
        "cat <<'EOF'\n-PlanOnly is safe\nEOF\n" + _REAL_BACKEND))
    check("transcript grep", not is_deploy_command('grep -c "deploy_backend.ps1" "C:/Users/x/.claude/projects/C--ERPNext/abc.jsonl"'))
    check("grep -n across files", not is_deploy_command('grep -rn "deploy_web\\.ps1\\|release_router.ps1" .github/'))
    check("cat the script", not is_deploy_command('cat scripts/deploy_backend.ps1'))
    check("sed -n on the script", not is_deploy_command('sed -n 1,40p "C:/ERPNext/jarz_pos_mobile/jarz_pos/scripts/deploy_backend.ps1"'))
    check("python -c string", not is_deploy_command('python -c "import re; print(\'deploy_backend.ps1 -Environment staging\')"'))
    check("python -c with ; inside", not is_deploy_command("python -c \"x=1; y='deploy_web.ps1'; print(y)\""))
    check("git log pathspec", not is_deploy_command('git log --oneline -5 -- scripts/deploy_backend.ps1'))
    check("Get-Content", not is_deploy_command('Get-Content .\\scripts\\deploy_web.ps1 | Select-Object -First 40'))
    check("echo mention", not is_deploy_command('echo "run deploy_backend.ps1 later"'))
    check("similar name", not is_deploy_command('.\\scripts\\my_deploy_backend.ps1 -Environment staging'))
    check("backup extension", not is_deploy_command('.\\scripts\\deploy_backend.ps1.bak'))
    check("comment line", not is_deploy_command('# deploy_backend.ps1 -Environment staging'))
    check("powershell -File other script", not is_deploy_command('powershell -NoProfile -File "C:\\x\\scripts\\remote_exec.ps1" -Environment staging -File "deploy_backend.py"'))
    check("empty", not is_deploy_command(''))

    # --- read-only never locks --------------------------------------------
    check("-PlanOnly is not a deploy", not is_deploy_command(_REAL_BACKEND + ' -PlanOnly'))
    check("-WhatIf is not a deploy", not is_deploy_command('& "C:\\x\\deploy_web.ps1" -Environment staging -WhatIf'))
    check("-PlanOnly inside -Command", not is_deploy_command('powershell -Command "& \'C:\\x\\deploy_backend.ps1\' -Environment staging -PlanOnly"'))
    check("-PlanOnly then real deploy still locks", is_deploy_command(_REAL_BACKEND + ' -PlanOnly; ' + _REAL_BACKEND))

    # --- lock lifecycle (end to end against a temp lock file) -------------
    tmpdir = tempfile.mkdtemp(prefix="deploy-lock-guard-")
    os.environ[LOCK_PATH_ENV] = os.path.join(tmpdir, "deploy.lock")
    try:
        check("-PlanOnly writes no lock file", decide_acquire(_REAL_BACKEND + " -PlanOnly", "s-a") is None and load_lock() is None)
        check("heredoc mention writes no lock file", decide_acquire(_HEREDOC_EDIT, "s-a") is None and load_lock() is None)

        check("real deploy takes the lock", decide_acquire(_REAL_BACKEND, "s-a") is None and (load_lock() or {}).get("session") == "s-a")
        held = load_lock() or {}
        check("lock records script/env", held.get("script") == "deploy_backend" and held.get("environment") == "staging")
        check("lock records an owner pid or falls back to TTL-only", "owner_pid" in held)

        denied = decide_acquire(_REAL_BACKEND, "s-b")
        check("second session is denied", bool(denied) and denied["hookSpecificOutput"]["permissionDecision"] == "deny")
        check("holder may re-enter", decide_acquire(_REAL_BACKEND, "s-a") is None)
        check("other session cannot release", decide_release(_REAL_BACKEND, "s-b") is False and load_lock() is not None)
        check("mention does not release", decide_release(_HEREDOC_EDIT, "s-a") is False and load_lock() is not None)
        check("holder releases (PostToolUse / PermissionDenied path)", decide_release(_REAL_BACKEND, "s-a") is True and load_lock() is None)
        check("after release another session acquires", decide_acquire(_REAL_BACKEND, "s-b") is None and (load_lock() or {}).get("session") == "s-b")
        check("override marker bypasses", decide_acquire(_REAL_BACKEND + " " + OVERRIDE_MARKER, "s-c") is None and (load_lock() or {}).get("session") == "s-c")

        # stale detection
        save_lock({"session": "s-dead", "script": "deploy_web", "environment": "production",
                   "ts": time.time(), "pid": 1, "owner_pid": 4000000000, "owner_exe": "claude.exe"})
        check("dead owner pid is stale", decide_acquire(_REAL_BACKEND, "s-a") is None and (load_lock() or {}).get("session") == "s-a")

        me_exe = None
        if os.name == "nt":
            me_exe = ((_win_process_table() or {}).get(os.getpid()) or (None, None))[1]
        save_lock({"session": "s-live", "script": "deploy_web", "environment": "production",
                   "ts": time.time(), "pid": 1, "owner_pid": os.getpid(), "owner_exe": me_exe})
        check("live owner pid is honoured", decide_acquire(_REAL_BACKEND, "s-a") is not None)
        if me_exe:
            save_lock({"session": "s-reused", "script": "deploy_web", "environment": "production",
                       "ts": time.time(), "pid": 1, "owner_pid": os.getpid(), "owner_exe": "someother.exe"})
            check("reused pid (different image) is stale", decide_acquire(_REAL_BACKEND, "s-a") is None)

        save_lock({"session": "s-old", "script": "deploy_web", "environment": "production",
                   "ts": time.time(), "pid": 4000000000})
        check("old-format lock (no owner_pid) is TTL-only", decide_acquire(_REAL_BACKEND, "s-a") is not None)
        save_lock({"session": "s-old", "script": "deploy_web", "environment": "production",
                   "ts": time.time() - (TTL_MINUTES + 1) * 60, "pid": 4000000000})
        check("expired lock is stale", decide_acquire(_REAL_BACKEND, "s-a") is None)
    finally:
        clear_lock()
        os.environ.pop(LOCK_PATH_ENV, None)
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
    try:
        if "--release" in sys.argv:
            release()
        else:
            acquire()
    except Exception:
        sys.exit(0)  # fail open, always
