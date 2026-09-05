# Codex tooling and migration record - 2026-09-06

## Persistent guidance

Root `C:/ERPNext/AGENTS.md` is generated from `templates/AGENTS.md` in this repo.
It directs future project tasks to this curated context and the old archive index.
No internal Codex memory database or Claude transcript was modified.

Canonical AI sources are in this independent `poparab/jarz-ai-tooling` repository.
`ai-sync.ps1 -Codex -WorkspaceOnly` updates workspace `.agents/skills`, `.codex/agents`,
`.codex/prompts`, `.codex/hooks` and root AGENTS.md. Without WorkspaceOnly, legacy
global skills/prompts are also synced. Claude settings remain a separate consumer.

Six shared skills: docker-erpnext-ops, erpnext-accounting,
flutter-clean-architecture, flutter-release-ops, frappe-doctype-patterns,
offline-first-patterns. At migration, workspace Docker/release copies differed
from canonical source; global release skill also differed. Prefer regenerated
workspace skills. The pre-existing release-skill edit remains owned by earlier work.

Sixteen role definitions exist; Codex exposes them in this session. Use active
delegation rules. Prompt files are reference templates, not proof that slash
commands are supported by every Codex client.

## Hooks

Existing Codex copies were stale Claude scripts: apply_patch supplied neither
Claude Edit nor file_path/new_string, and Claude `ask` is unsupported by Codex.
The adapter now translates multi-file patches, checks moved-file contents, reuses
current peer/layer isolation rules, surfaces destructive/concurrent-edit warnings,
and participates in the existing shared deploy lock's pre/post lifecycle.

Canonical source: `templates/codex/project-guard.py`, reusing guard modules from
`templates/claude/hooks`. Regression tests: `tests/test_codex_guard.py`.
The generated command uses an explicit discovered Python executable because
`python` was absent from the Codex sandbox PATH.

Limits: these are defense in depth. Shell-based edits bypass patch inspection;
inherited regex guards are not shell parsers. Claude `ask` results become advisory
context while deny decisions remain denies. Deploy lock acquisition in inherited
logic is not an OS mutex and has a TTL; failed/denied/interrupted tools may leave
a lock until owner death/expiry. Never assume a lock file proves exclusivity.
Complete/poll deployment commands normally and check real processes before cleanup.
The concurrent edit ledger is advisory and its inherited Git lookup may fail under
sandbox ownership rules; inspect status yourself before edits regardless.

**Activation:** Codex requires user review/trust of each changed hook definition.
Open `/hooks` in Codex CLI (or the available hook review UI), review the generated
project hooks and trust them, then start a fresh project task. This migration does
not write trust hashes or bypass review. Until trusted, follow AGENTS safeguards
manually; do not claim automatic protection is active merely because files exist.

Official behavior checked: [project instructions](https://learn.chatgpt.com/docs/agent-configuration/agents-md),
[hooks and trust](https://learn.chatgpt.com/docs/hooks).

## Available tools and corrected assumptions

GitHub and Sentry MCP tools were callable in the active tool catalog; browser,
shell, artifact and Codex task tools are also available. Availability is not a
claim that every connection was authenticated or exercised. Do not migrate secret
values or Claude permission allowlists.

PATH discovery found Git, GitHub CLI, PowerShell 7 (bundled), Windows PowerShell
5.1, Flutter/Dart at `C:/dev/flutter/bin`, WSL, SSH, Node/npm, and Shorebird.
Python is available through the bundled runtime (load_workspace_dependencies).
No `docker` or `firebase` executable was found on this sandbox PATH; use the WSL
helper/CI where appropriate. Older 'PowerShell 7 absent' notes are obsolete here.

Use UTF-8 explicitly. For Windows PowerShell 5.1 scripts, avoid non-ASCII string
literals in UTF-8 files without BOM and validate using Parser.ParseFile.
For Git ownership errors use an exact per-command safe.directory, never a wildcard.

## Scope of this migration

Reviewed root/Claude guidance, 232-topic memory index plus selected relevant full
notes, canonical skills/hooks/roles, eight repo histories/statuses, release
classifier and CI definitions. Saved curated facts and corrected stale claims.
No application source, database records, server state, release floor, credentials
or global approval/trust settings were changed. Android release class: `none`.
