from __future__ import annotations

from langgraph.graph import END, StateGraph

from app.agents import nodes
from app.agents.state import AgentState


def build_search_graph():
    g = StateGraph(AgentState)
    g.add_node("decompose", nodes.decompose)
    g.add_node("retrieve_filtered", nodes.retrieve_filtered)
    g.add_node("graph_expand", nodes.graph_expand)
    g.add_node("rerank", nodes.rerank)
    g.add_node("search_only", nodes.search_only)
    g.set_entry_point("decompose")
    g.add_edge("decompose", "retrieve_filtered")
    g.add_edge("retrieve_filtered", "graph_expand")
    g.add_edge("graph_expand", "rerank")
    g.add_edge("rerank", "search_only")
    g.add_edge("search_only", END)
    return g.compile()


search_graph = build_search_graph()
