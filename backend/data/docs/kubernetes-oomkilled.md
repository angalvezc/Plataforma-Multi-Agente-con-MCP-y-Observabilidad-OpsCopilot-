# Runbook: pods reiniciados por falta de memoria

## Síntomas
Los pods se reinician cada pocas horas y `kubectl describe pod` muestra `Reason: OOMKilled` con código de salida 137.

## Diagnóstico
Mira la gráfica de memoria. Si crece de forma constante hasta el límite, es una fuga; si sube de golpe, es un pico de carga. Las cachés en memoria sin límite de tamaño son la causa más habitual de fuga.

## Solución
- **Fuga:** limita el tamaño de las cachés, por ejemplo con una política LRU, y toma un volcado de memoria antes de reiniciar.
- **Pico de carga:** sube `resources.limits.memory` y añade réplicas.
