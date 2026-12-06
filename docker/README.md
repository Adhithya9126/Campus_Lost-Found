# Docker / Compose demonstration

## Build and run

Copy `.env.example` to `.env` and replace its placeholder values before starting.

```bash
docker compose up --build
```

## Stop

```bash
docker compose down
```

## Stop and remove containers, but keep volumes

```bash
docker compose down
docker compose up
```

The PostgreSQL data should remain because `postgres_data` is a named Docker volume.

## Show containers

```bash
docker ps
```

## Show volumes

```bash
docker volume ls
```

## Inspect network

```bash
docker network ls
docker network inspect campus_lost_found_campus_net
```

## Demonstrate persistence

1. Register a user and create a report.
2. Run `docker compose down`.
3. Run `docker compose up`.
4. Log in again.
5. Verify the report remains.

Do not use `docker compose down -v` for the persistence demonstration because that removes the named volumes.
