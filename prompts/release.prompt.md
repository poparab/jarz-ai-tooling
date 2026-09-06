---
description: "Plan and run the canonical staging or production release flow through the smart release router"
agent: "jarz"
---

# Release

Use `jarz_pos/scripts/release_router.ps1` as the default release entrypoint for staging or
production. Use the `flutter-release-ops` skill for Android workflow details and
`docker-erpnext-ops` for backend/web deploy behavior.

## Environment
<!-- staging OR production. Production is gated and requires explicit confirmation. -->
{{ ENVIRONMENT }}

## Release Type
<!-- auto OR full_apk OR shorebird_patch OR none -->
{{ RELEASE_TYPE }}

## Release Notes
{{ RELEASE_NOTES }}

## Plan Only
<!-- true to inspect the release plan without executing it -->
{{ PLAN_ONLY }}

## Steps
0. Read the manifest first: `python .claude/hooks/wip-manifest.py --report`. Deploy the
   **integration cut** it names for each repo, pinned with `-Commit <that sha>` — never
   the branch tip. A repo with no cut, or with commits sitting past its cut, is not
   releasable: run `/integrate` for it (or say it is pending) rather than shipping
   whatever `origin/main` has become. If a peer session is still mid-topic, its
   unpushed work is simply not in this release; say so.
1. Confirm the intended commit is pushed to `main` and matches the release target.
2. Start from `jarz_pos/scripts/release_router.ps1 -Environment <env> -PlanOnly` unless the user explicitly asked to execute immediately.
3. Reconcile the requested mobile release type with `scripts/classify_mobile_release.ps1`.
4. Execute `jarz_pos/scripts/release_router.ps1 -Environment <env>` as the default path. For production mobile rollout, add `-IncludeFirebase` and the explicit `-MobileReleaseType`.
5. Run `server-config/verify_remote.ps1 -Environment <env>` after release work completes, and report backend, web, Android, and verification outcomes separately.
