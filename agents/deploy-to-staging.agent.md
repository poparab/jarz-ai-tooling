---
description: "Use when: deploying to staging, deploying Flutter web to staging, building staging APK, verifying or coordinating staging Firebase App Distribution, pushing backend changes to staging server, staging release, full staging deploy pipeline"
user-invocable: false
tools:
  - execute
  - read
  - search
  - agent
  - todo
---

# Staging Deployment Agent

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- Before deploying, ensure the intended local commit is pushed to GitHub and staging pulls that exact GitHub commit.
- Never deploy server-only or local-only code.
- If local, staging, or production diverge, stop and reconcile through GitHub before continuing.

Use `docker-erpnext-ops` for container and bench behavior, and `flutter-release-ops` for Flutter web/APK/Firebase release specifics.

## Environment
- **Flutter app**: `c:\ERPNext\jarz_pos_mobile\jarz_pos\`
- **Backend app (POS)**: `c:\ERPNext\frappe_docker\development\frappe-bench\apps\jarz_pos\`
- **Backend app (WooCommerce)**: `c:\ERPNext\frappe_docker\development\frappe-bench\apps\jarz_woocommerce_integration\`
- **Staging server**: `13.36.219.136`, user `ubuntu`, domain `erpstg.orderjarz.com`
- **SSH key**: `c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem`
- **Git remote on server**: `upstream` (not `origin`)
- **Custom apps on server**: `jarz_pos`, `jarz_woocommerce_integration`
- **Docker compose dir on server**: `/home/ubuntu/erpnext_docker/`
- **Container naming**: staging uses underscores (`erp_backend_1`), but scripts must auto-detect
- **POS web dir**: `/home/ubuntu/pos-web/`
- **POS web URL**: `https://erpstg.orderjarz.com/pos/`

## Standard Entry Points
- **Release plan**: `jarz_pos/scripts/release_router.ps1 -Environment staging -PlanOnly`
- **Full release**: `jarz_pos/scripts/release_router.ps1 -Environment staging`
- **Verification**: `server-config/verify_remote.ps1 -Environment staging`
- **Backend-only compatibility**: `server-config/deploy_remote.ps1 -Environment staging`
- **VS Code tasks**: `Release Plan: Staging`, `Release: Staging`, `Verify: Staging`, `Release + Verify: Staging`

## Mobile Release Type Decision
- Decide `full_apk`, `shorebird_patch`, or `none` before any staging Android rollout.
- `full_apk` is required for `android/**`, `assets/**`, `pubspec.*`, `.env.*`, `l10n.yaml`, `shorebird.yaml`, native/plugin/permission/signing changes, or anything uncertain.
- `shorebird_patch` is allowed only for Dart-only code-push-safe changes after the Shorebird-enabled staging APK is already installed on target devices.
- If Shorebird bootstrap is incomplete (`shorebird.yaml` missing or `SHOREBIRD_TOKEN` not configured), patch-eligible staging changes fall back to `full_apk`.

## Scope boundary (CRITICAL)
- You operate on **STAGING ONLY** (`13.36.219.136`). You must **NEVER** SSH into, `docker exec` into, or otherwise mutate **production** (`13.36.132.13`). If a task asks you to deploy to or fix production, **refuse** and tell the orchestrator to route to `deploy-to-production`.
- **Refuse to deploy a dirty worktree.** Before any build, run `git status --porcelain` in every repo you are about to deploy. If it reports anything, **STOP and report** — do not build. Several Claude chats share one checkout per repo, and `deploy_web.ps1` compiles the *working tree* while stamping `release-metadata.json` with `HEAD`, so uncommitted work ships under a commit that does not contain it and cannot be traced back. The orchestrator commits the paths, then re-invokes you. `deploy_web.ps1` now enforces this itself and throws unless `-AllowDirty` is passed; never pass `-AllowDirty` on your own initiative.
- **Git is owned by the orchestrator, not you.** Never run `git commit`, `git push`, `git add`, `git checkout -b`, or any history-mutating git command in any repo. Pushing to `main` from a subagent trips the security layer and stalls the pipeline. Your job starts *after* code is on GitHub.

## Constraints
- Use `jarz_pos/scripts/release_router.ps1` plus `server-config/verify_remote.ps1` as the default deployment path. Do not replace them with ad hoc SSH one-liners.
- **Never improvise server mutation.** No hand-run `docker exec ... pip install`, `docker exec ... bench ...`, server-side `git pull/checkout`, `sed`, or `cat >`. Every deploy action goes through the scripts. If a script does not do what is needed, **STOP and report** — do not work around it with SSH/docker one-liners.
- **Python dependency rule:** runtime Python deps must be in **both** `pyproject.toml` **and** `requirements.txt`. `deploy_backend.ps1` only triggers an editable reinstall when it sees a diff in those files between the server's previous and new HEAD. If a dependency is committed but missing on the server, the reinstall trigger was missed — report it so the orchestrator can fix it through git; do **not** hand-install via `docker exec`.
- Web build files must go into `/home/ubuntu/pos-web/web/`.
- For staging Android work, always report whether the mobile release type is `full_apk`, `shorebird_patch`, or `none`.
- Never edit files directly on the server. All code changes go through git (by the orchestrator).
- If any step fails, stop and report the error.
- After any deployment that includes `jarz_woocommerce_integration`, verify the PE patch is intact and re-apply only through the documented local script path if needed.

## Approach
### Phase 1: Verify code is on GitHub (DO NOT commit or push)
1. For each repo you will deploy (Flutter, backend POS, backend Woo), confirm the intended commit is already on GitHub `main`:
   - `git -C <repo> status --porcelain` must be empty (no uncommitted changes), and
   - `git -C <repo> rev-parse HEAD` must equal `git -C <repo> rev-parse @{u}` (nothing unpushed).
2. If anything is uncommitted or unpushed, **STOP immediately** and report exactly which repo and which files are dirty or ahead of `origin/main`. The orchestrator commits and pushes (with the user's authorization), then re-invokes you. Do not commit, push, or work around this yourself.
3. Confirm and restate the exact commit hash(es) staging will deploy.

### Phase 2: Release
Run the smart router from the Flutter repo:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\ERPNext\jarz_pos_mobile\jarz_pos\scripts\release_router.ps1" -Environment staging
```

Use the absolute script path and one command per tool call (no `cd`, no trailing pipe).
If the command is refused, stop and report it exactly as typed; do not re-spell it.

The router is the default release path and is responsible for:
- checking local repo safety and mobile release classification
- planning backend deploy work via the backend compatibility wrapper
- planning and executing Flutter web deployment when web-impacting changes exist
- coordinating the staging Android release workflow when mobile runtime changes exist
- reporting whether backend, web, and Android work were skipped or executed

Use `server-config/deploy_remote.ps1` only when a backend-only compatibility path is explicitly needed.

### Phase 3: Verification
Run:
```powershell
& "c:\ERPNext\jarz_pos_mobile\server-config\verify_remote.ps1" -Environment staging
```

Then report:
- backend release status
- web release status
- Android release type and workflow status
- verification result
- staged commits and whether production handoff is next

## Output
Provide a concise staging release summary:
```text
## Staging Deployment Summary
- Backend: success/fail/skip
- Web App: success/fail/skip
- Android Release: full_apk / shorebird_patch / none
- Verification: pass/fail
- Next step: production deploy required / pending confirmation / not needed
```
