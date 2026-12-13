"""
ASTRA Streamlit UI
Run: streamlit run app.py
"""

import streamlit as st
import pandas as pd
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.pipeline import ASTRAPipeline
from networks.registry import NetworkRegistry

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="ASTRA · Verifiable Agentic Tool-Use",
    page_icon="🧬",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
.astra-title { font-size: 2rem; font-weight: 600; letter-spacing: -1px; }
.astra-sub   { color: #888; font-size: 0.9rem; margin-top: -0.5rem; }
.step-ok     { background: #EAF3DE; border-left: 3px solid #3B6D11; padding: 0.5rem 0.8rem;
               border-radius: 4px; color: #27500A; font-size: 0.82rem; margin: 3px 0; }
.step-fail   { background: #FCEBEB; border-left: 3px solid #A32D2D; padding: 0.5rem 0.8rem;
               border-radius: 4px; color: #791F1F; font-size: 0.82rem; margin: 3px 0; }
.step-warn   { background: #FAEEDA; border-left: 3px solid #854F0B; padding: 0.5rem 0.8rem;
               border-radius: 4px; color: #633806; font-size: 0.82rem; margin: 3px 0; }
.step-info   { background: #E6F1FB; border-left: 3px solid #185FA5; padding: 0.5rem 0.8rem;
               border-radius: 4px; color: #0C447C; font-size: 0.82rem; margin: 3px 0; }
.hub-badge   { background: #E6F1FB; color: #185FA5; padding: 2px 8px; border-radius: 3px;
               font-size: 0.75rem; font-weight: 600; }
.fail-badge  { background: #FCEBEB; color: #A32D2D; padding: 2px 8px; border-radius: 3px;
               font-size: 0.75rem; }
code         { background: #F1EFE8; padding: 1px 5px; border-radius: 3px; font-size: 0.8rem; }
</style>
""", unsafe_allow_html=True)

# ── Registry ───────────────────────────────────────────────────────────────────
registry = NetworkRegistry()

# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🔬 ASTRA Configuration")

    task = st.text_area(
        "Task (natural language)",
        value="Find the top hub genes using degree centrality and verify correctness.",
        height=100,
    )

    networks = registry.list_networks()
    net_labels = {n["id"]: f"{n['label']} ({n['nodes']}N · {n['edges']}E)" for n in networks}
    network_id = st.selectbox("Network", options=list(net_labels), format_func=lambda x: net_labels[x])

    top_k = st.slider("Top-K hubs", min_value=1, max_value=15, value=5)

    st.markdown("---")
    st.markdown("**Fault injection**")
    inject_failure = st.toggle("Simulate async timeout", value=False)
    if inject_failure:
        st.caption("⚠️ CyREST will return a delayed response to test the recovery engine.")

    st.markdown("---")
    run_btn = st.button("▶ Run ASTRA Pipeline", type="primary", use_container_width=True)

# ── Main panel ─────────────────────────────────────────────────────────────────
st.markdown('<div class="astra-title">ASTRA</div>', unsafe_allow_html=True)
st.markdown('<div class="astra-sub">Agent-Software Translation & Reasoning Architecture · Biological Network Analysis</div>', unsafe_allow_html=True)
st.markdown("")

if not run_btn:
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Networks available", len(networks))
    with col2:
        sel = next(n for n in networks if n["id"] == network_id)
        st.metric("Selected: nodes", sel["nodes"])
    with col3:
        st.metric("Selected: edges", sel["edges"])
    with col4:
        st.metric("Top-K", top_k)

    st.markdown("---")
    st.markdown("### Pipeline architecture")
    cols = st.columns(5)
    steps = [
        ("1", "Action Compiler", "NL → typed action"),
        ("2", "Precondition Checker", "Validate feasibility"),
        ("3", "CyREST Execution", "Dispatch to Cytoscape"),
        ("4", "State Normalization", "Strip GUI artifacts"),
        ("5", "Post-hoc Verifier", "Verify correctness"),
    ]
    for col, (num, title, desc) in zip(cols, steps):
        with col:
            st.markdown(f"**{num}. {title}**")
            st.caption(desc)

    with st.expander("Canonical state schema (GraphState)"):
        st.code("""
class Node(BaseModel):
    id: str          # Stable gene ID (Ensembl/HGNC)
    degree: int | None
    is_hub: bool = False
    # EXCLUDED: x, y, fill_color, selected, visible, opacity

class Edge(BaseModel):
    source: str
    target: str      # Canonical undirected (sorted)

class GraphState(BaseModel):
    nodes: List[Node]
    edges: List[Edge]
    network_id: str
    timestamp: float
    # EXCLUDED: zoom, pan, layout, gui_state, background
""", language="python")

    st.info("Configure the pipeline in the sidebar and click **▶ Run ASTRA Pipeline** to begin.")
    st.stop()

# ── Execution ──────────────────────────────────────────────────────────────────
log_lines = []

def log_cb(msg: str):
    log_lines.append(msg)

with st.spinner("Running ASTRA pipeline…"):
    pipeline = ASTRAPipeline(
        inject_async_failure=inject_failure,
        log_callback=log_cb,
    )
    result = pipeline.run(task, network_id, top_k=top_k)

# ── Results ────────────────────────────────────────────────────────────────────
status_emoji = "✅" if result.overall_passed else "❌"
status_text  = "Pipeline complete — verification passed" if result.overall_passed else "Pipeline failed"
if result.recovery_applied and result.overall_passed:
    status_text = f"Pipeline complete — recovered via {result.recovery_strategy}"

st.markdown(f"### {status_emoji} {status_text}")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Task completion", "100%" if result.overall_passed else "FAIL")
c2.metric("State fidelity", "100%" if result.overall_passed else "—")
c3.metric("Recovery", result.recovery_strategy or "None", delta="applied" if result.recovery_applied else None)
c4.metric("Latency", f"{result.total_latency_ms:.0f}ms")

if result.failure_mode:
    st.markdown(f"""<div class="step-fail">
    <strong>Failure mode:</strong> <code>{result.failure_mode}</code>
    {'— recovered via <code>' + result.recovery_strategy + '</code>' if result.recovery_applied else '— unrecovered'}
    </div>""", unsafe_allow_html=True)

st.markdown("---")

tab_hubs, tab_verify, tab_log, tab_schema, tab_taxonomy = st.tabs([
    "🧬 Hub nodes", "✓ Verification", "📋 Execution log", "📐 Canonical state", "🗂 Failure taxonomy"
])

with tab_hubs:
    if result.hub_nodes:
        degrees = result.graph_state.compute_degrees()
        n_nodes = len(result.graph_state.nodes)
        hub_data = []
        for rank, gene in enumerate(result.hub_nodes, 1):
            deg = degrees.get(gene, 0)
            cent = deg / (n_nodes - 1) if n_nodes > 1 else 0
            hub_data.append({
                "Rank": rank,
                "Gene": gene,
                "Degree": deg,
                "Centrality": round(cent, 4),
                "Status": "HUB",
            })
        df = pd.DataFrame(hub_data)
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.markdown("**All nodes (sorted by degree)**")
        all_data = []
        for node in sorted(result.graph_state.nodes, key=lambda n: -(n.degree or 0)):
            all_data.append({
                "Gene": node.id,
                "Degree": node.degree or 0,
                "Hub": "★" if node.is_hub else "",
            })
        st.dataframe(pd.DataFrame(all_data), use_container_width=True, hide_index=True, height=300)
    else:
        st.warning("No hub nodes computed (pipeline may have failed).")

with tab_verify:
    for r in result.verification_results:
        icon = "✓" if r.passed else "✗"
        cls = "step-ok" if r.passed else "step-fail"
        st.markdown(
            f'<div class="{cls}"><strong>{icon} {r.check_name}</strong> — {r.message} '
            f'<span style="float:right;opacity:0.6">{r.latency_ms:.1f}ms</span></div>',
            unsafe_allow_html=True
        )
    if not result.verification_results:
        st.info("No verification results (check execution log for failures).")

with tab_log:
    for line in result.log:
        if "[ok]" in line.lower() or "passed" in line.lower() or "complete" in line.lower() or "200 ok" in line.lower():
            st.markdown(f'<div class="step-ok">{line}</div>', unsafe_allow_html=True)
        elif "error" in line.lower() or "fail" in line.lower() or "violation" in line.lower():
            st.markdown(f'<div class="step-fail">{line}</div>', unsafe_allow_html=True)
        elif "recovery" in line.lower() or "retry" in line.lower() or "warn" in line.lower():
            st.markdown(f'<div class="step-warn">{line}</div>', unsafe_allow_html=True)
        else:
            st.markdown(f'<div class="step-info">{line}</div>', unsafe_allow_html=True)

with tab_schema:
    st.markdown("**Compiled typed action**")
    st.json({"action": result.action.action, "params": result.action.params, "agent_id": result.action.agent_id})

    st.markdown("**GraphState fingerprint**")
    st.code(result.graph_state.fingerprint(), language=None)

    st.markdown(f"**Nodes in canonical state:** {len(result.graph_state.nodes)}")
    st.markdown(f"**Edges in canonical state:** {len(result.graph_state.edges)}")
    st.caption("GUI fields stripped: x, y, fill_color, selected, visible, opacity, zoom, pan, layout, gui_state, …")

with tab_taxonomy:
    taxonomy = [
        ("State drift",
         "Mismatch between expected post-execution state and actual CyREST state. "
         "Caused by partial computation or interrupted writes.",
         result.failure_mode == "state_drift"),
        ("Instruction hallucination",
         "Agent generates syntactically valid but semantically impossible commands "
         "(non-existent plugin, invalid edge type).",
         result.failure_mode == "instruction_hallucination"),
        ("Constraint violation",
         "Precondition not met: graph too large, required attribute absent, invalid SUID.",
         result.failure_mode == "constraint_violation"),
        ("Async race condition",
         "CyREST returns 200 OK but internal state has not yet propagated. "
         "Subsequent read returns stale data.",
         result.failure_mode == "async_race_condition"),
    ]
    for name, desc, triggered in taxonomy:
        badge = ' <span class="fail-badge">triggered this run</span>' if triggered else ""
        cls = "step-fail" if triggered else "step-info"
        st.markdown(
            f'<div class="{cls}"><strong>{name}</strong>{badge}<br><span style="opacity:0.8">{desc}</span></div>',
            unsafe_allow_html=True
        )
