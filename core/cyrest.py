"""
ASTRA CyREST Simulation Layer

A high-fidelity simulation of the Cytoscape CyREST API for development
and testing without a running Cytoscape instance.

In production: replace CyRESTSimulator with CyRESTClient that calls
  - GET  http://localhost:1234/v1/networks
  - POST http://localhost:1234/v1/commands/network/analyze
  - GET  http://localhost:1234/v1/networks/{suid}/nodes
  etc.

The simulator injects realistic response shapes including GUI artifacts
so the normalization layer has real work to do.
"""

from __future__ import annotations
import random, time, uuid
from typing import Dict, Any, Optional

from networks.registry import NetworkRegistry


class CyRESTError(Exception):
    """Raised when CyREST returns a non-200 response."""
    def __init__(self, status: int, message: str):
        self.status = status
        self.message = message
        super().__init__(f"CyREST {status}: {message}")


class CyRESTSimulator:
    """
    Simulates Cytoscape CyREST API responses.

    Injects realistic GUI artifacts into responses so the normalization
    layer has genuine noise to strip. Supports async timeout simulation
    for testing the recovery engine.
    """

    def __init__(
        self,
        inject_async_delay: bool = False,
        async_delay_ms: int = 800,
        fail_probability: float = 0.0,
    ):
        self._inject_async_delay = inject_async_delay
        self._async_delay_ms = async_delay_ms
        self._fail_probability = fail_probability
        self._registry = NetworkRegistry()
        self._suid_counter = 10000

    def get_network_info(self, network_id: str) -> Dict[str, Any]:
        net = self._registry.get(network_id)
        return {"node_count": net["node_count"], "edge_count": net["edge_count"]}

    def analyze_network(self, network_id: str, timeout_ms: int = 500) -> Dict[str, Any]:
        """
        Simulates POST /v1/commands/network/analyze
        Returns raw CyREST JSON with GUI artifacts embedded.
        """
        if random.random() < self._fail_probability:
            raise CyRESTError(500, "Internal Cytoscape error (simulated)")

        if self._inject_async_delay:
            time.sleep(self._async_delay_ms / 1000)

        self._suid_counter += 1
        net = self._registry.get(network_id)
        nodes_data = self._build_raw_nodes(net)
        edges_data = self._build_raw_edges(net)

        return {
            "network_suid": self._suid_counter,
            "node_count": net["node_count"],
            "edge_count": net["edge_count"],
            # GUI artifacts — these will be stripped by StateNormalizer
            "layout": {
                "x_min": -400, "x_max": 400,
                "y_min": -300, "y_max": 300,
                "zoom_level": round(random.uniform(0.8, 1.5), 2),
            },
            "gui_state": {
                "pan_x": random.randint(-50, 50),
                "pan_y": random.randint(-50, 50),
                "selection_mode": "single",
                "background_color": "#FFFFFF",
            },
            "nodes": nodes_data,
            "edges": edges_data,
        }

    def _build_raw_nodes(self, net: Dict[str, Any]) -> list:
        nodes = []
        for i, gene in enumerate(net["genes"]):
            nodes.append({
                # Stable biological ID (what normalizer should keep)
                "name": gene,
                "shared_name": gene,
                # GUI artifacts (what normalizer should strip)
                "suid": 1000 + i,
                "x": round(random.uniform(-400, 400), 2),
                "y": round(random.uniform(-300, 300), 2),
                "fill_color": "#4A90D9",
                "selected": False,
                "visible": True,
                "opacity": 255,
                "border_color": "#333333",
                "border_width": 2.0,
                "label_color": "#000000",
                "label_font_size": 12,
                "label_position": "C,C,c,0.00,0.00",
                "tooltip": f"Gene: {gene}",
            })
        return nodes

    def _build_raw_edges(self, net: Dict[str, Any]) -> list:
        edges = []
        genes = net["genes"]
        adjacency = net["adjacency"]
        seen = set()
        for src, neighbors in adjacency.items():
            for tgt in neighbors:
                key = tuple(sorted([src, tgt]))
                if key not in seen:
                    seen.add(key)
                    edges.append({
                        "source": {"name": src, "suid": genes.index(src) + 1000 if src in genes else 9999},
                        "target": {"name": tgt, "suid": genes.index(tgt) + 1000 if tgt in genes else 9999},
                        "interaction": "interacts with",
                        "selected": False,
                        "visible": True,
                        "opacity": 180,
                        "line_color": "#888888",
                        "line_width": 1.5,
                    })
        return edges


class CyRESTClient:
    """
    Production CyREST client. Connects to a live Cytoscape instance.
    Usage: replace CyRESTSimulator with this class in ASTRAPipeline.
    Requires: Cytoscape running at localhost:1234 with CyREST app installed.
    """

    def __init__(self, host: str = "localhost", port: int = 1234):
        self.base_url = f"http://{host}:{port}/v1"

    def get_network_info(self, network_suid: int) -> Dict[str, Any]:
        import requests
        r = requests.get(f"{self.base_url}/networks/{network_suid}", timeout=5)
        r.raise_for_status()
        data = r.json()
        return {"node_count": data["numNodes"], "edge_count": data["numEdges"]}

    def analyze_network(self, network_suid: int, timeout_ms: int = 5000) -> Dict[str, Any]:
        import requests
        # Trigger NetworkAnalyzer
        requests.post(
            f"{self.base_url}/commands/analyzer/analyze",
            json={"network": f"SUID:{network_suid}"},
            timeout=timeout_ms / 1000,
        ).raise_for_status()
        # Fetch results
        nodes = requests.get(
            f"{self.base_url}/networks/{network_suid}/nodes?column=Degree",
            timeout=5,
        ).json()
        edges = requests.get(
            f"{self.base_url}/networks/{network_suid}/edges",
            timeout=5,
        ).json()
        return {
            "network_suid": network_suid,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "nodes": nodes,
            "edges": edges,
        }
