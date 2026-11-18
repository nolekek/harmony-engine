"""Legacy grammar plan provider for the harmony orchestrator."""

from collections.abc import Iterator, Sequence
from typing import Protocol

from src.harmony.contracts import AnalysisContext, HarmonicPlan
from src.harmony.core.types import Chord, Key
from src.harmony.syntax.grammar import HarmonicGrammar


class PlanProvider(Protocol):
    def iter_plans(
        self,
        analysis: AnalysisContext,
        key: Key,
        *,
        max_plans: int,
        allow_secondary_dominants: bool = True,
        chords: Sequence[Chord] | None = None,
    ) -> Iterator[HarmonicPlan]: ...


class FunctionalHarmonyPlanner:
    def iter_plans(
        self,
        analysis: AnalysisContext,
        key: Key,
        *,
        max_plans: int,
        allow_secondary_dominants: bool = True,
        chords: Sequence[Chord] | None = None,
    ) -> Iterator[HarmonicPlan]:
        """Yield plans in grammar order, with REST filtering after generation."""
        if chords:
            yield HarmonicPlan(tuple(chords), "explicit")
            return

        grammar = HarmonicGrammar(key=key)
        for plan in grammar._generate_ranked_plans(
            [dict(note) for note in analysis.melody], key, max_plans
        ):
            if analysis.profile == "rest" and not allow_secondary_dominants:
                if any(chord.function.startswith("DD") for chord in plan.chords):
                    continue
            yield plan
