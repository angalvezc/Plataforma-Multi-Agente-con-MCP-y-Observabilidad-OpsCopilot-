"""Start the server over stdio and call its read-only tools: python -m app.mcp_server.try_client"""

import asyncio
import json
import os
import sys

from mcp import Client, StdioServerParameters

from app.config import BACKEND_DIR


async def main() -> None:
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_server.server"],
        cwd=BACKEND_DIR,
        env=dict(os.environ),
    )
    async with Client(server, read_timeout_seconds=120) as client:
        tools = await client.list_tools()
        print("Herramientas:", ", ".join(tool.name for tool in tools.tools))
        for name, arguments in (
            ("query_incidents", {"severity": "critical"}),
            ("search_docs", {"query": "errores 504 en pagos", "top_k": 2}),
        ):
            result = await client.call_tool(name, arguments)
            print(f"\n{name}({arguments}):")
            print(json.dumps(result.structured_content, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
