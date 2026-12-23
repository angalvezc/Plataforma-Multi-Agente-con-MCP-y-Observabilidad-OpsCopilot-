"""LangGraph graph: an orchestrator, two read-only agents and a ticket flow with approval.

orchestrator -> incidents_agent | docs_agent -> orchestrator
orchestrator -> ticket_agent -> approval (interrupt) -> create_ticket -> responder
orchestrator -> responder
"""

import json
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command, interrupt

from app.agents import prompts
from app.agents.state import AgentState, Decision, Finding, TicketDraft
from app.agents.toolbox import Toolbox

# Both limits protect the free tier quota from loops.
MAX_STEPS = 4
MAX_TOOL_ROUNDS = 3
HISTORY_MESSAGES = 10


def _context(state: AgentState, system: str) -> list[AnyMessage]:
    """System prompt, recent conversation and what this turn has found so far."""
    progress: dict = {"hallazgos": state["findings"]}
    if state["ticket_outcome"]:
        progress["resultado_del_ticket"] = state["ticket_outcome"]
    return [
        SystemMessage(system),
        *state["messages"][-HISTORY_MESSAGES:],
        HumanMessage(
            "Estado del turno (datos internos, no es un mensaje del usuario):\n"
            + json.dumps(progress, ensure_ascii=False)
        ),
    ]


async def run_tool_agent(
    llm: BaseChatModel, toolbox: Toolbox, tool_names: tuple[str, ...], system: str, task: str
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
    llm: BaseChatModel, toolbox: Toolbox, checkpointer: BaseCheckpointSaver
) -> CompiledStateGraph:
    async def orchestrator(
        state: AgentState,
    ) -> Command[Literal["incidents_agent", "docs_agent", "ticket_agent", "responder"]]:
        if state["steps"] >= MAX_STEPS:
            return Command(goto="responder")
        decision = await llm.with_structured_output(Decision).ainvoke(
            _context(state, prompts.ORCHESTRATOR)
        )
        destinations = {
            "incidents": "incidents_agent",
            "docs": "docs_agent",
            "ticket": "ticket_agent",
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

    async def ticket_agent(state: AgentState) -> dict:
        draft = await llm.with_structured_output(TicketDraft).ainvoke(
            _context(state, prompts.TICKET)
        )
        return {"draft": draft.model_dump()}

    # Resuming runs this node again from its first line, so it must do nothing but ask.
    def approval(state: AgentState) -> Command[Literal["create_ticket", "responder"]]:
        answer = interrupt({"action": "create_ticket", "arguments": state["draft"]})
        if isinstance(answer, dict) and answer.get("approved") is True:
            return Command(goto="create_ticket")
        feedback = answer.get("feedback") if isinstance(answer, dict) else None
        outcome = "El usuario rechazó el ticket; no se ha creado."
        if feedback:
            outcome += f" Motivo: {feedback}"
        return Command(goto="responder", update={"ticket_outcome": outcome, "draft": None})

    async def create_ticket(state: AgentState) -> dict:
        output = await toolbox.call("create_ticket", state["draft"])
        prefix = "Error, no se ha creado el ticket: " if output.is_error else "Ticket creado: "
        return {"ticket_outcome": prefix + output.text, "draft": None}

    async def responder(state: AgentState) -> dict:
        return {"messages": [await llm.ainvoke(_context(state, prompts.RESPONDER))]}

    graph = StateGraph(AgentState)
    for node in (
        orchestrator,
        incidents_agent,
        docs_agent,
        ticket_agent,
        approval,
        create_ticket,
        responder,
    ):
        graph.add_node(node.__name__, node)
    graph.add_edge(START, "orchestrator")
    graph.add_edge("incidents_agent", "orchestrator")
    graph.add_edge("docs_agent", "orchestrator")
    graph.add_edge("ticket_agent", "approval")
    graph.add_edge("create_ticket", "responder")
    graph.add_edge("responder", END)
    return graph.compile(checkpointer=checkpointer)
