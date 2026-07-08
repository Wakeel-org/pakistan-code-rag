from __future__ import annotations

from langgraph.graph import END, StateGraph

from app.agents import nodes
from app.agents.state import AgentState


def build_graph():
    g = StateGraph(AgentState)

    g.add_node("decompose", nodes.decompose)
    g.add_node("retrieve_filtered", nodes.retrieve_filtered)
    g.add_node("graph_expand", nodes.graph_expand)
    g.add_node("rerank", nodes.rerank)
    g.add_node("check_sufficiency", nodes.check_sufficiency)
    g.add_node("refine", nodes.refine_or_answer)
    g.add_node("generate_answer", nodes.generate_answer)

    g.set_entry_point("decompose")
    g.add_edge("decompose", "retrieve_filtered")
    g.add_edge("retrieve_filtered", "graph_expand")
    g.add_edge("graph_expand", "rerank")
    g.add_edge("rerank", "check_sufficiency")
    g.add_edge("check_sufficiency", "refine")
    g.add_conditional_edges(
        "refine",
        nodes.route_after_sufficiency,
        {
            "decompose": "decompose",
            "generate_answer": "generate_answer",
        },
    )
    g.add_edge("generate_answer", END)

    return g.compile()


agent_graph = build_graph()
