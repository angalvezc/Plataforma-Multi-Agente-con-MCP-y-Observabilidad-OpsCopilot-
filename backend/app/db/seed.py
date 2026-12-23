"""Fill the database with sample data: python -m app.db.seed [--reset]"""

import argparse
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.db.models import (
    Base,
    Incident,
    IncidentStatus,
    Priority,
    Severity,
    Ticket,
    TicketStatus,
)
from app.db.session import get_engine, init_db, session_scope


def build_sample_data(now: datetime) -> list[Incident | Ticket]:
    def ago(**delta: float) -> datetime:
        return now - timedelta(**delta)

    payments_504 = Incident(
        title="Errores 504 intermitentes en el checkout",
        description=(
            "El 12% de las peticiones a POST /v1/payments termina en 504 desde el último "
            "despliegue. La latencia p99 pasó de 800 ms a 30 s."
        ),
        service="payments-api",
        severity=Severity.CRITICAL,
        status=IncidentStatus.INVESTIGATING,
        created_at=ago(hours=2),
    )
    pool_exhausted = Incident(
        title="Pool de conexiones a PostgreSQL agotado",
        description=(
            "orders-api registra 'QueuePool limit of size 20 overflow 10 reached'. "
            "Hay 97 de 100 conexiones en uso, la mayoría en 'idle in transaction'."
        ),
        service="orders-api",
        severity=Severity.HIGH,
        status=IncidentStatus.OPEN,
        created_at=ago(hours=5),
    )
    queue_backlog = Incident(
        title="Retraso en el envío de correos de confirmación",
        description=(
            "La cola 'emails' acumula 48.000 mensajes. Los workers consumen 20 msg/s "
            "frente a los 150 habituales."
        ),
        service="notifications-worker",
        severity=Severity.MEDIUM,
        status=IncidentStatus.OPEN,
        created_at=ago(hours=9),
    )
    slow_search = Incident(
        title="Búsqueda del catálogo lenta en horas pico",
        description="GET /search supera los 4 s entre las 18:00 y las 21:00.",
        service="catalog-api",
        severity=Severity.LOW,
        status=IncidentStatus.OPEN,
        created_at=ago(days=3),
    )
    expired_cert = Incident(
        title="Certificado TLS caducado en el inicio de sesión",
        description="Los clientes reciben ERR_CERT_DATE_INVALID al acceder a auth-service.",
        service="auth-service",
        severity=Severity.CRITICAL,
        status=IncidentStatus.RESOLVED,
        root_cause="La renovación automática falló: el token de la API de DNS había caducado.",
        created_at=ago(days=12),
        resolved_at=ago(days=12, hours=-1.5),
    )
    memory_leak = Incident(
        title="Reinicios por OOMKilled en payments-api",
        description="Los pods se reinician cada 6 horas al alcanzar el límite de 512 MiB.",
        service="payments-api",
        severity=Severity.HIGH,
        status=IncidentStatus.RESOLVED,
        root_cause="Caché en memoria sin límite de tamaño; se sustituyó por una caché LRU.",
        created_at=ago(days=20),
        resolved_at=ago(days=18),
    )
    disk_full = Incident(
        title="Disco lleno en el servidor de logs",
        description="/var/log al 100%; se dejaron de recibir logs durante 40 minutos.",
        service="logging",
        severity=Severity.MEDIUM,
        status=IncidentStatus.RESOLVED,
        root_cause="logrotate estaba desactivado desde la última actualización del sistema.",
        created_at=ago(days=30),
        resolved_at=ago(days=30, hours=-3),
    )

    return [
        payments_504,
        pool_exhausted,
        queue_backlog,
        slow_search,
        expired_cert,
        memory_leak,
        disk_full,
        Ticket(
            title="Revertir el último despliegue de payments-api",
            description="Volver a la versión anterior y comprobar si la tasa de 504 baja.",
            priority=Priority.URGENT,
            status=TicketStatus.IN_PROGRESS,
            incident=payments_504,
            created_at=ago(hours=1),
        ),
        Ticket(
            title="Añadir índice a la búsqueda del catálogo",
            description="Analizar el plan de ejecución y crear el índice que falta.",
            priority=Priority.LOW,
            incident=slow_search,
            created_at=ago(days=2),
        ),
        Ticket(
            title="Alertar 30 días antes de que caduque un certificado",
            description="Acción de seguimiento del incidente de auth-service.",
            priority=Priority.HIGH,
            status=TicketStatus.CLOSED,
            incident=expired_cert,
            created_at=ago(days=11),
        ),
        Ticket(
            title="Documentar el procedimiento de guardias",
            description="Escribir la guía de escalado para el equipo de operaciones.",
            created_at=ago(days=6),
        ),
    ]


def seed(reset: bool = False) -> bool:
    """Insert the sample data. Returns False if there was already data and reset is off."""
    if reset:
        Base.metadata.drop_all(get_engine())
    init_db()
    with session_scope() as session:
        for model in (Incident, Ticket):
            if session.scalar(select(func.count()).select_from(model)):
                return False
        session.add_all(build_sample_data(datetime.now(UTC)))
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Carga datos de prueba en la base de datos.")
    parser.add_argument(
        "--reset", action="store_true", help="BORRA incidents y tickets antes de cargar los datos"
    )
    if seed(reset=parser.parse_args().reset):
        print("Datos de prueba cargados.")
    else:
        print("La base de datos ya tiene datos; no se cambió nada. Usa --reset para recrearla.")


if __name__ == "__main__":
    main()
