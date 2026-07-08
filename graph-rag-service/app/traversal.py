from __future__ import annotations

from collections import deque
from typing import Any

from qdrant_client import QdrantClient

from app.qdrant_store import EDGE_FIELDS, expand_outgoing, get_entity_summary, scroll_neighbors_via_edge

# Outgoing traversal: entity --edge--> neighbor
OUTGOING = {"cites", "amends"}
# Incoming traversal: neighbor --edge--> entity (find docs whose edge lists entity_id)
INCOMING = {"cited_by", "amended_by"}


def bfs_traverse(
    client: QdrantClient,
    seed_entity_ids: list[str],
    edges: list[str] | None = None,
    max_depth: int = 2,
    max_nodes: int = 50,
) -> dict[str, Any]:
    edges = edges or list(EDGE_FIELDS)
    visited: set[str] = set()
    frontier: deque[tuple[str, int]] = deque()
    nodes: list[dict[str, Any]] = []
    edge_records: list[dict[str, str]] = []

    for eid in seed_entity_ids:
        if eid not in visited:
            frontier.append((eid, 0))
            visited.add(eid)

    while frontier and len(nodes) < max_nodes:
        entity_id, depth = frontier.popleft()
        summary = get_entity_summary(client, entity_id)
        if summary:
            nodes.append(summary)

        if depth >= max_depth:
            continue

        for edge in edges:
            if edge not in EDGE_FIELDS:
                continue
            neighbors: list[str] = []
            if edge in OUTGOING:
                neighbors = expand_outgoing(client, entity_id, edge)
            elif edge in INCOMING:
                neighbors = scroll_neighbors_via_edge(client, entity_id, edge)
            else:
                neighbors = expand_outgoing(client, entity_id, edge)
                neighbors.extend(scroll_neighbors_via_edge(client, entity_id, edge))

            for nid in neighbors:
                if nid not in visited and len(visited) < max_nodes:
                    visited.add(nid)
                    frontier.append((nid, depth + 1))
                    edge_records.append(
                        {"from": entity_id, "to": nid, "edge": edge, "depth": depth + 1}
                    )

    return {
        "seed_entity_ids": seed_entity_ids,
        "nodes": nodes,
        "edges": edge_records,
        "node_count": len(nodes),
    }
