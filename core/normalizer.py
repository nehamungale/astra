"""
ASTRA Precondition Checker & State Normalization Layer
"""

from __future__ import annotations
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass
import time as _time

from .models import GraphState, Node, Edge, TypedAction


MAX_NODES = 10_000
MAX_EDGES = 100_000


@dataclass
class PreconditionResult:
    passed: bool
    violations: List[str]
    warnings: List[str]


class PreconditionChecker:
    """Validates execution feasibility before CyREST dispatch."""

    def check(
        self,
        action: TypedAction,
        raw_network_info: Dict[str, Any],
        available_plugins: Optional[List[str]] = None,
    ) -> PreconditionResult:
        violations, warnings = [], []
        node_count = raw_network_info.get("node_count", 0)
        edge_count = raw_network_info.get("edge_count", 0)

        if node_count == 0:
            violations.append("network is empty (0 nodes)")
        if node_count > MAX_NODES:
            violations.append(f"node_count={node_count} exceeds limit of {MAX_NODES}")
        if edge_count > MAX_EDGES:
            violations.append(f"edge_count={edge_count} exceeds limit of {MAX_EDGES}")

        top_k = action.params.get("top_k", 5)
        if top_k >= node_count > 0:
            warnings.append(f"top_k={top_k} >= node_count={node_count}; will return all nodes")

        valid_actions = {
            "compute_degree_centrality", "compute_betweenness_centrality",
            "highlight_hub_nodes", "export_graph_state", "filter_by_degree",
        }
        if action.action not in valid_actions:
            violations.append(f"unknown action: {action.action}")

        if available_plugins is not None:
            missing = {"NetworkAnalyzer"} - set(available_plugins)
            if missing:
                violations.append(f"missing plugins: {missing}")

        return PreconditionResult(passed=len(violations) == 0,
                                  violations=violations, warnings=warnings)


GUI_FIELDS = frozenset({
    "x", "y", "x_location", "y_location", "fill_color", "node_fill_color",
    "border_color", "label_color", "label_font_face", "label_font_size",
    "selected", "visible", "opacity", "border_width", "label_position",
    "tooltip", "suid", "zoom", "zoom_level", "pan_x", "pan_y",
    "background_color", "layout", "gui_state", "selection_mode",
    "network_background_paint",
})


class StateNormalizer:
    """
    Converts raw CyREST JSON into canonical GraphState.
    Strips GUI artifacts, maps IDs, sorts for determinism, validates with Pydantic.
    """

    def normalize(self, raw: Dict[str, Any], network_id: str) -> Tuple[GraphState, Dict[str, Any]]:
        stripped: set = set()
        nodes, edges = [], []

        for raw_node in raw.get("nodes", []):
            nodes.append(Node(id=self._resolve_id(raw_node)))
            stripped |= {k for k in raw_node if k in GUI_FIELDS}

        for raw_edge in raw.get("edges", []):
            src = self._resolve_id(raw_edge.get("source_node", raw_edge.get("source", {})))
            tgt = self._resolve_id(raw_edge.get("target_node", raw_edge.get("target", {})))
            if src and tgt and src != tgt:
                edges.append(Edge(source=src, target=tgt))
                stripped |= {k for k in raw_edge if k in GUI_FIELDS}

        state = GraphState(nodes=nodes, edges=edges, network_id=network_id, timestamp=_time.time())
        return state, {
            "node_count": len(nodes), "edge_count": len(edges),
            "stripped_fields": sorted(stripped), "fingerprint": state.fingerprint(),
        }

    def _resolve_id(self, data: Any) -> str:
        if isinstance(data, str):
            return data.strip().upper()
        if isinstance(data, dict):
            for f in ("shared_name", "name", "gene_name", "ensembl_id", "hgnc_symbol", "symbol", "label"):
                if data.get(f):
                    return str(data[f]).strip().upper()
            if "suid" in data:
                return f"NODE_{data['suid']}"
        return "UNKNOWN"
