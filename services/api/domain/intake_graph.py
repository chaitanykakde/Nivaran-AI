"""Bounded LangGraph orchestration for one citizen intake turn."""

from typing import Callable, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from domain.goal_llm import AgentLLMError
from domain.intake_tools import IntakeToolbox
from domain.records import DraftRecord

MAX_TOOL_STEPS = 8


class ToolCall(TypedDict):
    name: str
    arguments: dict


class IntakeTurnState(TypedDict, total=False):
    draft: DraftRecord
    text: str
    toolbox: IntakeToolbox
    intent: str
    attempts: int
    invalid: int
    calls: list[ToolCall]
    message: str | None
    side_answer: str
    asked_slot: str | None
    action_ready: bool
    result: object
    deadline: float


IntakeNode = Callable[[IntakeTurnState], dict]


def build_intake_graph(model: IntakeNode, tools: IntakeNode, finalize: IntakeNode):
    def after_model(state: IntakeTurnState) -> Literal["model", "tools", "finalize"]:
        if state["calls"]:
            return "tools"
        return "finalize" if state["message"] is not None else "model"

    def after_tools(state: IntakeTurnState) -> Literal["model", "finalize"]:
        return "finalize" if state["action_ready"] else "model"

    def bounded_model(state: IntakeTurnState) -> dict:
        attempts = state.get("attempts", 0)
        if attempts >= MAX_TOOL_STEPS:
            raise AgentLLMError("intake tool loop exhausted")
        return {**model(state), "attempts": attempts + 1}

    return (
        StateGraph(IntakeTurnState)
        .add_node("model", bounded_model)
        .add_node("tools", tools)
        .add_node("finalize", finalize)
        .add_edge(START, "model")
        .add_conditional_edges("model", after_model)
        .add_conditional_edges("tools", after_tools)
        .add_edge("finalize", END)
        .compile()
    )
