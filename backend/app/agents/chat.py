"""Talk to the agents in the terminal: python -m app.agents.chat [--thread NAME]"""

import argparse
import asyncio
import sys

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from app.agents.graph import build_graph
from app.agents.llm import MissingApiKeyError, create_llm
from app.agents.model_pool import ModelsUnavailableError
from app.agents.state import new_turn
from app.agents.toolbox import open_toolbox
from app.config import get_settings

STEP_LABELS = {
    "incidents_agent": "Incidentes consultados",
    "docs_agent": "Documentación consultada",
    "ticket_agent": "Ticket redactado",
    "create_ticket": "Petición de ticket enviada",
}


async def ask(prompt: str) -> str:
    # In a thread, so the connection with the MCP server stays alive while waiting.
    return (await asyncio.to_thread(input, prompt)).strip()


async def ask_approval(request: dict) -> dict:
    draft = request["arguments"]
    print("\n--- Ticket pendiente de aprobación ---")
    print(f"Título:      {draft['title']}")
    print(f"Prioridad:   {draft['priority']}")
    print(f"Incidente:   {draft['incident_id'] or 'ninguno'}")
    print(f"Descripción: {draft['description']}")
    if (await ask("¿Crear este ticket? [s/N] ")).lower() in {"s", "si", "sí"}:
        return {"approved": True}
    return {"approved": False, "feedback": await ask("Motivo (opcional): ")}


async def run(graph: CompiledStateGraph, config: dict, graph_input) -> None:
    """Run until the turn ends, asking for approval each time the graph stops."""
    while graph_input is not None:
        async for update in graph.astream(graph_input, config, stream_mode="updates"):
            for node, values in update.items():
                if node in STEP_LABELS:
                    print(f"  · {STEP_LABELS[node]}")
                elif node == "responder":
                    print(f"\n{values['messages'][-1].text}")
        graph_input = await resume_input(graph, config)


async def resume_input(graph: CompiledStateGraph, config: dict) -> Command | None:
    pending = (await graph.aget_state(config)).interrupts
    if not pending:
        return None
    return Command(resume=await ask_approval(pending[0].value))


async def chat(thread: str) -> None:
    settings = get_settings()
    llm = create_llm(settings)
    config = {"configurable": {"thread_id": thread}}
    async with (
        AsyncSqliteSaver.from_conn_string(str(settings.checkpoints_path)) as checkpointer,
        open_toolbox() as toolbox,
    ):
        graph = build_graph(llm, toolbox, checkpointer)
        print("OpsCopilot. Escribe 'salir' para terminar.")
        # A ticket may have been left waiting when the program was closed.
        next_input = await resume_input(graph, config)
        while True:
            if next_input is None:
                text = await ask("\nTú: ")
                if text.lower() == "salir":
                    return
                if not text:
                    continue
                next_input = new_turn(text)
            try:
                await run(graph, config, next_input)
            except ModelsUnavailableError as error:
                print(f"\n{error}", file=sys.stderr)
            except Exception as error:  # An error in one turn should not end the chat.
                print(f"\nError ({type(error).__name__}): {error}", file=sys.stderr)
            next_input = None


def main() -> None:
    parser = argparse.ArgumentParser(description="Conversa con OpsCopilot.")
    parser.add_argument("--thread", default="default", help="nombre de la conversación")
    try:
        asyncio.run(chat(parser.parse_args().thread))
    except MissingApiKeyError as error:
        sys.exit(str(error))
    except (KeyboardInterrupt, EOFError):
        print()


if __name__ == "__main__":
    main()
