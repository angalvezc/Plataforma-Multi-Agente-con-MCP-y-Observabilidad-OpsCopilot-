from langchain_core.messages import AIMessage


class ScriptedLLM:
    """Returns the scripted replies in order and records what it was asked."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.bound_tools = []

    def bind_tools(self, tools):
        self.bound_tools.append([tool["function"]["name"] for tool in tools])
        return self

    def with_structured_output(self, schema):
        return self

    async def ainvoke(self, messages):
        self.requests.append(messages)
        return self.replies.pop(0)


def tool_call(name: str, **arguments) -> AIMessage:
    return AIMessage("", tool_calls=[{"name": name, "args": arguments, "id": "1"}])
