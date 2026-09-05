"""Adapt the canonical Jarz Claude guards to Codex hook payloads.

Generated into .codex/hooks beside the unchanged canonical guard modules.
No approval/trust settings are written. Claude 'ask' results become advisory
context: Codex does not support that decision. Domain/concurrency denies remain
denies. Shell-based file writes are outside the file-patch guard's coverage.
"""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True


def module(name):
    path = Path(__file__).with_name(name + '.py')
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def invoke(guard, data):
    previous = sys.stdin
    output = io.StringIO()
    try:
        sys.stdin = io.StringIO(json.dumps(data))
        with contextlib.redirect_stdout(output):
            try:
                guard.main()
            except SystemExit as exc:
                if exc.code not in (None, 0):
                    raise
    finally:
        sys.stdin = previous
    return json.loads(output.getvalue()) if output.getvalue().strip() else None


def patch_edits(command, cwd):
    """Extract each patch destination and added text; ignore removed imports."""
    current = None
    for line in command.splitlines():
        match = re.match(r'^\*\*\* (Add|Update|Delete) File: (.+)$', line)
        if match:
            if current:
                yield current
            path = match[2]
            if not os.path.isabs(path):
                path = os.path.join(cwd, path)
            current = {'file_path': os.path.abspath(path), 'content': ''}
        elif line.startswith('*** Move to: ') and current:
            path = line[len('*** Move to: '):]
            # Moving a file also carries its existing imports to the new domain.
            old = Path(current['file_path'])
            existing = old.read_text(encoding='utf-8') if old.is_file() else ''
            yield current
            current = {'file_path': os.path.abspath(os.path.join(cwd, path)), 'content': existing}
        elif current and line.startswith('+'):
            current['content'] += line[1:] + '\n'
    if current:
        yield current


def decide(data):
    event = data.get('hook_event_name', 'PreToolUse')
    tool = data.get('tool_name', '')
    args = data.get('tool_input') or {}
    command = args if isinstance(args, str) else args.get('command', args.get('cmd', ''))
    session = data.get('session_id')
    responses = []
    shell = tool in ('Bash', 'PowerShell', 'exec_command')
    if event == 'PostToolUse':
        if shell and session:
            module('deploy-lock-guard').decide_release(command, session)
        return None
    if event != 'PreToolUse':
        return None
    if shell:
        normalized = dict(data, tool_name='Bash', tool_input={'command': command})
        responses.append(invoke(module('dangerous-commands-check'), normalized))
        if any((r or {}).get('hookSpecificOutput', {}).get('permissionDecision') == 'deny' for r in responses):
            return next(r for r in responses if r)
        if session:
            responses.append(module('deploy-lock-guard').decide_acquire(command, session))
    elif tool in ('apply_patch', 'Edit', 'Write', 'MultiEdit'):
        edits = patch_edits(command, data.get('cwd', os.getcwd())) if tool == 'apply_patch' else [args]
        isolation = module('domain-isolation-check')
        concurrent = module('concurrent-edit-guard')
        for edit in edits:
            payload = dict(data, tool_name='Write', tool_input=edit)
            result = invoke(isolation, payload)
            if result:
                return result
            if session:
                responses.append(invoke(concurrent, payload))
    notes = []
    for result in responses:
        specific = (result or {}).get('hookSpecificOutput', {})
        if specific.get('permissionDecision') == 'deny':
            return result
        if specific.get('permissionDecision') == 'ask':
            notes.append(specific['permissionDecisionReason'])
    if notes:
        return {'hookSpecificOutput': {'hookEventName': event, 'additionalContext':
            'Jarz project guard (advisory; follow current user authorization and app approval policy):\n' + '\n'.join(notes)}}
    return None


if __name__ == '__main__':
    try:
        result = decide(json.load(sys.stdin))
        if result:
            print(json.dumps(result))
    except Exception as exc:
        # Make guard failure visible instead of claiming an unchecked call passed.
        print(json.dumps({'systemMessage': 'Jarz guard could not complete: ' + type(exc).__name__ + '. Apply AGENTS.md safeguards manually.'}))
