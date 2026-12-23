# Runbook: mensajes acumulados en una cola

## Síntomas
Los correos de confirmación llegan tarde y la cola `emails` crece sin parar. El consumo normal de notifications-worker es de 150 mensajes por segundo.

## Diagnóstico
- Comprueba cuántos workers están activos y si alguno se reinicia.
- Mira si el proveedor de correo está limitando las peticiones con respuestas 429.
- Revisa la cola de mensajes fallidos `emails-dlq`: un mensaje defectuoso puede bloquear a los workers.

## Solución
Si faltan workers, escala a 10 réplicas: `kubectl scale deployment/notifications-worker --replicas=10`. Si hay respuestas 429, no escales: reduce la concurrencia con `WORKER_CONCURRENCY` y pide una ampliación de cuota.
