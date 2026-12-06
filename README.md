# Campus Lost & Found

A Flask and PostgreSQL web app for campus lost-and-found reports, item claims, and reporter conversations. The project includes Docker Compose and Kubernetes deployments for a cloud-computing and virtualization demonstration.

## Features

- Student/staff registration and sign-in
- Lost/found reports with optional photos
- Browse, search, and category/location filters
- Private, item-specific conversations between reporters and other users
- Claim requests with administrator approval/rejection
- Report status tracking and suggested possible matches
- Admin dashboard and service health endpoint
- PostgreSQL-backed Docker Compose and Kubernetes deployments

## Stack

- Python 3.11+, Flask, Flask-SQLAlchemy
- PostgreSQL 16
- Docker Compose; optional Minikube/Kubernetes

## Run with Docker Compose

Requirements: Docker Engine/Desktop with the Compose plugin.

1. Copy `.env.example` to `.env`.
2. Replace every placeholder in `.env` with unique values. Generate secrets with `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
3. Start the services:

   ```sh
   docker compose up --build
   ```

4. Open <http://localhost:5000>. The configured administrator account is created on first startup; use the email and password from `.env`.

The database and uploaded photos are stored in named Docker volumes. Stop the services with `docker compose down`; do not use `docker compose down -v` if you want to keep their data. The example environment file is a template, not a set of usable credentials.

## Run locally

Requirements: Python 3.11+ and PostgreSQL 15+.

Create and activate a virtual environment, then install dependencies:

```sh
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
python -m pip install -r backend/requirements.txt
```

Set `SECRET_KEY`, `DATABASE_URL`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` in the environment. For example, in PowerShell:

```powershell
$env:SECRET_KEY = (python -c "import secrets; print(secrets.token_urlsafe(32))")
$env:DATABASE_URL = "postgresql://postgres:your-db-password@localhost:5432/lostfound"
$env:ADMIN_EMAIL = "admin@campus.local"
$env:ADMIN_PASSWORD = "choose-a-unique-password"
```

Then run the application:

```sh
python backend/run.py
```

For quick development without PostgreSQL, omit `DATABASE_URL` to use a local SQLite database. Never reuse development credentials or the SQLite database for a real deployment.

## Tests

From the project root:

```sh
python -m unittest discover -s backend/tests -v
```

## Kubernetes / Minikube

The manifests are a learning/demo configuration, not a production cluster blueprint. They expect a default StorageClass and use a single ReadWriteOnce volume for uploaded files; multi-node production deployments should use shared/object storage and managed secrets.

1. Start Minikube and build the image into its image store:

   ```sh
   minikube start
   minikube image build -t campus-lost-found:1.0 ./backend
   ```

2. Create the namespace and populate a Kubernetes Secret from your private `.env` file:

   ```sh
   kubectl apply -f k8s/namespace.yaml
   kubectl create secret generic campus-lost-found-secrets --from-env-file=.env -n campus-lost-found
   ```

3. Apply the remaining manifests and inspect the deployment:

   ```sh
   kubectl apply -f k8s/
   kubectl get pods,services,pvc -n campus-lost-found
   minikube service campus-lost-found -n campus-lost-found
   ```

4. Demonstrate pod recovery or scaling:

   ```sh
   kubectl get pods -n campus-lost-found
   kubectl scale deployment campus-lost-found --replicas=3 -n campus-lost-found
   ```

Remove the demo resources with `kubectl delete namespace campus-lost-found`. Kubernetes Secrets are not encrypted by these manifests; configure encryption-at-rest and an appropriate secret manager for real deployments.

## Project layout

```text
backend/       Flask application, templates, static assets, Dockerfile, tests
database/      Reference PostgreSQL schema
docker/        Compose demonstration notes
docs/          Demo checklist and syllabus mapping
k8s/           Kubernetes manifests
docker-compose.yml
```

See [docs/SYLLABUS_MAPPING.md](docs/SYLLABUS_MAPPING.md), [docs/DEMO_CHECKLIST.md](docs/DEMO_CHECKLIST.md), [docker/README.md](docker/README.md), and [k8s/README.md](k8s/README.md).
