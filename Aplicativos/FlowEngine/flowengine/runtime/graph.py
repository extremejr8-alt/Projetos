from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from flowengine.workflow.exceptions import WorkflowConnectionError, WorkflowCycleError
from flowengine.workflow.models import WorkflowConnection, WorkflowDefinition, WorkflowNode


@dataclass(frozen=True, slots=True)
class GraphEdge:
    """Directed edge in a workflow execution graph."""

    from_node: str
    to_node: str
    condition: str | None = None


class WorkflowGraph:
    """
    Directed acyclic graph (DAG) representation of a WorkflowDefinition.

    Provides topological ordering (Kahn's algorithm) and adjacency queries
    without depending on FastAPI or persistence layers.
    """

    def __init__(self, workflow: WorkflowDefinition) -> None:
        self.workflow = workflow
        self._nodes: dict[str, WorkflowNode] = {node.id: node for node in workflow.nodes}
        self._node_order: list[str] = [node.id for node in workflow.nodes]
        self._incoming: dict[str, list[GraphEdge]] = {nid: [] for nid in self._nodes}
        self._outgoing: dict[str, list[GraphEdge]] = {nid: [] for nid in self._nodes}

        for conn in workflow.connections:
            if conn.from_node not in self._nodes:
                raise WorkflowConnectionError(
                    f"Connection references unknown source node '{conn.from_node}'"
                )
            if conn.to_node not in self._nodes:
                raise WorkflowConnectionError(
                    f"Connection references unknown target node '{conn.to_node}'"
                )
            edge = GraphEdge(
                from_node=conn.from_node,
                to_node=conn.to_node,
                condition=conn.condition,
            )
            self._outgoing[conn.from_node].append(edge)
            self._incoming[conn.to_node].append(edge)

        self._topo_order = self._compute_topological_order()

    def _compute_topological_order(self) -> list[str]:
        """Compute deterministic topological order using Kahn's algorithm."""
        in_degree: dict[str, int] = {
            nid: len(self._incoming[nid]) for nid in self._node_order
        }
        queue: deque[str] = deque(
            nid for nid in self._node_order if in_degree[nid] == 0
        )
        order: list[str] = []

        while queue:
            current = queue.popleft()
            order.append(current)
            for edge in self._outgoing[current]:
                in_degree[edge.to_node] -= 1
                if in_degree[edge.to_node] == 0:
                    queue.append(edge.to_node)

        if len(order) != len(self._nodes):
            remaining = [nid for nid in self._node_order if nid not in set(order)]
            raise WorkflowCycleError(
                f"Circular dependency detected involving nodes: {', '.join(remaining)}"
            )

        return order

    def topological_order(self) -> list[str]:
        """Return node IDs in topological execution order."""
        return list(self._topo_order)

    def get_node(self, node_id: str) -> WorkflowNode:
        """Return WorkflowNode by ID."""
        if node_id not in self._nodes:
            raise KeyError(f"Unknown node '{node_id}'")
        return self._nodes[node_id]

    def incoming_edges(self, node_id: str) -> list[GraphEdge]:
        """Return incoming edges for a node."""
        return list(self._incoming.get(node_id, []))

    def outgoing_edges(self, node_id: str) -> list[GraphEdge]:
        """Return outgoing edges for a node."""
        return list(self._outgoing.get(node_id, []))

    def predecessors(self, node_id: str) -> list[str]:
        """Return predecessor node IDs."""
        return [edge.from_node for edge in self._incoming.get(node_id, [])]

    def successors(self, node_id: str) -> list[str]:
        """Return successor node IDs."""
        return [edge.to_node for edge in self._outgoing.get(node_id, [])]

    def start_nodes(self) -> list[str]:
        """Return node IDs with no incoming connections."""
        return [nid for nid in self._node_order if not self._incoming[nid]]

    def end_nodes(self) -> list[str]:
        """Return node IDs with no outgoing connections."""
        return [nid for nid in self._node_order if not self._outgoing[nid]]
