# Runbook: errores 504 en payments-api

## Síntomas
Las peticiones a `POST /v1/payments` terminan en 504 y la latencia p99 supera los 10 segundos. El gateway corta la petición a los 30 segundos.

## Diagnóstico
1. Comprueba si el problema empezó con un despliegue: `kubectl rollout history deployment/payments-api`.
2. Revisa la latencia del proveedor de pagos externo en el panel "Payments / Upstream".
3. Busca en los logs `upstream timed out` y agrupa por versión del pod.

## Solución
Si los errores empezaron tras un despliegue, vuelve a la versión anterior:

```bash
kubectl rollout undo deployment/payments-api
kubectl rollout status deployment/payments-api
```

Si el proveedor externo responde lento, activa el modo degradado con `PAYMENTS_ASYNC_MODE=true`: los pagos se encolan y se confirman después.

## Escalado
Si la tasa de error supera el 5% durante más de 15 minutos, avisa al equipo de Pagos y declara un incidente crítico.
