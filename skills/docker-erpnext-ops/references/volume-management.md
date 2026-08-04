# Volume Management

## Shared Volumes

| Volume | Purpose | Contains |
|--------|---------|----------|
| `erp_apps` | Application code | All Frappe apps (erpnext, jarz_pos, etc.) |
| `erp_sites` | Site data | Site configs, private/public files, backups |
| `erp_logs` | Log files | Frappe logs, scheduler logs, database logs |

## Important Notes

- `erpnext` and `frappe` in the apps volume have NO `.git` dirs (from Docker image, not git clone)
- `HRMS` has `.git` dir (cloned from GitHub)
- Custom apps (`jarz_pos`, `jarz_woocommerce_integration`) are pip-installed

## The Configurator Service

- The `configurator` service regenerates `apps.txt` from `ls -1 apps` on restart
- **WARNING**: Don't leave stale app directories in the apps volume — configurator will add them to `apps.txt`

## Backup Commands

```bash
# Create backup
docker exec erp_backend_1 bench --site frontend backup --with-files

# Backup location inside container
/home/frappe/frappe-bench/sites/frontend/private/backups/

# Copy backup out
docker cp erp_backend_1:/home/frappe/frappe-bench/sites/frontend/private/backups/ ./backups/
```

## Docker Image Management (Staging)

When custom apps are updated:
```bash
# 1. Install/update app in running container
docker exec erp_backend_1 bash -c "cd /home/frappe/frappe-bench && pip install -e apps/jarz_pos"

# 2. Commit container to update image
docker commit erp_backend_1 erpnext-custom:v16

# 3. Recreate containers with new image
docker-compose down
docker-compose up -d
```

All containers use the same `erpnext-custom:v16` image — update once, all containers get the change on next recreate.
