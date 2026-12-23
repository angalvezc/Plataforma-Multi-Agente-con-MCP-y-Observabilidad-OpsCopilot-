from langchain_core.language_models import BaseChatModel

from app.config import Settings


class MissingApiKeyError(RuntimeError):
    pass


def create_llm(settings: Settings) -> BaseChatModel:
    """Chat model of the configured provider. Retries cover the free tier rate limits."""
    if settings.llm_provider == "groq":
        if settings.groq_api_key is None:
            raise MissingApiKeyError("Falta GROQ_API_KEY en backend/.env")
        from langchain_groq import ChatGroq

        return ChatGroq(
            model=settings.groq_model, api_key=settings.groq_api_key, max_retries=4, timeout=60
        )

    if settings.gemini_api_key is None:
        raise MissingApiKeyError("Falta GEMINI_API_KEY en backend/.env")
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        max_retries=4,
        timeout=60,
    )
