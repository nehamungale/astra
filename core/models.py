"""
ASTRA Core State Models
Canonical, GUI-agnostic biological network state.
Uses dataclasses + manual validation (no external deps).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
import hashlib, json, time


@dataclass
class Node:
    id: str
    degree: Optional[int] = None
    is_hub: bool = False

    def __post_init__(self):
        if not self.id or not self.id.strip():
            raise ValueError("Node id must be non-empty")
        self.id = self.id.strip().upper()

    def __hash__(self):  return hash(self.id)
    def __eq__(self, o): return isinstance(o, Node) and self.id == o.id


@dataclass
class Edge:
    source: str
    target: str

    def __post_init__(self):
        self.source = self.source.strip().upper()
        self.target = self.target.strip().upper()
        if self.source > self.target:           # canonical undirected
            self.source, self.target = self.target, self.source

    def __hash__(self):  return hash((self.source, self.target))
    def __eq__(self, o): return isinstance(o, Edge) and self.source == o.source and self.target == o.target


@dataclass
class GraphState:
    nodes: List[Node]
    edges: List[Edge]
    network_id: str
    timestamp: float

    def __post_init__(self):
        self.nodes = sorted(self.nodes, key=lambda n: n.id)
        self.edges = sorted(self.edges, key=lambda e: (e.source, e.target))

    def fingerprint(self) -> str:
        data = {"nodes": [n.id for n in self.nodes],
                "edges": [(e.source, e.target) for e in self.edges]}
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()[:16]

    def adjacency(self) -> Dict[str, List[str]]:
        adj: Dict[str, List[str]] = {n.id: [] for n in self.nodes}
        for e in self.edges:
            adj[e.source].append(e.target)
            adj[e.target].append(e.source)
        return adj

    def compute_degrees(self) -> Dict[str, int]:
        adj = self.adjacency()
        return {nid: len(neighbors) for nid, neighbors in adj.items()}


@dataclass
class TypedAction:
    action: str
    params: Dict[str, Any]
    agent_id: str
    timestamp: float = 0.0

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = time.time()


@dataclass
class VerificationResult:
    check_name: str
    passed: bool
    intended: Any
    actual: Any
    message: str
    latency_ms: float = 0.0


@dataclass
class PipelineResult:
    run_id: str
    network_id: str
    action: TypedAction
    graph_state: GraphState
    hub_nodes: List[str]
    verification_results: List[VerificationResult]
    overall_passed: bool
    failure_mode: Optional[str] = None
    recovery_applied: bool = False
    recovery_strategy: Optional[str] = None
    total_latency_ms: float = 0.0
    log: List[str] = field(default_factory=list)
