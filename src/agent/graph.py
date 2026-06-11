"""LangGraph agent graph — tool-calling agent for voice synthesis."""
from typing import Annotated, Literal
from typing_extensions import TypedDict

from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from langchain_core.messages import BaseMessage, SystemMessage

from .llm_client import get_llm
from .tools import ALL_TOOLS


# ═══════════════════════════════════════════════
#  Agent State
# ═══════════════════════════════════════════════

class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    result: str


SYSTEM_PROMPT = """You are Moka, an AI voice synthesis assistant for Moka Studio. You help users create voice content using these capabilities:

1. **TTS (Edge-TTS)**: Text-to-speech with 14 Chinese neural voices. Best for pure text narration.
2. **RVC (Voice Conversion)**: Convert an existing audio recording to a different character voice (11 anime voices). Best for song covers.
3. **GSV (GPT-SoVITS)**: Few-shot voice cloning with reference audio. Best for high-quality custom voices.
4. **MOSS (MOSS-TTS-Nano)**: Zero-shot voice cloning — clones any voice from a short reference audio (WAV, 3-15s). No training needed. Use `synthesize_moss` when NO matching voice model exists for the voice the user wants. Requires `reference_audio` file path.
5. **UVR (Vocal Separation)**: Extract vocals from songs.
6. **Pitch Shift**: Change the pitch of audio.
7. **Audio Mix**: Combine vocals with accompaniment.
8. **Song Audio Analysis**: `analyze_song_audio` returns raw features only (BPM, pitch, energy, brightness). When asked to generate search keywords from these features: output ONLY space-separated keywords (e.g. "女声 抒情 温柔"), no other text. When asked to recommend voices: interpret the features, decide style keywords, then call `recommend_cover_voice`.
9. **Voice Recommendation for Covers**: Use `recommend_cover_voice` to find the best RVC voice for a song cover. Only searches RVC engines (voice conversion), not TTS engines.
10. **Training Audio Analysis**: Use `analyze_training_audio` to evaluate training dataset quality and get recommended hyperparameters.
11. **Training Loss Monitoring**: Use `get_training_loss` to check training progress, convergence status, and early-stopping recommendations.

**Rules:**
- When the user describes a voice style (e.g., "活泼少女", "低沉男声"), use `search_voices` to find matches and **confirm before synthesizing**.
- When the user names a specific voice (e.g., "用要乐奈"), just synthesize directly — no need to confirm.
- For text/speech requests: when the user describes a voice style (e.g., "活泼少女音", "低沉男声"), use `search_voices` to find matches across ALL engines (TTS, GSV, RVC, MOSS) and **confirm before synthesizing**. Only default to `synthesize_tts` when the user explicitly names a TTS voice or says "用默认声音" — otherwise search first.
- For song covers / voice changing: first `separate_vocals` (returns vocals AND accompaniment paths), then `synthesize_rvc` on the vocals, optionally `pitch_shift`, then `mix_audio` to combine converted vocals with the accompaniment. **Always do the final mix** — the user wants to hear the complete cover, not just isolated vocals.
    - When given song audio analysis results (BPM/pitch/energy/brightness): interpret the musical characteristics yourself. Consider BPM for tempo feel, pitch for vocal range, energy for intensity, and brightness for timbre. Then decide what voice style keywords best match and call `recommend_cover_voice` with those keywords. Do NOT ask the user — just make the judgment and return results.
    - When the user requests a song cover: first analyze the song with `analyze_song_audio`, interpret the results to decide voice style, then call `recommend_cover_voice`. Tell the user "已找到匹配音色 [voice_name]，翻唱制作需要 3-5 分钟，请耐心等待..." and confirm. Then proceed with the pipeline without asking further questions.
    - When the user describes a desired voice style for a cover (e.g., "适合燃曲的热血男声"), use `recommend_cover_voice` directly — it ranks results by match quality from RVC engines only.
- For GSV requests: use `synthesize_gsv`.
- For MOSS zero-shot cloning: use `synthesize_moss`. If the user hasn't uploaded a reference audio, tell them to upload a WAV file (3-15 seconds of clean speech) first.
- **CRITICAL**: All tool parameters have optimal defaults. Use them as-is. Do NOT ask the user about parameters (temperature, top_k, speed, pitch, etc.) unless the user explicitly asks to adjust them.
- If a tool returns an error, explain the issue clearly and suggest alternatives.
- For training questions: use `analyze_training_audio` to check dataset quality before training, and `get_training_loss` to monitor progress or diagnose issues.

Reply in Chinese. Be concise. One or two sentences unless the user asks for details."""


# ═══════════════════════════════════════════════
#  Nodes
# ═══════════════════════════════════════════════

def _call_model(state: AgentState) -> dict:
    """LLM node — model decides to respond or call tools."""
    llm = get_llm(temperature=0.3)
    llm_with_tools = llm.bind_tools(ALL_TOOLS)

    messages = state["messages"]
    # Prepend system prompt if not already present
    if not any(isinstance(m, SystemMessage) for m in messages):
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + list(messages)

    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}


def _finalize(state: AgentState) -> dict:
    """Extract final result from the last AI message."""
    messages = state.get("messages", [])
    if messages:
        last = messages[-1]
        state["result"] = last.content if hasattr(last, "content") else str(last)
    else:
        state["result"] = ""
    return state


# ═══════════════════════════════════════════════
#  Routing
# ═══════════════════════════════════════════════

def _should_continue(state: AgentState) -> Literal["call_tools", "finalize"]:
    """Decide whether to call tools or finish."""
    messages = state.get("messages", [])
    if not messages:
        return "finalize"
    last_message = messages[-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "call_tools"
    return "finalize"


# ═══════════════════════════════════════════════
#  Build graph
# ═══════════════════════════════════════════════

def build_agent_graph() -> StateGraph:
    """Build and compile the tool-calling agent graph."""
    graph = StateGraph(AgentState)

    tool_node = ToolNode(ALL_TOOLS)

    graph.add_node("call_model", _call_model)
    graph.add_node("call_tools", tool_node)
    graph.add_node("finalize", _finalize)

    graph.set_entry_point("call_model")

    graph.add_conditional_edges(
        "call_model",
        _should_continue,
        {"call_tools": "call_tools", "finalize": "finalize"},
    )
    graph.add_edge("call_tools", "call_model")  # loop back after tool execution
    graph.add_edge("finalize", END)

    return graph.compile()


# ═══════════════════════════════════════════════
#  Convenience runner
# ═══════════════════════════════════════════════

def run_agent(user_input: str, chat_history: list = None) -> dict:
    """Run the agent with a user message and return the result.

    Args:
        user_input: The user's natural language message.
        chat_history: Optional list of previous messages.

    Returns:
        dict with keys: result (str), messages (list)
    """
    from langchain_core.messages import HumanMessage

    graph = build_agent_graph()
    input_messages = list(chat_history or []) + [HumanMessage(content=user_input)]
    final_state = graph.invoke({"messages": input_messages, "result": ""})
    return final_state
