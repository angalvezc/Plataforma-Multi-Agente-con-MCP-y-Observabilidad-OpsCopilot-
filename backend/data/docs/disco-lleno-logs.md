# Runbook: disco lleno en servidores de logs

## Diagnóstico
Localiza los directorios que más ocupan con `df -h` y `du -xh /var/log --max-depth=1 | sort -h`.

## Solución
1. Comprueba que logrotate está activo: `systemctl status logrotate.timer`.
2. Fuerza una rotación: `logrotate -f /etc/logrotate.conf`.
3. No borres un log que un proceso tiene abierto, porque el espacio no se libera. Vacíalo con `truncate -s 0 archivo.log`.

## Prevención
Configura una alerta cuando el disco llegue al 80% y conserva los logs locales durante 7 días como máximo.
