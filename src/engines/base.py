"""BaseEngine — abstract interface for all TTS/voice engines."""
from abc import ABC, abstractmethod
from typing import Dict, Optional, List, Tuple


class BaseEngine(ABC):
    """Every engine (RVC, TTS, GSV, MOSS, VoxCPM) implements this interface.

    Both the GUI layer and the Agent layer consume engines through this
    abstract class — never through engine-specific imports.
    """

    engine_id: str = ""
    display_name: str = ""
    description: str = ""
    needs_reference: bool = False
    produces_model: bool = False

    def check_dependencies(self) -> Tuple[bool, List[str], List[str]]:
        """Return (available, missing_items, install_hints).

        Default: optimistic (assumes pure-Python deps are installed).
        Engines with external runtime directories override this.
        """
        return True, [], []

    @abstractmethod
    def get_voices(self) -> Dict[str, dict]:
        """Return {voice_name: {engine, type, tags, ...}} for this engine."""
        ...

    @abstractmethod
    def synthesize(self, text: str, voice: str, **params) -> str:
        """Run synthesis and return the output wav path."""
        ...

    def as_langchain_tool(self):
        """Generate a LangChain Tool from this engine. Phase 3 will use this.

        Each engine exposes its synthesize() as a Tool that the Agent can call.
        The tool description is auto-generated from engine metadata so the LLM
        knows when to use it.
        """
        try:
            from langchain_core.tools import tool
        except ImportError:
            return None

        engine = self
        description = (
            f"{engine.description}\n\n"
            f"Available voices: {', '.join(engine.get_voices().keys())}\n"
            f"Requires reference audio: {engine.needs_reference}"
        )

        @tool(description=description)
        def synthesize_tool(
            text: str,
            voice: str,
            **params: dict,
        ) -> str:
            """Run synthesis with the given text and voice."""
            return engine.synthesize(text, voice, **params)

        synthesize_tool.name = f"{self.engine_id}_synthesize"
        return synthesize_tool
