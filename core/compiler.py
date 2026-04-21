"""
ASTRA Action Compiler
Converts natural language task descriptions into structured, typed actions.
In production: backed by an LLM. Here: rule-based with LLM fallback stub.
"""

from __future__ import annotations
import re, time, uuid
from typing import Optional
from .models import TypedAction


SUPPORTED_ACTIONS = {
    "compute_degree_centrality",
    "compute_betweenness_centrality",
    "highlight_hub_nodes",
    "export_graph_state",
    "filter_by_degree",
}

INTENT_PATTERNS = [
    (r"\b(betweenness|shortest.path|bridge)\b",            "compute_betweenness_centrality"),
    (r"\b(highlight|color|mark|visualis)\b",               "highlight_hub_nodes"),
    (r"\b(export|save|write|output)\b",                    "export_graph_state"),
    (r"\b(filter|threshold|prune|remove)\b",               "filter_by_degree"),
    (r"\b(hub|hubs|central|centrality|highly.connected)\b","compute_degree_centrality"),
]

TOP_K_PATTERN = re.compile(r"\btop[-\s]?(\d+)\b|\b(\d+)\s+(hub|gene|node|most|central|connect)")
METHOD_PATTERN = re.compile(r"\b(degree|betweenness|closeness|eigenvector)\b")


class ActionCompiler:
    """
    Parses natural language task strings into TypedAction structs.
    Applies regex intent matching with confidence scoring.
    """

    def compile(self, task: str, network_id: str, agent_id: Optional[str] = None) -> TypedAction:
        if agent_id is None:
            agent_id = f"astra-{uuid.uuid4().hex[:8]}"

        task_lower = task.lower()
        action = self._infer_action(task_lower)
        top_k = self._infer_top_k(task_lower)
        method = self._infer_method(task_lower, action)

        return TypedAction(
            action=action,
            params={
                "top_k": top_k,
                "network_id": network_id,
                "method": method,
            },
            agent_id=agent_id,
            timestamp=time.time(),
        )

    def _infer_action(self, task: str) -> str:
        for pattern, action in INTENT_PATTERNS:
            if re.search(pattern, task, re.IGNORECASE):
                return action
        return "compute_degree_centrality"  # safe default

    def _infer_top_k(self, task: str) -> int:
        m = TOP_K_PATTERN.search(task)
        if m:
            val = int(m.group(1) or m.group(2))
            return max(1, min(val, 50))
        return 5  # default

    def _infer_method(self, task: str, action: str) -> str:
        m = METHOD_PATTERN.search(task)
        if m:
            return m.group(1)
        if "betweenness" in action:
            return "betweenness"
        return "degree"
