# AI Tooling — single source, three consumers

This project's AI assist config (agents, skills, prompts, instructions, hooks) is authored
**once** under `jarz_pos_mobile/.github/` and synced out to each tool. Edit the canonical
source here, then run the sync — never hand-edit the generated copies.

## Canonical source (edit these)
```
.github/
├── agents/*.agent.md            # 16 agents (orchestrator @jarz + domain subagents)
├── skills/<name>/SKILL.md       # 6 skills (+ references/)
├── prompts/*.prompt.md          # 7 prompts
├── instructions/*.instructions.md   # path-scoped conventions (reference)
├── hooks/                       # original Copilot hooks (kept for Copilot)
└── templates/                   # Claude/Codex-specific scaffolding
    ├── CLAUDE.md                # -> C:\ERPNext\CLAUDE.md
    ├── AGENTS.md                # -> C:\ERPNext\AGENTS.md
    └── claude/
        ├── settings.json        # -> .claude/settings.json (hooks + allowlist)
        └── hooks/*.py           # Claude-native PreToolUse guards
```

## Consumers (generated — do not edit)
| Tool | Location | What lands there |
|---|---|---|
| **GitHub Copilot** | `.github/` (native) | agents, skills, prompts, instructions, hooks — unchanged |
| **Claude Code** | `C:\ERPNext\.claude\` + `C:\ERPNext\CLAUDE.md` | skills, agents, commands, hooks, settings.json |
| **Codex** | workspace `.agents/skills`, `.codex/{agents,hooks,prompts}`, root `AGENTS.md`; optional global copies | skills, roles, compatible hooks, memory routing |

## Sync command
```powershell
pwsh jarz_pos_mobile/.github/ai-sync.ps1            # both tools
pwsh jarz_pos_mobile/.github/ai-sync.ps1 -Claude    # Claude only
pwsh jarz_pos_mobile/.github/ai-sync.ps1 -Codex     # Codex only
pwsh jarz_pos_mobile/.github/ai-sync.ps1 -Codex -WorkspaceOnly # no global or Claude writes
pwsh jarz_pos_mobile/.github/ai-sync.ps1 -WhatIf    # preview, write nothing
```
Both tools are launched from `C:\ERPNext`, so the generated `.claude/`, `CLAUDE.md`, and
`AGENTS.md` sit at the workspace root where each tool auto-loads them. Codex skills/prompts
are user-global under `~/.codex`.

## How to add/change things
- **New skill** → add `.github/skills/<name>/SKILL.md`, run sync. Appears in Claude + Codex.
- **New agent** → add `.github/agents/<name>.agent.md`; add its Claude tool grant to the
  `$AgentTools` map in `ai-sync.ps1`; run sync. (Codex surfaces agents as roles in AGENTS.md.)
- **New prompt** → add `.github/prompts/<name>.prompt.md`, run sync → `/name` in Claude and
  `~/.codex/prompts/name.md` in Codex.
- **Routing / topology change** → edit `templates/CLAUDE.md` and `templates/AGENTS.md`, run sync.
- **Hook logic** → edit `templates/claude/hooks/*.py`, run sync.

## What does NOT carry across
- Codex supports roles/subagents and lifecycle hooks in current clients. Follow the
  active session's delegation rules. `templates/codex/project-guard.py` translates
  shell/apply_patch payloads into canonical guard inputs. Claude `ask` becomes
  advisory context; denies remain denies. Changed hook definitions require user
  review/trust; sync does not write trust hashes or approval settings.
- Agent `tools:` are re-derived per tool (Copilot tool names don't map to Claude). The grants
  live in the `$AgentTools` map in `ai-sync.ps1`, not in the source frontmatter.

## Conversion notes
- `SKILL.md` frontmatter (`name` + `description`) is identical across all three tools → copied verbatim.
- Agents: source `description` reused; `name` set from filename; `tools` from the map; body verbatim.
- Prompts: `{{ VAR }}` placeholders become `<VAR>` fill-ins; an orchestrator preamble + `$ARGUMENTS` is prepended.
- Claude hooks read Claude's payload (`tool_name`/`tool_input`, tools `Bash`/`Edit`/`Write`).
- Codex patches use `tool_name=apply_patch` and `tool_input.command`. The adapter
  checks every destination, including moves. Shell edits bypass patch inspection.
  Run `tests/test_codex_guard.py` after adapter changes. See `context/tooling.md`
  for activation, coverage and deploy-lock limitations.
- Codex workspace skills/roles are always refreshed. `-WorkspaceOnly` also puts
  prompt references in `.codex/prompts` and skips legacy global skills/prompts.
  Slash-command availability depends on the client; files are always readable.
- Curated project memory lives in `context/`, linked from root AGENTS.md. Historical
  Claude notes remain local, discoverable through `context/claude-memory-index.md`.
