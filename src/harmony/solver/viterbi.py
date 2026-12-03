"""
Global Viterbi Dynamic Programming Optimizer for four-part harmony.
Computes a minimum-cost SATB trajectory on the generated fixed-plan state lattice,
minimizing total voice leading cost subject to zero Brigade hard rule violations.
"""

from typing import Any, Callable, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from src.harmony.core.types import (
    Voicing,
    Key,
    Chord,
    calculate_metric_structure,
)
from src.harmony.rules.engine import RuleEngine
from src.harmony.rules.spacing import is_unisons_allowed, set_unisons_allowed
from src.harmony.solver.realization import TransitionLayer
from src.harmony.solver.state_generator import generate_candidate_voicings

# Thread-safe global cache for static slice validations (no transition context)
_STATIC_STEP0_CACHE: dict[tuple, tuple[float, list[str]]] = {}


def clear_solver_cache() -> None:
    """Clears static Step 0 validation cache."""
    _STATIC_STEP0_CACHE.clear()


def _sorted_rule_histogram(counts: dict[str, int]) -> dict[str, int]:
    """Deterministic {rule_id: count} view: count descending, rule_id as tie-break."""
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


@dataclass
class SolverStepDiagnostic:
    step_index: int
    chord: str
    soprano_pitch: int
    candidates_count: int
    reachable_candidates_count: int


@dataclass
class SolverResult:
    is_success: bool
    voicings: list[Voicing] | None
    total_cost: float
    diagnostics: list[dict[str, Any]]
    message: str = ""
    step_diagnostics: list[SolverStepDiagnostic] | None = None
    had_relaxed_violations: bool = False
    relaxed_rule_ids: list[str] = field(default_factory=list)


_LatticeSearch = Callable[[list[list[Voicing]], list[TransitionLayer], list[float], list[list[str]],
                           list[SolverStepDiagnostic]], SolverResult]


class ViterbiSolver:
    """
    Viterbi dynamic programming solver for classical four-part harmony.
    Pair history preserves every dependency of the current fixed-plan rule profile.
    Worst-case O(N * K^3); candidate generation and plan budgets remain bounded.
    """

    def __init__(self, rule_engine: RuleEngine | None = None, early_stopping_k: int = 0):
        self.rule_engine = rule_engine or RuleEngine()
        self.early_stopping_k = early_stopping_k
        self._current_session_key: tuple | None = None
        self._session_best_cost: float = float("inf")
        self._session_solutions_count: int = 0
        self._session_stagnant_count: int = 0
        self._factor_cache = lru_cache(maxsize=8192)(TransitionLayer.evaluate)
        self._factor_context: tuple | None = None

    def solve(
        self,
        melody: Sequence[int | dict[str, Any]],
        chords: Sequence[Chord | str],
        key: Any = None,
        allow_extended_ranges: bool = False,
        relax_soprano_intervals: bool = False,
        allow_adjacent_unisons: bool = False,
        relax_hard_gates: bool = False,
    ) -> SolverResult:
        """Find a SATB trajectory using pair-history search and the existing bounded session policy."""
        return self._solve_fixed_plan(
            melody, chords, key, allow_extended_ranges, relax_soprano_intervals,
            allow_adjacent_unisons, relax_hard_gates,
        )

    def _solve_fixed_plan(
        self,
        melody: Sequence[int | dict[str, Any]],
        chords: Sequence[Chord | str],
        key: Any = None,
        allow_extended_ranges: bool = False,
        relax_soprano_intervals: bool = False,
        allow_adjacent_unisons: bool = False,
        relax_hard_gates: bool = False,
        *,
        shadow_search: _LatticeSearch | None = None,
    ) -> SolverResult:
        """Prepare one plan; the explicit shadow caller supplies its search implementation."""
        n = len(chords)
        if len(melody) != n or n == 0:
            msg = f"Length mismatch: melody ({len(melody)}) vs chords ({n})"
            return SolverResult(
                is_success=False,
                voicings=None,
                total_cost=float("inf"),
                diagnostics=[{
                    "step": None,
                    "chord": None,
                    "blocked": 0,
                    "message": msg,
                }],
                message=msg,
            )

        # Parse melody and chords
        melody_pitches: list[int] = []
        downbeats: list[bool] = []
        phrase_boundaries: list[bool] = []

        metric_structure = calculate_metric_structure(melody)
        has_explicit_downbeats = any(
            isinstance(m, dict) and "is_downbeat" in m for m in melody
        )
        for i, (m, metric) in enumerate(zip(melody, metric_structure)):
            if isinstance(m, dict):
                melody_pitches.append(int(m["pitch"]))
                if has_explicit_downbeats:
                    downbeats.append(bool(m.get("is_downbeat", False)))
                else:
                    downbeats.append(bool(metric.get("is_downbeat", False)))
                explicit_pb = m.get("phrase_boundary") if "phrase_boundary" in m else m.get("is_phrase_boundary")
                if explicit_pb is not None:
                    phrase_boundaries.append(bool(explicit_pb))
                else:
                    measure = metric.get("measure", 1)
                    is_pb = (measure % 4 == 0 and metric.get("is_downbeat", False)) or (i > 0 and (i % 4 == 0 or i == n // 2))
                    phrase_boundaries.append(bool(is_pb))
            else:
                melody_pitches.append(int(m))
                downbeats.append(bool(metric.get("is_downbeat", False)))
                measure = metric.get("measure", 1)
                is_pb = (measure % 4 == 0 and metric.get("is_downbeat", False)) or (i > 0 and (i % 4 == 0 or i == n // 2))
                phrase_boundaries.append(bool(is_pb))

        strengths = [m.get("metric_strength", metric.get("metric_strength")) if isinstance(m, dict)
                     else metric.get("metric_strength") for m, metric in zip(melody, metric_structure)]

        parsed_chords: list[Chord] = []
        for c in chords:
            if isinstance(c, Chord):
                parsed_chords.append(c)
            else:
                parsed_chords.append(Chord(function=str(c)))

        # Parse key
        parsed_key = Key.parse(key) if key is not None else Key("C", "Major")

        # Session tracking for early stopping on long melodies with multiple candidate plans
        session_key = (
            n,
            tuple(melody_pitches),
            tuple(downbeats), tuple(phrase_boundaries), tuple(strengths),
            parsed_key.tonic,
            parsed_key.mode,
            bool(allow_extended_ranges),
            bool(relax_soprano_intervals),
            bool(allow_adjacent_unisons),
            bool(relax_hard_gates),
        )
        if session_key != self._current_session_key:
            self._current_session_key = session_key
            self._session_best_cost = float("inf")
            self._session_solutions_count = 0
            self._session_stagnant_count = 0
        elif self.early_stopping_k > 0 and n >= 16 and self._session_solutions_count >= 3:
            if self._session_stagnant_count >= self.early_stopping_k:
                return SolverResult(
                    is_success=False,
                    voicings=None,
                    total_cost=float("inf"),
                    diagnostics=[],
                    message="Early stopping: bounded plan-session stagnation (not an optimality proof).",
                    step_diagnostics=None,
                )

        # Configure rule engine extended ranges and unisons.
        # Unisons are governed exclusively by the thread-local set_unisons_allowed
        # protocol consumed by spacing.validate_spacing; RuleEngine has no
        # allow_unisons attribute (former assignments were dead code, defect #6).
        orig_extended = getattr(self.rule_engine, "allow_extended_ranges", False)
        self.rule_engine.allow_extended_ranges = allow_extended_ranges
        restore_unisons = is_unisons_allowed()
        set_unisons_allowed(allow_adjacent_unisons)

        try:
            # 1. Generate state lattice V[t]
            lattice: list[list[Voicing]] = []
            step_diag: list[SolverStepDiagnostic] = []

            for t in range(n):
                prev_s = melody_pitches[t - 1] if t > 0 else None
                next_s = melody_pitches[t + 1] if t + 1 < n else None
                is_db = downbeats[t]
                candidates = generate_candidate_voicings(
                    soprano_pitch=melody_pitches[t],
                    chord=parsed_chords[t],
                    key=parsed_key,
                    allow_extended_ranges=allow_extended_ranges,
                    prev_chord=parsed_chords[t - 1] if t > 0 else None,
                    next_chord=parsed_chords[t + 1] if t + 1 < n else None,
                    prev_soprano=prev_s,
                    next_soprano=next_s,
                    is_downbeat=is_db,
                    allow_adjacent_unisons=allow_adjacent_unisons,
                )
                lattice.append(candidates)
                step_diag.append(
                    SolverStepDiagnostic(
                        step_index=t,
                        chord=parsed_chords[t].function,
                        soprano_pitch=melody_pitches[t],
                        candidates_count=len(candidates),
                        reachable_candidates_count=0,
                    )
                )

                if len(candidates) == 0:
                    msg = f"Step {t} ({parsed_chords[t].function}): no candidate voicings found for soprano pitch {melody_pitches[t]}"
                    return SolverResult(
                        is_success=False,
                        voicings=None,
                        total_cost=float("inf"),
                        diagnostics=[{
                            "step": t,
                            "chord": parsed_chords[t].function,
                            "blocked": 0,
                            "message": msg,
                        }],
                        message=msg,
                        step_diagnostics=step_diag,
                    )

            # Step 0: Initial cost based on static spacing (cached without context)
            init_delta: list[float] = []
            step0_violations: list[list[str]] = []
            # An injected engine/scorer is not interchangeable with another engine.
            cacheable = (type(self.rule_engine) is RuleEngine and self.rule_engine.style_scorer is None
                         and not any(name in vars(self.rule_engine) for name in (
                             "validate", "compute_initial_cost", "compute_soft_cost", "compute_functional_cost",
                         )))
            initial_cache = _STATIC_STEP0_CACHE if cacheable and shadow_search is None else {}
            for v in lattice[0]:
                cache_key_0 = (
                    v,
                    parsed_chords[0],
                    parsed_key.tonic,
                    parsed_key.mode,
                    downbeats[0],
                    (n == 1),
                    phrase_boundaries[0],
                    self.rule_engine.allow_extended_ranges,
                    bool(allow_adjacent_unisons),
                    bool(relax_hard_gates),
                    strengths[0], strengths[1] if n > 1 else None,
                    parsed_chords[1] if n > 1 else None,
                    melody_pitches[1] if n > 1 else None,
                )
                if cache_key_0 in initial_cache:
                    cost, viol_ids = initial_cache[cache_key_0]
                else:
                    res = self.rule_engine.validate(
                        prev_voicing=None,
                        curr_voicing=v,
                        prev_chord=None,
                        curr_chord=parsed_chords[0],
                        key=parsed_key,
                        is_downbeat=downbeats[0],
                        is_final_chord=(n == 1),
                        phrase_boundary=phrase_boundaries[0],
                        next_chord=parsed_chords[1] if n > 1 else None,
                        next_soprano_pitch=melody_pitches[1] if n > 1 else None,
                        metric_strength=strengths[0], next_metric_strength=strengths[1] if n > 1 else None,
                    )
                    hard_viols = [
                        viol for viol in res.violations
                        if viol.is_hard and not (allow_adjacent_unisons and viol.rule_id == "VOICE_UNISON")
                    ]
                    n_hard = len(hard_viols)

                    if n_hard == 0:
                        cost = res.cost if res.cost < float("inf") else self.rule_engine.compute_initial_cost(v, chord=parsed_chords[0], key=parsed_key)
                        viol_ids = []
                    else:
                        if not relax_hard_gates:
                            cost = float("inf")
                            viol_ids = []
                        else:
                            base_cost = self.rule_engine.compute_initial_cost(v, chord=parsed_chords[0], key=parsed_key)
                            cost = base_cost + 10000.0 * n_hard
                            viol_ids = [viol.rule_id for viol in hard_viols]

                    initial_cache[cache_key_0] = (cost, viol_ids)

                init_delta.append(cost)
                step0_violations.append(viol_ids)

            step_diag[0].reachable_candidates_count = sum(1 for c in init_delta if c < float("inf"))

            if step_diag[0].reachable_candidates_count == 0:
                msg = "Initial step 0 has no valid voicings under rule engine constraints."
                return SolverResult(
                    is_success=False,
                    voicings=None,
                    total_cost=float("inf"),
                    diagnostics=[{
                        "step": 0,
                        "chord": parsed_chords[0].function,
                        "blocked": len(lattice[0]),
                        "message": msg,
                    }],
                    message=msg,
                    step_diagnostics=step_diag,
                )

            layers = [
                TransitionLayer(
                    self.rule_engine, parsed_chords[t - 1], parsed_chords[t], parsed_key,
                    is_downbeat=downbeats[t], is_final=(t == n - 1), phrase_boundary=phrase_boundaries[t],
                    prev2_chord=parsed_chords[t - 2] if t >= 2 else None,
                    next_chord=parsed_chords[t + 1] if t + 1 < n else None,
                    next_soprano_pitch=melody_pitches[t + 1] if t + 1 < n else None,
                    metric_strength=strengths[t], next_metric_strength=strengths[t + 1] if t + 1 < n else None,
                    relax_soprano_intervals=relax_soprano_intervals,
                    allow_adjacent_unisons=allow_adjacent_unisons, relax_hard_gates=relax_hard_gates,
                )
                for t in range(1, n)
            ]
            if shadow_search is not None:
                return shadow_search(lattice, layers, init_delta, step0_violations, step_diag)

            # A single best predecessor is insufficient for a factor F(prev2, prev, curr).
            # Reuse the independently checked pair frontier; never merge different prev2
            # histories merely because their last voicing is equal.
            from src.harmony.solver.search import _search_pairs

            # Reuse identical local factors across fixed plans of this solver.
            # The key contains the entire TransitionLayer; mutable range/weight
            # settings are additionally guarded here. Never share custom engines.
            factor_context = ((id(self.rule_engine), tuple(sorted(self.rule_engine.weights.items())),
                               allow_extended_ranges, allow_adjacent_unisons) if cacheable else None)
            if factor_context != self._factor_context or not cacheable:
                self._factor_cache.cache_clear()
                self._factor_context = factor_context
            result = _search_pairs(
                lattice, layers, init_delta, step0_violations, step_diag,
                evaluation_cache=self._factor_cache if cacheable else None,
            )
            if result.is_success and self.early_stopping_k > 0:
                self._session_solutions_count += 1
                if result.total_cost < self._session_best_cost - 1e-4:
                    self._session_best_cost = result.total_cost
                    self._session_stagnant_count = 0
                else:
                    self._session_stagnant_count += 1
            return result
        finally:
            self.rule_engine.allow_extended_ranges = orig_extended
            set_unisons_allowed(restore_unisons)
