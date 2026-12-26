from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI

from app_settings import get_setting


def create_llm():
    provider = (get_setting("LLM_PROVIDER") or "").lower()
    model = get_setting("LLM_MODEL") or ""

    if not provider:
        raise ValueError("Set LLM_PROVIDER to 'groq' or 'openai'.")

    if provider not in ("groq", "openai"):
        raise ValueError(
            f"Unsupported LLM_PROVIDER {provider!r}; choose 'groq' or 'openai'."
        )

    if not model:
        raise ValueError("Set LLM_MODEL for the selected LLM_PROVIDER.")

    if provider == "groq":
        return ChatGroq(model_name=model, temperature=0.7)

    return ChatOpenAI(
        model=model,
        temperature=0.7,
        reasoning_effort="none",
    )
