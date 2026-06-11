"""Moka Studio Agent — LangGraph-based voice synthesis orchestration.

Import submodules lazily. Eager import here pulls in langchain (~4s),
langgraph, transformers, and all tool dependencies at startup.
"""