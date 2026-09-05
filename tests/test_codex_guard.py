"""Exercise real Codex payloads without touching project locks or source files."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class CodexGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.workspace = Path(self.temp.name)
        hooks = self.workspace / '.codex' / 'hooks'
        hooks.mkdir(parents=True)
        for source in (ROOT / 'templates/claude/hooks').glob('*.py'):
            shutil.copyfile(source, hooks / source.name)
        target = hooks / 'project-guard.py'
        shutil.copyfile(ROOT / 'templates/codex/project-guard.py', target)
        spec = importlib.util.spec_from_file_location('guard', target)
        self.guard = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.guard)

    def call(self, command, tool='Bash', **extra):
        return self.guard.decide(dict(hook_event_name='PreToolUse', tool_name=tool,
            tool_input={'command': command}, cwd=str(self.workspace), **extra))

    def test_benign_read(self):
        self.assertIsNone(self.call('git status --short'))

    def test_scoped_commit(self):
        self.assertIsNone(self.call('git commit -m "fix" -- app.py'))

    def test_shared_index_commit_denied(self):
        result = self.call('git commit -m "fix"')
        self.assertEqual(result['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_unsupported_ask_is_visible_advisory(self):
        result = self.call('git push --force origin main')['hookSpecificOutput']
        self.assertIn('additionalContext', result)
        self.assertNotIn('permissionDecision', result)

    def test_patch_denies_cross_import_in_second_file(self):
        result = self.call('*** Begin Patch\n*** Add File: notes.txt\n+ok\n'
            '*** Add File: apps/jarz_pos/example.py\n+from jarz_woocommerce_integration import api\n*** End Patch', 'apply_patch')
        self.assertEqual(result['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_removing_forbidden_import_is_allowed(self):
        result = self.call('*** Begin Patch\n*** Update File: apps/jarz_pos/example.py\n'
            '-from jarz_woocommerce_integration import api\n+import frappe\n*** End Patch', 'apply_patch')
        self.assertIsNone(result)

    def test_courier_layering(self):
        self.assertIsNone(self.call('*** Add File: apps/jarz_courier/example.py\n+import jarz_pos', 'apply_patch'))
        result = self.call('*** Add File: apps/jarz_pos/example.py\n+import jarz_courier', 'apply_patch')
        self.assertEqual(result['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_move_checks_existing_content_at_destination(self):
        source = self.workspace / 'old.py'
        source.write_text('import jarz_woocommerce_integration\n', encoding='utf-8')
        result = self.call('*** Update File: old.py\n*** Move to: apps/jarz_pos/new.py', 'apply_patch')
        self.assertEqual(result['hookSpecificOutput']['permissionDecision'], 'deny')

    def test_lock_lifecycle_and_plan(self):
        lock = self.workspace / 'isolated.lock'
        command = 'powershell -File "C:/x/deploy_backend.ps1" -Environment staging -Commit abc'
        with patch.dict(os.environ, {'DEPLOY_LOCK_GUARD_LOCK_PATH': str(lock)}):
            self.assertIsNone(self.call(command + ' -PlanOnly', session_id='a'))
            self.assertFalse(lock.exists())
            self.assertIsNone(self.call(command, session_id='a'))
            self.assertTrue(lock.exists())
            # Old-format active holder uses TTL, avoiding transient test process owners.
            held = json.loads(lock.read_text())
            held.pop('owner_pid', None)
            lock.write_text(json.dumps(held))
            self.assertEqual(self.call(command, session_id='b')['hookSpecificOutput']['permissionDecision'], 'deny')
            self.guard.decide(dict(hook_event_name='PostToolUse', tool_name='Bash',
                tool_input={'command': command}, session_id='b'))
            self.assertTrue(lock.exists())
            self.guard.decide(dict(hook_event_name='PostToolUse', tool_name='Bash',
                tool_input={'command': command}, session_id='a'))
            self.assertFalse(lock.exists())


if __name__ == '__main__':
    unittest.main()
