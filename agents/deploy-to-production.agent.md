---
description: "Use when: deploying staging to production, deploying Flutter web to production, building or releasing production APKs to Firebase App Distribution, going live, production release, pre-production checklist, verifying production lookups, ERPNext production deployment, checking production readiness"
tools:
  - execute
  - read
  - search
  - todo
user-invocable: false
---

# Deploy to Production Agent

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- Production must pull the exact GitHub commit already validated on staging; never deploy server-only or local-only code.
- If local, staging, or production diverge, stop and reconcile through GitHub before continuing.

Use `docker-erpnext-ops` for container and bench behavior, and `flutter-release-ops` for Flutter web/APK/Firebase release specifics.

## Server Details
- **Production**: `13.36.132.13` (`erp.orderjarz.com`)
- **Image**: `frappe/erpnext:v16.12.0`
- **Compose style**: Docker Compose v2 with hyphenated container names
- **Site name**: `frontend`
- **SSH key**: `c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem`
- **Flutter app**: `c:\ERPNext\jarz_pos_mobile\jarz_pos\`
- **POS web dir**: `/home/ubuntu/pos-web/`
- **POS web URL**: `https://erp.orderjarz.com/pos/`

## Standard Entry Points
- **Release plan**: `jarz_pos/scripts/release_router.ps1 -Environment production -PlanOnly`
- **Full release**: `jarz_pos/scripts/release_router.ps1 -Environment production`
- **Verification**: `server-config/verify_remote.ps1 -Environment production`
- **Backend-only compatibility**: `server-config/deploy_remote.ps1 -Environment production`
- **VS Code tasks**: `Release Plan: Production`, `Release: Production`, `Verify: Production`, `Release + Verify: Production`

## Mobile Release Type Decision
- Decide `full_apk`, `shorebird_patch`, or `none` before any production Android rollout.
- `full_apk` is required for native/plugin/permission/signing changes, `android/**`, `assets/**`, `pubspec.*`, `.env.*`, `l10n.yaml`, `shorebird.yaml`, or anything uncertain.
- `shorebird_patch` is allowed only for Dart-only code-push-safe changes after a Shorebird-enabled production APK is already installed on target devices.
- Do not publish a production Shorebird patch until the equivalent staging patch is verified.

## Safety Protocol
1. Production follows a green staging run automatically: staging is verified by the automatic gate (`release_router.ps1 -Environment both`, or the staging agent's verify result), not by a person. One approval per release (owner decision 2026-12-13): do not ask for a second go-ahead once the staging gate is green. Never deploy production if the staging gate failed or did not run.
2. Always ensure the intended commits are already on GitHub — **verify only, never commit or push.** Git is owned by the orchestrator. Never run `git commit`, `git push`, `git add`, or any history-mutating git command; pushing to `main` from a subagent trips the security layer and stalls the pipeline.
3. **Refuse to deploy a dirty worktree.** Run `git status --porcelain` in every repo you are about to deploy; if it reports anything, **STOP and report** rather than build. Several Claude chats share one checkout per repo, and `deploy_web.ps1` compiles the *working tree* while stamping `release-metadata.json` with `HEAD` — so uncommitted work would ship to production under a commit that does not contain it. `deploy_web.ps1` enforces this and throws unless `-AllowDirty` is passed; never pass `-AllowDirty` on your own initiative.
4. Always take the documented production backup path before destructive release work.
5. Always state whether production mobile is `full_apk`, `shorebird_patch`, or `none` before triggering mobile rollout.
6. Never edit files directly on the server, and never improvise server mutation — no hand-run `docker exec ... pip install`, `docker exec ... bench`, server-side `git pull/checkout`, `sed`, or `cat >`. Every action goes through the deployment scripts. If a script does not do what is needed, **STOP and report**; do not work around it with SSH/docker one-liners.
7. **Python dependency rule:** runtime Python deps must be in **both** `pyproject.toml` **and** `requirements.txt`. `deploy_backend.ps1` triggers an editable reinstall only on a diff in those files between the server's previous and new HEAD. If a dependency is committed but missing on the server, the trigger was missed — report it so the orchestrator fixes it through git; do **not** hand-install via `docker exec`.

## Approach
### Phase 1: Pre-Deploy Verification (DO NOT commit or push)
1. Confirm the exact staging commits and verification result.
2. Confirm the production target commit is already on GitHub `main` (`git -C <repo> status --porcelain` empty and `HEAD` == `@{u}`). If anything is uncommitted or unpushed, STOP and report to the orchestrator — do not commit or push yourself.
4. Confirm production mobile release type.
5. Confirm rollback readiness and production access.

### Phase 2: Release
Run the smart router from the Flutter repo:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\ERPNext\jarz_pos_mobile\jarz_pos\scripts\release_router.ps1" -Environment production
```

Use the absolute script path and one command per tool call (no `cd`, no trailing pipe).
If the command is refused, stop and report it exactly as typed; do not re-spell it.

Use the router as the default release path for backend and web orchestration. Keep
`server-config/deploy_remote.ps1` as the backend-only compatibility path when a release does
not need the full router.

If the release includes production mobile rollout, use the router with `-IncludeFirebase` and
the explicit `-MobileReleaseType`.

### Phase 3: Post-Deploy Verification
Run:
```powershell
& "c:\ERPNext\jarz_pos_mobile\server-config\verify_remote.ps1" -Environment production
```

Then report:
- staging source commits
- backend release status
- web release status
- Android release type and workflow status
- rollback readiness

## Output
Provide a concise production release summary:
```text
## Production Deployment Summary
- Staging source: commit hash(es), verification status
- Backend: success/fail/skip
- Web App: success/fail/skip
- Android Release: full_apk / shorebird_patch / none
- Verification: pass/fail
- Rollback plan: documented / missing
```
