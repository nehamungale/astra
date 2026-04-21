# ASTRA — Agent-Software Translation & Reasoning Architecture

Verifiable agentic tool-use for biological network analysis with Cytoscape.

## Architecture

```
Natural Language Task
        │
        ▼
 ┌─────────────────┐
 │ Action Compiler │  NL → TypedAction (action, params, agent_id)
 └────────┬────────┘
          │
          ▼
 ┌─────────────────────┐
 │ Precondition Checker│  graph size, plugin availability, action legality
 └────────┬────────────┘
          │
          ▼
 ┌──────────────────┐
 │ CyREST Execution │  POST /v1/commands/network/analyze
 └────────┬─────────┘
          │  raw JSON with GUI artifacts
          ▼
 ┌───────────────────────┐
 │ State Normalization   │  ← CORE CONTRIBUTION
 │                       │  strip: x, y, fill_color, suid, zoom, pan…
 │  raw → GraphState     │  map: Cytoscape IDs → stable Ensembl/HGNC
 └────────┬──────────────┘
          │  canonical GraphState
          ▼
 ┌──────────────────────┐
 │ Post-hoc Verifier    │  independent degree recomputation
 │                      │  hub set equality · ranking · schema
 └────────┬─────────────┘
          │  [FAIL] ──────────────────────────────┐
          │  [PASS]                                │
          ▼                                        ▼
   PipelineResult                        Recovery Engine
   overall_passed=True                  classify → retry/rollback
```

## Canonical State Schema

```python
class Node:
    id: str          # Stable gene ID (Ensembl / HGNC symbol), uppercased
    degree: int      # Computed post-normalization
    is_hub: bool     # Flagged by verifier

    # EXCLUDED (GUI artifacts):
    # x, y, fill_color, border_color, selected, visible,
    # opacity, label_font_*, tooltip, suid

class Edge:
    source: str      # Canonical undirected: source <= target (sorted)
    target: str

class GraphState:
    nodes: List[Node]    # Sorted by id (deterministic comparison)
    edges: List[Edge]    # Sorted by (source, target)
    network_id: str
    timestamp: float
    # fingerprint() → SHA-256[:16] of topology only
```

## Failure Taxonomy

| Mode | Trigger | Recovery |
|------|---------|----------|
| `state_drift` | Intended ≠ actual hub set | Rollback to previous snapshot |
| `instruction_hallucination` | Unknown action / invalid plugin | Abort with explanation |
| `constraint_violation` | Empty graph, node_count > 10K | Pre-execution rejection |
| `async_race_condition` | CyREST 200 OK but state stale | Retry with exponential backoff |

## Quick Start

```bash
pip install pydantic streamlit pandas

# Run the full test suite
python astra/test_astra.py

# Launch the Streamlit UI
streamlit run astra/ui/app.py

# Use the pipeline directly
from astra.core.pipeline import ASTRAPipeline

pipeline = ASTRAPipeline()
result = pipeline.run(
    "Find the top hub genes using degree centrality and verify correctness.",
    network_id="hypoxia",
    top_k=5,
)
print(result.hub_nodes)         # ['HIF1A', 'VEGFA', 'LDHA', ...]
print(result.overall_passed)    # True
print(result.graph_state.fingerprint())
```

## Connecting to a Live Cytoscape Instance

```python
# Replace simulator with production client
from astra.core.cyrest import CyRESTClient
from astra.core.pipeline import ASTRAPipeline

# requires Cytoscape running at localhost:1234
pipeline = ASTRAPipeline()
pipeline._cyrest = CyRESTClient(host="localhost", port=1234)
```

## Networks Included

| ID | Label | Nodes | Edges |
|----|-------|-------|-------|
| `hypoxia` | Hypoxia pathway | 28 | 67 |
| `meningioma` | Meningioma GIN | 22 | 47 |
| `yeast` | Yeast cell cycle PPI | 35 | 48 |
| `random` | Scale-free (BA, m=2) | 30 | 57 |

## File Structure

```
astra/
├── core/
│   ├── models.py       Canonical state schema (Node, Edge, GraphState)
│   ├── compiler.py     NL → TypedAction
│   ├── normalizer.py   PreconditionChecker + StateNormalizer
│   ├── verifier.py     PostHocVerifier + RecoveryEngine
│   ├── cyrest.py       CyRESTSimulator (dev) + CyRESTClient (production)
│   └── pipeline.py     ASTRAPipeline orchestrator
├── networks/
│   └── registry.py     Biological network datasets
├── ui/
│   └── app.py          Streamlit interface
├── test_astra.py        56-test suite
└── requirements.txt
```
