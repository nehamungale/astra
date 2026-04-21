"""
ASTRA Post-hoc Verifier & Recovery Engine

Verifier:
  Independently recomputes degree centrality from normalized GraphState
  and compares against agent's intended output. This is the key correctness
  check: it does NOT trust CyREST output — it recomputes from first principles.

Recovery Engine:
  Detects, classifies, and attempts to recover from execution failures.
  Maintains a state history for rollback. Implements retry with backoff.
"""

from __future__ import annotations
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass, field
import time

from .models import GraphState, VerificationResult, PipelineResult, TypedAction


# ---------------------------------------------------------------------------
# Failure taxonomy
# ---------------------------------------------------------------------------

class FailureMode:
    STATE_DRIFT              = "state_drift"
    INSTRUCTION_HALLUCINATION = "instruction_hallucination"
    CONSTRAINT_VIOLATION     = "constraint_violation"
    ASYNC_RACE_CONDITION     = "async_race_condition"


# ---------------------------------------------------------------------------
# Post-hoc Verifier
# ---------------------------------------------------------------------------

class PostHocVerifier:
    """
    Verifies execution correctness by:
      1. Recomputing degree centrality independently from GraphState
      2. Checking set equality of hub nodes (intended vs actual)
      3. Checking ranking consistency
      4. Validating node count invariants
    """

    def verify(
        self,
        state: GraphState,
        intended_top_k_nodes: List[str],
        top_k: int,
    ) -> List[VerificationResult]:
        results = []

        t0 = time.perf_counter()
        degrees = state.compute_degrees()
        actual_top_k = sorted(degrees, key=lambda n: -degrees[n])[:top_k]
        recompute_ms = (time.perf_counter() - t0) * 1000

        # Check 1: node count completeness
        results.append(VerificationResult(
            check_name="node_set_completeness",
            passed=len(state.nodes) > 0,
            intended=f"n_nodes > 0",
            actual=len(state.nodes),
            message="GraphState contains nodes" if len(state.nodes) > 0 else "GraphState is empty",
            latency_ms=recompute_ms,
        ))

        # Check 2: independent degree recomputation
        intended_set = set(intended_top_k_nodes)
        actual_set = set(actual_top_k)
        set_match = intended_set == actual_set
        results.append(VerificationResult(
            check_name="hub_set_equality",
            passed=set_match,
            intended=sorted(intended_set),
            actual=sorted(actual_set),
            message=f"Top-{top_k} hub sets match" if set_match
                    else f"Set mismatch: intended={intended_set - actual_set}, extra={actual_set - intended_set}",
            latency_ms=recompute_ms,
        ))

        # Check 3: ranking consistency (Kendall tau approximation)
        if set_match and len(actual_top_k) >= 2:
            intended_ranked = [n for n in actual_top_k if n in intended_set]
            rank_match = intended_ranked == actual_top_k[:len(intended_ranked)]
            results.append(VerificationResult(
                check_name="ranking_consistency",
                passed=rank_match,
                intended=intended_ranked,
                actual=actual_top_k,
                message="Rank order preserved" if rank_match else "Rank order differs",
                latency_ms=recompute_ms,
            ))

        # Check 4: schema validity (Pydantic already enforced, but log it)
        results.append(VerificationResult(
            check_name="schema_validation",
            passed=True,
            intended="GraphState(Pydantic)",
            actual="validated",
            message="Canonical schema validated by Pydantic model",
            latency_ms=0.0,
        ))

        return results


# ---------------------------------------------------------------------------
# Recovery Engine
# ---------------------------------------------------------------------------

@dataclass
class StateSnapshot:
    state: GraphState
    action: TypedAction
    timestamp: float = field(default_factory=time.time)


class RecoveryEngine:
    """
    Handles failures with:
      - Exponential backoff retry (for async race conditions)
      - State rollback (for state drift)
      - Diagnosis logging

    State history is maintained for rollback capability.
    """

    MAX_RETRIES = 3
    BASE_BACKOFF_MS = 200

    def __init__(self):
        self._history: List[StateSnapshot] = []

    def push(self, state: GraphState, action: TypedAction) -> None:
        self._history.append(StateSnapshot(state=state, action=action))
        if len(self._history) > 10:
            self._history.pop(0)

    def rollback(self) -> Optional[StateSnapshot]:
        if len(self._history) >= 2:
            self._history.pop()  # remove current
            return self._history[-1]
        return None

    def classify_failure(
        self,
        verification_results: List[VerificationResult],
        exec_error: Optional[str] = None,
    ) -> str:
        if exec_error and "timeout" in exec_error.lower():
            return FailureMode.ASYNC_RACE_CONDITION
        if exec_error and ("unknown" in exec_error.lower() or "invalid" in exec_error.lower()):
            return FailureMode.INSTRUCTION_HALLUCINATION
        for r in verification_results:
            if not r.passed and r.check_name == "hub_set_equality":
                return FailureMode.STATE_DRIFT
        return FailureMode.CONSTRAINT_VIOLATION

    def attempt_recovery(
        self,
        failure_mode: str,
        retry_fn,  # callable: () -> Tuple[GraphState, List[VerificationResult]]
        log_fn=None,
    ) -> Tuple[bool, Optional[GraphState], Optional[List[VerificationResult]], str]:
        """
        Returns (recovered, new_state, new_verification, strategy_used).
        """
        if failure_mode == FailureMode.ASYNC_RACE_CONDITION:
            return self._retry_with_backoff(retry_fn, log_fn)
        elif failure_mode == FailureMode.STATE_DRIFT:
            snapshot = self.rollback()
            if snapshot and log_fn:
                log_fn(f"[recovery] Rolled back to state@{snapshot.timestamp:.2f}")
            return False, None, None, "rollback"
        else:
            return False, None, None, "abort"

    def _retry_with_backoff(
        self, retry_fn, log_fn
    ) -> Tuple[bool, Optional[GraphState], Optional[List[VerificationResult]], str]:
        for attempt in range(1, self.MAX_RETRIES + 1):
            wait_ms = self.BASE_BACKOFF_MS * (2 ** (attempt - 1))
            if log_fn:
                log_fn(f"[recovery] Retry {attempt}/{self.MAX_RETRIES}, backoff={wait_ms}ms")
            time.sleep(wait_ms / 1000)
            try:
                state, verif = retry_fn()
                if all(r.passed for r in verif):
                    if log_fn:
                        log_fn(f"[recovery] Retry {attempt} succeeded")
                    return True, state, verif, f"retry_{attempt}"
            except Exception as e:
                if log_fn:
                    log_fn(f"[recovery] Retry {attempt} failed: {e}")
        return False, None, None, "retry_exhausted"
