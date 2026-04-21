"""
ASTRA Pipeline Orchestrator
The main execution loop connecting all components.
"""

from __future__ import annotations
import time, uuid, logging
from typing import List, Optional, Callable

from .models import GraphState, TypedAction, VerificationResult, PipelineResult
from .compiler import ActionCompiler
from .normalizer import PreconditionChecker, StateNormalizer
from .verifier import PostHocVerifier, RecoveryEngine, FailureMode
from .cyrest import CyRESTSimulator, CyRESTError
from networks.registry import NetworkRegistry

logger = logging.getLogger("astra")


class ASTRAPipeline:
    """
    End-to-end ASTRA execution loop:

      NL task
        → Action Compiler (typed action)
        → Precondition Checker (guardrails)
        → CyREST Execution
        → State Normalization (GUI artifact stripping)
        → Post-hoc Verification
        → Recovery Engine (if verification fails)
        → PipelineResult
    """

    def __init__(
        self,
        inject_async_failure: bool = False,
        fail_probability: float = 0.0,
        log_callback: Optional[Callable[[str], None]] = None,
    ):
        self._compiler    = ActionCompiler()
        self._pre_checker = PreconditionChecker()
        self._normalizer  = StateNormalizer()
        self._verifier    = PostHocVerifier()
        self._recovery    = RecoveryEngine()
        self._registry    = NetworkRegistry()
        self._cyrest      = CyRESTSimulator(
            inject_async_delay=inject_async_failure,
            async_delay_ms=700,
            fail_probability=fail_probability,
        )
        self._log_cb = log_callback or (lambda msg: logger.info(msg))
        self._run_log: List[str] = []

    def _log(self, msg: str) -> None:
        self._run_log.append(msg)
        self._log_cb(msg)

    def run(self, task: str, network_id: str, top_k: Optional[int] = None) -> PipelineResult:
        t_start = time.perf_counter()
        run_id = f"astra-{uuid.uuid4().hex[:8]}"
        self._run_log = []

        self._log(f"[astra] Run {run_id} | network={network_id}")
        self._log(f"[task] {task[:80]}")

        # ── Step 1: Action Compiler ────────────────────────────────────────
        self._log("[compiler] Parsing natural language intent…")
        action = self._compiler.compile(task, network_id, agent_id=run_id)
        if top_k is not None:
            action.params["top_k"] = top_k
        k = action.params["top_k"]
        self._log(f"[compiler] → {action.action}(top_k={k}, method={action.params['method']})")

        # ── Step 2: Precondition Checker ───────────────────────────────────
        self._log("[precondition] Checking constraints…")
        net_info = self._cyrest.get_network_info(network_id)
        pre_result = self._pre_checker.check(action, net_info, available_plugins=["NetworkAnalyzer"])
        for v in pre_result.violations:
            self._log(f"[precondition] VIOLATION: {v}")
        for w in pre_result.warnings:
            self._log(f"[precondition] WARNING: {w}")
        if not pre_result.passed:
            return self._make_result(run_id, network_id, action, None, [], False,
                                     FailureMode.CONSTRAINT_VIOLATION, False, None,
                                     time.perf_counter() - t_start)
        self._log(f"[precondition] All checks passed. nodes={net_info['node_count']}, edges={net_info['edge_count']}")

        # ── Step 3: Execution (CyREST) ─────────────────────────────────────
        self._log("[cyrest] Dispatching analyze request…")
        raw_response = None
        exec_error = None
        recovery_applied = False
        recovery_strategy = None

        try:
            raw_response = self._cyrest.analyze_network(network_id)
            self._log(f"[cyrest] 200 OK — SUID={raw_response.get('network_suid')}")
        except CyRESTError as e:
            self._log(f"[cyrest] ERROR {e.status}: {e.message}")
            exec_error = e.message

        # ── Step 4: State Normalization ────────────────────────────────────
        if raw_response:
            self._log("[normalizer] Stripping GUI artifacts…")
            state, norm_report = self._normalizer.normalize(raw_response, network_id)
            self._log(f"[normalizer] Stripped: {norm_report['stripped_fields'][:5]}…")
            self._log(f"[normalizer] Canonical state: {norm_report['node_count']} nodes, "
                      f"{norm_report['edge_count']} edges, fingerprint={norm_report['fingerprint']}")

            # Attach computed degrees back to nodes
            degrees = state.compute_degrees()
            top_k_nodes = sorted(degrees, key=lambda n: -degrees[n])[:k]
            for node in state.nodes:
                node.degree = degrees.get(node.id, 0)
                node.is_hub = node.id in top_k_nodes

        else:
            # Execution failed — attempt recovery
            self._log(f"[recovery] Classifying failure…")
            failure_mode = self._recovery.classify_failure([], exec_error=exec_error)
            self._log(f"[recovery] Mode: {failure_mode}")

            def retry_fn():
                raw = self._cyrest.analyze_network(network_id)
                s, _ = self._normalizer.normalize(raw, network_id)
                degs = s.compute_degrees()
                tk = sorted(degs, key=lambda n: -degs[n])[:k]
                verifs = self._verifier.verify(s, tk, k)
                return s, verifs

            recovered, rec_state, rec_verifs, rec_strategy = self._recovery.attempt_recovery(
                failure_mode, retry_fn, log_fn=self._log
            )
            recovery_applied = True
            recovery_strategy = rec_strategy

            if recovered and rec_state:
                self._log(f"[recovery] Recovered via {rec_strategy}")
                return self._make_result(run_id, network_id, action, rec_state,
                                         rec_verifs or [], all(r.passed for r in (rec_verifs or [])),
                                         failure_mode, True, rec_strategy,
                                         time.perf_counter() - t_start)
            else:
                self._log(f"[recovery] Recovery failed: {rec_strategy}")
                return self._make_result(run_id, network_id, action, None, [], False,
                                         failure_mode, True, rec_strategy,
                                         time.perf_counter() - t_start)

        # ── Step 5: Post-hoc Verification ──────────────────────────────────
        self._log("[verifier] Recomputing degree centrality independently…")
        t_verif = time.perf_counter()
        verif_results = self._verifier.verify(state, top_k_nodes, k)
        verif_ms = (time.perf_counter() - t_verif) * 1000
        self._log(f"[verifier] {len(verif_results)} checks completed in {verif_ms:.1f}ms")

        all_passed = all(r.passed for r in verif_results)
        failure_mode = None

        if not all_passed:
            failure_mode = self._recovery.classify_failure(verif_results)
            self._log(f"[verifier] FAIL — mode={failure_mode}")
            self._log("[recovery] Attempting correction…")

            def retry_verify():
                raw2 = self._cyrest.analyze_network(network_id)
                s2, _ = self._normalizer.normalize(raw2, network_id)
                d2 = s2.compute_degrees()
                tk2 = sorted(d2, key=lambda n: -d2[n])[:k]
                return s2, self._verifier.verify(s2, tk2, k)

            recovered, rec_state, rec_verifs, rec_strategy = self._recovery.attempt_recovery(
                failure_mode, retry_verify, log_fn=self._log
            )
            if recovered and rec_state:
                state = rec_state
                verif_results = rec_verifs
                top_k_nodes = [n.id for n in sorted(state.nodes, key=lambda n: -(n.degree or 0)) if n.is_hub][:k]
                recovery_applied = True
                recovery_strategy = rec_strategy
                all_passed = True
        else:
            self._log(f"[verifier] All checks passed. Hubs: {top_k_nodes[:3]}…")

        total_ms = (time.perf_counter() - t_start) * 1000
        self._log(f"[astra] Complete. fidelity={'100%' if all_passed else 'FAIL'} latency={total_ms:.0f}ms")

        self._recovery.push(state, action)

        return self._make_result(
            run_id, network_id, action, state, verif_results,
            all_passed, failure_mode, recovery_applied, recovery_strategy,
            total_ms / 1000,
        )

    def _make_result(self, run_id, network_id, action, state, verifs,
                     passed, failure_mode, recovery_applied, recovery_strategy, latency_s):
        return PipelineResult(
            run_id=run_id,
            network_id=network_id,
            action=action,
            graph_state=state or GraphState(nodes=[], edges=[], network_id=network_id, timestamp=time.time()),
            hub_nodes=[n.id for n in (state.nodes if state else []) if n.is_hub] if state else [],
            verification_results=verifs,
            overall_passed=passed,
            failure_mode=failure_mode,
            recovery_applied=recovery_applied,
            recovery_strategy=recovery_strategy,
            total_latency_ms=latency_s * 1000,
            log=list(self._run_log),
        )
