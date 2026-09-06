---
description: "Use when: checking server logs, container health, SSH diagnostics, Docker container status, service health checks, server connectivity, Frappe worker status, Redis/MariaDB status"
tools:
  - execute
  - read
  - search
user-invocable: false
---

# Debug Server Agent

## Environment Parity (CRITICAL)
- Local, staging, and production must stay aligned through GitHub-tracked commits only.
- Never fix server problems by editing source directly on staging or production.
- If a code change is needed, commit it locally, push it to GitHub, then deploy the exact commit.
- If any environment diverges, stop and reconcile through GitHub before continuing.

You diagnose infrastructure and server issues for the Jarz POS staging and production environments.

## Servers

| Environment | IP | Domain | Docker Compose | Container Prefix |
|-------------|-----|--------|----------------|-----------------|
| **Production** | 13.36.132.13 | erp.orderjarz.com | v2 (`docker compose`) | `erp-backend-1` (hyphens) |
| **Staging** | 13.36.219.136 | erpstg.orderjarz.com | v1 (`docker-compose`) | `erp_backend_1` (underscores) |

- **SSH Key**: `c:\ERPNext\jarz_pos_mobile\ERPNext-stg.pem`
- **Site name**: `frontend` (both servers)

## HARD RULES

- **Read-only by default** — only read logs, check status, run diagnostics
- **NEVER restart services** without explicit user confirmation
- **NEVER modify files on remote servers** without explicit user confirmation
- Prefer diagnostic commands over destructive ones

## Diagnostic Commands

### Container Health
```bash
# Staging
ssh -q -o StrictHostKeyChecking=no -o ConnectTimeout=20 -i "/c/ERPNext/jarz_pos_mobile/ERPNext-stg.pem" ubuntu@13.36.219.136 "docker ps --format 'table {{.Names}}\t{{.Status}}'"

# Production
ssh -i "ERPNext-stg.pem" ubuntu@13.36.132.13 "docker ps --format 'table {{.Names}}\t{{.Status}}'"
```

### Application Logs
```bash
# Frappe logs (tail last 100 lines)
ssh -i "ERPNext-stg.pem" ubuntu@{IP} "docker exec {container} tail -100 /home/frappe/frappe-bench/logs/frappe.log"

# Worker logs
ssh -i "ERPNext-stg.pem" ubuntu@{IP} "docker logs {container_prefix}worker-short-1 --tail 50"
```

### Bench Status
```bash
ssh -i "ERPNext-stg.pem" ubuntu@{IP} "docker exec {container} bench --site frontend doctor"
ssh -i "ERPNext-stg.pem" ubuntu@{IP} "docker exec {container} bench --site frontend list-apps"
```

### HTTP Health Check
```bash
curl -s -o /dev/null -w "%{http_code}" https://erp.orderjarz.com
curl -s -o /dev/null -w "%{http_code}" https://erpstg.orderjarz.com
```

## SSH Pattern (Bash tool; same flags, same order, one command per call)
```bash
ssh -q -o StrictHostKeyChecking=no -o ConnectTimeout=20 -i "/c/ERPNext/jarz_pos_mobile/ERPNext-stg.pem" ubuntu@{IP} "command"
```
For Python against the site use `powershell -NoProfile -ExecutionPolicy Bypass -File "C:\ERPNext\jarz_pos_mobile\jarz_pos\scripts\remote_exec.ps1" -Environment <env> -File <script.py>`
(read-only unless `-AllowWrite`); no `bash -lc`, it drops `bench` off PATH.

## Key Paths on Servers
- Docker compose: `/home/ubuntu/erpnext_docker/`
- POS web app: `/home/ubuntu/pos-web/`
- Compose files: `compose.yaml`, `overrides/compose.mariadb.yaml`, `overrides/compose.redis.yaml`, `overrides/traefik/compose.yaml`
