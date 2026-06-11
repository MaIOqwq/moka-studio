"""EngineRegistry — single source of truth for both GUI and Agent layers."""
from typing import Dict, List, Optional
from .base import BaseEngine


class EngineRegistry:
    """Singleton registry of all available engines.

    Both the GUI (engine buttons, voice lists) and the Agent (tool generation,
    routing) read from this registry. Adding a new engine is one call:

        EngineRegistry.register(MossEngine())
    """

    _engines: Dict[str, BaseEngine] = {}

    @classmethod
    def register(cls, engine: BaseEngine) -> None:
        if not engine.engine_id:
            raise ValueError(f"Engine {engine} has no engine_id")
        cls._engines[engine.engine_id] = engine

    @classmethod
    def get(cls, engine_id: str) -> BaseEngine:
        if engine_id not in cls._engines:
            raise KeyError(f"Engine '{engine_id}' not registered. Available: {list(cls._engines)}")
        return cls._engines[engine_id]

    @classmethod
    def list_all(cls) -> Dict[str, BaseEngine]:
        return dict(cls._engines)

    @classmethod
    def list_available(cls) -> Dict[str, BaseEngine]:
        return {k: v for k, v in cls._engines.items() if v.check_dependencies()[0]}

    @classmethod
    def list_unavailable(cls) -> Dict[str, BaseEngine]:
        return {k: v for k, v in cls._engines.items() if not v.check_dependencies()[0]}

    @classmethod
    def get_tools_for_agent(cls) -> List:
        tools = []
        for engine in cls._engines.values():
            t = engine.as_langchain_tool()
            if t is not None:
                tools.append(t)
        return tools

    @classmethod
    def clear(cls) -> None:
        """For testing only."""
        cls._engines.clear()
