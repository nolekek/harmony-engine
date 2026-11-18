"""Opt-in orchestration of the existing plans and the exact SATB search."""

from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from functools import partial
from typing import Literal

from src.harmony.contracts import AnalysisContext, HarmonicPlan, LegacyMelodyNote
from src.harmony.core.types import Chord, Key
from src.harmony.solver.search import _PrefixSnapshots, _search_pairs
from src.harmony.solver.viterbi import SolverResult, ViterbiSolver
from src.harmony.syntax.planner import FunctionalHarmonyPlanner


PlanStatus = Literal["solved", "empty_domain", "exhausted_frontier", "invalid"]
StopReason = Literal["deadline", "stagnation"]


class _ShadowOrchestrator:
    """Own the planner, solver and snapshots for one shadow request."""

    def __init__(self, *, snapshot_budget_bytes: int = 2 * 1024 * 1024):
        self._planner = FunctionalHarmonyPlanner()
        self._solver = ViterbiSolver()
        self.snapshots = _PrefixSnapshots(snapshot_budget_bytes)
        self.stop_reasons: list[StopReason] = []
        self.plan_statuses: Counter[PlanStatus] = Counter()

    def plans(
        self,
        analysis: AnalysisContext,
        key: Key,
        *,
        max_plans: int,
        chords: Sequence[Chord] | None = None,
    ) -> Iterator[HarmonicPlan]:
        # REST owns the DD filter because it also reports an all-DD pool.
        return self._planner.iter_plans(analysis, key, max_plans=max_plans, chords=chords)

    def solve_plans(
        self,
        plans: Iterable[Sequence[Chord]],
        melody: list[LegacyMelodyNote],
        key: Key,
        *,
        allow_extended_ranges: bool,
        allow_adjacent_unisons: bool,
        relax_hard_gates: bool,
    ) -> Iterator[tuple[Sequence[Chord], SolverResult]]:
        # Preserve enumeration order even when descendants share a snapshot.
        for plan in plans:
            yield plan, self.solve(
                melody=melody, chords=plan, key=key,
                allow_extended_ranges=allow_extended_ranges,
                allow_adjacent_unisons=allow_adjacent_unisons,
                relax_hard_gates=relax_hard_gates,
            )

    def solve(
        self,
        *,
        melody: list[LegacyMelodyNote],
        chords: Sequence[Chord],
        key: Key,
        allow_extended_ranges: bool,
        allow_adjacent_unisons: bool,
        relax_hard_gates: bool,
    ) -> SolverResult:
        initial_context = (
            key, chords[0] if chords else None,
            tuple((note["pitch"], note["duration"], note["is_downbeat"]) for note in melody),
            allow_extended_ranges, allow_adjacent_unisons, relax_hard_gates,
        )
        result = self._solver._solve_fixed_plan(
            [dict(note) for note in melody], chords, key, allow_extended_ranges,
            allow_adjacent_unisons=allow_adjacent_unisons, relax_hard_gates=relax_hard_gates,
            shadow_search=partial(_search_pairs, snapshots=self.snapshots, initial_context=initial_context),
        )
        self.plan_statuses[_plan_status(result)] += 1
        return result


def _plan_status(result: SolverResult) -> PlanStatus:
    if result.is_success:
        return "solved"
    if not result.step_diagnostics:
        return "invalid"
    if result.step_diagnostics[-1].candidates_count == 0:
        return "empty_domain"
    return "exhausted_frontier"
