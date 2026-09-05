# Architecture and operational knowledge

Jarz combines ERPNext/Frappe POS services, Flutter POS on web/Android, independent
Woo sync, courier backend/client, and a WordPress integration plugin. Features
span orders/kanban/returns, courier and partner settlement, cash shifts, inventory,
manufacturing/purchasing, B2B pricing/leads/visits and staff operations.

## Boundaries and entry points

POS and Woo never import each other. Courier may depend on POS, but POS must not
depend on courier; courier and Woo are isolated. Flutter uses HTTP. The canonical
domain hook documents this asymmetry. Flutter uses Riverpod, GoRouter, Freezed,
Dio and feature modules under `lib/src/features`; consult matching skills.

## Recurring correctness lessons

- Verify actual invoices, Payment Entries, Journal Entries, GL entries and Courier
  Transactions; UI/status labels are insufficient financial evidence.
- Submitted invoice edits can desynchronize totals and GL. Use supported
  amendment/reposting flows and inspect mutation/settlement blockers.
- Enforce dispatch gates on the server as well as the client. Woo status must not
  bypass physical dispatch or its financial prerequisites.
- B2B pricing depends on policy purpose and customer/group tiers. ERPNext POS
  processing can overwrite the header list while line rates stay correct. Read
  amendment persistence helpers; preserve negotiated prices when seeding defaults.
- Site-less mocks and `flt` behavior have hidden failures. Test concurrency with
  separate DB connections and a failing control on old code. Read actual values.
- Frappe v16 rejects SQL functions in string ORM SELECT fields: use query builder.
  Rollback keyword is `save_point`; SQL `NOT IN (NULL,'')` is a recurring trap.
- DocType work should check custom permissions/property setters, Single defaults,
  fixture timestamps and Sales Invoice row-size limits. See historical topic notes.

## Local development and releases

Aug 26 records replaced Docker Desktop with Docker Engine in WSL2 Ubuntu-24.04.
Helper: `C:/ERPNext/scripts/jarz-dev.ps1`. Compose project
`frappe_docker_devcontainer` selects existing volumes; another name may create
empty ones. `JarzDev-WSL-Keepalive` holds the distro open. Verify current runtime
before recovery. Do not reinstall Desktop from obsolete notes.

Moving `frappe/bench:latest` historically invalidated Python symlinks in the venv.
Treat environment recovery separately from application work or data-volume changes.

Tracked operational scripts are under `jarz_pos_mobile/jarz_pos/scripts`.
Use `remote_exec.ps1` for local probe files in `.scratch/<topic>`; `-AllowWrite`
only for authorized data maintenance. Claude allow rules are not Codex permissions.

Backend CI shares staging's app volume. Wait for CI, serialize releases, review
every app target, verify migration/restarts/actual SHAs and behavior. A skipped
deploy does not prove current processes serve the intended code.

Historical production topology: Lightsail moved to 4 GB Aug 30, retaining static
IP. Some app installs live in writable container layers; recreation can lose them.
Read server-specific venv and Docker playbooks before restart/recreation. Security
incident notes are historical evidence, not a claim of current compromise. Never
copy credentials or full site configuration into memory or output.

Sentry tools are present in Codex. Jarz uses EU Sentry; the old Claude stdio setup
required `de.sentry.io`. Discover organization/projects through the current tool
before applying old login or expiry instructions. Frontend/backend are separate.
