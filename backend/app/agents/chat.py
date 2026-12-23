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
from app.agents.state import Proposal, new_turn
from app.agents.toolbox import open_toolbox
from app.config import get_settings

STEP_LABELS = {
    "incidents_agent": "Incidentes consultados",
    "docs_agent": "Documentación consultada",
    "tickets_agent": "Tickets consultados",
    "draft_ticket": "Ticket redactado",
    "draft_update": "Cambios preparados",
    "apply_proposal": "Petición enviada",
}

FIELD_LABELS = {
    "title": "Título",
    "priority": "Prioridad",
    "status": "Estado",
    "incident_id": "Incidente",
    "description": "Descripción",
}


async def ask(prompt: str) -> str:
    # In a thread, so the connection with the MCP server stays alive while waiting.
    return (await asyncio.to_thread(input, prompt)).strip()


def describe_proposal(proposal: Proposal) -> str:
    arguments, current = proposal["arguments"], proposal["current"]
    if current is None:
        lines = ["--- Ticket nuevo pendiente de aprobación ---"]
    else:
        lines = [f"--- Cambios en el ticket {current['id']} pendientes de aprobación ---"]
        if "title" not in arguments:
            lines.append(f"Ticket: {current['title']}")
    for field, label in FIELD_LABELS.items():
        if field not in arguments:
            continue
        value = arguments[field] or "ninguno"
        if current is None:
            lines.append(f"{label}: {value}")
        elif field == "description":
            lines += [f"{label} actual: {current[field]}", f"{label} nueva: {value}"]
        else:
            lines.append(f"{label}: {current[field] or 'ninguno'} -> {value}")
    return "\n".join(lines)


async def ask_approval(proposal: Proposal) -> dict:
    print(f"\n{describe_proposal(proposal)}")
    question = "¿Crear este ticket?" if proposal["current"] is None else "¿Guardar los cambios?"
    if (await ask(f"{question} [s/N] ")).lower() in {"s", "si", "sí"}:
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
    # Models may write characters that the console cannot show.
    sys.stdout.reconfigure(errors="replace")
    try:
        asyncio.run(chat(parser.parse_args().thread))
    except MissingApiKeyError as error:
        sys.exit(str(error))
    except (KeyboardInterrupt, EOFError):
        print()


if __name__ == "__main__":
    main()
