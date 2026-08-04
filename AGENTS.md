# Jarz POS — Agent Registry

## Environment Parity (CRITICAL)

- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- The only valid source-change path is: local edit -> commit -> push to GitHub -> pull/deploy on staging -> pull/deploy on production.
- Do not treat work as complete while any task-relevant change exists only locally or only on a server.
- If local, staging, or production diverge, stop and reconcile them through GitHub before continuing.
- Never keep server-only hotfixes or local-only deployable changes outside version control.

## After-Finish Release Handoff

- At the end of every task, inspect the touched areas before closing: backend/Frappe/Woo/Python/DocType, Flutter web, Android/mobile, docs/tooling, or mixed.
- If a task changes backend/Frappe/Woo/Python/DocType behavior, the expected finish path is: commit/push -> staging deploy -> staging verify -> production deploy -> production verify. If a production safety gate blocks immediate execution, stop at that gate and state that production deployment is pending confirmation.
- If a task changes Flutter/mobile behavior, classify Android release as `full_apk`, `shorebird_patch`, or `none` before closing.
- `full_apk` means commit/push and ship the tester release through Firebase App Distribution.
- `shorebird_patch` means commit/push and publish the Android patch only after confirming the target devices already have a Shorebird-enabled APK installed.
- `none` must still be stated explicitly when Flutter work does not require an Android rollout.
- Mixed backend + Flutter work must complete both the backend deployment path and the Flutter release classification/handoff path.

## Architecture

Single orchestrator (`@jarz`) with domain-isolated subagents. All subagents have `user-invocable: false`.

```
@jarz (Tech Lead Orchestrator)
├── JARZ POS BACKEND
│   ├── jarz-pos-api-dev
│   ├── jarz-pos-doctype
│   └── jarz-pos-debugger
├── WOOCOMMERCE
│   ├── woo-api-dev
│   └── woo-sync-debugger
├── FLUTTER APP
│   ├── flutter-feature-dev
│   ├── test-suite-runner
│   └── flutter-offline
└── CROSS-CUTTING
    ├── deploy-to-staging
    ├── deploy-to-production
    ├── transfer-to-staging
    ├── refresh-staging
    ├── debug-server
    └── code-reviewer
```

Release orchestration lives under the cross-cutting deploy agents. They own backend deploys, Flutter web deploys to `/home/ubuntu/pos-web`, and APK release/distribution flows for staging and production.

## Domain Isolation

- `jarz_pos` and `jarz_woocommerce_integration` are INDEPENDENT — zero imports between them
- Flutter app consumes backend via HTTP only
- Subagents are hard-scoped to their domain's file paths
- Hooks enforce isolation at the file-edit level

## Execution Style

- Parallelize independent reads, searches, validations, and domain-isolated subtasks whenever there is no risk of contradictory edits, conflicting side effects, or ordering-sensitive behavior.
- Keep work sequential when tasks touch the same mutable surface, rely on prior outputs, or could hide failures by running concurrently.
- For multi-domain work, prefer parallel subagents after the shared contract is fixed.

## Agent Details

| Agent | Domain | Purpose | Tools | User-Invocable |
|-------|--------|---------|-------|----------------|
| `jarz` | ALL | Orchestrator — classifies, routes, merges | read, search, agent, edit, execute, todo, web | YES |
| `jarz-pos-api-dev` | POS Backend | API endpoints, services, business logic | read, edit, search | No |
| `jarz-pos-doctype` | POS Backend | DocTypes, schemas, hooks, fixtures | read, edit, search | No |
| `jarz-pos-debugger` | POS Backend | Debug invoices, GL, payments, settlements | read, search, execute | No |
| `woo-api-dev` | WooCommerce | Sync services, webhooks, API endpoints | read, edit, search | No |
| `woo-sync-debugger` | WooCommerce | Debug order sync pipeline | read, search, execute | No |
| `flutter-feature-dev` | Flutter | Feature modules, UI, architecture | read, edit, search, execute | No |
| `test-suite-runner` | Flutter + Backend | Run/debug all tests (unit, contract, golden, stress, GL verification) | read, search, execute, todo | No |
| `flutter-offline` | Flutter | Offline-first, Hive, sync | read, edit, search | No |
| `deploy-to-staging` | Cross-cutting | Deploy staging backend, Flutter web, and staging APK/Firebase releases | execute, read, search, agent, todo | No |
| `deploy-to-production` | Cross-cutting | Deploy production backend/web and gated production APK/Firebase releases | execute, read, search, todo | No |
| `transfer-to-staging` | Cross-cutting | Convert prod AMI clone to staging | execute, read, search, todo | No |
| `refresh-staging` | Cross-cutting | Refresh staging DB from production via bench backup + SCP + restore + git sync | execute, read, search, todo | No |
| `debug-server` | Cross-cutting | Server logs, health, SSH diagnostics | execute, read, search | No |
| `code-reviewer` | Cross-cutting | Code review, security, pattern compliance | read, search | No |

## Shared Skills

| Skill | Scope | Use When |
|-------|-------|----------|
| `docker-erpnext-ops` | Cross-cutting | Docker compose operations, bench commands, container troubleshooting on staging or production |
| `erpnext-accounting` | POS Backend | GL entries, settlement issues, payment entries, courier outstanding, accounting regressions |
| `flutter-clean-architecture` | Flutter | Feature modules, Riverpod providers, GoRouter routes, repositories, clean architecture scaffolding |
| `frappe-doctype-patterns` | POS Backend | DocType schemas, hooks, fixtures, permissions, child tables |
| `offline-first-patterns` | Flutter | Hive persistence, sync queues, connectivity handling, conflict resolution |
| `flutter-release-ops` | Cross-cutting + Flutter | Flutter web release builds, `/home/ubuntu/pos-web` deploys, APK naming, Firebase App Distribution, release metadata, and Sentry release wiring |
