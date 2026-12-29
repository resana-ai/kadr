# KadrComponentDown

**Severity:** page

## What it means

Prometheus has not been able to scrape one of the Kadr deployments for five minutes. The pods are gone, crash-looping or not ready.

## Diagnose

```bash
kubectl -n kadr get pods -l app.kubernetes.io/instance=kadr
kubectl -n kadr describe pod <pod>
kubectl -n kadr logs <pod> --previous
```

- `CrashLoopBackOff` right after a release usually means a settings error. The services refuse to start with unsafe production settings, such as a short secret key or insecure cookies, and they say which setting is wrong.
- `ImagePullBackOff`: the image tag does not exist in GHCR, or the pull secret expired.
- Pending pods: there is no capacity, or a PodDisruptionBudget is blocking a node drain.

## Mitigate

Roll back the release, or fix the setting in the ExternalSecret / values and `helm upgrade` again. Workers that come back resume from their committed Kafka offsets, and the API's outbox catches up on its own.
