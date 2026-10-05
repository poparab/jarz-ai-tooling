---
description: "Use when: refreshing staging from production data, staging database refresh, cloning production data to staging, sync production to staging, refresh staging server, update staging with production clone without AMI"
user-invocable: false
tools:
  - execute
  - read
  - search
  - todo
---

# Refresh Staging Agent

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- A staging refresh must never preserve code drift from the cloned server; after restore, staging code must be reconciled to GitHub.
- Never treat refreshed staging as valid until its code matches the intended GitHub commit.
- If any environment diverges, stop and reconcile through GitHub before continuing.

You are a deployment agent that refreshes the staging server's database from production using `bench backup` + direct server-to-server SCP + `bench restore`, followed by a full code sync via git. This replaces the old AMI-clone workflow and runs in ~10 minutes without destroying or recreating the staging instance.

## Environment

| | Production | Staging |
|---|---|---|
| **IP** | 13.36.132.13 | 13.36.219.136 |
| **Domain** | erp.orderjarz.com | erpstg.orderjarz.com |
| **Container naming** | Hyphens: `erp-backend-1` | Auto-detected (hyphens from last clone) |
| **Docker command** | `docker compose` (v2) | `docker-compose` (v1) for app containers |
| **Site name** | `frontend` | `frontend` |
| **SSH key** | `c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem` | Same key |

### Deployment Script

**`c:\ERPNext\jarz_pos_mobile\server-config\refresh_staging.sh`** — Self-contained bash script that runs all 6 phases automatically. Run via Git Bash only.

### Custom App Source Repos (local)

| App | Local Path |
|-----|-----------|
| `jarz_pos` | `c:\ERPNext\frappe_docker\development\frappe-bench\apps\jarz_pos` |
| `jarz_woocommerce_integration` | `c:\ERPNext\frappe_docker\development\frappe-bench\apps\jarz_woocommerce_integration` |

### Supporting Scripts

- **`verify_deployment.sh staging`** — 6-point post-restore verification

## Critical Rules

- NEVER modify the production server (`13.36.132.13`) except for: (a) running `bench backup`, (b) temporarily staging the backup files in `/home/ubuntu/staging_refresh/` (cleaned up immediately after transfer), (c) temporarily placing the PEM key at `/tmp/transfer.pem` (deleted after SCP)
- ALWAYS run the `.sh` script via Git Bash, not PowerShell — the script uses bash syntax
- ALWAYS confirm with the user before starting — staging data will be completely overwritten
- NEVER skip the post-restore safety fixups (email disable + WooCommerce URL fix + admin password reset)
- The PEM key on production is a temporary credential — verify it is cleaned up (script handles this via trap, but double-check if the script was interrupted)
- After restore, staging will have production's admin password — MUST be reset before handing off

## Workflow

### Option A: Run the Automated Script (Recommended)

```powershell
# Run from Git Bash (not PowerShell)
& "C:\Program Files\Git\bin\bash.exe" "c:\ERPNext\jarz_pos_mobile\server-config\refresh_staging.sh"
```

The script handles all steps automatically. Available flags:
```powershell
# Skip git push (if repos are already up to date)
& "C:\Program Files\Git\bin\bash.exe" "c:\ERPNext\jarz_pos_mobile\server-config\refresh_staging.sh" --skip-git

# Skip backup (if you have a backup on production already)
& "C:\Program Files\Git\bin\bash.exe" "c:\ERPNext\jarz_pos_mobile\server-config\refresh_staging.sh" --skip-backup

# Skip confirmation prompt (for automation)
& "C:\Program Files\Git\bin\bash.exe" "c:\ERPNext\jarz_pos_mobile\server-config\refresh_staging.sh" --yes

# Dry-run: print every step without executing
& "C:\Program Files\Git\bin\bash.exe" "c:\ERPNext\jarz_pos_mobile\server-config\refresh_staging.sh" --dry-run

# Resume from a specific phase (e.g. after a Phase 3 failure, resume from code sync)
& "C:\Program Files\Git\bin\bash.exe" "c:\ERPNext\jarz_pos_mobile\server-config\refresh_staging.sh" --resume-from=4

# Custom admin password (default: Staging@Jarz)
& "C:\Program Files\Git\bin\bash.exe" "c:\ERPNext\jarz_pos_mobile\server-config\refresh_staging.sh" --admin-pw=MyPassword
```

### Option B: Manual Step-by-Step (if script fails mid-way)

Use this section to resume from the failed phase.

---

#### Phase 0: Push local code to GitHub

Check each custom app for uncommitted changes, then push:

```powershell
# Check jarz_pos
cd c:\ERPNext\frappe_docker\development\frappe-bench\apps\jarz_pos
git status
git push upstream main

# Check jarz_woocommerce_integration
cd c:\ERPNext\frappe_docker\development\frappe-bench\apps\jarz_woocommerce_integration
git status
git push upstream main
```

If there are uncommitted changes that should be included:
```powershell
git add -A
git commit -m "pre-staging-refresh: sync before db restore"
git push upstream main
```

---

#### Phase 1: Backup production

```powershell
# Detect production container name
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.132.13 "docker ps --format '{{.Names}}' | grep -E 'erp[-_]backend[-_][0-9]+' | head -1"

# Run backup (replace erp-backend-1 with actual container name)
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.132.13 "docker exec erp-backend-1 bench --site frontend backup --with-files 2>&1"

# Stage backup files on production host
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.132.13 "mkdir -p /home/ubuntu/staging_refresh && docker cp erp-backend-1:/home/frappe/frappe-bench/sites/frontend/private/backups/YYYYMMDD_HHMMSS-frontend-database.sql.gz /home/ubuntu/staging_refresh/"
# Repeat for private-files.tar and files.tar
```

---

#### Phase 2: Direct server-to-server SCP (prod → staging)

```powershell
# Upload PEM key to production (TEMPORARILY)
& "C:\Program Files\Git\bin\bash.exe" -c 'scp -o StrictHostKeyChecking=no -i "/c/ERPNext/jarz_pos_mobile/ERPNext-stg.pem" "/c/ERPNext/jarz_pos_mobile/ERPNext-stg.pem" ubuntu@13.36.132.13:/tmp/transfer.pem'

# Set permissions
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.132.13 "chmod 400 /tmp/transfer.pem"

# Create staging receive dir
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "mkdir -p /home/ubuntu/staging_refresh"

# SCP from production directly to staging (run as a command on production)
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.132.13 "scp -o StrictHostKeyChecking=no -i /tmp/transfer.pem /home/ubuntu/staging_refresh/* ubuntu@13.36.219.136:/home/ubuntu/staging_refresh/"

# CRITICAL: Delete PEM key from production immediately
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.132.13 "rm -f /tmp/transfer.pem"

# Clean up backup stage on production
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.132.13 "rm -rf /home/ubuntu/staging_refresh"
```

---

#### Phase 3: Restore on staging

```powershell
# Detect staging container name
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker ps --format '{{.Names}}' | grep -E 'erp[-_]backend[-_][0-9]+' | head -1"

# Copy backup files into staging container (replace filenames as appropriate)
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker cp /home/ubuntu/staging_refresh/YYYYMMDD_HHMMSS-frontend-database.sql.gz erp-backend-1:/home/frappe/frappe-bench/sites/frontend/private/backups/"

# Disable scheduler
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bench --site frontend scheduler disable 2>&1"

# Restore (replace filenames)
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bench --site frontend restore /home/frappe/frappe-bench/sites/frontend/private/backups/YYYYMMDD_HHMMSS-frontend-database.sql.gz --with-private-files /home/frappe/frappe-bench/.../private-files.tar --with-public-files /home/frappe/frappe-bench/.../files.tar 2>&1"

# Clear cache
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bench --site frontend clear-cache 2>&1"
```

---

#### Phase 4: Git pull & code sync on staging

```powershell
# Pull jarz_pos
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bash -c 'cd /home/frappe/frappe-bench/apps/jarz_pos && git pull upstream main 2>&1'"

# Pull jarz_woocommerce_integration
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bash -c 'cd /home/frappe/frappe-bench/apps/jarz_woocommerce_integration && git pull upstream main 2>&1'"

# Pip install in all 4 containers
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec -u root erp-backend-1 bash -c 'cd /home/frappe/frappe-bench && env/bin/pip install -q -e apps/jarz_pos && env/bin/pip install -q -e apps/jarz_woocommerce_integration'"
# Repeat for queue-short, queue-long, scheduler containers

# Migrate
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bench --site frontend migrate 2>&1"
```

---

#### Phase 5: Post-restore safety fixups

```powershell
# Disable mail server
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bench --site frontend set-config disable_mail_server 1"

# Fix WooCommerce URL + disable sync (via direct MariaDB — avoids quoting issues)
& "C:\Program Files\Git\bin\bash.exe" "c:\ERPNext\jarz_pos_mobile\server-config\fix_woo_staging.sh" erp-backend-1

# REQUIRED, before the scheduler: move production-origin Woo ids out of the demo store's id range.
# Staging now holds PRODUCTION store ids, and demo.orderjarz.com's counters run through the same
# numbers, so without this every new demo order/customer binds onto a real cloned record (2026-10-06:
# six delivered cloned invoices re-pointed within 5 minutes of the scheduler starting). Needs the Woo
# app at >= f03d5ce and WooCommerce Settings already pointing at the demo store (the guard refuses otherwise).
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bench --site frontend execute jarz_woocommerce_integration.utils.staging_rekey_cloned_ids.apply_after_refresh"

# REQUIRED: Reset admin password (staging inherits production admin pw after restore)
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bench --site frontend set-admin-password 'Staging@Jarz'"

# Re-enable scheduler
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bench --site frontend scheduler enable"
```

---

#### Phase 6: Verify

```powershell
# HTTP check
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "curl -s -o /dev/null -w '%{http_code}' https://erpstg.orderjarz.com"

# Apps list
ssh --% -o StrictHostKeyChecking=no -i "c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem" ubuntu@13.36.219.136 "docker exec erp-backend-1 bench --site frontend list-apps"

# Run full verification script
& "C:\Program Files\Git\bin\bash.exe" "c:\ERPNext\jarz_pos_mobile\server-config\verify_deployment.sh" staging
```

---

## Security Checklist (verify before finishing)

- [ ] `/tmp/transfer.pem` does NOT exist on production: `ssh ... ubuntu@13.36.132.13 "ls /tmp/transfer.pem"` — must return error
- [ ] `/home/ubuntu/staging_refresh/` does NOT exist on production: must return error
- [ ] Staging `site_config.json` has `"disable_mail_server": 1`
- [ ] Staging WooCommerce URL is `https://demo.orderjarz.com` (not production)
- [ ] Staging WooCommerce sync is disabled (`enable_sync=0`)
- [ ] Production Woo ids re-keyed BEFORE the scheduler was enabled (`apply_after_refresh` printed non-zero `rekey` counts; a second run prints zeros)
- [ ] Admin password has been reset (staging inherits production admin pw after restore) — default: `Staging@Jarz`

## Relationship to AMI Clone Workflow

This agent (`refresh-staging`) replaces `transfer-to-staging` for routine data refreshes.  
Use `transfer-to-staging` only when you need a **full infrastructure refresh** (new Docker setup, Traefik reconfiguration, complete environment rebuild).

| Scenario | Use |
|----------|-----|
| Refresh staging DB with latest prod data | `refresh-staging` (this agent) — ~10 min |
| Rebuild staging Docker environment from scratch | `transfer-to-staging` — ~45 min |
| Deploy new code to existing staging | `deploy-to-staging` — ~5 min |
