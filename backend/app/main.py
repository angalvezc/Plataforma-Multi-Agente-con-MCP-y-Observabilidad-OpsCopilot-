"""OpsCopilot API: python -m uvicorn app.main:app"""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from langgraph.graph.state import CompiledStateGraph

from app.agents.runtime import open_graph
from app.api.routes import router
from app.api.turns import TurnRunner
from app.config import get_settings


def create_app(
    graph_context: Callable[[], AbstractAsyncContextManager[CompiledStateGraph]] = open_graph,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with graph_context() as graph:
            app.state.graph = graph
            app.state.runner = TurnRunner(graph)
            yield
            await app.state.runner.close()

    settings = get_settings()
    app = FastAPI(title="OpsCopilot", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    # The API has no login. This keeps other websites from reaching it through DNS rebinding.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.include_router(router)
    return app


app = create_app()
