---
name: flutter-release-ops
description: "Use when: Flutter web release builds, POS web deploys, APK build naming, Firebase App Distribution, release metadata, or Sentry release wiring for staging and production."
---

# Flutter Release Operations

## When to Use
- Building Flutter web for staging or production
- Deploying web artifacts to `/home/ubuntu/pos-web`
- Building staging or production APKs
- Publishing Shorebird Android releases and patches
- Coordinating Firebase App Distribution releases
- Verifying release metadata or Sentry release identifiers

## Source of Truth
- Local build wrapper: `jarz_pos/scripts/build_release.bat`
- Shorebird wrapper: `jarz_pos/scripts/shorebird_android.ps1`
- CI/CD mobile release workflow: `jarz_pos/.github/workflows/firebase-app-distribution.yml`
- Release metadata generator: `jarz_pos/tool/release_metadata.dart`
- Web deploy parity notes: `memories/repo/deployment.md`

## Driving the Android Release Workflow (CI)

The `Android Release` workflow (`.github/workflows/firebase-app-distribution.yml`) in repo
`poparab/jarz_pos_mobile` is the source of truth for tester distribution. It is fully wired:
all signing/Firebase/Shorebird/Sentry secrets are configured and it classifies, builds,
distributes (Firebase App Distribution), and registers the Sentry release.

Triggers:
- **Auto** — a push to `main` touching `android/**`, `assets/**`, `lib/**`, `pubspec.*`,
  `l10n.yaml`, `.env.staging`, `.env.prod`, `shorebird.yaml`, the release scripts, or
  `tool/release_metadata.dart`. Always targets **staging**, `release_type=auto` (the
  classifier decides `full_apk` / `shorebird_patch` / `none`).
- **Manual** — `workflow_dispatch` for explicit environment + release type (the only way to
  ship **production**).

Dispatch + monitor with the GitHub CLI (from anywhere; `--repo` is explicit):
```bash
# Production full APK -> Firebase App Distribution
gh workflow run firebase-app-distribution.yml --repo poparab/jarz_pos_mobile --ref main \
  -f environment=production -f release_type=full_apk -f release_notes="<what changed>"

# Production Dart-only OTA patch (only after a Shorebird-enabled APK is installed)
gh workflow run firebase-app-distribution.yml --repo poparab/jarz_pos_mobile --ref main \
  -f environment=production -f release_type=shorebird_patch \
  -f release_version=latest -f release_notes="<what changed>"

# Watch the run it just queued
gh run list  --repo poparab/jarz_pos_mobile --workflow firebase-app-distribution.yml -L 1
gh run watch <run-id> --repo poparab/jarz_pos_mobile --exit-status
gh run view  <run-id> --repo poparab/jarz_pos_mobile --log-failed   # on failure
```

Inputs: `environment` (staging|production), `release_type` (full_apk|shorebird_patch),
`release_notes` (optional, appended to metadata), `release_version` (optional Shorebird
release to patch; defaults to `latest`). Firebase app IDs — staging
`1:91050591321:android:d71f35bd6e626244bd1d48`, production
`1:91050591321:android:51e8d24563ad8989bd1d48`.

Before dispatching production: confirm the exact commit is pushed to `main`, classify the
change (`scripts/classify_mobile_release.ps1`), and for a patch confirm target devices already
run a Shorebird-enabled APK. Production is gated — do not dispatch it without explicit user
confirmation.

## Mobile Release Decision Matrix

Always classify Android changes before building or distributing anything.

| Change Type | Release Type | Notes |
|---|---|---|
| `android/**`, native/plugin/permission/signing changes | `full_apk` | Never Shorebird patch these |
| `assets/**`, `.env.*`, `pubspec.*`, `l10n.yaml`, `shorebird.yaml` | `full_apk` | Runtime bundle or release metadata changed |
| Dart-only UI/copy/localization fixes | `shorebird_patch` | Only after a Shorebird-enabled APK is already installed |
| Dart-only business logic with no native impact | `shorebird_patch` | Validate in staging first |
| Docs-only or tooling-only changes | `none` | Skip Android distribution |
| Anything uncertain | `full_apk` | Default to safety |

## Environment Matrix

| Surface | Staging | Production |
|---|---|---|
| Web build command | `scripts\build_release.bat staging web` | `scripts\build_release.bat production web` |
| APK build command | `scripts\build_release.bat staging apk` | `scripts\build_release.bat production apk` |
| Shorebird release command | `scripts\shorebird_android.ps1 -Environment staging -Action release` | `scripts\shorebird_android.ps1 -Environment production -Action release` |
| Shorebird patch command | `scripts\shorebird_android.ps1 -Environment staging -Action patch -Track staging` | `scripts\shorebird_android.ps1 -Environment production -Action patch -Track stable` |
| ENV define | `staging` | `prod` |
| Flavor | `staging` | `production` |
| Env file | `.env.staging` | `.env.prod` |
| Web deploy dir | `/home/ubuntu/pos-web/web/` | `/home/ubuntu/pos-web/web/` |
| Web URL | `https://erpstg.orderjarz.com/pos/` | `https://erp.orderjarz.com/pos/` |
| Android workflow trigger | push to `main` with auto classification | manual `workflow_dispatch` from `main` |
| Distributed APK | `app-staging-release.apk` | `app-production-release.apk` |
| Local named APK copy | `jarz-pos-staging-release.apk` | `jarz-pos-production-release.apk` |
| Testers secret | `FIREBASE_TESTERS_STAGING` | `FIREBASE_TESTERS_PRODUCTION` |
| Testers group var | `FIREBASE_GROUPS_STAGING` | `FIREBASE_GROUPS_PRODUCTION` |
| Internal download page | `https://erpstg.orderjarz.com/pos/download/` | `https://erp.orderjarz.com/pos/download/` |
| Shorebird track | `staging` | `stable` |

## Android Distribution Channels

Two channels carry the same CI-built APK; never hand-build one for distribution.

1. **Firebase App Distribution** (primary) — the workflow pushes every `full_apk` build to
   the environment's app. Membership comes from two places: the `FIREBASE_TESTERS_*`
   secrets (explicit emails) and the `FIREBASE_GROUPS_*` repository *variables* (group
   aliases). Prefer groups: a group carries a Firebase invite link, so people self-enroll
   instead of someone editing a GitHub secret per person. Keep internal staff on the
   production group and QA testers on the staging group — the two Firebase app IDs already
   keep the flavors apart.
2. **Self-hosted download page** (fallback, no account required) — `scripts/publish_apk.ps1`
   copies the CI artifact to the pos-web server and serves it at `/pos/download/`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\ERPNext\jarz_pos_mobile\jarz_pos\scripts\publish_apk.ps1" -Environment production
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\ERPNext\jarz_pos_mobile\jarz_pos\scripts\publish_apk.ps1" -Environment staging -PlanOnly
```

Use the absolute script path and one command per tool call (no `cd`, no trailing pipe).
If the command is refused, stop and report it exactly as typed; do not re-spell it.

The script resolves the newest successful run that actually carries an APK artifact (a
Shorebird patch run has none), verifies the SHA-256 end to end, renders the bilingual
landing page from `scripts/pos-web/download-page.html`, and rebuilds the pos-web container.

Two server facts to keep in mind before touching this path:
- `pos-web/Dockerfile` COPYs `web/` into the image, so the container must be rebuilt after
  the APK lands — an scp alone changes nothing that nginx serves.
- `deploy_web.ps1` wipes `web/` on every deploy, so the APK's durable home is
  `/home/ubuntu/pos-web/downloads`; both scripts mirror it into `web/download` before the
  rebuild. Publish once, and web deploys keep it alive.

Run `publish_apk.ps1` after any production `full_apk` release; a Shorebird patch needs no
re-publish because installed apps update themselves over the air.

## Key Rules
- Keep release parity through Git only: local commit -> push -> deploy/distribute.
- Use `SHOREBIRD_TOKEN` as a Shorebird API key from the Shorebird console. Do not use `shorebird login:ci`; it has been deprecated.
- Staging Android releases auto-classify on pushes to `main` as `full_apk`, `shorebird_patch`, or `none`.
- Production Android releases are explicit/manual from `main`; state `full_apk` versus `shorebird_patch` before dispatching the workflow.
- Shorebird patches require a Shorebird-enabled APK to already be installed on target devices.
- Local APK builds are useful for validation, but they do not replace Firebase App Distribution for tester releases.
- `/home/ubuntu/pos-web` is not a git checkout; verify parity with uploaded artifact hashes such as `sha256sum web/main.dart.js`.
- If `docker-compose` fails with `KeyError: 'ContainerConfig'`, remove stale containers matching `name=pos-web` before rebuilding the `pos-web` service.
- Keep `SENTRY_ENVIRONMENT`, `SENTRY_RELEASE`, and `SENTRY_DIST` aligned with the target environment and generated release metadata.
- **Release APKs are arm64 only (since 2026-12-01).** Every staff phone runs `arm64-v8a`, so POS and Studio
  release builds pass `--target-platform android-arm64`: POS ~46 MB (was 121 MB), Studio ~33 MB (was 81 MB).
  It is already in `scripts/shorebird_android.ps1|.sh`, `scripts/build_release.sh|.bat` and both release
  workflows, and a "Verify APK is arm64 only" step fails any release APK that carries `libapp.so` or
  `libflutter.so` for another CPU type. Never remove the flag or that step, and never use `--split-per-abi`
  (Shorebird refuses it). A new build path must pass the same flag. Debug/CI check builds may stay all-ABI.
  Patches need no flag: Shorebird builds them for the architectures of the release they target.
- **Jarz Staff (third app, `lib/main_staff.dart`) releases independently of POS and Studio.** Flavors
  `staffStaging` / `staffProduction` (`com.orderjarz.staff[.staging]`), Firebase group `staff`, secret
  `STAFF_GOOGLE_SERVICES_JSON_BASE64`. Android: dispatch `staff-android-distribution.yml` (manual only, arm64,
  verify step). Web: `deploy_web.ps1 -Environment <env> -App staff -Commit <sha>` -> `/staff/`, own `staff-web`
  dir. Version = `staff_version.txt` (`--build-name`) + the staff workflow's run number; never `pubspec.yaml`.
  Staff-only paths (`lib/main_staff.dart`, `lib/src/staff/**`, `test/staff/**`, `staff_version.txt`,
  `android/app/src/staff*/**`) classify `none` for POS and are excluded from the POS Android Release trigger.
  No Shorebird for Staff. Details: `.scratch/staff_app/NOTES_E.md`.

## Local Build Commands

```powershell
cd c:\ERPNext\jarz_pos_mobile\jarz_pos
scripts\build_release.bat staging web
scripts\build_release.bat staging apk
scripts\build_release.bat production web
scripts\build_release.bat production apk
```

`build_release.bat` applies the correct `ENV`, flavor, `.env` file, and optional Sentry dart-defines. APK builds also create a named copy in `build\app\outputs\flutter-apk\jarz-pos-<flavor>-release.apk`.

## Web Deploy Pattern

```powershell
ssh -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@<host> "rm -rf /home/ubuntu/pos-web/web && mkdir -p /home/ubuntu/pos-web/web"
scp -o StrictHostKeyChecking=no -r -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" "c:\ERPNext\jarz_pos_mobile\jarz_pos\build\web\*" ubuntu@<host>:/home/ubuntu/pos-web/web/
ssh -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@<host> "cd /home/ubuntu/pos-web && docker-compose up -d --build --no-deps pos-web"
```

After upload, verify the web container rebuilt with a fresh COPY layer and compare the deployed `main.dart.js` hash with the local artifact.

## Firebase App Distribution Notes
- Full APK releases distribute through Firebase App Distribution after the Android workflow resolves `release_type=full_apk`.
- Staging Shorebird patches publish to the `staging` track for validation.
- Production Shorebird patches are manual and should only be published after the staging patch is verified.
- The workflow can still fall back to a full Flutter APK build until `shorebird.yaml` and `SHOREBIRD_TOKEN` are configured.