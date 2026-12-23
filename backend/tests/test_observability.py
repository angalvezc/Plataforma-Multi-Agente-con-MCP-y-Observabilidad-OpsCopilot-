import socket

import pytest
from mcp import Client
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.agents import toolbox
from app.config import get_settings
from app.mcp_server.server import mcp
from app.observability import setup_tracing


@pytest.fixture
def endpoint(monkeypatch):
    def configure(value: str) -> None:
        monkeypatch.setenv("PHOENIX_ENDPOINT", value)
        get_settings.cache_clear()

    yield configure
    get_settings.cache_clear()


def test_tracing_is_skipped_when_phoenix_is_not_running(endpoint, caplog):
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))  # Reserved but not listening.
        endpoint(f"http://127.0.0.1:{unused.getsockname()[1]}")
        assert setup_tracing() is False
    assert "se continúa sin trazas" in caplog.text


async def test_tool_calls_are_traced_with_input_output_and_status(seeded_database, monkeypatch):
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr(toolbox, "tracer", provider.get_tracer("test"))
    async with Client(mcp) as client:
        tools = await toolbox.Toolbox.create(client)
        await tools.call("query_tickets", {"ticket_id": 2})
        await tools.call("update_ticket", {"ticket_id": 99, "status": "closed"})
    good, bad = exporter.get_finished_spans()
    assert good.name == "query_tickets"
    assert good.attributes["openinference.span.kind"] == "TOOL"
    assert good.attributes["input.value"] == '{"ticket_id": 2}'
    assert "Añadir índice" in good.attributes["output.value"]
    assert good.status.is_ok
    assert not bad.status.is_ok
    assert "Ticket 99 does not exist" in bad.attributes["output.value"]
