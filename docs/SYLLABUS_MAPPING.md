# Syllabus Mapping — 24UITP01 Cloud Computing and Virtualization

This project is intentionally structured around the supplied syllabus.

| Syllabus area | Project evidence |
|---|---|
| Virtualization evolution / types / hypervisors | VirtualBox is used as the local hypervisor environment |
| VM setup and management | Ubuntu VM with allocated CPU, RAM and disk |
| Snapshots | Clean-setup snapshot and restore demonstration |
| VM networking | NAT and host-only networking experiments |
| Development/testing VMs | Application is developed/tested inside Ubuntu VM |
| Backup/recovery | Snapshot recovery + Docker volume persistence |
| Containerization | Dockerized Flask application |
| Docker architecture | Web + database containers |
| Dockerfiles | `backend/Dockerfile` |
| Image building | `docker build` |
| Podman | Container runtime compatibility demonstration |
| Docker Compose | `docker-compose.yml` |
| Volume/data persistence | `postgres_data` and `uploads_data` |
| Container networking | `campus_net` bridge network |
| Kubernetes Pods | Web and PostgreSQL Pods |
| Services | Kubernetes Services |
| Deployments | Kubernetes Deployments |
| Minikube | Local Kubernetes cluster |
| YAML | Kubernetes manifest files |
| Container lifecycle | Pod deletion and automatic replacement |
| Microservice-style deployment | Web application and database separated into services |
| DevOps workflow | Build → test → containerize → deploy → monitor |

## Course outcomes

### CO1
Demonstrated through VirtualBox, Ubuntu VM, networking and virtualization concepts.

### CO2
Demonstrated through VM resource configuration, snapshot, networking and recovery.

### CO3
Demonstrated by deploying a practical campus application in a virtualized environment.

### CO4
Demonstrated through Docker, Dockerfile, Compose, volumes and Podman.

### CO5
Demonstrated through Kubernetes, Minikube, YAML, Pods, Services, Deployments and recovery.

## Suggested demonstration sequence

1. Show Ubuntu VM in VirtualBox.
2. Show VM resource configuration.
3. Show snapshot.
4. Start the application.
5. Show Docker images and containers.
6. Show Docker network.
7. Show Docker Compose.
8. Show persistent volume.
9. Restart containers and verify data.
10. Show Podman command.
11. Start Minikube.
12. Show Kubernetes Pods, Services and Deployments.
13. Delete one application Pod.
14. Show Kubernetes automatically creating a replacement.
