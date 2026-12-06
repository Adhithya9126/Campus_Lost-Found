# Minikube / Kubernetes

These manifests are for a classroom/demo cluster. They assume a default StorageClass and use a `ReadWriteOnce` volume for uploads; use shared/object storage and a managed secrets solution for multi-node production deployments.

## Deploy

From the project root, copy `.env.example` to `.env` and replace every placeholder. Then:

```bash
minikube start
minikube image build -t campus-lost-found:1.0 ./backend
kubectl apply -f k8s/namespace.yaml
kubectl create secret generic campus-lost-found-secrets --from-env-file=.env -n campus-lost-found
kubectl apply -f k8s/
kubectl get pods,services,pvc -n campus-lost-found
minikube service campus-lost-found -n campus-lost-found
```

The Secret is created separately and is intentionally not committed to the repository. Kubernetes Secret values are base64-encoded, not encrypted by these manifests. Enable encryption-at-rest and use a secret manager for real deployments.

## Demonstrate recovery and scaling

```bash
kubectl get pods -n campus-lost-found
kubectl delete pod <WEB_POD_NAME> -n campus-lost-found
kubectl get pods -n campus-lost-found -w
kubectl scale deployment campus-lost-found --replicas=3 -n campus-lost-found
```

The Deployment replaces deleted pods and allows replica scaling.

## Remove demo resources

```bash
kubectl delete namespace campus-lost-found
```
