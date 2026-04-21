"""
ASTRA Test Suite
Run: python test_astra.py
"""
import sys, time
sys.path.insert(0, ".")

from core.models import Node, Edge, GraphState
from core.compiler import ActionCompiler
from core.normalizer import PreconditionChecker, StateNormalizer
from core.verifier import PostHocVerifier, RecoveryEngine, FailureMode
from core.cyrest import CyRESTSimulator
from core.pipeline import ASTRAPipeline
from networks.registry import NetworkRegistry

PASS = "\033[92m[PASS]\033[0m"
FAIL = "\033[91m[FAIL]\033[0m"
HEAD = "\033[94m[====]\033[0m"

passed = failed = 0

def check(name, condition, detail=""):
    global passed, failed
    if condition:
        print(f"  {PASS} {name}" + (f"  — {detail}" if detail else ""))
        passed += 1
    else:
        print(f"  {FAIL} {name}" + (f"  — {detail}" if detail else ""))
        failed += 1

# ── Models ─────────────────────────────────────────────────────────────────────
print(f"\n{HEAD} Models")
n = Node(id="hif1a")
check("Node ID uppercased", n.id == "HIF1A")
e = Edge(source="VEGFA", target="HIF1A")
check("Edge direction canonical (source < target)", e.source == "HIF1A" and e.target == "VEGFA")
gs = GraphState(nodes=[Node("C"), Node("A"), Node("B")],
                edges=[Edge("C","A"), Edge("B","A")], network_id="t", timestamp=0.0)
check("GraphState nodes sorted", [n.id for n in gs.nodes] == ["A","B","C"])
check("GraphState fingerprint stable", gs.fingerprint() == gs.fingerprint())
degs = gs.compute_degrees()
check("Degree computation correct", degs["A"] == 2 and degs["B"] == 1 and degs["C"] == 1)

# ── Compiler ───────────────────────────────────────────────────────────────────
print(f"\n{HEAD} Action Compiler")
c = ActionCompiler()
a = c.compile("Find the top 5 hub genes using degree centrality", "hypoxia")
check("Action inferred: degree centrality", a.action == "compute_degree_centrality")
check("top_k parsed (5)", a.params["top_k"] == 5)
a2 = c.compile("identify the 7 most connected nodes", "yeast")
check("top_k parsed from 'N most'", a2.params["top_k"] == 7, f"got {a2.params['top_k']}")
a3 = c.compile("highlight hub nodes in the network", "meningioma")
check("Action: highlight hubs", a3.action == "highlight_hub_nodes")
a4 = c.compile("betweenness centrality analysis", "random")
check("Betweenness action inferred", a4.action == "compute_betweenness_centrality")

# ── Precondition Checker ───────────────────────────────────────────────────────
print(f"\n{HEAD} Precondition Checker")
from core.models import TypedAction
pc = PreconditionChecker()
good_action = TypedAction(action="compute_degree_centrality",
                          params={"top_k":5,"network_id":"hypoxia","method":"degree"},
                          agent_id="test", timestamp=time.time())
r = pc.check(good_action, {"node_count":28,"edge_count":67})
check("Valid graph passes preconditions", r.passed)
r2 = pc.check(good_action, {"node_count":0,"edge_count":0})
check("Empty graph caught as violation", not r2.passed and "empty" in r2.violations[0])
r3 = pc.check(good_action, {"node_count":20000,"edge_count":5})
check("Oversized graph caught", not r3.passed)
bad_action = TypedAction(action="do_magic_stuff", params={}, agent_id="t", timestamp=0.0)
r4 = pc.check(bad_action, {"node_count":10,"edge_count":5})
check("Unknown action caught", not r4.passed)

# ── CyREST Simulator ───────────────────────────────────────────────────────────
print(f"\n{HEAD} CyREST Simulator")
sim = CyRESTSimulator()
for net in ["hypoxia","meningioma","yeast","random"]:
    raw = sim.analyze_network(net)
    reg = NetworkRegistry().get(net)
    check(f"  {net}: correct node count", raw["node_count"] == reg["node_count"],
          f"{raw['node_count']} vs {reg['node_count']}")
    check(f"  {net}: GUI artifacts present in raw", "gui_state" in raw and raw["nodes"][0].get("x") is not None)

# ── Normalizer ─────────────────────────────────────────────────────────────────
print(f"\n{HEAD} State Normalizer")
norm = StateNormalizer()
raw = sim.analyze_network("hypoxia")
state, report = norm.normalize(raw, "hypoxia")
check("All nodes present after normalization", len(state.nodes) == 28)
check("All edges present after normalization", len(state.edges) == 67)
check("GUI fields stripped (x,y,fill_color…)", "x" in report["stripped_fields"])
check("GUI fields stripped (suid)", "suid" in report["stripped_fields"])
check("Node IDs uppercased", all(n.id == n.id.upper() for n in state.nodes))
check("Nodes sorted after normalization", state.nodes == sorted(state.nodes, key=lambda n: n.id))
check("Edges canonical direction", all(e.source <= e.target for e in state.edges))
check("Fingerprint deterministic", state.fingerprint() == state.fingerprint())

# Check idempotency: normalize twice, same fingerprint
state2, _ = norm.normalize(raw, "hypoxia")
check("Normalization idempotent (fingerprint stable)", state.fingerprint() == state2.fingerprint())

# ── Verifier ───────────────────────────────────────────────────────────────────
print(f"\n{HEAD} Post-hoc Verifier")
verifier = PostHocVerifier()
degs = state.compute_degrees()
top5 = sorted(degs, key=lambda n: -degs[n])[:5]
results = verifier.verify(state, top5, 5)
check("All checks pass on correct input", all(r.passed for r in results))
check("node_set_completeness check present", any(r.check_name == "node_set_completeness" for r in results))
check("hub_set_equality check present", any(r.check_name == "hub_set_equality" for r in results))
check("ranking_consistency check present", any(r.check_name == "ranking_consistency" for r in results))
# Test with wrong hubs (should fail)
wrong_hubs = [n.id for n in state.nodes[:5]]  # first 5 alphabetically, likely not actual hubs
if set(wrong_hubs) != set(top5):
    bad_results = verifier.verify(state, wrong_hubs, 5)
    eq_check = next(r for r in bad_results if r.check_name == "hub_set_equality")
    check("Incorrect hub set detected as FAIL", not eq_check.passed,
          f"intended={wrong_hubs[:2]}… actual={top5[:2]}…")

# ── Full Pipeline ──────────────────────────────────────────────────────────────
print(f"\n{HEAD} Full Pipeline (end-to-end)")
for net in ["hypoxia","meningioma","yeast","random"]:
    p = ASTRAPipeline()
    r = p.run("Find the top 5 hub genes using degree centrality and verify correctness.", net, top_k=5)
    check(f"  {net}: overall_passed=True", r.overall_passed)
    check(f"  {net}: 5 hub nodes returned", len(r.hub_nodes) == 5, str(r.hub_nodes))
    check(f"  {net}: 4 verification checks", len(r.verification_results) == 4)
    check(f"  {net}: fingerprint non-empty", len(r.graph_state.fingerprint()) == 16)

# Failure injection + recovery
print(f"\n{HEAD} Recovery Engine")
p_fail = ASTRAPipeline(inject_async_failure=True)
r_fail = p_fail.run("identify top 3 hub genes", "hypoxia", top_k=3)
check("Pipeline completes after async delay injection", r_fail.overall_passed)
check("Recovery strategy recorded", r_fail.recovery_strategy is not None or not r_fail.recovery_applied)

# Recovery engine classify
rec = RecoveryEngine()
from core.models import VerificationResult
bad_verif = [VerificationResult("hub_set_equality", False, [], [], "mismatch")]
mode = rec.classify_failure(bad_verif)
check("State drift classified correctly", mode == FailureMode.STATE_DRIFT)
mode2 = rec.classify_failure([], exec_error="CyREST TIMEOUT: state not updated")
check("Async race condition classified correctly", mode2 == FailureMode.ASYNC_RACE_CONDITION)

# ── Summary ────────────────────────────────────────────────────────────────────
total = passed + failed
print(f"\n{'─'*55}")
print(f"  Results: {passed}/{total} passed   {'✓ All good!' if failed==0 else f'✗ {failed} failures'}")
print(f"{'─'*55}\n")
sys.exit(0 if failed == 0 else 1)
