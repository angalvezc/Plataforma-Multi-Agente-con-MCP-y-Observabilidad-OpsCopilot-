"""Traces for Arize Phoenix. Off unless PHOENIX_ENDPOINT is set."""

import logging
import socket
import time
from threading import Thread
from urllib.parse import urlsplit

from app.config import get_settings

logger = logging.getLogger(__name__)

PROJECT_NAME = "opscopilot"
RETRY_SECONDS = 5


def _is_reachable(url: str) -> bool:
    parts = urlsplit(url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        with socket.create_connection((parts.hostname or "", port), timeout=2):
            return True
    except OSError:
        return False


def setup_tracing(*, langchain: bool = True) -> bool:
    """Send traces to Phoenix, if it is configured. Returns whether it is already running.

    Phoenix may start later, so its absence never blocks the application.
    """
    endpoint = get_settings().phoenix_endpoint
    if not endpoint:
        return False
    if not _is_reachable(endpoint):
        logger.warning("Phoenix no responde en %s; sin trazas hasta que arranque", endpoint)
        Thread(target=_start_when_ready, args=(endpoint, langchain), daemon=True).start()
        return False
    _start(endpoint, langchain)
    return True


def _start_when_ready(endpoint: str, langchain: bool) -> None:
    while not _is_reachable(endpoint):
        time.sleep(RETRY_SECONDS)
    _start(endpoint, langchain)


def _start(endpoint: str, langchain: bool) -> None:
    """The MCP SDK creates its own spans and links those of the client and the server."""
    from phoenix.otel import register

    # Not verbose: it prints to stdout, which in the MCP server carries the protocol.
    provider = register(
        endpoint=f"{endpoint.rstrip('/')}/v1/traces",
        project_name=PROJECT_NAME,
        protocol="http/protobuf",
        batch=True,
        verbose=False,
    )
    # If Phoenix stops later, losing traces must not fill the terminal with errors.
    logging.getLogger("opentelemetry").setLevel(logging.CRITICAL)
    if langchain:
        from openinference.instrumentation.langchain import LangChainInstrumentor

        LangChainInstrumentor().instrument(tracer_provider=provider)
