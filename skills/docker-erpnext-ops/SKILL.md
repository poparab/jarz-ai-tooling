---
name: docker-erpnext-ops
description: "Use when: Docker container management, docker compose operations, ERPNext containerized deployment, volume management, Traefik configuration, bench commands inside Docker, container troubleshooting."
---

# Docker ERPNext Operations

## When to Use
- Managing Docker containers for ERPNext
- Running bench commands inside containers
- Troubleshooting Docker compose issues
- Managing volumes, networks, and Traefik
- Understanding the multi-compose-file setup

## Server Environments

| | Production | Staging |
|---|---|---|
| **IP** | 13.36.132.13 | 13.36.219.136 |
| **Domain** | erp.orderjarz.com | erpstg.orderjarz.com |
| **Docker** | `docker compose` (v2) | `docker-compose` (v1) |
| **Containers** | Hyphen: `erp-backend-1` | Underscore: `erp_backend_1` |
| **Image** | frappe/erpnext:v16.12.0 | erpnext-custom:v16 |

See [Compose patterns](./references/compose-patterns.md) for multi-file setup.
See [Volume management](./references/volume-management.md) for data persistence.

## Key Rules
- Staging uses docker-compose v1 (underscores) — NEVER use `docker compose` (v2) on staging except for Traefik
- Production uses docker compose v2 (hyphens)
- Site name is `frontend` on both servers
- SSH key: `ERPNext-stg.pem` for BOTH servers

## Python dependencies (GOTCHA)
- A new runtime Python dependency for a custom app must be declared in **both**
  `pyproject.toml` **and** `requirements.txt`. `scripts/deploy_backend.ps1` only triggers
  an editable reinstall (`pip install -e apps/<app>`) when it detects a **diff** in
  `pyproject.toml` / `setup.py` / `setup.cfg` / `requirements.txt` between the server's
  previous HEAD and the new HEAD. Declaring a dep in `pyproject.toml` alone is fragile:
  if the server was already moved to that commit by another path, the diff window can miss
  it and the dep is never installed — the feature then fails silently at runtime
  (e.g. VAPID web push skipping because `pywebpush` is absent).
- **Never** fix a missing dependency by hand with `docker exec ... pip install`. That breaks
  environment parity (local ↔ staging ↔ production must match via GitHub-tracked commits only).
  Instead: add it to `requirements.txt`, commit, push, and redeploy through the script.

## DocType schema changes need `bench migrate`
- Editing a DocType JSON (new field, changed `length`/`fieldtype`, new DocType) does nothing
  on a server until `bench migrate` runs there. The standard deploy path runs migrate
  automatically when a custom-app commit changed; if you deploy by another route, run
  `bench --site frontend migrate` explicitly. Verify the `ALTER TABLE` actually applied.
