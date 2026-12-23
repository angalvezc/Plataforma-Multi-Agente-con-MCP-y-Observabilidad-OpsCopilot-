"""Talk to the agents in the terminal: python -m app.agents.chat [--thread NAME]"""

import argparse
import asyncio
import sys

from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from app.agents.llm import MissingApiKeyError
from app.agents.model_pool import ModelsUnavailableError
from app.agents.runtime import open_graph, pending_proposal, run_events, thread_config
from app.agents.state import Proposal, new_turn

STEP_LABELS = {
    "incidents_agent": "Incidentes consultados",
    "docs_agent": "Documentación consultada",
    "tickets_agent": "Tickets consultados",
    "draft_ticket": "Ticket redactado",
    "draft_update": "Cambios preparados",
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


async def run(graph: CompiledStateGraph, thread: str, graph_input: object) -> None:
    """Run until the turn ends, asking for approval each time the graph stops."""
    while graph_input is not None:
        next_input = None
        async for event in run_events(graph, thread, graph_input):
            if event.type == "step" and event.data["status"] == "finished":
                if label := STEP_LABELS.get(event.data["agent"]):
                    print(f"  · {label}")
            elif event.type == "ticket_saved":
                print(f"  · Ticket {event.data['ticket']['id']} guardado")
            elif event.type == "answer":
                print(f"\n{event.data['text']}")
            elif event.type == "proposal":
                next_input = Command(resume=await ask_approval(event.data))
        graph_input = next_input


async def converse(graph: CompiledStateGraph, thread: str) -> None:
    print("OpsCopilot. Escribe 'salir' para terminar.")
    next_input = None
    # A proposal may have been left waiting when the program was closed.
    if proposal := pending_proposal(await graph.aget_state(thread_config(thread))):
        next_input = Command(resume=await ask_approval(proposal))
    while True:
        if next_input is None:
            text = await ask("\nTú: ")
            if text.lower() == "salir":
                return
            if not text:
                continue
            next_input = new_turn(text)
        try:
            await run(graph, thread, next_input)
        except EOFError:
            raise
        except ModelsUnavailableError as error:
            print(f"\n{error}", file=sys.stderr)
        except Exception as error:  # An error in one turn should not end the chat.
            print(f"\nError ({type(error).__name__}): {error}", file=sys.stderr)
        next_input = None


async def chat(thread: str) -> None:
    async with open_graph() as graph:
        try:
            await converse(graph, thread)
        except EOFError:  # The input was closed. A pending proposal is kept for next time.
            print()


def main() -> None:
    parser = argparse.ArgumentParser(description="Conversa con OpsCopilot.")
    parser.add_argument("--thread", default="default", help="nombre de la conversación")
    # Models may write characters that the console cannot show.
    sys.stdout.reconfigure(errors="replace")
    try:
        asyncio.run(chat(parser.parse_args().thread))
    except MissingApiKeyError as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        print()


if __name__ == "__main__":
    main()
