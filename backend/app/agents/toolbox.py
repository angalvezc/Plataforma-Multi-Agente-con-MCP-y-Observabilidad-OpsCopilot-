"""Bridge between LangChain models and the MCP server.

langchain-mcp-adapters does the same but requires version 1 of the MCP SDK.
"""

import json
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from mcp import Client, StdioServerParameters, stdio_client
from openinference.instrumentation.langchain import LangChainInstrumentor, get_current_span
from openinference.semconv.trace import OpenInferenceSpanKindValues, SpanAttributes
from opentelemetry import trace

from app.config import BACKEND_DIR, DATA_DIR

# Does nothing until tracing is set up.
tracer = trace.get_tracer(__name__)


@dataclass(frozen=True)
class ToolOutput:
    text: str
    is_error: bool


class Toolbox:
    def __init__(self, client: Client, schemas: dict[str, dict]) -> None:
        self._client = client
        self._schemas = schemas

    @classmethod
    async def create(cls, client: Client) -> "Toolbox":
        tools = (await client.list_tools()).tools
        return cls(
            client,
            {
                tool.name: {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description or "",
                        "parameters": tool.input_schema,
                    },
                }
                for tool in tools
            },
        )

    def schemas(self, names: tuple[str, ...]) -> list[dict]:
        """Tool definitions in the format that `bind_tools` accepts."""
        return [self._schemas[name] for name in names]

    async def call(self, name: str, arguments: dict) -> ToolOutput:
        # LangChain does not make its span the current one, so the parent has to be looked up.
        traced = LangChainInstrumentor().is_instrumented_by_opentelemetry
        parent = get_current_span() if traced else None
        attributes = {
            SpanAttributes.OPENINFERENCE_SPAN_KIND: OpenInferenceSpanKindValues.TOOL.value,
            SpanAttributes.TOOL_NAME: name,
            SpanAttributes.INPUT_VALUE: json.dumps(arguments, ensure_ascii=False),
        }
        with tracer.start_as_current_span(
            name,
            context=trace.set_span_in_context(parent) if parent else None,
            attributes=attributes,
        ) as span:
            result = await self._client.call_tool(name, arguments)
            if result.structured_content is not None and not result.is_error:
                text = json.dumps(result.structured_content, ensure_ascii=False)
            else:
                text = "\n".join(block.text for block in result.content if block.type == "text")
            span.set_attribute(SpanAttributes.OUTPUT_VALUE, text)
            span.set_status(trace.StatusCode.ERROR if result.is_error else trace.StatusCode.OK)
        return ToolOutput(text, bool(result.is_error))


@asynccontextmanager
async def open_toolbox() -> AsyncIterator[Toolbox]:
    """Start the MCP server as a subprocess. Its log goes to data/mcp_server.log."""
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_server.server"],
        cwd=BACKEND_DIR,
        env=dict(os.environ),
    )
    with open(DATA_DIR / "mcp_server.log", "w", encoding="utf-8") as log:
        # The first search loads the embedding model, hence the long timeout.
        async with Client(stdio_client(server, errlog=log), read_timeout_seconds=120) as client:
            yield await Toolbox.create(client)
