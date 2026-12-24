import threading

import pytest
from mcp import Client
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import observability
from app.agents import toolbox
from app.config import Settings, get_settings
from app.mcp_server.server import mcp


@pytest.fixture
def endpoint(monkeypatch):
    def configure(value: str) -> None:
        monkeypatch.setenv("PHOENIX_ENDPOINT", value)
        get_settings.cache_clear()

    yield configure
    get_settings.cache_clear()


def test_tracing_is_off_without_an_endpoint(monkeypatch):
    monkeypatch.setattr(observability, "_is_reachable", lambda url: pytest.fail("not expected"))
    monkeypatch.delenv("PHOENIX_ENDPOINT", raising=False)
    # Without .env, which on the developer's computer may have an endpoint.
    monkeypatch.setattr(observability, "get_settings", lambda: Settings(_env_file=None))
    assert observability.setup_tracing() is False


def test_tracing_starts_when_phoenix_becomes_available(endpoint, monkeypatch, caplog):
    answers = iter([False, False, True])
    started = threading.Event()
    calls = []

    def start(*args):
        calls.append(args)
        started.set()

    monkeypatch.setattr(observability, "RETRY_SECONDS", 0)
    monkeypatch.setattr(observability, "_is_reachable", lambda url: next(answers))
    monkeypatch.setattr(observability, "_start", start)
    endpoint("http://phoenix:6006")
    assert observability.setup_tracing(langchain=False) is False  # It does not wait.
    assert "Phoenix no responde" in caplog.text
    assert started.wait(timeout=5)
    assert calls == [("http://phoenix:6006", False)]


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
