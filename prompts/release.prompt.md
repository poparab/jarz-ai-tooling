---
description: "Plan and run the canonical staging or production release flow through the smart release router"
agent: "jarz"
---

# Release

Use `jarz_pos/scripts/release_router.ps1` as the default release entrypoint for staging or
production. Use the `flutter-release-ops` skill for Android workflow details and
`docker-erpnext-ops` for backend/web deploy behavior.

## Environment
<!-- both (default: staging rehearsal + automatic gate + production, ONE approval) OR staging OR production. -->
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
2. Show the combined plan once: `jarz_pos/scripts/release_router.ps1 -Environment both -PlanOnly`, and ask for **one** approval (owner decision 2026-12-13). If the user already said "ship"/"release" with the pins, that is the approval.
3. Reconcile the requested mobile release type with `scripts/classify_mobile_release.ps1`.
4. Execute `jarz_pos/scripts/release_router.ps1 -Environment both` (in the background: it can exceed 10 min). It deploys staging, runs the automatic staging gate, and goes on to production with no second approval. Nobody reviews staging by hand; do not pause for it. For production mobile rollout, add `-IncludeFirebase` and the explicit `-MobileReleaseType`.
5. If the staging gate fails, production was NOT deployed: report the failing check and stop. Never weaken or skip the gate.
6. Report backend, web, Android, gate and verification outcomes separately, and the phase timings from `C:\ERPNext\.scratch\release-timing\releases.jsonl`.
