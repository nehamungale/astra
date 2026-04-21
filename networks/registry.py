"""
ASTRA Network Registry
Provides pre-built biological network datasets for testing and demonstration.
Networks are stored as adjacency lists with stable gene identifiers.
"""

from __future__ import annotations
import random
from typing import Dict, Any


def _build_adjacency(genes: list, edge_pairs: list) -> Dict[str, list]:
    adj: Dict[str, list] = {g: [] for g in genes}
    for src, tgt in edge_pairs:
        if src in adj and tgt in adj:
            if tgt not in adj[src]:
                adj[src].append(tgt)
            if src not in adj[tgt]:
                adj[tgt].append(src)
    return adj


def _make_scale_free(n: int, m: int = 2, seed: int = 42) -> tuple:
    """Generate a Barabasi-Albert scale-free network."""
    rng = random.Random(seed)
    nodes = [f"GENE{str(i+1).zfill(2)}" for i in range(n)]
    edges = []
    degrees = [0] * n
    # Seed with a small clique
    for i in range(min(m + 1, n)):
        for j in range(i + 1, min(m + 1, n)):
            edges.append((nodes[i], nodes[j]))
            degrees[i] += 1
            degrees[j] += 1
    for i in range(m + 1, n):
        total = sum(degrees[:i]) or 1
        targets = set()
        while len(targets) < min(m, i):
            r = rng.random() * total
            s = 0
            for j in range(i):
                s += degrees[j]
                if s >= r:
                    targets.add(j)
                    break
        for t in targets:
            edges.append((nodes[i], nodes[t]))
            degrees[i] += 1
            degrees[t] += 1
    adj = _build_adjacency(nodes, edges)
    return nodes, edges, adj


# ── Hypoxia response pathway ──────────────────────────────────────────────────
HYPOXIA_GENES = [
    "HIF1A", "VEGFA", "EPO", "LDHA", "PDK1", "EGLN1", "VHL", "ARNT",
    "BNIP3", "SLC2A1", "PFKFB3", "PGK1", "ENO1", "CA9", "NDRG1", "ADM",
    "ANGPT1", "CXCR4", "HMOX1", "TF", "TGFA", "EDN1", "NOS2", "SERPINE1",
    "MMP2", "FN1", "TWIST1", "SNAI1",
]

HYPOXIA_EDGES = [
    ("HIF1A","VEGFA"),("HIF1A","EPO"),("HIF1A","LDHA"),("HIF1A","PDK1"),
    ("HIF1A","BNIP3"),("HIF1A","SLC2A1"),("HIF1A","PFKFB3"),("HIF1A","PGK1"),
    ("HIF1A","ENO1"),("HIF1A","CA9"),("HIF1A","NDRG1"),("HIF1A","ADM"),
    ("HIF1A","ANGPT1"),("HIF1A","CXCR4"),("HIF1A","HMOX1"),("HIF1A","TF"),
    ("HIF1A","TGFA"),("HIF1A","EDN1"),("HIF1A","NOS2"),("HIF1A","SERPINE1"),
    ("HIF1A","MMP2"),("HIF1A","TWIST1"),("HIF1A","SNAI1"),
    ("VHL","HIF1A"),("VHL","EGLN1"),("EGLN1","HIF1A"),("ARNT","HIF1A"),
    ("VEGFA","ANGPT1"),("VEGFA","MMP2"),("VEGFA","FN1"),
    ("PDK1","LDHA"),("SLC2A1","LDHA"),("PFKFB3","PGK1"),
    ("TWIST1","SNAI1"),("SNAI1","MMP2"),("MMP2","FN1"),
    ("CXCR4","VEGFA"),("HMOX1","NOS2"),("CA9","NDRG1"),
    ("SERPINE1","FN1"),("TGFA","EGLN1"),("EPO","ARNT"),
    ("NOS2","SERPINE1"),("ADM","VEGFA"),("ENO1","PGK1"),
    ("EDN1","NOS2"),("BNIP3","LDHA"),("TF","EPO"),
    ("PGK1","LDHA"),("ANGPT1","CXCR4"),("NDRG1","MMP2"),
    ("PDK1","ENO1"),("ARNT","VEGFA"),("SLC2A1","PGK1"),
    ("PFKFB3","LDHA"),("FN1","CXCR4"),("SNAI1","FN1"),
    ("HMOX1","ADM"),("EDN1","VEGFA"),("TWIST1","VEGFA"),
    ("VHL","VEGFA"),("EGLN1","VEGFA"),("TGFA","VEGFA"),
    ("CA9","VEGFA"),("NOS2","VEGFA"),("BNIP3","VEGFA"),
    ("TF","VEGFA"),
]

# ── Meningioma GIN ────────────────────────────────────────────────────────────
MENINGIOMA_GENES = [
    "NF2","TRAF7","AKT1","KLF4","SMO","POLR2A","PIK3CA","PIK3R1",
    "TP53","CDKN2A","CDKN2B","PTEN","MDM2","RB1","EGFR","ERBB2",
    "FGFR1","FGFR3","MET","BRCA1","BRCA2","ATM",
]

MENINGIOMA_EDGES = [
    ("NF2","TRAF7"),("NF2","AKT1"),("NF2","PIK3CA"),("NF2","EGFR"),
    ("AKT1","PIK3CA"),("AKT1","PIK3R1"),("AKT1","PTEN"),("AKT1","MDM2"),
    ("AKT1","TP53"),("PIK3CA","PIK3R1"),("PIK3CA","PTEN"),("PIK3CA","EGFR"),
    ("TP53","MDM2"),("TP53","CDKN2A"),("TP53","CDKN2B"),("TP53","RB1"),
    ("PTEN","PIK3R1"),("MDM2","RB1"),("CDKN2A","RB1"),("CDKN2B","RB1"),
    ("EGFR","ERBB2"),("EGFR","MET"),("FGFR1","FGFR3"),("FGFR1","MET"),
    ("BRCA1","BRCA2"),("BRCA1","ATM"),("BRCA2","ATM"),("ATM","TP53"),
    ("SMO","GLI1") if False else ("SMO","NF2"),
    ("KLF4","TP53"),("POLR2A","TP53"),("ERBB2","PIK3CA"),("MET","AKT1"),
    ("FGFR3","PIK3CA"),("CDKN2A","MDM2"),("EGFR","AKT1"),("NF2","SMO"),
    ("NF2","KLF4"),("BRCA1","TP53"),("ATM","BRCA1"),("MDM2","CDKN2A"),
    ("RB1","CDKN2A"),("PTEN","AKT1"),("ERBB2","AKT1"),("FGFR1","AKT1"),
    ("MET","PIK3CA"),("KLF4","POLR2A"),
]

# ── Yeast PPI (cell cycle subset) ────────────────────────────────────────────
YEAST_GENES = [
    "CDC28","SIC1","CLN2","SWE1","MIH1","CLB5","CDC20","CDH1","MCM1",
    "SBF","MBF","GCN4","PHO4","HAP4","RAD53","CHK1","MEC1","RAD9",
    "TEL1","SML1","RNR1","CDC13","EST1","SEN1","TRF4","RAD27","REV3",
    "POL32","RFC1","RFC2","POL30","MSH2","MSH6","MLH1","PMS1",
]

YEAST_EDGES = [
    ("CDC28","SIC1"),("CDC28","CLN2"),("CDC28","SWE1"),("CDC28","CLB5"),
    ("CDC28","CDC20"),("CDC28","CDH1"),("SIC1","CLB5"),("CLN2","SIC1"),
    ("SWE1","CDC28"),("MIH1","SWE1"),("CLB5","SIC1"),("CDC20","CDH1"),
    ("MCM1","SBF"),("MCM1","MBF"),("SBF","CLN2"),("MBF","CLB5"),
    ("RAD53","SML1"),("RAD53","CHK1"),("RAD53","RNR1"),("MEC1","RAD53"),
    ("MEC1","TEL1"),("RAD9","MEC1"),("TEL1","RAD53"),("SML1","RNR1"),
    ("CDC13","EST1"),("CDC13","SEN1"),("EST1","TRF4"),("RAD27","POL32"),
    ("REV3","POL32"),("RFC1","RFC2"),("RFC1","POL30"),("RFC2","POL30"),
    ("MSH2","MSH6"),("MSH2","MLH1"),("MLH1","PMS1"),("MSH6","MLH1"),
    ("GCN4","MCM1"),("PHO4","GCN4"),("HAP4","GCN4"),
    ("CDC28","MCM1"),("RAD53","CDC28"),("MEC1","CLB5"),
    ("CDC20","CDC28"),("CDH1","SIC1"),("SBF","MBF"),
    ("POL30","MSH2"),("TRF4","CDC13"),("SEN1","EST1"),
]


_SF_NODES, _SF_EDGES, _SF_ADJ = _make_scale_free(30, m=2, seed=7)

_NETWORKS = {
    "hypoxia": {
        "label": "Hypoxia pathway",
        "description": "HIF1A-centred transcriptional response to low oxygen",
        "genes": HYPOXIA_GENES,
        "node_count": len(HYPOXIA_GENES),
        "edge_count": len(HYPOXIA_EDGES),
        "adjacency": _build_adjacency(HYPOXIA_GENES, HYPOXIA_EDGES),
    },
    "meningioma": {
        "label": "Meningioma GIN",
        "description": "Gene interaction network for meningioma driver genes",
        "genes": MENINGIOMA_GENES,
        "node_count": len(MENINGIOMA_GENES),
        "edge_count": len(MENINGIOMA_EDGES),
        "adjacency": _build_adjacency(MENINGIOMA_GENES, MENINGIOMA_EDGES),
    },
    "yeast": {
        "label": "Yeast cell cycle PPI",
        "description": "S. cerevisiae cell cycle protein-protein interactions",
        "genes": YEAST_GENES,
        "node_count": len(YEAST_GENES),
        "edge_count": len(YEAST_EDGES),
        "adjacency": _build_adjacency(YEAST_GENES, YEAST_EDGES),
    },
    "random": {
        "label": "Scale-free network (BA model)",
        "description": "Synthetic Barabasi-Albert scale-free network, m=2",
        "genes": _SF_NODES,
        "node_count": len(_SF_NODES),
        "edge_count": len(_SF_EDGES),
        "adjacency": _SF_ADJ,
    },
}


class NetworkRegistry:
    def get(self, network_id: str) -> Dict[str, Any]:
        if network_id not in _NETWORKS:
            raise KeyError(f"Unknown network: '{network_id}'. Available: {list(_NETWORKS)}")
        return _NETWORKS[network_id]

    def list_networks(self) -> list:
        return [{"id": k, "label": v["label"], "nodes": v["node_count"], "edges": v["edge_count"]}
                for k, v in _NETWORKS.items()]
