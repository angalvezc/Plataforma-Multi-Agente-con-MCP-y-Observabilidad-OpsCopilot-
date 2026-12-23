"""LangGraph graph: an orchestrator, read-only agents and a ticket flow with approval.

orchestrator -> incidents_agent | docs_agent | tickets_agent -> orchestrator
orchestrator -> draft_ticket | draft_update -> approval (interrupt) -> apply_proposal -> responder
orchestrator -> responder
"""

import json
from typing import Literal

from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt

from app.agents import prompts
from app.agents.model_pool import ModelPool
from app.agents.state import AgentState, Decision, Finding, Proposal, TicketChanges, TicketDraft
from app.agents.toolbox import Toolbox

# Both limits protect the free tier quota from loops.
MAX_STEPS = 5
MAX_TOOL_ROUNDS = 3
HISTORY_MESSAGES = 10


def _context(state: AgentState, system: str) -> list[AnyMessage]:
    """System prompt, recent conversation and what this turn has found so far."""
    progress: dict = {"hallazgos": state["findings"]}
    if state["ticket_outcome"]:
        progress["resultado_del_ticket"] = state["ticket_outcome"]
    elif system == prompts.RESPONDER and state["task"]:
        # The orchestrator knows why it chose to answer, e.g. that something cannot be done.
        progress["qué_responder"] = state["task"]
    return [
        SystemMessage(system),
        *state["messages"][-HISTORY_MESSAGES:],
        HumanMessage(
            "Estado del turno (datos internos, no es un mensaje del usuario):\n"
            + json.dumps(progress, ensure_ascii=False)
        ),
    ]


async def run_tool_agent(
    llm: ModelPool, toolbox: Toolbox, tool_names: tuple[str, ...], system: str, task: str
) -> str:
    """Let the model call the given tools until it answers, and return the answer."""
    model = llm.bind_tools(toolbox.schemas(tool_names))
    messages: list[AnyMessage] = [SystemMessage(system), HumanMessage(task)]
    outputs: list[str] = []
    for _ in range(MAX_TOOL_ROUNDS):
        reply = await model.ainvoke(messages)
        if not reply.tool_calls:
            return reply.text
        messages.append(reply)
        for call in reply.tool_calls:
            if call["name"] in tool_names:
                output = await toolbox.call(call["name"], call["args"])
                text, is_error = output.text, output.is_error
            else:
                # Models can invent calls. Write tools must stay behind the approval.
                text, is_error = f"Tool {call['name']} is not allowed", True
            outputs.append(text)
            messages.append(
                ToolMessage(
                    text, tool_call_id=call["id"], status="error" if is_error else "success"
                )
            )
    return "Límite de consultas alcanzado. Resultados sin resumir:\n" + "\n".join(outputs)


def build_graph(
    llm: ModelPool, toolbox: Toolbox, checkpointer: BaseCheckpointSaver
) -> CompiledStateGraph:
    async def orchestrator(
        state: AgentState,
    ) -> Command[
        Literal[
            "incidents_agent",
            "docs_agent",
            "tickets_agent",
            "draft_ticket",
            "draft_update",
            "responder",
        ]
    ]:
        if state["steps"] >= MAX_STEPS:
            return Command(goto="responder", update={"task": ""})
        decision = await llm.with_structured_output(Decision).ainvoke(
            _context(state, prompts.ORCHESTRATOR)
        )
        consulted = {finding["agent"] for finding in state["findings"]}
        if decision.next == "update_ticket" and "tickets" not in consulted:
            # Models tend to skip this and mix up ticket and incident ids.
            decision = Decision(
                next="tickets", task=f"Consulta el ticket que se quiere cambiar: {decision.task}"
            )
        destinations = {
            "incidents": "incidents_agent",
            "docs": "docs_agent",
            "tickets": "tickets_agent",
            "create_ticket": "draft_ticket",
            "update_ticket": "draft_update",
            "respond": "responder",
        }
        return Command(
            goto=destinations[decision.next],
            update={"task": decision.task, "steps": state["steps"] + 1},
        )

    async def incidents_agent(state: AgentState) -> dict:
        result = await run_tool_agent(
            llm, toolbox, ("query_incidents",), prompts.INCIDENTS, state["task"]
        )
        finding = Finding(agent="incidents", task=state["task"], result=result)
        return {"findings": [*state["findings"], finding]}

    async def docs_agent(state: AgentState) -> dict:
        result = await run_tool_agent(llm, toolbox, ("search_docs",), prompts.DOCS, state["task"])
        finding = Finding(agent="docs", task=state["task"], result=result)
        return {"findings": [*state["findings"], finding]}

    async def tickets_agent(state: AgentState) -> dict:
        result = await run_tool_agent(
            llm, toolbox, ("query_tickets",), prompts.TICKETS, state["task"]
        )
        finding = Finding(agent="tickets", task=state["task"], result=result)
        return {"findings": [*state["findings"], finding]}

    async def draft_ticket(state: AgentState) -> dict:
        draft = await llm.with_structured_output(TicketDraft).ainvoke(
            _context(state, prompts.CREATE_TICKET)
        )
        return {
            "proposal": Proposal(action="create_ticket", arguments=draft.model_dump(), current=None)
        }

    async def draft_update(state: AgentState) -> Command[Literal["approval", "responder"]]:
        draft = await llm.with_structured_output(TicketChanges).ainvoke(
            _context(state, prompts.UPDATE_TICKET)
        )
        # The current values come from the database, so the user compares against real data.
        output = await toolbox.call("query_tickets", {"ticket_id": draft.ticket_id})
        found = [] if output.is_error else json.loads(output.text)["tickets"]
        if not found:
            outcome = f"Error, no se ha cambiado nada: el ticket {draft.ticket_id} no existe."
            return Command(goto="responder", update={"ticket_outcome": outcome})
        current = found[0]
        changes = {
            field: value
            for field, value in draft.model_dump(exclude={"ticket_id"}).items()
            if value is not None and value != current[field]
        }
        if not changes:
            outcome = f"No se ha cambiado nada: el ticket {draft.ticket_id} ya tiene esos valores."
            return Command(goto="responder", update={"ticket_outcome": outcome})
        proposal = Proposal(
            action="update_ticket",
            arguments={"ticket_id": draft.ticket_id, **changes},
            current=current,
        )
        return Command(goto="approval", update={"proposal": proposal})

    # Resuming runs this node again from its first line, so it must do nothing but ask.
    def approval(state: AgentState) -> Command[Literal["apply_proposal", "responder"]]:
        answer = interrupt(state["proposal"])
        if isinstance(answer, dict) and answer.get("approved") is True:
            return Command(goto="apply_proposal")
        feedback = answer.get("feedback") if isinstance(answer, dict) else None
        outcome = "El usuario rechazó la propuesta; no se ha guardado nada."
        if feedback:
            outcome += f" Motivo: {feedback}"
        return Command(goto="responder", update={"ticket_outcome": outcome, "proposal": None})

    async def apply_proposal(state: AgentState) -> dict:
        proposal = state["proposal"]
        output = await toolbox.call(proposal["action"], proposal["arguments"])
        if output.is_error:
            prefix = "Error, no se ha guardado nada: "
        elif proposal["action"] == "create_ticket":
            prefix = "Ticket creado: "
        else:
            prefix = "Ticket actualizado: "
        return {
            "ticket_outcome": prefix + output.text,
            "saved_ticket": None if output.is_error else json.loads(output.text),
            "proposal": None,
        }

    async def responder(state: AgentState) -> dict:
        return {"messages": [await llm.ainvoke(_context(state, prompts.RESPONDER))]}

    graph = StateGraph(AgentState)
    for node in (
        orchestrator,
        incidents_agent,
        docs_agent,
        tickets_agent,
        draft_ticket,
        draft_update,
        approval,
        apply_proposal,
        responder,
    ):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "orchestrator")
    graph.add_edge("incidents_agent", "orchestrator")
    graph.add_edge("docs_agent", "orchestrator")
    graph.add_edge("tickets_agent", "orchestrator")
    graph.add_edge("draft_ticket", "approval")
    graph.add_edge("apply_proposal", "responder")
    graph.add_edge("responder", END)
    return graph.compile(checkpointer=checkpointer)
