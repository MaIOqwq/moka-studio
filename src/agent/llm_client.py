"""DeepSeek LLM client — OpenAI-compatible wrapper."""
from langchain_openai import ChatOpenAI
from .config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL


def get_llm(temperature=0.3, streaming=True):
    """Return a configured DeepSeek ChatOpenAI instance."""
    return ChatOpenAI(
        api_key=DEEPSEEK_API_KEY,
        base_url=DEEPSEEK_BASE_URL,
        model=DEEPSEEK_MODEL,
        temperature=temperature,
        streaming=streaming,
    )
