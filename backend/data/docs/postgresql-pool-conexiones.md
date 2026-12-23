# Runbook: pool de conexiones a PostgreSQL agotado

## Síntomas
La aplicación registra `QueuePool limit of size 20 overflow 10 reached` o PostgreSQL responde `too many clients already`.

## Diagnóstico
Cuenta las conexiones por estado:

```sql
SELECT state, count(*) FROM pg_stat_activity GROUP BY state;
```

Muchas conexiones en `idle in transaction` indican transacciones que no se cierran, normalmente por una llamada HTTP dentro de la transacción o por un error sin rollback.

## Solución
1. Termina las sesiones que lleven más de 10 minutos en `idle in transaction` con `pg_terminate_backend(pid)`.
2. Configura `idle_in_transaction_session_timeout = '60s'` para que no se repita.
3. Corrige el código que mantiene abierta la transacción.

No aumentes `max_connections` como primera medida: consume más memoria y oculta la causa.
