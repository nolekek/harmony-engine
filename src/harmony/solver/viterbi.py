"""
Global Viterbi Dynamic Programming Optimizer for four-part harmony.
Computes the globally optimal SATB voice leading trajectory over the admissible state lattice,
minimizing total voice leading cost subject to zero Brigade hard rule violations.
"""

from typing import Any, Callable, Sequence
from dataclasses import dataclass, field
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
    Complexity: O(N * K^2), where N is number of chords, K is max candidates per step.
    Runs in under 10ms for typical 8-16 bar exercises.
    """

    def __init__(self, rule_engine: RuleEngine | None = None, early_stopping_k: int = 0):
        self.rule_engine = rule_engine or RuleEngine()
        self.early_stopping_k = early_stopping_k
        self._current_session_key: tuple | None = None
        self._session_best_cost: float = float("inf")
        self._session_solutions_count: int = 0
        self._session_stagnant_count: int = 0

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
        """Find a SATB trajectory using the legacy Viterbi search and session policy."""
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
                    message="Early stopping: search converged on optimal solution.",
                    step_diagnostics=None,
                )

        # Configure rule engine extended ranges and unisons.
        # Unisons are governed exclusively by the thread-local set_unisons_allowed
        # protocol consumed by spacing.validate_spacing; RuleEngine has no
        # allow_unisons attribute (former assignments were dead code, defect #6).
        orig_extended = getattr(self.rule_engine, "allow_extended_ranges", False)
        self.rule_engine.allow_extended_ranges = allow_extended_ranges
        restore_unisons = is_unisons_allowed() if shadow_search is not None else False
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

            # 2. Viterbi forward DP
            # delta[t][j] = min cost to reach candidate j at step t
            # psi[t][j] = index of best predecessor in lattice[t-1]
            delta: list[list[float]] = []
            psi: list[list[int]] = []

            # Step 0: Initial cost based on static spacing (cached without context)
            init_delta: list[float] = []
            step0_violations: list[list[str]] = []
            chord_sym_0 = parsed_chords[0].function if hasattr(parsed_chords[0], "function") else str(parsed_chords[0])
            initial_cache = _STATIC_STEP0_CACHE if shadow_search is None else {}
            for v in lattice[0]:
                cache_key_0 = (
                    v,
                    chord_sym_0,
                    parsed_key.tonic,
                    parsed_key.mode,
                    downbeats[0],
                    (n == 1),
                    phrase_boundaries[0],
                    self.rule_engine.allow_extended_ranges,
                    bool(allow_adjacent_unisons),
                    bool(relax_hard_gates),
                    strengths[0], strengths[1] if n > 1 else None,
                    parsed_chords[1].function if n > 1 else None,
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

            delta.append(init_delta)
            psi.append([-1] * len(lattice[0]))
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

            # Steps 1 to N-1
            trans_violations: list[list[list[str]]] = [[]]
            # Defect #8 (additive diagnostics): per-step histogram of hard rule ids
            # that pruned transitions. prev_step_blocking holds the histogram of the
            # previous step for the "all predecessors unreachable" failure branch.
            prev_step_blocking: dict[str, int] = {}

            for t in range(1, n):
                curr_candidates = lattice[t]
                prev_candidates = lattice[t - 1]
                curr_chord = parsed_chords[t]
                layer = layers[t - 1]

                step_delta: list[float] = [float("inf")] * len(curr_candidates)
                step_psi: list[int] = [-1] * len(curr_candidates)
                step_trans_violations: list[list[str]] = [[] for _ in range(len(curr_candidates))]
                blocking_counter: dict[str, int] = {}

                # Pre-filter reachable predecessors and sort by accumulated cost for branch pruning
                reachable_prev = [
                    (delta[t - 1][i], i, prev_candidates[i])
                    for i in range(len(prev_candidates))
                    if delta[t - 1][i] < float("inf")
                ]
                if not reachable_prev:
                    delta.append(step_delta)
                    psi.append(step_psi)
                    trans_violations.append(step_trans_violations)
                    step_diag[t].reachable_candidates_count = 0
                    msg = f"Step {t} ({curr_chord.function}): all {len(curr_candidates)} candidates blocked by hard-rule violations from step {t-1}."
                    return SolverResult(
                        is_success=False,
                        voicings=None,
                        total_cost=float("inf"),
                        diagnostics=[{
                            "step": t,
                            "chord": curr_chord.function,
                            "blocked": len(curr_candidates),
                            "message": msg,
                            "blocking_rules": _sorted_rule_histogram(prev_step_blocking),
                        }],
                        message=msg,
                        step_diagnostics=step_diag,
                    )

                reachable_prev.sort(key=lambda item: (item[0], item[1]))

                for j, curr_v in enumerate(curr_candidates):
                    best_cost = float("inf")
                    best_prev_idx = -1
                    best_viols: list[str] = []

                    for prev_cost, i, prev_v in reachable_prev:
                        # Non-negative transition cost guarantee: if prev_cost >= best_cost,
                        # no subsequent predecessor can improve best_cost. Prune safely.
                        if prev_cost >= best_cost:
                            break

                        prev2_v = None
                        if t >= 2:
                            prev2_idx = psi[t - 1][i]
                            if prev2_idx >= 0:
                                prev2_v = lattice[t - 2][prev2_idx]

                        trans_cost, cur_viols = layer.evaluate(prev2_v, prev_v, curr_v)
                        if cur_viols and not relax_hard_gates:
                            for rule_id in cur_viols:
                                blocking_counter[rule_id] = blocking_counter.get(rule_id, 0) + 1
                            continue

                        total_cost = prev_cost + trans_cost
                        if total_cost < best_cost:
                            best_cost = total_cost
                            best_prev_idx = i
                            best_viols = cur_viols

                    step_delta[j] = best_cost
                    step_psi[j] = best_prev_idx
                    step_trans_violations[j] = best_viols

                delta.append(step_delta)
                psi.append(step_psi)
                trans_violations.append(step_trans_violations)
                reachable = sum(1 for c in step_delta if c < float("inf"))
                step_diag[t].reachable_candidates_count = reachable

                if reachable == 0:
                    msg = f"Step {t} ({curr_chord.function}): all {len(curr_candidates)} candidates blocked by hard-rule violations from step {t-1}."
                    return SolverResult(
                        is_success=False,
                        voicings=None,
                        total_cost=float("inf"),
                        diagnostics=[{
                            "step": t,
                            "chord": curr_chord.function,
                            "blocked": len(curr_candidates),
                            "message": msg,
                            "blocking_rules": _sorted_rule_histogram(blocking_counter),
                        }],
                        message=msg,
                        step_diagnostics=step_diag,
                    )

                prev_step_blocking = blocking_counter

            # 3. Backtrack optimal trajectory
            last_step_costs = delta[n - 1]
            best_last_idx = min(range(len(last_step_costs)), key=lambda idx: last_step_costs[idx])
            optimal_cost = last_step_costs[best_last_idx]

            if optimal_cost == float("inf"):
                msg = f"Step {n - 1} ({parsed_chords[-1].function}): final cadence unreachable or no valid path across lattice."
                return SolverResult(
                    is_success=False,
                    voicings=None,
                    total_cost=float("inf"),
                    diagnostics=[{
                        "step": n - 1,
                        "chord": parsed_chords[-1].function,
                        "blocked": len(lattice[n - 1]),
                        "message": msg,
                    }],
                    message=msg,
                    step_diagnostics=step_diag,
                )

            optimal_path: list[Voicing] = [lattice[n - 1][best_last_idx]]
            curr_idx = best_last_idx
            all_relaxed_ids: list[str] = []

            for t in range(n - 1, 0, -1):
                prev_idx = psi[t][curr_idx]
                optimal_path.append(lattice[t - 1][prev_idx])
                if trans_violations[t][curr_idx]:
                    all_relaxed_ids.extend(trans_violations[t][curr_idx])
                curr_idx = prev_idx

            if step0_violations[curr_idx]:
                all_relaxed_ids.extend(step0_violations[curr_idx])

            optimal_path.reverse()
            unique_relaxed_ids = list(dict.fromkeys(all_relaxed_ids))
            had_relaxed = len(unique_relaxed_ids) > 0

            if self.early_stopping_k > 0:
                self._session_solutions_count += 1
                if optimal_cost < self._session_best_cost - 1e-4:
                    self._session_best_cost = optimal_cost
                    self._session_stagnant_count = 0
                else:
                    self._session_stagnant_count += 1

            return SolverResult(
                is_success=True,
                voicings=optimal_path,
                total_cost=optimal_cost,
                diagnostics=[],
                message="Optimal SATB trajectory found successfully." if not had_relaxed else "Optimal SATB trajectory found with relaxed hard gates.",
                step_diagnostics=step_diag,
                had_relaxed_violations=had_relaxed,
                relaxed_rule_ids=unique_relaxed_ids,
            )
        finally:
            self.rule_engine.allow_extended_ranges = orig_extended
            set_unisons_allowed(restore_unisons)
