from langchain_core.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelRateLimitError,
    ModelTimeoutError,
)
from langchain_core.language_models import BaseChatModel

from app.agents.model_pool import ModelPool, PooledModel
from app.config import Settings

TEMPORARY_ERRORS = (ModelAPIError, ModelConnectionError, ModelRateLimitError, ModelTimeoutError)
TIMEOUT_SECONDS = 60


class MissingApiKeyError(RuntimeError):
    pass


def create_llm(settings: Settings) -> ModelPool:
    """Models of the configured provider: the main one first, then its fallbacks."""
    if settings.llm_provider == "groq":
        if settings.groq_api_key is None:
            raise MissingApiKeyError("Falta GROQ_API_KEY en backend/.env")
        import groq
        from langchain_groq import ChatGroq

        def create(name: str) -> BaseChatModel:
            return ChatGroq(
                model=name,
                api_key=settings.groq_api_key,
                max_retries=0,
                timeout=TIMEOUT_SECONDS,
            )

        names = [settings.groq_model, *settings.groq_fallback_models]
        errors = (
            *TEMPORARY_ERRORS,
            groq.RateLimitError,
            groq.InternalServerError,
            groq.APIConnectionError,
        )
    else:
        if settings.gemini_api_key is None:
            raise MissingApiKeyError("Falta GEMINI_API_KEY en backend/.env")
        from langchain_google_genai import ChatGoogleGenerativeAI

        def create(name: str) -> BaseChatModel:
            # One attempt: moving to another model is faster than insisting on a busy one.
            return ChatGoogleGenerativeAI(
                model=name,
                google_api_key=settings.gemini_api_key,
                max_retries=1,
                timeout=TIMEOUT_SECONDS,
            )

        names = [settings.gemini_model, *settings.gemini_fallback_models]
        errors = TEMPORARY_ERRORS

    return ModelPool(
        [
            PooledModel(name, create(name), settings.llm_requests_per_minute)
            for name in dict.fromkeys(names)  # Drops repeated names, keeping the order.
        ],
        errors,
    )
