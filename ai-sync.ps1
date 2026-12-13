<#
.SYNOPSIS
    Single-source sync: regenerate Claude Code and Codex AI tooling from the canonical
    GitHub Copilot ecosystem under jarz_pos_mobile/.github/.

.DESCRIPTION
    Canonical source of truth lives in .github/ (agents, skills, prompts, instructions,
    hooks) plus .github/templates/ (Claude/Codex-specific scaffolding). This script
    materializes the consumable artifacts each tool reads:

      Claude Code (workspace root C:\ERPNext):
        .claude/skills/<n>/        <- .github/skills/<n>/            (verbatim)
        .claude/agents/<n>.md      <- .github/agents/<n>.agent.md    (frontmatter remap)
        .claude/commands/<n>.md    <- .github/prompts/<n>.prompt.md  (command form)
        .claude/hooks/*.py         <- .github/templates/claude/hooks/ (Claude-native)
        .claude/settings.json      <- .github/templates/claude/settings.json
        CLAUDE.md                  <- .github/templates/CLAUDE.md

      Codex (user-global ~/.codex):
        ~/.codex/skills/<n>/       <- .github/skills/<n>/            (verbatim)
        ~/.codex/prompts/<n>.md    <- .github/prompts/<n>.prompt.md  (prompt form)
        AGENTS.md                  <- .github/templates/AGENTS.md

    Re-run after editing anything under .github/. Idempotent.

.PARAMETER Claude   Sync only Claude Code artifacts.
.PARAMETER Codex    Sync only Codex artifacts.
.PARAMETER WhatIf   Dry run: print actions without writing.

.EXAMPLE
    pwsh jarz_pos_mobile/.github/ai-sync.ps1            # sync both
    pwsh jarz_pos_mobile/.github/ai-sync.ps1 -Claude    # Claude only
    pwsh jarz_pos_mobile/.github/ai-sync.ps1 -WhatIf    # preview
#>
[CmdletBinding()]
param(
    [switch]$Claude,
    [switch]$Codex,
    [switch]$WorkspaceOnly,
    [switch]$NoSettings,
    [switch]$WhatIf
)

$ErrorActionPreference = 'Stop'
if (-not $Claude -and -not $Codex) { $Claude = $true; $Codex = $true }
if ($WorkspaceOnly) { $Claude = $false; $Codex = $true }

# --- Resolve roots ---------------------------------------------------------
$SourceRoot    = $PSScriptRoot                                   # ...\jarz_pos_mobile\.github
$RepoRoot      = Split-Path -Parent $SourceRoot                  # ...\jarz_pos_mobile
$WorkspaceRoot = Split-Path -Parent $RepoRoot                   # ...\ERPNext
$ClaudeRoot    = Join-Path $WorkspaceRoot '.claude'
$CodexHome     = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }

# Per-agent Claude tool grants (capability-based; Copilot tool names don't map 1:1).
$AgentTools = @{
    'jarz'                = 'Read, Grep, Glob, Edit, Write, Bash, Agent, WebFetch, WebSearch'
    'jarz-pos-api-dev'    = 'Read, Edit, Write, Grep, Glob'
    'jarz-pos-doctype'    = 'Read, Edit, Write, Grep, Glob'
    'jarz-pos-debugger'   = 'Read, Grep, Glob, Bash'
    'woo-api-dev'         = 'Read, Edit, Write, Grep, Glob'
    'woo-sync-debugger'   = 'Read, Grep, Glob, Bash'
    'flutter-feature-dev' = 'Read, Edit, Write, Grep, Glob, Bash'
    'test-suite-runner'   = 'Read, Grep, Glob, Bash'
    'flutter-offline'     = 'Read, Edit, Write, Grep, Glob'
    'deploy-to-staging'   = 'Read, Grep, Glob, Bash'
    'deploy-to-production'= 'Read, Grep, Glob, Bash'
    'transfer-to-staging' = 'Read, Grep, Glob, Bash'
    'refresh-staging'     = 'Read, Grep, Glob, Bash'
    'debug-server'        = 'Read, Grep, Glob, Bash'
    'code-reviewer'       = 'Read, Grep, Glob'
    'historical-sync'     = 'Read, Grep, Glob, Bash'
}
$DefaultTools = 'Read, Grep, Glob'

# Claude model per subagent. Without a `model:` line a subagent inherits the main
# thread's model (Opus), which is how domain agents ran on Opus by accident
# (usage audit 2026-12-13). Default every agent to Sonnet; list exceptions here.
$AgentModels = @{}
$DefaultModel = 'sonnet'

# Agents NOT emitted as Claude subagents: the main thread IS the @jarz orchestrator
# (routing lives in CLAUDE.md). jarz stays in .github/ for Copilot.
$ClaudeAgentExclude = @('jarz')

# --- Helpers ---------------------------------------------------------------
function Log($msg, $color = 'Gray') { Write-Host $msg -ForegroundColor $color }

function Ensure-Dir($path) {
    if ($WhatIf) { return }
    if (-not (Test-Path $path)) { New-Item -ItemType Directory -Force -Path $path | Out-Null }
}

$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
function Read-Text($path) { return [System.IO.File]::ReadAllText($path) }  # UTF-8 w/ BOM detection
function Write-Target($path, $content) {
    if ($WhatIf) { Log "  [dry-run] write $path" 'DarkGray'; return }
    Ensure-Dir (Split-Path -Parent $path)
    [System.IO.File]::WriteAllText($path, $content, $Utf8NoBom)  # UTF-8 without BOM
    Log "  wrote $path" 'DarkGray'
}

function Copy-TreeFresh($src, $dst) {
    if ($WhatIf) { Log "  [dry-run] copy tree $src -> $dst" 'DarkGray'; return }
    $resolvedDst = [IO.Path]::GetFullPath($dst)
    $allowedRoots = @($WorkspaceRoot, $CodexHome) | ForEach-Object { [IO.Path]::GetFullPath($_).TrimEnd('\') + '\' }
    if (-not ($allowedRoots | Where-Object { $resolvedDst.StartsWith($_, [StringComparison]::OrdinalIgnoreCase) })) {
        throw "Sync target outside workspace/Codex home: $resolvedDst"
    }
    if (Test-Path -LiteralPath $resolvedDst) { Remove-Item -LiteralPath $resolvedDst -Recurse -Force }
    Ensure-Dir (Split-Path -Parent $dst)
    Copy-Item -Recurse -Force $src $dst
    Log "  synced $dst" 'DarkGray'
}

# Split YAML frontmatter from markdown body. Returns @{ Desc; Body }.
function Parse-Doc($text) {
    $desc = ''
    $text = $text.TrimStart([char]0xFEFF)   # strip UTF-8 BOM so frontmatter regex anchors
    $body = $text
    if ($text -match '(?s)^---\s*\r?\n(.*?)\r?\n---\s*\r?\n(.*)$') {
        $fm = $Matches[1]
        $body = $Matches[2]
        foreach ($line in ($fm -split "`r?`n")) {
            if ($line -match '^\s*description:\s*(.+?)\s*$') { $desc = $Matches[1] }
        }
    }
    return @{ Desc = $desc; Body = $body }
}

function PlaceholderToAngles($text) {
    return [regex]::Replace($text, '\{\{\s*(.*?)\s*\}\}', '<$1>')
}

# --- Sync: skills (shared verbatim) ----------------------------------------
function Sync-Skills($targets) {
    $skillsSrc = Join-Path $SourceRoot 'skills'
    if (-not (Test-Path $skillsSrc)) { return }
    foreach ($skill in Get-ChildItem -Directory $skillsSrc) {
        foreach ($t in $targets) {
            Copy-TreeFresh $skill.FullName (Join-Path $t $skill.Name)
        }
    }
}

# --- Sync: Claude agents ---------------------------------------------------
function Sync-Agents {
    $agentsSrc = Join-Path $SourceRoot 'agents'
    $agentsDst = Join-Path $ClaudeRoot 'agents'
    if (-not (Test-Path $agentsSrc)) { return }
    foreach ($f in Get-ChildItem -File -Filter '*.agent.md' $agentsSrc) {
        $name = $f.Name -replace '\.agent\.md$', ''
        if ($ClaudeAgentExclude -contains $name) {
            $stale = Join-Path $agentsDst "$name.md"
            if ((-not $WhatIf) -and (Test-Path $stale)) { Remove-Item $stale; Log "  removed $stale (excluded from Claude)" 'DarkGray' }
            continue
        }
        $doc  = Parse-Doc (Read-Text $f.FullName)
        $tools = if ($AgentTools.ContainsKey($name)) { $AgentTools[$name] } else { $DefaultTools }
        $desc = if ($doc.Desc) { $doc.Desc } else { "`"Jarz POS $name agent`"" }
        $model = if ($AgentModels.ContainsKey($name)) { $AgentModels[$name] } else { $DefaultModel }
        $fm = "---`nname: $name`ndescription: $desc`ntools: $tools`nmodel: $model`n---`n"
        Write-Target (Join-Path $agentsDst "$name.md") ($fm + $doc.Body)
    }
}

# --- Sync: prompts -> Claude commands and Codex prompts --------------------
$PromptPreamble = @'
Act as the **jarz** orchestrator (see CLAUDE.md / AGENTS.md). Use the user's input
($ARGUMENTS) to fill the template below, then classify the request by domain and route
to the matching role/subagent. Honor environment-parity and domain-isolation rules.

'@

function Sync-Prompts($doClaude, $doCodex) {
    $promptsSrc = Join-Path $SourceRoot 'prompts'
    if (-not (Test-Path $promptsSrc)) { return }
    $cmdDst   = Join-Path $ClaudeRoot 'commands'
    $codexDst = if ($WorkspaceOnly) { Join-Path $WorkspaceRoot '.codex\prompts' } else { Join-Path $CodexHome 'prompts' }
    foreach ($f in Get-ChildItem -File -Filter '*.prompt.md' $promptsSrc) {
        $name = $f.Name -replace '\.prompt\.md$', ''
        $doc  = Parse-Doc (Read-Text $f.FullName)
        $body = PlaceholderToAngles $doc.Body
        $desc = if ($doc.Desc) { $doc.Desc } else { "`"$name`"" }
        if ($doClaude) {
            $fm = "---`ndescription: $desc`nargument-hint: [details to fill the template]`n---`n"
            Write-Target (Join-Path $cmdDst "$name.md") ($fm + $PromptPreamble + $body)
        }
        if ($doCodex) {
            $hdr = "# /$name`n`n_$($desc.Trim('"'))_`n`n"
            Write-Target (Join-Path $codexDst "$name.md") ($hdr + $PromptPreamble + $body)
        }
    }
}

# --- Sync: hooks + settings + root instruction files -----------------------
function Sync-ClaudeScaffold {
    $tpl = Join-Path $SourceRoot 'templates'
    # hooks
    $hooksSrc = Join-Path $tpl 'claude\hooks'
    $hooksDst = Join-Path $ClaudeRoot 'hooks'
    if (Test-Path $hooksSrc) {
        foreach ($h in Get-ChildItem -File -Filter '*.py' $hooksSrc) {
            Write-Target (Join-Path $hooksDst $h.Name) (Read-Text $h.FullName)
        }
    }
    # settings.json (inject absolute hooks dir, forward-slash to avoid JSON escaping)
    $settingsSrc = Join-Path $tpl 'claude\settings.json'
    if ((-not $NoSettings) -and (Test-Path $settingsSrc)) {
        $hooksDirFwd = ($hooksDst -replace '\\', '/')
        $settings = (Read-Text $settingsSrc) -replace '__CLAUDE_HOOKS_DIR__', $hooksDirFwd
        Write-Target (Join-Path $ClaudeRoot 'settings.json') $settings
    }
    elseif ($NoSettings) {
        Log '  (skipped settings.json — write separately)' 'DarkGray'
    }
    # CLAUDE.md
    $claudeMd = Join-Path $tpl 'CLAUDE.md'
    if (Test-Path $claudeMd) {
        Write-Target (Join-Path $WorkspaceRoot 'CLAUDE.md') (Read-Text $claudeMd)
    }
}

function Sync-CodexScaffold {
    $agentsMd = Join-Path $SourceRoot 'templates\AGENTS.md'
    if (Test-Path $agentsMd) {
        Write-Target (Join-Path $WorkspaceRoot 'AGENTS.md') (Read-Text $agentsMd)
    }
    # Keep workspace skills current even when global copies already exist.
    Sync-Skills @((Join-Path $WorkspaceRoot '.agents\skills'))
    foreach ($f in Get-ChildItem -File -Filter '*.agent.md' (Join-Path $SourceRoot 'agents')) {
        $name = $f.Name -replace '\.agent\.md$', ''
        $doc = Parse-Doc (Read-Text $f.FullName)
        $desc = $doc.Desc.Trim('"')
        $toml = 'name = ' + (ConvertTo-Json -InputObject $name -Compress) + "`n" +
            'description = ' + (ConvertTo-Json -InputObject $desc -Compress) + "`n" +
            'developer_instructions = ' + (ConvertTo-Json -InputObject $doc.Body -Compress) + "`n"
        Write-Target (Join-Path $WorkspaceRoot ".codex\agents\$name.toml") $toml
    }
    $codexHooks = Join-Path $WorkspaceRoot '.codex\hooks'
    foreach ($h in Get-ChildItem -File -Filter '*.py' (Join-Path $SourceRoot 'templates\claude\hooks')) {
        Write-Target (Join-Path $codexHooks $h.Name) (Read-Text $h.FullName)
    }
    Write-Target (Join-Path $codexHooks 'project-guard.py') (Read-Text (Join-Path $SourceRoot 'templates\codex\project-guard.py'))
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    $pythonPath = if ($pythonCommand) { $pythonCommand.Source } else {
        Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
    }
    if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Python runtime missing; cannot generate runnable Codex hooks.' }
    $hookCommand = '"' + ($pythonPath -replace '\\','/') + '" "' + ((Join-Path $codexHooks 'project-guard.py') -replace '\\','/') + '"'
    $pre = @{ matcher = 'Bash|PowerShell|exec_command|apply_patch|Edit|Write|MultiEdit'; hooks = @(@{type='command'; command=$hookCommand; timeout=20}) }
    $post = @{ matcher = 'Bash|PowerShell|exec_command'; hooks = @(@{type='command'; command=$hookCommand; timeout=20}) }
    $hookConfig = @{description='Jarz project guards adapted for Codex; review changed definitions in /hooks.'; hooks=@{PreToolUse=@($pre); PostToolUse=@($post)}}
    Write-Target (Join-Path $WorkspaceRoot '.codex\hooks.json') ($hookConfig | ConvertTo-Json -Depth 8)
}

# --- Run -------------------------------------------------------------------
Log "ai-sync: source=$SourceRoot" 'Cyan'
Log "         workspace=$WorkspaceRoot  codex=$CodexHome" 'Cyan'
if ($WhatIf) { Log '         (dry run — no files written)' 'Yellow' }

if ($Claude) {
    Log 'Claude Code:' 'Green'
    Sync-Skills @((Join-Path $ClaudeRoot 'skills'))
    Sync-Agents
    Sync-Prompts $true $false
    Sync-ClaudeScaffold
}
if ($Codex) {
    Log 'Codex:' 'Green'
    if (-not $WorkspaceOnly) { Sync-Skills @((Join-Path $CodexHome 'skills')) }
    Sync-Prompts $false $true
    Sync-CodexScaffold
}
Log 'ai-sync: done.' 'Cyan'
