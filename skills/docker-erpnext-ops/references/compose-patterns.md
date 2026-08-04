# Docker Compose Patterns

## Multi-File Compose Setup (Staging)

Staging uses MULTIPLE compose files combined:
```bash
# COMPOSE_FILE env var in .env:
COMPOSE_FILE=compose.yaml:overrides/compose.mariadb.yaml:overrides/compose.redis.yaml:overrides/traefik/compose.yaml
```

All compose commands automatically pick up all files when `COMPOSE_FILE` is set in `.env`.

## Common Commands

### Container Management
```bash
# List containers
docker-compose ps                    # Staging (v1)
docker compose ps                    # Production (v2)

# Restart all
docker-compose restart               # Staging
docker compose restart               # Production

# Restart specific service
docker-compose restart backend       # Staging
docker compose restart backend       # Production

# View logs
docker-compose logs -f backend       # Follow logs
docker-compose logs --tail=100 backend  # Last 100 lines
```

### Bench Commands Inside Containers
```bash
# Staging
docker exec erp_backend_1 bench --site frontend migrate
docker exec erp_backend_1 bench --site frontend list-apps
docker exec erp_backend_1 bench --site frontend clear-cache
docker exec erp_backend_1 bench --site frontend doctor

# Production
docker exec erp-backend-1 bench --site frontend migrate
docker exec erp-backend-1 bench --site frontend list-apps
```

### Installing Custom Apps
```bash
# Inside container
docker exec erp_backend_1 bash -c "cd /home/frappe/frappe-bench && pip install -e apps/jarz_pos"
docker exec erp_backend_1 bench --site frontend install-app jarz_pos

# IMPORTANT: After installing, commit the container to update the image
docker commit erp_backend_1 erpnext-custom:v16
```

## Traefik Specifics (Staging)

Traefik MUST use `docker compose` v2 (not v1) to avoid `ContainerConfig` bug:
```bash
cd /home/ubuntu/erpnext_docker/overrides/traefik
docker compose -f compose.yaml down
docker compose -f compose.yaml up -d
```

## Network

- All containers share `erp_frappe_network`
- POS web app (`pos-web`) connects to same network
- After `docker-compose down`, reconnect `pos-web`:
  ```bash
  docker network connect erp_frappe_network pos-web
  ```
